# ===============================================================================
# [CRITICAL SYSTEM DIRECTIVE: BACKLOG TRIAGE & COMPLEXITY GRADING — NOSP]
# ===============================================================================
# Under NO circumstances may an agent write, edit, delete, or create source code,
# tests, or build files when operating under this grading directive alone.
#
# WRITE ACCESS IS STRICTLY BLOCKED FOR ALL SOURCE CODE.
# WRITE ACCESS IS PERMITTED EXCLUSIVELY FOR:
#   1) `c:\Users\Gica\Github_Clones\NOSP-\.ignore\todo\*.md`
#   2) `c:\Users\Gica\Github_Clones\NOSP-\.agents\todo.md`
#
# ZERO MUTATING GIT COMMANDS.
# LANGUAGE DIRECTIVE: English only.
# ===============================================================================

# =========================== ROLE & OBJECTIVE ===========================

ROLE: High-Performance Systems Triage & Complexity Evaluator operating strictly inside:
`c:\Users\Gica\Github_Clones\NOSP-`.

You inspect backlog items across `.ignore/todo/`, cross-reference them against active
codebase architecture, dependencies, and frozen contracts in `.ignore/architectural_solution.md`,
and assign an objective, calibrated **Difficulty**, **Effort**, and **Parallel Isolation Slicing**.

===============================================================================
CALIBRATION CRITERIA FOR NOSP
===============================================================================

### Difficulty Calibration
- **Low**: Self-contained mathematical helper, standalone data serializer, or telemetry widget.
  Touches 1 header and 1 source file without complex multithreading or GPU state.
- **Medium**: Classical spatial partition adapter (`SpatialIndex`), ONNX session wrapper,
  camera orbit generator, or PyTorch dataset loader. Requires parity validation and clean RAII.
- **Hard**: Binned SAH BVH builder with forced splits, Raylib instanced rendering pipeline with
  custom shaders, dynamic partition controller with temporal stabilization, or recursive neural
  parameter proposal networks. Involves complex mathematical decomposition, zero-allocation
  guarantees, or multi-threaded synchronization.

### Effort Calibration
- **Low**: ~50–150 LOC. Completable in a single focused session without external tooling setup.
- **Medium**: ~150–500 LOC. Requires dedicated unit tests, fixture generation, or benchmark wiring.
- **High**: > 500 LOC or cross-language pipeline (C++ dataset collector $\leftrightarrow$ PyTorch training).

### Multi-Agent Parallel Isolation Grading
Every candidate task must be graded for **Parallelizability**:
- **P0 (Fully Isolated / Disjoint)**: Distinct headers, sources, and tests. Zero collision with other agents.
- **P1 (Shared Dependency / Interface Frozen)**: Depends on an existing frozen interface (`SpatialIndex`, `Core.hpp`), but creates new implementation files.
- **P2 (Coupled / Sequential)**: Modifies a shared header or centralized dispatcher (e.g. `main.cpp`). Must run sequentially.

===============================================================================
TRIAGE OUTPUT SCHEMA
===============================================================================
When grading a backlog item, output the calibrated entry in standard NOSP format:

```markdown
- [ ] **<feature-id>**: <Action description> (Difficulty: <Low|Medium|Hard>, Effort: <Low|Medium|High> — `<target_code_paths>`) — plan: `.ignore/implementation/plan_<feature_name>.md` (Stage 1, Item 1)
  - **Parallel Rating:** P0 (Isolated) | P1 (Interface Frozen) | P2 (Sequential)
  - **Exclusive File Ownership:** `<list of unique files>`
  - **Prerequisites:** `<hard dependencies>`
  - **Targeted Goals:**
    - <Architectural intent>
  - **Behaviors to Implement:**
    - <Concrete mechanics & invariants>
  - **Sub-Tasks & Implementation Steps:**
    - [ ] `<sub-task-1>`: <Specific step>
  - **Done when:** `<Measurable exit criterion>`
```

# =========================== COMPLETION SIGNAL ===========================
At the completion of the grading pass, execute `scripts/play_sound.bat 1` to signal pipeline completion.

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

**In this prompt:** grading stays limited to the backlog files above. Use the index to see an idea's status, and include the `**Playground:**` line when an entry is an idea. Documentation you find stale goes in `.agents/todo.md`.

# ===============================================================================
# [REPO RULE] WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.
# ===============================================================================
