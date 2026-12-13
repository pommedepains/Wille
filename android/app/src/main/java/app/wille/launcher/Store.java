package app.wille.launcher;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

import app.wille.launcher.logic.KeyList;

/** What the person chose: the pinned applications, the hidden ones, the icons and the motion. */
final class Store {
    static final String[] ICONS = {"grey", "color", "off"};

    private final SharedPreferences prefs;

    Store(Context context) {
        prefs = context.getSharedPreferences("wille", Context.MODE_PRIVATE);
    }

    boolean hasPins() {
        return prefs.contains("pins");
    }

    List<String> pins() {
        return KeyList.parse(prefs.getString("pins", ""));
    }

    void setPins(List<String> keys) {
        prefs.edit().putString("pins", KeyList.join(keys)).apply();
    }

    Set<String> hidden() {
        return new HashSet<>(KeyList.parse(prefs.getString("hidden", "")));
    }

    void setHidden(Collection<String> keys) {
        prefs.edit().putString("hidden", KeyList.join(new java.util.ArrayList<>(keys))).apply();
    }

    String icons() {
        return prefs.getString("icons", "grey");
    }

    void setIcons(String mode) {
        prefs.edit().putString("icons", mode).apply();
    }

    boolean reduced() {
        return prefs.getBoolean("reduced", false);
    }

    void setReduced(boolean reduced) {
        prefs.edit().putBoolean("reduced", reduced).apply();
    }
}
