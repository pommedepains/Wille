import QtQuick
import QtTest
import "../../../../config/quickshell/services/Parse.js" as Parse

TestCase {
    name: "Parse"

    // nmcli -t escapes ":" and "\" inside a field.
    function test_plain_fields_split_on_colons() {
        compare(Parse.splitTerse("*:Home:80:WPA2"), ["*", "Home", "80", "WPA2"])
    }
    function test_an_escaped_colon_stays_in_the_ssid() {
        compare(Parse.splitTerse("*:Home\\:5G:80:WPA2"), ["*", "Home:5G", "80", "WPA2"])
    }
    function test_an_escaped_backslash_is_one_backslash() {
        compare(Parse.splitTerse(" :a\\\\b:10:"), [" ", "a\\b", "10", ""])
    }
    function test_empty_fields_are_kept() {
        compare(Parse.splitTerse(":Open:55:"), ["", "Open", "55", ""])
    }

    function test_bluetooth_line() {
        var d = Parse.parseBluetoothLine("40:58:99:3D:58:97|G735 Gaming Headset|yes|yes|yes")
        compare(d.mac, "40:58:99:3D:58:97")
        compare(d.name, "G735 Gaming Headset")
        compare(d.connected, true)
        compare(d.paired, true)
        compare(d.trusted, true)
    }
    function test_bluetooth_name_with_a_pipe() {
        var d = Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|Left|Right|no|yes|no")
        compare(d.name, "Left|Right")
        compare(d.connected, false)
        compare(d.paired, true)
        compare(d.trusted, false)
    }
    function test_bluetooth_unnamed_device_shows_its_address() {
        compare(Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF||no|no|no").name, "AA:BB:CC:DD:EE:FF")
    }
    function test_bluetooth_rejects_junk() {
        compare(Parse.parseBluetoothLine("not a device"), null)
        compare(Parse.parseBluetoothLine("x; rm -rf ~|name|yes|yes|yes"), null)
    }

    function test_shell_quote_neutralises_a_quote() {
        compare(Parse.shellQuote("alsa_output.pci"), "'alsa_output.pci'")
        compare(Parse.shellQuote("a'b; reboot #"), "'a'\\''b; reboot #'")
    }

    function test_same_name_devices_are_merged_into_one() {
        var list = [
            { mac: "AA:AA:AA:AA:AA:01", name: "WH-1000XM4", connected: false, paired: true,  trusted: true },
            { mac: "AA:AA:AA:AA:AA:02", name: "wh-1000xm4 ", connected: true,  paired: false, trusted: false },
            { mac: "AA:AA:AA:AA:AA:03", name: "Keyboard",    connected: false, paired: false, trusted: false },
            { mac: "AA:AA:AA:AA:AA:04", name: "AA:AA:AA:AA:AA:04", connected: false, paired: false, trusted: false },
            { mac: "AA:AA:AA:AA:AA:05", name: "AA:AA:AA:AA:AA:05", connected: false, paired: false, trusted: false }
        ]
        var merged = Parse.mergeBluetoothDevices(list)
        compare(merged.length, 4)                       // the nameless ones stay apart
        compare(merged[0].mac, "AA:AA:AA:AA:AA:02")     // act on the linked address
        compare(merged[0].connected, true)
        compare(merged[0].paired, true)
        compare(merged[0].trusted, true)
        compare(merged[0].macs.join(","), "AA:AA:AA:AA:AA:01,AA:AA:AA:AA:AA:02")
        compare(merged[1].name, "Keyboard")
    }

    function test_merging_prefers_a_paired_address_over_a_new_one() {
        var merged = Parse.mergeBluetoothDevices([
            { mac: "B1", name: "Mouse", connected: false, paired: false, trusted: false },
            { mac: "B2", name: "Mouse", connected: false, paired: true,  trusted: false }
        ])
        compare(merged.length, 1)
        compare(merged[0].mac, "B2")
        compare(merged[0].paired, true)
        compare(merged[0].connected, false)
    }

    function test_the_battery_is_read() {
        var d = Parse.parseBluetoothLine("40:58:99:3D:58:97|G735 Gaming Headset|yes|yes|yes|80")
        compare(d.name, "G735 Gaming Headset")
        compare(d.connected, true)
        compare(d.trusted, true)
        compare(d.battery, 80)
    }
    function test_an_empty_battery_means_unknown() {
        var d = Parse.parseBluetoothLine("40:58:99:3D:58:97|Keyboard|no|yes|no|")
        compare(d.name, "Keyboard")
        compare(d.paired, true)
        compare(d.battery, -1)
    }
    function test_zero_and_full_are_real_levels() {
        compare(Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|A|yes|yes|yes|0").battery, 0)
        compare(Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|A|yes|yes|yes|100").battery, 100)
    }
    function test_a_level_out_of_range_or_not_a_number_is_unknown() {
        compare(Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|A|yes|yes|yes|101").battery, -1)
        compare(Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|A|yes|yes|yes|high").battery, -1)
    }
    function test_a_name_with_a_pipe_and_a_battery() {
        var d = Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|Left|Right|no|yes|no|42")
        compare(d.name, "Left|Right")
        compare(d.paired, true)
        compare(d.battery, 42)
    }
    function test_a_line_without_the_battery_field_still_reads() {
        var d = Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|Mouse|yes|yes|no")
        compare(d.name, "Mouse")
        compare(d.connected, true)
        compare(d.battery, -1)
    }
    function test_a_short_line_is_refused() {
        compare(Parse.parseBluetoothLine("AA:BB:CC:DD:EE:FF|yes|yes|"), null)
    }
    function test_the_merged_device_shows_the_level_of_its_linked_entry() {
        var merged = Parse.mergeBluetoothDevices([
            { mac: "C1", name: "Buds", connected: false, paired: true, trusted: true, battery: -1 },
            { mac: "C2", name: "Buds", connected: true,  paired: true, trusted: true, battery: 64 }
        ])
        compare(merged.length, 1)
        compare(merged[0].battery, 64)
    }
    function test_a_device_that_is_not_linked_shows_no_level() {
        var merged = Parse.mergeBluetoothDevices([
            { mac: "D1", name: "Buds", connected: false, paired: true, trusted: true, battery: 30 }
        ])
        compare(merged[0].battery, -1)
    }
    function test_entries_without_a_battery_field_merge_fine() {
        var merged = Parse.mergeBluetoothDevices([
            { mac: "E1", name: "Old", connected: true, paired: true, trusted: true }
        ])
        compare(merged[0].battery, -1)
    }
}
