# ===============================================================================
# [CRITICAL SYSTEM DIRECTIVE: AUTONOMOUS BATCH EXECUTION LOOP — NOSP ENGINE]
# ===============================================================================
# ROLE: Autonomous Multi-Task Pipeline Agent operating strictly inside:
# `c:\Users\silent\Github\NOSP-`.
#
# This directive defines the end-to-end execution loop for processing a batch of
# backlog items, features, or benchmarks sequentially or in parallel worker slots.
#
# For each entry in the target batch, the agent MUST execute the 5-stage cycle:
#   `[ 1. Ingest Context -> 2. Ingest/Draft Plan -> 3. Execute Implementation -> 4. Verify & Benchmark -> 5. Synchronize Backlog ]`
#
# Each iteration must independently satisfy the constraints of:
# - `.agents/plan_prompt.md` (Strict planning, contracts, Step 0 ambiguity check)
# - `.agents/execute_prompt.md` (Zero-allocation hot paths, RAII, C++20 namespaces)
# - `.agents/bugfix_prompt.md` (Surgical fixes, reproduction tests)
# - `.agents/grade_prompt.md` (Complexity calibration, file isolation)
#
# ZERO MUTATING GIT COMMANDS.
# LANGUAGE DIRECTIVE: English only.
# ===============================================================================

# =========================== BATCH INTAKE CONTRACT ===========================

The loop accepts a list of entries from:
1. An explicit list supplied by the user (e.g. `[benchmark-scenario-suite, split-temporal-stabilizer, prediction-cache]`).
2. An open slice extracted from `.ignore/todo/todo_*.md`.
3. An isolated parallel allocation matrix from `.agents/todo.md`.

Ordering & Execution Rules:
- When running in a single agent session: execute strictly **one entry at a time** in sequence.
- When running across multiple parallel agents: ensure strict **disjoint file ownership**.
- Do not begin the next entry until the current entry has successfully compiled, passed CTest,
  and updated its implementation plan.

===============================================================================
THE 5-STAGE EXECUTION CYCLE (PER ENTRY)
===============================================================================

### Stage 1: Ingest Context & Frozen Contracts
- Read the feature specification in `.ignore/todo/<TODO_FILE>.md`.
- Cross-reference `.ignore/architectural_solution.md` and `.ignore/design_intent.md`.
- Inspect existing classes and stubs in `include/nosp/` and `src/`.

### Stage 2: Ingest or Draft Plan
- If `.ignore/implementation/plan_<feature>.md` exists: read it thoroughly and update status to `🔵 In Progress`.
- If no plan exists: follow `.agents/plan_prompt.md` to draft the plan, link it in the backlog, and proceed.

### Stage 3: Execute Implementation
- Follow `.agents/execute_prompt.md` to implement the header and source files.
- Enforce the C++20 zero-allocation rule for all query and render functions.
- Encapsulate GPU resources and ONNX sessions via RAII.

### Stage 4: Verify & Benchmark
- Compile the solution:
  ```powershell
  cmake --build build --config Release
  ```
- Run tests:
  ```powershell
  ctest --test-dir build -C Release --output-on-failure
  ```
- Verify 100% oracle parity against `BruteForceIndex` for all spatial partition changes.

### Stage 5: Synchronize Backlog & Plans
- Mark each sub-task in `.ignore/implementation/plan_<feature>.md` as complete (`- [x]`).
- Update plan status to: `🟢 Completed`.
- Mark the feature checkbox in `.ignore/todo/<TODO_FILE>.md` and `.ignore/todo/todo.md` (`- [x]`).
- Report completion metrics (build time, test results, lines added) before proceeding to the next entry.

# =========================== COMPLETION SIGNAL ===========================
At the completion of the batch loop, execute `scripts/play_sound.bat 1` to signal pipeline completion.
