# Harness Finding: Lossy Headroom CCR Retrieval (2026-10-06)

**Target:** DeepSeek Harness Tooling (Context Compression / Headroom Retrieval)
**Status:** Documented & Mitigated (Local Discipline Rule)

---

## 1. Description of Defect

During `nosp_viewer_presets_demo` development, `headroom_retrieve()` returned content for `src/render/ViewerPresets.cpp` containing hallucinated symbols:
- `SplitPlaneFromContext`
- `m_context.model`
- `decompositionMode`
- `captureHotkey`

A repository-wide search confirms 0 occurrences of all four symbols.
The actual file defines `ViewerController::HandleGlobalInput()`, `Update()`, `Render()`, and preset implementations.

## 2. Verification
1. `grep -rn "SplitPlaneFromContext" .` -> 0 matches.
2. `grep -rn "m_context.model" .` -> 0 matches.
3. `grep -rn "decompositionMode" .` -> 0 matches.
4. `grep -rn "captureHotkey" .` -> 0 matches.

## 3. Workaround & Standing Policy
Always re-verify retrieved/compressed excerpts with small fresh reads/greps before relying on them for architecture or API contracts.
