# Implementation Plan: Remove the Stray Write-Probe File from `.agents/`

**Feature Name:** `agent-stray-probe-file`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `.agents/plan_prompt.md.bak-probe-DELETE-ME` (delete — contains only the word "probe")
- `.agents/` (directory listing verification only)
**Architectural References:**
- Backlog entry: `agent-stray-probe-file` in `.ignore/todo/todo.md`
- Victim file's owner: `.agents/plan_prompt.md` (the real directive the probe file mimics)
- Pattern instances: `repo-root-artifact-cleanup` (closed), `stray-build-artefact-cleanup` (open) — stray-file record-then-remove convention

---

## 1. Problem Statement & Scope

### 1.1 Problem
A research subagent created `.agents/plan_prompt.md.bak-probe-DELETE-ME` to test its write access, then could not delete it (its own read-only brief plus the session's file-operation gate rejected every deletion form). The file sits beside the real `.agents/plan_prompt.md` directive with a `.bak-` style suffix, so it reads like a backup of a live directive file. It is also a concrete instance of `subagent-writes-outside-its-brief`.

### 1.2 Goals
- The file is gone (entry's `Done when`: "the file is gone").
- No `.agents/` file is harmed in the removal — especially not `.agents/plan_prompt.md`.

### 1.3 Non-Goals
- No general subagent write-access policy work (tracked by `subagent-writes-outside-its-brief`).
- No broad `*.bak*` cleanup sweep across the repository — the entry explicitly warns such a glob could catch innocent files; this entry removes exactly one path.
- No changes to `.agents/plan_prompt.md` itself.

## 2. Architectural Principles & Golden Rules
- **Exact-path deletion:** delete `.agents/plan_prompt.md.bak-probe-DELETE-ME` literally; never a glob, never a directory-wide `.bak` sweep (sub-task's explicit hazard).
- **Verify identity before delete:** confirm the target exists, is the probe (content is the single word `probe`), and is NOT the real directive — then delete.
- **No mutating git commands** under any circumstance (Plan Prompt HARD CONSTRAINTS).
- **Record-then-remove convention:** same pattern as `repo-root-artifact-cleanup` and `delete-smoke-run-scratch`.

## 3. Already-Implemented / Baseline State
- The probe file exists at `.agents/plan_prompt.md.bak-probe-DELETE-ME`; content: the single word `probe`.
- The real directive `.agents/plan_prompt.md` lives in the same directory — the proximity is the hazard.
- Prior deletion attempts failed on the session's file-operation gate (approval prompts may be disabled — the plan must note that a gated session defers the delete rather than forcing it).
- Precedent: `repo-root-artifact-cleanup` removed `.dsh_tmp_check.obj` by exact path and closed with "the repository root contains no loose build artifacts".

## 4. Staged Implementation Breakdown

### Stage 1: Identity Check (Read-Only)
- **Stage 1, Item 1:** Confirm the target path exists exactly (test-path on the full literal path — `.agents/plan_prompt.md.bak-probe-DELETE-ME`).
- **Stage 1, Item 2:** Verify identity: read the file — content must be `probe` (or trivially non-directive); verify `.agents/plan_prompt.md` still exists and is untouched.
- **Stage 1, Item 3:** List any OTHER `.bak*`/`*DELETE-ME*` files under `.agents/` for awareness — report them, do not delete them (out of scope).

### Stage 2: Deletion
- **Stage 2, Item 1 (`delete-the-probe-file`):** Delete the exact literal path. If the session's file-operation gate rejects deletion, stop and hand the exact path to a session with delete rights — do not attempt alternate deletion routes, and leave the entry open (this is what the Note records happened before).
- **Stage 2, Item 2:** Re-check: probe path gone, `.agents/plan_prompt.md` present and content-identical (read it once after deletion to prove no collateral edit).

### Stage 3: Verification
- **Stage 3, Item 1:** Directory listing of `.agents/` — no `*DELETE-ME*`, no `.bak-probe` entries remain.
- **Stage 3, Item 2:** `git status --porcelain` read-only check (NO mutating git commands) — the only pending change related to this entry is the probe's removal; `plan_prompt.md` shows no modification.
- **Stage 3, Item 3:** Entry `Done when`: the file is gone — close the backlog entry and tick the `delete-the-probe-file` sub-task in the execution pass.

## 5. Definite Acceptance Criteria
1. `.agents/plan_prompt.md.bak-probe-DELETE-ME` no longer exists.
2. `.agents/plan_prompt.md` is present and unmodified (content check before and after).
3. No other file under `.agents/` was created, renamed, or deleted by this entry (no glob deletions).
4. No mutating git commands were run at any point.
5. Backlog entry and its sub-task are ticked only after Stage 3, Item 1 passes.
