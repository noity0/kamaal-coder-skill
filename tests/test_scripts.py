import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "kamaal-coder", "scripts")


def run_script(name, files):
    with tempfile.TemporaryDirectory() as folder:
        for path, text in files.items():
            full = os.path.join(folder, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as handle:
                handle.write(text)
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, name), folder],
                              capture_output=True, text=True)
        return done.returncode, done.stdout


GOOD_TEST = ("import unittest\n\nclass T(unittest.TestCase):\n"
             "    def test_ok(self):\n        self.assertEqual(1, 1)\n")


class CheckTests(unittest.TestCase):
    def test_clean_project(self):
        self.assertEqual(run_script("check.py", {"a.py": "x = 1\n"})[0], 0)

    def test_finds_secret_without_printing_it(self):
        value = "abcd1234" + "efgh"
        code, out = run_script("check.py", {"a.py": f'api_key = "{value}"\n'})
        self.assertEqual(code, 1)
        self.assertIn("secret", out)
        self.assertNotIn(value, out)

    def test_finds_unquoted_env_secret(self):
        code, out = run_script("check.py", {".env": "DB_PASSWORD=" + "hunter2hunter2\n"})
        self.assertEqual((code, "secret" in out), (1, True))

    def test_finds_placeholder(self):
        code, out = run_script("check.py", {"a.py": "# TO" + "DO later\n"})
        self.assertEqual((code, "placeholder" in out), (1, True))


class VerifyTests(unittest.TestCase):
    def test_passing_tests_in_subfolder(self):
        code, out = run_script("verify.py", {"tests/test_a.py": GOOD_TEST})
        self.assertEqual(code, 0, out)

    def test_failing_test(self):
        bad = GOOD_TEST.replace("(1, 1)", "(1, 2)")
        self.assertEqual(run_script("verify.py", {"test_a.py": bad})[0], 1)

    def test_syntax_error(self):
        self.assertEqual(run_script("verify.py", {"a.py": "def broken(:\n"})[0], 1)

    def test_no_tests_is_not_a_pass(self):
        code, out = run_script("verify.py", {"a.py": "x = 1\n"})
        self.assertEqual(code, 2, out)

    def test_empty_folder_is_not_a_pass(self):
        self.assertEqual(run_script("verify.py", {})[0], 2)

    def test_all_skipped_is_not_a_pass(self):
        skipped = GOOD_TEST.replace("    def", '    @unittest.skip("x")\n    def')
        self.assertEqual(run_script("verify.py", {"test_a.py": skipped})[0], 2)


class ReviewRegressionTests(unittest.TestCase):
    def test_common_secret_forms(self):
        value = "Zq8" + "mN4pLs7w"
        samples = {
            "a.py": f'api_key: str = "{value}"\n',
            "a.go": f'apiKey := "{value}"\n',
            "a.yml": f"password: {value}\n",
            "a.sh": f"export API_KEY={value}\n",
            "Dockerfile": f"ENV DB_PASSWORD={value}\n",
            "prod.env": f"TOKEN={value}\n",
            "db.py": f'URL = "postgres://admin:{value}@host/db"\n',
            "k.js": 'k = "sk_' + 'live_' + "a1" * 12 + '"\n',
        }
        for name, text in samples.items():
            with self.subTest(name=name):
                self.assertEqual(run_script("check.py", {name: text})[0], 1)

    def test_harmless_lines_are_not_flagged(self):
        text = ('TOKEN_URL = "https://example.org/oauth"\n'
                'passwordInputId = "password-input"\n'
                'cls = "task-list-item-checkbox-wrapper"\n'
                'label = "TO' 'DO"\n')
        files = {"a.py": text, ".env.example": "API_KEY=your_api_key_here\n",
                 "c.yml": "SECRET_KEY: ${SECRET_KEY}\n"}
        code, out = run_script("check.py", files)
        self.assertEqual(code, 0, out)

    def test_unrun_test_file_is_partial(self):
        files = {"test_a.py": GOOD_TEST, "b_test.py": "def test_x():\n    assert False\n"}
        self.assertNotEqual(run_script("verify.py", files)[0], 0)

    def test_fake_npm_test_is_not_a_pass(self):
        files = {"web/package.json": '{"scripts": {"test": "true"}}', "test_a.py": GOOD_TEST}
        self.assertEqual(run_script("verify.py", files)[0], 2)

    def test_null_npm_scripts_does_not_crash(self):
        self.assertEqual(run_script("verify.py", {"package.json": '{"scripts": null}'})[0], 2)

    def test_relative_import_in_test_package(self):
        files = {"tests/__init__.py": "", "tests/helpers.py": "X = 1\n",
                 "tests/test_a.py": "from .helpers import X\n" + GOOD_TEST}
        code, out = run_script("verify.py", files)
        self.assertEqual(code, 0, out)


NODE_TEST = ("const test = require('node:test');\n"
             "const assert = require('node:assert');\n"
             "test('ok', () => assert.strictEqual(1, 1));\n")
PACKAGE = '{"scripts": {"test": "node --test"}}'
GO_MOD = "module demo\n\ngo 1.20\n"
CARGO = '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n'
RUST_TEST = "#[cfg(test)]\nmod t {\n    #[test]\n    fn ok() { assert_eq!(1, 1); }\n}\n"


class IgnoreTests(unittest.TestCase):
    def test_ignore_marker_is_skipped_and_counted(self):
        line = 'password = "' + 'not-a-real-one" # kamaal:ignore\n'
        code, out = run_script("check.py", {"a.py": line})
        self.assertEqual(code, 0, out)
        self.assertIn("1 ignored", out)


@unittest.skipUnless(shutil.which("npm"), "npm not installed")
class NodeTests(unittest.TestCase):
    def test_passing(self):
        code, out = run_script("verify.py", {"package.json": PACKAGE, "a.test.js": NODE_TEST})
        self.assertEqual(code, 0, out)

    def test_failing(self):
        bad = NODE_TEST.replace("(1, 1)", "(1, 2)")
        code, out = run_script("verify.py", {"package.json": PACKAGE, "a.test.js": bad})
        self.assertEqual(code, 1, out)

    def test_no_tests_is_not_a_pass(self):
        code, out = run_script("verify.py", {"package.json": PACKAGE})
        self.assertNotEqual(code, 0, out)


@unittest.skipUnless(shutil.which("go"), "go not installed")
class GoTests(unittest.TestCase):
    def go(self, want):
        source = ('package demo\n\nimport "testing"\n\n'
                  'func TestOk(t *testing.T) {\n\tif 1 != %d {\n\t\tt.Fail()\n\t}\n}\n' % want)
        return run_script("verify.py", {"go.mod": GO_MOD, "a_test.go": source})

    def test_passing(self):
        code, out = self.go(1)
        self.assertEqual(code, 0, out)

    def test_failing(self):
        self.assertEqual(self.go(2)[0], 1)

    def test_no_tests_is_not_a_pass(self):
        files = {"go.mod": GO_MOD, "a.go": "package demo\n"}
        self.assertEqual(run_script("verify.py", files)[0], 2)


@unittest.skipUnless(shutil.which("cargo"), "cargo not installed")
class RustTests(unittest.TestCase):
    def rust(self, source):
        return run_script("verify.py", {"Cargo.toml": CARGO, "src/lib.rs": source})

    def test_passing(self):
        code, out = self.rust(RUST_TEST)
        self.assertEqual(code, 0, out)

    def test_failing(self):
        self.assertEqual(self.rust(RUST_TEST.replace("(1, 1)", "(1, 2)"))[0], 1)

    def test_no_tests_is_not_a_pass(self):
        self.assertEqual(self.rust("pub fn f() {}\n")[0], 2)


class SecondReviewTests(unittest.TestCase):
    def verify_code(self, extra):
        return run_script("verify.py", {"test_a.py": GOOD_TEST, **extra})[0]

    def test_failing_django_style_tests_py(self):
        bad = GOOD_TEST.replace("(1, 1)", "(1, 2)")
        self.assertEqual(self.verify_code({"app/tests.py": bad}), 1)

    def test_loose_js_test_is_not_a_pass(self):
        self.assertEqual(self.verify_code({"a.test.js": "throw 1;\n"}), 2)

    def test_unchecked_language_is_not_a_pass(self):
        self.assertEqual(self.verify_code({"App.java": "class {"}), 2)

    def test_bare_function_beside_testcase_is_not_a_pass(self):
        text = GOOD_TEST + "\ndef test_broken():\n    assert False\n"
        self.assertNotEqual(run_script("verify.py", {"test_b.py": text})[0], 0)

    @unittest.skipUnless(shutil.which("go"), "go not installed")
    def test_go_skip_is_not_a_pass(self):
        source = ('package demo\n\nimport "testing"\n\nfunc TestA(t *testing.T) {}\n'
                  'func TestB(t *testing.T) { t.Skip() }\n')
        code, out = run_script("verify.py", {"go.mod": GO_MOD, "a_test.go": source})
        self.assertEqual(code, 2, out)

    @unittest.skipUnless(shutil.which("cargo"), "cargo not installed")
    def test_rust_ignore_is_not_a_pass(self):
        source = RUST_TEST.replace("fn ok", "fn a() {}\n    #[test]\n    #[ignore]\n    fn ok")
        code, out = run_script("verify.py", {"Cargo.toml": CARGO, "src/lib.rs": source})
        self.assertEqual(code, 2, out)

    @unittest.skipUnless(shutil.which("npm"), "npm not installed")
    def test_node_skip_is_not_a_pass(self):
        text = NODE_TEST + "test('later', {skip: true}, () => {});\n"
        code, out = run_script("verify.py", {"package.json": PACKAGE, "a.test.js": text})
        self.assertEqual(code, 2, out)

    def test_more_secret_forms(self):
        key = "ghp_" + "a1" * 18
        value = "Zq8" + "mN4pLs7w"
        for name, text in {"a.py": f'AWS_SECRET_ACCESS_KEY = "{value}"\n',
                           "b.py": f'DB_PASS = "{value}"\n',
                           "c.py": f'password = "{value}example"\n',
                           "notes.md": f"{key}\n", "id_rsa": f"{key}\n",
                           "d.py": f'k = "{key}"  # kamaal:ignore\n',
                           "e.js": " * TO" + "DO finish\n"}.items():
            with self.subTest(name=name):
                self.assertEqual(run_script("check.py", {name: text})[0], 1)


class PackageTests(unittest.TestCase):
    def test_skill_file_matches_folder(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        folder = os.path.join(root, "kamaal-coder")
        sources = {os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
                   for d, _, files in os.walk(folder) for f in files if not f.endswith(".pyc")}
        with zipfile.ZipFile(os.path.join(root, "kamaal-coder.skill")) as package:
            self.assertEqual(set(package.namelist()), sources)
            for name in sources:
                with open(os.path.join(root, name), "rb") as handle:
                    self.assertEqual(package.read(name), handle.read(), name)


if __name__ == "__main__":
    unittest.main()
