# Audit: viewerpresets-orbit-adapter-unification (M1)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.
> - **Case 2: Verdict GOOD (Minor / Optional Improvements)**
>   - *Action*: Core code is safe and operational. Review non-blocking suggestions in *Needs Work* or *Out of Scope* only if user requests polish.
> - **Case 3: Verdict MEDIUM / NEEDS WORK (Gaps or Bugs Present)**
>   - *Action*: Functional gaps or bugs exist. Execute the numbered steps in **Prioritized Action List** in order, re-run tests, and update the audit.
> - **Case 4: Verdict BAD (Broken or Misaligned Implementation)**
>   - *Action*: Implementation contradicts spec or has critical flaws. **Halt dependent work.** Resolve critical items in **Prioritized Action List** immediately.
> - **Case 5: Verification Blocked / Incomplete (Environment / Tool Limit)**
>   - *Action*: Static read complete but runtime unverified. Inspect **Assumptions & Limits**, resolve build/test environment, execute verification, and re-audit.

- **Date:** 2026-10-07 22:59:48 (local clock).
- **Scope:** the sub-agent `22ee3581-…` (xiaomi, effort 3) and coordinator changes for M1:
  - `include/nosp/render/example/SceneDrawMath.hpp` (`YawOrigin`, `OrbitCameraPosition`);
  - `include/nosp/render/example/SceneDraw.hpp` (`ApplyOrbitCamera` made header-inline, `OrbitStateFromCamera(camera, origin)`);
  - `src/render/example/SceneDraw.cpp`;
  - `src/render/ViewerPresetsDemo.cpp`, and `src/render/ViewpointRadarDemo.cpp` (scope expanded by the coordinator, documented in plan §7);
  - `tests/render/test_scene_draw_math.cpp`, `tests/lint/test_demo_helper_duplication.py`;
  - plan and todo bookkeeping.
- **Target/Oracle:** `.ignore/implementation/plan_viewerpresets_orbit_adapter_unification.md` (§1.2, §5 HTP, §6); the todo entry.
- **Method:**
  - read the changed code and the HEAD version of the deleted writer;
  - targeted rebuild of the affected targets (exit 0);
  - the 7 cited CTests: **7/7 pass on freshly linked binaries**;
  - ViewerPresets `--smoke 30 --smoke-shot` compared with `cmp` against the pre-migration `base/viewerpresets.png`: **byte-identical**.
- **Overall verdict:** **GOOD** (minor items)
- **Alignment score:** **100 %** (8 met, 0 partial, 0 missed of 8)

## Summary
- **What it does:** the private +X camera writer is gone from ViewerPresets, and from ViewpointRadar too, a second writer the earlier audit had missed. Both now use the shared `OrbitCameraPosition` / `ApplyOrbitCamera` with a declared `YawOrigin::PlusX`, so `yawRad` always states its origin.
- **Bit-exactness is real:** the +X branch keeps the legacy operand order (`(d·cos p)·cos y`), a 10,000-state `==` test against a verbatim copy of the deleted writer passes, and the demo's pixels match the pre-migration baseline byte for byte.
- **The lint now covers `ApplyOrbit*`,** and a seeded violation is caught.
- **Remaining items are minor:**
  - ViewpointRadar still owns a private mouse-input handler under a name the lint does not check;
  - the full repository build is currently broken by unrelated in-progress edits elsewhere.

## Requirements Traceability
| ID | Requirement | Verdict | Evidence |
|----|-------------|---------|----------|
| R1 | `YawOrigin {PlusZ, PlusX}` on `OrbitCameraState`, default `PlusZ` | MET | `SceneDrawMath.hpp:184-199` |
| R2 | +X branch bit-exact in the legacy operand order | MET | `SceneDrawMath.hpp:213-226`; `TestYawOriginPlusXParity` (10,000 states, `==`) |
| R3 | `OrbitStateFromCamera` inverse honours the origin | MET | `SceneDraw.cpp:130-147`; round-trip check, yaw error < 1e-5 |
| R4 | ViewerPresets: private `ApplyOrbit` deleted; shared call used | MET | HEAD `ViewerPresetsDemo.cpp:138-148` removed; `:141` sets `PlusX` |
| R5 | Lint names include `ApplyOrbit*`; seeded violation caught; allowlist empty | MET | `test_demo_helper_duplication.py:39-50, 100-119`; `demo_helper_duplication(_selftest)` pass |
| R6 | ViewerPresets pixels unchanged | MET | `cmp` against `base/viewerpresets.png`: identical (Verified) |
| R7 | `smoke_nosp_viewer_presets_demo` passes | MET | passed (fresh binary) |
| R8 | +Z behaviour unchanged for every other caller | MET | the default stays `PlusZ` and the +Z branch is unchanged (`SceneDrawMath.hpp:227-230`); `scene_draw_math` legacy-parity grid still passes |

## Findings

### Bugs
None found.

### Needs Work
#### W1 [Low] ViewpointRadar keeps a private mouse-orbit handler the lint cannot see — `src/render/ViewpointRadarDemo.cpp` (`HandleCameraInput`: `orbit.yawRad -= delta.x * kDragSensitivity`, …)
- **Gap:** the camera *writer* was unified, but the *input* math is still a private copy. The lint is name-based (`HandleMouseOrbit`, …), so `HandleCameraInput` passes.
- **Work required:** route it through `ApplyOrbitInput` with a profile matching its constants (`kDragSensitivity`, `kPitchClamp = 1.45`, `kZoomStep`, `kMinCamDist`/`kMaxCamDist`), or add `Handle\w*CameraInput` to the lint names.

#### W2 [Low] `OrbitCameraPosition` applies `ClampOrbitPitch` (±85°) in the +X branch — `SceneDrawMath.hpp:214`
- **Gap:** the deleted writers used the raw pitch. Bit-exactness holds only because both demos clamp their own pitch to ±1.4 / ±1.45 rad, which is inside ±85°. A future +X caller that allows pitch > 85° would be silently clamped. This is documented in the test, but not at the function.
- **Work required:** one line in the doc comment stating the clamp applies to both origins.

### Out of Scope / Misaligned
#### M1 Scope expansion to ViewpointRadarDemo — `src/render/ViewpointRadarDemo.cpp`
- **Why:** outside the plan's target files. It was required by the plan's own HTP G (allowlist empty) once the lint covered `ApplyOrbit*`, and it is documented in plan §7 with safety facts.
- **Action:** **None.** The expansion was justified and recorded.
- **Note:** this demo has no `--smoke-shot`, so its pixel parity rests on the code argument and the oracle test, not on an image comparison.

### Good
- The bit-exact claim is backed three ways: the operand order matches by reading, a 10,000-state `==` oracle test passes, and the real demo frame is byte-identical (checked in this audit).
- The agent found and fixed a second private writer, rather than allowlisting it.
- Deviation D2 (`ApplyOrbitCamera` made header-inline so `nosp_viewpoint_radar_demo` needs no new link dependency) is recorded in the plan.

## Prioritized Action List
1. W1: unify or lint ViewpointRadar's input handler.
2. W2: document the shared pitch clamp.

## Assumptions & Limits
- **Full repository build fails** at the time of this audit, in files unrelated to this task (`OverlayLayout.hpp:473` `kShellRowNames` undeclared; `MeshAssetExample.cpp:38-201` missing `MeshAssetBadgeLines` / `kMeshAssetBadgeW`). This looks like another agent's in-progress overlay work. The verdict rests on a targeted rebuild of this task's 5 targets plus the 7 tests, not on the full suite.
- ViewpointRadar was smoke-tested only (it has no screenshot hook).
- No source or backlog file was modified by the auditor, and no git command was run.
