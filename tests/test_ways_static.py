"""The ways of a project read from its code (divide.run.ways), never run."""

from __future__ import annotations

from divide.run import ways


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_patterns_as_ways_parses_them():
    assert ways.parse_pattern("get://contact") == (["GET"], "contact/")
    assert ways.parse_pattern("post-put://api/{id}") == (["POST", "PUT"], "api/{id}")
    assert ways.parse_pattern("/home") == ([ways.ANY], "/home")
    assert ways.parse_pattern("*") == (["*"], "/")


def test_listen_calls_with_closures_ids_and_rules(tmp_path):
    write(tmp_path, "index.php", '''<?php
use divengine\\ways;

ways::listen("get://home", function ($data) {
    echo "Hello";
}, "home");
ways::listen('/about', "home@About", [ways::PROPERTY_ID => 'about', 'rules' => ['is-admin', 'logged']]);
\\divengine\\ways::listen("/x", fn() => 1, ['id' => 'x', 'rules' => 'only']);
ways::hook(DIV_WAYS_BEFORE_RUN, "home", function ($d) { return $d; });
ways::rule("is-admin", function () { return true; });
''')
    index = ways.scan(tmp_path)
    home, about, x = index.ways
    assert (home.pattern, home.methods, home.controller, home.id, home.line) == ("get://home", ["GET"], "closure", "home", 4)
    assert (home.target_file, home.target_line) == ("index.php", 4)
    assert (about.controller, about.id, about.rules, about.methods) == ("home@About", "about", ["is-admin", "logged"], [ways.ANY])
    assert (x.controller, x.id, x.rules) == ("closure", "x", ["only"])
    assert [(h.moment, h.controller, h.line) for h in index.hooks] == [("before run", "home", 9)]
    assert [(r.name, r.line) for r in index.rules] == [("is-admin", 10)]
    assert index.uses_ways


def test_an_alias_and_a_computed_pattern(tmp_path):
    write(tmp_path, "routes.php", '''<?php
use divengine\\ways as W;
use other\\ways as NotThis;

W::listen($prefix . "/x", 'handler');
NotThis::listen("/no", 'nope');
''')
    (way,) = [w for w in ways.scan(tmp_path).ways if w.pattern != "/no"]
    assert way.dynamic and way.pattern == '$prefix . "/x"' and way.controller == "handler"


def test_a_comment_controller_and_its_register(tmp_path):
    write(tmp_path, "app/control/Home.php", '''<?php
namespace App;

#id = home
#listen = /home
#rules = logged

class Home
{
    public static function Run() { echo "Hello"; }

    #listen@Contact = get://contact
    #listen@Contact = post://contact
    #rules@Contact = human
    public static function Contact() { echo "Contact"; }
}
''')
    write(tmp_path, "index.php", '''<?php
use divengine\\ways;
ways::register("app/control/Home.php");
ways::listen("/about", "home@About");
ways::listen("/run", "home");
ways::bootstrap("_url", "home");
''')
    index = ways.scan(tmp_path)
    (controller,) = index.controllers
    assert (controller.id, controller.class_name, controller.file, controller.line) == ("home", "App\\Home", "app/control/Home.php", 4)
    assert controller.registered == [("index.php", 3)]
    assert index.registers[0].controller == "home"
    by = {(w.pattern, w.controller): w for w in index.ways}
    run = by[("/home", "home")]
    assert (run.source, run.rules, run.target_line) == ("comment", ["logged"], 10)
    get, post = by[("get://contact", "home@Contact")], by[("post://contact", "home@Contact")]
    assert get.rules == ["human"] and get.target_line == post.target_line == 15
    about = by[("/about", "home@About")]
    assert about.target_file == "app/control/Home.php" and about.target_line is None  # no About method
    assert by[("/run", "home")].target_line == 10


def test_vendor_and_files_without_ways_are_left_out(tmp_path):
    write(tmp_path, "vendor/divengine/ways/src/ways.php", '<?php ways::listen("/lib", "x");')
    write(tmp_path, "plain.php", "<?php echo 1;")
    index = ways.scan(tmp_path)
    assert not index.uses_ways


# -- Tools > Ways ------------------------------------------------------------------------------------

async def test_the_ways_window_lists_and_goes_to_the_code(tmp_path):
    import waiting
    from divide.app import Divide

    write(tmp_path, "app/control/Home.php", "<?php\n#id = home\n#listen = /home\n\nclass Home\n{\n"
          "    public static function Run() { echo 1; }\n\n    #listen@Contact = get://contact\n"
          "    public static function Contact() { echo 2; }\n}\n")
    write(tmp_path, "index.php", '<?php\nuse divengine\\ways;\nways::register("app/control/Home.php");\n'
          'ways::listen("/hi", function () {\n    echo "hi";\n});\nways::rule("logged", fn() => true);\n')
    app = Divide(tmp_path, [])
    async with app.run_test(size=(120, 40)) as pilot:
        # the project window opens as the app starts (late on Windows): Ways goes on top of it, not under
        await waiting.until(pilot, lambda: app.project_window() is not None, what="the project window")
        window = await app.open_ways()
        await waiting.until(pilot, lambda: app.active_window() is window, what="the Ways window on top")
        assert window.title == "Ways: 3"
        await waiting.until(pilot, lambda: window.frame is not None and window.frame.title == "Ways: 3",
                            what="the title on the frame")
        assert window.lines == [
            "Ways (3)",
            "  any    /hi  -> closure",
            "  any    /home  -> home",
            "  GET    get://contact  -> home@Contact",
            "Controllers (1)",
            "  home  Home  app/control/Home.php  (index.php:3)",
            "Rules (1)",
            "  logged  index.php:7",
        ]
        window.ways_tree.cursor_line = 3
        await pilot.press("enter")
        await waiting.until(pilot, lambda: app.active_editor() is not None, what="the controller's file")
        editor = app.active_editor()
        assert editor.path == (tmp_path / "app/control/Home.php").resolve()
        assert editor.editor.cursor_location[0] == 9  # public static function Contact(), line 10
