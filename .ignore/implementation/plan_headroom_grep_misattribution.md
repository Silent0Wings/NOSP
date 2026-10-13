# Implementation Plan: Misattributed Grep Results from Headroom Compression

**Feature Name:** `headroom-grep-misattribution`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `.ignore/todo/todo_raylib_integration.md` (tracker entry — evidence index and closure note)
- DeepSeek Harness tooling (external to this repository — the grep/compression defect lives upstream; no NOSP production file is a fix target)
**Architectural References:**
- Backlog entry: `headroom-grep-misattribution` in `.ignore/todo/todo_raylib_integration.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
The `grep` tool returned matches attributed to `src/render/PartitionGizmoVisualizer.cpp` at line numbers beyond that file's length (lines 268-382 cited for a 340-line file) containing symbols that exist nowhere in the repository (`gizmo_.SetViewDepthPlane`, `gizmo_.AddBoundingBox`). A subsequent clean grep and a `read` of the file found none of it. The fabrication nearly produced the wrong architectural conclusion — that `PartitionGizmoVisualizer` uses `PartitionGizmo` and depends on the spatial splitter — which would have justified adding spatial sources to render-only targets (see `partition-gizmo-vs-visualizer-name-collision` for how close that came).

### 1.2 Scope
- Package the misattribution as reproducible evidence: fabricated symbols, impossible line numbers, the contradicting clean grep/read, and the true file contents.
- File it upstream alongside the lossy-CCR report (`headroom-ccr-compression-lossy`) as the same class of defect: compressed retrieval/grep output that does not round-trip.
- Record the confirmation discipline on the tracker entry: confirm surprising grep results with `read` before drawing a dependency conclusion.

### 1.3 Non-Goals
- No NOSP code changes — the symbols never existed, so there is nothing to fix in `src/` or `include/nosp/`.
- No change to the harness — external codebase; this plan produces the report, not the fix.

## 2. Architectural Principles & Golden Rules
- **Line numbers past EOF are a tell:** any grep result citing a line beyond the file's length is fabricated until re-verified.
- **Read contradicts grep:** a fresh `read` of the same file is the tie-breaker; dependency conclusions wait for the confirming read.
- **Findings recorded in tracker:** the entry in `.ignore/todo/todo_raylib_integration.md` is the durable index; the upstream report is the deliverable.

## 3. Already-Implemented / Baseline State
- `src/render/PartitionGizmoVisualizer.cpp` is 340 lines (verified) — the cited match range 268-382 exceeds it, and lines 341-382 cannot exist.
- `gizmo_.SetViewDepthPlane` and `gizmo_.AddBoundingBox` return 0 matches repo-wide (verified); `PartitionGizmoVisualizer` has no view-depth API at all (no `ViewDepth` member in `include/nosp/render/PartitionGizmoVisualizer.hpp`), while `SetViewDepthPlane`/`HandleViewDepthKey`/`RenderViewDepthReadout` exist only on `nosp::render::PartitionGizmo` (`include/nosp/render/PartitionGizmo.hpp:297-339`).
- The true split is confirmed by the build graph: `nosp_partition_gizmo_demo` compiles `src/render/PartitionGizmoDemo.cpp` + `src/render/PartitionGizmoVisualizer.cpp` only (`CMakeLists.txt:738-741`), never `PartitionGizmo.cpp`.
- The entry's Note already states the workaround; this plan formalizes evidence + filing, sharing the report anchor with `headroom-ccr-compression-lossy`.

## 4. Staged Implementation Breakdown

### Stage 1: Evidence Package
- **Stage 1, Item 1:** Capture the fabricated-match evidence: the attributed file, the out-of-range line numbers (268-382 vs. actual length 340), the two fabricated symbols, and a repo-wide grep confirming 0 matches for each.
- **Stage 1, Item 2:** Capture the contradicting truth: a fresh `read` excerpt of `src/render/PartitionGizmoVisualizer.cpp` showing its real member set (no `gizmo_` prefix, no view-depth calls) plus the one-line build-graph fact from `CMakeLists.txt:738-741`.

### Stage 2: Upstream Filing
- **Stage 2, Item 1:** File the misattribution to the DeepSeek Harness maintainers alongside the lossy-CCR report from `headroom-ccr-compression-lossy` (same defect family: compressed tool output that does not round-trip); include the near-miss — the wrong dependency conclusion it nearly produced. Capture the issue identifier/link.
- **Stage 2, Item 2:** Record the identifier and status on the tracker entry in `.ignore/todo/todo_raylib_integration.md` (execution phase).

### Stage 3: Discipline Note & Closure
- **Stage 3, Item 1:** Ensure the tracker entry keeps its Note as the standing rule: "Confirm a surprising grep result with `read` before drawing a dependency conclusion" — shared vocabulary with `unverified-backlog-blocker-claims`.
- **Stage 3, Item 2:** Re-run the Stage 1 grep/read pair after any upstream fix to confirm clean round-trip; if not fixed, the entry closes on acknowledgment, with the discipline note remaining as the durable mitigation.

## 5. Definite Acceptance Criteria
1. The evidence block (file, out-of-range lines, fabricated symbols with 0-match greps, contradicting read excerpt, build-graph line) exists on the tracker entry or its linked report.
2. An upstream report id/link is recorded on the entry, filed alongside the lossy-CCR report.
3. No backlog or plan text anywhere asserts that `PartitionGizmoVisualizer` uses `PartitionGizmo` or the spatial splitter; the true relationship (visualizer is self-contained; full `PartitionGizmo` is the view-depth owner) is stated.
4. The read-before-conclusion rule remains written on the entry after closure.
