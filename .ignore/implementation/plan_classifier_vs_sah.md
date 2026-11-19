# Implementation Plan: Classifier against SAH (idea 56)

**Feature Name:** `classifier-vs-sah-idea`
**Plan Status:** 🟢 Built, no full run (2026-11-05). Tests and a quick smoke run only. The full run is the owner's call, tracked as `classifier-vs-sah-full-run`.
**Backlog entry:** `.ignore/todo/todo.md`, Highest Priority
**Playground:** `playground/56_classifier_vs_sah/`
**Isolation:** a separate idea. No file of another idea, `playground/_shared/`, `tools/training/` or the engine changes. They are imported or called.

**Numbers below** marked "idea 51" are its recorded full-run rows, read from `playground/_output/51_cost_model_distillation/full/05_score/`. They are prior data, not a result of this idea.

---

## 1. Problem Statement & Scope

Idea 51's verdict is FAIL because its gate tested a surrogate. Its control arm, a plain classifier, reached 0.989-0.990 x SAH on interleaved views (oracle 0.9855) and 0.997-0.998 on the cap, and nothing has decided that arm. This idea gates it directly against SAH, with unseen directions as the main test.

### 1.1 Premise check (2026-11-05)

**Flaw A: as briefed, the gate's point estimate would be known before the run. Addressed, and the owner should confirm how.** Idea 51's dataset, seeds and code would reproduce its numbers. Those cap views are also what this arm was chosen on, which conflicts with "selection must never use gate views".

`--seed` does not fix it. The cached datasets `bunny_v1000_r64_seed{1337,2027,4242,7331,9101}_shells0.4-1-4` have identical SAH costs on all 3000 views, and the same best axis and offset on all of them. The cause is already documented: the datagen seed is provenance only, because `OrbitParamsFor` ignores `config.seed` (idea 28's README). The direction count does move the views, so I compared lattices with `nosp_datagen --dump-poses`, which reads no cost:

| N | cap directions | Angle from a cap direction to its nearest N = 1000 direction, degrees: median / p05 / min | Whole sphere, median |
|---:|---:|---:|---:|
| 1000 | 150 | 0.00 / 0.00 / 0.00 | 0.00 |
| 1020 | 152 | 3.26 / 1.69 / 1.36 | 1.16 |
| 1050 | 157 | 2.71 / 1.42 / 0.54 | 2.55 |
| **1080** | **162** | **2.99 / 2.11 / 1.27** | **3.09** |
| 1100 | 166 | 1.82 / 1.18 / 0.52 | 2.80 |
| 1250 | 188 | 2.28 / 0.95 / 0.38 | 2.46 |

N = 1080 is the choice: it is far from idea 51's lattice over the whole sphere and in the cap, and N % 10 == 0 keeps a direction in one interleaved fold. Lattice spacing is about 6.3 degrees. `prepare` re-measures this on a full run and refuses a gate direction under 1 degree from idea 51's.

Training moves to the new lattice too, because `nosp_pred_eval` refuses a CSV whose training and scoring datasets differ (exit 4), and its forensic override is not a verdict.

The limit: these are new directions in the same region of the same mesh, so this is not an independent test. To replay idea 51's views instead, set `views=1000` and lower `min_angle_from_idea51_deg`, both before any run.

**Flaw B: the gate can be cleared without learning. Not changed, for the owner to decide.** On idea 51's cap views a fixed plane already clears it. Direction-resampled, 95 %:

| Idea 51, cap views | / SAH [CI] | / best constant [CI] |
|---|---:|---:|
| best constant cell | 0.99963 [0.99939, 0.99988] | |
| classifier seed 1337 | 0.99752 [0.99655, 0.99846] | 0.99789 [0.99677, 0.99894] |
| classifier seed 7 | 0.99746 [0.99641, 0.99854] | 0.99783 [0.99664, 0.99901] |
| classifier seed 42 | 0.99722 [0.99608, 0.99837] | 0.99758 [0.99632, 0.99885] |
| oracle | 0.98647 [0.98514, 0.98779] | |

So a PASS says this arm is cheaper than SAH on the cap. It does not say a pose-aware model was needed. Each of these seeds would pass on those views, so expect a PASS, and read it as weak evidence.

**Proposal, not applied:** add "and the upper bound of classifier / best constant < 1" to the gate before the first run. It is what tests the classifier itself. It would also have passed on idea 51's views, so it is not harder to reach, only more meaningful. The flow already computes and reports it, so adopting it means adding one `Criterion`, one row key and the sentence.

**Flaw C: "interleaved" and "unseen directions" are not opposites.** At N = 1000, none of the 100 held-out interleaved directions is in training, at any shell (N % 5 == 0; owner round 10). So 0.989-0.990 was also measured on unseen directions. The real difference is interpolation against extrapolation into a 45.6 degree cap. The gate follows the brief and reads the cap, and the report labels both. A runtime orbit mostly interpolates, so interleaved may be nearer deployment; the cap is the stress test.

**Limits of a PASS, stated in the report:**
- **No margin.** A ratio of 0.9999 with a tight CI passes. On idea 51's views the classifier's gain is about 0.25 %, about a fifth of the oracle's 1.35 %.
- **Near shells decide.** On idea 51's cap views, shells 0.4 and 0.6 hold 81 % of the pooled SAH cost and shells 4 and 8 hold 3.5 %. Per-shell ratios are reported.
- **One cap, one mesh.** The CI covers which directions were sampled. It does not cover other regions, other meshes, the fixed rays or training variance beyond the per-seed requirement.
- **Cost is the frozen proxy,** Ct * box + Ci * tri (owner round 2), not wall time. Inference isn't charged.
- **The oracle is optimistic.** Its winner is chosen on the same rays it is scored on. It is reported only.

**Bootstrap unit, decided here.** The brief does not name a level or unit. This uses 95 %, two-sided percentile, 10000 resamples, whole directions, fixed seed 20261105, and the same draws for every arm. On idea 51's cap views, resampling views instead gives nearly the same upper bound (0.99851 against 0.99846 for seed 1337), so the choice is the defensible one but moves little there.

### 1.2 Non-Goals
- No surrogate, no timing stage, no tuning.
- No new model: this is idea 51's arm, or the gate would not test what was reported.
- Idea 46's selector stays a separate lead.

## 2. Principles & Golden Rules
- **Measured only (rule 9):** every cost is `nosp_pred_eval` rebuilding and tracing. The classifier's output never leaves `pick_direct`, and a test checks that.
- **One decision (rule 8):** `ctx.decide_gate(GATE_SPEC.evaluate(rows))`, one stage.
- **Own control:** the flow trains and scores its own arms rather than reading idea 51's outputs.
- **Selection never reads gate views:** no selection exists. Fixed epochs, no validation read, and weights, normalization and constant cell from training rows. Held-out rows reach only `picks` and `score`, and the oracle's winners go only to the tool.

## 3. Baseline State
`train_classifier`, `pick_direct` and `root_row` exist in `playground/51_cost_model_distillation/scripts/`. `nosp_pred_eval.exe`, `nosp_datagen.exe` and `x38_family_tree.exe` are in `build/bin`. No dataset with N = 1080 exists yet.

## 4. Staged Implementation

### Stage 1: Contracts
- **Item 1: Gate.** Fixed before any run. Confirmed by the owner on 2026-11-06, before any full run, with the classifier / constant criterion added:
  > for every seed: on the held-out unseen directions, pooled classifier cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1, and the upper bound of the same CI on pooled classifier cost / pooled best-constant cost < 1

  `GateSpec(quantifier="every", unit="seed", min_units=3, model_scored=True, baseline_nested=True)`, criteria `ratio_vs_sah < 1`, `ratio_vs_sah_ci_upper < 1` and `ratio_vs_constant_ci_upper < 1`. Nested because a rejected pick is scored as the SAH tree. The strict `<` means a classifier whose picks are all rejected fails. Pre-check: none.
- **Item 2: Imports.** Idea 51's two modules are imported and pinned by sha256 in `IDEA51_PINS`. `import_scan` does not follow another idea's folder, so `flow_sha256` does not cover them. Importing changes no hash: `check_verdict_is_legitimate` for idea 51 still says OK. Their folder goes last on `sys.path`, because it holds a `run_flow.py` of its own.
- **Item 3: Rule 9 and the bootstrap.** The lint allows random draws only in functions named `train*` or `split*`. Resamples are drawn in `split_bootstrap_draws`, which returns direction positions and never a cost.

### Stage 2: Flow
`dataset` (1080 directions x 6 shells, 64 rays) -> `prepare` -> `train` -> `picks` -> `score` -> `parity` -> `summary`.

`prepare` refuses: changed pins, other cost weights, a wrong direction count, a held-out direction also in training, and on a full run a lattice too close to idea 51's. `score` refuses arms that traced different SAH trees, and an oracle trace off the dataset's best cost by more than 1e-4.

### Stage 3: Verification
- **Item 1:** tests in `tests/test_classifier_vs_sah.py`: bootstrap, unseen directions, the lattice refusal, selection, pins, the decision, the rules. Six reproduce idea 51's recorded ratios from its rows, read-only.
- **Item 2:** `run_all.bat --quick`, wiring only.
- **Item 3 (owner):** the full run. It collects a dataset, so its time isn't known yet.

## 5. Risks
- A rebuild of `nosp_datagen`, `nosp_pred_eval` or `x38_family_tree` stales a recorded verdict, as for every idea.
- `pin_problems` compares bytes, so a checkout with other line endings is refused until it is re-pinned.
- A change to idea 51's files after a recorded run is not caught by the integrity check, only by `test_the_pins_match_idea_51`. Closing that gap needs `_shared/import_scan.py`, which is out of bounds here.
