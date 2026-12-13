package app.wille.launcher.logic;

/**
 * Message precedence, as on the desktop: ROUTINE (grey), PRIORITY (cyan), FLASH (orange).
 * On the phone it reads the battery with the Waybar thresholds: warning at 20 %, critical at 10 %.
 */
public enum Precedence {
    ROUTINE, PRIORITY, FLASH;

    public static final int WARNING = 20;
    public static final int CRITICAL = 10;

    /** A charging phone, or one whose level is unknown (negative), is never worse than ROUTINE. */
    public static Precedence ofBattery(int percent, boolean charging) {
        if (charging || percent < 0) return ROUTINE;
        if (percent <= CRITICAL) return FLASH;
        if (percent <= WARNING) return PRIORITY;
        return ROUTINE;
    }
}
