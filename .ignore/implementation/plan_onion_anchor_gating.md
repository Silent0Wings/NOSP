# Plan: idea 32's onion as the report's anchored validity gate, judged on inference removed (idea 131)

**Plan Status:** PLANNED 2026-11-15 (owner request: build the report's onion solution as an idea). Gate in section 2 PROPOSED, [ambigious] [need revision]: the owner confirms it by multiple choice before any run. Folder: `playground/131_onion_anchor_gating/`. Backlog: `onion-anchor-gating`. Lineage: a variant of idea 32 (the onion family); sibling of idea 127 (hysteresis of the last answer) and idea 132 (bucket answer table); it builds on ideas 56, 100 and 106 (their networks) and on the engine's onion gate code (reused by linking, never edited).
Source: `doc/repport/repport_1.tex:95-129` (the onion context and the 1-run vs N-run axiom), `:174-175` (Category 5), `:582-609` (Idea 18: concentric validity radius gating), `:649,663-667` (its unverified PASS: skip rate >= 82 %, rho >= 0.97); `plan_onion_operational_inference_layer.md` (In Progress); engine `include/nosp/neural/ValidityRadiusMap.hpp`, `AnisotropicRadiusMap.hpp`, `SpeculativeInferenceQueue.hpp`, `src/tools/OperationalLayerBenchmark.cpp`.

## 1. Idea (the report's onion, as written there)

- **Anchors on concentric shells.** Per mesh, anchor poses on the report's six shells R in {0.4, 0.6, 1.0, 2.0, 4.0, 8.0} R0, 32 directions each (192 anchors, Fibonacci lattice as the report). Each anchor stores the network's answer at that pose (a split, a mask, a light list).
- **A measured validity envelope per anchor.** A 16-bin anisotropic polar profile (r*(theta), beta*(theta)): in each of 16 directions around the anchor, the largest move and view-angle change for which the anchor's answer still matches the network's own answer within the fidelity budget (section 2), measured on probe poses (training side only), with a conformal quantile margin.
- **Runtime decision.** For the camera pose p: find the anchor of p's shell and direction cell; if p lies inside that anchor's envelope (distance and angle within the bin's (r*, beta*)), serve the anchor's stored answer: no inference (the report's CACHE HIT). Otherwise run the network at p (CACHE MISS) and, as the report's speculative prefetcher, queue the anchor next along the camera's motion so its answer is resident before the camera arrives (relevant when the answer is a GPU mask or list).

What it adds to idea 127: 127 reuses the last answer computed along the path (temporal hysteresis, no precomputation); 131 serves precomputed answers from a fixed spatial lattice of anchors (spatial memoisation), so a hit costs a table lookup even on the first visit.

## 2. Gate (PROPOSED, [ambigious] [need revision])

> for each of the three networks (idea 56's classifier on its three meshes, idea 100's network on idea 96's 9 merged meshes, idea 106's network on its 9 meshes), on held-out camera paths (8 per mesh, idea 99's orbit paths with idea 126's rotation walk, 240 frames; three speeds, the gate uses the middle one), taking each mesh's worst of 3 seeds: (a) the median over meshes of the pooled per-frame decision time of the onion arm (anchor lookup and envelope test on every frame, plus the network's inference on miss frames, in C++ with a reused ONNX session) over that of running the network on every frame, < 0.5, with the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109) < 0.5; and (b) fidelity: on at least 97 % of frames the served answer equals the every-frame answer (for idea 56: retention rho >= 0.97 of the every-frame split, the report's measure; for masks and lists: at most 0.1 % of cells or pairs differ). A pooled A/A control (two every-frame arms) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE. A PASS where idea 132's bucket arm (no envelope, always served) or the fixed-interval arm is at least as fast at equal fidelity is recorded unearned with the verdict kept. The hit rate (the report's 82 % claim), envelope sizes per shell, fidelity to the oracle and the end-to-end frame effect are reported only.

> PROPOSED rewording, the owner confirms (not applied; the gate above is unchanged): "in C++ with a reused ONNX session" becomes "in a GPU compute pass (the network evaluated on the GPU, its answer kept there)".

## 3. Design and stages

| Stage | What | Outputs |
|---|---|---|
| `source` | pins: ideas 56, 100, 106 networks, states, configs; idea 99/126 path code; the engine gate headers | checked pins |
| `tool` | this idea's tool (links the engine's `AnisotropicRadiusMap` and `ValidityRadiusMap` without editing them), `--self-check` | log |
| `anchors` | `split_anchor_lattice`: 6 shells x 32 directions per mesh; the network's answer at each anchor | `anchors_*.bin` |
| `envelopes` | probe poses around each anchor (training side), the 16-bin (r*, beta*) at the fidelity budget with a conformal margin | `envelopes_*.bin` |
| `paths` | held-out paths per mesh, three speeds | `paths_*.csv` |
| `reference` | the network's every-frame answers along the paths (untimed) | `ref_*.bin` |
| `guard` | hit rate within [5 %, 99.5 %] on calibration paths, every mesh collected first, before timing | `guard_report.json` |
| `timing` | replay: arms every_frame, every_frame_b (A/A), onion, onion_iso (one radius, one angle), bucket (idea 132's rule), fixed_interval_K; per frame the decision time, hit or miss, the answer id; `phases.csv` | `frames.csv`, `phases.csv` |
| `score` / `summary` | pooled ratios, fidelity, unearned marks, the failure breakdown | verdict |

## 4. Cost

Anchor answers and envelope probes: about 192 anchors x 64 probes per mesh per network on CPU, minutes. Timing: CPU only, about 1 h. Memory: anchor answers (masks up to 7k bits) x 192: under 1 MB per mesh.

## 5. What this does not say

- Fidelity is to the network's answer; a hit that keeps a wrong network answer is still faithful. Quality against the oracle is reported.
- Fidelity (the gate's (b)) is judged against the GPU every-frame arm of the tool (`diff_vs_every`: the served answer against that arm's answer, both on the GPU), not against the build stages' answers (2026-11-18 part 2).
- A dense anchor lattice raises the hit rate but also the offline cost and memory; the lattice size is fixed before the run.
- The report's 82 % skip rate was measured outside the playground rules; this idea is the governed test of it.

## 6. Conditional follow-up

If 127, 131 or 132 passes, the backlog entry `onion-adoption-candidates` becomes active (see `.ignore/todo/todo.md`).

## 7. Execution log

2026-11-18 part 2 (owner audit items 1 to 6; coded and tested, not run): (1) read_mlp checked against every ONNX file the flow loads (4 idea-56 files, 28 idea-100 files, 28 idea-106 exports made in a scratchpad): all pass, GPU forward equal to ONNX Runtime within 2e-6; read_mlp now reads transB 0 and refuses a Sigmoid that is not the last node; unit test added. (2) The CPU recheck is removed: the build answers follow the tool's rule (logit(tau)), compared at run time only with the tool's GPU answers. Measured share on 20 000 real probe poses before the removal: 56 5.9 % / 0.2 %, 100 31.4 % / 31.0 %, 106 100.0 % / 11.6 % (stored answers / probes). The one CPU work left is an untimed sample of 64 held-out poses per job, reported, declared as cpu_network_work. (3) Window overhead: the median of 200 empty windows per job is subtracted from every gated and lookup window (reported); the GPU timer is in its own window. (4) Fidelity is judged against the GPU every-frame arm (diff_vs_every). (5) The gate sentence is unchanged; PROPOSED rewording notes added beside it. (6) Pins refilled; tests and integrity: see the report.

2026-11-15: planned from `doc/repport/repport_1.tex` (the onion solution) at the owner's request; not coded.
2026-11-16 (owner request, performance rework; coded, not built, not run): (1) idea 100's network is read from idea 136's full run (idea 100's layout; each seed's recorded ONNX file and train_seed, e.g. T100k_1 seed 1337 -> train seed 1340; held-out paths keep the gate seed, they are not a training split); pins of the 136 states and the tool are empty until the main session fills them. (2) The per-frame lookup uses build-time constants written into the envelope file (X131ENV2: squared shell cuts, unit anchor views, squared radii, cos(beta), sector edges): no log, division, acos or atan2 per frame; the Python replay runs the same operations (tested equal to the original rule on random poses; the tool's `--self-check` checks the same and prints both costs). (3) Phases timed apart in the tool (locate, locate + test, feature copy, run, decode) with hit / miss / no-anchor counts; the ONNX Runtime thread count is picked per network by measurement over 1, 4, 8 (every-frame arm, logged in `thread_pick.json`); the untimed stages run with 8 recorded threads and batched calls (anchors blocked into one host call per 65536 probe poses; outputs streamed in bounded blocks; the tree decode vectorised level by level). (4) The summary reports "lookup + miss inference per frame" against the every-frame inference, with the hit and miss shares, beside the gate. (5) Fix found on the way: the tree answer was `kept and not removable` (it compared only groups that are never removed); it is now idea 100's drawn mask, `kept or not removable`, in Python and C++.

### Proposals for the owner (2026-11-16; the gate is unchanged)

- The gate sentence names "idea 100's network"; the network now comes from idea 136's run (same layout, the usable-network retrain). Proposed rewording: "idea 100's network (idea 136's usable retrain) on idea 96's 9 merged meshes". Not applied.
- INT8 / FP16 weights are not applied: the fidelity reference is the host network's own answer, so a quantised model would change the reference itself. If wanted, add a reported arm (quantised network on a miss, fidelity against the float network) rather than a gate change.
- The gate counts run + decode as the miss inference; the feature copy (memcpy of the frame's rows) is timed and reported apart. Proposed: count it inside the miss cost too (it is part of a real miss). Not applied.
