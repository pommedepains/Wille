import app.wille.launcher.logic.AppIndex;
import app.wille.launcher.logic.Choice;
import app.wille.launcher.logic.Defaults;
import app.wille.launcher.logic.Dtg;
import app.wille.launcher.logic.Entry;
import app.wille.launcher.logic.KeyList;
import app.wille.launcher.logic.Precedence;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;

/** Plain checks, no test library: javac and java are enough. Exit status 1 when one fails. */
public final class LogicTests {
    private static int run, failed;

    private static void check(boolean ok, String what) {
        run++;
        if (!ok) { failed++; System.out.println("FAIL: " + what); }
    }

    private static void same(Object expected, Object actual, String what) {
        check(expected.equals(actual), what + ": expected <" + expected + "> but was <" + actual + ">");
    }

    private static Entry app(String label, String pkg) {
        return new Entry(pkg, pkg + ".Main", label);
    }

    private static List<String> labels(List<Entry> entries) {
        List<String> out = new ArrayList<>();
        for (Entry e : entries) out.add(e.label);
        return out;
    }

    // 2026-10-01 17:35:12 UTC
    private static final long OCT1 = 1790876112000L;

    static void dtg() {
        same('Z', Dtg.zoneLetter(0), "zulu");
        same('A', Dtg.zoneLetter(60), "CET");
        same('B', Dtg.zoneLetter(120), "CEST");
        same('I', Dtg.zoneLetter(540), "UTC+9");
        same('K', Dtg.zoneLetter(600), "J is skipped");
        same('M', Dtg.zoneLetter(720), "UTC+12");
        same('N', Dtg.zoneLetter(-60), "UTC-1");
        same('R', Dtg.zoneLetter(-300), "US Eastern, standard time");
        same('Y', Dtg.zoneLetter(-720), "UTC-12");
        same(Dtg.zoneLetter(330), Dtg.zoneLetter(360), "half-hour zones round to the hour");

        same("011735ZOCT26", Dtg.format(OCT1, TimeZone.getTimeZone("UTC")), "group in UTC");
        same("011935BOCT26", Dtg.format(OCT1, TimeZone.getTimeZone("Europe/Paris")), "group in Paris, summer");
        same("011335QOCT26", Dtg.format(OCT1, TimeZone.getTimeZone("America/New_York")), "group in New York, daylight time");
        same("011635NOCT26", Dtg.format(OCT1, TimeZone.getTimeZone("Etc/GMT+1")), "group at UTC-1");
        same("17:35", Dtg.clock(OCT1, TimeZone.getTimeZone("UTC")), "clock");
        same("THU", Dtg.weekday(OCT1, TimeZone.getTimeZone("UTC")), "weekday");
        same("01 OCT 2026", Dtg.date(OCT1, TimeZone.getTimeZone("UTC")), "date");
        same("050304ZJAN27", Dtg.format(1799118240000L, TimeZone.getTimeZone("UTC")), "zero padding");
    }

    static void dtgIsEnglishWhateverTheLocale() {
        Locale before = Locale.getDefault();
        try {
            for (Locale l : new Locale[] {Locale.FRENCH, Locale.GERMAN, Locale.forLanguageTag("th-TH-u-ca-buddhist-nu-thai"),
                                Locale.forLanguageTag("ar-SA-u-ca-islamic"), Locale.forLanguageTag("ja-JP-u-ca-japanese")}) {
                Locale.setDefault(l);
                TimeZone utc = TimeZone.getTimeZone("UTC");
                same("011735ZOCT26", Dtg.format(OCT1, utc), "group with locale " + l);
                same("01 OCT 2026", Dtg.date(OCT1, utc), "date with locale " + l);
                same("THU", Dtg.weekday(OCT1, utc), "weekday with locale " + l);
            }
        } finally {
            Locale.setDefault(before);
        }
    }

    static void precedence() {
        same(Precedence.ROUTINE, Precedence.ofBattery(100, false), "full");
        same(Precedence.ROUTINE, Precedence.ofBattery(21, false), "just above the warning");
        same(Precedence.PRIORITY, Precedence.ofBattery(20, false), "warning");
        same(Precedence.PRIORITY, Precedence.ofBattery(11, false), "just above critical");
        same(Precedence.FLASH, Precedence.ofBattery(10, false), "critical");
        same(Precedence.FLASH, Precedence.ofBattery(0, false), "empty");
        same(Precedence.ROUTINE, Precedence.ofBattery(5, true), "charging is never worse than routine");
        same(Precedence.ROUTINE, Precedence.ofBattery(-1, false), "unknown level");
    }

    static void sorting() {
        List<Entry> in = Arrays.asList(app("zeta", "z"), app("Éditeur", "e"), app("alpha", "a"), app("Camera", "c2"), app("camera", "c1"));
        same("[alpha, camera, Camera, Éditeur, zeta]", labels(AppIndex.sorted(in)).toString(), "accents and case do not split the order; ties go by package");
        same("editeur", AppIndex.fold("Éditeur"), "fold");
        same("e", AppIndex.fold("È"), "fold keeps one letter");
        HashSet<String> hidden = new HashSet<>(Collections.singletonList("a/a.Main"));
        same("[zeta]", labels(AppIndex.without(Arrays.asList(app("alpha", "a"), app("zeta", "z")), hidden)).toString(), "hidden apps leave");
    }

    static void searching() {
        List<Entry> apps = AppIndex.sorted(Arrays.asList(
            app("Camera", "com.android.camera"), app("Google Camera", "com.google.camera"),
            app("Calendar", "com.cal"), app("Clock", "com.clock"), app("Files", "com.files"),
            app("Notes", "com.notes"), app("Browser", "org.example.cam.tool")));
        same("[Camera, Google Camera, Browser]", labels(AppIndex.search(apps, "cam")).toString(), "prefix, then word, then package");
        same("[Calendar, Camera, Google Camera, Browser]", labels(AppIndex.search(apps, "ca")).toString(), "ca");
        same("[Google Camera]", labels(AppIndex.search(apps, "goo cam")).toString(), "every word must match");
        same(apps.size(), AppIndex.search(apps, "  ").size(), "a blank query keeps everything");
        same(0, AppIndex.search(apps, "zzz").size(), "no match");
        same("[Files]", labels(AppIndex.search(apps, "FILES")).toString(), "case is ignored");
        same("[Files]", labels(AppIndex.search(apps, "fíl")).toString(), "accents are ignored");
    }

    static void keyLists() {
        same(Arrays.asList("a/x", "b/y"), KeyList.parse(" a/x\n\nb/y\na/x \n"), "parse drops blanks and repeats");
        same(0, KeyList.parse(null).size(), "parse null");
        same("a/x\nb/y", KeyList.join(Arrays.asList("a/x", "b/y")), "join");
        same(Arrays.asList("a", "b"), KeyList.parse(KeyList.join(Arrays.asList("a", "b"))), "round trip");

        List<String> three = Arrays.asList("a", "b", "c");
        same(Arrays.asList("a", "b", "c", "d"), KeyList.add(three, "d", 7), "add");
        same(three, KeyList.add(three, "b", 7), "add twice does nothing");
        same(three, KeyList.add(three, "d", 3), "a full list refuses");
        same(Arrays.asList("a", "c"), KeyList.remove(three, "b"), "remove");
        same(three, KeyList.remove(three, "q"), "remove what is absent");
        same(Arrays.asList("b", "a", "c"), KeyList.move(three, "b", -1), "move up");
        same(Arrays.asList("a", "c", "b"), KeyList.move(three, "b", 1), "move down");
        same(three, KeyList.move(three, "a", -1), "the first cannot go higher");
        same(three, KeyList.move(three, "c", 1), "the last cannot go lower");
        same(three, KeyList.move(three, "q", 1), "moving what is absent");
        same(Arrays.asList("c", "a", "b"), KeyList.move(three, "c", -5), "a long move stops at the end");

        Map<String, Entry> byKey = new HashMap<>();
        for (Entry e : Arrays.asList(new Entry("a", "Main", "A"), new Entry("c", "Main", "C"))) byKey.put(e.key(), e);
        same("[C, A]", labels(KeyList.resolve(Arrays.asList("c/Main", "gone/Main", "a/Main"), byKey)).toString(), "resolve keeps the order and drops the uninstalled");
    }

    static void defaults() {
        List<Entry> xiaomi = Arrays.asList(app("Phone", "com.android.contacts"), app("Messages", "com.android.mms"),
            app("Browser", "com.mi.globalbrowser"), app("Camera", "com.android.camera"), app("Gallery", "com.miui.gallery"),
            app("Settings", "com.android.settings"), app("Chrome", "com.android.chrome"), app("Notes", "com.miui.notes"));
        same("[Phone, Messages, Browser, Camera, Gallery, Settings]", labels(resolveKeys(Defaults.pick(xiaomi), xiaomi)).toString(), "a Xiaomi phone");
        List<Entry> google = Arrays.asList(app("Phone", "com.google.android.dialer"), app("Chrome", "com.android.chrome"), app("Photos", "com.google.android.apps.photos"));
        same("[Phone, Chrome, Photos]", labels(resolveKeys(Defaults.pick(google), google)).toString(), "a Google phone, missing groups are left out");
        same(0, Defaults.pick(Collections.<Entry>emptyList()).size(), "nothing installed");
        check(Defaults.pick(xiaomi).size() <= KeyList.MAX, "the defaults fit the home screen");
    }

    private static List<Entry> resolveKeys(List<String> keys, List<Entry> installed) {
        Map<String, Entry> byKey = new HashMap<>();
        for (Entry e : installed) byKey.put(e.key(), e);
        return KeyList.resolve(keys, byKey);
    }

    static void choices() {
        String[] icons = {"grey", "color", "off"};
        same("color", Choice.next(icons, "grey"), "next");
        same("grey", Choice.next(icons, "off"), "wraps");
        same("grey", Choice.next(icons, "nonsense"), "an unknown value restarts");
    }

    public static void main(String[] args) {
        dtg();
        dtgIsEnglishWhateverTheLocale();
        precedence();
        sorting();
        searching();
        keyLists();
        defaults();
        choices();
        System.out.println(run + " checks, " + failed + " failed");
        System.exit(failed == 0 ? 0 : 1);
    }
}
