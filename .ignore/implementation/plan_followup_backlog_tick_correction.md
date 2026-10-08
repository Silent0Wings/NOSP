# Implementation Plan: Correct the premature ticks on the 2026-10-07 follow-up entries

**Feature Name:** `followup-backlog-tick-correction`
**Plan Status:** 🟢 Completed (2026-10-07 — Stages 1–3 applied; see the todo.md Result)
**Opened:** 2026-10-07 from audit `audits/audit_20261007-123036_...` **W3**.

**Target Files:** `.ignore/todo/todo.md` (follow-ups block + `test-scene-generator` + two cross-links), `.ignore/todo/todo_raylib_integration.md` (mirrors), the four `plan_*.md` status lines.

**Architectural References:** `plan_section_i_examples_closure_gate.md` Golden Rule 1 (a tick needs fresh, cited evidence); the user's standing rule "claims only at measured scope".

---

## 1. Problem Statement & Scope

### 1.1 Problem (verified 2026-10-07)
- **Parents ticked with sub-tasks open:** `demo-scenedraw-helper-migration`, `invariant-not-applicable-status`, `example-hud-overlay-layout` and `neural-index-demo-bunny-instances` are `[x]` in todo.md and the mirror, while **all** their sub-task boxes are `[ ]`. None has a dated Result or Evidence line.
- **HUD Done-when unmet:** `example-hud-overlay-layout` is ticked although its Done-when ("no text is cut mid-glyph, and the reviewed snapshots confirm it") is unmet (audit W1, W2, B1).
- **Dependency not recorded:** `test-scene-generator` was implemented as a dependency but its entry is untouched.
- **Cross-links not updated:** `pipeline-stage-examples` → `migrate-existing-demos-to-scenedraw` and `neural-index-real-predictor` → `demo-on-bunny-instances`.
- **Evidence only in agent logs:** the P2 vacuous-pass inventory and the P/F/A table exist only in `.ignore/agent_patches/logs/agent_invariant_na.log` (UTF-16).

### 1.2 Scope
A bookkeeping pass. Each tick is re-derived from a fresh run, or reverted. No code changes.

## 2. Golden Rules
- A box is `[x]` only if its evidence was re-run in this pass, with the command and result written beside it.
- Open findings keep their box open and name the follow-up entry.

## 3. Baseline (measured 2026-10-07)
- Release build exit 0.
- Full `ctest -j 8`: 115/115 in a clean run (timing flakes are tracked by `perf-budget-tests-serial`).
- Audit verdicts per requirement are in the audit's traceability table (R1–R35).

## 4. Staged Implementation
**Stage 1, Item 1: Evidence table**, with rows taken from the audit:

| Entry → sub-task | Tick if | Else blocked by |
|---|---|---|
| scenedraw → `smoke-shot-baseline` | fresh smoke-shot run | `scenedraw-parity-evidence-correction` (baseline order) |
| → `orbit-input-profile`, `drifted-overloads`, `migrate-12-demos` | `scene_draw_math`, 12 `smoke_*`, plan grep empty | `viewerpresets-orbit-adapter-unification` for `migrate-12-demos` |
| → `helper-duplication-lint` | `demo_helper_duplication(_selftest)` | — |
| n/a → `tri-state-result`, `verify-output-and-vacuity-rule`, `panel-and-snapshot` | `invariant_panel`, `verify_*`, JSON `"status"` present | — |
| → `vacuous-pass-inventory` | inventory copied into the entry's Result | — |
| → `migrate-vacuous-passes` | — | `e09-held-out-absence-invariant` (B2) |
| HUD → `hud-layout-contract`, `font-width-calibration` | `hud_layout`, `font_calibration` | — |
| → `view-overlay-migration` | — | `hud-overlay-rects-single-source` |
| → `panel-text-fitting` | — | `example-panel-text-fitting` |
| → `layout-review` | — | `hud-overlay-rects-single-source` Stage 3, Item 3 |
| bunny → `window-free-scene-builder`, `demo-migration`, `allowlist-cleanup` | `neural_index_demo_scene`, `smoke_nosp_neural_index_demo`, missing-mesh exit 2 | E row: `neural-index-demo-frame-time-evidence` |

**Stage 2, Item 1:** Apply the table. Untick `example-hud-overlay-layout` (todo.md and mirror) and set its plan status back to `🟡 In progress`. Untick any other parent whose rows are blocked.
**Stage 2, Item 2:** Add a dated Result block per entry: commands, counts, the corrected parity table, the vacuous-pass inventory and the per-example P/F/A table.
**Stage 2, Item 3:** Update `test-scene-generator` (tick only its sub-tasks backed by `scene_generator`, and add a Result) and both cross-link sub-tasks.
**Stage 3, Item 1:** `node .ignore/scripts/todo-entries.mjs open --file todo.md --stats` parses. Every `[x]` in the block has an Evidence line, checked with grep.

## 5. HTP Test Matrix
| Cat | Check | Assertion |
|---|---|---|
| G | tick discipline | every `[x]` in the follow-ups block has a dated Evidence line with a command |
| I | parser | `todo-entries.mjs` parses; the open count changes only by the intended ticks |
| E | Result blocks | present for 4 entries + `test-scene-generator` |

## 6. Acceptance Criteria
- No ticked box without fresh, cited evidence.
- The HUD entry stays open until its Done-when holds.
- Mirrors and plan statuses agree with todo.md.
