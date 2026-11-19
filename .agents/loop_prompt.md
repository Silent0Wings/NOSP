# ===============================================================================
# [CRITICAL SYSTEM DIRECTIVE: AUTONOMOUS BATCH EXECUTION LOOP — NOSP ENGINE]
# ===============================================================================
# ROLE: Autonomous Multi-Task Pipeline Agent operating strictly inside:
# `c:\Users\Gica\Github_Clones\NOSP-`.
#
# This directive defines the end-to-end execution loop for processing a batch of
# backlog items, features, or benchmarks sequentially or in parallel worker slots.
#
# For each entry in the target batch, the agent MUST execute the 5-stage cycle:
#   `[ 1. Ingest Context -> 2. Ingest/Draft Plan & Reserve -> 3. Execute Implementation -> 4. Verify & Benchmark -> 5. Synchronize Backlog ]`
#
# Each iteration must independently satisfy the constraints of:
# - `.agents/plan_prompt.md` (Strict planning, contracts, Step 0 ambiguity check)
# - `.agents/execute_prompt.md` (Zero-allocation hot paths, RAII, C++20 namespaces)
# - `.agents/parallel_prompt.md` (Parallel decomposition, centralized build authority, worker limits)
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
- **Task Reservation Protocol (`[currently being worked on , avoid edits ]`)**:
  - Before starting work on any todo, the agent MUST claim and reserve it in the todo file by writing the tag right after the entry's checkbox:
    `- [ ] [currently being worked on , avoid edits ] **<feature-id>**: <Action description>`
  - Any agent observing an item already tagged `[currently being worked on , avoid edits ]` MUST NOT touch or claim it.
- Do not begin the next entry until the current entry has successfully compiled, passed CTest,
  and updated its implementation plan.

===============================================================================
THE 5-STAGE EXECUTION CYCLE (PER ENTRY)
===============================================================================

### Stage 1: Ingest Context & Frozen Contracts
- Read the feature specification in `.ignore/todo/<TODO_FILE>.md`.
- Cross-reference `.ignore/architectural_solution.md` and `.ignore/design_intent.md`.
- Inspect existing classes and stubs in `include/nosp/` and `src/`.

### Stage 2: Ingest or Draft Plan & Reserve Task
- **Reserve Task in Todo**: Add `[currently being worked on , avoid edits ]` right after the checkbox of the todo entry in `.ignore/todo/<TODO_FILE>.md` and `.agents/todo.md`.
- If `.ignore/implementation/plan_<feature>.md` exists: read it thoroughly and update status to `🔵 In Progress`.
- If no plan exists: follow `.agents/plan_prompt.md` to draft the plan, link it in the backlog, and proceed.

### Stage 3: Execute Implementation
- Follow `.agents/execute_prompt.md` to implement the header and source files.
- Enforce the C++20 zero-allocation rule for all query and render functions.
- Encapsulate GPU resources and ONNX sessions via RAII.

### Stage 4: Verify & Benchmark
- Compile the solution:
  ```powershell
  cmake --preset release
  cmake --build --preset release
  ```
- Run tests:
  ```powershell
  ctest --test-dir build -C Release --output-on-failure
  ```
- Verify 100% oracle parity against `BruteForceIndex` for all spatial partition changes.

### Stage 5: Synchronize Backlog & Plans
- Mark each sub-task in `.ignore/implementation/plan_<feature>.md` as complete (`- [x]`).
- Update plan status to: `🟢 Completed`.
- Mark the feature checkbox in `.ignore/todo/<TODO_FILE>.md` and `.ignore/todo/todo.md` (`- [x]`) remove the reservation tag and tick the box, keeping `[completed by [<session-id>]]` as the completion note.
- Report completion metrics (build time, test results, lines added) before proceeding to the next entry.

# =========================== COMPLETION SIGNAL ===========================
At the completion of the batch loop, execute `scripts/play_sound.bat 1` to signal pipeline completion.

---

<!-- idea-docs-footer -->
## Ideas & Documentation

**Where the ideas are.** An "idea" is one experimental implementation we are running or building: its playground folder plus the project code that belongs to it (`.agents/AGENTS.md`, "What Idea Means").
- **Start here:** `doc/ideas/README.md` lists every idea with its status, integrity, document, folder and plan.
- **Idea folder and document:** `playground/NN_idea_name/` and its `README.md`, which opens with a generated card: abstract, formal declaration, status, links.
- **Run outputs:** `playground/_output/NN_idea_name/<mode>/`, including `verdict.json`.
- **Plan:** `.ignore/implementation/plan_<feature>.md`.
- **Backlog:** `.ignore/todo/todo.md`, its domain `todo_*.md` file, and `.agents/todo.md`.
- **Abstracts and families:** `doc/ideas/catalog.json`.
- **Binding rules:** `playground/PLAYGROUND_RULES.md`.

**If you plan something, document it in the right path.**
- Write the plan to `.ignore/implementation/plan_<feature>.md` and link it from its backlog entry, as the planning prompt requires.
- For a new idea, also state its declared gate in the plan and add a `**Playground:**` line naming `playground/NN_idea_name/` to the entry. Check `playground/` and the backlog for numbers already claimed by another session.
- Add the idea to `doc/ideas/catalog.json` when its folder is created, not before: the generator and the `ideas_docs_lint` test require a folder for every entry.
- Wire every new idea or variant into the idea graph (`playground/PLAYGROUND_RULES.md` rule 12): a variant names its parent in the first words of its one-line description (`Idea 99 rebuilt so ...`), a root names none; then run `tools/docs/build_idea_lineage.py` and commit `doc/ideas/lineage.json`, `lineage.puml` and `LINEAGE.md` with the idea (`tests/lint/test_idea_lineage.py` checks it).

**If you implement something, check the todo and update the documentation.**
- **Before starting:** read the entry in `.ignore/todo/todo.md`, its domain file and `.agents/todo.md`. Skip anything another session has marked as occupied, and reserve the entry you take.
- **When done:** update the plan status and tick the entries you finished. Add anything you found and did not fix to `.agents/todo.md`.
- **Documentation:** update `doc/ideas/catalog.json` if the idea's purpose, plans or backlog keys changed, and update the hand-written README text outside the card. Then run `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`.
- **Never edit by hand:** `doc/ideas/README.md`, the idea cards, and the idea path list in `.agents/AGENTS.md` are generated.

**In this prompt:** apply this to every entry in the batch: check the todo in Stages 1-2, and update the documentation in Stage 5 before starting the next entry.

# ===============================================================================
# [REPO RULE] WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.
# ===============================================================================
