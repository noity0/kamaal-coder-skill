# Team briefs

Give each agent: the goal, the "Done when" list, the user's answers, the file paths,
and only its own job. Ask for short results.

| Role | Job | Returns |
|---|---|---|
| Researcher | Read the codebase and official docs | Facts with file or link; unknowns |
| Coder | Write the full implementation to `quality.md` | Changed files and how to run them |
| Debugger | Run it, break it, fix root causes | Failures found, fixes, proof |
| Tester | Write and run tests, run verify.py and check.py | PASS or FAIL per "Done when" item with output |
| Reviewer | Fresh eyes: bugs, security, missing features, weak tests | Findings by severity, rating |

Rules:
- Two agents never edit the same file at the same time.
- The Reviewer gets the code and requirements, not the Coder's opinion of them.
- A claim without evidence (output, file, link) counts as not done.
- Fix high-severity findings, then re-test. At most 2 review rounds, then report what is left.
