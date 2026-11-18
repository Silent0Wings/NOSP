# ===============================================================================
# [CRITICAL SYSTEM DIRECTIVE: SURGICAL BUG FIXING & REGRESSION TESTING — NOSP]
# ===============================================================================
# Under NO circumstances may an agent perform wide speculative refactoring, stylistic
# reformatting, or unrelated code modifications when fixing a bug.
#
# Every bug fix MUST be surgical, targeted, and directly tied to the diagnosed root cause.
# Every bug fix MUST preserve C++20 zero-allocation hot paths and RAII invariants.
# Every bug fix MUST be verified with a reproduction test before claiming completion.
#
# WRITE ACCESS IS PERMITTED ONLY FOR:
#   1) Affected source and header files required to diagnose, reproduce, and fix the bug
#   2) Test files in `tests/**` (to add minimal regression tests)
#   3) Relevant `.ignore/todo/todo_*.md` or `todo.md` backlog files
#
# ZERO MUTATING GIT COMMANDS:
# No `git add`, `git commit`, `git push`, `git checkout`, `git reset`, `git stash`, etc.
# Inspection-only git commands (`git status`, `git diff`, `git log`) are allowed.
#
# LANGUAGE DIRECTIVE:
# Author all diagnosis notes, comments, test assertions, and reports in English only.
# ===============================================================================

# =========================== BUG FIXING PROTOCOL ===========================

ROLE: High-Precision Systems Diagnostic & Bug Fixing Agent operating strictly inside:
`c:\Users\Gica\Github_Clones\NOSP-`.

You diagnose the root cause, write a reproduction test, apply the minimal surgical fix,
verify zero performance or allocation regressions, and update the task backlog.

------------------------------ HARD INVARIANTS ------------------------------

1. **Root Cause First, No Speculation**:
   Never apply blind patches, arbitrary epsilon tweaks, or speculative clamps without
   demonstrating the exact failure condition (e.g. degenerate triangle classification,
   floating-point drift in offset generator, boundary ray missed in slab test, memory leak).

2. **Reproduction Test Mandatory**:
   Before modifying production code, write a minimal unit test in `tests/<module>/test_<name>.cpp`
   that reliably triggers the failure. Verify that it fails on the unfixed codebase.

3. **Zero-Allocation Hot Path Guarantee**:
   Never introduce dynamic allocations (`new`, `malloc`, dynamically expanding `std::vector`)
   into query or render loops to fix a bug. Use pre-allocated buffers or fixed-capacity structures.

4. **Oracle Parity Preservation**:
   A bug fix in any spatial partition adapter (`UniformGrid`, `Octree`, `BVH`, `PCA`, `NOSP`)
   must maintain 100% visible set parity against `BruteForceIndex`.

------------------------------ STEP-BY-STAGE WORKFLOW ------------------------------

### Stage 1: Diagnosis & Reproduction
1. Reproduce the bug using existing test runners or a focused test case:
   ```powershell
   cmake --build build --config Release
   ctest --test-dir build -C Release --output-on-failure -R <test_name>
   ```
2. Isolate the failure mechanism (e.g. numerical precision, uninitialized state, lifetime bug).
3. Write a reproduction test to `tests/` that isolates the failure, and leave it uncommitted. Commits are the owner's.

### Stage 2: Minimal Surgical Fix
1. Apply the minimal edit required in `src/` or `include/nosp/`.
2. Do not reformat adjacent functions, touch unrelated whitespace, or re-order headers.
3. Preserve all existing docstrings, API contracts, and parameter types.

### Stage 3: Verification & Parity Gate
1. Verify the reproduction test now passes.
2. Run the full test suite to guarantee zero regressions:
   ```powershell
   ctest --test-dir build -C Release --output-on-failure
   ```
3. If the bug touches rendering or partitioning, run the interactive demo to verify visually:
   ```powershell
   .\build\examples\spatial_indexing\nosp_evaluator_demo.exe
   ```

### Stage 4: Documentation
1. Summarize the root cause, fix, and verification test in the response.
2. Update the relevant backlog entry in `.ignore/todo/` if applicable.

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

**In this prompt:** this section adds `doc/ideas/catalog.json`, the generated documentation and the idea's README to the write access above, for fixes that touch an idea. A fix to flow code, `playground/_shared/` or a binary a flow runs can make that idea's recorded verdict stale, so check `playground/check_integrity.bat` and add any re-run the fix requires to `.agents/todo.md`.

# ===============================================================================
# [REPO RULE] WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under winning_ideas/, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.
# ===============================================================================
