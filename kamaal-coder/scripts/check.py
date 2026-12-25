#!/usr/bin/env python3
"""Flag leftover placeholders and likely hard-coded secrets. Usage: check.py <folder>

Exit: 0 = clean, 1 = findings, 2 = bad usage. A simple pattern scan, not a security audit.
A line containing `kamaal:ignore` is listed as ignored. Real key formats are always reported.
"""
import os
import re
import sys

SKIP = {".git", "node_modules", "venv", ".venv", "dist", "build", "target", "__pycache__"}
EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".c", ".cpp", ".h", ".cs",
       ".go", ".rs", ".php", ".rb", ".swift", ".dart", ".html", ".css", ".sh", ".vue",
       ".svelte", ".sql", ".xml", ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg",
       ".properties", ".env"}
CONFIG_EXT = {".yml", ".yaml", ".sh", ".ini", ".cfg", ".properties", ".env"}
PLACEHOLDER = re.compile(r"((#|//|/\*|<!--)|^\s*\*)\s*(TODO|FIXME)\b|rest of (the )?code|"
                         r"raise NotImplementedError")
KEY_ONLY_EXT = {".pem", ".key", ".md", ".txt", ""}
NAME = (r"""(?i:[\w-]*(api[_-]?key|secret([_-]?access)?([_-]?key)?|access[_-]?key|token|"""
        r"""passw(or)?d|[_-]pass|[_-]pwd))(?![\w-])""")
ASSIGNED = re.compile(
    NAME + r"""["']?\s*(?::\s*\w+\s*)?(?::=|=|:)\s*(?P<quote>["'])(?P<value>(?:(?!(?P=quote)).){8,})(?P=quote)""")
BARE = re.compile(r"^\s*(?:-\s*)?(?:(?:export|ENV|ARG)\s+)?" + NAME +
                  r"""\s*[:=]\s*(?P<value>[^\s"'#]{8,})""")
KNOWN_KEY = re.compile(
    r"(?<![A-Za-z0-9_-])(gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{22,}|sk-[A-Za-z0-9_-]{20,}|"
    r"sk_live_[A-Za-z0-9]{16,}|xox[abprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|AKIA[0-9A-Z]{16})"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----")
URL_PASSWORD = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@\"']+:(?P<value>[^\s/@\"']{3,})@")
FAKE = re.compile(r"(?i)^(\$\{|\$\(|\$[A-Z_]+$|<|\{|%|process\.env|os\.|your[_-]|example|"
                  r"change[_-]?me|placeholder|[x*.]+$)")
IGNORE = "kamaal:ignore"


def line_kind(line, is_config, keys_only):
    """Classify one line as key, secret, placeholder or None."""
    if KNOWN_KEY.search(line):
        return "key"
    if keys_only:
        return None
    rules = [ASSIGNED, URL_PASSWORD] + ([BARE] if is_config else [])
    for rule in rules:
        match = rule.search(line)
        if match and not FAKE.search(match.group("value")):
            return "secret"
    if PLACEHOLDER.search(line):
        return "placeholder"
    return None


def classify(name):
    """(is_config, keys_only, wanted) for a file name."""
    ext = os.path.splitext(name)[1].lower()
    is_config = ext in CONFIG_EXT or name.startswith((".env", "Dockerfile"))
    keys_only = ext in KEY_ONLY_EXT and not is_config
    return is_config, keys_only, ext in EXT or is_config or keys_only


def scan_file(path, is_config, keys_only):
    """(findings, ignored) for one file."""
    findings, ignored = [], []
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for number, line in enumerate(handle, 1):
            kind = line_kind(line, is_config, keys_only)
            if kind and kind != "key" and IGNORE in line:
                ignored.append((path, number, kind))
            elif kind:
                findings.append((path, number, "secret" if kind == "key" else kind))
    return findings, ignored


def scan(root):
    """Return (findings, ignored). Real key formats cannot be ignored."""
    me = os.path.realpath(__file__)
    findings, ignored = [], []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in files:
            path = os.path.join(folder, name)
            is_config, keys_only, wanted = classify(name)
            if not wanted or os.path.realpath(path) == me or not os.path.isfile(path):
                continue
            found, skipped = scan_file(path, is_config, keys_only)
            findings += found
            ignored += skipped
    return findings, ignored


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        print("Usage: check.py <folder>")
        return 2
    findings, ignored = scan(sys.argv[1])
    for path, number, kind in findings:
        print(f"{path}:{number}: {kind}")  # line text is not printed, to avoid leaking secrets
    for path, number, kind in ignored:
        print(f"{path}:{number}: ignored {kind}")
    print(f"{len(findings)} finding(s), {len(ignored)} ignored")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
