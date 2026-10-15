# Implementation Plan: PartitionGizmo vs PartitionGizmoVisualizer Name Collision

**Feature Name:** `partition-gizmo-vs-visualizer-name-collision`
**Plan Status:** 🟢 Completed (2026-10-14, see §Execution log)
**Target Files:**
- `include/nosp/render/PartitionGizmo.hpp` (class doc-comment stating role)
- `include/nosp/render/PartitionGizmoVisualizer.hpp` (class doc-comment stating role)
- `.ignore/todo/todo_raylib_integration.md` (backlog claim correction — execution phase only)
**Architectural References:**
- Backlog entry: `partition-gizmo-vs-visualizer-name-collision` in `.ignore/todo/todo_raylib_integration.md`
- Directory map lists only `PartitionGizmoVisualizer.hpp` under render/ (the fuller gizmo arrived later): `.ignore/architectural_solution.md` (include tree, render/ section)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`PartitionGizmo` (`include/nosp/render/PartitionGizmo.hpp`, `src/render/PartitionGizmo.cpp`, 1,159 lines) and `PartitionGizmoVisualizer` (`include/nosp/render/PartitionGizmoVisualizer.hpp`, `src/render/PartitionGizmoVisualizer.cpp`, 340 lines) are two distinct classes with overlapping roles — boxes, split planes, frustum, trajectory — in the same `nosp::render` namespace. The overlap already caused a factual error: the `demo-target-link-audit` sub-task asserted that `nosp_partition_gizmo_demo` "compiles `PartitionGizmo.cpp`", which is false — that target compiles `PartitionGizmoDemo.cpp` + `PartitionGizmoVisualizer.cpp` only (`CMakeLists.txt:738-741`) and was never affected by the link defect; the real defect was confined to `nosp_benchmark_gui_demo` (`CMakeLists.txt:849-864`). The mis-identification nearly caused spatial sources being added to a target that does not need them.

### 1.2 Scope
- Make each class's role unambiguous from its header doc-comment (which is the full-featured gizmo, which the standalone demo visualizer, and which targets compile which TU).
- Correct/confirm the backlog claim in `demo-target-link-audit` with the verified build-graph finding (a concrete instance of `unverified-backlog-blocker-claims`).

### 1.3 Non-Goals
- **No rename in this plan** (scoped assumption): renaming either class touches `PartitionGizmo.cpp` (1,159 lines of definitions), the demo, the viewer presets and the test suite — disproportionate to a Low entry whose `Done when` accepts either documentation or renaming; documentation is the chosen path. A rename can be raised as a separate entry later if doc-comments prove insufficient.
- No merge of the two classes — they serve different targets and link different dependency sets.
- No CMake changes (the link-graph enforcement is `render-demo-link-graph-latent-gap`).

## 2. Architectural Principles & Golden Rules
- **Names carry ownership:** two same-namespace classes with overlapping roles must each state, at the class declaration, what it is and who links it.
- **Verify claims against the build graph:** statements about "which target compiles which TU" are checked against `CMakeLists.txt` before being quoted (the entry's own Targeted Goal; instance of `unverified-backlog-blocker-claims`).
- **Documentation over churn:** the cheapest disambiguation that satisfies `Done when` wins; structural changes need their own entry.
- **Reference hygiene:** backlog corrections cite only paths that exist.

## 3. Already-Implemented / Baseline State
- `PartitionGizmo` class doc (`include/nosp/render/PartitionGizmo.hpp:196-205`) already enumerates its six capabilities (AABBs, hierarchy tiers, oriented axes, split planes, frustum/trajectory, view-depth plane with `[`/`]`/SPACE) — but does not say it is NOT what `nosp_partition_gizmo_demo` runs.
- `PartitionGizmoVisualizer` class doc (`include/nosp/render/PartitionGizmoVisualizer.hpp:58`) is a single line — "Main partition gizmo visualizer class" — with no distinction from `PartitionGizmo` and no mention that it is deliberately self-contained (its only includes: own header, `<algorithm>`, `<cmath>`).
- Build-graph truth: `nosp_partition_gizmo_demo` = `PartitionGizmoDemo.cpp` + `PartitionGizmoVisualizer.cpp` (`CMakeLists.txt:738-741`); `PartitionGizmo.cpp` is compiled only by `nosp_partition_gizmo_tests` (`:523-527`) and `nosp_benchmark_gui_demo` (`:849-864`); `nosp_viewer_presets_demo`/`nosp_viewer_presets_tests` compile the visualizer (`:922-929`, `:1400-1411`).
- The `demo-target-link-audit` note in `.ignore/todo/todo_raylib_integration.md` already carries an inline "**Verified correction**" paragraph stating only `nosp_benchmark_gui_demo` had the defect and that the demo uses the separate visualizer — i.e. the `correct-demo-target-link-audit` sub-task's annotation exists; remaining work is confirming it against `CMakeLists.txt` and closing the sub-task.
- `.ignore/architectural_solution.md`'s include tree lists `PartitionGizmoVisualizer.hpp` but not `PartitionGizmo.hpp` — the doc comment should not contradict reality; no arch-doc edit is required by this entry (noted, not in scope).

## 4. Staged Implementation Breakdown

### Stage 1: Role Statement in Headers
- **Stage 1, Item 1:** (`document-or-rename`, decision) Record the documentation-not-rename decision per §1.3 in the plan's execution status.
- **Stage 1, Item 2:** Expand the `PartitionGizmoVisualizer` class doc-comment (`include/nosp/render/PartitionGizmoVisualizer.hpp:58`): full-featured vs standalone wording — "standalone, self-contained wireframe visualizer used by `nosp_partition_gizmo_demo`, `nosp_viewer_presets_demo` and `nosp_viewer_presets_tests`; links no spatial sources; distinct from `PartitionGizmo` (full-featured gizmo with hierarchy tiers, oriented boxes and the view-depth plane)".
- **Stage 1, Item 3:** Add the mirror sentence to the `PartitionGizmo` class doc-comment (`include/nosp/render/PartitionGizmo.hpp:196-205`): name the TUs that actually compile it (`nosp_partition_gizmo_tests`, `nosp_benchmark_gui_demo`) and state explicitly that `nosp_partition_gizmo_demo` does NOT use this class.

### Stage 2: Backlog Claim Correction
- **Stage 2, Item 1:** (`correct-demo-target-link-audit`) Re-verify the claim against `CMakeLists.txt:738-741` and `:849-864` (demo compiles visualizer only; only `nosp_benchmark_gui_demo` had the link defect), then confirm the existing inline correction in the `demo-target-link-audit` sub-task matches that verification — amend wording only if it does not, and close the sub-task (execution phase, `.ignore/todo/todo_raylib_integration.md`).

### Stage 3: Verification
- **Stage 3, Item 1:** Grep both headers for the role sentences; grep the backlog for any remaining uncorrected assertion that `nosp_partition_gizmo_demo` compiles `PartitionGizmo.cpp` (expected: zero hits outside the explicit correction text).
- **Stage 3, Item 2:** Build (`nosp_partition_gizmo_demo`, `nosp_viewer_presets_tests`) to confirm doc-comment edits are comment-only; run `ctest` — no behavior change expected.

## 5. Definite Acceptance Criteria
1. A reader cannot mistake which class `nosp_partition_gizmo_demo` uses: both headers state their role and their consumers at the class declaration (`Done when`, part 1).
2. The `demo-target-link-audit` claim is corrected/confirmed with the verified finding — only `nosp_benchmark_gui_demo` had the link defect (`Done when`, part 2) — and a grep finds no uncorrected instance of the false claim.
3. Both class doc-comments name their compiling targets, matching `CMakeLists.txt` exactly (no path or target name that does not exist).
4. Build and `ctest` remain green; the change is comment-and-backlog-only (no `.cpp` line altered).

---

## Execution log (2026-10-14, paused)

- **Decision (Stage 1, Item 1):** document, do not rename (per §1.3).
- **Build graph re-verified** by parsing every `add_executable` / `nosp_add_example` block. `PartitionGizmo.cpp` is compiled explicitly by `nosp_partition_gizmo_tests` and `nosp_benchmark_gui_demo`. `PartitionGizmoVisualizer.cpp` is compiled by `nosp_partition_gizmo_demo`, `nosp_viewer_presets_demo` and `nosp_viewer_presets_tests`. **Not in the plan:** both files are also in the `src/render/*.cpp` core glob, so they compile into `nosp_app`, `nosp_benchmark`, `nosp_view_depth_ab` and `nosp_headroom_audit_tests` too. The comments say "plus the core-glob consumers". `PartitionGizmoVisualizer.cpp` includes only its own header, `<algorithm>` and `<cmath>`; `PartitionGizmoDemo.cpp` includes `MeshSplitter.hpp` but never `PartitionGizmo.hpp`.
- [x] `role-comments`: `PartitionGizmoVisualizer.hpp` (class doc) and `PartitionGizmo.hpp` (class doc, including the sentence "nosp_partition_gizmo_demo does NOT use this class"). Comment-only; the build after the edit was green.
- [x] `doc-vs-cmake-lint`: `tests/lint/test_gizmo_role_comments.py`, registered as CTest `gizmo_role_comments_lint` (label `lint`). 3/3 pass when run directly: both directions (documented ⊆ actual and actual ⊆ documented), the disclaimer sentence, and a seeded target rename caught twice. Not yet run through ctest.
- [x] `correct-demo-target-link-audit`: the inline "Verified correction" on `demo-target-link-audit` matches the re-verified graph; no wording change was needed.
- [x] `arch-doc-gap-note`: added `gizmo-include-tree-gap` under `spec-contract-reconciliation` (todo.md); spec not edited.
- Stage 3, Item 2: build green after the comment edits; `gizmo_role_comments_lint` passes through ctest.
