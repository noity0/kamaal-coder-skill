import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "kamaal-coder", "scripts")


def run(name, folder, *args, env=None):
    done = subprocess.run([sys.executable, os.path.join(SCRIPTS, name), *args], cwd=folder,
                          capture_output=True, text=True, check=False,
                          env=None if env is None else {**os.environ, **env})
    return done.returncode, done.stdout + done.stderr


def make_project(files):
    folder = tempfile.mkdtemp()
    for path, text in files.items():
        full = os.path.join(folder, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as handle:
            handle.write(text)
    return folder


def quality(files, *flags):
    folder = make_project(files)
    try:
        return run("quality.py", folder, folder, *flags)
    finally:
        shutil.rmtree(folder)


def many_ifs(count):
    body = "".join(f"    if x == {n}:\n        return {n}\n" for n in range(count))
    return f"def f(x):\n    '''doc'''\n{body}    return 0\n"


class QualityErrorTests(unittest.TestCase):
    def assert_error(self, source, rule):
        code, out = quality({"a.py": source})
        self.assertEqual(code, 1, out)
        self.assertIn(rule, out)

    def test_clean_code_passes(self):
        code, out = quality({"a.py": "def add(a, b):\n    return a + b\n"})
        self.assertEqual(code, 0, out)

    def test_bare_except(self):
        self.assert_error("try:\n    x = 1\nexcept:\n    x = 2\n", "bare-except")

    def test_bare_except_that_reraises_is_fine(self):
        code, out = quality({"a.py": "try:\n    x = 1\nexcept:\n    raise\n"})
        self.assertEqual(code, 0, out)

    def test_swallowed_exception(self):
        self.assert_error("try:\n    x = 1\nexcept Exception:\n    pass\n", "swallowed-error")

    def test_mutable_default(self):
        self.assert_error("def f(items=[]):\n    return items\n", "mutable-default")

    def test_eval(self):
        self.assert_error("def f(s):\n    return eval(s)\n", "eval")

    def test_shell_true(self):
        source = "import subprocess\nsubprocess.run('ls', shell=True)\n"
        self.assert_error(source, "shell-command")

    def test_os_system(self):
        self.assert_error("import os\nos.system('ls')\n", "shell-command")

    def test_leftover_debugger(self):
        self.assert_error("import pdb\n", "debugger-left")

    def test_syntax_error(self):
        self.assert_error("def broken(:\n", "syntax")

    def test_javascript_errors(self):
        for text, rule in (("eval(input);\n", "eval"), ("try { f(); } catch (e) {}\n", "swallowed"),
                           ("debugger;\n", "debugger-left")):
            with self.subTest(rule=rule):
                code, out = quality({"a.js": text})
                self.assertEqual(code, 1, out)
                self.assertIn(rule, out)


class QualityWarningTests(unittest.TestCase):
    def warning(self, source, rule, flags=()):
        code, out = quality({"a.py": source}, *flags)
        self.assertIn(rule, out)
        return code

    def test_warning_does_not_fail_but_strict_does(self):
        source = "def f(a, b, c, d, e, f, g):\n    return a\n"
        self.assertEqual(self.warning(source, "many-params"), 0)
        self.assertEqual(self.warning(source, "many-params", ["--strict"]), 1)

    def test_long_function(self):
        body = "".join(f"    x{n} = {n}\n" for n in range(60))
        self.warning(f"def f():\n    '''doc'''\n{body}", "long-function")

    def test_complex_function(self):
        self.warning(many_ifs(12), "complex")

    def test_elif_chain_is_not_deep_nesting(self):
        code, out = quality({"a.py": many_ifs(8).replace("    if x", "    elif x", 1)})
        self.assertNotIn("deep-nesting", out)

    def test_deep_nesting(self):
        source = ("def f(a):\n    '''doc'''\n    for i in a:\n        if i:\n"
                  "            while i:\n                with open(i):\n"
                  "                    if i:\n                        return 1\n")
        self.warning(source, "deep-nesting")

    def test_nested_function_is_not_counted_twice(self):
        inner = many_ifs(12).replace("\n", "\n    ").rstrip() + "\n"
        source = "def outer():\n    '''doc'''\n    " + inner + "    return f\n"
        _, out = quality({"a.py": source})
        self.assertEqual(out.count(" complex: "), 1, out)
        self.assertIn("a.py:3:", out)

    def test_specific_empty_handler_is_only_a_warning(self):
        source = "try:\n    x = 1\nexcept KeyError:\n    pass\n"
        self.assertEqual(self.warning(source, "empty-handler"), 0)

    def test_none_compare(self):
        self.warning("x = 1\nif x == None:\n    pass\n", "none-compare")

    def test_missing_docstring_on_long_public_function(self):
        body = "".join(f"    x{n} = {n}\n" for n in range(20))
        self.warning(f"def public():\n{body}", "no-docstring")

    def test_test_files_need_no_docstring(self):
        body = "".join(f"    x{n} = {n}\n" for n in range(20))
        _, out = quality({"test_a.py": f"def test_long():\n{body}"})
        self.assertNotIn("no-docstring", out)

    def test_javascript_warnings(self):
        code, out = quality({"a.js": "var x = 1;\nconsole.log(x == 2);\n"})
        self.assertEqual(code, 0, out)
        for rule in ("var", "debug-print", "loose-equality"):
            self.assertIn(rule, out)


class QualityOtherTests(unittest.TestCase):
    def test_ignore_marker_is_listed(self):
        code, out = quality({"a.py": "def f(s):\n    return eval(s)  # kamaal:ignore\n"})
        self.assertEqual(code, 0, out)
        self.assertIn("ignored eval", out)

    def test_nothing_to_check(self):
        code, out = quality({"notes.txt": "hello\n"})
        self.assertEqual(code, 2, out)
        self.assertIn("NOT CHECKED", out)

    @unittest.skipUnless(shutil.which("ruff"), "ruff not installed")
    def test_ruff_failure_fails_the_gate(self):
        code, out = quality({"a.py": "import os\n"})
        self.assertEqual(code, 1, out)
        self.assertIn("[FAIL] ruff", out)


class DebugRunTests(unittest.TestCase):
    def setUp(self):
        self.folder = make_project({
            "boom.py": "def f():\n    x = {}\n    return x['missing']\n\nf()\n",
            "ok.py": "print('fine')\n",
            "flaky.py": ("import os, sys\nn = int(open('n').read()) if os.path.exists('n') else 0\n"
                         "open('n', 'w').write(str(n + 1))\nsys.exit(n % 2)\n"),
            "count.py": ("import os\nn = int(open('n').read()) if os.path.exists('n') else 0\n"
                         "open('n', 'w').write(str(n + 1))\nraise ValueError(f'bad value {n}')\n"),
            "mode.py": "import sys\nsys.exit(0 if open('mode').read() == 'pass' else 1)\n",
        })
        self.addCleanup(shutil.rmtree, self.folder)

    def debug(self, *args):
        log = os.path.join(self.folder, "log.json")
        return run("debug.py", self.folder, args[0], "--log", log, *args[1:])

    def test_pass(self):
        code, out = self.debug("run", "--", sys.executable, "ok.py")
        self.assertEqual(code, 0, out)
        self.assertIn("PASS", out)

    def test_failure_shows_error_source_and_hint(self):
        code, out = self.debug("run", "--", sys.executable, "boom.py")
        self.assertEqual(code, 1, out)
        self.assertIn("ERROR: KeyError: 'missing'", out)
        self.assertIn(">    3      return x['missing']", out)
        self.assertIn("HINT: A lookup missed", out)

    def test_flaky_is_detected(self):
        code, out = self.debug("run", "--repeat", "2", "--", sys.executable, "flaky.py")
        self.assertEqual(code, 4, out)
        self.assertIn("FLAKY", out)

    def test_same_failure_three_times_means_stop(self):
        args = ("run", "--", sys.executable, "count.py")
        codes = [self.debug(*args)[0] for _ in range(3)]
        self.assertEqual(codes, [1, 1, 3])

    def test_a_pass_resets_the_streak(self):
        args = ("run", "--", sys.executable, "mode.py")
        mode = os.path.join(self.folder, "mode")
        codes = []
        for state in ("fail", "fail", "pass", "fail"):
            with open(mode, "w", encoding="utf-8") as handle:
                handle.write(state)
            codes.append(self.debug(*args)[0])
        self.assertEqual(codes, [1, 1, 0, 1])

    def test_timeout_is_a_failure(self):
        code, out = self.debug("run", "--timeout", "1", "--", sys.executable, "-c",
                               "import time; time.sleep(5)")
        self.assertEqual(code, 1, out)
        self.assertIn("timed out", out)

    def test_missing_command_is_a_failure(self):
        code, out = self.debug("run", "--", "definitely-not-a-command-xyz")
        self.assertEqual(code, 1, out)

    def test_usage_error(self):
        self.assertEqual(self.debug("run")[0], 2)

    def test_history_and_clear(self):
        self.debug("run", "--", sys.executable, "ok.py")
        _, out = self.debug("history")
        self.assertIn("1 run(s) logged", out)
        self.debug("clear")
        self.assertIn("0 run(s) logged", self.debug("history")[1])


class DebugUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("debug_tool", os.path.join(SCRIPTS, "debug.py"))
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def test_files_outside_the_project_are_ignored(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        self.assertIsNone(self.tool.local_path(json_decoder_path(), folder))
        self.assertIsNone(self.tool.local_path("/does/not/exist.py", folder))

    def test_numbers_do_not_change_the_signature(self):
        first = self.tool.signature("cmd", "ValueError: bad value 1 at 0x7f12")
        second = self.tool.signature("cmd", "ValueError: bad value 99 at 0x9aaa")
        self.assertEqual(first, second)
        self.assertNotEqual(first, self.tool.signature("cmd", "KeyError: 'x'"))

    def test_key_error_for_node_and_go_output(self):
        self.assertIn("TypeError", self.tool.key_error("at x (a.js:1:2)\nTypeError: bad\n"))
        self.assertIn("panic", self.tool.key_error("ok\npanic: runtime error\n"))


def json_decoder_path():
    import json.decoder
    return json.decoder.__file__


class QualityReviewFixTests(unittest.TestCase):
    def check(self, files):
        code, out = quality(files)
        return code, out

    def test_broken_symlink_does_not_crash(self):
        folder = make_project({"a.py": "x = 1\n"})
        self.addCleanup(shutil.rmtree, folder)
        os.symlink("/nonexistent/target.py", os.path.join(folder, "link.py"))
        code, out = run("quality.py", folder, folder)
        self.assertNotIn("Traceback", out)
        self.assertIn("unreadable", out)
        self.assertEqual(code, 0, out)

    def test_broad_exception_in_a_tuple(self):
        code, out = self.check({"a.py": "try:\n    x = 1\nexcept (ValueError, Exception):\n    pass\n"})
        self.assertEqual(code, 1, out)

    def test_handler_with_only_a_string(self):
        code, out = self.check({"a.py": "try:\n    x = 1\nexcept Exception:\n    'ignore'\n"})
        self.assertEqual(code, 1, out)

    def test_none_on_the_left(self):
        _, out = self.check({"a.py": "x = 1\nif None == x:\n    pass\n"})
        self.assertIn("none-compare", out)

    def test_unsafe_deserialisation(self):
        for text in ("import pickle\npickle.loads(b'')\n", "import yaml\nyaml.load('a: 1')\n"):
            with self.subTest(text=text):
                self.assertIn("unsafe-deserialize", self.check({"a.py": text})[1])
        safe = "import yaml\nyaml.load('a: 1', Loader=yaml.SafeLoader)\n"
        self.assertNotIn("unsafe-deserialize", self.check({"a.py": safe})[1])

    def test_javascript_catches_what_it_missed(self):
        for text in ("try { f(); } catch (e) { /* ignore */ }\n", "debugger; // later\n"):
            with self.subTest(text=text):
                self.assertEqual(self.check({"a.js": text})[0], 1)

    def test_javascript_false_alarms_are_gone(self):
        text = ('if (x == null) { f(); }\nconst s = "var x = eval(y)";\n'
                "if (el.innerHTML === other) { g(); }\n/*\n var z = 1;\n*/\nconst t = 1; // var q\n")
        code, out = self.check({"a.js": text})
        self.assertEqual(code, 0, out)
        self.assertIn("0 error(s), 0 warning(s)", out)


class DebugReviewFixTests(unittest.TestCase):
    def setUp(self):
        self.folder = make_project({
            "ok.py": "print('fine')\n",
            "test_x.py": "def test_x():\n    assert False, open('msg').read()\n",
            "huge.py": "import sys\nsys.stderr.write('E' * 300000)\nsys.exit(1)\n",
        })
        self.addCleanup(shutil.rmtree, self.folder)
        self.log = os.path.join(self.folder, "log.json")

    def debug(self, *args, **kwargs):
        return run("debug.py", self.folder, *args, **kwargs)

    def pytest_run(self, message):
        with open(os.path.join(self.folder, "msg"), "w", encoding="utf-8") as handle:
            handle.write(message)
        return self.debug("run", "--log", self.log, "--", sys.executable, "-m", "pytest", "-q",
                          "-p", "no:cacheprovider", "test_x.py")

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest not installed")
    def test_different_pytest_failures_do_not_trigger_stop(self):
        codes = [self.pytest_run(word)[0] for word in ("alpha", "beta", "gamma")]
        self.assertEqual(codes, [1, 1, 1])

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest not installed")
    def test_same_pytest_failure_three_times_does_stop(self):
        codes = [self.pytest_run("alpha")[0] for _ in range(3)]
        self.assertEqual(codes, [1, 1, 3])

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest not installed")
    def test_pytest_error_line_is_the_assertion_not_the_banner(self):
        _, out = self.pytest_run("alpha")
        self.assertRegex(out, r"ERROR: E +AssertionError: alpha")

    def test_limits_are_validated(self):
        for flag, value in (("--timeout", "0"), ("--timeout", "-5"), ("--repeat", "0"),
                            ("--repeat", "101")):
            with self.subTest(flag=flag, value=value):
                code, _ = self.debug("run", flag, value, "--", sys.executable, "ok.py")
                self.assertEqual(code, 2)

    def test_damaged_logs_do_not_crash(self):
        for text in ("[1, 2]", "[{}]", "{ not json"):
            with self.subTest(text=text):
                with open(self.log, "w", encoding="utf-8") as handle:
                    handle.write(text)
                code, out = self.debug("run", "--log", self.log, "--", sys.executable, "ok.py")
                self.assertEqual(code, 0, out)
                self.assertNotIn("Traceback", out)
                self.assertEqual(self.debug("history", "--log", self.log)[0], 0)

    def test_unwritable_log_is_only_a_warning(self):
        code, out = self.debug("run", "--log", "/nonexistent-dir/log.json", "--", sys.executable,
                               "ok.py")
        self.assertEqual(code, 0, out)
        self.assertIn("could not write the log", out)

    def test_huge_single_line_is_fast(self):
        started = time.time()
        code, _ = self.debug("run", "--log", self.log, "--", sys.executable, "huge.py")
        self.assertEqual(code, 1)
        self.assertLess(time.time() - started, 20)

    def test_default_log_is_not_in_the_project(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        self.debug("run", "--", sys.executable, "ok.py", env={"TMPDIR": tmp})
        self.assertEqual(os.listdir(self.folder).count("log.json"), 0)
        self.assertFalse([n for n in os.listdir(self.folder) if n.startswith(".kamaal")])
        self.assertTrue([n for n in os.listdir(tmp) if n.startswith("kamaal-debug-")])


class KeyErrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("debug_tool", os.path.join(SCRIPTS, "debug.py"))
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def test_pytest_output(self):
        out = "=== FAILURES ===\n___ test_a ___\nE   assert 1 == 2\n=== short test summary info ===\n"
        self.assertEqual(self.tool.key_error(out), "E   assert 1 == 2")

    def test_node_output_skips_the_source_line(self):
        out = "a.js:3\n  throw new Error('x');\n  ^\n\nError: x\n    at f (a.js:3:9)\n"
        self.assertEqual(self.tool.key_error(out), "Error: x")

    def test_go_output(self):
        out = "--- FAIL: TestA (0.00s)\n    a_test.go:9: want 1, got 2\nFAIL\n"
        self.assertEqual(self.tool.key_error(out), "a_test.go:9: want 1, got 2")

    def test_location_changes_the_signature(self):
        self.assertNotEqual(self.tool.signature("c", "Error: x", "a.py:1"),
                            self.tool.signature("c", "Error: x", "a.py:2"))

    def test_regex_is_linear_on_a_long_token(self):
        text = ("a" * 100_000) + ".py:1"
        started = time.time()
        self.tool.FRAME.findall(text)
        self.assertLess(time.time() - started, 5)


if __name__ == "__main__":
    unittest.main()
