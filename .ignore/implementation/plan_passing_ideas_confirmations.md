# Plan: confirmation ideas from the passing-ideas review (59-64)

**Plan Status:** Done 2026-11-08. All six ran in full: 59, 61 and 62 PASS; 60, 63 and 64 FAIL (section 4).

**Source:** the owner's goal of 2026-11-07 and round 7 (`.ignore/owner_decisions.md`), and the review `.ignore/review/passing_ideas_2026-11-07.md`. Backlog: `passing-ideas-review` in `.ignore/todo/todo.md`.

## 1. Why

The review found gate-design flaws in five of the seven passing ideas. Round 7 item 1 says each gets a confirmation idea in its own folder. Each confirmation keeps the original threshold and quantifier, uses at least 256 views and/or a baseline outside the model's choices, and has its gate written into `owner_decisions.md` before any code or run. The gates are in "Round 7 confirmation-idea gates (declared 2026-11-07, before any code or run)". Idea 14 gets no confirmation idea (item 7 there).

## 2. The ideas

| idea | confirms | what changes (nothing else does) | gate (threshold and quantifier unchanged) |
|---|---|---|---|
| `59_recursive_node_wise_confirm` | 09 | 1024 views, 256 held out (was 240 / 60) | every seed: depth-2 model / depth-2 heuristic < 1.0 |
| `60_rollback_vs_sah` | 43 | baseline = SAH as nosp_pred_eval rebuilds it (was the no-rollback tree); 1024 / 256 views; 120 epochs | every seed: learned rollback / SAH ≤ 0.99 |
| `61_hybrid_root_confirm` | 47 | 1024 / 256 views; H0 at 120 epochs | every seed: H1/H0 ≤ 1.0 and H1/heuristic < 1.0 |
| `62_classifier_rejittered_rays` | 56 | every arm counted on jitter seeds 1-4 pooled (idea 56 used the label grid, jitter 0); idea 56's models and picks read, not retrained | every seed: clf/SAH < 1, its CI upper bound < 1, CI upper bound of clf/constant < 1 |
| `63_hdc_3bands_fresh_seeds` | 23 | 8 fresh seeds 1101 ... 1808 | every seed: interleaved passes nosp_eval and cap pooled eta > 0.514 |
| `64_hdc_ensemble_fresh_seeds` | 24 | 8 ensembles of 4 from fresh seeds 2001-2032 | every ensemble: the same two criteria |

## 3. How each is built

- **Copies, not edits.** 59, 60, 61, 63 and 64 copy the original idea's `scripts/`, `configs/`, `run_all.bat` (and `tests/`, `CONTRACT.md` where present), then change only what the table lists. Every tool they launch is the original's, from `build/bin`; no C++ is copied. The original folders are untouched.
- **60:** the gate reads `sah_cost_rebuilt` from each arm's `nosp_pred_eval` `_views.csv`. The flow refuses to go on unless every arm was scored against the same SAH trees. `learned / no-rollback` (idea 43's criterion) and `SAH / no-rollback` (the fixed collapse-the-root rule) are reported, not gated.
- **62:**
  - Its own tool, `rjr_scorer` (`cpp/`, wired by one `add_subdirectory` block in the root `CMakeLists.txt`, as ideas 34-58 are), adapted from idea 58's `cwc_arm_timer` with the timing removed.
  - Per view it builds the classifier's tree, the SAH tree and the constant cell's tree once, with nosp_pred_eval's accept / reject decision on the label grid. It then counts each tree on jitter seeds 0-4.
  - Jitter 0 must reproduce idea 56's `arms.json` cost of every tree, or the flow refuses.
  - The inputs and inference stages are idea 58's, adapted: idea 56's full PASS is integrity-checked, and its graphs are re-run and must reproduce its picks.
  - The CI is idea 56's own direction bootstrap (`classifier_core.py`, pinned by sha256).
- **63 and 64** run on this machine only. The other machine's run of the same idea is the owner's (round 7 gates, items 5 and 6).

## 4. Execution log

Each idea first ran `--quick` (wiring only: all ended exit 4, never a result), then in full, one at a time (logs `.ignore/review/reruns_2026-11-07/<idea>.{quick,full}.log`).

| idea | confirms | original verdict | confirmation verdict | key numbers | verdict.json |
|---|---|---|---|---|---|
| 59 | 09 | PASS 3/3 (60 views) | **PASS 3/3** | model / heuristic 0.93939, 0.93248, 0.93856 at 256 held-out views | `playground/_output/59_recursive_node_wise_confirm/full/verdict.json` |
| 60 | 43 | PASS 3/3 (vs no-rollback) | **FAIL 0/3** | learned / SAH 1.00000, 0.99969, 0.99986 (gate ≤ 0.99); SAH / no-rollback 0.97502, 0.97692, 0.97339 | `playground/_output/60_rollback_vs_sah/full/verdict.json` |
| 61 | 47 | PASS 3/3 | **PASS 3/3** | H1 / H0 0.98987, 0.99177, 0.99081; H1 / heuristic 0.98103, 0.98193, 0.98197 | `playground/_output/61_hybrid_root_confirm/full/verdict.json` |
| 62 | 56 | PASS 3/3 (label grid) | **PASS 3/3** | re-jittered clf / SAH 0.99467, 0.99637, 0.99777 (CI upper 0.99549, 0.99723, 0.99893); clf / constant CI upper 0.99605, 0.99777, 0.99943 | `playground/_output/62_classifier_rejittered_rays/full/verdict.json` |
| 63 | 23 | PASS 8/8 | **FAIL 6/8** | seed 1303: interleaved nosp_eval fails; seed 1606: cap eta −0.3652 | `playground/_output/63_hdc_3bands_fresh_seeds/full/verdict.json` |
| 64 | 24 | PASS 4/4 | **FAIL 7/8** | E7 cap eta 0.3959 (gate > 0.514). The first full run was ERROR (transient `[Errno 22]` writing `best.npz`); the second run resumed at train and finished. | `playground/_output/64_hdc_ensemble_fresh_seeds/full/verdict.json` |

