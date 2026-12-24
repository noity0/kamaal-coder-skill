# Kamaal Coder

A skill for AI coding agents: **plan small, code well, test, verify, and report honestly.**

Kamaal Coder is a set of instructions plus two small Python scripts. It tells an agent how to
handle a coding task from the first plan to the final report. It does not contain a model and
cannot make a weak model strong; it gives a capable agent a disciplined routine.

## Contents
- [How it works](#how-it-works)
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
| 4. Code | Complete implementation, no placeholders |
| 5. Test | Normal, empty, bad and edge-case input |
| 6. Verify | Run `verify.py` and `check.py`, then use the result like a real user |
| 7. Report | What was built, what was tested, what was not, and a score out of 10 |

Quick tasks use a smaller team (the agent codes, a fresh Reviewer checks). Big tasks are built
in milestones and keep notes in `KAMAAL_PROGRESS.md`, so work can resume later.

The idea is to save tokens on talk and planning, not on the code.

**When it does not wait:** if you say "don't ask", or nobody can answer (a scheduled run), the
agent states its assumption and continues. It still asks before anything irreversible, such as
deleting, force-pushing, deploying or spending money.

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
Give the agent the whole `kamaal-coder/` folder and say: "Follow SKILL.md."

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

## Rating system

| Area | Points |
|---|---|
| Works: every "done when" item run and passed | 4 |
| Tested: normal, empty and bad input | 2 |
| Safe: no secrets, inputs validated | 2 |
| Clean: readable, no dead code | 1 |
| Docs: a new person can run it | 1 |

Code that was never run scores at most 5. A failing "done when" item caps the score at 6.
The score is the agent's own judgement, not an independent certificate.

## Repository layout

    kamaal-coder/
      SKILL.md              main workflow
      references/           team, quality, rating, debugging, research, security
      scripts/              verify.py, check.py
    tests/                  tests for the two scripts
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
- `verify.py` is only as good as the project's tests.
- Java, C#, C++, PHP, Swift and other languages are not run by `verify.py`.
- `verify.py` trusts what your test command prints. A script that only prints "5 passed" fools it.
- The full workflow has not yet been measured on a set of real coding tasks.

## Troubleshooting

| Problem | Fix |
|---|---|
| `NOT VERIFIED` | Add tests, or check the project by hand and say so |
| `PARTIAL` | Read the `[SKIP]` lines; often a tool or build script is missing |
| `npm run ...` fails | Run `npm install` first |
| Skill not used | Name it in your message: "use kamaal-coder" |

## License
MIT. See [LICENSE](LICENSE).
