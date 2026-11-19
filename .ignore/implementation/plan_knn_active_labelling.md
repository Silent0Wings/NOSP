# Plan: kNN active labelling (spend brute-force labels only where neighbours disagree)

**Feature Name:** `knn-active-labelling`
**Plan Status:** 🟠 Implemented, not run (2026-10-16, session c048d241-c02d-4bd8-a6ae-9d19497cf78d). Tool + CTests built and green; flow not run by owner rule (no collection/training in implementation sessions). Run: todo `knn-al-run-and-validate`.
**Playground:** `playground/30_knn_active_labelling/` (governed by `playground/PLAYGROUND_RULES.md`, rule 9 from day one)
**Family:** kNN variant D (A lookup · B warm-start · C confidence gate · **D active labelling / data reduction** · E cross-mesh). Independent entry.
**Target Files:**
- `include/nosp/neural/PoseKnnIndex.hpp`, `src/neural/PoseKnnIndex.cpp` (shared contract)
- `src/tools/KnnActiveLabelMain.cpp` → `build/bin/nosp_knn_active_label.exe` (labels chosen poses on demand with `OptimalSliceEvaluator`)
- `tests/neural/test_knn_active_selection.cpp`
- `playground/30_knn_active_labelling/{run_all.bat, README.md, scripts/run_flow.py, scripts/acquire.py, scripts/condense.py, configs/gate.yaml}`
- `CMakeLists.txt` (1 tool, 1 CTest)
- Reuses (no edits): `tools/training/train_model1.py` for the downstream Model 1 arm.

**Architectural References:** `architectural_solution.md` §3.1 (ground-truth collector), §3.3 (Model 1 / Model 2 training data); `design_intent.md` §1.2 (ground truth per view, by measurement), §2 (Fibonacci sampling is the uniform reference).

---

## 0. Owner decisions (2026-10-11)

| # | Decision |
|---|---|
| D1 | kNN is used **for data reduction at collection time**: a pose is labelled (full 153-candidate sweep) only when its k nearest labelled neighbours disagree in outcome space. |
| D2 | A second arm reduces an already-labelled set: lossless condensing at ρ ≥ 0.97 (Hart CNN + reduced-NN in outcome space). This is the "data reduction solver for similar data" of the original idea. |
| D3 | Independent backlog entry and playground idea 30. |
| D4 | Test-set ρ ≥ 0.97 fractions in the gate are measured on **non-flat** test views only (headroom > 0.5 %); all-view curves are reported beside them. |
| D5 | The **multi-shell** pool (shells `0.4,1,4`) is primary (already the §4.1 setting); the single-radius v1000 serves quick runs only. |
| D6 (2026-10-16) | `nosp_datagen --seed` is provenance-only (`src/spatial/BatchDataCollector.cpp:192-204`, `OrbitParamsFor` ignores `config.seed`), so per-seed pools are byte-identical. Replicate units are **disjoint seeded subsets of one master pool** (`partition_seed` 20261016); pool/test disjointness is checked by position, not assumed from the seed. |
| D7 (2026-10-16) | All 5 gate units are multi-shell (master 6670 views/shell = 20,010 poses, 5 x 4002); fixed radius only in `--quick` (D5). Gate: "for at least 4 of 5 pool subsets ..." (`GateSpec(at_least=4, unit="pool subset", min_units=5)`), Stage 0 still awaiting the owner's freeze. |

## 1. Problem statement and scope

Ground truth costs one full sweep per pose. `collection-campaign-runner` and Model 1/2 training scale with the number of labelled poses. The pre-plan probe (§3) shows poses cluster around 44 winners, so uniform sampling spends most labels where the answer is already known.

**Goals.**
1. **Acquisition:** at a label budget of B % of a pool, kNN-disagreement acquisition reaches held-out ρ ≥ 0.97 coverage close to the full-pool kNN, and clearly above uniform Fibonacci / random selection at the same B.
2. **Condensing:** report how far a labelled set shrinks while every training pose stays served at ρ ≥ 0.97 (lossless).
3. **Downstream:** Model 1 trained on the actively chosen subset, compared with Model 1 trained on a random subset of the same size (report; owner may promote it to a gate).

**Non-goals.** No new model architecture; no change to the datagen format.

## 2. Golden rules
- **Rule 9 and reveal honesty:** the pool is a measured dataset. "Acquiring" a pose reveals its stored measured label. Stage 2 Item 3 then re-labels the acquired set live with `nosp_knn_active_label` and checks bit-equality with the stored vectors, so the protocol is shown to be equivalent to on-demand labelling.
- The unacquired pool labels are never read by the acquisition function (enforced by an index-only API in `acquire.py` and a unit test).
- Held-out test poses are disjoint from the pool (different datagen seed).
- Every Model 1 arm's predictions are evaluated (no decorative training).

## 3. Baseline state (audited 2026-10-11)
- `nosp_datagen` + `S.datagen` (cache by `views/rays/seed/shells`); `.nospds` stores `costVector[153]`.
- `OptimalSliceEvaluator` labels one pose in one call (all 153 candidates).
- **Pre-plan probe (2026-10-11, bunny v1000, not a verdict):** 44 distinct winners; greedy set cover at ρ ≥ 0.97 needs **38** planes. Plane-level reduction is weak at this threshold. Pose-level condensing (keeping pose prototypes, not planes) is the open question this idea measures.
- Full-pool 5-NN reference: ρ ≥ 0.97 on 66 % of held-out poses (constant 43 %).

## 4. Definitions

### 4.1 Pool, budget, units
- Pool `P`: `views = 4000`, shells `0.4,1,4`, seeds {1337, 7331, 9101}. Test `T`: 600 poses from seed 4242 (same shells).
- Budget `B ∈ {5, 10, 20, 30, 50} %` of |P|. Seed set: 2 % Fibonacci-uniform subset (deterministic).

### 4.2 Acquisition scores (pose q unlabelled, neighbours from the labelled set L)
- `a_vote = 1 − n_top1/k` (vote disagreement).
- `a_outcome = 1 − min_{i,j∈kNN} ρ_i(b*_j)`: the neighbours' winners do not serve each other at ρ ≥ 0.97 (outcome-space disagreement; uses only labelled neighbours' cost vectors).
- `a_dist = ‖x_q − x_(1)‖` (coverage, for the farthest-first baseline).
- Batch mode: pick the top-s by score with a minimum-separation rule (s = 1 % of |P| per round), relabel, and rebuild the index.

### 4.3 Arms
`random`, `fibonacci-uniform`, `farthest-first` (a_dist), `knn-vote` (a_vote), `knn-outcome` (a_outcome), and `full-pool` (upper reference).

### 4.4 Condensing (D2)
Hart CNN in outcome space: keep a pose only if its kNN vote over the kept set fails ρ ≥ 0.97 at that pose. Then run a reduced-NN pass that drops a kept pose if every training pose is still served. Report the kept fraction, ρ on test, and order sensitivity (5 shuffles).

## 5. Staged implementation

### Stage 0: Gate freeze
- **Item 1:** Proposed gate: *"for at least 4 of 5 (seed × shell-set) units, `knn-outcome` at B = 30 % keeps ρ ≥ 0.97 on non-flat test views within 2 pp of `full-pool` and ≥ 5 pp above `fibonacci-uniform` at the same budget."*
- **Item 2:** `GateSpec(quantifier="at_least", at_least=4, unit="seed x shellset", min_units=5, baseline="fibonacci-uniform at equal budget")`.

### Stage 1: Header contracts
- **Item 1:** `PoseKnnIndex` (shared).
- **Item 2:** `nosp_knn_active_label` CLI contract: `--mesh --pool P.nospds --ids ids.txt --out labelled.nospds` (labels only the listed pose ids, with the same evaluator config as datagen, plus a provenance sidecar).

### Stage 2: Core algorithms and flow
- **Item 1:** `acquire.py`: implements the arms and budget curve and writes the `ids_<arm>_<B>.txt` files plus a learning-curve CSV (test ρ ≥ 0.97 fraction against labels used).
- **Item 2:** `condense.py`: D2 on the full pool, and also on each acquired set.
- **Item 3:** `03_relabel_check`: runs `nosp_knn_active_label` on `knn-outcome @ 30 %` ids and asserts bit-equality with the stored cost vectors (the reveal-honesty proof). Records the wall time per label.
- **Item 4:** `05_model1`: `train_model1.py` on the `knn-outcome @ 30 %` subset and a `random @ 30 %` subset (3 seeds each); measured η on T.
- **Item 5:** Flow: `01_dataset` → `02_acquire` → `03_relabel_check` → `04_condense` → `05_model1` → `06_gate`.

### Stage 3: Verification
- **Item 1:** `test_knn_active_selection.cpp` (C++ side: `PoseKnnIndex` brute-force parity; `nosp_knn_active_label` on 8 ids equals the datagen records bit for bit).
- **Item 2:** Python flow tests: the acquisition never reads unlabelled `costVector` (access-counting wrapper); the condensing invariant holds after every removal; the budget is never exceeded.

## 6. Acceptance criteria
- CTest green, 0 `/W4` warnings; relabel bit-equality is 100 %.
- Idea 30 full ends with exit 0 or 4, and integrity is OK.
- Evidence: `.ignore/benchmark_results/knn_active_labelling/` (learning curves, condensing table, Model 1 arm table).

## 8. Risks
- **Small headroom:** flat poses are cheap to cover. Report curves on non-flat poses as well.
- **Pool reveal:** if relabel equality ever fails (non-determinism), the verdict is void, and the flow must switch to true on-demand labelling (the tool already supports it).
- **Weak plane-level reduction (38/44):** that is expected. D2 measures pose-level reduction, which can still be large.

## 9. Follow-ups
- Drive `collection-campaign-runner` with `knn-outcome` acquisition.
- Use `knn-confidence-gate` rejections as the online acquisition signal (self-healing in the onion layer).

## 10. Implementation notes (2026-10-16)
- **Stage 1 Item 2 done:** `nosp_knn_active_label` re-scores listed ids through `LoadDatasetForReplay` + `EvaluatePoseForDataset` (the verifier's path); sidecar `OUT.active_label.json`; CTest `knn_active_selection` (24-pose 3-shell fixture: bit-equality, thread invariance, tampered pool, bad ids, wrong mesh, pool-overwrite refusal).
- **Stage 2 implemented, not run:** flow `dataset -> partition -> acquire -> relabel_check -> condense -> train_model1_arm -> predict -> model1_eval -> gate`. The §2 statement "held-out test poses are disjoint (different datagen seed)" was false (see D6); disjointness now rests on a position-overlap check in stage `dataset`.
- **Model 1 arm:** `nosp_pred_eval` binds train = eval = labels; this arm trains on a subset and scores on the test set by design, so it runs `--allow-unbound-forensics` (exit 6) with the binding checked by the flow. Report only.
- **Stage 3 Item 1 (`PoseKnnIndex` parity) deferred** to the `knn-confidence-gate` owner of `PoseKnnIndex`; idea 30's numpy kNN is tested against a naive loop (CTest `knn_active_labelling_py`, 27 cases).
