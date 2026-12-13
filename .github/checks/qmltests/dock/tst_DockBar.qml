import QtQuick
import QtTest
import "../../../../config/quickshell/widgets"

Item {
    id: host
    width: 1200; height: 700

    DockBar {
        id: dock
        anchors.fill: parent
        reducedMotion: true
        windows: [
            { address: "0xa1", app: "Kitty", title: "~/projects" },
            { address: "0xb2", app: "Firefox", title: "A very long page title that has to be cut somewhere" }
        ]
    }

    SignalSpy { id: restored; target: dock; signalName: "restoreRequested" }
    SignalSpy { id: closed; target: dock; signalName: "closeRequested" }
    SignalSpy { id: allSpy; target: dock; signalName: "restoreAllRequested" }
    SignalSpy { id: activated; target: dock; signalName: "activateRequested" }
    SignalSpy { id: moved; target: dock; signalName: "moveRequested" }
    SignalSpy { id: keepSpy; target: dock; signalName: "pinRequested" }
    SignalSpy { id: dropSpy; target: dock; signalName: "unpinRequested" }

    TestCase {
        name: "DockBar"; when: windowShown

        function init() {
            dock.edge = "bottom"
            dock.expanded = false
            dock.windows = [
                { address: "0xa1", app: "Kitty", title: "~/projects" },
                { address: "0xb2", app: "Firefox", title: "A very long page title that has to be cut somewhere" }
            ]
            restored.clear(); closed.clear(); allSpy.clear()
            activated.clear(); moved.clear(); keepSpy.clear(); dropSpy.clear()
            dock.closeMenu()
            mouseMove(dock, 5, 5)                      // the pointer starts away from the strip
            dock.hoverAddress = ""
            wait(20)
        }

        readonly property var mixed: [
            { kind: "pinned", key: "pin:firefox", address: "", app: "Firefox", title: "", state: "closed", count: 0 },
            { kind: "pinned", key: "pin:code", address: "0xc3", app: "Code", title: "main.py", state: "open", count: 2 },
            { kind: "pinned", key: "pin:kitty", address: "0xa1", app: "Kitty", title: "", state: "away", count: 1 },
            { kind: "window", key: "win:0xb2", address: "0xb2", app: "Mpv", title: "movie", state: "away", count: 0 }
        ]
        function open(model) {
            dock.windows = model
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            waitForRendering(dock)                     // the new tiles are laid out on the next frame
            wait(20)
        }
        function centre(name) {
            var t = findChild(dock, name)
            verify(t !== null, name)
            return t.mapToItem(dock, t.width / 2, t.height / 2)
        }
        function rightClick(name) {
            var p = centre(name)
            mouseMove(dock, p.x, p.y)
            mouseClick(dock, p.x, p.y, Qt.RightButton)
        }
        function clickCell(menuCell) {
            var c = findChild(dock, menuCell)
            verify(c !== null, menuCell)
            var q = c.mapToItem(dock, c.width / 2, c.height / 2)
            mouseMove(dock, q.x, q.y)
            mouseClick(dock, q.x, q.y, Qt.LeftButton)
        }

        function test_retracted_it_is_only_a_handle_on_the_edge() {
            var z = dock.hitZone
            compare(z.height, dock.peek)
            compare(z.width, dock.handleLength)
            compare(z.y + z.height, dock.height)           // touching the bottom edge
            compare(z.x, (dock.width - z.width) / 2)       // centred
        }

        function test_expanded_it_shows_the_strip() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            var z = dock.hitZone
            verify(z.height > dock.peek + 30)
            verify(z.width > dock.handleLength)
            compare(z.y + z.height, dock.height)
            verify(findChild(dock, "tile_0xa1") !== null)
            verify(findChild(dock, "tile_0xb2") !== null)
        }

        function test_each_edge_puts_the_zone_against_it() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            dock.edge = "top";   wait(10); compare(dock.hitZone.y, 0)
            dock.edge = "left";  wait(10); compare(dock.hitZone.x, 0); compare(dock.hitZone.y, (dock.height - dock.hitZone.height) / 2)
            dock.edge = "right"; wait(10); compare(dock.hitZone.x + dock.hitZone.width, dock.width)
            compare(dock.horizontal, false)
            dock.edge = "bottom"; wait(10); compare(dock.horizontal, true)
        }

        function test_the_tiles_line_up_along_the_edge() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            var a = findChild(dock, "tile_0xa1"), b = findChild(dock, "tile_0xb2")
            var pa = a.mapToItem(dock, 0, 0), pb = b.mapToItem(dock, 0, 0)
            compare(pa.y, pb.y)                // one row on a horizontal edge
            verify(pb.x > pa.x)
            dock.edge = "left"; wait(10)
            pa = a.mapToItem(dock, 0, 0); pb = b.mapToItem(dock, 0, 0)
            compare(pa.x, pb.x)                // one column on a vertical edge
            verify(pb.y > pa.y)
        }

        function test_clicking_a_tile_restores_it_and_middle_click_closes_it() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            var b = findChild(dock, "tile_0xb2")
            var p = b.mapToItem(dock, 20, 20)
            mouseMove(dock, p.x, p.y)
            mouseClick(dock, p.x, p.y, Qt.LeftButton)
            compare(restored.count, 1)
            compare(restored.signalArguments[0][0], "0xb2")
            mouseClick(dock, p.x, p.y, Qt.MiddleButton)
            compare(closed.count, 1)
            compare(closed.signalArguments[0][0], "0xb2")
        }

        function test_the_close_button_closes_without_restoring() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            var a = findChild(dock, "tile_0xa1")
            var p = a.mapToItem(dock, 10, 20)
            mouseMove(dock, p.x, p.y)              // hover makes the close button appear
            var c = findChild(dock, "close_0xa1")
            verify(c.visible)
            var q = c.mapToItem(dock, c.width / 2, c.height / 2)
            mouseMove(dock, q.x, q.y)
            mouseClick(dock, q.x, q.y, Qt.LeftButton)
            compare(closed.count, 1)
            compare(closed.signalArguments[0][0], "0xa1")
            compare(restored.count, 0)
        }

        function test_restore_all_only_appears_with_two_or_more() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            var all = findChild(dock, "dockRestoreAll")
            verify(all.visible)
            var p = all.mapToItem(dock, all.width / 2, all.height / 2)
            mouseClick(dock, p.x, p.y, Qt.LeftButton)
            compare(allSpy.count, 1)
            dock.windows = [{ address: "0xa1", app: "Kitty", title: "" }]
            wait(10)
            verify(!findChild(dock, "dockRestoreAll").visible)
        }

        function test_empty_says_so() {
            dock.windows = []
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            verify(findChild(dock, "dockEmpty").visible)
            dock.windows = [{ address: "0xa1", app: "Kitty", title: "" }]
            wait(10)
            verify(!findChild(dock, "dockEmpty").visible)
        }

        function test_many_windows_shrink_to_fit_the_screen() {
            var many = []
            for (var i = 0; i < 14; i++) many.push({ address: "0x" + (100 + i), app: "App" + i, title: "t" })
            dock.windows = many
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            wait(10)
            verify(dock.hitZone.width <= dock.width)
            verify(dock.tileW >= 48)
            var bar = findChild(dock, "dockBar")
            verify(bar.width <= dock.width)
        }

        function test_pointer_over_the_zone_counts_as_hot() {
            compare(dock.hot, false)
            var z = dock.hitZone
            mouseMove(dock, z.x + z.width / 2, z.y + z.height / 2)
            tryCompare(dock, "hot", true)
            mouseMove(dock, 5, 5)
            tryCompare(dock, "hot", false)
        }

        function test_preview_follows_the_hovered_tile_and_stays_on_screen() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            var preview = findChild(dock, "dockPreview")
            verify(preview !== null)
            compare(preview.visible, false)
            dock.hoverAddress = "0xb2"
            tryCompare(dock, "wipe", 1)
            verify(preview.visible)
            verify(preview.x >= 8 && preview.x + preview.width <= dock.width - 8)
            verify(preview.y + preview.height <= dock.hitZone.y)    // above the strip
            dock.hoverAddress = ""
            tryCompare(dock, "wipe", 0)
            compare(preview.visible, false)
        }

        function test_preview_goes_beside_the_strip_on_a_side_edge() {
            dock.edge = "left"
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            dock.hoverAddress = "0xa1"
            tryCompare(dock, "wipe", 1)
            var preview = findChild(dock, "dockPreview")
            verify(preview.x >= dock.hitZone.x + dock.hitZone.width)
        }

        function test_a_window_that_left_the_list_closes_the_preview() {
            dock.expanded = true
            tryCompare(dock, "prog", 1)
            dock.hoverAddress = "0xa1"
            tryCompare(dock, "wipe", 1)
            dock.windows = [{ address: "0xb2", app: "Firefox", title: "x" }]
            tryCompare(dock, "wipe", 0)
        }

        // ── kept applications ──
        function test_a_kept_application_with_no_window_still_has_a_tile() {
            open(mixed)
            verify(findChild(dock, "tile_pin:firefox") !== null)       // no address: the key names it
            verify(findChild(dock, "tile_0xc3") !== null)
            verify(findChild(dock, "tile_0xb2") !== null)
        }
        function test_kept_tiles_carry_a_mark_and_minimized_ones_a_tick() {
            open(mixed)
            verify(findChild(dock, "kept_pin:firefox").visible)
            verify(findChild(dock, "kept_pin:code").visible)
            verify(findChild(dock, "away_pin:kitty").visible)          // kept and minimized
            verify(!findChild(dock, "away_pin:code").visible)          // kept and open
            verify(!findChild(dock, "away_pin:firefox").visible)       // kept and closed
            verify(!findChild(dock, "kept_win:0xb2").visible)          // a plain window has no mark
        }
        function test_the_count_is_the_minimized_windows_only() {
            dock.windows = mixed
            compare(dock.count, 4)
            compare(dock.awayCount, 2)                                  // kitty (kept) and mpv
            compare(dock.showAll, true)
            dock.windows = [mixed[0], mixed[1]]
            compare(dock.awayCount, 0)
            compare(dock.showAll, false)
        }
        function test_a_strip_of_kept_applications_alone_is_not_called_empty() {
            open([mixed[0]])
            verify(!findChild(dock, "dockEmpty").visible)
        }
        function test_a_tile_says_what_the_application_is_doing() {
            compare(dock.subtitle(mixed[0]), "NOT RUNNING")
            compare(dock.subtitle(mixed[1]), "main.py  \u00d72")
            compare(dock.subtitle(mixed[2]), "MINIMIZED")
            compare(dock.subtitle(mixed[3]), "movie")
            compare(dock.subtitle({ kind: "pinned", state: "open", title: "", count: 1 }), "OPEN")
            compare(dock.subtitle({ address: "0x1", title: "plain" }), "plain")     // an old-style entry
        }
        function test_the_hint_follows_the_tile() {
            verify(dock.hint(mixed[3]).indexOf("MIDDLE CLICK CLOSE") >= 0)
            verify(dock.hint(mixed[1]).indexOf("CLICK FOCUS") >= 0)
            verify(dock.hint(mixed[2]).indexOf("CLICK RESTORE") >= 0)
            verify(dock.hint(mixed[1]).indexOf("MIDDLE") < 0)
        }

        // ── what a click does ──
        function test_a_click_on_a_kept_application_asks_to_activate_it_by_key() {
            open(mixed)
            var p = centre("tile_pin:firefox")
            mouseMove(dock, p.x, p.y)
            mouseClick(dock, p.x, p.y, Qt.LeftButton)
            compare(activated.count, 1)
            compare(activated.signalArguments[0][0], "pin:firefox")
            compare(restored.count, 0)
        }
        function test_a_click_on_a_minimized_window_still_restores_it() {
            open(mixed)
            var p = centre("tile_0xb2")
            mouseMove(dock, p.x, p.y)
            mouseClick(dock, p.x, p.y, Qt.LeftButton)
            compare(restored.count, 1)
            compare(restored.signalArguments[0][0], "0xb2")
            compare(activated.count, 0)
        }
        function test_middle_click_closes_only_what_is_minimized() {
            open(mixed)
            var p = centre("tile_pin:firefox")                          // not running
            mouseMove(dock, p.x, p.y); mouseClick(dock, p.x, p.y, Qt.MiddleButton)
            p = centre("tile_0xc3")                                     // open elsewhere
            mouseMove(dock, p.x, p.y); mouseClick(dock, p.x, p.y, Qt.MiddleButton)
            compare(closed.count, 0)
            p = centre("tile_0xa1")                                     // kept and minimized
            mouseMove(dock, p.x, p.y); mouseClick(dock, p.x, p.y, Qt.MiddleButton)
            compare(closed.count, 1)
            compare(closed.signalArguments[0][0], "0xa1")
        }
        function test_no_close_button_on_a_tile_that_has_nothing_to_close() {
            open(mixed)
            var p = centre("tile_0xc3")
            mouseMove(dock, p.x, p.y)
            tryCompare(findChild(dock, "tile_0xc3"), "lit", true)
            verify(!findChild(dock, "close_0xc3").visible)
        }
        function test_a_tile_with_no_window_shows_no_preview() {
            open(mixed)
            var p = centre("tile_pin:firefox")
            mouseMove(dock, p.x, p.y)
            wait(50)
            compare(dock.hoverAddress, "")
            compare(dock.previewShown, false)
        }

        // ── the right-click menu ──
        function test_right_click_opens_the_menu_of_that_tile_only() {
            open(mixed)
            rightClick("tile_0xc3")
            compare(dock.menuKey, "pin:code")
            verify(findChild(dock, "menu_pin:code").visible)
            verify(!findChild(dock, "menu_pin:firefox").visible)
            compare(activated.count, 0)                                 // a right click activates nothing
        }
        function test_right_click_again_closes_the_menu() {
            open(mixed)
            rightClick("tile_0xc3")
            compare(dock.menuKey, "pin:code")
            var p = centre("menu_pin:code")
            mouseClick(dock, p.x, p.y, Qt.RightButton)
            compare(dock.menuKey, "")
        }
        function test_the_menu_opens_on_another_tile_and_leaves_the_first() {
            open(mixed)
            rightClick("tile_0xc3")
            rightClick("tile_0xb2")
            compare(dock.menuKey, "win:0xb2")
            verify(!findChild(dock, "menu_pin:code").visible)
        }
        function test_the_menu_closes_when_the_pointer_leaves_the_strip() {
            open(mixed)
            rightClick("tile_0xc3")
            compare(dock.menuKey, "pin:code")
            mouseMove(dock, 5, 5)
            tryCompare(dock, "hot", false)
            compare(dock.menuKey, "")
        }
        function test_the_menu_closes_when_its_tile_goes() {
            open(mixed)
            rightClick("tile_0xc3")
            dock.windows = [mixed[0], mixed[2], mixed[3]]
            compare(dock.menuKey, "")
        }
        function test_the_menu_stays_when_other_tiles_change() {
            open(mixed)
            rightClick("tile_0xc3")
            dock.windows = [mixed[0], mixed[1]]
            compare(dock.menuKey, "pin:code")
        }
        function test_the_menu_hides_the_preview() {
            open(mixed)
            dock.hoverAddress = "0xc3"
            tryCompare(dock, "wipe", 1)
            dock.menuKey = "pin:code"
            tryCompare(dock, "wipe", 0)
        }
        function test_the_arrows_move_a_tile_by_one_place() {
            open(mixed)
            rightClick("tile_0xc3")                                     // second of four
            clickCell("menu_later_pin:code")
            compare(moved.count, 1)
            compare(moved.signalArguments[0][0], "pin:code")
            compare(moved.signalArguments[0][1], 1)
            compare(dock.menuKey, "")                                   // the menu closes after an action
            rightClick("tile_0xc3")
            clickCell("menu_earlier_pin:code")
            compare(moved.count, 2)
            compare(moved.signalArguments[1][1], -1)
        }
        function test_the_first_tile_cannot_move_earlier_nor_the_last_later() {
            open(mixed)
            rightClick("tile_pin:firefox")
            clickCell("menu_earlier_pin:firefox")
            compare(moved.count, 0)
            compare(dock.menuKey, "pin:firefox")                        // still open: nothing happened
            clickCell("menu_later_pin:firefox")
            compare(moved.count, 1)
            rightClick("tile_0xb2")
            clickCell("menu_later_win:0xb2")
            compare(moved.count, 1)
        }
        function test_the_pin_cell_keeps_a_window_and_drops_a_kept_application() {
            open(mixed)
            rightClick("tile_0xb2")
            clickCell("menu_pin_win:0xb2")
            compare(keepSpy.count, 1)
            compare(keepSpy.signalArguments[0][0], "0xb2")
            compare(dropSpy.count, 0)
            rightClick("tile_0xc3")
            clickCell("menu_pin_pin:code")
            compare(dropSpy.count, 1)
            compare(dropSpy.signalArguments[0][0], "pin:code")
            compare(keepSpy.count, 1)
        }
        function test_a_click_beside_the_menu_cells_does_nothing_but_close_it() {
            open(mixed)
            rightClick("tile_0xc3")
            var m = findChild(dock, "menu_pin:code")
            var q = m.mapToItem(dock, 1, 1)                             // the border, outside every cell
            mouseClick(dock, q.x, q.y, Qt.LeftButton)
            compare(moved.count + keepSpy.count + dropSpy.count + activated.count + restored.count, 0)
        }
        function test_menu_symbols_follow_the_edge() {
            open(mixed)
            rightClick("tile_0xc3")
            var earlier = findChild(dock, "menu_earlier_pin:code")
            verify(earlier !== null)
            dock.edge = "left"; wait(10)
            verify(dock.horizontal === false)
            verify(findChild(dock, "menu_earlier_pin:code") !== null)
        }
        function test_old_style_entries_without_a_kind_still_work() {
            open([{ address: "0xa1", app: "Kitty", title: "~" }])
            rightClick("tile_0xa1")
            compare(dock.menuKey, "win:0xa1")
            clickCell("menu_pin_win:0xa1")
            compare(keepSpy.signalArguments[0][0], "0xa1")
        }
    }
}
