import QtQuick
import QtTest
import "../../../../config/quickshell/services/AppSearch.js" as Search

TestCase {
    name: "AppSearch"

    function app(name, extra) {
        var a = { id: name.toLowerCase().replace(/ /g, "-"), name: name, cat: "other", frecency: 0,
                  nameF: Search.fold(name), genericF: "", keywordsF: "", commentF: "", idF: Search.fold(name).replace(/ /g, "-") }
        for (var k in extra) a[k] = extra[k]
        return a
    }
    function names(list) { return list.map(function(a) { return a.name }) }

    readonly property var sample: [
        app("Firefox", { generic: "Web Browser", genericF: "web browser", keywordsF: "internet www", cat: "net" }),
        app("Files", { genericF: "file manager", cat: "sys" }),
        app("Visual Studio Code", { genericF: "text editor", cat: "dev" }),
        app("Kitty", { genericF: "terminal", keywordsF: "console shell", cat: "sys" }),
        app("LibreOffice Writer", { genericF: "word processor", cat: "office" }),
        app("Éditeur de texte", { nameF: "editeur de texte", cat: "dev" }),
        app("Calculator", { commentF: "perform arithmetic and scientific calculations" })
    ]

    function test_fold_removes_accents_and_case() {
        compare(Search.fold("Éditeur Çà"), "editeur ca")
    }

    function test_no_query_lists_by_use_then_name() {
        var apps = [app("Zed", { frecency: 0 }), app("Alpha", { frecency: 0 }), app("Mid", { frecency: 3 })]
        compare(names(Search.rank(apps, "", "all")), ["Mid", "Alpha", "Zed"])
    }

    function test_prefix_beats_substring() {
        var apps = [app("Campfire"), app("Wireshark"), app("Firefox")]
        compare(names(Search.rank(apps, "fire", "all"))[0], "Firefox")
    }

    function test_exact_name_comes_first() {
        var apps = [app("Files Plus"), app("Files")]
        compare(names(Search.rank(apps, "files", "all"))[0], "Files")
    }

    function test_word_start_beats_inside_a_word() {
        var apps = [app("Mixtape"), app("Audio Tape")]
        compare(names(Search.rank(apps, "tape", "all"))[0], "Audio Tape")
    }

    function test_generic_name_and_keywords_are_searched() {
        compare(names(Search.rank(sample, "browser", "all")), ["Firefox"])
        compare(names(Search.rank(sample, "internet", "all")), ["Firefox"])
        compare(names(Search.rank(sample, "console", "all")), ["Kitty"])
        compare(names(Search.rank(sample, "arithmetic", "all")), ["Calculator"])
    }

    function test_accents_do_not_matter_either_way() {
        compare(names(Search.rank(sample, "éditeur", "all"))[0], "Éditeur de texte")
        compare(names(Search.rank(sample, "editeur", "all"))[0], "Éditeur de texte")
    }

    function test_every_word_must_match() {
        compare(names(Search.rank(sample, "libre writer", "all")), ["LibreOffice Writer"])
        compare(Search.rank(sample, "libre calculator", "all").length, 0)
    }

    function test_initials_find_multi_word_names() {
        compare(names(Search.rank(sample, "vsc", "all")), ["Visual Studio Code"])
        compare(names(Search.rank(sample, "lw", "all"))[0], "LibreOffice Writer")
    }

    function test_letters_in_order_find_a_typo_free_shortcut() {
        compare(names(Search.rank(sample, "ffx", "all")), ["Firefox"])
        compare(Search.rank(sample, "xfq", "all").length, 0)
    }

    function test_category_limits_the_list() {
        compare(names(Search.rank(sample, "", "dev")).sort(), ["Visual Studio Code", "Éditeur de texte"])
        compare(Search.rank(sample, "fire", "dev").length, 0)
    }

    function test_use_breaks_ties_but_does_not_beat_a_better_match() {
        var apps = [app("Fireball", { frecency: 0 }), app("Firewall", { frecency: 5 }), app("Hot Fire", { frecency: 50 })]
        compare(names(Search.rank(apps, "fire", "all")), ["Firewall", "Fireball", "Hot Fire"])
    }

    function test_blank_and_odd_queries_do_not_throw() {
        compare(Search.rank(sample, "   ", "all").length, sample.length)
        compare(Search.rank(sample, "((", "all").length, 0)
        compare(Search.rank([], "x", "all").length, 0)
    }

    function test_pinned_apps_come_first_in_their_order_without_a_query() {
        var apps = [app("Alpha", { frecency: 9 }), app("Beta", { pinned: 1 }), app("Gamma", { pinned: 0 }), app("Delta")]
        compare(names(Search.rank(apps, "", "all")), ["Gamma", "Beta", "Alpha", "Delta"])
        compare(names(Search.rank(apps, "", "pinned")), ["Gamma", "Beta"])
        // A query keeps the best match first, pinned or not.
        compare(names(Search.rank(apps, "alpha", "all"))[0], "Alpha")
    }

    function test_hidden_apps_show_only_in_the_hidden_list() {
        var apps = [app("Alpha"), app("Beta", { hidden: true }), app("Gamma", { hidden: true })]
        compare(names(Search.rank(apps, "", "all")), ["Alpha"])
        compare(names(Search.rank(apps, "beta", "all")), [])
        compare(names(Search.rank(apps, "", "other")), ["Alpha"])
        compare(names(Search.rank(apps, "", "pinned")), [])
        compare(names(Search.rank(apps, "", "hidden")), ["Beta", "Gamma"])
        compare(names(Search.rank(apps, "gam", "hidden")), ["Gamma"])
    }

    function test_recent_is_the_last_started_newest_first_and_limited() {
        var apps = [app("Old", { last: 10 }), app("New", { last: 30 }), app("Never"), app("Mid", { last: 20 }),
                    app("Gone", { last: 99, hidden: true })]
        compare(names(Search.rank(apps, "", "recent")), ["New", "Mid", "Old"])
        var many = []
        for (var i = 0; i < 20; i++) many.push(app("App " + i, { last: i + 1 }))
        compare(Search.rank(many, "", "recent").length, Search.RECENT_LIMIT)
        compare(Search.rank(many, "", "recent")[0].name, "App 19")
    }
}
