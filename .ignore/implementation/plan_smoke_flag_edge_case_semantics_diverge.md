# Implementation Plan: Unified `--smoke` Edge-Case Semantics Across All Demos

**Feature Name:** `smoke-flag-edge-case-semantics-diverge`
**Plan Status:** 🟢 Completed
**Target Files:**
- `src/render/InstancedRendererDemo.cpp` (hard-fails on negative values; accepts `--smoke 0` → zero frames yet prints `SMOKE OK`)
- `src/render/ViewerPresetsDemo.cpp` (silently clamps `< 3` up to 3)
- `src/*/*Demo.cpp` (the remaining demos sharing the common `--smoke` parse — audit surface, all 16 targets)
**Architectural References:**
- Backlog entry: `smoke-flag-edge-case-semantics-diverge` in `.ignore/todo/todo.md`
- Smoke/verification convention: `.ignore/implementation/plan_feature_example_demos.md` (stage 3 verification step)
- C++20 demo conventions: `.agents/AGENTS.md` (nosp namespaces, zero-alloc render loops)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The shared `--smoke` parse clamps any non-positive value to 1 frame, but `InstancedRendererDemo` hard-fails on negative values and accepts `--smoke 0`, rendering ZERO frames while still printing `SMOKE OK` — a vacuous green smoke run that can never detect a defect. `ViewerPresetsDemo` silently clamps `< 3` up to 3. Edge semantics (`0`, negative, non-numeric) therefore differ per demo, so "the smoke suite passed" means something different for each target.

### 1.2 Goals
- `--smoke <frames>` behaves identically in all 16 demos for `0`, negative, and non-numeric input.
- No invocation prints `SMOKE OK` after running zero frames.
- The one deliberate specialization (`ViewerPresetsDemo`'s min-3) is documented as deliberate, not silent.

### 1.3 Non-Goals
- No restructuring of the shared parse helper into a new library (YAGNI — align the two divergent demos, not the whole flag system).
- No changes to non-smoke CLI behavior or frame budgets for valid values.
- Planning mode: no production code written until the composite execute prompt unlocks it.

## 2. Architectural Principles & Golden Rules
- **One convention:** non-positive / non-numeric `--smoke` → 1 frame (matches the shared convention), applied everywhere.
- **No vacuous green:** `SMOKE OK` may only follow ≥ 1 rendered frame.
- **Fail loud, not silent:** clamps are fine; silent *semantics* differences are not — a specialization must say so in its usage comment.
- **Zero-alloc render loops** and existing demo structure preserved (`.agents/AGENTS.md`).

## 3. Already-Implemented / Baseline State
- Shared `--smoke` parse already clamps non-positive values to 1 frame — that is the reference behavior.
- 16 demos build as smoke targets; `plan_feature_example_demos.md` stage 3 defines the verification claim this entry must make honest (`<target> --smoke 30` → exit 0 + `SMOKE OK`).
- `InstancedRendererDemo`: divergence lives in its `Options::ok` path (negative → hard fail; `0` → accepted).
- `ViewerPresetsDemo`: min-3 clamp is arguably desirable (the demo needs ≥ 3 frames to exercise preset cycling) but is currently undocumented.

## 4. Staged Implementation Breakdown

### Stage 1: Contract & Audit
- **Stage 1, Item 1:** Record the decided rule in this plan's Execution Status: *non-positive / non-numeric → 1 frame; `SMOKE OK` only after ≥ 1 frame; `ViewerPresetsDemo` keeps min-3 as a documented specialization.*
- **Stage 1, Item 2:** Audit all 16 `*Demo.cpp` `--smoke` parse paths (grep `smoke`) and list every divergent handling of `0`, negative, and non-numeric values — the audit list becomes the Stage 2 worklist.
- **Stage 1, Item 3:** Confirm no demo legitimately needs "render zero frames" (none expected; flag any claim otherwise to the user per STEP 0 ambiguity resolution).

### Stage 2: Implementation
- **Stage 2, Item 1 (`unify-edge-parse`):** Apply the rule to `InstancedRendererDemo`'s `Options::ok` path — negative/non-numeric no longer hard-fail, `0` clamps to 1 frame, matching the shared convention.
- **Stage 2, Item 2:** Keep `ViewerPresetsDemo`'s min-3 clamp but document it as a deliberate specialization in its usage comment (why 3: preset cycling needs it), so the divergence is named, not silent.
- **Stage 2, Item 3:** Apply the shared rule to any other divergent demo found in Stage 1, Item 2.
- **Stage 2, Item 4:** Ensure `SMOKE OK` is printed only after at least one frame has rendered in every touched demo.

### Stage 3: Verification
- **Stage 3, Item 1:** For every demo: `--smoke 0`, `--smoke -5`, `--smoke abc` each run ≥ 1 frame and exit 0; no output contains `SMOKE OK` after zero frames.
- **Stage 3, Item 2:** Valid-value smoke (`--smoke 30`) unchanged: exit 0 + `SMOKE OK` on all 16 targets.
- **Stage 3, Item 3:** Build all touched demos with zero warnings; record the audit note (the decided rule) in this plan file as the entry's `Done when` requires.

## 5. Definite Acceptance Criteria
1. `--smoke 0`, `--smoke -5`, `--smoke abc` all run at least 1 frame in every demo.
2. No demo prints `SMOKE OK` after running zero frames.
3. `ViewerPresetsDemo`'s min-3 behavior survives and is explicitly documented as deliberate.
4. All 16 smoke targets build warning-free and valid `--smoke 30` runs are unaffected.
5. The audit note recording the single agreed rule exists in this plan file (entry `Done when`).
