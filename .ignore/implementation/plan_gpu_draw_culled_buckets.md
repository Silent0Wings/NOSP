# Plan: GPU drawing of view-culled buckets (idea 87)

**Plan Status:** GATE DECLARED 2026-11-10, before any code or run. Being written as code only; not built, not run.

**Source:** owner rounds 30 and 31. Backlog: `gpu-draw-culled-buckets`. Folder: `playground/87_gpu_draw_culled_buckets/`.

## 1. Why

Idea 79 builds culling into the partition: for each ball of camera positions it leaves out the triangles the ball cannot see, so a ray never meets their boxes. Its gate counts ray cost. The owner's intent also covers the GPU: removed geometry should not be sent to or drawn by the GPU. This idea measures that side, on idea 79's own buckets and masks.

## 2. Gate (declared before any code or run)

for every gated mesh of idea 79's full run, at least 5 meshes, taking the worst of 3 seeds: on idea 79's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), pooled median GPU draw time on the RTX 3080 of the kept mesh of idea 79's network arm / pooled median GPU draw time of the kept mesh of its exact back-face arm < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with two draws of one mesh never timed back to back. An A/A control of two separate uploads of the full mesh must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every gated mesh; if it does not, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `mesh`, minimum 5 units, `model_scored=True` (the masks come from idea 79's trained network, recorded with its provenance). Row criteria, each the worst of 3 seeds: `ratio_vs_backface < 1`, `ci_upper_vs_backface < 1`.

## 3. Recipe (fixed before any run)

- **Inputs, all from idea 79's full run** (`playground/_output/79_view_culled_imposter_buckets/full/`): the gated mesh list, rig centre and shell distances from its `prepare` stage, the network masks `NN_train/<mesh>/net_seed<seed>.mask`, and the far cap view rows. Idea 79's verdict must exist; without it the flow ends INCOMPLETE.
- **Kept meshes:** recomputed per entry exactly as idea 79's tool does, by compiling its `x79_topology.cpp`, `x79_groups.cpp`, `x79_bucket.cpp` and `x79_removal.cpp` by path, pinned by sha256: `MarkBackfaceRemoval`, then `AddGroupRemoval` for the network arm, then `ApplyBallVeto`. An entry that keeps all or nothing uses the full mesh, as in idea 79.
- **Arms per view:** `full` and `full_b` (two separate uploads of the full mesh: the A/A control), `backface` (the entry's back-face kept mesh), and `net_seed<s>` for each of idea 79's 3 seeds. A view whose camera is in no ball uses the full mesh for every arm and is counted.
- **Drawing:** raylib, a hidden window, a 1024 x 1024 offscreen render target, raylib's default material, the view's camera from idea 72's poses. One `DrawMesh` per arm per pass, bracketed by a `GL_TIME_ELAPSED` query; the result is read after `glFinish`, outside the timed region.
- **Order:** idea 80's rule: a shuffle per round from one `std::mt19937`, order seed 20261118, redrawn until no two draws of one mesh are adjacent. 20 warm-up and 50 timed rounds per view; the statistic is the median.
- **GPU:** the tool exports `NvOptimusEnablement` and `AmdPowerXpressRequestHighPerformance`, writes `GL_RENDERER` into its output header, and the flow requires it to contain "RTX 3080". A second run with the exports disabled measures the Radeon iGPU, reported only.
- **CI:** idea 56's whole-direction bootstrap, 10000 resamples, seed 20261109, level 0.95.
- Quick mode: one gated mesh, one seed, 5 timed rounds, never a verdict.

## 4. Reported, not gated

Network arm and back-face arm against the full mesh; kept triangles per arm; upload time per kept mesh; the Radeon iGPU's ratios; views served by the full mesh.

## 5. Interfaces (frozen for the workers)

Tool `nosp_x87_gpu_draw`, built into `build-variants/x87/` by `cpp/build_tool.bat`:

```
nosp_x87_gpu_draw --self-check
nosp_x87_gpu_draw [--mesh OBJ] --target x,y,z --shell-distances a,b,c --directions N --max-group N --margin X
                  --poses CSV --view-rows FILE --out PREFIX --width 1024 --height 1024 --fovy F
                  --warmup W --repeats R --order-seed S --arm NAME=backface --arm NAME=net:MASKPATH
                  [--no-discrete] [--allow-battery]
```

The geometry arguments are idea 79's, in the same form, so the buckets and groups are identical. `full` and `full_b` are always drawn. Writes `PREFIX_draw.csv` with columns `view,entry,arm,kept_triangles,median_ns,min_ns`, headed by `#` lines `renderer=...`, `vendor=...`, `power_start=`, `power_end=`, `order_seed=`, `adjacent_same_mesh=` (must be 0), `warmup=`, `repeats=`; and `PREFIX_upload.csv` with columns `entry,arm,kept_triangles,upload_ns`. Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power.

## 6. Limits

One laptop, one GPU model, the default material and a fixed resolution. Drawing time depends on the shader and the fill rate; this measures vertex and triangle load with a trivial shader. It needs idea 79's full run first.

## 7. Execution log

2026-11-10: written by two workers (tool and flow) against section 5, compiled by the main session (one name clash fixed), self-check exit 0, 28 unit tests pass, static integrity OK. An independent read-only audit found one S0 and two S1, fixed before any run: the flow read one key per `#` line while the tool writes several per line, so every run would have ended ERROR (the reader now splits pairs, tested on the tool's exact text); a view whose arms fall back differently (one arm on the full mesh, another on its entry) would have been refused (it is now allowed, as in idea 79); and `--no-discrete` cannot remove the compiled discrete-GPU exports, so an "iGPU" run that names the RTX 3080 is now refused and reported as not measured, with the renderer shown. Left as limits: a `--no-discrete` run will keep drawing on the RTX 3080 until a second build without the exports exists; GPU time is not checked against CPU submission time, so a starved GPU would push ratios toward 1. Not run: it needs idea 79's full run, which ended INCOMPLETE.

2026-11-10: gate chosen by the owner by multiple choice, recorded as round 31.
