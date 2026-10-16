# Mutation check (example-pfa-counts-pinned-all), 2026-10-16

One E04 invariant ('candidate count matches provider', src/render/example/models/CandidateSweepModel.cpp) was forced to return NotApplicable on every step, only nosp_candidate_sweep_model_tests was rebuilt, and the test was run; then the source was restored from a byte copy (cmp: identical), rebuilt and run again.

```
== mutated: 'candidate count matches provider' forced to n/a
CHECK C:/Users/silent/Github/NOSP-/tests/render/examples/test_candidate_sweep_model.cpp:183: out.str().find("VERIFY OK") != std::string::npos
CHECK C:/Users/silent/Github/NOSP-/tests/render/examples/test_candidate_sweep_model.cpp:184: out.str().find("VERIFY OK (2768 steps, 13840 checks: 13840 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos
candidate_sweep_model: 32 checks, 0 failures, 2752 level-0 steps walked
exit=1
== reverted
candidate_sweep_model: 32 checks, 0 failures, 2752 level-0 steps walked
exit=0
```

Result: the pinned line 'VERIFY OK (2768 steps, 13840 checks: 13840 pass, 0 red, 0 n/a, 2 level(s))' (test_candidate_sweep_model.cpp:184) and the generic 'VERIFY OK' check both fail under the mutation (exit 1); after the revert the test passes (exit 0). (The 'N checks, 0 failures' summary line is printed before the verify block, so it does not include those two failures; the exit code does.)
