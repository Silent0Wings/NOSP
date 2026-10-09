# Implementation Plan: Viewpoint Coverage Radar (Spec-Conformant Lambert Map, Hold-Out Boundary)

**Feature Name:** `viewpoint-coverage-radar`
**Plan Status:** 🟢 Completed
**Target Files:**
- `include/nosp/render/ViewpointRadar.hpp`, `src/render/ViewpointRadar.cpp`
- `src/render/ViewpointRadarDemo.cpp`
- `tests/render/test_viewpoint_radar.cpp`
**Architectural References:**
- Backlog entry: `viewpoint-coverage-radar` in `.ignore/todo/todo.md`
- Entry spec: `.ignore/Camera sampling/spherical_to_2d_projection.md` §5–§6 (Lambert cylindrical equal-area + Raylib telemetry radar)

## 1. Problem Statement & Scope

### 1.1 Problem
The entry asks for a Lambert equal-area 2D map of the sampled viewpoints plus the live camera, built from the spec's `lambert-projection` formula `u = (atan2(z, x) + π) / 2π`, `v = (y + 1)/2` (Y-up). What shipped is a Lambert **azimuthal** disc: `ViewpointRadar::ProjectDirection` projects onto a unit disc centered on the +Y pole, its sample layer colors only by `bestAxis` (the carried `score` — the per-view cost error — is never drawn), and nothing renders the held-out cap boundary the `live-camera-marker` sub-task requires. The radar is only fed by the demo's 256 synthetic samples. Result: coverage gaps are partially visible, but hold-out regions and extrapolation are not, and the projection does not match the spec the entry cites.

**Scoped assumption:** the entry's literal formula and spec §5–§6 are the contract for this entry; the already-tested disc becomes/​stays the live radar view, and the spec-conformant coverage map is added alongside it rather than replacing tested behavior.

### 1.2 Scope
- Add the spec §5 cylindrical equal-area projection and a coverage-map draw path.
- Encode per-view cost error (`score`) in the sample layer with a legend.
- Draw the held-out cap boundary and flag when the live camera extrapolates.

### 1.3 Non-Goals
- No change to the existing disc projection math or its known-answer tests.
- No dataset format changes; no `TelemetryOverlayHUD` integration (its own entry owns the HUD).
- No removal of `ViewpointRadarDemo`; no new dependencies.

## 2. Architectural Principles & Golden Rules
- **Spec formula is the contract:** `u = (atan2(z, x) + π)/2π`, `v = (y + 1)/2`, Y-up frozen convention — pure, constexpr-friendly, unit-tested math.
- **Zero-allocation draw:** all samples pre-projected once in `SetTrainingSamples` (reserved vector); `Draw`/`DrawCoverageMap` only read.
- **Headless-safe:** every draw path early-exits on `!IsWindowReady()` (existing convention).
- **One sample source:** `RadarSample` (position, bestAxis, score) feeds disc and map identically.
- **Colors are data:** axis colors and the cost-error ramp live in `ViewpointRadarConfig`, not scattered literals (repo precedent: `CYAN` does not exist in this Raylib build).

## 3. Already-Implemented / Baseline State
- `include/nosp/render/ViewpointRadar.hpp`: `RadarSample { position, bestAxis, score }`, `ProjectedPoint { u, v, bestAxis, score }`, `ViewpointRadarConfig` (rings, axis colors, `minTrainedRadius`/`maxTrainedRadius`, OOB warning colors), disc API `ProjectDirection`/`ProjectPosition`, `SetTrainingSamples`, `UpdateCamera`, `Draw`, `IsOutOfBounds`, heading/FOV accessors.
- `src/render/ViewpointRadar.cpp`: azimuthal disc projection (north-pole center; equator at radius √2/2 — pinned by tests), sample colors chosen by `bestAxis` only; `score` stored but unused by any draw path; no cap-boundary rendering anywhere in the file.
- `tests/render/test_viewpoint_radar.cpp`: known-answer disc tests (cardinal directions, equator radius, heading) — green.
- `src/render/ViewpointRadarDemo.cpp`: demo with `--smoke <frames>` convention, feeds 256 deterministic `RadarSample`s, live camera blip + heading cone + OOB badge.
- Spec `.ignore/Camera sampling/spherical_to_2d_projection.md`: §5 defines `sphereToLambertEqualArea` (cylindrical), §6 shows the Raylib 2D telemetry radar using it; the disc's formula does not appear in the spec.
- Radar consumers today: only the demo (grep across `src/` shows no app/HUD wiring); no hold-out cap concept exists in the radar.

## 4. Staged Implementation Breakdown

### Stage 1: Reconcile Contract & Design Inputs
- **Stage 1, Item 1:** Verify with one known-answer table that the shipped disc projection differs from the spec §5 formula (e.g. +X direction: disc ⇒ (0.707, 0), spec ⇒ u = 0.5, v = 0.5) and record the decision from the scoped assumption: add the cylindrical projection, keep the disc.
- **Stage 1, Item 2:** Define the hold-out input: a `holdoutCapCos` (or latitude-angle) field on `ViewpointRadarConfig` matching the `POLAR_CAP_HOLDOUT` cap semantics, plus an `isCameraInHoldout` state derived in `UpdateCamera`; "extrapolating" = camera outside the trained radius band or inside the hold-out cap.
- **Stage 1, Item 3:** Define the cost-error encoding: `score` ∈ [0, 1] → a documented heat ramp (color stops in config) drawn beside the axis-color legend.

### Stage 2: Projection, Layers, Markers
- **Stage 2, Item 1 (`lambert-projection`):** Add `static ProjectedPoint ProjectEqualArea(const Vector3& dir, int bestAxis, float score)` implementing `u = (atan2(z, x) + π)/2π`, `v = (y + 1)/2` in `ViewpointRadar.cpp`, plus a `DrawCoverageMap()` path that renders the rectangular map (axes/grid) and pre-projects samples through it.
- **Stage 2, Item 2 (`sample-point-layer`):** Draw all training viewpoints on the coverage map: color selects `bestAxis` (existing axis colors) and alpha/hue is modulated by `score` (per-view cost error) with a small legend drawn on the map.
- **Stage 2, Item 3 (`live-camera-marker`):** Project the live camera through `ProjectEqualArea`, draw its blip on the map, draw the held-out cap boundary (latitude line/shading) and a warning badge when the camera is extrapolating (reuse `IsOutOfBounds()` plus the new hold-out state).

### Stage 3: Verification
- **Stage 3, Item 1:** Known-answer tests in `tests/render/test_viewpoint_radar.cpp`: `ProjectEqualArea` matches the spec formula within 1e-6 for +X/+Z/+Y/−Y and diagonal directions; Y-up monotonicity (`v` increases with `y`).
- **Stage 3, Item 2:** Headless state tests: hold-out config flips `isCameraInHoldout` for a camera above the cap latitude; `score`-encoding path produces distinct colors for score 0 vs 1; all draw calls remain no-ops without a window.
- **Stage 3, Item 3:** `nosp_viewpoint_radar_demo --smoke 30` still prints `SMOKE OK` and exits 0 with the coverage map visible; full CTest green (disc tests untouched).

## 5. Definite Acceptance Criteria
1. The coverage map plots every training sample through the spec §5 formula — a spot-check of any sampled direction reproduces `u = (atan2(z, x) + π)/2π`, `v = (y + 1)/2` within 1e-6 (entry `lambert-projection`).
2. Coverage gaps, the held-out cap boundary, and the live camera position are simultaneously visible on the map — the entry's Done-when (visible at a glance) is demonstrated in the demo run.
3. A camera inside the hold-out cap or outside the trained radius band triggers the extrapolation badge (entry `live-camera-marker`).
4. Per-view cost error is encoded in the sample layer with a legend (entry `sample-point-layer`); bestAxis coloring retained.
5. Existing disc radar tests pass unmodified; demo smoke exits 0; full CTest green.
