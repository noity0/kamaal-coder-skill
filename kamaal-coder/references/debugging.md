# Debugging method

Debugging is finding out which of your beliefs is wrong. Do it in this loop and use the tool.
`$SKILL_DIR` is the folder that contains SKILL.md.

## The loop
1. **Reproduce** with the debugger, so every run is logged:

       python3 "$SKILL_DIR/scripts/debug.py" run -- <exact command>

2. **Read** its output: the `ERROR:` line first, then the code lines around each stack frame.
3. **Write one hypothesis** in a line: "I think X, because Y. If true, Z will show."
4. **Test the hypothesis** with the smallest check: a print with a label, an assertion, a
   smaller input. Change nothing else.
5. **Fix the root cause**, not the symptom. Do not hide errors with an empty `except`.
6. **Prove it:** run the same command again. Then the whole test suite.
7. **Look for siblings:** the same mistake elsewhere in the project.
8. **Add a regression test**, then `python3 "$SKILL_DIR/scripts/debug.py" clear`.

## Narrowing techniques
| Situation | Do this |
|---|---|
| Not sure where it breaks | Smallest failing input; delete code until it stops failing |
| It worked before | `git bisect run <test command>`, or `git diff` against the last good version |
| Wrong value somewhere | Print it at three places along the path and find the first wrong one |
| "Impossible" behaviour | Check assumptions: versions, environment, working folder, cached files |
| Third-party code | Read its source or docs for the exact version; reproduce with a tiny script |
| You are stuck | Explain the problem aloud, line by line; the wrong belief usually shows up |

## Flaky failures
Run `python3 "$SKILL_DIR/scripts/debug.py" run --repeat 10 -- <command>`. Exit 4 means FLAKY. Look for:
shared state between tests, run order, the clock or time zone, randomness, network, files left
behind, a race. Fix by removing the shared state or controlling time and randomness. Do not
"fix" it with `sleep` or by retrying.

## Language helpers
- **Python:** `python -X dev -W error`, `python -m pdb script.py`, `faulthandler` for hangs
- **Node:** `node --trace-warnings`, `node --inspect-brk`, look for unhandled promise rejections
- **Go:** `go test -race -run TestName -v`
- **Rust:** `RUST_BACKTRACE=1 cargo test -- --nocapture`
- **Web UI:** browser console, network tab, and the failing request's exact response

## When you are stuck
The debugger log counts repeats. After the same failure three times in a row it prints `STOP`
and exits 3. Do not try a fourth fix. ("The same" means the same command, the same place in the code and the
same error text, ignoring numbers.) Report to the user:
1. What fails, with the exact command and error
2. What you tried, and what each attempt showed
3. What you ruled out
4. Your best remaining hypothesis and what you need to test it
