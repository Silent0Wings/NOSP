# Headroom best-constant note (2026-11-15)

Owner decision 40g (2026-11-15). Scope: `src/tools/HeadroomEvaluator.cpp` (nosp_eval).

Old headroom numbers used an in-sample constant. The "best constant cell" baseline was
chosen on the same held-out (evaluated) views that it was then scored on, so the
constant baseline was flattered. Earlier reports therefore show a best constant that is
stronger than a split-clean constant would be.

What changed:
- `--train-views <file>` (text file, one training viewId per line) chooses the best
  constant on the training views and scores it on the evaluated views. It is reported
  as `best_const_train`.
- The old in-sample figure is still printed and reported as `best_const_in_sample`
  (reported only, for comparison with earlier reports).
- Without `--train-views` the in-sample constant is used and the warning line
  "in-sample best constant (no training split given)" is printed.

Comparing an old report with a new one: the `best_const_in_sample` row of a new report
is the figure the old report showed. Compare the model against `best_const_train` for
the split-clean number.
