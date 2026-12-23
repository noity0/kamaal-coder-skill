#!/usr/bin/env python3
"""Flag leftover placeholders and likely hard-coded secrets. Usage: check.py <folder>

Exit: 0 = clean, 1 = findings, 2 = bad usage. A simple pattern scan, not a security audit.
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
PLACEHOLDER = re.compile(r"(#|//|/\*|<!--)\s*(TODO|FIXME)\b|rest of (the )?code")
NAME = r"""(?i:[\w-]*(api[_-]?key|secret([_-]?key)?|token|passw(or)?d))(?![\w-])"""
ASSIGNED = re.compile(
    NAME + r"""["']?\s*(?::\s*\w+\s*)?(?::=|=|:)\s*(["'])(?P<value>(?:(?!\4).){8,})\4""")
BARE = re.compile(r"^\s*(?:-\s*)?(?:(?:export|ENV|ARG)\s+)?" + NAME +
                  r"""\s*[:=]\s*(?P<value>[^\s"'#]{8,})""")
KNOWN_KEY = re.compile(
    r"(?<![A-Za-z0-9_-])(gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{22,}|sk-[A-Za-z0-9_-]{20,}|"
    r"sk_live_[A-Za-z0-9]{16,}|xox[abprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|AKIA[0-9A-Z]{16})"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----")
URL_PASSWORD = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@\"']+:(?P<value>[^\s/@\"']{3,})@")
FAKE = re.compile(r"(?i)^(\$|<|\{|%|process\.env|os\.)|your[_-]|example|change[_-]?me|placeholder|"
                  r"^[x*.]+$")


def line_kind(line, is_config):
    if KNOWN_KEY.search(line):
        return "secret"
    rules = [ASSIGNED, URL_PASSWORD] + ([BARE] if is_config else [])
    for rule in rules:
        match = rule.search(line)
        if match and not FAKE.search(match.group("value")):
            return "secret"
    if PLACEHOLDER.search(line):
        return "placeholder"
    return None


def scan(root):
    me = os.path.realpath(__file__)
    findings = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in files:
            path = os.path.join(folder, name)
            ext = os.path.splitext(name)[1].lower()
            is_config = ext in CONFIG_EXT or name.startswith((".env", "Dockerfile"))
            if ext not in EXT and not is_config:
                continue
            if os.path.realpath(path) == me or not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8", errors="ignore") as handle:
                for number, line in enumerate(handle, 1):
                    kind = line_kind(line, is_config)
                    if kind:
                        findings.append((path, number, kind))
    return findings


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        print("Usage: check.py <folder>")
        return 2
    findings = scan(sys.argv[1])
    for path, number, kind in findings:
        print(f"{path}:{number}: {kind}")  # line text is not printed, to avoid leaking secrets
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
