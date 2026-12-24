# Debugging method

1. **Reproduce** it. Write down the exact command, input and error.
2. **Read** the whole error and the first line of your own code in the stack trace.
3. **Narrow** it: smallest failing input, last working version, `git diff`, binary search.
4. **One hypothesis at a time.** Say what you expect, then check it with a log, test or debugger.
5. **Fix the root cause**, not the symptom. Do not hide errors with empty `except` or `catch`.
6. **Prove it:** the failing test now passes and the other tests still pass.
7. **Look for siblings:** the same mistake elsewhere in the project.

After 3 failed fixes, stop. Report what you know, what you ruled out and what you need.
