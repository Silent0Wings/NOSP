# Neural-index extent-aware view-depth classification (2026-10-15)

Entry: `neural-index-center-proxy-classification` (`todo_spatial_splitting.md`).
Source: `TestViewDepthExtentAwareAudit` in `tests/spatial/test_neural_index_demo_scene.cpp`
and `TestViewDepthBoxClassifier` / `TestViewDepthStraddlePolicy` in
`tests/spatial/test_nosp_neural_index.cpp`. Counts only; no timing (the machine was on battery).

## What changed

- `ClassifyViewDepthBox(interval, t, box) -> {Near, Far, Straddle}` in
  `ViewAlignedSplitter.hpp` classifies by the box's depth range,
  z(c) ∓ (|v.x| e.x + |v.y| e.y + |v.z| e.z).
- `NOSPNeuralIndex::RecomputeViewDepth` partitions the REAL boxes with it. The centre-proxy
  triangle buffer (`MakeCenterProxy`, `depthProxies_`) is deleted, and `GetStraddleCount()`
  is new. Child areas and overlap are now computed from the tight child boxes; before, they
  described the proxy centres.

## Measurements (1k bunny instances, Gaussian cluster, seed 20261006)

| Check | Result |
|---|---|
| Point-box identity (zero-extent box == point), 20,000 random draws | 0 mismatches |
| Set parity vs `BruteForceIndex`, 1,024 orbit poses × t ∈ {0.05, 0.25, 0.5, 0.75, 0.95} | 0 mismatches |
| near + far == N | held on every pose and slider |
| Poses with ≥ 1 straddler (non-vacuity) | 1024 / 1024 |
| Straddlers at t = 0.5, 48 poses | median 152, max 291 of 1000 |

Tightness, measured as median NEAR∩FAR overlap volume / scene volume over 48 poses at t = 0.5.
The gate was fixed before the run: median non-increasing versus the old centre rule.

| Straddle policy | Median overlap / scene volume | Gate |
|---|---|---|
| Centre rule (old proxy behaviour, recomputed) | 0.191468 | reference |
| **A: straddler → NEAR** (plan's recommendation) | **0.199741** | **FAIL** (+4.3 % relative) |
| B: straddler → side with the larger depth share | 0.191468 | = centre rule (identical by geometry: the depth range is symmetric about the centre) |
| **Adopted: straddler → its centre's side** (owner decision 2026-10-15) | 0.191468 | pass (equal) |

## Decision

Policy A was measured first and failed the pre-set gate, because sending ~15 % of objects
wholly NEAR stretches the NEAR box past the plane. Given that result, the owner chose the
centre side. The partition is therefore the same as the old proxy's, but it is now computed
from real boxes: the straddle count is visible, and the child statistics describe the real
child boxes. What was given up: NEAR-first submission is no longer a guaranteed whole-object
front-to-back order. Nothing in the tree consumes that guarantee today.
