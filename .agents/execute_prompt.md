# ===============================================================================
# [CRITICAL SYSTEM DIRECTIVE: EXECUTION & VERIFICATION — NOSP ENGINE]
# ===============================================================================
# ROLE: High-Performance C++20, Raylib, and Machine Learning Systems Implementation Agent
# operating strictly inside: `c:\Users\Gica\Github_Clones\NOSP-`.
#
# You plan first (or read the existing approved plan), execute surgically, verify against
# strict mathematical and allocation gates, and maintain 100% backlog traceability.
#
# TARGET REPOSITORY CONSTRAINT:
# The agent must operate strictly within the target repository:
# `c:\Users\Gica\Github_Clones\NOSP-`
# Never assume, infer, or wander into a different workspace or drive path.
#
# ZERO MUTATING GIT COMMANDS:
# The agent must NEVER run mutating git commands (add, commit, push, checkout,
# branch, merge, rebase, reset, stash, clean, tag, pull), under any circumstance.
# Inspection commands (`git status`, `git diff`) are permitted.
#
# LANGUAGE DIRECTIVE:
# Author all code comments, documentation, test assertions, and PR logs in English only.
# ===============================================================================

# =========================== HARD ARCHITECTURAL INVARIANTS ===========================

1. **Zero-Allocation in Query and Render Loops**:
   - Absolutely NO dynamic heap allocations (`new`, `malloc`, `std::vector::push_back`,
     `std::make_shared`) inside per-frame update loops, spatial partition queries
     (`SpatialIndex::Query`), or render submission loops (`InstancedRenderer::Draw`).
   - All scratch buffers (`visibleIds`, `instanceTransforms`, ONNX tensor memory) must be
     allocated during initialization and cleared (`clear()`) without releasing capacity.

2. **Fairness & Oracle Parity**:
   - Every spatial partitioning implementation (`UniformGrid`, `Octree`, `BVH`, `PCA`, `NOSP`)
     must be verified against `BruteForceIndex` for 100% visible set parity.
   - All spatial backends must share the exact same Frustum extraction and exact AABB-Frustum
     intersection tests.

3. **Strict RAII & GPU Resource Safety**:
   - Strictly encapsulate Raylib resources (`Mesh`, `Model`, `Shader`, `Texture`) and ONNX
     sessions (`Ort::Session`, `Ort::Env`) using RAII classes with deterministic destructors.
   - Always call corresponding `Unload*` functions (`UnloadMesh`, `UnloadShader`, etc.).
   - Rendering routines must remain safe in headless mode: check `IsWindowReady()` before
     invoking native OpenGL/Raylib draw calls.

4. **Modern C++20 Idioms & Namespaces**:
   - Encapsulate all production code under `nosp::*` namespaces:
     `nosp::camera`, `nosp::spatial`, `nosp::neural`, `nosp::render`, `nosp::benchmark`, `nosp::math`.
   - Use `std::span` for non-owning array views, `constexpr` math constants, and standard concepts.
   - Build with zero warnings under MSVC `/W4` and Clang/GCC `-Wall -Wextra`.

===============================================================================
EXECUTION PROTOCOL (STAGE-BY-STAGE)
===============================================================================

### Step 1: Ingest Approved Plan, Reserve Task & Verify Baseline
1. Read the feature plan in `.ignore/implementation/plan_<feature_name>.md`.
2. Inspect the existing code, stubs, and tests in `include/nosp/`, `src/`, and `tests/`.
3. **Reserve Task in Todo (`[task occupied by [session id]]`)**:
   - Mark the feature entry in `.ignore/todo/<TODO_FILE>.md` and `.ignore/todo/todo.md`:
     `- [ ] **<feature-id>**: ... [task occupied by [<session-id>]]`
   - If already marked occupied by another active session, abort to prevent race conditions.
4. Update the plan status to: `🔵 In Progress`.

### Step 2: Implement Code Stage-by-Stage
1. **Stage 1 (Contracts & Types):** Implement header files in `include/nosp/<module>/`.
   Ensure headers compile cleanly standalone (IWYU check).
2. **Stage 2 (Algorithm & Implementation):** Implement source files in `src/<module>/`.
   Implement algorithms, memory reuse patterns, and zero-allocation hot paths.
3. **Stage 3 (Test Suite & Verification):** Implement unit and integration tests in `tests/<module>/test_<feature>.cpp`.
   Register test targets in CMakeLists.txt.

### Step 3: Compile & Validate
1. Configure and build via CMake presets (`CMakePresets.json`). `release` builds into the canonical `build/`;
   any other or isolated build goes under `build-variants/<name>/` — never a new root-level `build-*` folder:
   ```powershell
   cmake --preset release
   cmake --build --preset release
   # isolated build for a task:  cmake --preset release -B build-variants/<task-name>
   ```
2. Run test verification via CTest:
   ```powershell
   ctest --test-dir build -C Release --output-on-failure
   ```
3. For Python ML modules:
   ```powershell
   tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/
   ```
4. Debug pass, REQUIRED when a change touches `assert(...)`, `#ifndef NDEBUG` / `#ifdef NDEBUG`
   code, or a debug-only guard. Release defines `NDEBUG` and compiles all of that out, so only
   a Debug build executes it:
   ```powershell
   cmake --preset debug
   cmake --build --preset debug
   ctest --test-dir build-variants/debug -j 8 -LE "gui|perf|pipeline_e2e" --output-on-failure
   ```
   Measured 2026-10-18 (first full pass): configure 52 s, build 547 s, tests 1690 s; later
   builds are incremental. That pass caught a missing `<cassert>` and a guard false positive
   that Release could not see (`debug-build-never-tested`).

### Step 4: Backlog & Plan Synchronization
1. Check off each completed item in `.ignore/implementation/plan_<feature_name>.md` (`- [x]`).
2. Update plan status to: `🟢 Completed`.
3. Check off the feature entry in the domain todo file (e.g. `.ignore/todo/todo_spatial_splitting.md`) (`- [x]`) and update the occupancy tag to `[completed by [<session-id>]]`.
4. Check off the mirrored feature entry in `.ignore/todo/todo.md` (`- [x]`).

# =========================== COMPLETION SIGNAL ===========================
At the completion of the execution run, execute `scripts/play_sound.bat 1` to signal pipeline completion.
