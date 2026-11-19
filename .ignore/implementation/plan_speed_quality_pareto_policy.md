# Implementation Plan: Speed quality pareto policy (idea 55, owner label x_18)

**Feature Name:** `speed-quality-pareto-policy`
**Plan Status:** 🟡 Planned (2026-11-02). No code exists, nothing has been built or run, and no number in this plan is a result of this idea. Numbers quoted from other ideas are their recorded outputs.
**Backlog entry:** `.ignore/todo/todo.md` → section **S** (entry `speed-quality-pareto-policy`); mirrored in `.ignore/todo/todo_spatial_splitting.md`
**Playground:** `playground/55_speed_quality_pareto_policy/` (governed by `playground/PLAYGROUND_RULES.md`; rule 9 from day one)
**Series plan:** [`plan_x_series_ideas_38_55.md`](plan_x_series_ideas_38_55.md): numbering, order and rules shared by ideas 38-55.
**Isolation:** a separate idea. No file of another idea, `playground/_shared/` or the engine changes. Existing tools and libraries are called, never edited.

**Target Files (all new, under `playground/55_speed_quality_pareto_policy/`):**
- `scripts/run_flow.py`
- `scripts/pareto_policy.py`
- `cpp/CMakeLists.txt`
- `cpp/src/spp_build_timer.cpp`
- `configs/budgets.json`
**Outside the idea folder (one block, implementation stage only):** root `CMakeLists.txt`: one guarded `option(...)` plus `add_subdirectory(playground/55_speed_quality_pareto_policy/cpp)`.

**Architectural References:** `architectural_solution.md` §3.4 (comparison suite, `BruteForceIndex` oracle); `design_intent.md` §1.2 (fair comparison, measured ground truth, non-unique optima), §1.3 (retired view-aligned root hypothesis). No frozen contract is contradicted, and idea 09's `CONTRACT.md` is consumed unchanged.

---

## 1. Problem Statement & Scope

**As proposed (x_18):** Output a Pareto set of (build cost, traversal cost) structures per view, and pick by a runtime budget. This replaces a single-objective verdict.

**Problem.** Idea 14 scores traversal only, so a structure that is slow to build looks as good as a fast one. A runtime with a build budget needs both.

### 1.1 Premise check (2026-11-02)
- **A Pareto set cannot replace the verdict.** Rules 2-4 require one declared decision with exit 0 or 4. The Pareto set is the method and the report; the gate is a sweep over budgets.
- **Build time is not measured by `nosp_structsel`.** A small idea-local timing tool is needed. Timing also needs a quiet, identified machine.
- **Per-view build cost only matters if structures are rebuilt.** If everything is built once at scene start, build cost is the same for every view. Amortizing over residency length makes this explicit, and the result may be that the Pareto set rarely changes per view.

### 1.2 Non-Goals
- No GPU measurement.
- No per-frame rebuilding claim beyond the declared residency values.

## 2. Principles & Golden Rules
- **Modularity:** one module per file, inside the idea folder.
- **Measured only (rule 9):** every number in a gate, report or `verdict.json` comes from a real trace or a real model's output. A step that cannot be measured is declared with `S.not_implemented` and the flow ends INCOMPLETE.
- **One decision (rule 8):** one stage decides, through `ctx.decide_gate(GATE_SPEC.evaluate(rows))`.
- **Own control:** the flow retrains or re-measures its baseline itself, with the same seeds, rather than reading another idea's outputs. Those verdicts can go stale.
- **Namespaces:** any C++ goes under `nosp::*` and follows the repository's RAII rules.

## 3. Baseline State
- Idea 14's recorded full verdict is PASS 9/11, but its gate only checks that entrants ran. Measured on the bunny: uniform-grid wins 50.38 % of views, flatbvh-sah 28.48 %, tinybvh 21.02 %, bvh-index 0.12 %, and nosp-oracle 0 %. View-dependence index 0.4962, per-view oracle gain 4.369 % over the global best (uniform-grid). Its integrity is BROKEN (shared hash).
- Traversal costs are measured counters. `hardware-environment-preflight` and `playground/run_measured.bat` define valid timing.

The folder has only `README.md` and the stub `run_all.bat`.

## 4. Staged Implementation

### Stage 1: Contracts & Data Structures
- **Stage 1, Item 1: Flow skeleton.** `scripts/run_flow.py` declares `Pipeline(IDEA, gate=GATE, params=PARAMS, stages=[...], gate_spec=GATE_SPEC)`, using `S.not_implemented` for each unbuilt stage so that the flow exits 3 until complete. Seeds default to `[1337, 7, 42]`, and view counts match the control idea unless this plan says otherwise.
- **Stage 1, Item 2: Interfaces.** Signatures to implement:

```python
@dataclass(frozen=True)
class Point:
    entrant: int
    build_ms: float
    trace_ms: float

def pareto(points: Sequence[Point]) -> list[Point]: ...
def pick(front: list[Point], budget_ms: float, residency_frames: int) -> Point: ...
```

- **Stage 1, Item 3: Configs.** Arm, threshold and split definitions go in `configs/`, recorded before the first full run.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** Time each entrant's build (repeated, median and spread recorded), with the machine record.
- **Stage 2, Item 2:** Convert counters to time using a measured per-test time on the same machine, and report that factor.
- **Stage 2, Item 3:** Build the per-view fronts, and tune the pick on training views.
- **Stage 2, Item 4:** Score each budget and residency on held-out views against the best single structure that fits.

### Stage 3: Verification
- **Stage 3, Item 1:** pytest: a dominated point never enters the front, and a tighter budget never picks a slower build.
- **Stage 3, Item 2:** CTest under label `spp`: the timer's entrant set matches the sidecar's.
- **Stage 3, Item 3:** `run_all.bat --quick` must work and write `mode: quick` (rule 5). Quick results never reach a README or the backlog.
- **Stage 3, Item 4:** `playground/_shared/integrity.py` reports no BROKEN check, and `playground_rule9_lint` passes for this folder.
- **Stage 3, Item 5:** Fairness: every arm in a comparison is scored by the same tool, on the same views and rays, with Ct = 1.0 and Ci = 1.2. Any newly built tree is checked against `BruteForceIndex` on a ray sample.
- **Stage 3, Item 6:** C++ tools are offline and add nothing to a query or render loop, so `NOSP_EXPECT_NO_ALLOC` does not apply unless a tool's kernel is later used at runtime. Tests register with CTest under the idea's own label, with no warnings under MSVC `/W4`.

## 5. Acceptance Criteria

### 5.1 Declared gate (rule 4). Proposed: thresholds await owner confirmation
> for every budget: pooled policy time / pooled time of the best single structure within that budget on the held-out views <= 0.985

- **GateSpec:** every budget, min 3 units, `ratio_vs_best_single <= 0.985`, baseline: the best single structure that fits each budget.
- **Pre-check (may end the flow with FAIL):** If the front has one point on more than 95 % of views at every residency, the flow ends FAIL "nothing to learn".
- A FAIL is a valid result. The gate does not move after the first full run.

### 5.2 Exit gates
1. `run_all.bat` reaches a measured verdict with exit 0 or 4, and writes `playground/_output/55_speed_quality_pareto_policy/full/verdict.json` with `mode: full`.
2. Integrity is OK or REVIEW with a stated reason; never BROKEN.
3. Isolation: `git status` shows changes only in this folder and the one root `CMakeLists.txt` block, plus docs and backlog. Other ideas' integrity lines are unchanged.
4. Evidence: every run output cited by the backlog is stored under `.ignore/benchmark_results/speed_quality_pareto_policy/`, never under `build/`.

## 6. Dependencies
- Timing needs a quiet machine (`hardware-environment-preflight`).
- Sidecar from `nosp_structsel`.

Heavy runs stay deferred under the owner's build-only rule: `speed-quality-pareto-policy-run` in the backlog holds them.

## Re-run 2026-11-07 (passing-ideas review)

Re-run because it records `nosp_structsel`, after the shared fixes S1-S3 of `.ignore/review/passing_ideas_2026-11-07.md`. The gate, thresholds and view counts are unchanged.

| attempt | verdict | what happened |
|---|---|---|
| old | FAIL 0/3 | `.ignore/review/old_verdicts_2026-11-07/55_speed_quality_pareto_policy.verdict.json` |
| 1 (--force) | ERROR | `spp_build_timer.exe` predated the S1 fix, so its bvh-index composite differed from the rebuilt sidecar's by 1.15. Only that tool was rebuilt. |
| 2 (--force) | INCOMPLETE (exit 3) | Preflight passed, but 25.5 % foreign load appeared during the timing, so no number was kept. This verdict stays on disk. |
| 3 (resume, timing only) | **BLOCKED** | 40 preflight tries over 30 min were all refused (foreign load 10.6-63.8 %, limit 8 %: chrome, node, Antigravity IDE). Records: `.ignore/review/reruns_2026-11-07/55_speed_quality_pareto_policy.log`, `rerun55_preflight.{json,md}`. |
| 4 (resume, timing only, 2026-11-08) | **BLOCKED**, no verdict written | Preflight passed at 1.9 % on try 3, then the flow exited 1 at the timing stage with no traceback and wrote nothing; `spp_build_timer` never started. It looks like an outside kill during the clean-up, unproved; not re-run. Details: the review file. New verdict: none; INCOMPLETE stays on disk. |
| 5 (resume, timing only, 2026-11-08, approved by the owner) | **FAIL 0/3** (exit 4) | Valid timing: load 1.8 % before, 0.4 % after. Policy / best single structure 1.00045 at each of the 3 budgets (worst scored cell; gate <= 0.985). Old FAIL 0/3 -> new FAIL 0/3; final. |

Before the timing, the trace-only policy / SAH proxy ratios were 0.8892-0.8899 (interleaved) and 0.9343-0.9346 (cap_holdout).

