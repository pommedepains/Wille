package app.wille.launcher.logic;

import java.util.ArrayList;
import java.util.List;

/**
 * The first home screen: phone, messages, browser, camera, gallery, settings. For each group the
 * first package that is installed wins; Xiaomi's own come before Google's. The names come from
 * the stock apps and may differ on a regional ROM: whatever is missing is simply left out, and
 * the person pins the rest from the application list.
 */
public final class Defaults {
    private Defaults() {}

    private static final String[][] GROUPS = {
        {"com.android.contacts", "com.google.android.dialer", "com.android.dialer"},
        {"com.android.mms", "com.google.android.apps.messaging"},
        {"com.mi.globalbrowser", "com.android.browser", "com.android.chrome"},
        {"com.android.camera", "com.google.android.GoogleCamera"},
        {"com.miui.gallery", "com.google.android.apps.photos"},
        {"com.android.settings"},
    };

    public static List<String> pick(List<Entry> installed) {
        List<String> keys = new ArrayList<>();
        for (String[] group : GROUPS) {
            Entry found = null;
            for (String pkg : group) {
                for (Entry e : installed) {
                    if (e.pkg.equals(pkg)) { found = e; break; }
                }
                if (found != null) break;
            }
            if (found != null && !keys.contains(found.key())) keys.add(found.key());
        }
        return keys;
    }
}
