package app.wille.launcher.logic;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;

/** An ordered list of unique application keys, stored as one text with a line per key. */
public final class KeyList {
    private KeyList() {}

    /** How many applications the home screen keeps. */
    public static final int MAX = 7;

    public static List<String> parse(String stored) {
        LinkedHashSet<String> keys = new LinkedHashSet<>();
        if (stored != null) {
            for (String line : stored.split("\n")) {
                String key = line.trim();
                if (!key.isEmpty()) keys.add(key);
            }
        }
        return new ArrayList<>(keys);
    }

    public static String join(List<String> keys) {
        StringBuilder out = new StringBuilder();
        for (String key : keys) {
            if (out.length() > 0) out.append('\n');
            out.append(key);
        }
        return out.toString();
    }

    /** Appends the key; a full list or a key already there is returned unchanged. */
    public static List<String> add(List<String> keys, String key, int max) {
        List<String> out = new ArrayList<>(keys);
        if (!out.contains(key) && out.size() < max) out.add(key);
        return out;
    }

    public static List<String> remove(List<String> keys, String key) {
        List<String> out = new ArrayList<>(keys);
        out.remove(key);
        return out;
    }

    /** Moves the key by delta places, stopping at the ends. */
    public static List<String> move(List<String> keys, String key, int delta) {
        List<String> out = new ArrayList<>(keys);
        int from = out.indexOf(key);
        if (from < 0) return out;
        int to = Math.max(0, Math.min(out.size() - 1, from + delta));
        out.remove(from);
        out.add(to, key);
        return out;
    }

    /** The installed applications of the list, in its order; what was uninstalled is dropped. */
    public static List<Entry> resolve(List<String> keys, Map<String, Entry> installed) {
        List<Entry> out = new ArrayList<>();
        for (String key : keys) {
            Entry e = installed.get(key);
            if (e != null) out.add(e);
        }
        return out;
    }
}
