#!/usr/bin/env python3
"""Syntax-check and test a project. Usage: verify.py <folder>

Runs the project's own code, so use it only on code you trust.
Exit: 0 = tests passed and nothing was skipped, 1 = something failed,
2 = NOT VERIFIED or PARTIAL.
"""
import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

SKIP = {".git", "node_modules", "venv", ".venv", "dist", "build", "target", "__pycache__"}
TIMEOUT = 600
UNCHECKED = (".java", ".kt", ".cs", ".c", ".cc", ".cpp", ".php", ".rb", ".swift", ".dart")
JS_TEST = re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$")
SKIPPED = re.compile(r"^(?:#|\u2139) (?:skipped|todo) [1-9]|^\s*--- SKIP|\b[1-9]\d* (?:skipped|ignored|pending|todo)\b",
                     re.MULTILINE)


def walk(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in files:
            yield os.path.join(folder, name)


def run(command, root):
    """Return (exit code, combined output)."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CI="1")
    try:
        done = subprocess.run(command, cwd=root, env=env, capture_output=True,
                              text=True, errors="replace", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return 1, f"timed out after {TIMEOUT}s"
    except OSError as error:
        return 1, str(error)
    return done.returncode, done.stdout + done.stderr


def check_python_syntax(files):
    errors = []
    for path in files:
        try:
            with open(path, "rb") as handle:
                compile(handle.read(), path, "exec")
        except (SyntaxError, ValueError) as error:
            errors.append(f"{path}: {error}")
    return errors


def is_test_file(path):
    name = os.path.basename(path)
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")
                                     or name == "tests.py")


def has_bare_tests(path):
    """Module-level test functions, which unittest silently ignores."""
    try:
        with open(path, "rb") as handle:
            tree = ast.parse(handle.read())
    except (SyntaxError, ValueError):
        return False
    return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
               and node.name.startswith("test") for node in tree.body)


def top_level(folder, root):
    """First ancestor that is not a package, so relative imports in tests work."""
    while folder != root and os.path.isfile(os.path.join(folder, "__init__.py")):
        folder = os.path.dirname(folder)
    return folder


def pytest_results(root, tests):
    """Run the test files with pytest and report what it says."""
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
    code, out = run(command, root)
    passed = re.search(r"(\d+) passed", out)
    skipped = re.search(r"(\d+) skipped", out)
    if code not in (0, 5):
        return [("pytest", "FAIL", out)]
    if not passed:
        return [("pytest", "SKIP", "no test passed")]
    rows = [("pytest", "PASS", f"{passed.group(1)} passed")]
    if skipped:
        rows.append(("pytest skipped", "SKIP", f"{skipped.group(1)} skipped"))
    return rows


def parse_unittest(out):
    """(tests run, tests skipped) from unittest output."""
    counts = re.findall(r"^Ran (\d+) tests?", out, re.MULTILINE)
    ran = int(counts[-1]) if counts else 0
    return ran, sum(int(n) for n in re.findall(r"skipped=(\d+)", out))


def unittest_outcome(label, code, out):
    """Turn one unittest run into result rows."""
    ran, skipped = parse_unittest(out)
    if ran == 0 and code in (0, 5):
        return [(label, "SKIP", "no unittest tests in this file (pytest-style needs pytest)")]
    if code != 0:
        return [(label, "FAIL", out)]
    if not skipped:
        return [(label, "PASS", f"{ran} passed")]
    rows = [(label, "SKIP", f"{skipped} of {ran} skipped")]
    if ran > skipped:
        rows.append((label, "PASS", f"{ran - skipped} passed"))
    return rows


def unittest_file(root, path):
    """Run one test file with unittest."""
    folder = os.path.dirname(path)
    command = [sys.executable, "-m", "unittest", "discover", "-s", folder,
               "-p", os.path.basename(path), "-t", top_level(folder, root)]
    code, out = run(command, root)
    label = os.path.relpath(path, root)
    rows = []
    if has_bare_tests(path):
        rows.append((f"{label} functions", "SKIP", "bare test functions need pytest"))
    return rows + unittest_outcome(label, code, out)


def python_tests(root, files):
    """Run Python tests with pytest when installed, else with unittest."""
    tests = sorted(f for f in files if is_test_file(f))
    if not tests:
        return []
    if importlib.util.find_spec("pytest"):
        return pytest_results(root, tests)
    return [row for path in tests for row in unittest_file(root, path)]


PASSED = re.compile(r"(?:\b([1-9]\d*) (?:passing|passed)\b)|(?:^(?:#|\u2139) pass ([1-9]\d*))|"
                    r"(?:^--- PASS)|(?:^Ran [1-9]\d* tests?)", re.MULTILINE)


def tool_step(label, command, root, is_test=True):
    """A test step is PASS only if its output shows that at least one test passed."""
    if not shutil.which(command[0]):
        return label, "SKIP", f"{command[0]} is not installed"
    code, out = run(command, root)
    if code != 0:
        return label, "FAIL", out
    if not is_test:
        return label, "OK", ""
    if SKIPPED.search(out):
        return label, "SKIP", "some tests were skipped or ignored"
    if PASSED.search(out):
        return label, "PASS", ""
    return label, "SKIP", "exit 0, but no passed tests were reported"


def has_test_script(path):
    try:
        with open(path, encoding="utf-8") as handle:
            command = dict(json.load(handle).get("scripts") or {}).get("test", "")
    except (ValueError, TypeError, AttributeError):
        return False
    return bool(command) and "no test specified" not in command


def node_steps(folder, label):
    try:
        with open(os.path.join(folder, "package.json"), encoding="utf-8") as handle:
            scripts = json.load(handle).get("scripts") or {}
        scripts = dict(scripts)
    except (ValueError, TypeError, AttributeError) as error:
        yield f"{label}/package.json", "FAIL", str(error)
        return
    for name in ("lint", "build", "test"):
        command = scripts.get(name, "")
        if command and "no test specified" not in command:
            yield tool_step(f"{label}: npm run {name}", ["npm", "run", name], folder, name == "test")


def python_results(root, files):
    """Syntax check plus tests for Python files."""
    python = [f for f in files if f.endswith(".py")]
    if not python:
        return []
    errors = check_python_syntax(python)
    return [("python syntax", "FAIL" if errors else "OK", "\n".join(errors)),
            *python_tests(root, python)]


def javascript_results(root, files):
    """Syntax check for plain JavaScript files."""
    scripts = [f for f in files if f.endswith((".js", ".cjs", ".mjs"))]
    if not scripts:
        return []
    if not shutil.which("node"):
        return [("javascript syntax", "SKIP", "node is not installed")]
    bad = [out for code, out in (run(["node", "--check", p], root) for p in scripts) if code != 0]
    return [("javascript syntax", "FAIL" if bad else "OK", "\n".join(bad))]


def project_results(root, files):
    """Run the test command of every npm, Go and Rust project found."""
    results = []
    for path in sorted(files):
        folder, name = os.path.split(path)
        label = os.path.relpath(folder, root)
        if name == "package.json":
            results.extend(node_steps(folder, label))
        elif name == "go.mod":
            results.append(tool_step(f"{label}: go test", ["go", "test", "-v", "./..."], folder))
        elif name == "Cargo.toml":
            results.append(tool_step(f"{label}: cargo test", ["cargo", "test"], folder))
    return results


def typescript_row(files, results):
    built = any("npm run build" in label and status == "OK" for label, status, _ in results)
    if not built and any(f.endswith((".ts", ".tsx", ".jsx")) for f in files):
        return [("typescript/jsx", "SKIP", "not checked: no npm build script ran")]
    return []


def loose_js_row(files):
    tested = [os.path.dirname(f) for f in files
              if os.path.basename(f) == "package.json" and has_test_script(f)]
    loose = [f for f in files if JS_TEST.search(f)
             and not any(f.startswith(folder + os.sep) for folder in tested)]
    if not loose:
        return []
    return [("javascript tests", "SKIP",
             f"{len(loose)} test file(s) not run: no npm test script covers them")]


def other_languages_row(files):
    others = sorted({os.path.splitext(f)[1] for f in files if f.endswith(UNCHECKED)})
    return [("other languages", "SKIP", f"not checked: {', '.join(others)}")] if others else []


def unchecked_results(files, results):
    """SKIP rows for files that nothing above could have checked."""
    return typescript_row(files, results) + loose_js_row(files) + other_languages_row(files)


def verify(root):
    """All verification steps for a project folder."""
    files = list(walk(root))
    results = (python_results(root, files) + javascript_results(root, files)
               + project_results(root, files))
    return results + unchecked_results(files, results)


def final_verdict(statuses):
    """(message, exit code) for a list of step statuses."""
    if "FAIL" in statuses:
        return "RESULT: FAIL", 1
    if "PASS" not in statuses:
        return "RESULT: NOT VERIFIED (no tests ran)", 2
    if "SKIP" in statuses:
        return f"RESULT: PARTIAL ({statuses.count('SKIP')} step(s) not verified, see above)", 2
    return "RESULT: PASS", 0


def main():
    """Command-line entry point."""
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        print("Usage: verify.py <folder>")
        return 2
    results = verify(os.path.abspath(sys.argv[1]))
    for label, status, detail in results:
        print(f"[{status}] {label}")
        if detail:
            print(detail[-3000:])
    message, code = final_verdict([status for _, status, _ in results])
    print(message)
    return code


if __name__ == "__main__":
    sys.exit(main())
