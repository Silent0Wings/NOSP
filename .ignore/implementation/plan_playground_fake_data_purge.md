# Plan: Playground fake-data purge (rule 9)

- **Feature:** `playground-fake-data-purge`
- **Plan Status:** 🔵 In Progress (2026-10-10: Stage 2 Items 1, 3, 4, 5, 6 done; Item 2 `nosp_pred_eval` blocked on `split-family-registry`, awaiting user approval; see execution log)

> **Progress 2026-10-10**
> - Item 1 (void-fake-verdicts): done. 02–07 verdicts renamed `verdict.voided-20261010*.json`; `state.json` voided too (resume restored the fake stages); READMEs stamped; 02–06 fake stages replaced with `S.not_implemented`; 07 missing binary → INCOMPLETE, launcher `goto` pattern, a pre-existing f-string SyntaxError fixed. All six quick launchers exit 3. `compare_all.py` shows VOID.
> - Item 4 (fake-data-lint): done. `_shared/rule9_patterns.py`, `tests/lint/test_playground_rule9.py`, fixture, CTest `playground_rule9_lint` (passes, 0 violations). One rename for the rule: `01 .../experiment_direction_encoding.py` `make_batches` → `train_batches` (minibatch shuffle is legal per the plan, the rule exempts train*/split*).
> - Item 2 (`nosp_pred_eval`): blocked on `split-family-registry` (`include/nosp/spatial/SplitFamily.hpp` does not exist).
> - Item 3 (predict_onnx / shared stages), Item 5 (09–12 audit), Item 6 (downstream table): not started.
- **Written:** 2026-10-10
- **Backlog:** `.ignore/todo/todo.md` → "🚨 BLOCKER: Fake data in playground flows (2026-10-09)"; mirrored in `.ignore/todo/todo_models_ml.md`
- **Per-idea plans (children of this one):**
  `plan_fake_data_idea_02.md`, `plan_fake_data_idea_03.md`, `plan_fake_data_idea_04.md`,
  `plan_fake_data_idea_05.md`, `plan_fake_data_idea_06.md`, `plan_fake_data_idea_07.md`
- **Sibling (not duplicated here):** `playground-integrity-check` (separate checker script; this plan supplies the shared rule-9 pattern module it reuses)

## 0. Target files

| File | Change |
|---|---|
| `playground/0[2-6]_*/scripts/run_flow.py` | fake stages removed; replaced by `S.not_implemented(...)` until the per-idea rebuild lands (Stage 2 Item 1) |
| `playground/0[2-7]_*/README.md` | status line → `VOID (fake data, rule 9)` (07 already carries it) |
| `playground/07_asymmetric_split_depth/run_all.bat` | `goto` launcher pattern (copy of idea 08's) |
| `playground/_shared/compare_all.py` | shows `VOID` for an idea whose only verdict is archived as voided |
| `playground/_shared/rule9_patterns.py` | **new**: one AST-based rule-9 pattern checker, shared with `playground-integrity-check` |
| `playground/_shared/stages.py` | **new stages**: `onnx_predictions(...)`, `measured_eval(...)`; `require_binary(...)` helper |
| `playground/_shared/predict_onnx.py` | **new**: run an exported ONNX on held-out poses → fingerprinted predictions CSV |
| `include/nosp/spatial/PredictionEvaluator.hpp`, `src/spatial/PredictionEvaluator.cpp` | **new**: rebuild-and-trace scorer for a model's own predictions |
| `src/tools/PredictionEvalMain.cpp` | **new CLI** `nosp_pred_eval` |
| `include/nosp/spatial/SplitFamily.hpp` | **extension** (after `split-family-registry` lands): `ISplitFamily::PlaneFromParams` |
| `CMakeLists.txt` | `nosp_pred_eval` target (guarded `if(EXISTS)`), `nosp_pred_eval_tests`, CTest `playground_rule9_lint` |
| `tests/spatial/test_prediction_evaluator.cpp` | **new** |
| `tests/lint/test_playground_rule9.py`, `tests/lint/fixtures/rule9_seeded_violation.py` | **new** |
| `audits/audit_<ts>_Playground_Rule9_Ideas_09_12.md` | **new**: line-by-line audit of 09–12 |
| `playground/PLAYGROUND_RULES.md` | rule 8 note: a missing tool is `Incomplete`, never `StepFailed` |

**Architectural references:** `architectural_solution.md` §3.1 "Optimal Split Metric Extraction" (the cost every gate is measured in), §3.3 (models are judged on the deployed artifact), §5 milestone M2 (η definition, `supervised_brute_force_search_pipeline.md` §5); `playground/PLAYGROUND_RULES.md` rules 2, 4, 5, 8, 9; `plan_split_family_registry.md` §1.2 (`ISplitFamily`, frozen family ids 0–4).

## 1. Problem statement & scope

Ideas 02–07 published PASS/FAIL verdicts from numbers the flows invented (evidence table in `todo.md`, 2026-10-09). Two root causes, both fixed here:

1. **No measured way to score a non-axis prediction.** `nosp_eval` prices predictions by looking up a measured 3 axes × 51 offsets grid (`HeadroomEvaluator.hpp:62`, `LookupCandidateCost`). It cannot price a camera-frame, oriented, PCA, view-depth-shift, multi-level or side-budget prediction, and `nosp_eval` has no `--depthplane` mode, even though idea 08's `eval_model3` stage calls `nosp_eval.exe --depthplane`. The existing depth-plane tool is `nosp_headroom_audit --depthplane` (`CMakeLists.txt:1761`, `src/tools/HeadroomAuditMain.cpp`). It is a pre-training **audit** of label headroom (idea 08's G1) and cannot score a model's predictions. Every flow that needed one of those simulated it instead.
2. **No guard.** Nothing fails when a flow uses `np.random` in eval code or builds a "model cost" from the oracle.

Scope of this plan (the umbrella):
- void the fake verdicts so nothing cites them (`void-fake-verdicts`);
- build the shared measured evaluator `nosp_pred_eval` and the two shared Python stages every rebuilt flow uses;
- the rule-9 lint (`fake-data-lint`);
- audit ideas 09–12 (`audit-09-10-11-12`);
- list and reopen downstream decisions (`downstream-decisions-recheck`).

The per-idea rebuilds (`rebuild-02-07-on-measurements`, `idea-07-real-sweep`) are specified in the six child plans; this plan only owns what they share.

**Non-goals:**
- No family candidate generation (owned by `split-family-registry` and the five family entries).
- No new gates and no gate changes. Every rebuilt flow keeps its declared gate (rule 4). Where code and declared gate disagree, the **declared gate string** wins and the child plan says so.
- No full-mode runs inside this plan without asking (each is 1000 views × 6 shells; see memory "no long re-runs without asking").
- `playground-integrity-check`'s launcher wiring and `compare_all` integrity column belong to that entry.

## 2. Principles & golden rules

1. **One scorer.** Every prediction is scored by building the real tree (`SplitConstrainedBuilder`) and tracing the view's real rays (`ViewpointMetricProfiler::ProfileViewpoint`) — the same path the labeler used. Python never computes a cost; it only aggregates numbers the C++ tool wrote.
2. **One geometry owner.** A predicted plane is turned into a `SplitPlane` by the family that defines it (`ISplitFamily::PlaneFromParams`), never by Python, so a label and a prediction with the same params are the same plane.
3. **Self-checking evaluator.** For every view the tool rebuilds the SAH tree and compares its cost with the dataset's stored `sahCost`. Any mismatch means the camera/ray grid was not reconstructed exactly, and the run refuses (exit 3) instead of reporting.
4. **No clipping to the oracle.** The fake flows clipped "model cost" into `[C_opt, C_SAH]`. The real scorer reports `C_pred` as measured, including regressions above SAH. A fallback-to-SAH policy is allowed only if the model itself outputs it and that output is what is scored.
5. **Missing tool or dependency → INCOMPLETE (exit 3).** Never `StepFailed` (ERROR), never a random fallback.
6. **Zero allocation in the per-view loop** after warm-up: one `BuildArena`, one `FlatBVH` filled through the in-place `BuildWithSplit(..., FlatBVH& outBvh)` overload, one ray buffer, one `RayHit` scratch, reserved once. (The value-returning `Build*()` entry points copy out two vectors per call, `SplitConstrainedBuilder.hpp` CopyOut note; `BuildDefaultSAH` and `BuildWithSplitTree` need in-place overloads too — added in Stage 2 Item 2, or P8 is scoped to the root-mode path and the gap is recorded.)
7. **Namespace:** `nosp::spatial` for the evaluator library; the CLI's `main` lives in `src/tools/` outside the core glob (same as `nosp_eval`).
8. **Fingerprint binding:** predictions CSVs carry `# train_dataset_sha256=` / `# eval_dataset_sha256=`; same exit 4 / forensic exit 6 contract as `nosp_eval`.

## 3. Baseline state (audited 2026-10-10)

| Item | State |
|---|---|
| `nosp_eval` (`src/tools/HeadroomEvaluator.cpp`) | axis grid lookup only; exit codes 0/1/2/3/4/6; fingerprint check present. No `--depthplane`. |
| `SplitConstrainedBuilder::BuildWithSplit` | accepts any `SplitPlane` incl. `SplitPlane::Oriented(n, d)` (`MeshSplitter.hpp:43`). Child-slot contract pinned (forced SAH root = `BuildDefaultSAH` cost). |
| `SplitConstrainedBuilder::BuildWithSplitTree` | preorder **axis-aligned node-local** planes only (`PlaneNode{axis, t}`); no oriented nodes. |
| `nosp_recursive_eval` (`tools/bench/recursive_eval.cpp`) | precedent: reconstructs pose camera + cached ray grid, rebuilds a predicted tree, measures it. Reused for the reconstruction code path. |
| `split-family-registry` | planned, not implemented. `ISplitFamily::Generate` emits a fixed grid; **no params → plane entry point** (needed for continuous predictions). |
| Flows 02–06 | fake `audit`, `train` (random fallback), `eval` (oracle + noise, clipped). On-disk full verdicts: 02 FAIL, 03–06 PASS. |
| Flow 07 | already rebuilt (calls `nosp_depth_budget_sweep`), README already VOID-stamped. But: the binary has **no source and no CMake target**; its absence raises `StepFailed` (ERROR); launcher still has the `%errorlevel%`-in-block bug; the old fake **full PASS 6/6** `verdict.json` is still in `_output/07_.../full/`. |
| Lint | `tests/lint/` exists with Python CTest registration pattern (`CMakeLists.txt:1484-1498`). No rule-9 lint. |

## 4. Staged implementation

### Stage 1 — Contracts

**Stage 1, Item 1 — Void protocol.**
- README: first status line becomes `**Status: VOID (fake data, PLAYGROUND_RULES.md rule 9) — verdict withdrawn 2026-10-10; rebuild: plan_fake_data_idea_NN.md**`. The "Known so far" sections keep only measured numbers, each with its source path.
- `_output/<idea>/{full,quick}/verdict.json` produced by a fake flow is **renamed** (not deleted) to `verdict.voided-20261010.json`, keeping the evidence of what was published.
- `compare_all.py`: an idea with no `verdict.json` but a `verdict.voided-*.json` prints verdict `VOID` and detail `fake data (rule 9)`. `VOID` does not count as ERROR for the exit code.
- `todo.md` per-idea entries already say VOID; no further text change until rebuilt.

**Stage 1, Item 2 — Rule-9 pattern module** (`playground/_shared/rule9_patterns.py`):
```python
@dataclass(frozen=True)
class Violation:
    path: Path; line: int; rule: str; snippet: str   # rule ∈ RULES below

RULES = ("random-in-eval", "oracle-plus-noise", "constant-added-to-measured",
         "formula-label", "random-fallback", "clip-to-oracle", "decorative-training")

def check_file(path: Path) -> list[Violation]: ...       # AST-based, no regex on source text
def check_tree(root: Path) -> list[Violation]: ...       # playground/*/scripts/*.py + _shared/*.py
```
AST rules (each one cites the 2026-10-09 evidence it would have caught):
- `random-in-eval`: any `np.random.*` / `random.*` / `torch.rand*` call outside a function whose name starts with `train` or `split` (seeding, permutation for splits and minibatch shuffles stay legal there). Catches 03:197, 04:158/199, 05:197, 06:200, 07:241.
- `oracle-plus-noise`: a `BinOp` of the shape `X + (Y - X) * <expr>` where `X`/`Y` name-match `opt|oracle|best` / `sah`. Catches 02:212 and all `eval_*` functions.
- `constant-added-to-measured`: `<expr> + np.where(<cond>, <Const>, <Const>)` or `+ <float literal>` applied to a name containing `headroom|cost|gain|vh`. Catches 02:80, 03–05:50, 06:51-53, 07:60-63.
- `formula-label`: an assignment to a name containing `label|target|budget` whose value is `np.clip(...)` of an arithmetic expression over pose fields (`radius`, `dist`). Catches 07:138.
- `random-fallback`: an `except ImportError` handler, or an `else` branch of `if TORCH_AVAILABLE`, that contains any random call or a `np.full(...)` prediction.
- `clip-to-oracle`: `np.minimum(<sah>, np.maximum(<opt>, ...))` (either nesting order). Catches every fake eval.
- `decorative-training`: a stage function named `train*` whose return dict's keys are never read by any function that calls `fc.run` on `nosp_eval`/`nosp_pred_eval` (static def-use over `ctx.out[...]` keys). Reported as a warning by the lint, as a BROKEN reason by the integrity check.
Suppression: none in `scripts/`. The only allowlist is the seeded fixture path.

**Stage 1, Item 3 — Predictions CSV contract v1** (consumed by `nosp_pred_eval`). Comment header lines (all required):
```
# nosp_predictions v1
# mode=root|tree|side_budget
# train_dataset_sha256=<hex>
# eval_dataset_sha256=<hex>
# model_sha256=<hex of the ONNX that produced the rows>
```
Rows (headerless):
- `root`: `viewId,familyId,p0,p1,p2,p3` — one row per held-out view; params in the family's own layout (`plan_split_family_registry.md` §1.2).
- `tree`: `viewId,node,familyId,p0,p1,p2,p3` — preorder node index `i` (children `2i+1` lower / `2i+2` upper, `BuildWithSplitTree` convention); node-local params; absent nodes omitted.
- `side_budget`: `viewId,dNear,dFar` (integers 0..3).

**Stage 1, Item 4 — `PredictionEvaluator` header** (`include/nosp/spatial/PredictionEvaluator.hpp`):
```cpp
namespace nosp::spatial {

enum class PredictionMode : std::uint8_t { Root, Tree, SideBudget };

struct PredictedNode {             // Tree mode; Root mode uses node 0 only
    std::uint16_t node = 0;
    std::uint16_t familyId = 0;
    std::array<float, 4> params{};
};

struct ViewPrediction {
    std::uint32_t viewId = 0;
    std::span<const PredictedNode> nodes;  // Root/Tree
    std::uint8_t dNear = 0, dFar = 0;      // SideBudget
};

struct ViewScore {
    std::uint32_t viewId = 0;
    float sahCostDataset = 0.f;    // stored label
    float sahCostRebuilt = 0.f;    // recomputed here; must match (parity guard)
    float optCost = 0.f;           // family/tree/budget oracle from the label file
    float predCost = 0.f;          // MEASURED: rebuild + trace of the prediction
    float eta = 0.f;               // (C_SAH - C_pred) / (C_SAH - C_opt); NaN when C_SAH == C_opt
    bool degenerate = false;       // prediction produced an empty side (scored as the fallback tree, flagged)
};

struct PredictionEvalConfig {
    PredictionMode mode = PredictionMode::Root;
    BuildConfig build{};                 // must equal the labeler's (checked against provenance)
    float sahParityRelTol = 1e-5f;       // parity guard tolerance
};

class PredictionEvaluator {
public:
    explicit PredictionEvaluator(std::span<const Triangle> tris, const PredictionEvalConfig& cfg);
    /// Rebuilds and traces one view. Zero heap allocation after the first call.
    [[nodiscard]] ViewScore Score(const ViewContext& view, const ViewPrediction& pred);
private:
    BuildArena arena_; FlatBVH bvh_;
    std::vector<Ray> rays_;                 // reserved once to rays^2
    std::vector<RayHit> hits_;              // caller-owned scratch for the non-allocating
                                            // nosp::camera::ViewpointMetricProfiler::ProfileViewpoint overload
    // NEVER call the convenience ProfileViewpoint overload: it allocates its RayHit vector per call.
};
}  // namespace nosp::spatial
```
`ViewContext` = camera + ray-grid parameters reconstructed from the dataset record and its provenance (`rays`, aspect, radius scale); the reconstruction is lifted from `nosp_recursive_eval` into a shared function rather than copied.

**Stage 1, Item 5 — `ISplitFamily::PlaneFromParams`** (lands after `split-family-registry`):
```cpp
/// The plane this family means by `params`, for continuous (predicted) values.
/// Must return exactly Generate()'s plane when `params` equals a grid candidate's params.
[[nodiscard]] virtual SplitPlane PlaneFromParams(const FamilyContext& ctx,
                                                 std::span<const float, 4> params) const = 0;
```
Grid identity (above) is a hard test for every family.

**Stage 1, Item 6 — CLI `nosp_pred_eval`:**
```
nosp_pred_eval --labels <.nospds|.nospfam|.hier|.nospdp|sweep.json> --mesh <obj>
               --predictions <csv> --out <prefix> [--required-eta 0.85]
               [--min-headroom-pct 1.0] [--split-name S] [--allow-unbound-forensics]
```
Writes `<prefix>.md` (human), `<prefix>.json` (the gate reads only this) and `<prefix>_views.csv` (one `ViewScore` per row).
JSON keys: `mode, views, meanEta, medianEta, p10Eta, etaPooled, costRatio, oracleCostRatio, regressionCount, degenerateCount, sahParityMaxRelErr, populationB{views,meanEta}, gatePassed, requiredEta`.
Exit codes = `nosp_eval`'s (0 pass, 1 fail, 2 usage, 3 I/O / parity refusal / **mode unavailable**, 4 fingerprint mismatch, 6 forensic). Exit 3 with `mode unavailable: needs <backlog id>` when a mode's builder is not compiled in (Tree needs oriented `BuildWithSplitTree` from `multi-level-mixed-family-labels`; SideBudget needs `SideBudgetBuilder` from `asymmetric-split-depth-experiment`).

**Stage 1, Item 7 — Shared Python stages** (`playground/_shared/stages.py`):
```python
def require_binary(name: str, owner: str) -> Path      # missing -> raise Incomplete(f"{name} not built; owner: {owner}")
def onnx_predictions(mode: str, splits, name="predict") -> Stage
    # runs predict_onnx.py on each run dir's exported ONNX over that split's held-out poses;
    # missing onnxruntime -> Incomplete; writes the Item 3 CSV with all five header lines
def measured_eval(required_eta: float, splits, label_key: str, name="eval") -> Stage
    # one nosp_pred_eval per seed x split; reads <prefix>.json only; exit 3 -> Incomplete
```

### Stage 2 — Implementation

**Stage 2, Item 1 — `void-fake-verdicts`** (do first, no build needed):
1. Ideas 02–06: rename on-disk `verdict.json` files per Item 1; stamp READMEs; in each `run_flow.py` replace the fake `audit`/`reaudit`/`train`/`eval` stages with `S.not_implemented("<stage>", "rebuild: plan_fake_data_idea_NN.md")` while keeping `S.datagen()` (real). The flow then ends INCOMPLETE (exit 3).
2. Idea 07: rename the stale fake `verdict.json` (full and quick); switch `run_all.bat` to the `goto` pattern; change `sweep_preflight`'s missing-binary branch from `StepFailed` to `Incomplete` (details in `plan_fake_data_idea_07.md`).
3. Run each launcher in `--quick` once (seconds; datasets are cached) and record exit codes: expected 3 for all six.

**Stage 2, Item 2 — `nosp_pred_eval`.**
- Per view: reconstruct `ViewContext`; build SAH (`BuildDefaultSAH`) → trace → parity check against the stored `sahCost` (relative error > tol → stop with exit 3 and name the view). Then build the prediction:
  - Root: `BuildWithSplit(tris, family.PlaneFromParams(ctx, params), cfg)`;
  - Tree: `BuildWithSplitTree` with node-local family planes;
  - SideBudget: `SideBudgetBuilder`.
  Trace with `ProfileViewpoint` → `predCost`.
- `optCost` is read from the label file of the same family/mode (never recomputed with different arithmetic).
- Aggregate both populations as `nosp_eval` does (`HeadroomEvaluator::ComputeEta`; reuse, do not re-implement).
- Deterministic: views processed in file order; no threading in v1.

**Stage 2, Item 3 — `predict_onnx.py` + shared stages.** ORT session per run dir, inputs from the same normalisation stats the trainer saved (stats file is part of the run dir; missing → Incomplete). The CSV's `model_sha256` is the hash of the ONNX file actually loaded.

**Stage 2, Item 4 — `fake-data-lint`.** `tests/lint/test_playground_rule9.py <repo_root>`:
- runs `rule9_patterns.check_tree`; exit 1 listing every violation;
- **self-test first:** checks `tests/lint/fixtures/rule9_seeded_violation.py` (one instance of each of the 7 rules) and fails unless all 7 are reported;
- CTest `playground_rule9_lint` (LABELS `lint`), registered beside `examples_manifest_lint`.
Expected on today's tree: red (02–06 fake code). It turns green when Stage 2 Item 1 removes the fake stages, before any rebuild.

**Stage 2, Item 5 — `audit-09-10-11-12`.** One audit file. For each idea, a table: every number in the gate → the code line that computes it → the binary/model output it comes from → MEASURED / DERIVED-FROM-MEASURED / INVENTED. Inputs already known: 09 (near-unfailable depth-2 vs depth-1 gate, 48 views/1 seed, launcher bug), 10 (PASS from one depth of one workload), 11 (gate says "every pair", code passes on "any"), 12 (quick only, launcher bug). Any INVENTED → void that idea with Item 1's protocol. Gate-vs-code mismatches are recorded, not fixed here (they are `playground-issue-idea-NN` work).

**Stage 2, Item 6 — `downstream-decisions-recheck`.** Search `todo.md`, `.ignore/implementation/*.md`, `design_intent.md`, playground READMEs and `audits/` for citations of ideas 02–07 results (search terms: idea folder names, `near_advantage`, the published η/costRatio values from the voided verdicts). Output: a table appended to the `playground-fake-data-purge` entry (decision, where, which voided result, reopened entry). Known item: idea 08 dropped per-side budgets partly because of idea 07 → reopen in `depth-and-plane-predictor`.

### Stage 3 — Verification

Unit tests (`tests/spatial/test_prediction_evaluator.cpp`, target `nosp_pred_eval_tests`):

| ID | Test | Pass condition |
|---|---|---|
| P1 | `axis_root_reproduces_label` | Root mode, family 0, params = a view's (bestAxis, bestT) → `predCost == bestCost` exactly (bunny, 32 views) |
| P2 | `sah_plane_reproduces_sah` | forcing SAH's own root partition → `predCost == sahCostRebuilt` (existing child-slot contract) |
| P3 | `sah_parity_guard_refuses` | perturb one stored `sahCost` by 1 % → exit 3 naming that view |
| P4 | `no_clip` | a deliberately bad prediction (t = 0.05 on the worst axis) → `predCost > sahCost`, `eta < 0`, counted in `regressionCount` |
| P5 | `fingerprint_mismatch_exit4` | wrong `train_dataset_sha256` → exit 4; with `--allow-unbound-forensics` → exit 6 |
| P6 | `mode_unavailable_exit3` | Tree / SideBudget mode in a build without their builder → exit 3 + owner id in stderr |
| P7 | `plane_from_params_grid_identity` | for every registered family, `PlaneFromParams(candidate.params) == candidate.plane` bit-for-bit |
| P8 | `noalloc_per_view` | `NOSP_EXPECT_NO_ALLOC` around `Score()` for views 2..N |
| P9 | `deterministic` | two runs → byte-identical `_views.csv` |

Oracle parity: `nosp_pred_eval` adds no traversal code; it calls `ProfileViewpoint` on `FlatBVH`s whose traversal is already parity-tested against `BruteForceIndex` (`nosp_traversal_tests`). P1/P2 tie the new tool to the labeler's numbers.

Lint tests: L1 self-test (7/7 seeded rules caught); L2 today's tree before Item 1 → reports at least the violations at the `todo.md` evidence lines; L3 after Item 1 → green.

Flow tests: every 02–07 `run_all.bat --quick` exits 3 after Item 1; `compare_all.bat` shows 02–06 `VOID` and no PASS/FAIL for 02–07.

## 5. Acceptance criteria

1. No PASS/FAIL from ideas 02–07 is visible in `compare_all.bat`; all six exit 3 from their launchers until rebuilt.
2. `playground_rule9_lint` is green in CTest and its self-test catches 7/7 seeded rules.
3. `nosp_pred_eval` passes P1–P9; 0 new warnings (`-Wall -Wextra` MinGW / `/W4` MSVC); 0 heap allocations per view after warm-up.
4. The 09–12 audit exists, and every gate number of 09–12 is labelled MEASURED / DERIVED / INVENTED; invented ones are voided.
5. The downstream-decision table exists and each listed decision has a reopened entry.
6. Every idea 01–12 is backed by measured data end to end, or marked VOID / INCOMPLETE (the `todo.md` "Done when").

## 6. Execution log (2026-10-10, agent_fake_data_program Phases 1–2)

- [x] **Stage 2 Item 1 — void-fake-verdicts:** reviewed and ticked. All six quick launchers (02–07) exit 3 with honest INCOMPLETE reasons, no live fake `verdict.json` remains, and every live `state.json` holds only the real dataset stage.
- [x] **Stage 2 Item 4 — fake-data-lint:** reviewed and ticked. Self-test 7/7; real tree 0 violations; CTest `playground_rule9_lint` passes.
- [x] **Stage 2 Item 3 — shared stages + `predict_onnx.py`:** done (`S.require_binary`, `S.onnx_predictions`, `S.measured_eval`); 7 tests pass. **Deviation:** the task file asked to verify on an existing Model 1 run directory, but no run directory contains an ONNX (Model 1 predictions are made from checkpoints). The test exports a tiny deterministic model stamped with dataset provenance instead; that verifies the plumbing, not any result.
- [x] **Stage 2 Item 5 — audit, widened to 09–12 + 15–17:** `audits/audit_20261010-154335_Playground_Rule9_Ideas_09_17.md`. 09, 10, 11, 12 and 17 are measured. **15 and 16 are VOID** (invented probe; formula costs on a generated point cloud); both were voided with this plan's protocol and their quick launchers verified to exit 3. The rule-9 lint missed both because the fakes live in `tools/training/` modules (open item `rule9-lint-scan-imported-modules`).
- [x] **Stage 2 Item 6 — downstream-decisions-recheck:** table in the `todo.md` purge entry. Reopened: `model2-learned-lut` (probe), `view-conditioned-parameter-predictor` (+ `oriented-label-generation`, `five-baseline-benchmark`; plan criterion marked VOID), and idea 08's per-side-budget decision (deferred to the measured sweep).
- [ ] **Stage 2 Item 2 — `nosp_pred_eval`:** blocked. `include/nosp/spatial/SplitFamily.hpp` does not exist (`split-family-registry` is open, Hard/High, and needs the user's approval: task file Gate A).
- Acceptance status: 1 ✓ (no PASS/FAIL from 02–07 visible; all exit 3), 2 ✓, 3 ✗ (blocked), 4 ✓ (widened), 5 ✓, 6 ✓ for 01–12 except that 01 and 09–12 must be re-run under provenance before they count as "backed by measured data" in `compare_all` (rule 10).

## 6. Validity review (2026-10-10)

- `nosp_pred_eval` reuses `HeadroomEvaluator::ComputeEta` (Stage 2, Item 2), so its `meanEta` inherits the per-view conditioning measured in `plan_eta_gate_conditioning.md` (47 % / 32 % of bunny views have ≤ 0.5 % headroom; the best constant cell's mean η is −0.43 / −0.28 with pooled η −0.02). The JSON contract (Stage 1, Item 6) must therefore carry `etaPooled`, `costRatio`, `bestConstantCostRatio`, `regressionCount` and `populationB` as first-class keys (it lists `etaPooled` and `populationB` already; add the best-constant row), and every child plan's summary prints them beside the gated `meanEta`. Gate text is not changed here (rule 4).
- `predict_onnx.py` (Stage 2, Item 3) must apply the normalization stats saved by the trainer **as fitted on the training indices only** and refuse a run dir without the stats file and the split indices; otherwise the held-out predictions are computed with leaked statistics.
- Any expected-cost training in the rebuilt flows must use the renormalized term after `plan_cost_vector_degenerate_candidates_policy.md` §7 (degenerate candidates currently score 0 and are preferred).

## Execution log 2026-10-15
- Stage 2 Item 2 `nosp_pred_eval`: ROOT mode implemented to the Stage 1 Item 6 contract (see `todo.md` `measured-prediction-evaluator`). P1, P3, P4 (with the worst-candidate correction), P6, P7, P9 pass; P2, P5 (verified on the CLI: exit 4 / 6), P8 open. Tree / side_budget report mode-unavailable (exit 3) naming their owners.
