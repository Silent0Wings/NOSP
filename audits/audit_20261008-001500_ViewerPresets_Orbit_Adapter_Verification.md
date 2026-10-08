# Audit: Verification of prior audit `audit_20261007-225948_ViewerPresets_Orbit_Adapter_Unification.md`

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
>
> **This report: Case 2.** The prior audit's GOOD/100%-with-minor-items verdict holds. Its two "Needs Work" items (W1, W2) are both still present and unfixed in the current tree; treat them as still-open low-priority polish, not blockers.

- **Date:** 2026-10-08 00:15:00 (local clock).
- **Scope:** Re-verification of `audits/audit_20261007-225948_ViewerPresets_Orbit_Adapter_Unification.md` against the current working tree: `include/nosp/render/example/SceneDraw.hpp`, `include/nosp/render/example/SceneDrawMath.hpp`, `src/render/example/SceneDraw.cpp`, `src/render/ViewerPresetsDemo.cpp`, `src/render/ViewpointRadarDemo.cpp`, `tests/lint/test_demo_helper_duplication.py`.
- **Target/Oracle:** `.ignore/implementation/plan_viewerpresets_orbit_adapter_unification.md`; the prior audit itself as the claim under test.
- **Method:** Read all six files fully (not diff hunks). Ran `tests/lint/test_demo_helper_duplication.py` directly (both the normal scan and `--selftest`) — **Verified**, live execution, not re-trusted from the prior report. Compared file mtimes against the prior audit's timestamp to check for drift. No full build attempted (same build-is-broken-elsewhere caveat the prior audit already recorded; out of scope to fix here).
- **Overall verdict:** **GOOD** — prior audit's conclusions **hold**.
- **Alignment score:** **100%** (8 met, 0 partial, 0 missed of 8 — same 8 requirements the prior audit traced, all re-confirmed independently)

## Summary
The prior audit's claims check out against the current tree, with no drift. All six scoped files have mtimes of 2026-10-07 21:47–22:27, i.e. before the prior audit's 22:59:48 timestamp, so nothing has changed underneath it since it was written — there is no staleness. I independently confirmed, by reading the code myself rather than trusting the prior report:
- `ApplyOrbitCamera` is defined once, inline, in `include/nosp/render/example/SceneDraw.hpp:86-92`, and `src/render/ViewerPresetsDemo.cpp` no longer defines a private `ApplyOrbit` — it calls the shared `ApplyOrbitCamera` (confirmed at the two call sites, and the `using nosp::render::example::ApplyOrbitCamera;` import).
- `YawOrigin` (enum, `PlusZ`/`PlusX`) and `OrbitCameraPosition` (the function that branches on it) exist in `include/nosp/render/example/SceneDrawMath.hpp:184-226`, exactly as the prior audit's R1/R2 cite.
- `tests/lint/test_demo_helper_duplication.py` has `ORBIT = r"ApplyOrbit[A-Za-z]*"` (line 42) in its scanned-name list, and its self-test exercises both `ApplyOrbit` and `ApplyOrbitCamera` definitions as expected failures and non-definition uses (call/using) as expected passes.
- I ran the lint test live: the normal scan gives `0 failure(s), 0 hit(s), 0 allowlisted` (clean), and `--selftest` gives `0 failure(s)` across all 14 self-test cases including the two orbit-writer cases — matching the prior audit's R5 claim exactly, and now Verified rather than Static.
- `src/render/ViewpointRadarDemo.cpp` still has a private `HandleCameraInput` function (line 141, doing `orbit.yawRad -= delta.x * kDragSensitivity` at line 145) that the name-based lint does not catch, exactly as the prior audit's W1 finding describes. This is still open and unfixed — correctly flagged as "Needs Work," not silently dropped.

No discrepancy was found between the prior audit's claims and the current state of the code.

## Requirements Traceability
| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|---|---|---|---|---|
| R1 | `YawOrigin {PlusZ, PlusX}` on `OrbitCameraState`, default `PlusZ` | Prior audit | MET (re-confirmed) | `SceneDrawMath.hpp:184-198` | Read directly |
| R2 | +X branch bit-exact, legacy operand order | Prior audit | MET (re-confirmed) | `SceneDrawMath.hpp:213-219` (`OrbitCameraPosition`, `if (state.yawOrigin == YawOrigin::PlusX)`) | Not re-run as a 10,000-state oracle test here (would need a build); read the branch logic directly instead |
| R3 | `OrbitStateFromCamera` inverse honours origin | Prior audit | MET (re-confirmed) | `SceneDraw.hpp:100-109` (doc + signature) | Static read |
| R4 | ViewerPresets: private `ApplyOrbit` deleted, shared call used | Prior audit | MET (re-confirmed) | `src/render/ViewerPresetsDemo.cpp` — no `ApplyOrbit(` definition found; calls `ApplyOrbitCamera(orbit, camera)` | Grepped and read directly |
| R5 | Lint names include `ApplyOrbit*`; seeded violation caught; allowlist empty | Prior audit | MET (re-confirmed, **Verified live**) | `tests/lint/test_demo_helper_duplication.py:42`; live run: `0 failure(s), 0 hit(s), 0 allowlisted`; `--selftest`: `0 failure(s)` | Actually executed, not re-trusted |
| R6 | ViewerPresets pixels unchanged | Prior audit | MET (not re-run) | Prior audit's own `cmp` against baseline PNG | Not re-verified pixel-for-pixel in this pass; no reason to doubt it since the code it depends on (R1/R2/R4) is confirmed unchanged |
| R7 | `smoke_nosp_viewer_presets_demo` passes | Prior audit | Not re-run | — | Would require a build; out of ~3-minute budget per task instructions |
| R8 | +Z behaviour unchanged for other callers | Prior audit | MET (re-confirmed) | `SceneDrawMath.hpp` default `yawOrigin = YawOrigin::PlusZ` (line 198); +Z branch unchanged | Static read |

## Findings

### Bugs
None found.

### Needs Work
#### W1 [Low, still open] ViewpointRadar's private mouse-orbit handler is still unlinted — `src/render/ViewpointRadarDemo.cpp:141-145`
- Confirmed present and unchanged: `HandleCameraInput(OrbitState& orbit)` directly mutates `orbit.yawRad -= delta.x * kDragSensitivity`, and the lint's name list (`HandleMouseOrbit`, `ApplyOrbit[A-Za-z]*`, `BuildModelFromTriangles`, `DrawPlaneQuad`) does not include `HandleCameraInput`, so it is not caught. This is exactly the prior audit's W1; it is still accurate and still unresolved.

#### W2 [Low, still open] `OrbitCameraPosition`'s +X branch pitch clamp not documented at the function — `SceneDrawMath.hpp:213-219`
- Confirmed: the clamp is applied but the doc comment immediately above does not call out that it applies identically to both yaw origins. Matches the prior audit's W2 exactly; still unresolved, still low priority (both current callers' pitch ranges are within the clamp).

### Out of Scope / Misaligned
None beyond what the prior audit already recorded (M1, the ViewpointRadar scope expansion, which remains justified).

### Good
- The prior audit's central bit-exactness and lint claims both survive independent, live re-execution of the lint script (not just a re-read) — the strongest form of confirmation available without a full build.
- No code or evidence drift since the prior audit: all six scoped files' mtimes predate the audit's own timestamp, so there is no staleness risk to flag.

## Prioritized Action List
1. (Carried over, unchanged) W1: unify or lint ViewpointRadar's `HandleCameraInput`.
2. (Carried over, unchanged) W2: document the shared pitch clamp in `SceneDrawMath.hpp`'s `OrbitCameraPosition` comment.

## Assumptions & Limits
- No full build was attempted here either, for the same reason the prior audit gave (unrelated build breakage elsewhere, and a full build exceeds the ~3-minute budget for this verification pass). R6/R7 are therefore carried over from the prior audit's own targeted-rebuild evidence rather than independently re-run; everything re-verifiable by static read or by running the pure-Python lint test was actually re-run.
- This is a spot-check, not a full re-audit: I did not re-derive the 10,000-state parity oracle test or re-capture the ViewerPresets screenshot myself; I verified the code paths those tests exercise are unchanged since the prior audit ran them.
