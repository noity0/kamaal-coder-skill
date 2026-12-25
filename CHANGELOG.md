# Changelog

## 2.1.0
- `quality.py`: a quality gate (function size, complexity, nesting, swallowed errors, risky calls,
  mutable defaults, leftover debuggers; ruff, mypy and eslint when available)
- `debug.py`: a debugger that shows the real error and the code around it, detects flaky
  failures, logs runs and stops after the same failure three times
- Workflow: design note before code, tested slices, mandatory self-review, quality gate
- Rewritten quality and debugging guides; rating now includes a Quality area
- The scripts pass their own quality gate (`--strict`), which CI now runs

## 2.0.0
- Task sizing (Quick, Standard, Big) and a progress file for big tasks
- New guides: debugging, research, security
- `check.py`: `kamaal:ignore` marker for false alarms
- Tests for the Node, Go and Rust paths of `verify.py`
- GitHub Actions workflow
- Detailed English README
- Skipped, ignored or unrun tests now give PARTIAL instead of PASS
- `check.py` finds more secret forms and lists ignored lines

## 1.0.0
- First release
