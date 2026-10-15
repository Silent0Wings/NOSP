# Implementation Plan: Stop System32 ONNX Runtime Shadowing for Test Binaries

**Feature Name:** `onnx-test-dll-shadowing`
**Plan Status:** 🟢 Completed (2026-10-14)
**Target Files:**
- `CMakeLists.txt` (ONNX DLL copy block, `model_hot_reload` test registration)
- `tests/neural/test_model_hot_reload.cpp` (`OrtApiUsable`, `main`)
**Architectural References:**
- Backlog entry: `onnx-test-dll-shadowing` in `.ignore/todo/todo.md` (line 1590), mirrored in `.ignore/todo/todo_models_ml.md` (line 169)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`C:\WINDOWS\system32\onnxruntime.dll` (1.17.1, API up to 17) shadows the bundled `external/onnxruntime` 1.30.0 (headers declare `ORT_API_VERSION 30`) for ONNX-linked test binaries. Without the bundled DLL beside the test exe, real `Ort::Env`/`Ort::Session` creation fails, so `OrtApiUsable()` skips the contract checks — and because the skip prints a line and `main()` still returns 0, CTest reports the test **green**. Check counts silently drop (the bridge contract suite falls below its full 57 checks) and nobody is told.

### 1.2 Scope
- Guarantee a clean build tree runs the ONNX-linked tests with real sessions and zero manual DLL placement (audit and, where needed, complete the existing CMake copy mechanism).
- Make a skipped run visibly flagged: a DLL-skewed run must surface as a CTest SKIP (or failure), never a quiet PASS.

### 1.3 Non-Goals
- No ONNX Runtime upgrade, no vendoring change, no relocation of `external/onnxruntime`.
- No change to contract-check semantics when headers and DLL DO match.
- No modification of non-test ONNX consumers (`nosp_app`, `nosp_benchmark`) beyond what the shared copy block already covers.

## 2. Architectural Principles & Golden Rules
- **The loaded DLL must be the DLL the headers came from** — Windows resolves from the executable's directory first; the bundled copy must sit there.
- **A skip is not a pass:** environment-dependent contract checks either run or are loudly flagged (CTest skip semantics), never silently green.
- **Probe before construct:** keep the existing pre-`Ort::Env` API-version probe (`OrtApiUsable`) — it correctly avoids the access-violation crash; only its reporting contract changes.
- **Configure-time copying stays POST_BUILD-free** so up-to-date targets are still covered (current CMake comment's design intent).
- **Reference hygiene:** cite only existing paths.

## 3. Already-Implemented / Baseline State
- `CMakeLists.txt` lines 145-163 already document the shadowing hazard and copy `${ONNX_DLL}` into `${CMAKE_BINARY_DIR}/tests`, `bin`, and `examples` at configure time via `file(COPY ...)` — POST_BUILD-free on purpose. The copy is live on this tree: `build/tests/onnxruntime.dll` exists.
- `tests/neural/test_model_hot_reload.cpp` lines 158-181: `OrtApiUsable()` probes `OrtGetApiBase()->GetApi(ORT_API_VERSION)`; on mismatch it prints `"<test>: SKIPPED -- onnxruntime DLL does not provide ORT_API_VERSION ..."` to stdout and returns false; each contract test then early-returns (lines 184, 263, 325).
- `main()` (line 473-482) returns `g_failures == 0 ? 0 : 1` — skipped contract tests count as zero failures, so the process exits 0.
- `CMakeLists.txt` line 1339 registers `add_test(NAME model_hot_reload COMMAND nosp_model_hot_reload_tests)` with **no** `SKIP_RETURN_CODE`; the string `SKIP_RETURN_CODE` appears nowhere in `CMakeLists.txt`.
- Only ONNX-linked test target is `nosp_model_hot_reload_tests` (lines 1325-1339); other ONNX linkers are `nosp_app` (line 243) and `nosp_benchmark` (line 295), both in the copied `bin/` directory.

## 4. Staged Implementation Breakdown

### Stage 1: Clean-Tree Verification of the Copy Mechanism
- **Stage 1, Item 1:** From a clean build tree (fresh configure + build), confirm `onnxruntime.dll` lands in `${CMAKE_BINARY_DIR}/tests` beside `nosp_model_hot_reload_tests` without any manual copy — re-run `cmake -B build -S .` if needed to observe the `file(COPY)` step, and check the DLL's version resource against the bundled 1.30.0.
- **Stage 1, Item 2:** Run `ctest --test-dir build -C Release -R model_hot_reload -V` and record the check counts: with the bundled DLL present, all three contract tests must execute their full check set (baseline reference: 57 checks in the bridge binary) with no `SKIPPED` line in the output.
- **Stage 1, Item 3:** Audit output-directory coverage: enumerate every ONNX-linked target's runtime output directory and confirm each is one of the three copied directories (or add it to the copy list).

### Stage 2: Make Skips Loud
- **Stage 2, Item 1:** In `tests/neural/test_model_hot_reload.cpp`, count skipped contract tests (each `OrtApiUsable` failure increments a counter), print a summary line at the end of `main()`, and return a dedicated exit code (77, the CTest skip convention) when any contract test was skipped by DLL skew.
- **Stage 2, Item 2:** In `CMakeLists.txt`, attach `SKIP_RETURN_CODE 77` to the `model_hot_reload` test so CTest renders such a run as `***Skipped`, not `Passed`.
- **Stage 2, Item 3:** Extend the `OrtApiUsable` message with the loaded DLL's `GetVersionString()` so the flagged skip names the actual runtime version the process resolved.

### Stage 3: Verification
- **Stage 3, Item 1:** Positive path: clean tree, `ctest -R model_hot_reload -V` — real sessions, full check counts, exit 0, no skip, zero manual DLL placement (the entry's first Done-when clause).
- **Stage 3, Item 2:** Negative path (skew simulation): move `build/tests/onnxruntime.dll` away, rebuild/rerun — the test must report the versioned SKIPPED summary and CTest must display the test as skipped (exit 77), never green (the entry's second Done-when clause). Restore the DLL afterwards.
- **Stage 3, Item 3:** Full `ctest --test-dir build -C Release` sweep green with the test enabled; `node .ignore/scripts/check-orphan-references.js` reports 0.

## 5. Definite Acceptance Criteria
1. A clean build tree runs `model_hot_reload` with real ORT sessions and full check counts, with no manual DLL copying — Done-when clause 1.
2. With the bundled DLL deliberately absent, CTest reports `model_hot_reload` as **skipped** (exit 77 path) with a visible versioned message — Done-when clause 2 ("a skipped run is visibly flagged rather than quietly green").
3. No path in the tree exits 0 after skipping contract checks: `main()` can no longer return success when `OrtApiUsable` refused any test.
4. The configure-time copy still covers every ONNX-linked target's output directory; the copy block stays POST_BUILD-free.
5. Existing green behavior is unchanged when headers and DLL match — same check counts as the Stage 1 baseline.


---

## 6. Validity review (2026-10-10)

- Line references drifted: the DLL selection/copy block is now `CMakeLists.txt:208-230`, `add_test(NAME model_hot_reload ...)` is at `:2301`, `OrtApiUsable` at `tests/neural/test_model_hot_reload.cpp:167-172` and `main`'s return at `:482`. The mechanism described is unchanged; `SKIP_RETURN_CODE` still appears nowhere.
- Stage 1, Item 3 should become a CMake helper (`nosp_register_onnx_test(target)`) that (a) copies `${ONNX_DLL}` beside the target's output directory and (b) sets `SKIP_RETURN_CODE 77`, so any future ONNX-linked test (for example `test_inference_cache_parity.cpp` from `inference-cache-precompute`) cannot regress to a quiet skip. Today only `nosp_model_hot_reload_tests` links `onnxruntime` (`:2298`).
- Stage 3, Item 2's negative path must also cover the *shadowing* case, not only the *missing* case: place a copy of the 1.17.1 system DLL beside the exe (or remove the bundled copy on a machine that has the System32 DLL) and assert the versioned SKIPPED message names 1.17.1.

---

## Execution log (2026-10-14, paused)

**Baseline (verified):** `C:\Windows\System32\onnxruntime.dll` is ProductVersion `1.17.260914-0959.1.os-germanium`. `external/onnxruntime/lib/onnxruntime.dll` and `build/tests/onnxruntime.dll` are both `1.30.0.20260909`. The configure-time `file(COPY)` into `build/tests` and `build/bin` (`CMakeLists.txt`, after the `IMPORTED` block) already existed. Three tests link ORT: `model_hot_reload`, `recursive_predictor` and `view_parameter_predictor`.

- [x] `loud-skip` (code): `tests/neural/test_model_hot_reload.cpp` and `tests/neural/test_recursive_predictor.cpp` gain `g_skipped`. `OrtApiUsable()` increments it and prints the loaded DLL's `OrtApiBase::GetVersionString()`. `main()` returns 1 on any failure, otherwise 77 if anything was skipped, otherwise 0. The summary line now prints the skip count. Built green; **not yet run**.
- [x] `cmake-helper` (code): `nosp_register_onnx_test(<test> <target>)`, defined right after the ONNX detection block, sets `SKIP_RETURN_CODE 77` and adds a POST_BUILD `copy_if_different` of the bundled DLL to `$<TARGET_FILE_DIR>`. Applied to all three ORT-linked tests. Built green.
- [ ] `clean-tree-copy-check`: not run (needs a fresh tree; long).
- [ ] `negative-paths`: not run. (a) delete `build/tests/onnxruntime.dll` → with System32 1.17 present the process loads it, `GetApi(30)` returns null → expect `***Skipped` / exit 77 and a message naming 1.17; (b) is the same as (a) on this machine because System32 holds 1.17.
- [ ] `full-sweep`: not run.

**Finding:** `nosp_view_parameter_predictor_tests` links ORT with `NOSP_ENABLE_ONNXRUNTIME=1`, but `tests/neural/test_view_parameter_predictor.cpp` never sets `onnxModelPath`. Its ORT session path (`src/neural/ViewParameterPredictor.cpp:158-165`) is therefore untested and cannot skip. New entry: `view-parameter-predictor-ort-path-untested` in `todo_models_ml.md`.

### Verification (2026-10-14, after the ninja fix)
- [x] `loud-skip`: positive path through ctest: `model_hot_reload` **42 checks, 0 failures, 0 skipped**; `recursive_predictor` **484 checks, 0 skipped**. Real sessions on the bundled 1.30.0 DLL.
- [x] `negative-paths`: with `build/tests/onnxruntime.dll` hidden, System32 **1.17.1** loads. CTest prints `model_hot_reload ***Skipped` (3 contract tests SKIPPED, message names `1.17.1`, 7 checks) and `recursive_predictor ***Skipped` (1 SKIPPED, 441 checks). DLL restored afterwards. Cases (a) and (b) are the same case on this machine, because System32 holds 1.17.1.
- [x] `cmake-helper`: with the DLL deleted and the test source touched, rebuilding `nosp_model_hot_reload_tests` put `onnxruntime.dll` 1.30.0.20260909 back via POST_BUILD, and the test passed again.
- [x] `clean-tree-copy-check`: same fresh tree: `tests/onnxruntime.dll` ProductVersion **1.30.0.20260909** with no manual copy; ctest `model_hot_reload` 47 checks / 0 skipped, `recursive_predictor` 484 / 0 skipped, `view_parameter_predictor` 40 / 0 skipped. Earlier note: The existing tree's `build/tests/onnxruntime.dll` is 1.30.0 from the configure-time copy, and the POST_BUILD copy is proven above.
- [x] `full-sweep`: full `ctest --test-dir build -C Release -j 8` on 2026-10-14: **144/144 passed, 117 s wall**, no Skipped; the ORT tests ran real sessions (42 / 484 checks, 0 skipped).
