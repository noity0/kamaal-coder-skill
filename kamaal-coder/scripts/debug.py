#!/usr/bin/env python3
"""Debugging helper: run a command, find the real error, show the code, stop when stuck.

Usage:
  debug.py run [--repeat 1-100] [--timeout 1-3600] [--log FILE] -- COMMAND ...
  debug.py history [--log FILE]
  debug.py clear [--log FILE]

`run` executes the command (it runs your code, so use it only on code you trust). On failure it
prints the key error line, the source lines around each stack frame inside this folder, and a
hint. With --repeat N it detects flaky failures (some runs pass, some fail). Every run is
written to a small log in the temp folder (one per project; --log FILE to choose); the same failure three times in a row means STOP and report.

Exit: 0 = PASS, 1 = FAIL, 2 = bad usage, 3 = STOP (same failure 3 times), 4 = FLAKY.
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time

MAX_REPEAT = 100
MAX_TIMEOUT = 3600
MAX_OUTPUT = 100_000
MAX_LINE = 1_000
STUCK_AFTER = 3
CONTEXT_LINES = 3
MAX_FRAMES = 3
IGNORED_DIRS = ("node_modules", "site-packages", ".venv", "venv", "dist-packages")

FRAME = re.compile(r'File "(?P<f1>[^"]+)", line (?P<l1>\d+)'
                   r"|(?<![\w./\\:-])(?P<f2>[\w./\\:-]+\.(?:py|[cm]?[jt]sx?|go|rs|java|kt|rb|php|cc?|cpp|h))"
                   r":(?P<l2>\d+)")
PY_ERROR = re.compile(r"^[\w.]*(?:Error|Exception|Exit|Interrupt|Warning)\b.*$")
ANY_ERROR = re.compile(r"error|fail|panic|assert|exception|cannot|undefined", re.I)
KEY_PATTERNS = [re.compile(p) for p in (
    r"^E\s+\S",                                            # pytest assertion detail
    r"^FAILED ",                                            # pytest summary line
    r"^(?:Uncaught )?[\w.]*(?:Error|Exception)\b",          # Node and most other runtimes
    r"^[\w./-]+\.go:\d+:",                                 # go test message
    r"panicked at|^panic:|^error(?:\[E\d+\])?:",            # Go and Rust panics, compiler errors
)]
BANNER = re.compile(r"^[=\-_*#~\s]{3,}$|^[=\-_*#~]{2,}.*[=\-_*#~]{2,}$")

HINTS = [
    (r"ModuleNotFoundError|ImportError|Cannot find module",
     "A dependency or import path is wrong: check it is installed and the name is exact."),
    (r"AssertionError|assert|expected .* (got|but)",
     "A check failed: print expected and actual values, then find where the actual one is made."),
    (r"NoneType|undefined|null|nil pointer",
     "Something is empty that was assumed to exist: find which call returned nothing."),
    (r"KeyError|IndexError|out of range|not found",
     "A lookup missed: print the key or index and the container you looked in."),
    (r"SyntaxError|unexpected token|expected .*found",
     "The file does not parse: look at the reported line and the line before it."),
    (r"Permission denied|EACCES",
     "A permission problem: check the path, the user and the file mode."),
    (r"EADDRINUSE|Address already in use",
     "The port is taken: stop the other process or choose another port."),
    (r"ECONNREFUSED|Connection refused",
     "Nothing is listening there: start the service or fix the address and port."),
    (r"timed out|timeout",
     "It hangs or is slow: find the call that waits (network, lock, loop) before raising limits."),
]


def clip(output):
    """Bound the size of captured output so that parsing stays fast."""
    return "\n".join(line[:MAX_LINE] for line in output[-MAX_OUTPUT:].splitlines())


def execute(command, timeout):
    """Run a command. Returns (exit code or None on timeout, combined output, seconds)."""
    started = time.time()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CI="1")
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace",
                              timeout=timeout, env=env, check=False)
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout}s", time.time() - started
    except OSError as error:
        return 127, str(error), time.time() - started
    return done.returncode, clip(done.stdout + done.stderr), time.time() - started


def pattern_match(lines):
    """First line matching the most specific error pattern that matches at all."""
    for pattern in KEY_PATTERNS:
        for line in lines:
            if pattern.search(line):
                return line
    return None


def generic_error(lines):
    content = [ln for ln in lines if not BANNER.match(ln)] or lines
    return next((ln for ln in content if ANY_ERROR.search(ln)), content[-1])


def key_error(output):
    """The single line that best says what went wrong."""
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    if not lines:
        return "(no output)"
    if "Traceback (most recent call last)" in output:
        matches = [ln for ln in lines if PY_ERROR.match(ln)]
        if matches:
            return matches[-1]
    return pattern_match(lines) or generic_error(lines)


def signature(command, error_line, location=""):
    """Same failure => same signature: same command, same place, same text ignoring numbers."""
    simple = re.sub(r"0x[0-9a-f]+|\d+", "N", error_line.lower())
    return hashlib.sha1(f"{command}|{location}|{simple}".encode()).hexdigest()[:12]


def local_path(name, cwd):
    """Resolve a path from a stack trace if it is a real file inside cwd."""
    full = os.path.realpath(name if os.path.isabs(name) else os.path.join(cwd, name))
    inside = full.startswith(os.path.realpath(cwd) + os.sep)
    ignored = any(part in full.split(os.sep) for part in IGNORED_DIRS)
    return full if inside and not ignored and os.path.isfile(full) else None


def frames(output, cwd):
    """Unique (path, line) pairs from the output, nearest to the error first."""
    found = []
    for match in FRAME.finditer(output):
        name = match.group("f1") or match.group("f2")
        line = int(match.group("l1") or match.group("l2"))
        path = local_path(name, cwd)
        if path and (path, line) not in found:
            found.append((path, line))
    if "Traceback (most recent call last)" in output:
        found.reverse()
    return found[:MAX_FRAMES]


def context(path, line, cwd):
    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    first = max(1, line - CONTEXT_LINES)
    last = min(len(lines), line + CONTEXT_LINES)
    rows = [f"{'>' if n == line else ' '} {n:4}  {lines[n - 1]}" for n in range(first, last + 1)]
    return f"{os.path.relpath(path, cwd)}:{line}\n" + "\n".join(rows)


def hint_for(output):
    for pattern, text in HINTS:
        if re.search(pattern, output, re.I):
            return text
    return "Reduce it to the smallest input that still fails, then test one guess at a time."


def default_log():
    """A per-project log in the temp folder, so it never ends up in a commit."""
    key = hashlib.sha1(os.path.realpath(os.getcwd()).encode()).hexdigest()[:10]
    return os.path.join(tempfile.gettempdir(), f"kamaal-debug-{key}.json")


def load_log(path):
    """Log entries (dicts only). A damaged log is reported and replaced."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        print(f"warning: {path} is damaged; starting a new log", file=sys.stderr)
        return []
    return [entry for entry in data if isinstance(entry, dict)] if isinstance(data, list) else []


def save_log(path, entries):
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(entries[-200:], handle, indent=1)
    except OSError as error:
        print(f"warning: could not write the log: {error}", file=sys.stderr)


def streak(entries, command, sig):
    """How many most recent runs of this command failed with this same error."""
    count = 0
    for entry in reversed([e for e in entries if e.get("command") == command]):
        if entry.get("verdict") == "FAIL" and entry.get("signature") == sig:
            count += 1
        else:
            break
    return count


def verdict_of(results):
    failed = sum(1 for code, _, _ in results if code != 0)
    if failed == 0:
        return "PASS"
    return "FAIL" if failed == len(results) else "FLAKY"


def diagnose(results, cwd):
    """(error line, top frame, report lines) for the first failing run."""
    _, output, _ = next(r for r in results if r[0] != 0)
    error = key_error(output)
    found = frames(output, cwd)
    report = [f"ERROR: {error}"]
    report += ["\n" + context(path, line, cwd) for path, line in found]
    report.append("\nLast output:\n" + output.strip()[-1500:])
    report.append("\nHINT: " + hint_for(output))
    top = f"{os.path.relpath(found[0][0], cwd)}:{found[0][1]}" if found else ""
    return error, top, report


def summary_line(verdict, results):
    passed = sum(1 for code, _, _ in results if code == 0)
    seconds = sum(r[2] for r in results)
    return f"{verdict}: {passed}/{len(results)} runs passed ({seconds:.1f}s)"


def record_run(log, text, verdict, sig, error):
    """Append this run to the log and return all entries."""
    entries = load_log(log)
    entries.append({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "command": text,
                    "verdict": verdict, "signature": sig, "error": error})
    save_log(log, entries)
    return entries


def outcome(verdict, repeats):
    """(exit code, advice lines) for a verdict and the current failure streak."""
    if verdict == "FLAKY":
        return 4, ["\nFLAKY: it passes sometimes. Look for shared state, run order, time, "
                   "randomness, network or a race."]
    if verdict == "FAIL" and repeats >= STUCK_AFTER:
        return 3, [f"\nSTOP: the same failure happened {STUCK_AFTER} times in a row. Do not try "
                   "a fourth fix. Tell the user: what you tried, what you ruled out, what you need."]
    return (0 if verdict == "PASS" else 1), []


def emit(text):
    """Print, ignoring a closed pipe (for example `| head`)."""
    try:
        print(text)
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def cmd_run(args):
    """Run the command, explain failures, log the run, stop when stuck."""
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or not 1 <= args.repeat <= MAX_REPEAT or not 1 <= args.timeout <= MAX_TIMEOUT:
        print(f"Usage: debug.py run [--repeat 1-{MAX_REPEAT}] [--timeout 1-{MAX_TIMEOUT}] "
              "-- COMMAND ...")
        return 2
    results = [execute(command, args.timeout) for _ in range(args.repeat)]
    verdict = verdict_of(results)
    lines = [summary_line(verdict, results)]
    error, top = "", ""
    if verdict != "PASS":
        error, top, report = diagnose(results, os.getcwd())
        lines += report
    text = shlex.join(command)
    sig = signature(text, error, top) if error else ""
    entries = record_run(args.log or default_log(), text, verdict, sig, error)
    code, advice = outcome(verdict, streak(entries, text, sig))
    emit("\n".join(lines + advice))
    return code


def cmd_history(args):
    entries = load_log(args.log or default_log())
    for entry in entries[-20:]:
        print(f"{entry.get('time') or ''}  {str(entry.get('verdict') or ''):5}  "
              f"{entry.get('command') or ''}  {str(entry.get('error') or '')[:80]}")
    print(f"{len(entries)} run(s) logged")
    return 0


def cmd_clear(args):
    with contextlib.suppress(FileNotFoundError):
        os.remove(args.log or default_log())
    print("log cleared")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Debugging helper")
    sub = parser.add_subparsers(dest="action", required=True)
    run = sub.add_parser("run")
    run.add_argument("--repeat", type=int, default=1)
    run.add_argument("--timeout", type=int, default=120)
    run.add_argument("command", nargs=argparse.REMAINDER)
    run.set_defaults(handler=cmd_run)
    sub.add_parser("history").set_defaults(handler=cmd_history)
    sub.add_parser("clear").set_defaults(handler=cmd_clear)
    for child in sub.choices.values():
        child.add_argument("--log", default=None)
    return parser


def main():
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
