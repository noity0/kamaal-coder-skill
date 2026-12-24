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
                     re.M)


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


def python_tests(root, files):
    tests = sorted(f for f in files if is_test_file(f))
    if not tests:
        return
    if importlib.util.find_spec("pytest"):
        code, out = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests], root)
        passed = re.search(r"(\d+) passed", out)
        skipped = re.search(r"(\d+) skipped", out)
        if code not in (0, 5):
            yield "pytest", "FAIL", out
        elif not passed:
            yield "pytest", "SKIP", "no test passed"
        else:
            yield "pytest", "PASS", f"{passed.group(1)} passed"
            if skipped:
                yield "pytest skipped", "SKIP", f"{skipped.group(1)} skipped"
        return
    for path in tests:
        folder = os.path.dirname(path)
        command = [sys.executable, "-m", "unittest", "discover", "-s", folder,
                   "-p", os.path.basename(path), "-t", top_level(folder, root)]
        code, out = run(command, root)
        counts = re.findall(r"^Ran (\d+) tests?", out, re.M)
        ran = int(counts[-1]) if counts else 0
        skipped = sum(int(n) for n in re.findall(r"skipped=(\d+)", out))
        label = os.path.relpath(path, root)
        if has_bare_tests(path):
            yield f"{label} functions", "SKIP", "bare test functions need pytest"
        if ran == 0 and code in (0, 5):
            yield label, "SKIP", "no unittest tests in this file (pytest-style needs pytest)"
        elif code != 0:
            yield label, "FAIL", out
        elif skipped:
            yield label, "SKIP", f"{skipped} of {ran} skipped"
            if ran > skipped:
                yield label, "PASS", f"{ran - skipped} passed"
        else:
            yield label, "PASS", f"{ran} passed"


PASSED = re.compile(r"(?:\b([1-9]\d*) (?:passing|passed)\b)|(?:^(?:#|\u2139) pass ([1-9]\d*))|"
                    r"(?:^--- PASS)|(?:^Ran [1-9]\d* tests?)", re.M)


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


def verify(root):
    files = list(walk(root))
    results = []
    python = [f for f in files if f.endswith(".py")]
    if python:
        errors = check_python_syntax(python)
        results.append(("python syntax", "FAIL" if errors else "OK", "\n".join(errors)))
        results.extend(python_tests(root, python))
    scripts = [f for f in files if f.endswith((".js", ".cjs", ".mjs"))]
    if scripts and shutil.which("node"):
        bad = []
        for path in scripts:
            code, out = run(["node", "--check", path], root)
            if code != 0:
                bad.append(out)
        results.append(("javascript syntax", "FAIL" if bad else "OK", "\n".join(bad)))
    elif scripts:
        results.append(("javascript syntax", "SKIP", "node is not installed"))
    for path in sorted(files):
        folder, name = os.path.split(path)
        label = os.path.relpath(folder, root)
        if name == "package.json":
            results.extend(node_steps(folder, label))
        elif name == "go.mod":
            results.append(tool_step(f"{label}: go test", ["go", "test", "-v", "./..."], folder))
        elif name == "Cargo.toml":
            results.append(tool_step(f"{label}: cargo test", ["cargo", "test"], folder))
    built = any("npm run build" in label and status == "OK" for label, status, _ in results)
    if not built and any(f.endswith((".ts", ".tsx", ".jsx")) for f in files):
        results.append(("typescript/jsx", "SKIP", "not checked: no npm build script ran"))
    tested = [os.path.dirname(f) for f in files if os.path.basename(f) == "package.json"
              and has_test_script(f)]
    loose = [f for f in files if JS_TEST.search(f)
             and not any(f.startswith(folder + os.sep) for folder in tested)]
    if loose:
        results.append(("javascript tests", "SKIP",
                        f"{len(loose)} test file(s) not run: no npm test script covers them"))
    others = sorted({os.path.splitext(f)[1] for f in files if f.endswith(UNCHECKED)})
    if others:
        results.append(("other languages", "SKIP", f"not checked: {', '.join(others)}"))
    return results


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        print("Usage: verify.py <folder>")
        return 2
    results = verify(os.path.abspath(sys.argv[1]))
    for label, status, detail in results:
        print(f"[{status}] {label}")
        if detail:
            print(detail[-3000:])
    statuses = [status for _, status, _ in results]
    if "FAIL" in statuses:
        print("RESULT: FAIL")
        return 1
    if "PASS" not in statuses:
        print("RESULT: NOT VERIFIED (no tests ran)")
        return 2
    if "SKIP" in statuses:
        print(f"RESULT: PARTIAL ({statuses.count('SKIP')} step(s) not verified, see above)")
        return 2
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
