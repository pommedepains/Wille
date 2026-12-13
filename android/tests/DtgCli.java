import app.wille.launcher.logic.Dtg;

import java.util.TimeZone;

/** Prints the group for each instant in milliseconds, in the zone of the TZ variable. For the comparison with Dtg.js. */
public final class DtgCli {
    public static void main(String[] args) {
        TimeZone zone = TimeZone.getDefault();
        for (String arg : args) {
            long ms = Long.parseLong(arg);
            System.out.println(Dtg.format(ms, zone) + " " + Dtg.clock(ms, zone) + " " + Dtg.weekday(ms, zone) + " " + Dtg.date(ms, zone));
        }
    }
}
