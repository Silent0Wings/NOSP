# Topic 9 doc fixes (docs-sweep-followups), 2026-11-19

Owner decision (2026-11-18, old topic 9): "Apply the safe fixes". Scope: Markdown text only. No flow code, configs, tests, agent prompts, todo files, catalog or engine changed. No flow run, no timing.

Integrity note: `playground/_shared/integrity.py` never reads README files (grep finds no `README` or `.md` in it), so README edits cannot change its result. Static results were still checked where noted. Scratch output: `.ignore/audit/scratch_topic9_doc_fixes/`.

## Edits made (README prose only, outside the card markers)

| Sub-bullet | File | Line(s) | Change |
|---|---|---|---|
| Idea 40 README outdated | `playground/40_per_view_selection_with_knn_fallback/README.md` | 70 | "Pre-check: None: idea 46's result decides whether this is worth running." replaced by: none was run; the flow has run in full (2026-11-07, FAIL 0/6), so no decision on whether it runs is open. Integrity `--static 40`: before and after identical (OK). |
| Benchmark folders absent | `playground/15_model2_learned_lut/README.md` | 42 | `model2_great_circle` folder name removed; now "an external benchmark folder that was never created in the repository". |
| Benchmark folders absent | `playground/18_axis_split_model1_hdc/README.md` | 39 | `hdc_g1_20261017_fixed` name removed; "its source is an external benchmark folder that is not in the repository". |
| Benchmark folders absent | `playground/32_onion_knn_prototype_solver/README.md` | 91, 158 | `onion_knn_prototype_solver` name removed (two places). |
| Benchmark folders absent | `playground/34_directional_scene_buckets/README.md` | 85 | `directional_scene_buckets` name removed. |
| Benchmark folders absent | `playground/35_kmeans_bucket_gate/README.md` | 133 | `kmeans_bucket_gate` name removed. |
| Benchmark folders absent | `playground/37_per_instance_view_bucket/README.md` | 90 | `per_instance_view_bucket` name removed. |

Basis: owner decision 26 (2026-11-05) already says "remove dead benchmark-folder links". Integrity `--static` after the edits: 32, 34, 35, 37 OK; 15 and 18 REVIEW only for grandfathered rule-9 hits in imported `tools/training` modules (not README). Before-state was not captured for these six; see the note above.

Not edited: the card text (lines between `idea-card:start` and `idea-card:end`) in every README. It is generated from `doc/ideas/catalog.json`.

## Sub-bullet by sub-bullet

### 1. Rule conflicts between agent prompt files
Found: most listed conflicts are already resolved in the current files.
- Worktree: `.agents/AGENTS.md:285` and `.agents/parallel_prompt.md:320,323` say one shared tree; a worktree only when the owner asks (owner 2026-11-10). Resolved.
- Reservation tag `[task occupied by ...]`: not present in any `.agents/*` file now. Resolved.
- `bugfix_prompt.md:60` says "leave it uncommitted. Commits are the owner's", consistent with the no-commit rule. Resolved.
- Audit output path: `audit_prompt.md` writes to `.ignore/audit/`; `AGENTS.md:243` says `audits/` is only for pre-2026-11-10 reports. Consistent.
- Write-access lists: `plan_prompt.md` (plan files and todo) and `audit_prompt.md` (audit files, todo, secondary-benefits file) differ. This may be intended by role. Owner to confirm.
Changed: nothing (`.agents/*` is not editable). Owner: confirm the last point, then close.

### 2. Stale comments in flow code (11, 14, 17, 78)
- 14 `scripts/run_flow.py:35`: claims rays are "clamped [8,128] by the tool". No clamp found in the flow; not confirmed in the tool source. Winner: not edited. Main session: check the tool source.
- 17 `scripts/run_flow.py:6`: gate text matches `REQUIRED_ETA = 0.20` and `MAX_COST_RATIO = 1.05` (lines 36-37). Not stale. No action.
- 11 `run_all.bat:4-9`: a history note ("07-17 carried the broken nested one"). It is accurate history, not a wrong claim about 11. Optional trim; not edited (flow file).
- 78 `configs/wider.json:2`: says an empty pin means the flow ends INCOMPLETE. All pins are now filled (0 empty sha256 entries). This one is stale. Not edited (config). Owner or main session: fix the `_comment` text.

### 3. Ideas 32 and 36 identical numbers (read-only check)
Verdict: by design, not a copy bug. Evidence:
- Both verdicts: FAIL 0/6 (`_output/32_*/full/verdict.json`, `_output/36_*/full/verdict.json`). Both show knn-arm hit rate 0.0 and path-gain -80.33 pp.
- The -80.33 is 0 minus the radius-map skip rate (80.33 %), a shared baseline on the same dataset (sha256 `2ebb355f...`, `bunny_v1000_r64_seed1337_shells0.4-1-4`).
- Cause in both: `calibrate_hit.py` returns INFEASIBLE ("no triple reaches the target") on every calibration fold (`03_calibrate/*/calibrate.log`, `thresholds.json`). Idea 36's flow imports idea 32's `calibrate_hit.py` by design (`36.../scripts/run_flow.py:48`).
- The prototype sets differ: idea 36 uses 350-389 k-medoids prototypes (K=8); idea 32 keeps about 1100-1300 condensed kNN prototypes. The nearest-prototype arms differ (seed1337 interleaved precision 0.19 in 32 vs 0.34 in 36). The heldout files differ by content and hash.
- Caveat for the owner: zero accepted hits in both suggests the calibration rule (target 0.97, confidence 0.95) is too strict for these inputs. That is a method question, not a doc fix.

### 4. Benchmark folders named in READMEs
Done for ideas 15, 18, 32, 34, 35, 37 (table above). Ideas 26 and 53 mention `great_circle`, a path name, not a missing folder: no change.

### 5. Idea 13 gate provisional; idea 40 README
- Idea 40: done (above). Card line 26 (inside the card, generated) still says "Pre-check: None: idea 46's result decides whether this is worth running." Catalog text to change in `doc/ideas/catalog.json` (main session): "Pre-check: none was run; the flow has run in full (2026-11-07, FAIL 0/6)."
- Idea 13: not edited. Its README says "No stage evaluates" the gate (card and line 57), yet its full run (2026-11-05) is FAIL. Owner decides whether the gate is final or revised. A README edit would make the verdict text stale.

### 6. Old open questions
Not a README. `.ignore/open_questions.md` (dated 2026-10-07) has P2, P3, P6-P9 and section C items 1-6 with no owner answer. Owner: answer or close each by multiple choice. Not edited.

### 7. Unused default model name; missing ONNX table row
- `nosp_model1_general.onnx` is still the default spec in `tools/training/quantize_onnx.py` (plan `plan_int8_model2_artifacts_stale.md:40`). No script writes it; no artifact exists. Code file: not edited. Owner or main session: change the default or leave it with a note.
- The table row for `nosp_view_param_predictor.onnx` is already in `.agents/dependencies.md:53`. The "missing row" is fixed. `.agents/*` not edited.

## For the main session (todo and catalog)
- Todo `docs-sweep-followups` (line 135): sub-bullets 3 (32/36) and 4 (benchmark names) can be marked answered from this file. 1 and 7 are resolved or owner-only. 2 and 5 and 6 stay open for the owner.
- Catalog text for idea 40 card: see section 5.
- Config comment for idea 78: see section 2.
- Owner MCQs: rule conflict write-access lists; idea 13 gate; open questions; the calibration threshold question for 32/36.
