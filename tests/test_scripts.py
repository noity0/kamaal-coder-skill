import os
import subprocess
import sys
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
