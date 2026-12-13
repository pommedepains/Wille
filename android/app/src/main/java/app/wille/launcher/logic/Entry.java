package app.wille.launcher.logic;

/** One launchable activity: the package, the activity class and the label shown to the person. */
public final class Entry {
    public final String pkg;
    public final String activity;
    public final String label;

    public Entry(String pkg, String activity, String label) {
        this.pkg = pkg;
        this.activity = activity;
        this.label = label;
    }

    /** What is stored in the lists of pinned and hidden applications. */
    public String key() {
        return pkg + "/" + activity;
    }

    @Override public boolean equals(Object other) {
        return other instanceof Entry && ((Entry) other).key().equals(key());
    }

    @Override public int hashCode() {
        return key().hashCode();
    }

    @Override public String toString() {
        return label + " <" + key() + ">";
    }
}
