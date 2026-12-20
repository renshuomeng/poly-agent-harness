---
name: code-review-loop
description: Review a patch for correctness, regression risk and reproducibility.
metadata:
  triggers: "review, patch, regression, code"
---
Identify the behavior the patch promises to preserve. Trace one normal input
and one boundary input through the changed path. For each defect, give the
location, a minimal reproducer, expected behavior and observed behavior.
Separate verified failures from hypotheses. Request a regression test for
each blocker and state what evidence would resolve it. Never claim a test ran
without its output.
