import QtQuick
import QtTest
import Quickshell
import "../../../../config/quickshell/components" as Parts

Item {
    id: host
    width: 100; height: 100
    property int builds: 0
    property int toggles: 0
    property int shows: 0

    Component {
        id: fake
        QtObject {
            Component.onCompleted: host.builds++
            function toggle() { host.toggles++ }
            function show() { host.shows++ }
        }
    }

    TestCase {
        name: "LazyPanel"; when: windowShown

        function init() {
            host.builds = 0; host.toggles = 0; host.shows = 0
        }

        function make(mode, delay) {
            return Qt.createQmlObject('import QtQuick; import Quickshell; import "../../../../config/quickshell/components" as Parts; '
                + 'Parts.LazyPanel { mode: "' + mode + '"; preloadDelay: ' + delay + '; panel: fake }', host, "lazy-test")
        }

        function test_on_demand_nothing_is_built_until_it_is_asked_for() {
            var p = make("demand", 30)
            compare(p.built, false)
            wait(150)
            compare(p.built, false)                        // on demand never builds in the background
            compare(host.builds, 0)
            p.destroy()
        }
        function test_the_first_request_builds_the_panel_and_is_not_lost() {
            var p = make("demand", 0)
            verify(p.call("toggle"))
            compare(p.built, true)
            compare(host.builds, 1)
            compare(host.toggles, 1)
            p.destroy()
        }
        function test_later_requests_reuse_the_same_panel() {
            var p = make("demand", 0)
            p.call("toggle")
            var first = p.item
            p.call("toggle")
            p.call("show")
            compare(p.item, first)
            compare(host.builds, 1)
            compare(host.toggles, 2)
            compare(host.shows, 1)
            p.destroy()
        }
        function test_a_function_the_panel_does_not_have_is_refused_quietly() {
            var p = make("demand", 0)
            ignoreWarning(/LazyPanel: the panel has no function nothing/)
            compare(p.call("nothing"), false)
            compare(p.built, true)                         // it is built anyway: the next call needs it
            compare(host.toggles, 0)
            p.destroy()
        }
        function test_eager_builds_at_start() {
            var p = make("eager", 0)
            compare(p.built, true)
            compare(host.builds, 1)
            p.destroy()
        }
        function test_eager_requests_work_at_once() {
            var p = make("eager", 0)
            verify(p.call("toggle"))
            compare(host.toggles, 1)
            compare(host.builds, 1)
            p.destroy()
        }
        function test_in_the_background_the_panel_arrives_by_itself() {
            var p = make("background", 40)
            compare(p.built, false)
            tryCompare(p, "built", true, 2000)
            p.destroy()
        }
        function test_asked_before_the_background_build_it_is_built_once_and_at_once() {
            var p = make("background", 150)
            var count = host.builds
            verify(p.call("toggle"))
            compare(p.built, true)
            compare(host.builds, count + 1)
            wait(300)                                      // the timer was waiting: it must not build again
            compare(host.builds, count + 1)
            p.destroy()
        }
        function test_the_background_preload_does_not_run_when_it_is_already_built() {
            var p = make("background", 60)
            var count = host.builds
            p.call("show")
            wait(200)
            compare(host.builds, count + 1)
            p.destroy()
        }
        function test_the_panel_is_the_same_object_before_and_after_the_preload() {
            var p = make("background", 50)
            p.call("toggle")
            var item = p.item
            wait(200)
            compare(p.item, item)
            p.destroy()
        }
    }
}
