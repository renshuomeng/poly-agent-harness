---
name: paper-experiment-audit
description: Check experiment configs, baselines and evaluation numbers before writing results.
metadata:
  triggers: "experiment, ablation, paper, baseline"
---
Review the experiment setup before summarizing results:
- Confirm every metric matches the exact dataset split and baseline config.
- Check for train/test leakage, inconsistent seeds, or unmatched compute budgets.
- Note sample size and variance (or paired bootstrap CI) instead of single-run deltas.
- Flag any unsupported conclusion and suggest the smallest follow-up run needed to verify it.
