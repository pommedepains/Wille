package app.wille.launcher.logic;

import java.util.Calendar;
import java.util.GregorianCalendar;
import java.util.TimeZone;

/**
 * Military date-time group: day, hour, minute, a time-zone letter, month, year.
 * 1 October 2026, 19:35 at UTC+2 is "011935BOCT26".
 *
 * The same rules as config/quickshell/widgets/lockscreen/Dtg.js, and never localised: a French
 * or German phone still reads OCT. A Gregorian calendar is used on purpose, so that a Thai or
 * Arabic locale cannot turn 2026 into another era.
 */
public final class Dtg {
    private Dtg() {}

    private static final String[] MONTHS = {"JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                                            "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"};
    private static final String[] WEEKDAYS = {"SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"};

    /** Zulu is UTC, A to I are UTC+1 to +9, K to M are +10 to +12, N to Y are -1 to -12. J is skipped. */
    public static char zoneLetter(int offsetMinutes) {
        int h = (int) Math.floor(offsetMinutes / 60.0 + 0.5);   // like Math.round in the JS
        if (h == 0) return 'Z';
        if (h > 0 && h <= 9) return (char) (64 + h);
        if (h >= 10 && h <= 12) return (char) (65 + h);
        if (h < 0 && h >= -12) return (char) (77 - h);
        return 'Z';
    }

    public static String pad(int n) {
        return (n < 10 ? "0" : "") + n;
    }

    private static Calendar at(long millis, TimeZone zone) {
        Calendar c = new GregorianCalendar(zone);
        c.setTimeInMillis(millis);
        return c;
    }

    public static String format(long millis, TimeZone zone) {
        Calendar c = at(millis, zone);
        int offset = (c.get(Calendar.ZONE_OFFSET) + c.get(Calendar.DST_OFFSET)) / 60000;
        return pad(c.get(Calendar.DAY_OF_MONTH)) + pad(c.get(Calendar.HOUR_OF_DAY)) + pad(c.get(Calendar.MINUTE))
                + zoneLetter(offset) + MONTHS[c.get(Calendar.MONTH)] + pad(c.get(Calendar.YEAR) % 100);
    }

    /** "19:35", always on 24 hours. */
    public static String clock(long millis, TimeZone zone) {
        Calendar c = at(millis, zone);
        return pad(c.get(Calendar.HOUR_OF_DAY)) + ":" + pad(c.get(Calendar.MINUTE));
    }

    public static String weekday(long millis, TimeZone zone) {
        return WEEKDAYS[at(millis, zone).get(Calendar.DAY_OF_WEEK) - 1];
    }

    /** "01 OCT 2026". */
    public static String date(long millis, TimeZone zone) {
        Calendar c = at(millis, zone);
        return pad(c.get(Calendar.DAY_OF_MONTH)) + " " + MONTHS[c.get(Calendar.MONTH)] + " " + c.get(Calendar.YEAR);
    }
}
