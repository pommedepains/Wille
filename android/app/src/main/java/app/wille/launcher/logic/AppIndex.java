package app.wille.launcher.logic;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** Sorting, hiding and searching the list of applications. No Android classes, so it is tested here. */
public final class AppIndex {
    private AppIndex() {}

    /** Lower case, without accents: "Éditeur" and "editeur" meet. */
    public static String fold(String text) {
        String lower = text.toLowerCase(Locale.ROOT);
        return Normalizer.normalize(lower, Normalizer.Form.NFD).replaceAll("\\p{M}+", "");
    }

    public static List<Entry> sorted(List<Entry> entries) {
        List<Entry> out = new ArrayList<>(entries);
        Collections.sort(out, new Comparator<Entry>() {
            @Override public int compare(Entry a, Entry b) {
                int byLabel = fold(a.label).compareTo(fold(b.label));
                return byLabel != 0 ? byLabel : a.key().compareTo(b.key());
            }
        });
        return out;
    }

    public static List<Entry> without(List<Entry> entries, Set<String> hiddenKeys) {
        List<Entry> out = new ArrayList<>();
        for (Entry e : entries) if (!hiddenKeys.contains(e.key())) out.add(e);
        return out;
    }

    /**
     * Ranks what matches: the label starts with the query, then a word of it does, then the query
     * is inside it, then it is inside the package name. Every word typed must match. Ties keep the
     * order of the list, which is alphabetical.
     */
    public static List<Entry> search(List<Entry> entries, String query) {
        String q = fold(query).trim();
        if (q.isEmpty()) return new ArrayList<>(entries);
        String[] words = q.split("\\s+");
        List<List<Entry>> ranks = new ArrayList<>();
        for (int i = 0; i < 4; i++) ranks.add(new ArrayList<Entry>());
        for (Entry e : entries) {
            String label = fold(e.label);
            String pkg = e.pkg.toLowerCase(Locale.ROOT);
            int worst = 0;
            boolean all = true;
            for (String w : words) {
                int r = rank(label, pkg, w);
                if (r < 0) { all = false; break; }
                worst = Math.max(worst, r);
            }
            if (all) ranks.get(worst).add(e);
        }
        List<Entry> out = new ArrayList<>();
        for (List<Entry> r : ranks) out.addAll(r);
        return out;
    }

    private static int rank(String label, String pkg, String word) {
        if (label.startsWith(word)) return 0;
        if (label.contains(" " + word)) return 1;
        if (label.contains(word)) return 2;
        if (pkg.contains(word)) return 3;
        return -1;
    }
}
