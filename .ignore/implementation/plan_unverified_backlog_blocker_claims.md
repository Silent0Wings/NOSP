# Implementation Plan: Unverified Backlog Blocker Claims

**Feature Name:** `unverified-backlog-blocker-claims`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/todo/todo.md` (master tracker — `Blocked:` / "not evaluable" notes)
- `.ignore/todo/todo_camera_rig.md`, `.ignore/todo/todo_spatial_splitting.md`, `.ignore/todo/todo_models_ml.md`, `.ignore/todo/todo_raylib_integration.md`, `.ignore/todo/todo_benchmarking.md` (sub-category mirrors)
- `.ignore/implementation/` (all `plan_*.md` — status lines carrying blocker language)
**Architectural References:**
- Backlog entry: `unverified-backlog-blocker-claims` in `.ignore/todo/todo.md`
- Related entry this concretely instances: `partition-gizmo-vs-visualizer-name-collision` in `.ignore/todo/todo_raylib_integration.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
Backlog entries asserted a blocker that did not exist, and the false claim survived long enough to be quoted as fact. The canonical case: two entries asserted "there is no `.obj` asset" while eight demo binaries loaded that exact file (`external/3d/bunny.obj.txt`). A `Blocked:` note that cannot be re-checked is a trust hazard — the backlog is the repository's source of truth for what is finished and what is stuck, and an unverifiable blocker silently freezes work behind a non-existent wall.

### 1.2 Scope
- Audit every remaining `Blocked:` / "not evaluable" / blocked-flavored note in `.ignore/todo/*.md` and `.ignore/implementation/*.md` against the actual filesystem (`audit-blocked-notes`).
- Establish the probe-command rule: a `Blocked:` note must record the command that demonstrated the blocker, so the next reader can re-runs it instead of trusting it (`require-the-probe-command`).

### 1.3 Non-Goals
- No grading, no checkbox flips, no plan rewriting beyond removing/correcting the false blocker language itself.
- No production code, no scripts — this is a documentation-integrity pass over `.ignore/`.
- Not a re-litigation of already-corrected claims: the bunny `Blocked:` note was already removed and replaced with a **Correction** paragraph; those corrections stay.

## 2. Architectural Principles & Golden Rules
- **Probe, don't assert:** every blocker claim carries the exact command whose output demonstrates it — re-runnable by the next reader.
- **Filesystem is the arbiter:** a claim about what exists or is missing is settled by a read/glob/grep, never by memory (the bunny lesson).
- **English only, reference hygiene:** corrections cite only paths that exist — the reference checker counts broken references.
- **Corrections are additive:** false claims get struck and, where the record matters, replaced with a **Correction:** note explaining what was wrong (existing convention, e.g. `todo.md` line ~546).

## 3. Already-Implemented / Baseline State
- The canonical false claim is already remediated: `todo.md` and `todo_spatial_splitting.md` each carry a **Correction:** note ("the previous '**Blocked:** … there is no `.obj` asset' note was factually wrong and has been removed"), and `.ignore/implementation/plan_mesh_asset_pipeline.md` + `.ignore/implementation/plan_view_aligned_depth_slicing.md` document the same correction with the true state (`external/3d/bunny.obj.txt`, 2,503 vertices / 4,968 triangles, measured −4.13%).
- Current sweep (baseline for Stage 1): grep for `Blocked:|not evaluable|blocked` across `.ignore/todo/*.md` and `.ignore/implementation/*.md` finds the two Correction notes, the entry's own sub-task text, the two corrected plan-status paragraphs, plus a non-claim use in `.ignore/implementation/plan_dataset_version_mismatch_skips_instead_of_failing.md` ("an absent gitignored file cannot be evaluated" — a design principle, not a blocker). The full audit must re-run this sweep at execution time and read each hit in context.
- No `Blocked:` note currently in the tree carries a probe command — the rule does not exist yet in written form anywhere.

## 4. Staged Implementation Breakdown

### Stage 1: Inventory & Verification
- **Stage 1, Item 1:** (`audit-blocked-notes`) Sweep `.ignore/todo/*.md` and `.ignore/implementation/*.md` for blocker language: `Blocked:`, `not evaluable`, `cannot be evaluated`, `blocked on`, `missing`, `does not exist`, `no .obj/.onnx/.csv asset` — dump every hit with file:line into a working list (scratch, delete after the pass).
- **Stage 1, Item 2:** For each hit, verify the claim against the filesystem with a fresh probe (read/glob/grep the named path or precondition): classify each as (a) still true, (b) false — strike it, (c) already corrected — leave alone, (d) not a claim (design text) — leave alone.

### Stage 2: Remediation & The Probe Rule
- **Stage 2, Item 1:** For every (a) still-true blocker, rewrite the note so it embeds the reproducible probe command and its observed output, e.g. `Blocked: <claim> (probe: <command> → <output, date>)`.
- **Stage 2, Item 2:** For every (b) false blocker, strike it; where the entry's history makes the strike confusing, add a **Correction:** note in the existing convention stating what was claimed, what is true, and the probe that proves it.
- **Stage 2, Item 3:** (`require-the-probe-command`) Write the rule itself into the entry's `Done when` context as the standing convention — one sentence: "a `Blocked:` note must record the command that demonstrated the blocker" — and apply it going forward to every future `Blocked:` note.

### Stage 3: Verification
- **Stage 3, Item 1:** Re-run the Stage 1 sweep; every remaining `Blocked:`/"not evaluable" note either embeds a reproducible probe command or is a **Correction:** record of a removed claim. Zero unverified blocker assertions remain.
- **Stage 3, Item 2:** Re-run each embedded probe command once to confirm the recorded output still reproduces (drift check).

## 5. Definite Acceptance Criteria
1. Every `Blocked:` note in the backlog cites a reproducible command, or is removed (`Done when`).
2. The Stage 1 sweep produced a hit list, every hit was classified, and the final sweep shows zero unverified blocker assertions across `.ignore/todo/*.md` and `.ignore/implementation/*.md`.
3. Every probe command recorded in a note re-runs successfully at Stage 3 and reproduces the recorded output.
4. Previously-corrected records (bunny Correction notes, corrected plan status lines) are intact — the pass removes false claims, never the corrections that document them.
5. No file outside `.ignore/` is touched; no entry body, grade, or checkbox is altered other than the blocker-language edits themselves.
