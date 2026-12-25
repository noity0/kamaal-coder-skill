#!/usr/bin/env python3
"""Code-quality gate. Usage: quality.py <folder> [--strict]

Python files get AST checks: function size, complexity, nesting, parameters, swallowed
errors, mutable defaults, risky calls, leftover debuggers. JavaScript and TypeScript files get
a few pattern checks. ruff, mypy and eslint also run when installed and the project is set up
for them (an eslint config is code, so use this only on projects you trust).

Exit: 0 = no errors, 1 = errors (or any warning with --strict), 2 = nothing could be checked.
A line containing `kamaal:ignore` is listed as ignored instead of reported.
"""
import argparse
import ast
import os
import re
import shutil
import subprocess
import sys

SKIP = {".git", "node_modules", "venv", ".venv", "dist", "build", "target", "__pycache__"}
JS_EXT = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
IGNORE = "kamaal:ignore"
MAX_LINES, MAX_COMPLEXITY, MAX_DEPTH, MAX_PARAMS, DOC_LINES = 50, 10, 4, 6, 15
TOOL_TIMEOUT = 300

BRANCHES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler)
NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
BLOCKS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith,
          *([ast.Match] if hasattr(ast, "Match") else []))
MATCH_CASE = getattr(ast, "match_case", ())
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DEBUGGERS = {"breakpoint", "pdb.set_trace", "ipdb.set_trace"}
BROAD = ("Exception", "BaseException")
UNSAFE_LOADERS = {"pickle.load", "pickle.loads", "marshal.loads", "marshal.load"}

JS_RULES = [
    (re.compile(r"\beval\s*\("), "error", "eval", "eval runs arbitrary code"),
    (re.compile(r"\bdebugger\b\s*;?\s*$"), "error", "debugger-left", "remove the debugger statement"),
    (re.compile(r"catch\s*(\([^)]*\))?\s*\{\s*\}"), "error", "swallowed-error",
     "empty catch hides failures"),
    (re.compile(r"\.innerHTML\s*=(?!=)"), "warn", "innerhtml", "use textContent or sanitise first"),
    (re.compile(r"\bconsole\.log\("), "warn", "debug-print", "leftover console.log?"),
    (re.compile(r"\bvar\s+\w"), "warn", "var", "use const or let"),
    (re.compile(r"(?<![=!<>])==(?!=|\s*null\b)"), "warn", "loose-equality", "use ==="),
]
JS_TOKEN = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|//.*|/\*.*?\*/")

ESLINT_CONFIGS = ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", ".eslintrc",
                  ".eslintrc.js", ".eslintrc.cjs", ".eslintrc.json", ".eslintrc.yml")


def finding(path, node_or_line, severity, rule, message):
    line = node_or_line if isinstance(node_or_line, int) else node_or_line.lineno
    return (path, line, severity, rule, message)


def own_nodes(func):
    """Nodes of a function, without descending into nested functions or classes."""
    stack = list(ast.iter_child_nodes(func))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, NESTED):
            stack.extend(ast.iter_child_nodes(node))


def complexity(func):
    score = 1
    for node in own_nodes(func):
        if isinstance(node, BRANCHES):
            score += 1
        elif isinstance(node, ast.BoolOp):
            score += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            score += 1 + len(node.ifs)
        elif isinstance(node, MATCH_CASE):
            score += 1
    return score


def max_depth(node, depth=0):
    best = depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, NESTED):
            continue
        is_elif = isinstance(node, ast.If) and node.orelse == [child]
        step = 1 if isinstance(child, BLOCKS) and not is_elif else 0
        best = max(best, max_depth(child, depth + step))
    return best


def param_count(args):
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    count = len([n for n in names if n not in ("self", "cls")])
    return count + (args.vararg is not None) + (args.kwarg is not None)


def is_mutable(node):
    literal = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
    if isinstance(node, literal):
        return True
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in {"list", "dict", "set"})


def length_of(func):
    return func.end_lineno - func.lineno + 1


def size_findings(path, func):
    """Findings about how big or tangled a function is."""
    out = []
    length = length_of(func)
    score, depth, count = complexity(func), max_depth(func), param_count(func.args)
    if length > MAX_LINES:
        out.append(finding(path, func, "warn", "long-function",
                           f"{func.name} is {length} lines (limit {MAX_LINES}); split it"))
    if score > MAX_COMPLEXITY:
        out.append(finding(path, func, "warn", "complex",
                           f"{func.name} has complexity {score} (limit {MAX_COMPLEXITY})"))
    if depth > MAX_DEPTH:
        out.append(finding(path, func, "warn", "deep-nesting",
                           f"{func.name} nests {depth} levels (limit {MAX_DEPTH}); use early returns"))
    if count > MAX_PARAMS:
        out.append(finding(path, func, "warn", "many-params",
                           f"{func.name} takes {count} parameters (limit {MAX_PARAMS})"))
    return out


def needs_docstring(func, is_test):
    long_enough = length_of(func) > DOC_LINES
    return long_enough and not is_test and not func.name.startswith("_") \
        and ast.get_docstring(func) is None


def check_function(path, func, is_test):
    """All findings for one function."""
    out = size_findings(path, func)
    defaults = func.args.defaults + [d for d in func.args.kw_defaults if d is not None]
    if any(is_mutable(d) for d in defaults):
        out.append(finding(path, func, "error", "mutable-default",
                           f"{func.name} has a mutable default argument"))
    if needs_docstring(func, is_test):
        out.append(finding(path, func, "warn", "no-docstring", f"{func.name} has no docstring"))
    return out


def is_empty_body(body):
    """True when a block does nothing: only pass, ..., or a bare string or constant."""
    return all(isinstance(stmt, ast.Pass)
               or (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant))
               for stmt in body)


def is_broad(exc_type):
    """True for `except Exception`, `except BaseException` or a tuple containing one."""
    names = exc_type.elts if isinstance(exc_type, ast.Tuple) else [exc_type]
    return any(isinstance(n, ast.Name) and n.id in BROAD for n in names)


def check_handler(path, handler):
    reraises = any(isinstance(n, ast.Raise) for stmt in handler.body for n in ast.walk(stmt))
    broad = handler.type is None or is_broad(handler.type)
    if handler.type is None and not reraises:
        return [finding(path, handler, "error", "bare-except",
                        "bare except catches everything, even Ctrl+C")]
    if is_empty_body(handler.body):
        severity, rule = ("error", "swallowed-error") if broad else ("warn", "empty-handler")
        return [finding(path, handler, severity, rule, "the error is silently ignored")]
    return []


def call_name(node):
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return f"{func.value.id}.{func.attr}"
    return ""


def check_call(path, node):
    name = call_name(node)
    shell = any(k.arg == "shell" and isinstance(k.value, ast.Constant) and k.value.value is True
                for k in node.keywords)
    if name in ("eval", "exec"):
        return [finding(path, node, "error", "eval", f"{name} runs arbitrary code")]
    if name in ("os.system", "os.popen") or (name.startswith("subprocess.") and shell):
        return [finding(path, node, "error", "shell-command",
                        "shell commands built from strings invite injection; pass a list")]
    if name in DEBUGGERS:
        return [finding(path, node, "error", "debugger-left", "remove the debugger call")]
    return check_deserialize(path, node, name)


def check_deserialize(path, node, name):
    unsafe_yaml = (name == "yaml.load" and len(node.args) < 2
                   and not any(k.arg == "Loader" for k in node.keywords))
    if name in UNSAFE_LOADERS or unsafe_yaml:
        return [finding(path, node, "warn", "unsafe-deserialize",
                        f"{name} can run code from untrusted data")]
    return []


def check_import(path, node):
    names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module]
    if any(n in ("pdb", "ipdb") for n in names):
        return [finding(path, node, "error", "debugger-left", "remove the debugger import")]
    return []


def check_compare(path, node):
    operands = [node.left, *node.comparators]
    for op, left, right in zip(node.ops, operands, operands[1:]):
        is_none = any(isinstance(x, ast.Constant) and x.value is None for x in (left, right))
        if isinstance(op, (ast.Eq, ast.NotEq)) and is_none:
            return [finding(path, node, "warn", "none-compare", "compare with `is None`")]
    return []


def check_other(path, node):
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return check_import(path, node)
    if isinstance(node, ast.Compare):
        return check_compare(path, node)
    return []


def check_python(path, text):
    """All findings for the source text of one Python file."""
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        return [finding(path, error.lineno or 1, "error", "syntax", str(error.msg))]
    name = os.path.basename(path)
    is_test = name.startswith("test_") or name.endswith("_test.py") or name == "tests.py"
    out = []
    for node in ast.walk(tree):
        if isinstance(node, FUNCTIONS):
            out.extend(check_function(path, node, is_test))
        elif isinstance(node, ast.ExceptHandler):
            out.extend(check_handler(path, node))
        elif isinstance(node, ast.Call):
            out.extend(check_call(path, node))
        else:
            out.extend(check_other(path, node))
    return out


def strip_js(line, in_block):
    """Remove comments and string contents from one line; track /* ... */ across lines."""
    if in_block:
        end = line.find("*/")
        if end < 0:
            return "", True
        line = line[end + 2:]
    line = JS_TOKEN.sub(lambda m: '""' if m.group()[0] in "\"'`" else " ", line)
    start = line.find("/*")
    return (line[:start], True) if start >= 0 else (line, False)


def check_javascript(path, text):
    out, in_block = [], False
    for number, raw in enumerate(text.splitlines(), 1):
        line, in_block = strip_js(raw, in_block)
        for pattern, severity, rule, message in JS_RULES:
            if pattern.search(line):
                out.append(finding(path, number, severity, rule, message))
    return out


def source_files(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in sorted(files):
            if name.endswith(".py"):
                yield os.path.join(folder, name), "py"
            elif name.endswith(JS_EXT) and not name.endswith((".min.js", ".d.ts")):
                yield os.path.join(folder, name), "js"


def read_text(path):
    """File text, or None if the file cannot be read (broken symlink, no permission)."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            return handle.read()
    except OSError:
        return None


def scan(root):
    """Return (findings, ignored, count of files checked, kinds seen)."""
    findings, ignored, checked, kinds = [], [], 0, set()
    for path, kind in source_files(root):
        text = read_text(path)
        if text is None:
            findings.append(finding(path, 1, "warn", "unreadable", "file could not be read"))
            continue
        lines = text.splitlines()
        checker = check_python if kind == "py" else check_javascript
        checked += 1
        kinds.add(kind)
        for item in checker(path, text):
            line_text = lines[item[1] - 1] if 0 < item[1] <= len(lines) else ""
            (ignored if IGNORE in line_text else findings).append(item)
    return findings, ignored, checked, kinds


def has_setting(path, marker):
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            return marker in handle.read()
    except OSError:
        return False


def ruff_command(root, unreadable=()):
    """Use the project's ruff settings; without any, a fixed basic rule set."""
    names = ("ruff.toml", ".ruff.toml")
    configured = (any(os.path.isfile(os.path.join(root, n)) for n in names)
                  or has_setting(os.path.join(root, "pyproject.toml"), "[tool.ruff"))
    command = ["ruff", "check", "--quiet"]
    if not configured:
        command += ["--isolated", "--select", "E4,E7,E9,F"]
    for path in unreadable:
        command += ["--exclude", os.path.relpath(path, root)]
    return command + ["."]


def tool_plan(root, kinds, unreadable=()):
    """(label, command, exit codes that mean the tool could not run)."""
    plan = []
    if "py" in kinds:
        plan.append(("ruff", ruff_command(root, unreadable), ()))
        configured = (os.path.isfile(os.path.join(root, "mypy.ini"))
                      or has_setting(os.path.join(root, "pyproject.toml"), "[tool.mypy]")
                      or has_setting(os.path.join(root, "setup.cfg"), "[mypy]"))
        if configured:
            plan.append(("mypy", ["mypy", "."], (2,)))
    if "js" in kinds and any(os.path.isfile(os.path.join(root, n)) for n in ESLINT_CONFIGS):
        plan.append(("eslint", ["eslint", "."], (2,)))
    return plan


def run_tool(label, command, cannot_run, root):
    if not shutil.which(command[0]):
        return label, "SKIP", f"{command[0]} is not installed"
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, text=True,
                              errors="replace", timeout=TOOL_TIMEOUT)
    except subprocess.TimeoutExpired:
        return label, "FAIL", f"timed out after {TOOL_TIMEOUT}s"
    if done.returncode == 0:
        return label, "OK", ""
    if done.returncode in cannot_run:
        return label, "SKIP", "could not run: " + (done.stdout + done.stderr)[-500:]
    return label, "FAIL", done.stdout + done.stderr


def report(root, findings, ignored, tools):
    """Print findings, ignored lines and tool results."""
    for path, line, severity, rule, message in sorted(findings):
        print(f"{os.path.relpath(path, root)}:{line}: {severity} {rule}: {message}")
    for path, line, _, rule, _ in sorted(ignored):
        print(f"{os.path.relpath(path, root)}:{line}: ignored {rule}")
    for label, status, detail in tools:
        print(f"[{status}] {label}")
        if detail:
            print(detail[-2000:])


def count_problems(findings, tools):
    """(errors, warnings): a failed tool counts as an error."""
    errors = sum(1 for f in findings if f[2] == "error")
    errors += sum(1 for _, status, _ in tools if status == "FAIL")
    return errors, sum(1 for f in findings if f[2] == "warn")


def run_tools(root, kinds, findings):
    """Run the external tools, leaving out files that could not be read."""
    unreadable = [f[0] for f in findings if f[3] == "unreadable"]
    plan = tool_plan(root, kinds, unreadable)
    return [run_tool(label, cmd, skip, root) for label, cmd, skip in plan]


def print_skipped(tools):
    skipped = [label for label, status, _ in tools if status == "SKIP"]
    if skipped:
        print("Tools not run: " + ", ".join(skipped))


def parse_args():
    parser = argparse.ArgumentParser(description="Code-quality gate")
    parser.add_argument("folder")
    parser.add_argument("--strict", action="store_true", help="warnings also fail")
    return parser.parse_args()


def main():
    """Command-line entry point."""
    args = parse_args()
    if not os.path.isdir(args.folder):
        print("Usage: quality.py <folder> [--strict]")
        return 2
    root = os.path.abspath(args.folder)
    findings, ignored, checked, kinds = scan(root)
    if checked == 0:
        print("NOT CHECKED: no Python or JavaScript/TypeScript files found")
        return 2
    tools = run_tools(root, kinds, findings)
    report(root, findings, ignored, tools)
    errors, warnings = count_problems(findings, tools)
    print(f"{checked} file(s): {errors} error(s), {warnings} warning(s), {len(ignored)} ignored")
    print_skipped(tools)
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
