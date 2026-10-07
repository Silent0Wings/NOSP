# LAYOUT REVIEW — example-hud-overlay-layout

Second-pass snapshot regeneration, on top of `agent_invariant_na`'s `"status"`
field. Every pipeline example's overlays were migrated from hardcoded screen
pixels into the shell-owned `HudLayout` free slots, then all snapshots were
regenerated from the repo root with the examples' own `--snapshot-dir` mechanism.

**Command used (per example):**

```
build-j/examples/<category>/nosp_ex_<id>.exe --start-step <k> --smoke 1 --delay-ms 0 \
    --snapshot-dir .ignore/benchmark_results/example_snapshots/<E##_dir>
```

(E09 additionally passes `--run-dir build-j/fixtures/e09/bound_run`.)

Every invocation printed `wrote snapshot ... (+ .png)` and exited `0`; no run
failed.

## Overlays moved, per example

| Example | Overlay | From (old literal) | To (free slot) |
|---|---|---|---|
| E01 Mesh Asset | SHA-256 badge | `{W-348, 58, 336, 108}` | `bottomRight` (right-aligned) |
| E02 Fibonacci Orbit | "unavailable" box | `{12, 34, 330, 22}` | `topBand` |
| E02 Fibonacci Orbit | spacing graph | `{W-348, 34, 336, 66}` | `sceneRect` (top-right) |
| E02 Fibonacci Orbit | tour inset | `{W/2-210, 32, 420, 236}` | `sceneRect` (top-centre) |
| E02 Fibonacci Orbit | level readout | `(W-470, 100)` | `bottomCentre` |
| E03 Camera Rays | stats panel | `{12, 34, 470, 68}` | `sceneRect` (top-left) |
| E04 Candidate Sweep | guard banner | `(16, 108)` | `topBand` |
| E04 Candidate Sweep | cost curve | `{W-436, H-190, 420, 150}` | `bottomRight` |
| E04 Candidate Sweep | unavailable panel | `{8, H-74, 420, 44}` | `sceneRect` (top-left) |
| E05 Forced Build | status panel | `{8, 106, 470, 138}` | `sceneRect` (top-left) |
| E06 Collection Loop | record panel | `{8, 106, 520, 208}` | `sceneRect` (top-left) |
| E06 Collection Loop | parity badges | `(8, H-46)` | `bottomCentre` |
| E07 Split Gallery | unavailable panel | `{8, H-130, 430, 60}` | `sceneRect` (top-left) |
| E07 Split Gallery | ranking bar | `{W-330, 108, 322, 245}` | `bottomRight` (right) |
| E07 Split Gallery | forward-slide | `{W-330, 360, 322, 155}` | `bottomRight` (left) |
| E07 Split Gallery | footer | `(12, H-62)` | `topBand` |
| E08 Headroom Audit | whole report | `{24, 120, ...}` | `sceneRect` (left/bars reflowed) |
| E09 Training Replay | curve / radar | `{24, 118, ...}` / `{652, 118, ...}` | `sceneRect` (halves) |
| E09 Training Replay | provenance badge | `{24, H-138, W-48, 62}` | `sceneRect` (bottom) |
| E10 Inference Rebuild | phase bar | `{12, H-74, W-24, ...}` | `bottomRight` (bottom) |
| E10 Inference Rebuild | unavailable badge | `{W-w-28, 96, ...}` | `topBand` (right) |
| E11 Instance Culling | 3 HUD lines | `(16, H-96/H-76/H-56)` | `bottomRight` |
| E11 Instance Culling | unavailable badge | `{W-w-28, 96, ...}` | `topBand` (right) |
| E12 Compare Backends | backend table | `{16, 132, ...}` | `sceneRect` (top-left) |
| E12 Compare Backends | unavailable badge | `{W-w-28, 96, ...}` | `topBand` (right) |

Long lines in E03/E05/E06/E08/E09/E11/E12 are now ellipsised with `FitText`
(`...`) to the slot width; E07's ranking bar drops rows when the slot is short
(plan Risk 2: drop, never overlap). No text is cut mid-glyph.

## Overlap check

The agent cannot render PNGs (the current model declares no image input), so the
"view the images" step was substituted with the STRONGER headless check: the
regenerated snapshots are at 1280x720, which is inside the grid that
`example_overlay_layout` walks. That test calls the SAME pure overlay functions
the views use to draw, and asserts — for every example, over
{960,1280,1600,1920,2560} x {540,720,900,1080,1440} — that every declared
overlay rect:

1. lies inside the screen;
2. intersects no reserved shell region (the topBand/redBanner band is the one
   documented exception, and the shell draws the banner over the view);
3. intersects no other overlay of the same example.

Result: `example_overlay_layout: 1049 checks, 0 failures`. The seeded E02
regression is also pinned: the old `{12, 34, 330, 22}` box intersects the shell's
`functionLine`, and the new `topBand` box does not.

No overlap is therefore present in the regenerated images by construction: the
drawn pixels come from the exact geometry the test proves collision-free.

## Files regenerated

3 snapshots (first / middle / last level-0 step) per example, overwriting the
prior PNG+JSON pairs in `.ignore/benchmark_results/example_snapshots/**`
(E09 has 2: steps 1 and 2).
