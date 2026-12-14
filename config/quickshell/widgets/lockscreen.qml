pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import Quickshell.Services.Pam
import Quickshell.Wayland
import "lockscreen"
import "lockscreen/LockInfo.js" as LockInfo

ShellRoot {
    id: root

    // Keep the rice's animated presentation while using ext-session-lock-v1
    // as the actual compositor-enforced security boundary.
    property bool fastMode: Quickshell.env("UNIT3_LOCK_FAST") === "1"
    property real presentationProgress: 0
    property bool presentationStarted: false
    property int submittedLength: 0
    property bool hiding: false
    property bool done: false
    // Resting state of the lock: a black screen with the clock. Any key or a real
    // pointer movement wakes it to the password prompt; the compositor lock never
    // lets go in between. A prompt left idle returns to standby, clearing the input.
    // WILLE_STANDBY_TIMEOUT is the idle time in seconds; 0 keeps the prompt up.
    property bool standby: true
    property real wakeProgress: 0
    property double lastActivity: Date.now()
    readonly property int standbyTimeout: {
        var v = parseInt(Quickshell.env("WILLE_STANDBY_TIMEOUT"));
        return isNaN(v) ? 20 : Math.max(0, v);
    }
    property bool releaseRequested: false
    property bool lockEverSecure: false
    property bool secureSignalConfirmed: false
    property bool releaseAuthorized: false
    property bool releaseRequestRecorded: false

    property string home: Quickshell.env("HOME")
    property string xdgConfigHome: Quickshell.env("XDG_CONFIG_HOME") || (home + "/.config")
    property string handshakeDir: Quickshell.env("WILLE_LOCK_HANDSHAKE_DIR") || ""
    property string handshakeHelper: xdgConfigHome + "/quickshell/lock-handshake.sh"
    property string currentUser: Quickshell.env("USER") || "user"

    property string lockInput: ""
    property string pamResponse: ""
    property bool pamResponseSent: false
    property bool lockError: false
    property bool lockPending: false
    property string powerError: ""
    readonly property bool powerBusy: powerProc.running

    // Repeated wrong passwords close the field for a while, longer each round:
    // WILLE_LOCKOUT_SECONDS, then double, up to five minutes. A password that is
    // accepted starts over. WILLE_LOCKOUT_ATTEMPTS is the number of wrong
    // passwords in a row that triggers it; 0 turns the lockout off.
    readonly property int lockoutAttempts: {
        var v = parseInt(Quickshell.env("WILLE_LOCKOUT_ATTEMPTS"));
        return isNaN(v) ? 5 : Math.max(0, v);
    }
    readonly property int lockoutBase: {
        var v = parseInt(Quickshell.env("WILLE_LOCKOUT_SECONDS"));
        return isNaN(v) || v < 1 ? 30 : Math.min(v, 300);
    }
    property int failedAttempts: 0
    property int lockoutRound: 0
    property double lockoutUntil: 0
    readonly property int lockoutRemaining:
        Math.max(0, Math.ceil((root.lockoutUntil - root.clockDate.getTime()) / 1000))
    readonly property bool lockedOut: root.lockoutRemaining > 0
    property string logbook: xdgConfigHome + "/quickshell/wille-log.sh"
    property string soundHelper: xdgConfigHome + "/quickshell/scripts/wille-sound.sh"

    // Messages that arrived since the lock started (their number only) and what is playing.
    // The daemon of the main shell counts them; qs ipc reaches it, not this lock process.
    property int receivedBaseline: -1
    property int received: 0
    readonly property string heldText: root.receivedBaseline < 0 ? ""
        : LockInfo.heldLabel(LockInfo.held(root.received, root.receivedBaseline))
    readonly property var activePlayer: LockInfo.pick(Mpris.players.values)
    readonly property string trackText: LockInfo.trackLine(root.activePlayer)

    Process {
        id: receivedProc
        command: ["qs", "ipc", "call", "notifs", "getReceived"]
        stdout: StdioCollector {
            onStreamFinished: {
                var n = parseInt(this.text.trim())
                if (isNaN(n)) return
                root.received = n
                if (root.receivedBaseline < 0) root.receivedBaseline = n
            }
        }
    }
    Timer {
        interval: 4000
        running: !root.done && !root.hiding
        repeat: true
        triggeredOnStart: true
        onTriggered: if (!receivedProc.running) receivedProc.running = true
    }

    // Media keys act on the player without waking the prompt.
    function media(action) {
        var p = root.activePlayer
        if (!p || root.done || root.hiding) return
        if (action === "toggle" && p.canTogglePlaying) p.togglePlaying()
        else if (action === "next" && p.canGoNext) p.next()
        else if (action === "previous" && p.canGoPrevious) p.previous()
        else if (action === "pause" && p.canPause) p.pause()
    }

    function logEvent(level, message) {
        Quickshell.execDetached([root.logbook, level, "LOCK", message])
    }

    function registerFailure() {
        root.failedAttempts += 1
        root.logEvent("PRIORITY", "wrong password, attempt " + root.failedAttempts)
        if (root.lockoutAttempts > 0 && root.failedAttempts >= root.lockoutAttempts) {
            var seconds = Math.min(300, root.lockoutBase * Math.pow(2, root.lockoutRound))
            root.lockoutRound += 1
            root.lockoutUntil = Date.now() + seconds * 1000
            root.clockDate = new Date()
            root.failedAttempts = 0
            root.lockInput = ""
            root.logEvent("FLASH", root.lockoutAttempts + " wrong passwords in a row, locked out for " + seconds + " s")
            Quickshell.execDetached([root.soundHelper, "flash"])
        }
    }

    // logind/polkit decides whether the locked user may power off or reboot.
    // Never release the compositor lock to perform a power action.
    Process {
        id: powerProc
        command: []
        onExited: function(exitCode) {
            root.powerError = exitCode === 0 ? "" : "POWER REQUEST FAILED"
        }
    }

    function requestPower(action) {
        if ((action !== "poweroff" && action !== "reboot")
                || !sessionLock.secure || !root.secureSignalConfirmed
                || root.presentationProgress < .96 || root.powerBusy
                || root.lockPending || root.releaseAuthorized || root.hiding
                || root.releaseRequested || root.done || root.standby || releaseAuthorizeProc.running) return
        root.lockInput = ""
        root.lockError = false
        // Also covers a failure to start the process, which has no exit status.
        root.powerError = "POWER REQUEST FAILED"
        powerProc.command = ["systemctl", "--no-ask-password", action]
        powerProc.running = true
    }

    // The launcher accepts readiness only after WlSessionLock.secure becomes
    // true. Release authorization is committed before the hide animation can
    // start, allowing the supervisor to distinguish a harmless duplicate from
    // a new lock request that races an authenticated release.
    Process {
        id: secureSignalProc
        command: [root.handshakeHelper, root.handshakeDir, "secure"]
        onExited: function(exitCode) {
            if (exitCode === 0) {
                root.secureSignalConfirmed = true
            } else {
                console.error("Wille lock: could not confirm secure startup")
                Qt.exit(1)
            }
        }
    }

    Process {
        id: releaseAuthorizeProc
        command: [root.handshakeHelper, root.handshakeDir, "release-authorized"]
        onExited: function(exitCode) {
            if (exitCode === 0) {
                root.releaseAuthorized = true
                root.beginHide()
            } else {
                console.error("Wille lock: could not authorize the session release")
                Qt.exit(1)
            }
        }
    }

    Process {
        id: releaseRequestProc
        command: [root.handshakeHelper, root.handshakeDir, "release-requested"]
        onExited: function(exitCode) {
            if (exitCode === 0) {
                root.releaseRequestRecorded = true
                releaseQuitTimer.restart()
            } else {
                console.error("Wille lock: could not record the authenticated release request")
                Qt.exit(1)
            }
        }
    }

    function signalSecureAcquired() {
        if (root.secureSignalConfirmed || secureSignalProc.running) return
        secureSignalProc.running = true
    }

    function recordReleaseRequest() {
        if (!root.releaseRequested || sessionLock.secure
                || root.releaseRequestRecorded || releaseRequestProc.running) return
        releaseRequestProc.running = true
    }

    PamContext {
        id: auth
        config: "hyprlock"
        // Leave the PAM user unset so Quickshell resolves it from the process
        // UID rather than trusting a display-oriented environment variable.
        user: ""

        onPamMessage: {
            if (!responseRequired) return

            // The configured PAM service expects one hidden password prompt.
            // Never answer an unexpected visible or additional challenge with an
            // empty string: abort it and leave the compositor lock in place.
            if (!responseVisible && !root.pamResponseSent) {
                var response = root.pamResponse
                root.pamResponse = ""
                root.pamResponseSent = true
                respond(response)
            } else {
                root.pamResponse = ""
                console.error("Wille lock: unsupported additional PAM challenge")
                abort()
                root.pamResponseSent = false
                root.lockPending = false
                root.lockError = true
                errTimer.restart()
            }
        }

        onCompleted: result => {
            root.lockPending = false
            root.pamResponse = ""
            root.pamResponseSent = false
            if (result === PamResult.Success) {
                root.lockError = false
                root.failedAttempts = 0
                root.lockoutRound = 0
                root.logEvent("ROUTINE", "password accepted, session unlocked")
                root.doHide()
            } else {
                root.lockInput = ""
                root.lockError = true
                errTimer.restart()
                root.registerFailure()
            }
        }
    }

    Timer { id: errTimer; interval: 800; repeat: false; onTriggered: root.lockError = false }

    function doAuth() {
        if (!sessionLock.secure || !root.secureSignalConfirmed
                || root.lockPending || root.powerBusy || root.releaseAuthorized || root.hiding
                || releaseAuthorizeProc.running || root.standby || root.lockInput === ""
                || root.lockedOut) return
        root.submittedLength = root.lockInput.length
        root.pamResponse = root.lockInput
        root.pamResponseSent = false
        root.lockInput = ""
        root.lockPending = true
        root.lockError = false
        if (!auth.start()) {
            root.pamResponse = ""
            root.pamResponseSent = false
            root.lockPending = false
            root.lockError = true
            errTimer.restart()
        }
    }

    function doHide() {
        if (root.hiding || root.releaseRequested || root.releaseAuthorized
                || releaseAuthorizeProc.running) return
        releaseAuthorizeProc.running = true
    }

    function beginHide() {
        if (!root.releaseAuthorized || root.hiding || root.releaseRequested) return
        root.hiding = true
        appearAnimation.stop()
        disappearAnimation.from = root.presentationProgress
        disappearAnimation.duration = Math.round(950 * root.presentationProgress)
        disappearAnimation.start()
        unlockAnimationTimer.restart()
    }

    function requestSessionRelease() {
        if (root.releaseRequested) return
        root.releaseRequested = true
        root.done = true
        // Send ext_session_lock_v1.unlock_and_destroy. The lock-state handler
        // performs the final quit after Quickshell has released its lock target.
        sessionLock.locked = false
    }

    Timer {
        id: unlockAnimationTimer
        interval: 1000
        repeat: false
        onTriggered: root.requestSessionRelease()
    }

    Timer {
        id: releaseQuitTimer
        interval: 250
        repeat: false
        onTriggered: Qt.quit()
    }

    // Quickshell does not emit lockStateChanged on every acquisition failure
    // path, so watch the concrete manager state without imposing a timeout on
    // a still-pending compositor handshake.
    Timer {
        interval: 100
        running: !root.lockEverSecure && !root.releaseRequested
        repeat: true
        onTriggered: {
            if (!sessionLock.locked) root.failLockAcquisition()
        }
    }

    function failLockAcquisition() {
        if (root.lockEverSecure || root.releaseRequested) return
        console.error("Wille lock: compositor rejected session-lock acquisition")
        Qt.exit(1)
    }

    Component.onCompleted: {
        if (root.handshakeDir === "") {
            console.error("Wille lock: supervised handshake environment is missing")
            Qt.exit(1)
            return
        }

        // Reloading the QML while it owns a compositor lock is an avoidable
        // failure mode. This applies only to the dedicated lock process.
        Quickshell.watchFiles = false
    }

    WlSessionLock {
        id: sessionLock
        locked: true

        onSecureStateChanged: {
            if (secure) {
                if (!root.lockEverSecure) root.logEvent("ROUTINE", "session locked")
                root.lockEverSecure = true
                root.signalSecureAcquired()
                root.startPresentation()
            } else if (root.releaseRequested && root.lockEverSecure) {
                root.recordReleaseRequest()
            } else if (!root.releaseRequested && root.lockEverSecure) {
                // The compositor forcibly ended a previously secure lock.
                Qt.quit()
            } else if (!root.releaseRequested && !locked) {
                root.failLockAcquisition()
            }
        }

        onLockStateChanged: {
            if (locked) return

            if (root.releaseRequested) {
                // `locked` is the requested state. Record a clean exit only
                // after `secure` goes false when unlock_and_destroy is issued.
                root.recordReleaseRequest()
            } else if (!root.lockEverSecure) {
                root.failLockAcquisition()
            }
        }

        WlSessionLockSurface {
            id: lockSurface
            color: "black"

            Item {
                anchors.fill: parent

                HoverHandler { onPointChanged: root.touch() }

                // Shortcuts belong to the window, so they live inside the lock surface.
                Shortcut { sequence: "Media Play"; onActivated: root.media("toggle") }
                Shortcut { sequence: "Toggle Media Play/Pause"; onActivated: root.media("toggle") }
                Shortcut { sequence: "Media Pause"; onActivated: root.media("pause") }
                Shortcut { sequence: "Media Next"; onActivated: root.media("next") }
                Shortcut { sequence: "Media Previous"; onActivated: root.media("previous") }

                PromptView {
                    anchors.fill: parent
                    visible: !root.done && !root.standby
                    progress: Math.min(root.presentationProgress, root.wakeProgress)
                    userName: root.currentUser
                    password: root.lockInput
                    // Retain only the submitted character count during authentication
                    // and exit; the PAM response is still cleared by the secure wrapper.
                    glyphLength: root.lockPending || releaseAuthorizeProc.running || root.releaseAuthorized
                        ? root.submittedLength : root.lockInput.length
                    inputReady: sessionLock.secure && root.secureSignalConfirmed
                        && root.presentationProgress >= .96 && !root.standby && root.wakeProgress >= .96
                        && !releaseAuthorizeProc.running && !root.releaseAuthorized
                    pending: root.lockPending
                    error: root.lockError
                    lockoutSeconds: root.lockoutRemaining
                    powerBusy: root.powerBusy
                    powerError: root.powerError
                    hiding: root.hiding
                    now: root.clockDate
                    held: root.heldText
                    track: root.trackText
                    onPasswordEdited: value => { root.touch(); root.lockInput = value; root.lockError = false; root.powerError = "" }
                    onSubmitted: { root.touch(); root.doAuth() }
                    onCleared: { root.touch(); root.lockInput = ""; root.lockError = false; root.powerError = "" }
                    onPowerRequested: action => { root.touch(); root.requestPower(action) }
                }

                StandbyView {
                    anchors.fill: parent
                    visible: !root.done && (root.standby || root.wakeProgress < 1)
                    opacity: root.presentationProgress * (1 - root.wakeProgress)
                    armed: root.presentationProgress >= .96 && root.standby
                    now: root.clockDate
                    held: root.heldText
                    track: root.trackText
                    onWakeRequested: root.wake()
                }
            }
        }
    }

    function touch() { root.lastActivity = Date.now() }

    function wake() {
        if (!root.standby || root.done || root.releaseRequested) return
        root.touch()
        root.standby = false
        if (root.fastMode) root.wakeProgress = 1
        else wakeAnimation.restart()
    }

    function enterStandby() {
        wakeAnimation.stop()
        root.wakeProgress = 0
        root.lockInput = ""
        root.lockError = false
        root.powerError = ""
        root.standby = true
    }

    function checkStandby() {
        if (root.standbyTimeout <= 0 || root.standby || root.done) return
        if (root.lockPending || root.lockError || root.powerBusy || root.hiding
            || root.releaseAuthorized || releaseAuthorizeProc.running) return
        if (root.presentationProgress < .96 || root.wakeProgress < .96) return
        if (Date.now() - root.lastActivity < root.standbyTimeout * 1000) return
        root.enterStandby()
    }

    NumberAnimation {
        id: wakeAnimation
        target: root
        property: "wakeProgress"
        from: 0; to: 1; duration: 1100
        easing.type: Easing.Linear
    }

    Timer {
        interval: 1000
        running: !root.done && !root.standby
        repeat: true
        onTriggered: root.checkStandby()
    }

    function startPresentation() {
        if (root.presentationStarted) return
        root.presentationStarted = true
        if (root.fastMode) root.presentationProgress = 1
        else appearAnimation.start()
    }

    NumberAnimation {
        id: appearAnimation
        target: root
        property: "presentationProgress"
        from: 0; to: 1; duration: 1450
        easing.type: Easing.Linear
    }
    NumberAnimation {
        id: disappearAnimation
        target: root
        property: "presentationProgress"
        to: 0; duration: 950
        easing.type: Easing.Linear
    }

    property date clockDate: new Date()
    Timer {
        interval: 1000
        running: !root.done
        repeat: true
        onTriggered: {
            var next = new Date()
            if (Math.floor(next.getTime() / 1000) !== Math.floor(root.clockDate.getTime() / 1000))
                root.clockDate = next
        }
    }
}
