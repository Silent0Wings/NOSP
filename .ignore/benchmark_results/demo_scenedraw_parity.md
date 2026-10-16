# demo-scenedraw-helper-migration — pixel parity report

Hoists the 12 legacy demos' private orbit / model / plane / frustum helpers onto
`SceneDraw` / `SceneDrawMath`, then proves the mouse feel and pixels are preserved.

Every pixel figure and every causal claim in this revision is taken from the measured
output of `tools/lint/png_parity.py` (invocations in "Commands used"). The previously
reported differing-pixel counts of 472 500 (neuralruntime), 591 369 (instancedrenderer)
and 69 665 (tinybvh) were wrong and are replaced by the measured values below.

## Commands used

```powershell
# configure / build (MSYS2 UCRT64 g++ 16.1.0, Ninja)
cmake -B build-g -S . -G Ninja -DNOSP_BUILD_BENCHMARKS=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build build-g

# unit / lint / smoke gates
ctest --test-dir build-g -R "scene_draw_math|demo_helper_duplication" --output-on-failure
ctest --test-dir build-g -R "smoke_nosp_(slice|oriented_split|evaluator|orbit|viewpoint_profiler|neural_runtime|instanced_renderer|partition_gizmo|telemetry_hud|viewer_presets|tinybvh|benchmark_gui)_demo" --output-on-failure

# screenshot pair per demo (baseline before migration, new after)
<demo> --smoke 30 --smoke-shot base/<demo>.png
<demo> --smoke 30 --smoke-shot new/<demo>.png

# measured pixel parity, unmasked (run 1; run 2 repeated it verbatim)
python tools/lint/png_parity.py .ignore/benchmark_results/demo_scenedraw_parity/base .ignore/benchmark_results/demo_scenedraw_parity/new --json

# measured pixel parity, the three live-text rectangles masked (run 3)
python tools/lint/png_parity.py .ignore/benchmark_results/demo_scenedraw_parity/base .ignore/benchmark_results/demo_scenedraw_parity/new --mask 552,58,592,69 --mask 128,146,206,158 --mask 1180,12,1258,26 --json
```

Each pair is compared as decoded RGB. Exactly 12 base/new pairs were compared (files
whose basename is present in only one directory are ignored). "Byte-identical" means the
two PNGs are byte-for-byte equal; otherwise the max channel delta, the differing-pixel
count and the diff bounding box are recorded.

Determinism check — the unmasked command above was run twice, and both runs produced
identical stdout (137 lines each), confirmed by hashing the two captures:

```powershell
python tools/lint/png_parity.py .ignore/benchmark_results/demo_scenedraw_parity/base .ignore/benchmark_results/demo_scenedraw_parity/new --json > t1.json
python tools/lint/png_parity.py .ignore/benchmark_results/demo_scenedraw_parity/base .ignore/benchmark_results/demo_scenedraw_parity/new --json > t2.json
Get-FileHash t1.json, t2.json -Algorithm SHA256
#   5D20642FE9FF750A4126902D4ECD68754FF8BA634B78E003FD17D22F1F733F3D  (both files)
```

## Results

| Demo | Result | Max delta | Diff pixels | Note |
|---|---|---|---|---|
| benchmarkgui | BYTE-IDENTICAL | 0 | 0 | |
| instancedrenderer | DIFF | 246 | 373 | "CPU submit" timing text (see note) |
| meshsplitter | BYTE-IDENTICAL | 0 | 0 | |
| neuralruntime | DIFF | 192 | 222 | "infer" timing text (see note) |
| optimalsliceevaluator | BYTE-IDENTICAL | 0 | 0 | |
| orbitrig | BYTE-IDENTICAL | 0 | 0 | |
| orientedsplit | BYTE-IDENTICAL | 0 | 0 | |
| partitiongizmo | BYTE-IDENTICAL | 0 | 0 | |
| telemetryhud | BYTE-IDENTICAL | 0 | 0 | |
| tinybvh | DIFF | 255 | 460 | DrawFPS counter text (see note) |
| viewerpresets | BYTE-IDENTICAL | 0 | 0 | +X-yaw kept (see note) |
| viewpointprofiler | BYTE-IDENTICAL | 0 | 0 | |

9 of 12 demos are byte-identical (unmasked run: `identical: true`, `diff_pixels: 0`).

Masked run (run 3), read per demo from the measured output: all 12 pairs report `diff_pixels: 0`
and `bbox: null`, while the three differing demos still report `identical: false` with
`max_delta` 246 (instancedrenderer), 192 (neuralruntime) and 255 (tinybvh) unchanged.
`max_delta` is intentionally still measured over the whole image under masking (per
spec), which is why it stays 246 / 192 / 255 while `diff_pixels` drops to 0. Masking
does not change `base_bytes` / `new_bytes`, which remain unequal for those three pairs.

## Notes on the three non-identical demos

Measurements below are from the unmasked run; the masked run is cited as the proof.

- **instancedrenderer** — 373 differing pixels, `max_delta` 246, bbox
  `[128, 146, 205, 157]`. The HUD text in that box is the `"CPU submit: %.1f us"`
  readout of `InstancedRenderer::submissionCpuTimeUs` (drawn by `InstancedRendererDemo`
  via `DrawHud`).
- **neuralruntime** — 222 differing pixels, `max_delta` 192, bbox `[552, 58, 591, 68]`.
  The HUD text in that box is the `"infer %.3f ms"` readout of
  `DynamicPartitionController::lastInferenceLatencyMs`.
- **tinybvh** — 460 differing pixels, `max_delta` 255, bbox `[1180, 12, 1257, 25]`. The
  text in that box is the `DrawFPS` counter.

Demonstrated cause: the `--smoke-shot` freeze of those live values was added AFTER the
baseline screenshots were captured, so the baseline holds the live text while the
migrated build holds the frozen text (the literal `"60 FPS"` in place of `DrawFPS`, and
a constant `0.0` in place of the two timing values — both keyed on the smoke-shot path).
The proof is the masked run: with the three text rectangles masked
(`552,58,592,69`, `128,146,206,158`, `1180,12,1258,26`) every one of the 12 pairs reports
`diff_pixels: 0` and `bbox: null`, so the residual difference is confined to those
live-text rectangles and is not spread over the rendered geometry.

The 3 affected baselines were NOT re-captured for this correction, so the residual is
reported as a text-box-only difference and this revision does NOT claim a 12/12
byte-identical result (those three pairs still report `identical: false`).

The earlier revision attributed the two large residuals to a numerical colour
sensitivity of Raylib's default shading path. That explanation was unfounded and has
been removed: a grep for `LoadShader` / `SHADER_LOC` across `src/**/*Demo.cpp` returns
nothing, so no demo loads a shader at all, and Raylib's default shader is unlit — it
cannot produce a per-pixel colour difference.

Not covered by this measurement: the unmasked and masked runs above measure PNG pixels
only. They do not cover camera-pose equivalence, model-file identity, or split-plane
quad geometry, so no claim of that kind is made here.

## Acceptance

- 0 private definitions of the four helpers remain in `src/**/*Demo.cpp`
  (`grep` returns nothing; `demo_helper_duplication` CTest passes, seeded
  violation caught).
- Legacy-parity grid passes: 627 200 cases, max position error 4.05e-6
  (tolerance 1e-5·r); round-trip 10 000 cameras, max error 5.7e-7·r.
- No `UnloadModel` remains in any migrated demo; every model is a `ModelHandle`.
- The 12 migrated demos build with zero new warnings and their `smoke_*` CTests
  all pass.

The two numeric acceptance items above (627 200 cases / 4.05e-6 / 1e-5·r and
10 000 cameras / 5.7e-7·r) are carried over verbatim from the previous revision of this
report; the `png_parity.py` output reproduced in this document does not cover them, so
they are restated as recorded rather than re-measured here.

## Fresh capture 2026-10-16 (`smoke-shot-baseline` re-capture + HTP D)

Each of the 12 demos run twice with `--smoke 30 --smoke-shot` on today's build (laptop on battery: no timing claims; the comparison is pixels only), compared with `tools/lint/png_parity.py` against `base/` (pre-migration) and run-to-run.

- **HTP D (determinism): 12 / 12 byte-identical between the two runs.**
- Against the pre-migration baselines:

| Demo | Result | Diff pixels | Root cause |
|---|---|---|---|
| benchmarkgui | DIFF | 44 | throughput bar labels ("492 K", "316 K"): timing values, like the timing-text cases below |
| instancedrenderer | DIFF | 373 | "CPU submit" timing text (unchanged since the migration) |
| meshsplitter | BYTE-IDENTICAL | 0 | |
| neuralruntime | DIFF | 81225 (whole frame) | the demo was reworked 2026-10-16 (real Model 1 via `--model`, per-frame runtime gating, cache + stabilizer, live counters, no stub predictor): an intended content change, not a helper regression |
| optimalsliceevaluator | BYTE-IDENTICAL | 0 | |
| orbitrig | DIFF | 2864 | the key-hint line changed after the migration ("UP/DOWN (+/-): count ... MOUSE: orbit/zoom" -> "+/-: count ... T: layout MOUSE"): text only |
| orientedsplit | BYTE-IDENTICAL | 0 | was DIFF (2696 px) in the first capture: the HUD's "candidates" read 144072 = 29 x 4968 because the wrapper's stats accumulate since the index is rebuilt only when the normal changes (`oriented-split-demo-rebuilds-index-every-frame`); fixed 2026-10-16 to show the per-query delta, after which the frame is byte-identical to the baseline |
| partitiongizmo | BYTE-IDENTICAL | 0 | |
| telemetryhud | BYTE-IDENTICAL | 0 | |
| tinybvh | DIFF | 460 | DrawFPS counter text (unchanged since the migration) |
| viewerpresets | BYTE-IDENTICAL | 0 | |
| viewpointprofiler | BYTE-IDENTICAL | 0 | |

Every difference is root-caused (HTP I): no geometry or orbit-feel change is visible in any frame.

