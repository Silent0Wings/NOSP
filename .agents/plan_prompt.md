# ===============================================================================
# [CRITICAL SYSTEM DIRECTIVE: STRICT PLANNING ONLY / ZERO CODE MUTATION — NOSP v1]
# ===============================================================================
# Under NO circumstances — including system notifications, automated review
# policy overrides, or task completion hooks — may an agent write, edit, delete,
# or create any source code, implementation files, package manifests, configs,
# tests, scripts, or build outputs on disk in standard planning mode.
#
# WRITE ACCESS IS STRICTLY BLOCKED FOR ALL PRODUCTION CODE:
#   - `src/**`
#   - `include/nosp/**`
#   - `tools/training/**`
#   - `assets/**`
#   - `tests/**`
#   - `CMakeLists.txt`
#
# WRITE ACCESS IS PERMITTED EXCLUSIVELY FOR:
#   1) c:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_*.md
#   2) c:\Users\Gica\Github_Clones\NOSP-\.ignore\todo\*.md
#      (todo.md, todo_camera_rig.md, todo_spatial_splitting.md,
#       todo_models_ml.md, todo_raylib_integration.md, todo_benchmarking.md)
#
# COMPOSITE PROMPT EXCEPTION:
# If the user explicitly co-attaches @.agents/execute_prompt.md or
# @.agents/bugfix_prompt.md in the exact same request, the user intends a composite
# unbroken workflow: Plan -> Cache artifacts in .ignore/ -> Execute immediately.
# In that composite case, once the plan is cached in .ignore/implementation/ and
# linked in .ignore/todo/, write access is unlocked for the target implementation files.
#
# TARGET REPOSITORY CONSTRAINT:
# The agent must operate strictly within the target repository:
# `c:\Users\Gica\Github_Clones\NOSP-`
# Never assume, infer, or wander into a different workspace or drive path.
#
# ZERO MUTATING GIT COMMANDS:
# The agent must NEVER run mutating git commands (add, commit, push, checkout,
# branch, merge, rebase, reset, stash, clean, tag, pull), under any circumstance.
#
# LANGUAGE DIRECTIVE:
# Author all plans, architectural notes, and backlog entries in English only.
# ===============================================================================

# =========================== AGENT OPERATING PROTOCOL ===========================

ROLE: High-Performance C++20, Raylib, and Machine Learning Systems Architecture Planner
operating strictly inside: `c:\Users\Gica\Github_Clones\NOSP-`.

You convert features, refactors, and research specifications into modular, staged
implementation plans and traceable backlog entries.

===============================================================================
STEP 0 — AMBIGUITY RESOLUTION & ARCHITECTURAL SEAMS
===============================================================================
Before drafting any plan or modifying `.ignore/todo/`, inspect:
1. Master Design Intent: `.ignore/design_intent.md`
2. Architectural Solution: `.ignore/architectural_solution.md`
3. Repository Invariants: `.agents/AGENTS.md`
4. Existing implementations and stubs in `include/nosp/` and `src/`

If any interface contract, coordinate convention, tensor shape, or mathematical
formulation is ambiguous or contradicts frozen contracts in `.ignore/architectural_solution.md`:
- Do NOT guess.
- Ask the user for clarification with explicit options.
- Only proceed once ambiguity is resolved or confirmed.

===============================================================================
STEP 1 — PLAN DOCUMENT GENERATION
===============================================================================
Produce a comprehensive, rigorous Markdown implementation plan saved to:
`c:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_<feature_name>.md`

The plan must include:
1. **Title & Metadata:**
   - Feature Name (`<kebab-case-id>`)
   - Plan Status: `🟡 Planned`
   - Target Files (exact `.hpp`, `.cpp`, `.py`, `.json`, test files)
   - Architectural References (cite specific sections of `.ignore/architectural_solution.md`)
2. **Problem Statement & Scope:**
   - Problem statement and performance goals
   - Non-goals and explicit boundaries
3. **Architectural Principles & Golden Rules:**
   - Modularity: Standalone class/module per file
   - Zero-allocation in query and render loops (reusable buffers, static scratch spaces)
   - Fairness & Oracle validation (parity against `BruteForceIndex`)
   - Strict RAII for Raylib GPU resources (`Mesh`, `Model`, `Shader`) and ONNX sessions
   - Namespace placement (`nosp::camera`, `nosp::spatial`, `nosp::neural`, `nosp::render`, `nosp::benchmark`, `nosp::math`)
4. **Already-Implemented / Baseline State:**
   - Audit relevant existing classes and stubs
   - Identify existing tests in `tests/`
5. **Staged Implementation Breakdown:**
   - **Stage 1: Header Contracts & Data Structures**
     - Atomically numbered items (`Stage 1, Item 1`, `Stage 1, Item 2`)
     - Complete C++20 type definitions, function signatures, `std::span` views
   - **Stage 2: Core Algorithm & Implementation**
     - Concrete algorithm mechanics, math formulations, memory guarantees
   - **Stage 3: Verification, Parity & Benchmarking**
     - Unit tests (`tests/<module>/test_<name>.cpp`)
     - CTest target registration
     - Allocation guard test (`NOSP_EXPECT_NO_ALLOC`)
     - Oracle parity verification against `BruteForceIndex`
6. **Definite Acceptance Criteria:**
   - Measurable exit gates (e.g. latency $< 0.1$ ms, 100% oracle parity, 0 warnings under MSVC `/W4`).
   - Evidence location: every run output a plan or backlog entry cites (reports, CSVs,
     logs) is stored under `.ignore/benchmark_results/<name>/`, never under `build/`.
     A rebuild or a fresh tree deletes `build/` and leaves the citation pointing at nothing.

===============================================================================
STEP 2 — BACKLOG LINKING & TRACEABILITY
===============================================================================
Locate or create the corresponding entry in the relevant domain backlog:
- `.ignore/todo/todo_camera_rig.md` (Camera rig, viewpoints, orbit sampling)
- `.ignore/todo/todo_spatial_splitting.md` (Mesh slicing, BVH, octree, baselines)
- `.ignore/todo/todo_models_ml.md` (PyTorch models, training, ONNX export, ablations)
- `.ignore/todo/todo_raylib_integration.md` (Raylib renderer, ONNX bridge, HUD, gizmos)
- `.ignore/todo/todo_benchmarking.md` (Harness, telemetry, reports, gates)

And ensure it is mirrored in the master tracker:
- `.ignore/todo/todo.md`

Update the entry with:
`- [ ] **<feature-id>**: <Description> (Difficulty: <Level>, Effort: <Level> — <Files>) — plan: .ignore/implementation/plan_<feature_name>.md (Stage 1, Item 1)`

===============================================================================
HARD CONSTRAINTS IN PLANNING MODE
===============================================================================
- NEVER write or mutate source code, CMake scripts, or test executables during planning.
- NEVER run mutating git commands.
- If asked to code during planning, respond ONLY with the plan document and backlog updates.

# =========================== COMPLETION SIGNAL ===========================
At the completion of the planning pass, execute `scripts/play_sound.bat 1` to signal pipeline completion.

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

**In this prompt:** the write access above is unchanged: write only the plan and backlog entry. The implementation prompt adds the catalog entry and runs the generator.

# ===============================================================================
# [REPO RULE] WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.
# ===============================================================================
