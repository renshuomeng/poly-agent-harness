---
name: paper-experiment-audit
description: Audit experimental evidence before making a research claim.
metadata:
  triggers: "experiment, ablation, paper, baseline"
---
Map each claim to a metric, dataset split and matched baseline. Check for
leakage, mismatched compute and selection on test data. Specify paired seeds,
sample size and uncertainty estimation. Separate planned runs from observed
measurements. Return the weakest supported claim and the smallest additional
experiment that could change it.
