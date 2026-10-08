# Audit: Perf Budget Tests Serial

> [!IMPORTANT]
> **Agent Action Directives**:
> - If verdict is GOOD and alignment is 100%: no action needed, implementation matches plan.
> - If verdict is GOOD with minor gaps: proceed, but file the noted gaps as follow-ups.
> - If verdict is MEDIUM or NEEDS WORK: do not mark the plan/todo item done; address "Needs Work" items first.
> - If verdict is BAD: stop, do not ship; re-plan before continuing — **this is the case here**.
> - If Verification Blocked: re-run audit once the blocker (build/tooling) is resolved before trusting this report.

- **Date:** 2026-10-08 00:15 (local)
- **Scope:** `CMakeLists.txt` (full diff against HEAD~ and the `orbit_rig`/`optimal_slice_evaluator` test-registration blocks), `tests/camera/test_orbit_rig.cpp`, `tests/spatial/test_optimal_slice_evaluator.cpp`
- **Target/Oracle:** `.ignore/implementation/plan_perf_budget_tests_serial.md`
- **Method:** Static. `git diff -- CMakeLists.txt` read in full; grepped `CMakeLists.txt` for `RUN_SERIAL`, `LABELS perf`, `PROCESSORS`, `set_tests_properties`; grepped both test files for the specific `CHECK(ms < …)` / `sweepMs` lines the plan names; `git diff --stat` on both test files.
- **Overall verdict:** BAD
- **Alignment score:** 0% (0 met, 0 partial, 3 missed of 3 — plus an unmet acceptance gate)

## Summary
None of the plan's required changes are present. `CMakeLists.txt`'s diff contains zero occurrences of `RUN_SERIAL`, `PROCESSORS`, or a `perf` test label anywhere in the file (the only `set_tests_properties` calls that exist are for unrelated `bench`/`smoke`/`lint` labels, pre-existing or added for other plans). The two target test files (`tests/camera/test_orbit_rig.cpp`, `tests/spatial/test_optimal_slice_evaluator.cpp`) show **no diff at all** (`git diff --stat` returns empty for both), and the exact budget assertions the plan names are still sitting at the same lines: `test_orbit_rig.cpp:467` (`CHECK(ms < 2000.0)`), `:483` (`CHECK(ms < 5.0)`), and `test_optimal_slice_evaluator.cpp:568` (`CHECK(sweepMs < 2.0)`). `orbit_rig` and `optimal_slice_evaluator` are each still registered as a single `add_test(...)` with no serial/label property (`CMakeLists.txt:373`, `:475`). This is consistent with `.ignore/todo/todo.md:2569` and `todo_benchmarking.md:77`, which both still show this item unchecked (`[ ]`) — i.e. the plan was never actually executed, only authored. No work product exists to audit beyond the plan document itself.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|---|---|---|---|---|---|
| R1 | Inventory every wall-clock assertion in `tests/` | plan §1.2.1 | MISSED | — | No inventory artifact found; the two named sites are unchanged, implying no inventory pass happened |
| R2 | Split each budget assertion into its own CTest with `LABELS perf` + `RUN_SERIAL TRUE` | plan §1.2.2 | MISSED | `CMakeLists.txt:373,475` — `add_test(NAME orbit_rig COMMAND nosp_tests)` / `add_test(NAME optimal_slice_evaluator COMMAND nosp_evaluator_tests)`, neither followed by a `set_tests_properties` call | grep for `RUN_SERIAL`/`LABELS perf`/`PROCESSORS` across the whole file: 0 hits |
| R3 | Best-of-5 timing helper | plan §1.2.2/Stage 2 Item 2 | MISSED | — | No such helper found in either test file; `test_orbit_rig.cpp` and `test_optimal_slice_evaluator.cpp` have zero diff from before this plan was opened |
| A1 | Default parallel suite load-independent (10/10 green `ctest -j 8`) | plan §6 Acceptance | NOT MET | — | Follows directly from R1-R3 being unaddressed; the exact flaky assertions (`:467/:483/:568`) are untouched |

## Findings
### Bugs
N/A — no code was changed, so there is nothing new to break; the original flakiness this plan was opened to fix is unresolved.

### Needs Work
- **`CMakeLists.txt:373`** — `orbit_rig` test has no `RUN_SERIAL`/`perf` label; still runs in the default parallel pool with its `CHECK(ms < 5.0)` budget at `tests/camera/test_orbit_rig.cpp:483`.
- **`CMakeLists.txt:475`** — `optimal_slice_evaluator` likewise unlabeled; `CHECK(sweepMs < 2.0)` at `tests/spatial/test_optimal_slice_evaluator.cpp:568` remains in the default parallel pool.
- **`tests/camera/test_orbit_rig.cpp:467`** — `CHECK(ms < 2000.0)` also still inline in the correctness test, not split out.
- No inventory, no best-of-5 helper, no measured budget data anywhere in the diff or in `.ignore/benchmark_results/`.

### Out of Scope / Misaligned
None — the plan's scope was narrow and nothing in it was touched, so there's no scope creep to flag.

### Good
N/A.

## Prioritized Action List
1. (High) Do the actual inventory grep (`CHECK(.*ms *<`, `sweepMs`, `budget`) across `tests/` and record every site — plan Stage 1 was never executed.
2. (High) Split `test_orbit_rig.cpp:467,483` and `test_optimal_slice_evaluator.cpp:568` into separate `_perf` executables/tests, add `LABELS perf` + `RUN_SERIAL TRUE` in `CMakeLists.txt`.
3. (High) Add the best-of-5 timing helper and re-measure 20 serial runs per budget before setting final thresholds, per the plan's own Golden Rule ("every budget value is backed by recorded measurements").
4. (Medium) Run the plan's own acceptance check (10× `ctest -j 8`, 0 failures) once the above lands.

## Assumptions & Limits
- No build was run (Static only, per task instructions) — this verdict rests entirely on the absence of any source/CMake change, which is unambiguous from the diff and grep results, not on execution.
- It is possible some other uncommitted/unsaved work-in-progress exists outside git's tracked diff (e.g. a stashed change); `git status` at the start of this session did not show any such staged/stashed state for these files.
