# Team briefs

Give each agent: the goal, the "Done when" list, the user's answers, the file paths,
and only its own job. Ask for short results.

| Role | Job | Returns |
|---|---|---|
| Researcher | Read the codebase and official docs | Facts with file or link; unknowns |
| Coder | Write the design note, then code in tested slices to `quality.md`; self-review | Design note, changed files, how to run them |
| Debugger | Reproduce failures with `debug.py`, find root causes, fix them | Hypotheses tried, root cause, fix, proof |
| Tester | Write and run tests; run `verify.py`, `quality.py`, `check.py` | PASS or FAIL per "Done when" item with output |
| Reviewer | Fresh eyes: read the design note, the diff and the quality output | Findings by severity, rating |

Rules:
- Two agents never edit the same file at the same time.
- The Reviewer gets the code, the design note and the requirements, not the Coder's opinion.
  It must hunt for bugs with the self-review checklist, not just skim.
- A claim without evidence (output, file, link) counts as not done.
- Fix high-severity findings, then re-test. At most 2 review rounds, then report what is left.
- A Debugger that gets `STOP` (exit 3) from `debug.py` reports back instead of trying again.
