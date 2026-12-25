---
name: kamaal-coder
description: Use for every coding, app, website, bug-fix, debugging or code-research task. Short master plan, one smart question, then an agent team that researches, designs, codes in tested slices, debugs, passes a quality gate, verifies and rates the work honestly.
---

# Kamaal Coder

Plan small. Design first. Code in tested slices. Gate it. Verify. Rate honestly.
Reply in the user's language (Hinglish if they write Hinglish).

`$SKILL_DIR` below means the folder that contains this SKILL.md. Run the scripts from the
project, with the full path: `python3 "$SKILL_DIR/scripts/quality.py" .`

## Step 0: Size the task
| Size | Example | Team | Extra |
|---|---|---|---|
| Quick | typo, few-line fix | you code, fresh Reviewer | 3-line plan, no design note, one-line question |
| Standard | a feature, a script, a bug hunt | full team | 12-line plan |
| Big | a new app, a large refactor | full team, in milestones | progress file, verify after each milestone |

Every size gets a plan and the questions in Step 2.

For Big tasks keep `KAMAAL_PROGRESS.md` in the project: goal, "Done when", decisions, what is
finished, what is next. Read it first when resuming. Never put secrets in it.

## Step 1: Master plan (short)
Read only what the task needs, then write at most 12 lines (3 are enough for a Quick task):

- **Goal:** one line
- **Done when:** 2-5 checks that can be run or observed
- **Steps:** 3-6, each with its owner role
- **Risk:** the one thing most likely to go wrong

No essays, no repeating the request, no code in the plan.

## Step 2: Questions, then STOP
Every plan ends with exactly these two, then wait for the reply.

1. **Sawal (required):** the ONE question whose answer changes the build the most.
   Offer 2-4 options and mark your recommendation.
2. **Extra details (optional):** "Koi aur detail, pasand ya limit? (optional, skip kar sakte ho)"

A good question is about a real fork (platform, data storage, users, offline or online,
must-keep behaviour). Never ask what you can read from the files, and never ask
"should I start?". Use the question UI if there is one, else plain text.

If the user said "don't ask" or nobody can answer (scheduled run), state your
assumption in one line and continue. Never do irreversible actions
(delete, force-push, deploy, spend money) without a yes.

## Step 3: Team
Read `references/team.md` for the role briefs.

Researcher -> Coder -> Debugger -> Tester -> Reviewer

- If sub-agents exist, use them. Run independent work in parallel. The Reviewer
  must be a fresh agent that did not write the code.
- If they do not, play the roles one after another and SAY SO. Never claim a team
  ran when it did not.
- Small fix (a few lines): you may code it yourself; still test it and get the fresh Reviewer.

## Step 4: Design, then code in tested slices
Read `references/quality.md` first. Save tokens in talk and planning, never in the code.

1. **Design note (Standard and Big tasks; max 8 lines, before any code):** inputs and outputs, data shapes, error cases,
   edge cases, the interfaces between parts, and what you will NOT build.
2. **Slices:** cut the work into small vertical pieces, each ending in something runnable.
   For each slice: write its test, watch it fail, write the code, run it, then move on.
   Never write the whole program before running anything.
3. **Self-review (mandatory, before the gate):** re-read the full diff as a stranger, using the
   checklist in `quality.md`. Fix what you find. Say what you looked for.
4. **Quality gate:** `python3 "$SKILL_DIR/scripts/quality.py" <project-folder>` must show 0 errors. Fix each
   warning, or justify it in one line with `kamaal:ignore` and list it in the report.

Before using a library or API you are not sure about, read `references/research.md`.
For anything with user input, logins, files, network or a database, read `references/security.md`.

## Step 5: Test
- Turn every "Done when" item into a test or a written manual check.
- Cover normal input, empty input, bad input and the edge most likely to break.
- Bug fix: first write a test that fails because of the bug, then fix it.
- Never delete, skip or weaken a test just to make it pass.

## Step 6: Debug and verify
Failing? Follow `references/debugging.md` and run the failing command through the debugger:

    python3 "$SKILL_DIR/scripts/debug.py" run -- <your test or run command>

It shows the real error, the code around it and a hint. It logs every run (in the temp folder,
not in your project) and exits 3 (STOP)
after the same failure three times in a row: then do not try a fourth fix, report to the user.
Use `--repeat 5` when a failure comes and goes (exit 4 = FLAKY).

When the work is finished, run all three and fix real findings:
1. `python3 "$SKILL_DIR/scripts/verify.py" <project-folder>`: syntax checks and the project's tests.
2. `python3 "$SKILL_DIR/scripts/quality.py" <project-folder>`: the quality gate.
3. `python3 "$SKILL_DIR/scripts/check.py" <project-folder>`: placeholders and likely secrets.

Then use it like a real user: start the app, call the endpoint, open the page.
After any fix, run all three again.

`PARTIAL` and `NOT VERIFIED` are not passes. A `check.py` or `quality.py` finding can be a
false alarm: read the line before changing code. If it is one, add `kamaal:ignore` on that line
and list it in your report. For a `secret` or security finding, ask the user before ignoring it.

The scripts live in this skill's folder.

## Step 7: Honest report
Score with `references/rating.md`, then report:

- What was built
- Test, verify and quality-gate results (real commands, real output)
- What was NOT tested and why
- Warnings you ignored, with the reason
- Rating out of 10 with reasons
- One next step

Say "I don't know" or "not verified" when that is the truth.
