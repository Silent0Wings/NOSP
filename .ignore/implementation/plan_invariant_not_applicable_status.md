# Implementation Plan: Not-applicable invariants are reported as `n/a`, never counted as passes

**Feature Name:** `invariant-not-applicable-status`
**Plan Status:** 🟢 Completed — re-ticked 2026-10-15 (checked against `.ignore/todo/todo.md` on 2026-11-09: the entry is `[x]`; the full `ctest -j8` run was 153/153 and `example-pfa-counts-pinned-all` closed the open item). History: 🟡 In progress — reopened 2026-10-07 by `followup-backlog-tick-correction` (tick re-derived `[ ]`: all sub-tasks green on the final run — `invariant_panel` 1/1, `verify_*` 13/14, E02 n/a = 115 — but "all CTests are green" fails at finalization (114/118 on the concurrently-edited tree) and HTP `I` remains open via `example-pfa-counts-pinned-all` — see the todo.md Result)
**Opened:** 2026-10-07. This is the open remainder of audit `audits/audit_20261006-182259_Example_Categories_StepPlayer_Pipeline_Examples.md` **B2**: "mark non-applicable invariants `n/a`".

**Target Files:**
- `include/nosp/render/example/InvariantPanel.hpp`, `src/render/example/InvariantPanel.cpp`: the tri-state result, counters and the panel row.
- `src/render/example/StepPlayer.cpp`: auto-pause only on `Fail`.
- `src/render/example/ExampleShell.cpp`: the `--verify` table and summary, the vacuity rule, and snapshot JSON.
- The models that return vacuous passes (inventory in §1.1): `src/render/example/models/FibonacciOrbitModel.cpp`, `CameraRaysModel.cpp`, `InferenceRebuildModel.cpp`, `TrainingReplayModel.cpp`, plus any found by the Stage 2 inventory.
- `tests/render/test_invariant_panel.cpp`, `tests/render/examples/test_*_model.cpp`: pin the n/a counts.
- `.ignore/benchmark_results/example_snapshots/**`: regenerated, because the JSON schema gains a field.

**Architectural References:**
- `.ignore/architectural_solution.md` §4 (module boundaries).
- `plan_example_step_player_framework.md` §2.1: "a green screen and a green `--verify` cannot disagree". This plan adds that neither may claim a check that did not run.

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07 from source and `--verify-all-levels` output)
`CheckResult` is binary (`ok` true/false, `InvariantPanel.hpp`). A check that does not apply at the current level or step has to return `Pass`, so it is counted in "N checks, 0 red" and drawn green `[ok]`.

Measured example: E02 `verify_nosp_ex_fibonacci_orbit` reports `179 steps, 1074 checks, 0 red, 3 levels`. The invariant "tour visits the final poses in order" returns `Pass("n/a at level ...")` on every step that is not on the tour level (`FibonacciOrbitModel.cpp:520-528`). That is 179 − 64 = **115** passes for a check that never ran.

Vacuous-pass sites found by a regex scan on 2026-10-07. This is a lower bound: the scan matched only detail strings starting with n/a / not / no / skip / before / nothing / unavailable.

| Model | Line | Detail returned as Pass |
|---|---|---|
| FibonacciOrbitModel (E02) | 423 | "no pose shown yet (before step 0)" |
| FibonacciOrbitModel (E02) | 524 | "n/a at level '…'" |
| CameraRaysModel (E03) | 548 | "no ray revealed yet" |
| InferenceRebuildModel (E10) | 677, 709 | "no cost measurement yet (no rebuild)" |
| InferenceRebuildModel (E10) | 724 | "not in the revisit phase" |
| TrainingReplayModel (E09) | 972 | "no per-epoch series in this run: …" |
| TrainingReplayModel (E09) | 1045 | "no held-out predictions for this run: …" |
| TrainingReplayModel (E09) | 1131 | "no per-epoch series to run to the end" |

**Why it matters:**
- A `--verify` "0 red" over N checks overstates coverage.
- An invariant that is n/a on **every** step of every level, for example the E09 checks on a run without per-epoch series, verifies nothing and still shows green. That is the anti-gaming hole the HTP `G` category forbids.

### 1.2 Scope
1. A tri-state result: `Pass`, `Fail`, `NotApplicable(reason)`.
2. `--verify` counts and prints `n/a` separately and adds a **vacuity rule**: under `--verify-all-levels`, every registered invariant must be applicable (Pass or Fail) on at least one step, or verify fails naming it.
3. The panel draws n/a rows grey `[n/a]`, and only `Fail` auto-pauses.
4. Migrate every vacuous pass in every model to `NotApplicable`. Make a full inventory first, rather than relying on the regex.
5. Snapshot JSON gains `"status": "pass"|"fail"|"n/a"`, and `"ok"` is kept for compatibility, false for n/a.

### 1.3 Non-Goals
- Changing what any invariant checks when it does apply.
- The HUD layout (`example-hud-overlay-layout`).

## 2. Architectural Principles & Golden Rules
1. **A check that did not run is never a pass.** Counters, colours, JSON and exit codes all treat n/a as distinct.
2. **No vacuous registrations:** an invariant that cannot apply anywhere in a full verify is a defect, not a green.
3. **Zero allocation:** the status is a `std::uint8_t` enum in the fixed `InvariantResult`, and n/a reasons use the existing fixed `details_` storage.
4. **Determinism:** n/a decisions depend only on (level, step, model state), so the counts are identical across runs.

## 3. Already-Implemented / Baseline State
- `InvariantRegistry` has fixed capacity (32 invariants, 160-char details). `AllPass`, `FailureCount` and `FirstFailure` read `results_[i].ok` (`InvariantPanel.cpp:64-91`).
- The panel draws `[ok]` / `[RED]` (`InvariantPanel.cpp:132-138`), with the header "invariants (N, M red)".
- `--verify` prints per-invariant `ok`/`RED` (`ExampleShell.cpp:354-362`), then "VERIFY OK (N steps, M checks, 0 red, K level(s))".
- Snapshot JSON writes `"ok": true|false` per invariant (`ExampleShell.cpp:136-146`).
- `tests/render/test_invariant_panel.cpp`: 56 checks, including the injected red invariant, which must still exit 1.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
**Stage 1, Item 1:** `InvariantPanel.hpp`
```cpp
enum class CheckStatus : std::uint8_t { Pass, Fail, NotApplicable };
struct CheckResult {
    CheckStatus status = CheckStatus::Fail;
    std::string detail;
    [[nodiscard]] bool ok() const noexcept { return status == CheckStatus::Pass; }   // kept for callers
    [[nodiscard]] static CheckResult Pass(std::string detail = {});
    [[nodiscard]] static CheckResult Fail(std::string detail);
    [[nodiscard]] static CheckResult NotApplicable(std::string reason);               // reason is required, non-empty
};
struct InvariantResult { std::string_view name, detail; CheckStatus status = CheckStatus::Fail; std::size_t step = 0;
                         [[nodiscard]] bool ok() const noexcept { return status == CheckStatus::Pass; } };
```
The `ok` member becomes the method `ok()`, and every call site is migrated: the build fails on any missed site, which is intended.

**Stage 1, Item 2:** registry counters `PassCount()`, `FailureCount()`, `NotApplicableCount()`. `AllPass()` becomes "no Fail" (n/a is not a failure). `NotApplicable("")` is turned into a Fail with detail "n/a without a reason", so a reason cannot be skipped.

**Stage 1, Item 3:** per-invariant applicability counters for the vacuity rule: `std::array<std::uint32_t, kMaxInvariants> applicableSteps_` in the shell's verify loop, not in the registry, so the panel path stays unchanged.

### Stage 2: Core Algorithm & Implementation
**Stage 2, Item 1: Full inventory.** Read every `reg.Add` lambda in `src/render/example/models/*.cpp` and `FrameworkSelftestExample.cpp`. Classify each `Pass` return as **genuine** (the property was evaluated and holds) or **vacuous** (a guard that skips evaluation). Record the table, with model, line, invariant and classification, in the plan's Evidence section before changing any code. The regex table in §1.1 is the starting point, not the full list.

**Stage 2, Item 2: Migrate the vacuous returns** to `CheckResult::NotApplicable(reason)`, keeping the existing reason text.

**Stage 2, Item 3: `--verify` output.**
- Per row: `ok` / `RED` / `n/a`.
- Summary: `VERIFY OK (N steps, M checks: P pass, 0 red, A n/a, K level(s))`.
- The vacuity rule applies under `--verify-all-levels`: an invariant with `applicableSteps == 0` produces `FAIL invariant '<name>' never applicable in <N> steps over <K> levels` and exit 1.
- Single-level `--verify` prints `WARN invariant '<name>' not applicable at level <L>` and does not fail, because a single level legitimately excludes some checks.

**Stage 2, Item 4: StepPlayer.** Auto-pause and `Failure()` trigger on `Fail` only (unchanged semantics, now explicit).

**Stage 2, Item 5: Panel.** `[n/a]` grey row with the reason; header "invariants (N: P ok, M red, A n/a)".

**Stage 2, Item 6: Snapshot JSON.** Add `"status"` beside `"ok"`, then regenerate `.ignore/benchmark_results/example_snapshots/` with the commands in its README.

### Stage 3: Verification, Parity & Benchmarking
**Stage 3, Item 1: `test_invariant_panel.cpp`.**
- A registry with one Pass, one Fail and one n/a has counts 1/1/1, `AllPass()==false`, `FirstFailure()` is the Fail, and the n/a does not auto-pause.
- An empty-reason n/a becomes a Fail.
- The injected red invariant still exits 1, naming level and step.

**Stage 3, Item 2: Vacuity rule.** The self-test example gets a test-only invariant that always returns n/a:
- `--verify-all-levels` exits 1 with "never applicable";
- `--verify --step-level 0` exits 0 with a WARN line.

**Stage 3, Item 3: Pinned per-example counts.** For every example, record P / F / A from `--verify-all-levels` in the model test (measured once, then asserted exactly). E02's A on the tour invariant must be **115**, derived as 179 − 64. If the measured value differs, investigate the step accounting before pinning anything.

**Stage 3, Item 4: Regression.** All 14 `verify_*` pass. Where the vacuity rule trips an example, for example an E09 invariant on the fixture run, that is a real finding: give the fixture what the invariant needs, or remove the invariant with a justification recorded in the entry. Do not silence the rule.

**Stage 3, Item 5: Allocation.** The existing `example_noalloc` guard covers 300 frames with n/a results present: 0 allocations.

## 5. HTP Test Matrix
| Cat | Test | Exact assertion |
|---|---|---|
| U | `invariant_panel` tri-state | counts 1/1/1, `AllPass` false, n/a does not pause, empty reason becomes Fail |
| G | vacuity rule | an always-n/a invariant fails `--verify-all-levels` (exit 1) and warns at a single level |
| G | inventory | 0 vacuous `Pass` returns left; every classification is recorded |
| I | `verify_*` | 14/14 green, and the summary line shows P/F/A |
| U | E02 count | tour invariant n/a count == 115 (179 − 64) |
| D | snapshot JSON | byte-identical across two runs after regeneration |
| N | `example_noalloc` | 0 allocations over 300 frames |
| E | `example_snapshots/` regenerated, plus the per-example P/F/A table in the entry Result |

## 6. Risks
1. **Renaming `ok` to `ok()` touches every model.** This is intended, since the compiler finds every site. It is a mechanical edit.
2. **The vacuity rule may fail existing examples.** Treat each as a finding (§3.4) and record it.
3. **Snapshot consumers:** `test_manifest_determinism` and the snapshot README read the JSON. `"ok"` is kept, so existing readers still work.

## 7. Verification Commands
```bash
export PATH="/c/msys64/ucrt64/bin:$PATH"
cmake --build build                                         # exit 0
ctest --test-dir build -C Release -j 8                      # all pass
ctest --test-dir build -C Release -L verify -V | grep -E "VERIFY (OK|FAILED)"   # every line shows P/F/A
build/examples/camera_rig/nosp_ex_fibonacci_orbit.exe --verify-all-levels | grep -c " n/a "
```

## 8. Definite Acceptance Criteria
- No invariant result is counted as a pass unless its property was evaluated.
- `--verify-all-levels` fails on an invariant that never applies.
- E02 reports 115 n/a for the tour invariant, and every example's P/F/A counts are pinned in its test.
- All CTests are green, snapshots are regenerated, and the build has 0 new warnings.
