# Plan: idea 218, the sine field of idea 204 inside winner 183's timed frame

Status: PLAN DRAFT, 2026-11-27. Nothing built, nothing run. Folder `playground/218_sine_field_timed/`. A TIMED variant
of winner 183 (curved occlusion surface on statues). Winner 183, idea 179, idea 190 and idea 204 are read, never edited.
**The gate is NOT decided: section 9 gives the options; the owner picks by multiple choice before any timed run.**

**OWNER'S PICK (multiple choice, decision 344, 2026-11-27):** a new timed variant of winner 183 with the sine field: the
wrong-pixel match checked on fresh held views, a steady GPU timing, gated "faster or equal" to 183. Winner 183 stays
untouched.

## 1. Why

Idea 204's count read GO (4 of 5 statues): matched on the validation views, the sine field skips 8.6 to 15.2 points
more triangles than 183's atlas. Three things keep that from being a result:

1. The match did not hold. On the held views the sine field had more wrong pixels (95th percentile up to 3.7 % against
   at most 1.0 %). Matched on the held views the gain is 0.6 to 9.2 points.
2. The GPU times were not trustworthy (one camera: atlas 283 to 4827 microseconds, sine 410 to 4212). At 16 cameras the
   sine pass costs 2.4 to 7.6 times the atlas's per camera.
3. No frame was timed. 183's win is a frame time; 204 timed a training library.

## 2. What exists (read, never edited)

- Winner 183, frozen copy: `winning_ideas/183_curved_occlusion_statues/` and
  `winning_ideas/_output/183_curved_occlusion_statues/full/` (atlas files, 108 held views per statue, `MANIFEST.sha256`).
- Idea 179: scripts (`field_core`, `field_train_gpu`, `stored_mask`, `flow_math`) and the native tool
  `build-variants/x179/bin/nosp_x179_curved_field.exe` (source in `playground/179_curved_occlusion_large_meshes/cpp/`).
- Idea 190 (`playground/190_curved_statues_turbo_confirm/`): the 15 timing commands of 183 and the Turbo guard.
- Idea 204: `playground/204_sine_field_curved_occlusion/` and the 15 trained networks in
  `playground/_output/204_sine_field_curved_occlusion/full/02_train/<statue>/seed<S>/sine.npz` with `meta.json`.

## 3. What winner 183 timed (so 218 times the same thing)

Read from 183's gate, 190's command file and the tool's source:

- A frame of idea 179's tool, 1024 x 1024, one statue. Per held view a small camera path of 64 frames (4 degrees).
- Frame time = the larger of (GPU time, submit time) + the host decision time. Every cost is inside.
- Arm `field`: host zone test (2 degrees); on leaving the zone the host blends 3 anchors and sends 2 KB of
  coefficients; one GPU pass (the vertex stage of a point draw) scores every cell from a per-cell table and writes one
  draw command per cell; one indirect draw. Nothing is read back. Inside the zone the stored commands are drawn again.
  About 7 rescorings per 64 frames (183's record, armadillo).
- Baseline `whole`: the whole statue, one draw. A/A twin `whole_b`. 5 warm-up and 20 timed rounds, shuffled.
- 183's gate: field / whole below 1, median over the 108 held views, worst of 3 seeds, upper end below 1, on 4 of 5.
  183's record: 0.756 to 0.834 (Silent); 190 in Turbo: 13.6 to 21.8 % faster.

So the sine field must be timed the same way: in the native frame, culling pass plus draw, not in PyTorch.

## 4. Why idea 204's match failed, and the fair match

Cause, from 204's code: the 256 validation views did three jobs for the sine field: stopping the training (best
validation epoch), choosing the size among 9 candidates, and setting the threshold. The network is therefore better on
those views than on new ones, and a threshold tuned there is too loose. Also only the median was matched; the damage was
in the tail (95th percentile).

The fair match, fixed before any run:

- **Match views (M): 512 new views per statue.** Never seen by training, stopping or selection of either arm. Used for
  one thing only: the sine threshold.
- **Fresh held views: quality set (Q) 512 views and timed set (T) 108 views per statue.** Read once, after the
  threshold is written to disk. Q and T give the quality reading (620 views); T is also what the tool times (108, as 183).
- Generator: idea 179's `split_shell_views` (same three distance shells as 183). Seeds no earlier idea read:
  M `202621810 + k`, Q `202621820 + k`, T `202621830 + k` (k = statue index 0 to 4); round order `202621840 + seed
  index`; bootstrap `202621850`. The flow stops if a new view lies within 0.05 degrees of any view of 183's training,
  validation or held sets, or of another new set.
- Labels for M, Q and T: 179's tool, `--mode labels`, called unchanged.
- **The atlas keeps its own threshold** (183's file, unchanged). Its wrong pixels are measured on M.
- **The sine threshold** is the largest one for which, on M, both hold: the sine median wrong-pixel share is at most
  the atlas's median, and the sine 95th percentile is at most the atlas's 95th percentile. Median AND tail: my choice,
  because 204's median-only match let the tail grow.
- 183's old held views are not used for any choice. They are read only to check that 204's numbers reproduce (pins).

Check on the fresh views (Q + T), per statue and seed: the match "holds" when the sine median is at most the atlas's
plus 0.05 points of pixels and the sine 95th percentile is at most the atlas's plus 0.25 points (tolerances mine; one
threshold fit on 512 views is expected to move this little). What a failed match means for the verdict is part of the
gate choice (section 9). Wrong pixels alone never decide a pass (standing rule); they are always reported.

## 5. Why the one-camera GPU times were erratic, and the steady timing

What 204's inference stage did (`run_flow._timed_rows`, `count_core.time_device_pass`): 10 warm-up calls, then 60
repeats; each repeat ran host work (numpy blend and phases, tensor uploads: 0.2 to 1.1 ms) and then one short GPU pass
ended by `torch.cuda.synchronize`; the atlas block ran first, then the sine block; once per statue.

Read of the numbers: inside one block the times are steady (95th percentile within about 10 % of the median). They jump
between statues and arms, and one camera can cost more than 16 cameras in one call (lucy atlas: 4798 against 3014
microseconds per call). So this is a state of the device or of the library, not noise. Likely causes, not proven:

1. The GPU sits idle during the host work between passes (and during the long CPU rows before), so its clock stays low
   for short, sparse passes. Heavier calls (16 cameras) wake it.
2. One-row matrix products on transposed, non-contiguous tensors (`alpha @ cos_t.T` with one row) take a slow library path.
3. Arms timed in separate blocks in a fixed order: any drift lands on one arm. One block, never repeated.
4. The power plan was not checked.

How 218 times steadily:

- **The gated number does not come from PyTorch.** It is the native tool's frame time (GL timer queries, the GPU busy
  every frame, shuffled rounds, 5 warm-up and 20 timed, as 183). 183's and 190's A/A pairs in this tool: within 0.014 %.
- The uncached cost per pass is read in the same tool: arms `field_nocache` and `sine_nocache` (rescoring every frame),
  and `--mode profile` (cost by difference), reported.
- PyTorch rows are kept as a reported side table with a steadier protocol, which also tests causes 1 to 3: inputs built
  and uploaded once before timing (no host work between passes), contiguous tensors, fixed shapes, FP32 through
  `numeric_mode`, 2 seconds of continuous passes as warm-up, then 9 blocks of 200 passes per arm in mirrored order
  (atlas, sine, sine, atlas), synchronise after each pass, median of the block medians, and the spread (largest block
  median over the smallest) printed; above 1.10 the row is marked "unsteady". One camera and 16 cameras. CPU rows too.
- Every run: Turbo checked before start (190's guard), AC power, RTX 3080, the run alone, no commits or sessions
  during timing, screenshots read before the result is accepted.

## 6. Reuse of idea 204's networks

Reused, not retrained. Reasons: the training code and values are fixed in 204 and nothing in 218 changes them; no held
label chose anything in training (selection and stopping used validation views only); the fault was in the threshold,
which 218 sets again on new views. The 15 `sine.npz` files and their `meta.json` are pinned by sha256; the flow first
checks that they reproduce 204's table A on 183's held views (within 0.0005). Retraining (6.6 hours, gradients in pieces
of 32 views on the 8 GB card) is needed only if a pin or the reproduction fails; then the flow stops and says so.
Known mark on the record: 204's convergence guard was replaced after training (decision 343); the report repeats it.

## 7. Arms (one run, one binary, same rounds)

| arm | what | role |
|---|---|---|
| `whole` | the whole statue, one draw | baseline of 183 |
| `whole_b` | the same again | A/A control (within 0.25 % of 1, half-width at most 0.5 %, as 183) |
| `field` | 183's atlas, its file and threshold unchanged | the parent |
| `field_b` | the same again | A/A control on the parent arm (within 1.5 %) |
| `sine` | 204's network, threshold from the match views | gated |
| `exact` | cells with no visible pixel at the path's centre view, as a stored mask over the 108 timed views | ceiling, reported |
| `stored_mask_wide` | 183's widened stored mask | reported (183's record has it ahead of the field) |
| `field_nocache`, `sine_nocache` | rescoring every frame | cost per pass, reported, first seed |

Else INCOMPLETE: a failed A/A pair, a renderer that is not an RTX 3080, a power plan that is not Turbo.

## 8. Inference format (where the mask is used: the GPU)

The mask feeds a GPU draw, so the network runs on the GPU inside the frame, natively, with no read-back and no Python.

- A new tool `nosp_x218_sine_field`, a copy of 179's tool source inside the new folder (179's files are not edited),
  with one new arm kind `sine` and one new shader.
- Per rescoring, host (closed form, counted as decision time): the camera part of the first layer,
  `c = Wc . [omega, rho] + b` (64 numbers), sent as one uniform array (256 bytes; the atlas sends 2 KB).
- GPU, one pass over all cells (batched: every cell of the statue in one draw), the vertex stage of a point draw as in
  183: layer 1 = `sin(w0 (Wx . x~ + c))` from the cell centre already in the cell record; layer 2 (64 x 64) from a
  16 KB weight buffer uploaded once at load; output layer; planar term; compare with the threshold; write the draw
  command. FP32. No per-cell table.
- Arithmetic per cell: about 4,700 multiply-adds and 128 sines, against the atlas's 512 multiply-adds over 1 KB of
  table. About 9 times the arithmetic, far less memory traffic. Which wins is what the run measures.
- Cache: the zone cache of 183, unchanged (rescoring only on leaving the 2-degree zone).
- Fallbacks, counted as they are: a camera outside the trained distance shells, a model that fails its load-time
  self-check, or a model made for other cells: the whole statue is drawn. Fallback frames are counted per view.
- Model file: `sine.npz` plus threshold, centre, radius and `w0`, exported to one small binary (about 19 KB against the
  atlas's 1.9 MB; run-time table 0 against 5.5 to 39.7 MB).
- Checks before any timing: (a) the copied `field` arm draws the same triangles per view as 179's own tool; (b) the
  shader's scores equal the PyTorch FP32 reference (largest difference printed; cells whose hidden/drawn answer differs
  at most 0.1 %); (c) the tool's own self-check mode.

Rough expectation, not a result: by 183's rates one point of skipped triangles is worth about 1 microsecond per frame
on armadillo and about 7 on lucy, while a rescoring happens on about 11 % of frames. If the sine pass costs several
times the atlas's, the small statues may lose and the large ones may be near a tie. The quick run prints this projection
from measured rates.

## 9. Gate: options for the owner (NOT decided; pick one before the timed run)

Shared by every option: unit = statue (armadillo, happy_buddha, lucy_2m5, thai_statue_2m5, dragon_res1); ratios are
medians over the 108 fresh timed views, worst of seeds 1337, 2024 and 7, with the 95 % bootstrap upper end (2000
resamples); inference inside the timed frame; thresholds fixed on the match views before the fresh views are read;
sine / whole must be below 1 with its upper end below 1; wrong pixels, wrongly hidden cells and the facing share are
always reported. "Equal" = within the 1.5 % stopwatch tolerance, on the ratio and on its upper end.

- **A. Faster or equal to 183, benefit measured, on at least 4 of 5.** A statue passes when sine / field is at most
  1.015 (upper end too), and the sine field skips more triangles than the atlas on the fresh views (worst seed). The
  match check on the fresh views is reported with its difference; it does not decide.
  Consequence: a tie in time passes because of the extra skipped triangles and the missing table; it can pass with
  somewhat more wrong pixels than the atlas if the match slips, and the report states that loss.
- **B. As A, and a statue counts only when the match holds on the fresh views** (section 4's tolerances).
  Consequence: the strict "equal picture quality" claim. 204's tail growth on lucy and the Thai statue would fail here
  unless the new match fixes it. It makes wrong pixels a condition of the comparison, against the usual report-only rule.
- **C. Strictly faster than 183 on at least 4 of 5.** sine / field below 1, upper end below 1.
  Consequence: no credit for the smaller memory or the extra skipped triangles; the rough expectation says the small
  statues are at risk.
- **D. As A on all 5 of 5.**
  Consequence: one statue that loses on pass cost fails the idea; the strongest claim if it passes.

For every option the report gives the same tables, so the other options can be read from one run (never re-gated).

## 10. Time by part (every report)

Per statue and arm, microseconds per frame with shares: host decision, submit, GPU draw, GPU scoring pass (per
rescoring and averaged per frame), upload; rescorings per 64 frames; fallback frames. Which part lost or won it.
Inference timed on the GPU (in the tool, and the PyTorch side table) and on the CPU (side table, reported only).
Run time by stage in seconds with shares.

## 11. Code (all inside `playground/218_sine_field_timed/`)

- `configs/`: `gate.yaml` (status PROPOSED until the owner picks), `timed.json` (seeds, counts, tolerances, timeouts),
  `source_pins.json` (183's files, 204's networks, 179's tool).
- `cpp/`: the tool copy with the `sine` arm and `sine_score` shader; built to `build-variants/x218/`, with a build
  timeout and progress check.
- `scripts/`: `run_flow.py` (stages below), `match_core.py` (the match rule and the fresh-view check, pure),
  `export_sine.py` (npz to the tool's binary), `steady_timing.py` (the PyTorch side table), `gate_math.py` (ratios,
  bootstrap, the options). 183's `gate_math`, 179's modules and 204's `sine_core` are imported by path, never copied
  into edits of their folders.
- `tests/`: small tests only (match rule, export round trip, gate math, static facts of the flow and config).
- Stages: source (pins, reproduction of 204) -> views (M, Q, T; collision check) -> labels -> match (threshold written)
  -> fresh (Q + T read once) -> export and parity -> timing -> profile -> shots -> steady side table -> gate and summary.
- Outputs: `playground/_output/218_sine_field_timed/<quick|full>/`.

Read-only for this idea: `winning_ideas/`, `playground/183_*`, `playground/179_*`, `playground/190_*`,
`playground/204_*` and their outputs, `playground/_shared/`, the engine, `build-variants/x179/`.

## 12. Time estimate (rough, plus or minus a third; the quick run replaces it with measured rates)

| stage | minutes |
|---|---:|
| source, pins, reproduction of 204 | 3 |
| views and labels (5 statues, 1,132 views each) | 4 |
| match, fresh read, export, parity | 4 |
| timing (15 commands, 7 arms plus 2 on the first seed; 190 took 38 min for 5 arms in Turbo) | 60 |
| profile and screenshots | 8 |
| PyTorch side table (GPU and CPU) | 6 |
| gate and summary | 1 |
| **total** | **about 86** |

Under 2 hours of heavy work, so no cooldown inside the run. Each command gets a timeout of 2 times its estimate and a
stall watch (900 s). No training is planned (0 minutes); a forced retraining would add about 6.6 hours on the GPU.
Quick run: 2 statues, 1 seed, 12 timed views, about 8 minutes; wiring and rates only, ends INCOMPLETE.

## 13. Not covered

- No new training, no new sizes: the networks are 204's choice (2 x 64). A smaller network (2 x 32) is not in the run;
  204 kept only the chosen size per seed.
- T500k_1 and meshes with little self-hiding (183's stated limit) are not run.
- Lucy and the Thai statue stay the copies of about 2.5 million triangles.
- The widened stored mask stays ahead of both fields in 183's record; this run does not try to beat it.
- Many cameras per call (16) are not a frame case here; they appear only in the side table.
- The `exact` arm is exact at each path's centre view only; along the path it is up to 4 degrees stale.

## 14. What a result means

PASS under the picked option: a winner as a variant of 183 (graduated; 183 keeps its record). FAIL: the leg and the
statue that failed, with the time by part naming the cause (pass cost, too few extra triangles, or the match).
INCOMPLETE: a control or a guard failed; nothing is claimed.

## 15. Open questions

1. The gate (section 9).
2. Match rule: median and 95th percentile together (planned), or the median only as in 204 and 183?
3. If the quick run's projection already says the sine pass loses on most statues, run the full timing anyway (a
   measured loss is a record) or stop and try a smaller network first (new training, about 1 to 2 hours on the GPU)?
4. Not settled from the repository: whether the tool's per-view frame time is a mean or a median over the 64 frames
   of a path. With a median, the rescoring frames (about 11 %) would hardly count for either field. To be read in the
   tool's source before the gate is confirmed, and stated in the gate file.
5. The cause of 204's erratic one-camera times is a reasoned guess (section 5); the side table tests it.

## Owner's picks (multiple choice, 2026-11-27, decision 345)

Gate (A) faster or equal to winner 183 within 1.5 % and more triangles skipped on the fresh views, on at least 4 of 5 statues, the match reported and not deciding; match rule = median and 95th percentile together; if the quick run projects a loss on most statues, stop and train a smaller network first.
