# Wille Home: the look of Wille on an Android phone

Wille Home is a home screen (a launcher) for Android phones and tablets, written for Xiaomi
phones running HyperOS but not tied to them: it asks for Android 11 or later and nothing else.
It is a separate project in the `android/` folder; the desktop never installs it.

It takes the form and the style of the desktop and nothing of its system: black, white, cyan,
orange only for an alert, text in capitals, numbered rows (`01//`), angular panels with cut
corners, and the cyan curtain between screens.

## What is on the screens

| Screen | What it shows |
| --- | --- |
| Home | The time on 24 hours with a cyan colon, the date-time group (`091104ADEC26`, the same as the lock screen), the weekday and the military date, the battery read as a precedence, and up to seven pinned applications as numbered rows |
| All applications | A search line, then every application in alphabetical order. The search ranks names that start with what you type, then words, then any part of the name, then the package name; accents and capitals do not matter. Enter launches the first result |
| Option card | A long press on an application opens a card with a cut corner: pin or unpin, application info, hide, uninstall (in the list); move up, move down, unpin (on the home screen) |
| Settings | A long press on an empty place of the home screen: icons (grey, colour, off), motion (full, reduced), restore hidden applications, default home app, system settings |

How you move around:

- Swipe up anywhere on the home screen, or tap the foot of it, to open the list. The curtain
  covers the screen going up and uncovers it.
- Back, the home button, or `CLOSE` close the list; the curtain goes down.
- Tap a row to launch it.

The battery line follows the same message precedence as the desktop and the Waybar thresholds:
ROUTINE (grey) above 20 %, PRIORITY (cyan) at 20 % and under, FLASH (orange) at 10 % and
under. A charging phone is always ROUTINE.

The first time it starts, the home screen holds the first of each group that is installed:
phone, messages, browser, camera, gallery, settings (Xiaomi's own first, then Google's).
Whatever is missing is left out; pin the rest from the list.

What it does not do, on purpose: no widgets, no wallpaper (the screen is black, which also
saves an OLED screen), no notification badges, no internet and no storage permission. The only
permission it declares is the one Android requires to offer UNINSTALL.

## Get the APK

You need an APK to install. There is no Android SDK in the place where this project is written,
so it is built by GitHub, against the real SDK.

1. Push the repository to GitHub (it is already there if you installed Wille from it).
2. Open the Actions tab, choose `android`, then `Run workflow`. A change under `android/`
   starts it by itself too.
3. When the run is green, download the `wille-home-debug` artifact: a zip holding
   `app-debug.apk`.

To build it yourself instead, install a JDK 17 and the Android SDK (platform 35), then run
`./gradlew :app:assembleDebug` in `android/`; the APK is in `app/build/outputs/apk/debug/`.
If the shell answers `Permission denied` to `./gradlew` (a zip or an upload can drop the executable
bit), run `chmod +x gradlew` once, or start it with `sh gradlew`. Android Studio opens the `android/`
folder as it is.

It is a debug build, signed with the debug key that Gradle creates. That is enough to install it
on your own phone; it cannot be published as it is, and an update must be signed with the same
key to install over it.

## Install and choose it

1. Copy the APK to the phone and open it. Android asks once to let the app you opened it from
   install unknown apps.
2. Open Settings, Apps, Default apps, Home app, and choose Wille Home. Pressing the home
   button after the first install may also ask.

To go back, choose the system launcher in the same place. Uninstalling Wille Home does the same.

## Xiaomi and HyperOS

Full-screen gestures are the one thing to know about. Xiaomi ties them to its own launcher:
with another launcher as the home app, HyperOS may fall back to the three navigation buttons and
say that full-screen gestures cannot be used with a third-party launcher. A fiddly workaround
exists (see the Beebom article below); it is not part of this project. If you cannot live
without gestures, this launcher is the wrong choice for that phone, or the price of the look.

Also worth trying if the launcher is closed in the background and the home screen reloads
slowly: in the Security app, allow autostart for Wille Home, and set its battery saver to no
restrictions. These are the usual Xiaomi switches; nothing here has been tried on a phone.

## Make it yours

- Font: put a monospace font named `mono.ttf` in `android/app/src/main/assets/fonts/`
  (JetBrains Mono, say) and rebuild. Without it, the phone's own monospace is used.
- Colours, durations and the curve are in `Style.java`; they are held equal to the desktop by
  a test, so change them on both sides.
- How many applications fit the home screen: `KeyList.MAX` (seven).
- The first home screen: `logic/Defaults.java`.

## What was checked, and what was not

Checked where the project is written (`.github/checks/tests/test_android.py`):

- the logic, which has no Android class in it, runs for real: the date-time group (and that it
  is identical to the desktop's `Dtg.js` in nine time zones, half-hour ones included, and
  whatever the phone's language), the precedence, the search and its ranking, the pinned list;
- the screens compile against stubs of the Android classes they call. This catches a typo, a
  wrong type or a missing method of ours; it does not catch a signature that differs from the
  real framework, because the stubs were written by hand;
- the manifest makes it a home app, every resource it names exists, the palette equals the
  desktop's, and the curtain uses the same curve and stencil text.

Not checked: that the APK builds against the real SDK (the workflow does it), and everything you
would see or touch: the layout on your screen, the curtain, long presses, the swipe, the
keyboard, the behaviour on HyperOS. The first run on a phone is the first time anyone sees it.

Sources for the gesture limit:
[Beebom](https://beebom.com/trick-use-gestures-third-party-launchers-xiaomi-phones-hassle),
[XiMiTime](https://ximitime.com/xiaomi-users-lose-a-valuable-feature-if-they-install-this-app-71055/).
