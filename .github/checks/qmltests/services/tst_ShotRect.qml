import QtQuick
import QtTest
import "../../../../config/quickshell/services/ShotRect.js" as ShotRect

TestCase {
    name: "ShotRect"

    function test_the_rectangle_ignores_the_direction_of_the_drag() {
        compare(JSON.stringify(ShotRect.rect(10, 20, 110, 70)), JSON.stringify({ x: 10, y: 20, w: 100, h: 50 }))
        compare(JSON.stringify(ShotRect.rect(110, 70, 10, 20)), JSON.stringify({ x: 10, y: 20, w: 100, h: 50 }))
        compare(JSON.stringify(ShotRect.rect(110, 20, 10, 70)), JSON.stringify({ x: 10, y: 20, w: 100, h: 50 }))
    }
    function test_the_selection_stays_on_the_screen() {
        var r = ShotRect.clamp({ x: -20, y: 90, w: 200, h: 100 }, 150, 150)
        compare(JSON.stringify(r), JSON.stringify({ x: 0, y: 90, w: 150, h: 60 }))
        var gone = ShotRect.clamp({ x: 300, y: 300, w: 10, h: 10 }, 150, 150)
        compare(gone.w, 0)
        compare(gone.h, 0)
    }
    function test_a_click_is_not_a_selection() {
        compare(ShotRect.usable({ x: 0, y: 0, w: 3, h: 50 }), false)
        compare(ShotRect.usable({ x: 0, y: 0, w: 50, h: 3 }), false)
        compare(ShotRect.usable({ x: 0, y: 0, w: 4, h: 4 }), true)
        compare(ShotRect.usable(null), false)
    }
    function test_a_scaled_screen_gives_picture_pixels() {
        var p = ShotRect.physical({ x: 10, y: 20, w: 100, h: 50 }, 2)
        compare(JSON.stringify(p), JSON.stringify({ x: 20, y: 40, w: 200, h: 100 }))
    }
    function test_fractional_scales_round_the_edges_not_the_sizes() {
        var a = ShotRect.physical({ x: 0, y: 0, w: 10, h: 10 }, 1.25)
        var b = ShotRect.physical({ x: 10, y: 0, w: 10, h: 10 }, 1.25)
        compare(a.x + a.w, b.x)           // they touch: no gap, no overlap
    }
    function test_the_label_shows_the_position_then_the_size() {
        compare(ShotRect.label(1204, 633, null), "X 1204  Y  633")
        compare(ShotRect.label(5, 7, { x: 0, y: 0, w: 0, h: 0 }), "X    5  Y    7")
        compare(ShotRect.label(0, 0, { x: 0, y: 0, w: 640, h: 360 }), "W  640  H  360")
    }
    function test_the_mode_switches_between_region_and_text() {
        compare(ShotRect.nextMode("region"), "text")
        compare(ShotRect.nextMode("text"), "region")
        compare(ShotRect.modeTitle("text"), "TEXT")
        compare(ShotRect.modeTitle("region"), "REGION")
    }
    function test_the_label_changes_side_near_an_edge() {
        var p = ShotRect.labelPosition(100, 100, 120, 20, 1920, 1080, 14)
        compare(p.x, 114); compare(p.y, 114)
        var q = ShotRect.labelPosition(1900, 1070, 120, 20, 1920, 1080, 14)
        compare(q.x, 1900 - 14 - 120); compare(q.y, 1070 - 14 - 20)
        var r = ShotRect.labelPosition(5, 5, 120, 20, 100, 100, 14)
        compare(r.x >= 0, true)
    }
}
