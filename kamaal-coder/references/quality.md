# Code quality standard

Quality here means: it is correct, other people can read and change it, it fails safely, and
you have evidence for all three. `scripts/quality.py` checks part of this; the rest is your
judgement and the Reviewer's.

## 1. Design note (before code)
Write at most 8 lines:
- Inputs and outputs, with types and limits
- Data shapes and where state lives
- Error cases: what can fail and what the user sees
- Edge cases: empty, huge, duplicate, unicode, concurrent, offline
- The boundaries between parts (who calls whom)
- Not building: what is out of scope

## 2. While writing
**Correctness**
- Finish every feature. No TODOs, stubs, "rest is the same" or fake data shown as real.
- Check every boundary: first, last, empty, one item, off-by-one.
- Verify unfamiliar or fast-changing APIs in official docs. Never guess a function name.

**Clarity**
- Names say what a thing is or does. A function does one job and fits on a screen.
- Early returns instead of deep nesting. No copy-paste blocks: extract the shared part.
- A comment explains why, never what. Delete commented-out code.

**Robustness**
- Validate input at the edges. Fail early with a message that says what to fix.
- Never swallow an error. Catch the specific error you can handle; let the rest rise.
- Close files, connections and locks (context managers, `finally`). Time out network calls.
- Make repeated actions safe where possible (retry, double click, restart).

**Security** (details in `security.md`)
- Secrets come from the environment, never from source. Parameterise queries. Escape output.

**Performance**
- Choose the right structure first (set or dict for lookups). Avoid queries inside loops.
- Measure before optimising anything else.

**Dependencies**
- Add one only when it clearly earns its place. Pin versions.

## 3. Language notes
- **Python:** type hints on public functions, `pathlib`, context managers, f-strings, no
  mutable defaults, `is None`, specific exceptions, small modules.
- **JavaScript/TypeScript:** `const` by default, `===`, async/await with try/catch, no
  floating promises, `textContent` not `innerHTML`, strict TypeScript, no `any` without reason.
- **Go:** check every `error`, `defer` cleanup, pass `context.Context`, table-driven tests.
- **Rust:** no `unwrap()` outside tests, return `Result`, let the compiler guide ownership.
- **UI:** works at phone width, loading, empty and error states, visible focus, labels on inputs.
- **Databases:** migrations, indexes for lookups you actually do, transactions for multi-step writes.

## 4. Self-review checklist (do it before the quality gate)
Read the whole diff as a stranger and look for:
- [ ] A path that was never run (error branch, empty input)
- [ ] Off-by-one, wrong comparison, wrong variable after copy-paste
- [ ] Value that can be null, empty or the wrong type
- [ ] Resource opened and never closed; work done inside a loop that belongs outside
- [ ] Input that reaches a query, shell, file path or HTML unchecked
- [ ] Two things that can happen at once or in a different order
- [ ] A name that lies; a function doing two jobs; a magic number
- [ ] Anything you assumed but did not check

## 5. Red flags: stop and fix
`except: pass`, `eval`, `shell=True`, a function over 50 lines, nesting over 4 levels,
a test that cannot fail, a secret in code, "it works on my machine", "I will add tests later".

## 6. After writing
- Re-run the tests. Run `quality.py`, `verify.py` and `check.py`.
- Remove dead code and debug prints. Update the run instructions.
- Leave unrelated files untouched.
