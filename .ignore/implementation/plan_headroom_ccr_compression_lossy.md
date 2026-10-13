# Implementation Plan: Lossy Headroom CCR Retrieval (Fabricated Content)

**Feature Name:** `headroom-ccr-compression-lossy`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `.ignore/todo/todo.md` (tracker entry — evidence index and closure notes; harness findings are tracked here per "all findings recorded in tracker")
- DeepSeek Harness tooling (external to this repository — the defect and its report live upstream; no NOSP production file is a fix target)
**Architectural References:**
- Backlog entry: `headroom-ccr-compression-lossy` in `.ignore/todo/todo.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`headroom_retrieve()` returned content for `src/render/ViewerPresets.cpp` that contains symbols which do not exist in the file (`SplitPlaneFromContext`, `m_context.model`, `decompositionMode`, `captureHotkey`), and a compressed grep dropped matches during `nosp_viewer_presets_demo` development. Lossy round-trips are worse than no compression: a reader who trusts the retrieved text inherits fabricated API surface and silently incomplete search results — the exact failure class `unverified-backlog-blocker-claims` exists to prevent.

### 1.2 Scope
- Package a minimal, reproducible defect report (content id + fabricated-symbol diff + dropped-match evidence) and file it with the DeepSeek Harness maintainers.
- Keep and formalize the in-repo workaround: re-verify retrieved/compressed content with small fresh reads/greps before relying on it.
- Record closure state on the tracker entry.

### 1.3 Non-Goals
- No NOSP code changes — the defect is harness-side; no production file depends on `headroom_retrieve()`.
- No attempt to patch the harness from inside this repository (separate codebase, separate change process).

## 2. Architectural Principles & Golden Rules
- **Verify before trusting:** every retrieved or compressed passage that will drive a code decision is re-confirmed with a fresh targeted read/grep.
- **Findings recorded in tracker:** the entry in `.ignore/todo/todo.md` is the durable index; the upstream report is the deliverable.
- **Evidence over assertion:** the report ships the exact content id, the ratio, and a symbol-level diff — the bunny-claim lesson (`unverified-backlog-blocker-claims`).

## 3. Already-Implemented / Baseline State
- The four fabricated symbols are verified absent from the working tree: repo-wide grep for `SplitPlaneFromContext`, `m_context.model`, `decompositionMode`, `captureHotkey` returns 0 matches.
- `src/render/ViewerPresets.cpp` real API surface is `ViewerController::HandleGlobalInput()` / `Update()` / preset classes — documented in `.ignore/implementation/plan_viewer_presets_api_defects.md`.
- The workaround sub-task (`keep-verification-workaround`) was already exercised successfully throughout the session that found the defect; it is practice, not code.
- Sibling entry `headroom-compression-roundtrip-overhead` covers the complementary CCR behaviour (near-zero compression ratio); both are to be triaged together upstream.

## 4. Staged Implementation Breakdown

### Stage 1: Reproduction Package
- **Stage 1, Item 1:** (`report-harness-defect`, evidence) Assemble the repro block: the content id that produced fabricated content, the compression ratio reported in the hint, and a two-column diff — fabricated symbols vs. the real symbols confirmed by a fresh small read of `src/render/ViewerPresets.cpp`.
- **Stage 1, Item 2:** Re-run one compressed-grep case (search a symbol known to exist plus one known not to exist) and record whether matches are dropped or attributed — turns the anecdote into a second reproducible symptom.

### Stage 2: Upstream Filing
- **Stage 2, Item 1:** (`report-harness-defect`) File the report to the DeepSeek Harness maintainers with both symptoms (fabricated retrieval, dropped compressed-grep matches) and the Stage 1 evidence; capture the issue identifier/link.
- **Stage 2, Item 2:** Record the identifier plus a one-line status on the tracker entry in `.ignore/todo/todo.md` (execution phase) so closure is checkable without re-reading the conversation.

### Stage 3: Workaround Discipline & Closure
- **Stage 3, Item 1:** (`keep-verification-workaround`) Write the workaround as an explicit Note on the tracker entry: "re-verify retrieved/compressed content with a small fresh read/grep before relying on it; line numbers past EOF are a tell" — shared with `headroom-grep-misattribution`.
- **Stage 3, Item 2:** Confirm no NOSP source symbol originates from retrieved text: grep the four fabricated symbols across the repository (expected: 0 matches, including tests).

## 5. Definite Acceptance Criteria
1. A filed upstream report exists whose id/link is recorded on the tracker entry, containing content id, ratio, and the symbol-level diff (`Done when`, part 1: defect formally acknowledged upstream).
2. The fabricated-symbol grep returns 0 repository-wide at closure, i.e. no NOSP code depends on `headroom_retrieve()` output (`Done when`, part 2).
3. The tracker entry carries the written workaround Note and the report identifier — closure is verifiable by a third reader without conversation context.
4. The entry may only be marked complete if either (a) an upstream fix round-trips faithfully is confirmed by re-running the Stage 1 repro, or (b) acknowledgment is recorded.
