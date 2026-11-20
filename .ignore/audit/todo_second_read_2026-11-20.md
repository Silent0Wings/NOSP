# Second read of 17 open todo entries, 2026-11-20

Read-only. Only this file and its `.tsv` were written. No run, no build, no git change. Each entry was read whole,
with every sub-task, and its claims were checked against `.ignore/owner_decisions.md` (items 36-212),
`doc/ideas/catalog.json` (gate_note), `playground/_output/<idea>/full/verdict.json`, `winning_ideas/`, the code
files named, `queue.md`, `owner_inbox.md`, `untimed_checks_2026-11-20.md`. Ids are the bold ids in `todo.md`.

Idea numbers: 145 and 146 are winners; the playground now runs to 176, so a new idea needs a number from 177 up.

## Summary

| State | Entries |
|---|---|
| DONE | quick-runs-first-then-audit, owner-answers-after-quick-audit, quick-control-148, session-2026-11-08-decisions |
| SUPERSEDED | current-work-2026-11-15 |
| AT REST | direction-keyed-structure-swap, free-view-predictive-masks, structure-bucket-onion, onion-anchor-gating, candidate-sweep-model-unexplained-fail, beam-labels-for-recursive |
| WAITS FOR OWNER | playground-fake-data-purge, oriented-bsp-builder (done in substance, one limit), automated-report-exporter, and idea 123 inside current-work-2026-11-15 |
| OPEN, UNTIMED | near-miss-retest-and-gate-v2 (the back-test), onion-adoption-candidates (report correction), rule-9 lint denylist inside playground-fake-data-purge |
| OPEN, NEEDS A TIMED RUN | hierarchical-collector-integration (full-orbit evidence) |
| OPEN, ENGINE OR SHARED CODE | hierarchical-collector-integration (`--hier-families`) |

## 1. quick-runs-first-then-audit: DONE, high
Claims checked: steps (1)-(3) done 2026-11-18 (11 ideas quick-run, 6 audits, table to the owner: queue lines 175-185);
step (4) the owner approved the short full runs and they ran (147, 157, 129, 146, 149, 160). "Write the rule into
PLAYGROUND_RULES": present, section 15 line 296 ("Quick runs first") and line 404 (steady control in quick runs).
Note to append: `DONE 2026-11-20 (second read): rule written in PLAYGROUND_RULES section 15 (lines 296, 404); the 11 quick runs were done and audited 2026-11-18 and the table went to the owner (queue lines 175-185); full runs followed on his answers (items 125, 129, 138).`

## 2. owner-answers-after-quick-audit: DONE, high
Evidence per point: (1) 147 PASS 3/3 full, graduated (item 138b, `winning_ideas/147_*`). (2) 146 baseline: idea 162
(tuned baseline) PASS 3/3, 146 is a winner. (3) 157 PASS (winner), 129 FAIL 0/2 then AT REST (item 138d). (4)/(5) 131 AT REST
(hit rates 41/4/0 %). The narrower cache was NOT built under id 159 (that id became `159_part_lod_table`, AT REST);
it became idea 165 (configurable onion cache, PASS 3/3, graduated, winner). (6)-(8) 149 PASS and 160 PASS (both winners),
gates DECLARED (catalog). "Still open" list: 158 AT REST (6.2x slower, queue 83); ten handbook gaps DONE (queue 225);
Vercel prep DONE (queue 236; inbox vercel-privacy ticked); 11 owner-gated topics answered (item 139); impostor
AT REST (inbox, 2026-11-19).
Note to append: `DONE 2026-11-20: all eight answers carried out; 147, 146 (via 162), 157, 149, 160 and the narrower onion (built as idea 165, not 159) are winners; 129, 131, 158 at rest; handbook gaps, Vercel prep, 11 topics, impostor all closed (queue 83, 225, 236; items 138-145).`

## 3. quick-control-148: DONE, high
Fix applied 2026-11-18 (alternating control arms, 20 rounds, 91 pin keys 0 problems). Quick run then PASS (queue line 166).
The later full run is a separate fact: INCOMPLETE (catalog 148, item 132; A/A 1.0002-1.0004, half-width 0.0011-0.0013, so the control is steady).
Note to append: `DONE 2026-11-20: quick run PASS after the fix (queue 166); full run INCOMPLETE for another reason (item 132), control steady at 0.0002-0.0004.`

## 4. near-miss-retest-and-gate-v2: OPEN, UNTIMED (back-test only), high
The cause of the whole entry is closed: the 14 near-miss audits all say DROP, no headroom (item 117). Sub-tasks:
- owner-claim-choice, gate-v2-preregister, 66b-method-variant, selector-lookup-followups: ticked, correct.
- **gate-v2-backtest: OPEN, UNTIMED.** Code, frozen pre-registration and tests are committed and tracked
  (`tools/gate_v2/backtest.py`, `preregistration.md`, `tests/test_backtest.py`; `git status` clean). It was never run (no
  report on disk, one commit only, `724ad3f7`). Exact work: (1) `python tools/gate_v2/backtest.py --ideas 66 67 69 56 74 43 47 61 76 102 46 65 21 73 04 41 --out .ignore/audit/gate_v2_backtest_2026-11-20.md --dry-run` to list the files; (2) the same command with `--i-have-committed` instead of `--dry-run`; (3) `python -m pytest tools/gate_v2/tests`. Python, recorded data only, 10,000 bootstraps, minutes on the CPU; no timing, no network, no training. Output: one report plus a `.json`; then one todo line with the verdicts moved each way (rule h: one-sided means the gate is rejected). Size: small. The owner picks a gate v2 only if it moves verdicts both ways.
- **gate-v2-headroom-and-buckets: OPEN, UNTIMED**, folded into the same run (rules (0)-(10a) are in the pre-registration).
- shared-headroom-precheck, headroom-before-bar: SUPERSEDED (PLAYGROUND_RULES section 15 lines 293-294: the pre-check states the room in %, under 2 % not queued; item 114 added the four failure sources; the build brief requires the room to win). The "unify 04/65/71/143 into one report" part is not built and has no use now.
- timed-evidence-rules: STANDING RULE / SUPERSEDED: points 2-7 are the standard gate (worst of 3 seeds, A/A control, CI upper < 1, strongest baseline) in rules sections 15 and 17; point 1 recorded (`.ignore/review/passing_ideas_2026-11-07.md:236`, decisions line 396); point 8 moot (120 FAIL 1/3, final).
- gate-design-lessons: AT REST (46, 65, 40, 71 dropped; 142 built its own abstain rule, item 75; 67 dropped).
- replication-new-meshes, report-near-misses: AT REST (near-miss ideas have no room, item 117; effect size and CI are in every summary under the standard gate).
Note for the closed sub-tasks: `CLOSED 2026-11-20: no headroom (item 117) / rules now standing (PLAYGROUND_RULES 15, 17).`

## 5. current-work-2026-11-15: SUPERSEDED, high
The five open `cw-*` sub-tasks: cw-run-126-109: 126 AT REST (catalog, queue 171), 109 full FAIL (item 108).
cw-build-127-133: 127 INCOMPLETE, 128/129/131/133 at rest (queue 83, item 138), 130 FAIL, 132 INCOMPLETE then DROP (item 86).
cw-owner-mcq: answered (items 36-46, 138-139). cw-closing-checks: done in the two final reports. cw-reruns-on-134: 103 and 115
dropped (item 80), 121 FAIL, 122 FAIL, 124 FAIL and at rest, 125 winner, 114 INCOMPLETE (item 63; slower on every tier, 1-5 %);
only **123 is left: WAITS FOR OWNER**. The "[currently being worked on, avoid edits]" prefix is stale: remove it.
Owner question (idea 123): "Idea 123 (GPU-driven culling) is coded with all eight audit fixes and pins refilled, but has no full run; its gate is called declared in an old decision and PROPOSED in the catalog, and winners 149, 160 and 165 already show GPU-resident culling beats the whole mesh. What now? (a) Rest 123, covered by 149 (recommended; saves a 2-4 h run); (b) run its full run once the machine is quiet; (c) keep it proposed."
Note to append: `SUPERSEDED 2026-11-20 by the final reports of 2026-11-19/20; cw-* closed or at rest (items 36-46, 80, 86, 98, 108, 110, 138); idea 123 waits for the owner.`

## 6. onion-adoption-candidates: OPEN, UNTIMED (one small text edit), medium
The condition (127, 131 or 132 PASS) never held: 127 INCOMPLETE, 131 AT REST, 132 DROP. Onion layers that did pass are
125, 160, 165 (winners); the adaptive pre-check showed spheres do not carry across networks (47 % wrong behind 56, no hits
behind 100; inbox adaptive-onion-after-precheck). Candidate rows 58, 102/124, 100/121/123, 99/122/125/126 are all rested,
failed or already won: AT REST.
- **report correction: OPEN, UNTIMED.** The trigger is met (131 failed its quick run: hit rates 41/4/0 %, AT REST).
  `doc/repport/repport_1.tex` still says at lines 608, 649, 663 "Idea 18 onion gating PASS, skip rate >= 82 %". Work: 3
  lines, mark as "not reproduced under the playground rules (idea 131 quick run: hit rates 41/4/0 %, no full run); the
  cached-onion win is shown by ideas 125 and 165 instead". One file, about 10 minutes; no PDF rebuild needed to close it.

## 7. direction-keyed-structure-swap (idea 128): AT REST, high
Queue lines 83 and 172 (pre-check: no room on 2 of 3 meshes, not to be queued); structure choice per view has at most
0.34 % in time (idea 156, item 133, item 138d "Rest the whole family"). The catalog gate_note still says "coded and
audited, not built or run" with no AT REST word.
Note to append (and to the catalog): `AT REST 2026-11-20: queue 83/172 (pre-check: no room on 2 of 3 meshes); structure choice per view has at most 0.34 % to gain (idea 156, items 133, 138d).`

## 8. session-2026-11-08-decisions: DONE, high
A record with no open sub-task (the only "[ ]" is its own line). Stale statements: "STAR form" (now plain language), "20
subagents" (now 50), "65 full run in progress" (65-68 and 70 FAIL, 69 PASS), the CI "[ambigious]" (settled: local run only),
53 "never tested" (catalog: its pre-check is idea 26's gate). Reports and audits exist (`doc/repport/*_report.pdf`,
`audit_onion_2026-11-08.md`, `audit_inference_ideas_2026-11-08.md`).
Note to append: `DONE 2026-11-20: record only; later changes: replies are plain language, subagent cap 50, CI is the local run, ideas 65-70 all have verdicts (69 PASS, the others FAIL).`

## 9. candidate-sweep-model-unexplained-fail: AT REST, high
(Mirrored in `todo_raylib_integration.md:361`; close both.) One failure on 2026-10-15, no output kept, 11 clean repeats. The
test (`tests/render/examples/test_candidate_sweep_model.cpp`, 204 lines) has no clock, file, thread or random call, so its
own code cannot make it flaky; the likely cause was a build-tree change during that run. Nothing to capture until it recurs.
Note to append: `AT REST 2026-11-20: not reproducible (11 repeats); the test is pure (no clock, file, thread, random); reopen only if it fails again, then run with --output-on-failure.`

## 10. beam-labels-for-recursive: AT REST, medium
Idea 42's own result is the ceiling: beam gain 1.52 / 0.95 / 1.20 % over greedy (item 117: DROP, no headroom, bar 2 %);
relabeling 09 can capture only part of it, so under the 2 % rule (rules line 293). No folder exists. The three sub-tasks
(label-difference check, gate, ceiling probe) are not started and not needed. **Number: 146 is a winner (shadow caster
table); a revived idea needs 177 or higher.** Winner 09 stays frozen: a variant goes in a new folder.
Note to append: `AT REST 2026-11-20: ceiling is idea 42's 0.95-1.52 % (item 117), under the 2 % rule; id 146 is now a winner, a revival needs a new number (177+) and a new folder.`

## 11. playground-fake-data-purge: WAITS FOR OWNER, medium
Its own sub-tasks and the 02-07 rebuilds are ticked; ideas 15 and 16 voided; lint done. Open items live elsewhere:
- `pred-eval-json-keys` (todo_models_ml.md:374): `bestConstantCostRatio` key missing in `PredictionEvaluator.cpp` (ENGINE source).
- `predict-onnx-stats-and-indices` (:375): forensic flag and Incomplete on missing files in `playground/_shared/predict_onnx.py` (SHARED code; any shared edit marks about 36 verdicts "older code", item 212).
- `expected-cost-rule` (:376): idea 08's train stage should record the renormalize rule (`playground/08_*/scripts/run_flow.py:175`; a flow edit on an old FAIL).
- rule-9 lint, part (a): a denylist for the two proxy-cost functions in `tests/lint/test_playground_rule9.py`: a test file, so it fits the "tests only" answer (item 210-5): OPEN, UNTIMED, small. Part (b) integrity C1 for imported modules: shared code, deferred.
Owner question: "The fake-data purge is finished except three small code points in engine or shared code (a missing `bestConstantCostRatio` JSON key, two safety checks in `predict_onnx.py`, a recorded rule in idea 08's flow); any shared edit re-marks about 36 verdicts. What now? (a) Close the three as not applicable, keep the notes (recommended); (b) do them as one patch with the next shared-code change; (c) do only the engine key."

## 12. hierarchical-collector-integration: OPEN, NEEDS A TIMED RUN (and engine code), high
Checked 2026-11-20 (smoke run wrote valid NOSPHIE, `untimed_checks_2026-11-20.md`). Done: per-view export, resume,
determinism, python cross-check; the provenance sidecar is an accepted deviation (2026-11-05). Open:
- `--hier-families`: ENGINE (`src/spatial/DatagenMain.cpp`, `BatchDataCollector.cpp`; the labeler already supports families, `nosp_hier_datagen --families` writes v2). Medium size; no idea needs it now.
- `full-orbit-bunny-evidence` (`todo_spatial_splitting.md:112`): `nosp_datagen --hier` at the canonical view count and in Shells mode, plus views/s with and without `--hier` (N >= 3): a data collection with timing; wait for the quiet machine. The artefact `.ignore/benchmark_results/bunny_hier_dataset_provenance.md` does not exist.

## 13. oriented-bsp-builder: DONE in substance; one limit WAITS FOR OWNER, high
Verified: header and source exist, all five sub-tasks ticked and checked in code, 100,000-case fuzz run (0 violations, MSVC
and MinGW), Stage 2 wiring (`OrientedBSPWiring.hpp`, CTest `oriented_bsp_wiring`, 84 checks) built on the GCC tree only.
"Done when" (fuzz 0 violations) is met. The limit named in the entry: leaf parity with `PCAOrientedIndex` is exact only
when every node count is even or the frame is a positive axis (the builder canonicalizes the normal's sign,
PCAOrientedIndex does not); oracle parity holds either way; no idea uses either class.
Owner question: "The oriented BSP builder passes its fuzz test (100,000 cases, 0 violations) and its oracle parity. One limit: leaf membership differs from `PCAOrientedIndex` by one object when a node has an odd count and the frame is flipped, because only the builder canonicalizes the normal's sign. What now? (a) Accept and close, the limit stays documented (recommended; no idea uses either class); (b) make `PCAOrientedIndex` canonicalize the sign too (engine change); (c) drop the sign canonicalization in the builder."
Note to append if (a): `DONE 2026-11-20: fuzz 100k 0 violations, oracle parity, wiring built; sign-canonicalization parity limit accepted and documented.`

## 14. automated-report-exporter: WAITS FOR OWNER, medium
The class exists with 190 checks passing; the four sub-tasks are ticked (long CSV, bootstrap CI, CI in the Markdown speedup
table, provenance header). Not met: the "Done when" (regenerate the report from raw CSV with one command): there is no CSV
reader or command (grep: none); the class is used only by its own test. The CI column landed on the GCC tree and "waits for
the next forced rebuild" of `nosp_core` (MSVC rebuild not verified). The playground pipeline has its own reports
(`gate_summary.md`, `compare_all`).
Owner question: "The report exporter works from in-memory metrics (190 checks pass) but cannot rebuild a report from a raw CSV with one command, which is its own 'done when'; nothing else uses it. What now? (a) Close it as built and drop the one-command goal (recommended); (b) add a small command that reads the long CSV (engine-side code in `src/benchmark/`); (c) keep it open."

## 15. free-view-predictive-masks (idea 126): AT REST, high
Open sub-tasks `free-view-126-audit` and `run-free-view-predictive-masks`: AT REST. Not run; usable on about 0.2 % of frames; the question lives on as arm V1 of idea 149 (catalog 126, queue 171). Remove the stale "[currently being worked on]" prefix.
Note to append: `AT REST 2026-11-20 (owner, multiple choice 2026-11-18): not run; the prediction is usable on about 0.2 % of frames; its question is arm V1 of idea 149 (a winner).`

## 16. structure-bucket-onion (idea 133): AT REST, high
Open `bucket-133-code` (octree and k-d costs, timed confirmation) and `run-structure-bucket-onion`: AT REST; owner "Rest the whole family" (item 138d; catalog 133; idea 156: at most 0.34 % in time).
Note to append: `AT REST 2026-11-20: item 138d; structure choice per view has at most 0.34 % to gain (idea 156).`

## 17. onion-anchor-gating (idea 131): AT REST, high
Open `onion-131-code` (2 million host calls unmeasured, host keys unchecked) and `run-onion-anchor-gating`: AT REST; quick-run hit rates 41/4/0 %, its CPU envelopes stage needed about 21 h (catalog 131; items 123-125, 133). Its onion question was answered by winners 125, 160, 165.
Note to append: `AT REST 2026-11-20: hit rates 41/4/0 % behind its three networks (about 50 % needed); the cache itself wins in 125, 160, 165.` The report correction is in entry 6.
