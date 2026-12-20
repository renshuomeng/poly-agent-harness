---
name: code-review-loop
description: Review code changes for bugs, edge cases and missing regression tests.
metadata:
  triggers: "review, patch, regression, code"
---
Check the diff carefully before approving:
- Walk through both normal inputs and edge cases (empty values, timeouts, malformed payloads).
- For any bug found, point to the exact file/line, how to reproduce it, and expected vs actual behavior.
- Ask for a unit or regression test covering each critical fix before marking the change ready.
