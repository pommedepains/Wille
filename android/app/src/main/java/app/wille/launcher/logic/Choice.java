package app.wille.launcher.logic;

/** A setting with a few values, changed by tapping its row: the next value, back to the first at the end. */
public final class Choice {
    private Choice() {}

    public static String next(String[] values, String current) {
        for (int i = 0; i < values.length; i++) {
            if (values[i].equals(current)) return values[(i + 1) % values.length];
        }
        return values[0];
    }
}
