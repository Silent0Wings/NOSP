# Plan: Onion k-medoids prototype solver (variant of idea 32: clustered outcome-space prototypes instead of lossless condensing)

**Feature Name:** `onion-kmedoids-prototype-solver`
**Plan Status:** 🟢 Implementation in `playground/36_onion_kmedoids_prototype_solver/`; full run pending (`onion-kmedoids-run`).
**Backlog entry:** `.ignore/todo/todo.md` section **Q**; mirrored in `.ignore/todo/todo_spatial_splitting.md`.
**Isolation (user, 2026-11-02):** a variant of idea 32, and idea 32 stays intact. Nothing under `playground/32_onion_knn_prototype_solver/`, `src/`, `include/nosp/`, `tools/training/`, `tests/` or `playground/_shared/` changes. The only edit outside the idea folder is one guarded `add_subdirectory` block in the root `CMakeLists.txt`. Number 35 belongs to the unrelated `kmeans-bucket-gate`.

## 1. Question

Idea 32 keeps as many anchors as the lossless rule needs. This variant asks: **can a fixed-budget clustering of the anchors' measured cost vectors produce a plane cache as good as the gate requires, and at what prototype count?**

## 2. Decisions (user, 2026-11-02)

| # | Question | Decision |
|---|---|---|
| Q1 | What k-means tells us | The plane cache: reuse a plane on a hit, fall through to ONNX on a miss |
| Q2 | What is clustered | Measured cost vectors (outcome space) |
| Q3 | Variant | k-medoids. Centres are real anchors with measured costs, so `.nospknn` and the hit rule apply unchanged |
| Q4 | Gate | Idea 32's gate without the lossless criterion. Training-anchor coverage is reported. The cluster count is chosen on the calibration fold |

## 3. Algorithm

1. **Anchors:** the train fold, as in idea 32. An anchor with no valid plane (every candidate cost +inf or NaN) cannot serve anyone and is excluded and counted.
2. **Dissimilarity:** `d(i, s) = 1 - clamp(rho_s(winner_i), 0, 1)`, with `rho = neural::EffectiveRetention`. It reads how much anchor s loses if it uses the plane of anchor i. Every value comes from a measured `costVector`.
3. **Clustering:** `spatial::KMedoids` (PAM, the idea-26 implementation) on that matrix, called and not copied. It is deterministic, so there are no order seeds.
4. **Pose routing:** a query at runtime has a pose and no cost vector, and one cluster can be scattered across pose space. So each cluster is split into its pose-connected components: two anchors of a cluster are connected when one is among the other's `graph_neighbours` (8) nearest poses, over all anchors.
5. **Prototypes:** one per component, the member whose plane has the lowest total loss over that component (ties: lowest anchor). Its label stays its own `CostVectorWinner`, which `KnnPrototypeSolver` enforces.
6. **Runtime and evaluation:** a normal `.nospknn` file. `nosp_knn_prototype signals|heldout|paths` and idea 32's `calibrate_hit.py` are called unchanged, so hit rule and calibration match idea 32 bit for bit.

**Cluster-count choice (per unit, calibration fold only):** for each K in the sweep, the fitted hit rule's calibration hit rate. Highest feasible hit rate wins; ties take fewer prototypes, then smaller K. With nothing feasible, the smallest K is carried forward: its rule accepts nothing, so the unit fails on hit rate as a measured result.

## 4. Gate (declared before any result)

> for every seed x split of the multi-shell dataset, the k-medoids prototype solver's hits keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at equal or better % frames with rho >= 0.97

Criteria per unit: `precision_nonflat >= 0.97`, `hit_rate_nonflat >= 0.35`, `path_skip_gain_pp >= 10` (minimum over the four paths), `path_pct_pass_ok` (every path). 3 seeds x 2 splits = 6 units. Owner confirmed both strict readings for this idea (2026-11-02): every path and every unit. They remain open on idea 32. A missing radius map is INCOMPLETE.

**Reported, not gated:** training-anchor coverage, prototype count per K, and idea 32's lossless condensed set (k = 5, order seed 0) measured on the same splits through calibrate and heldout as a reference arm.

## 5. Stages

`dataset` → `cluster` → `calibrate` → `heldout_cpp` → `paths` → `gate`. Datasets and split definitions match idea 32 (shared cache, same seeds; a test pins split parity).

## 6. Rule 9

Clusters, labels and coverage come from measured cost vectors. Precision and hit rate come from the live held-out re-measurement in `nosp_knn_prototype heldout`. Nothing is simulated.

## 7. Acceptance

- `onionkm` CTests green, tool warning-free under `/W4`.
- A model written by the new tool loads in the unmodified `nosp_knn_prototype`.
- `check_integrity` OK for idea 36 and unchanged for the other ideas.
- `git status` outside the idea folder: the root `CMakeLists.txt` block and `.ignore/` only.

## 8. Risks

- **Fragmentation:** if clusters scatter across pose space, the component count (and so the prototype count) can approach the anchor count, removing the size advantage. It is reported per K, and is a valid finding.
- **Flat anchors** pass with most planes, so they can land in any cluster. Their medoids are still chosen by loss over all members of the component, and the gate excludes flat views.
- **Idea 32 has no full run yet.** The reference arm measures it here, so the comparison does not wait for that run.
