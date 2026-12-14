import QtQuick
import QtTest
import "../../../../config/quickshell/widgets/lockscreen/LockInfo.js" as LockInfo

TestCase {
    name: "LockInfo"

    function test_only_messages_since_the_lock_count() {
        compare(LockInfo.held(12, 10), 2)
        compare(LockInfo.held(10, 10), 0)
        compare(LockInfo.held(3, 10), 0)       // the daemon restarted: never negative
        compare(LockInfo.held("x", 1), 0)
    }
    function test_the_label_has_a_number_and_no_content() {
        compare(LockInfo.heldLabel(0), "")
        compare(LockInfo.heldLabel(1), "1 MESSAGE HELD")
        compare(LockInfo.heldLabel(4), "4 MESSAGES HELD")
    }
    function test_a_playing_player_wins_over_a_paused_one() {
        var a = { isPlaying: false, trackTitle: "A" }
        var b = { isPlaying: true, trackTitle: "B" }
        compare(LockInfo.pick([a, b]), b)
        compare(LockInfo.pick([a]), a)
        compare(LockInfo.pick([{ isPlaying: false, trackTitle: " " }]), null)
        compare(LockInfo.pick([]), null)
        compare(LockInfo.pick(undefined), null)
    }
    function test_the_track_line() {
        compare(LockInfo.trackLine({ isPlaying: true, trackTitle: "Song", trackArtist: "Band" }), "PLAYING // Band - Song")
        compare(LockInfo.trackLine({ isPlaying: false, trackTitle: "Song", trackArtist: "" }), "PAUSED // Song")
        compare(LockInfo.trackLine({ isPlaying: true, trackTitle: "" }), "")
        compare(LockInfo.trackLine(null), "")
    }
}
