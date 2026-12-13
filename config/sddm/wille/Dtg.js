.pragma library

// Military date-time group: day, hour, minute, a time-zone letter, month, year.
// 1 October 2026, 19:35 at UTC+2 is "011935BOCT26".
var MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

// Zulu is UTC, A to I are UTC+1 to +9, K to M are +10 to +12, N to Y are -1 to -12.
// J is skipped. Half-hour zones are rounded to the nearest whole hour.
function zoneLetter(offsetMinutes) {
    var h = Math.round(offsetMinutes / 60);
    if (h === 0) return "Z";
    if (h > 0 && h <= 9) return String.fromCharCode(64 + h);
    if (h >= 10 && h <= 12) return String.fromCharCode(65 + h);
    if (h < 0 && h >= -12) return String.fromCharCode(77 - h);
    return "Z";
}

function pad(n) { return (n < 10 ? "0" : "") + n; }

function format(date) {
    var offset = -date.getTimezoneOffset();
    return pad(date.getDate()) + pad(date.getHours()) + pad(date.getMinutes())
        + zoneLetter(offset) + MONTHS[date.getMonth()] + pad(date.getFullYear() % 100);
}

var WEEKDAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];

function weekday(date) { return WEEKDAYS[date.getDay()]; }

// "01 OCT": never localised, so a French or German session still reads OCT.
function dayMonth(date) { return pad(date.getDate()) + " " + MONTHS[date.getMonth()]; }

// Military date: "01 OCT 2026".
function date(date) { return dayMonth(date) + " " + date.getFullYear(); }
