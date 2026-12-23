# Code quality standard

**Before writing**
- Read the existing code and follow its style, structure and libraries.
- Verify unfamiliar or fast-changing APIs in official docs. Never guess a function name.

**While writing**
- Finish every feature. No TODOs, stubs, "rest is the same" or fake data shown as real.
- Small functions, clear names, one job each. No copy-paste blocks.
- Validate input at the edges. Handle errors with useful messages; never swallow them.
- Config and secrets come from environment or settings, never from source code.
- Parameterise database queries, escape output, check file paths from users.
- Close files and connections. Set timeouts on network calls.
- Add a dependency only when it clearly earns its place.
- UI: works on a phone screen, has loading, empty and error states.

**After writing**
- Re-read the full diff as a stranger would.
- Remove dead code and debug prints.
- Update run instructions.
- Leave unrelated files untouched.
