# Plan: idea 40's selector with a calibrated confidence and a feasible fallback chain (idea 141)

**Plan Status:** CODED, NOT RUN, 2026-11-16 (owner request: rework of idea 40 after the owner's finding 1). Gate: idea 40's, unchanged in code; a replacement is PROPOSED in section 2 and the owner confirms one of them before any run. Folder: `playground/141_selection_calibrated_fallback/`. Idea 40's folder and outputs are not edited.

## 1. Goal and lineage

A variant of idea 40 (`40_per_view_selection_with_knn_fallback`), not a root.

Idea 40's recorded result (full run 2026-11-07, FAIL 0/6):

| split | network alone / global best | per-view oracle / global best | policy / global best | tiers that had thresholds |
|---|---:|---:|---:|---|
| interleaved | 0.9436 to 0.9441 | 0.9429 | 1.000 | none (0 of 3 seeds) |
| cap_holdout | 1.0004 to 1.0068 | 0.99997 | 1.164 | selector tier on 1 of 3 seeds, kNN on none |

The thresholds were fitted to a precision target (97 % at 95 % confidence) that no setting reached on 5 of 6 units. An infeasible tier never fires, so the policy was the default structure. On cap_holdout that default (uniform-grid, best on the training views) is 16 % worse than the global best on the unseen cap.

Goal: keep the network's gain where it is right, fall back where it is not, and report what the decision costs in time.

Builds on, by path and read-only: idea 40's `run_flow.py` (stages `poses`, `select`, `train`, folds, selector loader, choices writer) and `fallback_policy.py`; idea 46's `selector_core.py` and `train_selector.py`; idea 65's `table_core.py` (`cell_index`); idea 55's recorded time per composite unit.

## 2. Gate

### Declared (in code: `GATE`, `GATE_SPEC`): idea 40's, unchanged

> for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, and pooled policy cost / pooled selector-only cost <= 1.0

Criteria `ratio_vs_global_best <= 0.985` and `ratio_vs_selector <= 1.0`, every seed x split, min 6 units, seeds 1337, 7, 42, splits interleaved and cap_holdout: all idea 40's. A test asserts the text and the criteria equal idea 40's.

**Known consequence.** The cap_holdout oracle is 0.99997 of the global best, so no policy reaches 0.985 there: 3 of 6 units fail the declared gate by construction. On interleaved the second criterion asks the chain never to cost more than the network alone, which sits within 0.1 % of the oracle.

### PROPOSAL (not in force; owner to confirm)

> for every seed x split: a unit with headroom (per-view oracle / global best on its held-out views <= 0.985) needs policy / global best <= 0.985 and policy / selector-only <= 1.002; a unit without headroom needs policy / global best <= 1.005 and policy / selector-only <= 1.0

Why: it asks for the gain where there is room, and for no harm where there is none. In `configs/calibrated_fallback.json` (`gate_proposal`); the summary prints it as "proposed-gate reading, not the verdict" with its would-be pass count.

Owner questions (multiple choice, for the main session to ask):

- Gate: (a) keep idea 40's gate as declared; (b) the proposal above [recommended]; (c) the proposal with the headroom mark taken from the training views instead of the held-out views.
- Baseline of the do-no-harm limit: (a) the global best over the whole sidecar [as coded]; (b) the best single structure of the training and calibration views.

## 3. Design

**Calibrated confidence.** One temperature T per seed x split, fitted on the calibration fold by the negative log likelihood of the measured winner, over a log-spaced grid that holds T = 1 (so the fit is never worse than no calibration). Reported: NLL and ECE before and after, on the calibration and held-out views, and the Brier score of the raw, temperature-scaled and isotonic-mapped confidence (isotonic by pool-adjacent-violators, fitted on the calibration fold).

**Cost-aware trust rule.** `M[w, e]` is the mean measured cost of structure `e` relative to the winner `w` on the training views. With `p = softmax(logits / T)`, the expected relative cost of `e` is `R(e) = sum_w p(w) M[w, e]`. The network's pick is trusted when `R(answer below) - R(pick) >= margin`. A gain that cannot be computed (an unmeasured pair) never trusts.

**Chain.** network -> kNN -> table -> best single.

- best single: lowest pooled cost on the training and calibration views (idea 40's default entrant).
- table: 6 x 4 x 4 direction cells x 3 distance bands = 288 keys; a key's answer is its lowest pooled training cost; it answers when the key holds at least `table_min_views` training views.
- kNN: 5 nearest training views (idea 40's k), majority vote, a tie to the nearest voter; it answers when the vote margin is at least `knn_min_margin` and the k-th distance (over the index's median) is at most `knn_max_dist`.
- network: the rule above with `net_min_gain`.

**Feasible by construction.** Each threshold is the grid value with the lowest pooled measured cost on the calibration fold, fitted bottom-up (table, then kNN, then network). "Never" is always a candidate and a tie keeps the more cautious setting. So a tier always has a threshold, and adding a tier cannot raise the calibration cost. The share of each path on the held-out views is reported per unit.

**Batch.** One network call over all views per unit; one kNN batch; table keys by one vectorised call. No Python loop over views.

**Table on the per-view path.** The whole chain is evaluated once per key centre of a 6 x 8 x 8 x 6 = 2304-key table at build time (one batched network call). A view is then served by one lookup. Scored on the held-out views as the reported arm `baked`, with its agreement with the exact chain. The exact chain stays the gated policy, so the declared gate keeps its meaning.

**Native timing.** `nosp_x141_decision_timing` (own target, `cpp/`): ONNX Runtime C++ API, sessions built once, graph optimisation ENABLE_ALL, the batch dimension fixed, buffers allocated once, warm-up runs. Arms: network per view and batched at 1, 4 and 8 threads, kNN scan, table, baked table, constant. The thread count is picked by the measured median and logged. Phases (features, lookup, inference, decide) go to a CSV from a separate pass. The flow checks the tool's table, baked and kNN answers against Python on the same float32 values (a mismatch fails the step) and reports how many network answers differ.

**Inference counted.** Beside the gate: (walk + decision) / (best single's walk + the constant's decision), in time. Walk = counted cost x idea 55's recorded time per unit. Decision = the tool's medians (`chain`: network + kNN + table, a composed sum; `baked`: one lookup).

**Not done, and why.**

- INT8 / FP16: the model is 4 -> 64 -> 64 -> 4 (20 KB); no output layer dominates.
- A hand-written AVX2 MLP: ONNX Runtime keeps the timed graph equal to the scored graph; the baked table already makes the per-view path a lookup.
- GPU timer queries, upload, draw: no GPU on this path.

## 4. Stages

| Stage | Output |
|---|---|
| `pins` | pins checked: empty or matching |
| `poses`, `select`, `train` | idea 40's stages, unchanged: pose list, sidecar, 6 ONNX selectors |
| `calibrate` | `calibration.json`: temperature, reliability, thresholds, calibration cost per tier |
| `score` | `scores.json`, one choices CSV per unit, the tool's input files, per-view arrays |
| `timing` | `timing.json`: ns per view per arm, threads picked, phase shares, counted ratios |
| `summary` | `gate_summary.md`, the GateSpec decision |

## 5. Expected effect (reasoning, not a measurement)

- **Counted cost, interleaved:** the network alone is 0.944. The chain should land between 0.944 and 0.95: the fit trusts the network wherever it pays on the calibration fold. The declared second criterion (`<= 1.0` against the network) may still fail by a small amount.
- **Counted cost, cap_holdout:** idea 40 fell to 1.164 because the default structure is wrong in the unseen cap. The calibration band sits next to the cap, so the fit should learn to trust the network or the table there. Expected near 1.00 to 1.01. It cannot pass 0.985.
- **Counted ratio:** the walk is about 600 us per view on the bunny (about 54000 units x 1.2e-5 ms). Idea 46 measured 19 us per pick from Python (about 3 %). Natively the network should cost about 1 to 5 us and the kNN scan a few us, so the exact chain adds about 1 %. The baked lookup adds a few ns (under 0.01 %).
- **Time-priced caveat:** uniform-grid costs 1.8e-5 ms per unit against 1.15e-5 for tinybvh. A pick that is cheaper in counted cost can be dearer in time, so the walk ratio may differ from the gate ratio. It is reported.

## 6. Main session, before a run

1. Owner decision on the gate (section 2).
2. Build `cpp/build_tool.bat`; run `--self-check`; check MSVC /W4 is clean.
3. Fill the five pins in the config.
4. Catalog entry ("Idea 40's ..."), lineage graph, todo, static integrity check.
5. Quick run, then the full run (6 selectors, one sidecar, 12 tool calls).

## 7. Risks

- The tool is unbuilt. The onnxruntime calls follow idea 126's tool, plus three options not used before in this repository (thread counts, execution mode, the free-dimension override).
- If the exported graph's batch dimension is not named `batch`, the override is ignored and the shapes stay dynamic. The timing is still valid; the note about fixed shapes would not hold.
- The quick run's calibration fold is tiny; its thresholds mean nothing.
- Loading idea 40's `run_flow.py` by path builds its `Pipeline` object at import. It has no side effect, but a change to that file changes this flow (it is pinned).

## 8. Execution log

- 2026-11-16, owner request: plan written; folder created; `calibrated_policy.py`, `decision_timing.py`, `run_flow.py`, the tool source, the config and 57 pure tests written; tests pass. Not built, not run, pins empty.
