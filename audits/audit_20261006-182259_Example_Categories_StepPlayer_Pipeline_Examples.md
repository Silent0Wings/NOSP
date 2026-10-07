# Audit: Example Categories, Step-Player Framework, Pipeline-Stage Examples (E01–E12)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-06 18:22:59 (audit started 18:16:53, local clock); **continued 2026-10-07 00:36:56**: every example `--verify`, snapshot determinism, patched scratch build of E08, launcher/dashboard security read
- **Scope:** the working tree at HEAD `6fc4818` plus uncommitted changes:
  - code: `CMakeLists.txt`, `cmake/NospExamples.cmake`, `cmake/examples/*.cmake`, `include/nosp/render/example/**`, `src/render/example/**`, `src/examples/**`, `tests/render/**` (new), `tests/lint/test_examples_manifest.py`, `scripts/dashboard.html`, `scripts/dashboard_server.ps1`;
  - records: the `.ignore/todo/*.md` diffs;
  - by-products: `.ignore/agent_patches/**`, `.dsh/sessions/**`, `src/render/MeshViewerDemo.cpp`.
  - In total ~23.5k lines of new code across ~80 files.
- **Target/Oracle:**
  1. `.ignore/implementation/plan_examples_category_folders.md` (P1);
  2. `plan_example_step_player_framework.md` (P2);
  3. `plan_pipeline_stage_examples.md` (P3);
  4. the matching `todo.md` section "I. Examples…" and its HTP rows;
  5. the user's dispatch directive (`20261006_170021_4r5ywk.txt`): run sub-agents on Xiaomi/DeepSeek providers at effort ≥ 3, then launch an independent audit sub-agent that grades the work.
- **Method:**
  - full CMake configure + `cmake --build build` (+ `-k 0` to build every remaining target);
  - full `ctest -j 8` (103 tests);
  - live exercise of `dashboard_server.ps1` (`/manifest`, `/launch` unknown, `/launch?dryRun=1`);
  - CLI runs of `nosp_ex_fibonacci_orbit` (`--verify`, `--step-level`, bad `--delay-ms`, missing `--mesh`, `--snapshot-dir`);
  - targeted static reads of every model's real-code-path calls, the `unavailable` handling, the traversal mirror, the launcher, and the agent logs/configs (secrets scan).
- **Overall verdict:** **NEEDS WORK**
- **Alignment score:** **70 %** (18 met, 6 partial, 6 missed of 30): (18 + 0.5 × 6) / 30 = 70.0 %. *(Was 72 % before the continuation: R22 moved from met to partial after B4.)*

## Remediation Status (2026-10-07)
Fixes applied after this audit. Every row was re-verified on the final tree: `cmake --build build` exit 0, then `ctest -j 8` → **108/108 pass** (14 `verify_*` tests at `--verify-all-levels`, all 0 red). The verdict above is the original verdict of the audited work and is left as it was.

| ID | Outcome | What was done / evidence |
|---|---|---|
| B1 | Fixed | Shared `include/nosp/render/example/FileUtil.hpp` (`ReadTextFile`); E08 and its test compile. |
| B3 | Fixed | `StripCarriageReturns` before the byte compare; `verify_nosp_ex_headroom_audit` 5,006 steps / 30,036 checks, 0 red. |
| B4 | Fixed | `ChainStatus{MatchRecorded, Unbound, Mismatch}`, `MATCH_LIVE` removed, only `MatchRecorded` is green. The CTest fixture `e09_bound_run_fixture` (`tools/training/make_bound_run_fixture.py`) produces a bound run that E09 verifies; an unbound run is red (unit test + `training_replay_model_bound`). |
| B5 | Fixed | `/launch`: POST only (405), `X-NOSP-Launch: 1` (403), same-origin check (403), integer-pair `args` allowlist (400), no CORS header. Exercised live by `dashboard_launcher`. |
| B2 | Partly fixed | `--verify` honours `--step-level`; `--verify-all-levels` walks every level and names the level in each FAIL line. **Open:** n/a invariants are still counted as ok (E02: 115 rows). |
| W1 | Fixed | `tests/lint/test_dashboard_launcher.py` (CTest `dashboard_launcher`, 15 assertions). |
| W2 | Fixed | `examples_manifest_deterministic`: two configures → identical 24,838-byte manifest. |
| W3 | Fixed | `examples_real_code_path` lint (54 sources, empty owner-annotated allowlist); a seeded violation is caught. |
| W4 | Partly fixed | The eight synthetic-fallback loaders were replaced by `nosp::render::LoadDemoBunnyNormalized()` (−635 lines). With no asset, 7 demos exit 2 and `nosp_slice_demo` exits 1, each with a message. **Open:** `DrawPlaneQuad` / `HandleMouseOrbit` / `BuildModelFromTriangles` are still duplicated (the signatures differ from `SceneDraw`). |
| W5 | Fixed | `.ignore/benchmark_results/example_snapshots/` (35 PNG + JSON, command in its README), regenerated after a HUD layout fix that uncovered the 3D scene. |
| W6 | Fixed | Dated Result blocks in the 3 section-I entries; `bunny-loader-duplication-in-demos` ticked with evidence. Section-I boxes stay unticked (their open items are listed). |
| W7 | Fixed | Flat `build/examples/onnxruntime.dll` deleted, and the copy loop no longer targets the flat root. |
| M1 | Fixed | E11/E12 title, summary and narration say STAND-IN (per-triangle AABBs, instances unavailable: `test-scene-generator`); invariant "placed instances reported unavailable" added. |
| M2 | Skipped | `MeshViewerDemo` kept (user decision). |
| M3 | Fixed (git step left to user) | `.dsh/sessions/` deleted and added to `.gitignore`. The 4 tracked files show as `D`; committing that deletion is the user's step, since no mutating git command was run. Other `.dsh/` content was not audited and was left in place. |
| M4 | Fixed | Deleted `logs/agent_ex_04_06.log`, `logs/agent_ex_07_09.log`, `logs/probe_deepseek.log`, `deepseek_probe.txt`, `peek_session.cjs` and `session_summary.cjs`. Kept: `dispatch.ps1`, `*.yml`, `tasks/`, the other logs. |

Side changes made while fixing: `tests/render/test_invariant_panel.cpp` now expects the new `at level 0 step 13` FAIL wording.

## Summary
- **What works:** the category/manifest/dashboard layer is solid and verified live, and the step-player framework works (delay, step, back, levels, invariants, `--verify`, exit codes, snapshots) with thorough unit tests. 11 of the 12 pipeline examples build, smoke-test and `--verify` green, and they call the real pipeline code (orbit rig, evaluator, collector, builder, audit, controller) and honestly label unavailable features.
- **What is broken:** the repository build is broken, and the continuation found more below it (see the next bullet). `HeadroomAuditModel.cpp:100` calls `ReadTextFile`, which does not exist in that translation unit, so `cmake --build build` stops with an error, E08 and its test never compiled, and the manifest lint fails.
- **Plan items left out:** the snapshot set, migrating the 16 old demos onto the shared helpers (12 still duplicate them; 8 still carry the synthetic-fallback loader), a repo-wide real-code-path lint, the launcher test, and the manifest determinism test (skipped by default).
- **Found in the continuation:**
  - **B3:** E08 is broken beyond the compile error. A patched scratch build compiles cleanly but fails its own checks (unit test 8 failures; `--verify` 10,000 red), because it byte-compares `\n` text with CRLF CSVs.
  - **B4:** E09 reports an **unbound** training run as fingerprint-green through a new `MATCH_LIVE` status. That contradicts the project's fingerprint chain, and the default `verify_nosp_ex_training_replay` checks a single step with no data.
  - **B5:** the launcher sends `Access-Control-Allow-Origin: *` on a side-effecting GET with argument passthrough.
- **Process:** no todo result records were written, and the independent grading audit the directive asked for was not produced.
- **Repo hygiene:** the agent harness's raw tool-output cache (`.dsh/`, 140 files, 1.6 MB) is not gitignored, and 4 files were already committed.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | 7 category folders, no exe in flat root | P1 §1.2 (explicit) | GOOD | `build/examples/` listing; lint `no_exe_in_flat_root` PASS | Flat root still holds a stale `onnxruntime.dll` (W7) |
| R2 | Single helper `nosp_add_example`, no demo outside it | P1 §1.2.1, HTP G | GOOD | `cmake/NospExamples.cmake`; lint `no_demo_without_helper` PASS | Verified |
| R3 | 16 demos migrated; headroom_evaluator → T&E recorded | P1 §1.2.2 | GOOD | manifest row `nosp_headroom_evaluator_demo … moved_from=Benchmark` | Verified |
| R4 | Generated `examples_manifest.json` (schema v1) | P1 Stage 1 | GOOD | configure log "examples manifest … (30 examples)"; lint row-key checks PASS | Verified |
| R5 | ORT DLL in every category folder | P1 §1.2.4 | GOOD | lint `onnxruntime_beside_examples` PASS | Verified |
| R6 | Dashboard cards/filters/counts from manifest | P1 §1.2.5 | GOOD | lint `dashboard_*` PASS; `GET /` 200 | Rendering not visually inspected |
| R7 | Launcher via manifest, unknown → 404, cwd = repo root | P1 §1.2.5 | GOOD | `scripts/dashboard_server.ps1:190-243`; live: unknown → 404, dryRun cwd = repo root | Verified live; binds 127.0.0.1/localhost only (`:272`) |
| R8 | Relocation README | P1 §1.2.6 | GOOD | lint `readme_*` PASS | Verified |
| R9 | P1 tests: lint green, launch test, determinism | P1 Stage 3 | PARTIAL | lint FAILS (B1 knock-on); no launch test in `tests/`; `manifest_deterministic` SKIP by default | W1, W2 |
| R10 | `IStepModel` contract | P2 Stage 1.1 | GOOD | `include/nosp/render/example/StepModel.hpp` | Static |
| R11 | StepPlayer delay/pause/step/back/levels | P2 §1.2.1 | GOOD | `tests/render/test_step_player.cpp:192-230` (cases 50/500/2000 ms); CTest `step_player` PASS | Verified |
| R12 | Narration with real values | P2 §1.2.2 | GOOD | E02 `--verify` prints live values (e.g. "relaxed 24.485635 deg >= raw 22.780981 deg") | Verified |
| R13 | Invariants; red auto-pauses; `--verify` exit 1 | P2 §1.2.3 | GOOD | CTest `invariant_panel` PASS | Verified |
| R14 | Pipeline strip | P2 §1.2.4 | GOOD | `src/render/example/PipelineStrip.cpp` | Static (not viewed in a window) |
| R15 | ExampleShell CLI (`--smoke/--verify/--delay-ms/--step-level/--snapshot-dir/--mesh`, exit codes) | P2 §1.2.5 | PARTIAL | bad delay → 3, missing mesh → 2, snapshot PNG+JSON written (Verified); `--verify --step-level 2` silently runs level 0 | B2 |
| R16 | SceneDraw hoisted helpers | P2 §1.2.6 | GOOD | `src/render/example/SceneDraw*.cpp`; CTest `scene_draw_math` PASS | Verified |
| R17 | Self-test example + no-alloc guard | P2 Stage 3 | GOOD | `FrameworkSelftestExample.cpp`; CTest `example_noalloc` PASS | Verified |
| R18 | E01–E03 (mesh, Fibonacci orbit + relaxation + tour, rays) | P3 Stage 2.1 | GOOD | E02 `--verify` 64 steps / 384 checks; models call `OrbitRig::Generate`, `ParseObjMesh`, `GenerateRayGrid`, `TraceRaySet` | Verified |
| R19 | E04–E05 (candidate sweep, forced build + traversal) | P3 Stage 2.2 | GOOD | `CandidateSweepModel.cpp` uses `EvaluateViewpointWithCachedRays`; test `e04_cost_equals_dataset` (`test_candidate_sweep_model.cpp:4,100`); E05 near-first order `ForcedBuildTraverseModel.cpp:437-444`, checked against `TraverseRay<true>` | Verified (tests PASS) |
| R20 | E06 collection loop (live == collector) | P3 Stage 2.3 | GOOD | `test_collection_loop_model.cpp:3-4` memcmp vs `BatchDataCollector::Collect`; PASS | Verified |
| R21 | E08 headroom audit example (== audit CSV) | P3 Stage 2.3 | BAD | `src/render/example/models/HeadroomAuditModel.cpp:100` does not compile; patched scratch build fails its own invariants (`:231-248` vs CRLF CSV) | B1, B3 |
| R22 | E09 training replay + unbound → red | P3 Stage 2.4 | PARTIAL | `test_training_replay_model.cpp:6-8` PASS on its fixture, but the default run `model1_soft_ce_20261006-090712` (listed in `UNBOUND_RUNS.md`) shows `e09_fingerprint_chain ok … MATCH_LIVE` (`TrainingReplayModel.cpp:689-694`, `:1084-1087`) | B4 (Verified) |
| R23 | E07/E10/E11/E12 with honest "unavailable", never substituted | P3 §2.5, HTP G | PARTIAL | E07/E10 honest (`SplitGalleryModel.cpp:14,400`; `InferenceRebuildModel.cpp:20-41,514`); E11/E12 replace the absent placed instances with one AABB per bunny triangle (disclosed in `agent_ex_10_12.log`) | M1 |
| R24 | `smoke_*` + `verify_*` for all 12 | P3 Stage 3.2 | PARTIAL | 11/12 pass; `smoke/verify_nosp_ex_headroom_audit` Not Run | B1 |
| R25 | Repo-wide `real_code_path_lint` | P3 HTP G | MISSED | only `tests/render/examples/test_split_gallery_model.cpp` mentions it; no scan over all examples | W3 |
| R26 | Migrate existing demos to SceneDraw / remove private loaders | P3 Stage 2.6 | MISSED | 12 `src/*/*Demo.cpp` still define `DrawPlaneQuad`/`HandleMouseOrbit`/`BuildModelFromTriangles`; 8 still define `LoadBunnyOrSyntheticScene` | W4 |
| R27 | Snapshot set `.ignore/benchmark_results/example_snapshots/` | P3 Stage 3.4 | MISSED | directory does not exist | W5 |
| R28 | Backlog records updated with results/evidence | inferred (HTP "E" rows; prior-session convention) | MISSED | the 3 entries in `.ignore/todo/todo.md` section I are unchanged (no result, no evidence) | W6 |
| R29 | Sub-agents on Xiaomi/DeepSeek, effort ≥ 3 | directive (explicit) | PARTIAL | `.ignore/agent_patches/{xiaomi_flash,xiaomi_pro,deepseek_flash}.yml`, `dispatch.ps1`; `logs/agent_ex_04_06.log` and `agent_ex_07_09.log` (3.3 KB each) contain only parser timing lines and no completion report | *Suspected*: those two workers died; who wrote E04–E09 is unattributable |
| R30 | Independent audit sub-agent that grades the work | directive (explicit) | MISSED | no matching file in `audits/`; no grade in any log | This report fills that gap |

## Findings

### Bugs
#### B1 [Critical] E08 does not compile; the whole-repo build fails — `src/render/example/models/HeadroomAuditModel.cpp:100` — Verified
- **What:** `ParseReferenceCsv` calls `ReadTextFile(path, text)`, but no `ReadTextFile` is declared in this translation unit. The only definition is file-local in `src/render/example/models/TrainingReplayModel.cpp:56` (unnamed namespace).
- **Trigger/Impact:**
  - `cmake --build build` → `error: 'ReadTextFile' was not declared in this scope` → `ninja: build stopped`;
  - targets `nosp_ex_headroom_audit` and `nosp_headroom_audit_model_tests` are never built;
  - CTest: `smoke_nosp_ex_headroom_audit`, `verify_nosp_ex_headroom_audit`, `headroom_audit_model` Not Run, and `examples_manifest_lint` FAILS on the missing exe;
  - every developer running the documented build command gets a failure.
- **Fix:** add the helper to `HeadroomAuditModel.cpp`'s unnamed namespace before line 93. Better, hoist one `ReadTextFile` into a shared header (e.g. `include/nosp/render/example/FileUtil.hpp`) and use it from both models plus `MeshAssetModel.cpp:41` (`ReadFileBytes`):
  ```cpp
  bool ReadTextFile(const std::string& path, std::string& out) {
      std::ifstream in(path, std::ios::binary);
      if (!in) return false;
      std::ostringstream ss; ss << in.rdbuf(); out = ss.str();
      return true;
  }
  ```
  Then re-run the full build and CTest. All 4 failing/not-run tests must pass, including `e08_matches_audit_csv`.

#### B2 [Low] `--verify` ignores `--step-level` — `src/render/example/ExampleShell.cpp:311-318` — Verified
- **What:** `nosp_ex_fibonacci_orbit --verify --step-level 2` prints the level-0 table ("tour visits the final poses in order … n/a at level 'per-pose'"); the level flag is accepted and silently dropped.
- **Trigger/Impact:** the camera tour (level 2) and relaxation animation (level 1) are never invariant-checked headless through the shell. They are covered only by `test_fibonacci_orbit_model.cpp:233-239`. A user passing the flag believes they verified level 2.
- **Fix:** either honour `--step-level` in verify mode (iterate `StepCount(level)`), or reject the combination with exit 3. Preferably add `--verify-all-levels` and make `verify_*` CTests use it. Also report invariants that do not apply at a level as `n/a`, not `ok`.

#### B3 [High] E08's CSV check compares LF text with CRLF files, so it fails on every step once it compiles — `src/render/example/models/HeadroomAuditModel.cpp:231-248` (+ the byte-identity invariants at `:743-789`) — Verified (scratch build)
- **What:**
  - `FormatToolCsv` builds the expected `nosp_headroom_audit` CSV with `\n` line ends;
  - the tool writes through a text-mode `std::ofstream` on Windows, so the files on disk end lines with `\r\n` (`cat -A .ignore/benchmark_results/headroom_audit_bunny.csv` shows `^M$`; the same holds for every `radius_sweep/shell_*x_audit.csv`);
  - so the byte comparison can never succeed on Windows.
- **How it was verified, without modifying the repo:** I compiled `HeadroomAuditModel.cpp` with only the missing `ReadTextFile` added (scratch copy, the build's own compile flags, linked against the build's objects). Results:
  - both targets compile with **0 warnings**;
  - `--smoke` → `SMOKE OK`;
  - `nosp_headroom_audit_model_tests` → **rc 1, 54 checks, 8 failures**;
  - `--verify` → **rc 1, "VERIFY FAILED: 10000 red invariant(s) in 30000 checks over 5000 steps"**.
  The model's own diagnostic prints "all 4 rows equal the CSV exactly at that printed precision: yes" and "6 distance shells … all equal at the printed precision: yes", so the numbers are right and only the byte check is wrong.
- **Impact:** fixing B1 alone leaves `verify_nosp_ex_headroom_audit` and `headroom_audit_model` red. It also shows the model was never executed by its author.
- **Fix:** normalise line endings before comparing (strip `\r` from the file text, or read the CSV in text mode). Better, make the comparison semantic: parse both into rows and compare each printed field as a string. Then re-run the scratch steps: expect model tests rc 0 and `VERIFY OK`.

#### B4 [High] E09 shows an unbound training run as fingerprint-green (`MATCH_LIVE`), contradicting the dataset-fingerprint chain — `src/render/example/models/TrainingReplayModel.cpp:689-694`, invariant `:1084-1087` — Verified
- **What:** when a run's `manifest.json` records **no** dataset hash, the model hashes whatever file currently exists under the dataset's name and reports `ChainStatus::MatchLive`, which the `e09_fingerprint_chain` invariant accepts as a pass.
- **Trigger/Impact:**
  - the default `--verify` loads `model1_soft_ce_20261006-090712` and prints `e09_fingerprint_chain ok MATCH_LIVE: chain bound live … the manifest records no dataset hash`;
  - the same run is refused by `export_predictions.py` (exit 4) and listed in `.ignore/training_runs/UNBOUND_RUNS.md`, so two tools disagree about the same run;
  - a hash computed today cannot prove which bytes the run trained on. That is exactly the failure that let the M2 checkpoint trained on the v1 dataset be graded on v2;
  - the plan's rule is "an unbound run turns red"; the unit test passes only on a constructed fixture;
  - the default `verify_nosp_ex_training_replay` is effectively vacuous: **1 step, 6 checks**, both data panels "unavailable" yet passing.
- **Fix:**
  1. Map "manifest records no dataset hash" to `Unbound` (red), and delete `MatchLive`, or keep it only as an explanatory note under a red status.
  2. Make the ONNX "no `nosp.dataset_sha256` stamp" state red as well.
  3. Point the CTest at a **bound** run, e.g. one produced by `test_fingerprint_chain.py::test_full_chain_on_real_datagen`, or ship a small bound fixture, so `verify_nosp_ex_training_replay` walks real epochs.
  4. Add a test that the default unbound run is red.

#### B5 [Medium] Launcher allows cross-origin, side-effecting GETs with argument passthrough — `scripts/dashboard_server.ps1:310-318` (CORS), `:216-221` (`args`), `:242-246` (`Start-Process`) — Static
- **What:**
  - `/launch` is a GET with side effects;
  - every response carries `Access-Control-Allow-Origin: *`;
  - there is no Origin or token check;
  - the free-form `args` query string is split and handed to `Start-Process`.
- **Trigger/Impact:** while the dashboard server runs, any web page in the user's browser can request `http://127.0.0.1:8123/launch?app=<any manifest target>&args=...` and read the reply. For example, `args=--snapshot-dir C:\any\path` makes an example write PNG/JSON files there, and `dryRun=1` replies disclose local absolute paths. The scope is limited: localhost bind (`:272`) and manifest targets only.
- **Fix:** drop the wildcard CORS header (the dashboard is same-origin); reject requests whose `Origin` is not `http://127.0.0.1:<port>` / `http://localhost:<port>`; require POST for `/launch`; restrict `args` to an allowlist (`--smoke N`, `--delay-ms N`, `--step-level N`, `--seed N`) or drop the passthrough.

### Needs Work
#### W1 [Medium] No launcher test — `tests/` (absent)
- **Gap:** P1 Stage 3 Item 3 and HTP N `unknown_launch_404` require an automated launch test; none exists. The behaviour is correct (verified live in this audit) but unguarded.
- **Work required:**
  1. Add a pytest that starts `dashboard_server.ps1 -Port <free> -NoBrowser`, asserts `/manifest` 200, `/launch?app=does_not_exist` 404 naming the manifest, and that `/launch?app=nosp_example_framework_selftest&args=--smoke%205&dryRun=1` returns `working_directory` = the repo root and an existing path.
  2. Register it in CTest (label `lint`).

#### W2 [Low] Manifest determinism check skipped by default — `tests/lint/test_examples_manifest.py`
- **Gap:** HTP D `manifest_deterministic` reports SKIP unless invoked with snapshot flags, so CTest never checks it.
- **Work required:** in the CTest wrapper, configure into a scratch build dir twice (or re-run `nosp_write_examples_manifest` via `cmake -P`) and byte-compare.

#### W3 [Medium] No repo-wide real-code-path lint — `tests/` (absent)
- **Gap:** P3 HTP G requires a static scan that no example re-implements the scorer/builder/collector or parses OBJ privately. Only the split-gallery test touches this. E05 legitimately mirrors traversal (`ForcedBuildTraverseModel.cpp:8-12`, checked against `TraverseRay<true>`), so the lint needs an explicit allowlist rather than a blanket ban.
- **Work required:** add `tests/lint/test_examples_real_code_path.py` scanning `src/render/example/**` and `src/examples/**` for `sscanf(` OBJ parsing, re-defined `TraceRay`/`BuildWithSplit`-like functions and `GenerateSyntheticScene`, with an owner-annotated allowlist for the E05 mirror.

#### W4 [Medium] Existing demos not migrated — `src/*/*Demo.cpp`
- **Gap:** P3 Stage 2 Item 6 (`migrate-existing-demos-to-scenedraw`): 12 demos still define their own `DrawPlaneQuad`/`HandleMouseOrbit`/`BuildModelFromTriangles`, and 8 still carry `LoadBunnyOrSyntheticScene` with a silent synthetic fallback. That fallback contradicts the framework's "no synthetic fallback" rule that the same examples catalogue now advertises.
- **Work required:** replace those helpers with `SceneDraw` and `MeshAsset::LoadBunnyMesh()`; delete the private loaders; keep the `smoke_*` CTests green. This overlaps `bunny-loader-duplication-in-demos`, so close both together.

#### W5 [Low] Snapshot evidence set missing — `.ignore/benchmark_results/example_snapshots/` (absent)
- **Gap:** P3 Stage 3 Item 4 (HTP E). The mechanism works (verified: `e02_fibonacci_orbit_step3.png/.json`) but the evidence set was not produced.
- **Work required:** run each example with `--snapshot-dir` for 3 steps and commit the PNG + JSON set with the command used.

#### W6 [Medium] Backlog not updated — `.ignore/todo/todo.md` (section I)
- **Gap:** the three entries carry no result notes, no evidence, and no statement of what is still open (B1, W1–W5), so the backlog does not reflect the tree.
- **Work required:** add a dated **Result** block per entry (implemented items, verified test counts, open items), and keep the boxes unticked until B1 and the HTP rows close (the section's own rule).

#### W7 [Low] Stale flat `build/examples/onnxruntime.dll`
- **Gap:** P1 Done-when says the root holds only the 7 folders + manifest + README. The leftover DLL comes from the pre-reorganization configure loop.
- **Work required:** delete it, and have the manifest writer or lint flag any non-manifest file in the root.

### Out of Scope / Misaligned
#### M1 E11/E12 substitute triangle AABBs for bunny instances — `src/render/example/models/InstanceCullingModel.cpp:409-414`, `CompareBackendsModel.cpp:227-248`
- **Why misaligned:** P3 §1.2 (E11 "frustum culling of bunny instances") and HTP G `unavailable_not_substituted`: with `test-scene-generator` absent, the instance part should be "unavailable", not replaced. The worker disclosed the stand-in (one AABB per mesh triangle, `placed_instance_count == 0`), so it is not hidden, but the examples still present triangle-AABB culling as the instance-culling stage.
- **Action:** **MUTATE**. Rename the shown workload to "per-triangle AABB culling (instances unavailable: test-scene-generator)" in the title, narration and manifest summary, and add an invariant asserting `placed_instance_count == 0` is reported as *unavailable*, not as a pass of the instance stage. Swap in real instances when `test-scene-generator` lands.

#### M2 `src/render/MeshViewerDemo.cpp` (+ manifest row `nosp_mesh_viewer`) — committed in `6fc4818`
- **Why misaligned:** not part of P1–P3 or any todo entry (`grep MeshViewer .ignore/todo/*.md` → none).
- **Action:** **MUTATE**. Either add a backlog entry stating its purpose (it already builds, is smoke-tested, and lives in `render_engine/`), or remove it if it was an unrequested by-product. The user decides; it causes no failure.

#### M3 Agent-harness raw caches inside the repo — `.dsh/sessions/{sessionId}/ccr/*.raw` (140 files, 1.6 MB; 4 committed in `6fc4818`)
- **Why misaligned:** these are the DeepSeek Harness's cached tool outputs (e.g. a dump of `.agents/execute_prompt.md`), not project artifacts. They are not gitignored (`git check-ignore .dsh` → no match), so they will keep entering commits.
- **Action:** **DELETE**. Remove `.dsh/` from the tree, `git rm --cached` the 4 committed files (user action; the auditor runs no mutating git), and add `.dsh/` to `.gitignore`.

#### M4 Orchestration by-products — `.ignore/agent_patches/**`
- **Why misaligned:** run tooling and logs, not deliverables. The secrets scan found no API keys or tokens.
- **Action:**
  - **DELETE:**
    - `logs/agent_ex_04_06.log` and `logs/agent_ex_07_09.log` (parser-timing noise only);
    - `logs/probe_deepseek.log` and `deepseek_probe.txt` (one-off provider probe);
    - `peek_session.cjs` and `session_summary.cjs` (harness-session debugging tools).
  - **KEEP, only if the user wants to re-run the multi-provider dispatch:** `dispatch.ps1`, `*.yml`, `tasks/*.md`. Otherwise delete the folder; `tasks/*.md` restate the plans.

### Good
- **Category/manifest system is correct and enforced:**
  - 30 examples in 7 folders, a single declaration point, a closed category table, a README mapping;
  - 22/23 lint checks pass, and the one failure is B1's knock-on (`tests/lint/test_examples_manifest.py`);
  - the dashboard and launcher are manifest-driven, verified live (200 / 404 / dry-run cwd), and bound to localhost only (`dashboard_server.ps1:272`).
- **Step-player framework works as specified:** delay counts (`test_step_player.cpp:195`: 50/500/2000 ms → 200/20/5 steps), `--verify` with real invariants (E02: 64 steps × 6 invariants, 0 red), exit codes 2/3, deterministic snapshots, no-alloc guard (`example_noalloc` PASS).
- **Examples use the real pipeline code**, with strong cross-checks:
  - E04 costs bit-equal the dataset (`test_candidate_sweep_model.cpp:100`);
  - E06 memcmp-equals `BatchDataCollector::Collect` (`test_collection_loop_model.cpp:3-4`);
  - E05's traversal walkthrough uses the near-first rule (`ForcedBuildTraverseModel.cpp:437-444`) and is checked against `TraverseRay<true>`;
  - E09 turns an unbound run red.
- **Honest unavailability:** E07 (split-family-registry), E10 (no bound Model 1: no predictor installed, SAH refits only), E02 distance shells and E12 (comparison-harness) all name the missing entry rather than faking it.
- **The examples really verify themselves** (continuation, all Verified):
  - `--verify` on each buildable example returns rc 0 with substantive per-step checks: self-test 24 steps / 120 checks; E01 5 / 25; E02 64 / 384; E03 256 / 2,560; E04 2,752 / 13,760; E05 45 / 180; E06 32 / 160; E07 16 / 64; E10 36 / 432; E11 24 / 264; E12 48 / 480;
  - exceptions: E09 (1 / 6, see B4) and E02's 64 not-applicable rows counted as ok (B2);
  - snapshot JSON is **byte-identical across two runs for all 12 buildable examples**.
- **No regressions:** all earlier suites pass (`orbit_rig`, `batch_data_collector`, `dataset_provenance`, `optimal_slice_evaluator`, `headroom_audit`); 99/103 CTests pass, and all 4 non-passing tests share the single root cause B1.

## Prioritized Action List
1. **B1 + B3 together:** define/hoist `ReadTextFile` **and** make E08's CSV comparison line-ending-safe (B1 alone still leaves E08 red); rebuild; confirm 103/103 CTests (incl. `headroom_audit_model`, `verify_nosp_ex_headroom_audit`, the lint).
2. **B4:** an unbound run must be red in E09; point its CTest at a bound run so the verify walks real epochs.
3. **B5:** remove the wildcard CORS header, check Origin, require POST for `/launch`, allowlist or drop `args`.
4. **M3:** delete `.dsh/`, untrack the 4 committed raw files, add `.dsh/` to `.gitignore`.
5. **W6:** write result blocks into the 3 backlog entries (state B1–W7 as open until fixed).
6. **M1:** relabel the E11/E12 triangle-AABB workload as "instances unavailable"; add the invariant.
7. **W4:** migrate the 16 old demos to `SceneDraw` + `LoadBunnyMesh()`; delete the 8 synthetic-fallback loaders.
8. **W3, W1, W2:** real-code-path lint, launcher pytest, manifest determinism in CTest.
9. **B2:** honour or reject `--step-level` in `--verify`; mark non-applicable invariants `n/a`.
10. **W5, W7, M2, M4:** produce the snapshot set; remove the stale flat DLL; decide on `MeshViewerDemo`; prune `.ignore/agent_patches`.

## Assumptions & Limits
- **Not inspected visually:** windows, panels and the pipeline strip were not viewed; correctness is inferred from the models, `--verify` and the unit tests.
- **Exercised by hand (continuation):** `--verify` and snapshot determinism for every buildable example.
- **E08 was verified only through a scratch build** in the session scratchpad (patched copy plus the build's own compile/link commands). The repository was not modified.
- **B5 is static:** no cross-origin request was actually issued against the server.
- **Reading depth:** ~23.5k lines were not read line by line. Every requirement was traced through targeted reads, builds and tests, and findings are tagged Verified/Static accordingly.
- **Attribution:** of E04–E09 code to specific provider agents is not established (R29 *Suspected*).
- **R28 is inferred:** the backlog-update requirement comes from the section's HTP evidence rows and the project's prior convention, not from an explicit line in the directive.
- **No mutation by the auditor:** no source code was modified, and no git commands that mutate state were run.
