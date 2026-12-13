import QtQuick
import QtTest
import "../../../../config/quickshell/widgets/lockscreen/Dtg.js" as Dtg

TestCase {
    name: "MilitaryDateTimeGroup"

    function test_zone_letters_follow_the_military_alphabet() {
        compare(Dtg.zoneLetter(0), "Z");
        compare(Dtg.zoneLetter(60), "A");     // CET
        compare(Dtg.zoneLetter(120), "B");    // CEST
        compare(Dtg.zoneLetter(540), "I");
        compare(Dtg.zoneLetter(600), "K");    // J is skipped
        compare(Dtg.zoneLetter(720), "M");
        compare(Dtg.zoneLetter(-60), "N");
        compare(Dtg.zoneLetter(-300), "R");   // US Eastern, standard time
        compare(Dtg.zoneLetter(-720), "Y");
    }

    function test_half_hour_zones_round_to_the_nearest_hour() {
        compare(Dtg.zoneLetter(330), Dtg.zoneLetter(360));
    }

    function test_group_layout_is_day_hour_minute_zone_month_year() {
        var d = new Date(2026, 9, 1, 19, 35, 12);
        var zone = Dtg.zoneLetter(-d.getTimezoneOffset());
        compare(Dtg.format(d), "011935" + zone + "OCT26");
    }

    function test_single_digits_are_zero_padded() {
        var d = new Date(2027, 0, 5, 3, 4, 0);
        verify(/^050304[A-Z]JAN27$/.test(Dtg.format(d)), Dtg.format(d));
    }

    function test_military_date_is_english_whatever_the_locale() {
        var d = new Date(2026, 9, 1, 19, 35, 12);   // Thursday
        compare(Dtg.dayMonth(d), "01 OCT");
        compare(Dtg.date(d), "01 OCT 2026");
        compare(Dtg.weekday(d), "THU");
        compare(Dtg.date(new Date(2027, 2, 9)), "09 MAR 2027");
    }
}
