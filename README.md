# Kamaal Coder

A skill for AI coding agents: **plan small, design first, code in tested slices, pass a quality gate, debug with evidence, and report honestly.**

Kamaal Coder is a set of instructions plus four small Python scripts (no packages to install). It tells an agent how to
handle a coding task from the first plan to the final report. It does not contain a model and
cannot make a weak model strong; it gives a capable agent a disciplined routine.

## Contents
- [How it works](#how-it-works)
- [What "quality" means here](#what-quality-means-here)
- [Installation](#installation)
- [Usage](#usage)
- [The team](#the-team)
- [Scripts](#scripts)
- [Rating system](#rating-system)
- [Repository layout](#repository-layout)
- [Limitations](#limitations)
- [Troubleshooting](#troubleshooting)

## How it works

| Step | What happens |
|---|---|
| 0. Size | The task is classed as Quick, Standard or Big |
| 1. Plan | A master plan of at most 12 lines: goal, "done when", steps, main risk |
| 2. Questions | One important question with options, plus one optional "extra details" question. The agent then waits |
| 3. Team | Researcher, Coder, Debugger, Tester, Reviewer |
| 4. Design and code | A design note of at most 8 lines, then small slices (test, code, run), a mandatory self-review, and the quality gate |
| 5. Test | Normal, empty, bad and edge-case input |
| 6. Debug and verify | Failures go through `debug.py`. At the end run `verify.py`, `quality.py` and `check.py`, then use it like a real user |
| 7. Report | What was built, what was tested, what was not, and a score out of 10 |

Quick tasks use a smaller team (the agent codes, a fresh Reviewer checks). Big tasks are built
in milestones and keep notes in `KAMAAL_PROGRESS.md`, so work can resume later.

The idea is to save tokens on talk and planning, not on the code.

**When it does not wait:** if you say "don't ask", or nobody can answer (a scheduled run), the
agent states its assumption and continues. It still asks before anything irreversible, such as
deleting, force-pushing, deploying or spending money.

## What "quality" means here

The skill does not claim that code becomes "10x better". Quality is not a single number. It
makes five things routine, and each one leaves evidence you can check:

| Habit | Evidence |
|---|---|
| Design before code | The 8-line design note |
| Build and run in small slices, test first | Tests that failed before they passed |
| Self-review of the whole diff against a checklist | The report says what was looked for |
| Automatic quality gate | `quality.py` output: 0 errors, warnings fixed or justified |
| A fresh Reviewer who did not write the code | Review findings |

The effect on real tasks has not been measured yet (see [Limitations](#limitations)).

## Installation

### Claude app (phone or web)
1. Open [`kamaal-coder.skill`](kamaal-coder.skill) and download it.
2. Upload it in Claude's Skills settings. If an older version is installed, replace it.

Skill uploads depend on your plan and your organisation's settings.

### Claude Code

    git clone https://github.com/noity0/kamaal-coder-skill
    mkdir -p ~/.claude/skills
    cp -r kamaal-coder-skill/kamaal-coder ~/.claude/skills/

To update, run `git pull` and copy the folder again.

### Other AI agents
Give the agent the whole `kamaal-coder/` folder and say: "Follow SKILL.md. SKILL_DIR is that folder."

## Usage

    Use kamaal-coder: build a to-do web app that works offline.
    Use kamaal-coder: the login button does nothing, find and fix it.
    Use kamaal-coder: review this project for security problems.

The agent replies in the language you write in.

## The team

| Role | Job |
|---|---|
| Researcher | Reads the code and official documentation, reports facts with sources |
| Coder | Writes the full implementation |
| Debugger | Runs it, breaks it, fixes root causes |
| Tester | Writes and runs tests, reports PASS or FAIL with output |
| Reviewer | A fresh agent that did not write the code |

If your tool cannot start sub-agents, one agent plays the roles in turn and must say so.
A review by the code's own author is weaker, and the report has to mention it.

## Scripts

Both need Python 3 and no extra packages.

### verify.py

    python3 kamaal-coder/scripts/verify.py path/to/project

**It runs the project's own code.** Use it only on code you trust.

| Project | What runs |
|---|---|
| Python | Syntax check, then `pytest` if installed, else `unittest` |
| JavaScript | `node --check` on `.js`, `.cjs`, `.mjs` |
| Node packages | `npm run lint`, `build` and `test` when defined (install dependencies first) |
| Go | `go test -v ./...` |
| Rust | `cargo test` |
| TypeScript, JSX | Only through your `build` script |
| Java, Kotlin, C, C++, C#, PHP, Ruby, Swift, Dart | Not run; reported as `[SKIP]` |

| Exit code | Result | Meaning |
|---|---|---|
| 0 | PASS | Tests passed and nothing was skipped |
| 1 | FAIL | Something failed |
| 2 | PARTIAL or NOT VERIFIED | A step was skipped, or no test ran |

### check.py

    python3 kamaal-coder/scripts/check.py path/to/project

Reports `TODO`/`FIXME` comments, `raise NotImplementedError` and likely hard-coded secrets, as file, line and type.
It never prints the line, so a secret is not copied into logs. Exit codes: 0 clean,
1 findings, 2 wrong usage.

For a confirmed false alarm, add `kamaal:ignore` on that line. Ignored lines are listed in the
output. Recognised key formats (GitHub, AWS and similar) cannot be ignored. Markdown, text and
key files are checked for those formats only.

### quality.py

    python3 kamaal-coder/scripts/quality.py path/to/project [--strict]

The quality gate. It does not run your code; it reads it.

| Python rule | Level | Meaning |
|---|---|---|
| `syntax` | error | The file does not parse |
| `bare-except`, `swallowed-error` | error | Errors caught and thrown away |
| `mutable-default` | error | `def f(x=[])` |
| `eval`, `shell-command` | error | `eval`, `exec`, `os.system`, `subprocess(..., shell=True)` |
| `debugger-left` | error | `pdb`, `breakpoint()` left in |
| `long-function` | warn | More than 50 lines |
| `complex` | warn | Complexity over 10 (branches, loops, conditions) |
| `deep-nesting` | warn | More than 4 levels (an `elif` chain does not count as nesting) |
| `many-params` | warn | More than 6 parameters |
| `no-docstring` | warn | Public function over 15 lines without one |
| `empty-handler`, `none-compare` | warn | Specific error ignored; `== None` |

Python also gets `unsafe-deserialize` (warn): `pickle.load(s)`, `marshal.load(s)`, `yaml.load` without a Loader.

JavaScript and TypeScript get pattern checks only, after comments and strings are removed:
`eval`, `debugger`, empty `catch`, `innerHTML =`, `console.log`, `var`, `==` (but `== null` is allowed).
An unreadable file (broken symlink, no permission) is reported as an `unreadable` warning.

Findings from `ruff` count as errors. It also runs `ruff` (Python), `mypy` (only if you configure it) and `eslint` (only if an eslint
config exists) when they are installed. Without a ruff config of your own it uses a fixed basic
rule set, so results do not depend on your machine. A tool that is not installed is listed under
"Tools not run". An eslint config is code, so use the gate only on projects you trust.

| Exit code | Meaning |
|---|---|
| 0 | No errors (warnings are allowed unless `--strict`) |
| 1 | Errors, or any warning with `--strict` |
| 2 | Nothing could be checked |

Add `kamaal:ignore` on a line to ignore a finding; ignored lines are listed in the output.

### debug.py

    python3 kamaal-coder/scripts/debug.py run [--repeat N] [--timeout S] -- COMMAND ...
    python3 kamaal-coder/scripts/debug.py history
    python3 kamaal-coder/scripts/debug.py clear

The debugger. **It runs your command**, so use it only on code you trust. It prints:

- the key error line (for Python, the last exception line of the traceback)
- the source code around each stack frame that lies inside your project (Python, Node, Go, Rust, Java and more); library frames are skipped
- a hint for common errors (missing module, failed assertion, `None`, missing key, port in use, refused connection, timeout)

Every run is written to a log file in your temp folder (one per project folder), so it never
ends up in a commit. Use `--log FILE` to choose another file. A damaged log is reported and
replaced. `--repeat` accepts 1 to 100 and `--timeout` 1 to 3600 seconds.

| Exit code | Meaning |
|---|---|
| 0 | PASS |
| 1 | FAIL |
| 2 | Bad usage |
| 3 | STOP: the same failure three runs in a row. Do not try a fourth fix; report instead |
| 4 | FLAKY: with `--repeat N`, some runs passed and some failed |

Two failures count as "the same" when the command, the top stack frame inside your project and
the error line all match, ignoring numbers and memory addresses. A passing run resets the count.
For pytest the error line is the first `E` detail line, for Go the first `file.go:line:` message,
for Node the first `...Error:` line.

## Rating system

| Area | Points |
|---|---|
| Works: every "done when" item run and passed | 4 |
| Tested: normal, empty and bad input | 2 |
| Safe: no secrets, inputs validated | 1 |
| Quality: `quality.py` shows 0 errors, no unexplained warnings, no major design flaw found by the Reviewer | 2 |
| Docs: a new person can run it | 1 |

Code that was never run scores at most 5. A failing "done when" item caps the score at 6.
Errors from `quality.py` cap it at 7; if the gate was not run, the Quality area scores 0.
The score is the agent's own judgement, not an independent certificate.

## Repository layout

    kamaal-coder/
      SKILL.md              main workflow
      references/           team, quality, rating, debugging, research, security
      scripts/              verify.py, quality.py, debug.py, check.py
    tests/                  tests for the four scripts
    .github/workflows/      runs the tests on every push
    kamaal-coder.skill      packaged skill for upload
    CHANGELOG.md
    LICENSE

## Development

    python3 -m unittest discover -s tests -v

Node, Go and Rust tests are skipped when those tools are not installed.

## Limitations
- Instructions can be ignored or misread by an agent. Check important work yourself.
- `check.py` matches common patterns only. It is not a security audit.
- `quality.py` measures size, complexity and a list of risky patterns. It cannot tell whether
  the design is good or the code does what the user wanted. JavaScript and TypeScript get far
  fewer checks than Python.
- `debug.py` points at the evidence; it does not find the bug for you. Its "same failure" test is
  a heuristic: a changing error message can hide a repeat, and a constant one can merge two
  different bugs.
- `verify.py` is only as good as the project's tests.
- Java, C#, C++, PHP, Swift and other languages are not run by `verify.py`.
- `verify.py` trusts what your test command prints. A script that only prints "5 passed" fools it.
- The full workflow has not yet been measured on a set of real coding tasks.

## Troubleshooting

| Problem | Fix |
|---|---|
| `NOT VERIFIED` | Add tests, or check the project by hand and say so |
| `quality.py` says `NOT CHECKED` | It found no Python or JS/TS files in that folder |
| `debug.py` says `STOP` | Same failure three times: stop and report what you tried |
| `PARTIAL` | Read the `[SKIP]` lines; often a tool or build script is missing |
| `npm run ...` fails | Run `npm install` first |
| Skill not used | Name it in your message: "use kamaal-coder" |

## License
MIT. See [LICENSE](LICENSE).
