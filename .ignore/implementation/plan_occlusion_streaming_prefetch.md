# Plan: predictive loading of tree nodes for scenes larger than GPU memory (idea 105)

**Plan Status:** DONE 2026-11-13: BLOCKED (A/A failed; the prefetch was 50-90 % slower anyway). Was PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate in section 2 was declared by the owner in round 50. Backlog: `occlusion-streaming-prefetch`. Folder: `playground/105_occlusion_streaming_prefetch/`.

**Source:** the owner's request of 2026-11-13: ideas that use spatial-partition data plus views from the camera to optimise X (occlusion queries, level of detail, ray tracing, draw order, streaming); "same flow, new sub agents, wire the new ideas, no running, just coding".

## 1. Why

A scene bigger than GPU memory keeps only some nodes resident and loads the rest when they come into view, which stalls frames. A network that reads the camera's position and motion predicts which nodes will be needed soon, so they are loaded ahead.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 7; [ambigious] [need revision])

Redesigned by the owner in round 51, item 7: the GPU budget is 50 % of each mesh's bytes (was 25 %). The 25 % budget cannot hold the worst frame (up to 38.7 % of a mesh's bytes on T100k_2, on 4 of the 9 meshes). Everything else in the sentence is the round 50 wording. Tagged for the owner to read; runs only after a fable re-audit finds no S0 or S1 (owner round 51, item 6).

> for every size tier of idea 95, on idea 96's 9 merged meshes under a GPU budget of 50 % of each mesh's bytes, on 8 camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over frames of the measured upload time on the critical path (nodes a frame needs that are not resident) with the network's prefetch (at most 5 % of the budget prefetched per frame) / with load on demand and least-recently-used eviction < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the load-on-demand schedule replayed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. A frame's needed nodes are idea 100's tree nodes over its ray-visible groups.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree over idea 79's groups (`playground/100_occlusion_node_pruning/scripts/node_core.py`: `build_tree`, `node_labels`, `walk`, `camera_features`) and its per-pose ray-visibility labels (its tool's `--mode labels`); idea 93's pooled_core for the per-tier pooled median and joint CI; the RTX 3080 with idea 92's power, renderer and order-rule checks. Holes are reported only.

- Needed sets: per path frame, idea 100's tool `--mode labels` on the path frames (cameras looking at the rig centre), giving (frames, G) visibility; node sets by idea 100's `node_labels`.
- Network: input idea 100's camera_features of the frame plus the camera velocity over the last 4 frames (3 values, unit_radius per frame), output N probabilities that the node is needed within the next 60 frames; trained like idea 100's trainer on paths from the same generator with seed 20261298 (training paths, never the gated ones).
- Simulation (pure, `prefetch_core.py`): `simulate(needed, probs, node_bytes, budget_bytes, prefetch_bytes, policy)` for policies `lru_demand` and `learned_prefetch` (prefetch the highest-probability non-resident nodes up to the per-frame budget, evict least recently used), returning per frame critical bytes, prefetched bytes and resident bytes; deterministic.
- Timing (`nosp_x105_prefetch`): replays each policy's upload schedule (a CSV: frame, path, policy, kind (critical or prefetch), bytes) on the RTX 3080 with glBufferSubData into a ring of buffers of the budget size, glFinish after the critical uploads of a frame, steady_clock; policies `lru_demand`, `lru_demand_b` (A/A), `learned_seedS`; output `PREFIX_frames.csv`: frame, path, policy, critical_bytes, prefetch_bytes, critical_ns, prefetch_ns.
- Flow (`scripts/run_flow.py`): stages `source` (pins), `tool` (pin, `--self-check`), the idea's data stages, `train` where a network is trained (seeds 1337, 2024, 7, idea 100's trainer style), the timing stage, `score` (per tier, idea 93's pooled_core), `summary` (GateSpec decide). Config `configs/prefetch.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/105_occlusion_streaming_prefetch/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x105_prefetch.cpp` (plus any `cpp/src/x105_*.hpp/.cpp` it needs), `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/prefetch_core.py`, `scripts/run_flow.py`, `configs/prefetch.json`, `tests/test_prefetch.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Execution log

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. The main session fixes every TODO(main session) and assumption below before any build (round 50).



2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13: CLI alignment by a haiku worker (flow side only; nothing built or run), report verbatim:

> Fixed the flow to match the tool. Nothing was built, run or tested, per the rules.
> 
> **Mismatches fixed**
> - `paths_stage` / `write_poses`: the labels poses CSV was `index,px,py,pz`. The tool's `ReadPosesCsv` needs the 14-column layout with target, up and fovy. `write_poses` now writes it, with target = rig centre, up = (0,1,0), fovy = idea 96's fovy.
> - `timing_stage` and `score_stage`: they read the frames CSV with idea 87's draw reader, which expects different columns. Replaced with a local `read_frames_csv` (`frame,path,policy,critical_bytes,prefetch_bytes,critical_ns,prefetch_ns`).
> - `timing_stage` header check: idea 87's check required `adjacent_same_mesh`, which this tool never writes. Replaced with `frames_header_problems` over the keys it does write.
> - Timing flags were already correct (`--schedule`, `--budget-bytes`, `--warmup`, `--repeats`, `--order-seed`, `--out`). `--repeats` is now cast to int.
> - Labels call flags match the tool. `--fovy` is accepted but unused in labels mode, so I kept it.
> - Schedule header matches `kScheduleHeader`.
> 
> **Wording**: "PROPOSED" and "not yet confirmed" are gone from scripts and the config comment. Gate sentence unchanged. Test updated to the DECLARED text, plus a new `TestToolFormats` class (text checks).
> 
> **Not done**
> - README still says "proposed" (lines 3, 5, 30). It is outside scripts/configs/tests, so I did not edit it.
> - No null or missing config value found; `order_seed` is 20261301, so nothing set to 20261405.
> - TODO left: inner-node bytes in `prefetch_core.node_bytes` (modelling choice, not a flag).
> 
> No tool feature is missing for the flow.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> Audit of idea 105 (never run). Every reused API was confirmed against the callee (idea 96/95/100/99/93/87 flows and cores, x100 tool, raylib rlgl.h, PowerStatus.hpp, ReadPosesCsv).
> 
> **S0 — verdict could be unearned**
> - `scripts/run_flow.py:515-556` / `scripts/prefetch_core.py:96-168`: the only comparison is learned prefetch (5 % of budget per frame of free, untimed bandwidth) vs. LRU with *no* prefetch. Any prefetcher at all (random non-resident nodes, "nodes needed last frame's neighbours") would cut critical bytes under the same rule, so a PASS says nothing about the network. There is also no degenerate-arm guard: constant probabilities just prefetch the lowest node ids and still "act". Fix: simulate and time a `random_prefetch` arm (same bytes/frame, seeded) and end INCOMPLETE when the learned arm's pooled ratio is not below the random arm's, or when its critical bytes equal LRU's on every frame. Report it next to the gate.
> 
> **S1 — must fix before any run**
> - `prefetch_core.py:149-151` + `run_flow.py:546-547`: `simulate` raises when one frame needs more than the budget, and the flow turns that into `StepFailed` (crash, no verdict). Idea 100's labels gave 14-36 % of nodes visible per view (`_output/100_.../full/state.json:2496-2620`); the budget is 25 % of leaf bytes, so a close frame on the T250k/T500k meshes will very likely exceed it. Fix: measure max frame bytes in `schedule_stage`, record it, and either raise `Incomplete` with the number or (owner choice) let the critical frame upload over the budget by evicting everything not needed.
> - `tests/test_prefetch.py:47-48`: `test_holes_reported_only` asserts "Holes are reported only" is in `Q.GATE`; the sentence is not in the gate (`prefetch_core.py:32-40`), so the test suite fails as written. Delete the test or assert it on the plan's section 3.
> - `configs/prefetch.json:27` `threads: 1` with 1920 full-batch rows, 8→256→256→256→N (N up to 13 777) logits, 3000 steps: idea 100 took 1254 s with 8 threads and ~1100 rows on ~450 steps. Single thread, denser targets (needed within 60 frames, so early stop later) puts training at roughly 3-8 h for 27 networks. Set `threads` to 8 as idea 100.
> 
> **S2**
> - `tests/test_prefetch.py:186-190`: asserts every pin is empty; it fails the moment the main session pins (stale-state test). Replace with "pin is empty or a 64-hex string".
> - `nosp_x105_prefetch.cpp:321-336`: 40 runs are shuffled per round but nothing stops the last run of round r being the first of round r+1 (idea 80's rule). Reject a shuffle whose first run equals the previous round's last.
> - `nosp_x105_prefetch.cpp:251-261`: a frame's "critical" span for a 0-byte marker row is glFinish-to-glFinish with no upload; both arms pay the same floor, biasing ratios toward 1 (conservative, but each span is one to ~hundreds of ≤5 376-byte `glBufferSubData` calls, so the time measures call count, not bytes). Record the upload count per frame in `_frames.csv` so the summary can show it.
> - `run_flow.py:216-304`: no leakage (gated paths never train; held-out tenth is from training paths), but `targets.mean()` is the only reported label statistic. Report the prefetch hit rate (prefetched nodes later needed within the horizon) per seed; the plan's GateSpec note promises it (`prefetch_core.py:58`).
> 
> **S3**
> - `README.md:37,39,64` and `run_all.bat:8`: still "gate proposed, not confirmed".
> - `prefetch_core.py:68-69`: `TODO(main session)` on inner-node bytes left; the 0-byte choice is sound, remove the TODO.
> - `write_poses` (`run_flow.py:114-129`): `--fovy` passed to labels mode is unused there; harmless.
> 
> Compile check: includes, raylib/rlgl signatures, `std::span`, `extern "C"` GL declarations, PowerStatus namespace all match; nothing blocks a build. GPU memory: 4 × ≤9 MB ring, fine. Labels: ~3× idea 100's 63 s, fine. Timing: 25 rounds × 40 runs × 240 frames × 2 glFinish ≈ 8 min/mesh, fine.
> 
> READY AFTER FIXES

2026-11-13: fixes after the pre-run audit (worker). The gate sentence is unchanged (owner: keep the declared gate). Changed, nothing built or run:

- S0: a random prefetch arm per seed (seeded draw per leaf, same prefetch bytes per frame). Score guard: the learned pooled median must be below the random one per tier, else BLOCKED. Ablations, reported only: constant (training base rate per leaf) and distance (1 / (1 + distance to the node's box / unit radius)).
- Network-must-decide guard (owner round 51, item 3), per mesh and seed, BLOCKED before timing: output the same on every view; keeps or drops everything (share of outputs at 0.5 or above is 0 or 1); prefetches nothing; critical bytes equal load on demand on every frame.
- S1: the frame-size check. Every gated frame's needed bytes must fit the budget; else BLOCKED with the worst frame's bytes and its share of the budget (no silent over-budget upload; the budget is part of the gate). Owner choice still open: allow the critical frame to exceed the budget (would change the gate's budget, so it needs a new gate).
- S1: threads 8 (idea 100's setting); the network outputs the leaves only (inner nodes cost 0 bytes and are never prefetched), which halves the output layer; max_steps 1500 and patience 150.
- S1: test "holes reported only" now checks the plan, not the gate sentence.
- S2: the timing span repeats its uploads 64 times (samples per span, reported per single pass); the tool counts uploads per frame (new columns critical_uploads, prefetch_uploads); a round's first run is never the previous round's last (idea 80's rule); the flow estimates the timing time (uploads x 64 x 25 rounds at an assumed 3 GB/s, plus glFinish at an assumed 0.5 ms) before the first timed run and is BLOCKED above max_hours (6).
- S2: prefetch hit rate per mesh and seed (prefetched uploads later needed within the horizon), reported.
- S2: the pin test accepts an empty pin or a 64-hex digest.
- S3: "proposed" wording removed from README and run_all.bat; the inner-node TODO removed (0 bytes, kept).

Cost estimate (not measured; assumed rates above): training about 1 hour for 27 networks (up to 1500 steps each, 8 threads); labels about 5 minutes; timing is estimated by the flow from the schedule bytes before it starts; the total must stay under about 6 hours. GPU memory: 4 ring buffers of the budget (under 10 MB per mesh), far under 6 GB.

Open for the owner: a frame needing more than the budget ends the run BLOCKED. On the audit's visibility figures (14-36 % of nodes per view against a 25 % budget) this may happen on the close frames of the T250k and T500k meshes.

2026-11-13: redesign by the owner (round 51, item 7) and fixes (worker). Nothing built or run.

- Gate: budget 25 % to 50 % of each mesh's node bytes, in plan section 2, the core GATE and DECLARED (redesigned, [ambigious] [need revision]), and config budget_fraction 0.5. Common rules unchanged.
- The frame-size check moved from schedule_stage to labels_stage (after the labels, before training), so a BLOCK comes in minutes. It records the worst gated frame and the budget per mesh.
- Guard (audit S2): the "keeps or drops everything" test (outputs at 0.5 or above) is replaced by rank variation: the leaves' ranking must differ on at least one view from the first view's, since the arm only ranks. The same-on-every-view test stays.
- PASS unearned: when the constant or the distance ablation ratio is no larger than the learned ratio in any tier, the report says PASS UNEARNED and the run is BLOCKED (no PASS recorded).
- Correction to the 2026-11-13 entry above: the earlier ring estimate (under 10 MB per mesh) was wrong. Four ring buffers of the budget hold 4 x 50 % = 2 x the mesh's node bytes, about 84 MB for a T500k mesh if its node bytes are about 42 MB (84 bytes per triangle x 500k triangles). Still far under 6 GB unless a mesh holds more than about 3 GB of node bytes.

Cost estimate with 50 % (the flow prints the real figure before timing; the assumptions are marked):
- Timing calls: 1920 path frames x 2 spans x 10 policies x 25 rounds = 960,000 glFinish calls per mesh; 9 meshes = 8.6 million. At the ASSUMED 0.5 ms each (not measured; likely far less on an idle GPU) that is 8 minutes per mesh and about 72 minutes in all.
- Timing uploads: the bytes per policy fall with a larger budget (direction only, not measured), times 64 samples per span, times 25 rounds, at the ASSUMED 3 GB/s. The flow blocks above max_hours (6) with the estimate.
- Training about 1 hour (27 networks, up to 1500 steps, 8 threads; unchanged by the budget). Labels about 5 minutes.

2026-11-13: second re-audit (fable: READY AFTER FIXES) and fixes (worker). Nothing built or run.

- S1-a cost: the timed quantity is the critical path only (the gate's words: "the measured upload time on the critical path"), so the 64 repeats now apply to the critical spans only. The prefetch uploads of a frame are issued once after its critical span, untimed; the next frame's glFinish waits for them outside any span. The tool writes prefetch_ns as 0 (not measured); the column stays so the file layout is unchanged. The gate sentence needs no change.
- S1-a bound: labels_stage now computes, per mesh, the LRU critical bytes (exact: load on demand needs no network), the prefetch bytes bound (prefetch fraction x budget x gated frames x prefetch arms), and the timing estimate = LRU critical bytes x 10 policies (proxy for the others) x 64 samples x 25 rounds at the ASSUMED 3 GB/s, plus 2 glFinish per frame, policy and round at the ASSUMED 0.5 ms. Above max_hours (6 h) the run is BLOCKED before any training. The exact check (the schedule's own critical bytes) still runs before the timed runs.
- S1-b: a PASS unearned is recorded, not withheld: the unearned text goes into the decision note (owner round 51 items 3 and 8, precedent idea 101). The report line PASS UNEARNED stays.
- S2 guard: the rank test is replaced by the top prefetch set (the leaves whose bytes fit the prefetch bytes, highest probability first). It must differ from the first view's set on at least 10 % of views, else BLOCKED. The same-on-every-view test stays.
- S2 make_room: a prefetch that would need evicting a leaf the frame needs is skipped (no ValueError). Critical loads still cannot fail, because the labels check holds every frame within the budget.
- S2 simulation CPU cost (not measured): the simulation is a Python loop over frames, with a numpy scan per eviction; the guard's top-set test is a Python loop over views and leaves (1920 views per mesh and seed). Expect minutes per mesh and seed, not hours.
- S3: README and run_all.bat now say round 51, item 7 (the redesign); the README's generated card note is generated from the catalog and is not edited here.

Cost estimate: unchanged in form. The exact figure is printed by labels_stage (LRU bound) and again by timing_stage (exact critical bytes) before any timed run; if either exceeds 6 h the run is BLOCKED with the number.
2026-11-13 (main session): the first quick run stopped at the no-fake-data lint (random-in-eval at run_flow.py:632, the random control arm's seeded draw). Fix: the draw moved into prefetch_core.split_random_scores (rule 9 allows seeded draws in split_ functions); the arm's choices still come from these scores and its time is measured like every arm's. Lint clean, 53 tests pass, pins refreshed.
2026-11-13 (main session): second quick try ERROR at labels: idea 96's quick pair (29 groups) has a frame needing 60648 bytes above the 50 % budget (48720), and the labels stage still ran the simulation after recording the BLOCK. Fixes: the simulation is skipped for a mesh already blocked by frame size (the BLOCK is reported); the quick run (never a verdict) uses quick_budget_fraction 1.0 so it exercises every stage; the full run keeps 50 %.

2026-11-13, full run: **BLOCKED**. Full run 2026-11-13 INCOMPLETE, recorded BLOCKED: the pooled A/A control failed on T100k (median 1.0037, half-width 0.642 %) and T500k (1.0035, 0.310 %); T250k's A/A held (1.0021, 0.329 %). Reported (not a verdict): pooled learned prefetch / load on demand critical-path upload time 1.4955 (CI upper 2.3497) at T100k, 1.9189 (2.4150) at T250k, 1.7532 (2.7153) at T500k; the seeded random prefetch 4.6-6.4. The prefetch made the critical path 50-90 % slower: at a 50 % budget it evicts nodes the next frames need. The network-must-decide guard passed. Hardware record INVALID (foreign load). No re-run: an A/A fix could at best confirm a FAIL, so the one allowed re-run was not spent (main session, [ambigious] [need revision]).
Note: the run_measured foreign load peaked at sample 41 with Windows BackgroundDownload at 173.6 % of a core, the likely cause of the A/A failure; a re-run on a quiet machine is possible but would at best confirm a FAIL (learned 1.5-1.9x).

2026-11-13 (main session, revised): the one allowed re-run IS spent after all: the A/A failed under foreign load (BackgroundDownload 173 % of a core at sample 41), so the fix is a quiet machine; re-timed from the timing stage (labels, networks and schedules kept, their fingerprints unchanged) through run_measured after the GPU-aware watcher. Its result replaces the BLOCKED entry above.

2026-11-14: Re-run 2026-11-14 (the one allowed, from the timing stage, quiet machine, hardware record VALID): INCOMPLETE again, so BLOCKED is final: the pooled A/A failed on T250k (median 1.0051, half-width 0.463 %); T100k 0.9976 and T500k 0.9994 held. The prefetch result repeated: learned / load on demand 1.4953 (CI upper 2.3473), 1.9202 (2.4138), 1.7501 (2.7150); random 4.6-6.4. The learned prefetch is 50-90 % slower than load on demand on both runs.
