# Implementation Plan: Datagen Smoke-Run Scratch Cleanup (Delete Leftover + Self-Cleaning Smoke Run)

**Feature Name:** `stray-build-artefact-cleanup`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `build/` (scratch dataset left by a datagen CLI smoke run — ~2,800 bytes, delete)
- `src/spatial/DatagenMain.cpp` (make the smoke run delete its own scratch output)
**Architectural References:**
- Backlog entry: `stray-build-artefact-cleanup` in `.ignore/todo/todo.md`
- Sibling pattern: `repo-root-artifact-cleanup` (closed) — stray artefact recorded then removed
- `.agents/AGENTS.md` §Directory Roles (`.ignore/` and `build/` are not homes for datasets; assets live under `assets/`)

---

## 1. Problem Statement & Scope

### 1.1 Problem
A datagen CLI smoke run under `src/spatial/DatagenMain.cpp` wrote a scratch dataset (~2,800 bytes) under the build tree and left it behind. The deleting session could not remove it (the file-operation gate rejected every deletion form), so it was recorded in the tracker instead. The artefact itself is trivial; the defect is that *every* smoke run behaves this way — smoke runs must clean up after themselves, or the build tree slowly accumulates junk that no one owns.

### 1.2 Goals
- No scratch dataset files remain under the build tree.
- Smoke runs clean up after themselves (no manual deletion needed next time).

### 1.3 Non-Goals
- No change to datagen's real output behavior — normal (non-smoke) runs keep writing their datasets where callers expect them.
- No build-system-wide clean targets or gitignore churn beyond what the exact artefact requires.
- Deletion of the leftover happens in the execution phase (planning mode permits only plan/todo writes).

## 2. Architectural Principles & Golden Rules
- **Smoke runs are hermetic:** anything a smoke run writes, it removes — same spirit as `--smoke`'s bounded-frame contract.
- **Exact-path deletion:** remove the known artefact by its exact path (as `repo-root-artifact-cleanup` did); no broad globs over the build tree.
- **RAII/structured cleanup:** the self-cleanup should sit next to the write (scope guard / explicit post-run step), not in a separate teardown path that a future early-return can skip.
- **Build-tree discipline:** `build/` holds build outputs; datasets belong under `assets/`/output dirs (`.agents/AGENTS.md` directory roles).

## 3. Already-Implemented / Baseline State
- The leftover scratch dataset exists under `build/` (~2,800 bytes), path recorded during the session that hit the deletion gate (re-locate by size/name search under `build/` if not in hand).
- `src/spatial/DatagenMain.cpp` has a smoke path that writes scratch output and exits without removing it.
- `repo-root-artifact-cleanup` (closed) is the precedent: stray artefact identified, deleted by exact path, root declared clean.
- File-deletion may be permission-gated in some sessions — the fix must still make future runs self-cleaning, independent of who can delete what.

## 4. Staged Implementation Breakdown

### Stage 1: Locate & Specify
- **Stage 1, Item 1 (`delete-smoke-run-scratch` prep):** Locate the exact leftover path(s) under `build/` (search by the recorded size ~2,800 bytes / datagen naming); record the exact path for the execution phase — no glob deletion.
- **Stage 1, Item 2:** Identify every write the smoke path performs in `DatagenMain.cpp` (output file, any temp/index files) and define the cleanup rule: *the smoke run deletes everything it created, on success and on failure.*
- **Stage 1, Item 3:** Confirm the boundary: real (non-smoke) datagen output behavior is unchanged.

### Stage 2: Implementation
- **Stage 2, Item 1 (`smoke-run-self-cleanup`):** Add self-cleanup to the smoke path in `DatagenMain.cpp` — remove its scratch output as the final step of the run, structured so an early return or error exit still cleans up (guard around the write, or explicit cleanup before every return).
- **Stage 2, Item 2 (`delete-smoke-run-scratch`):** Delete the existing leftover by its exact path from Stage 1, Item 1.
- **Stage 2, Item 3:** If the smoke path prints any output-line about its scratch file, update it to reflect cleanup (no stale "wrote dataset at …" claim for a file that is then removed).

### Stage 3: Verification
- **Stage 3, Item 1:** Run the datagen smoke command; afterward, diff the build tree before/after — zero new files remain (the run is hermetic).
- **Stage 3, Item 2:** Repeat with a deliberately failing smoke run (if injectable) — cleanup still happens.
- **Stage 3, Item 3:** Search the whole build tree for the recorded scratch artefact — none present (`Done when`: no scratch dataset files remain under the build tree).
- **Stage 3, Item 4:** One normal (non-smoke) datagen run still produces its expected output untouched.

## 5. Definite Acceptance Criteria
1. The pre-existing ~2,800-byte scratch dataset is gone from `build/`.
2. Two consecutive smoke runs leave the build tree byte-identical to its pre-run state.
3. Cleanup survives an early/error exit from the smoke path (guarded, not fall-through-only).
4. Non-smoke datagen output behavior is unchanged.
5. Entry `Done when` holds: no scratch dataset files remain under the build tree and smoke runs clean up after themselves.
