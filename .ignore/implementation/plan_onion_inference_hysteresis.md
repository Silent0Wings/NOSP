# Plan: idea 32's onion rebuilt as pure inference hysteresis, judged on inference removed (idea 127)

**Plan Status:** PLANNED 2026-11-15 (owner request: "judge it as a way to reduce inference, because that is the original goal"). Gate in section 2 PROPOSED, [ambigious] [need revision]: the owner confirms it by multiple choice before any run. Folder: `playground/127_onion_inference_hysteresis/`. Backlog: `onion-inference-hysteresis`. Lineage: a variant of idea 32 (the onion cache family); it also builds on ideas 56, 100 and 106 (their trained networks) and on the engine's onion gate code. Sources: audit `.ignore/audit/audit_2026-11-15_060923.md` (DOC-01), `doc/repport/repport_1.tex` lines 119-129, 582-609.

## 1. Idea

The onion was meant as an **inference hysteresis layer**: memoise the network's answer and keep reusing it while the camera stays inside a measured validity envelope around the pose where it was computed; run the network again only when the camera leaves the envelope. Its job is to remove inference, not to beat the model. What was built before measured something else:
- ideas 32 and 36 looked each view up independently by distance to prototypes and gated on answer quality (precision >= 0.97, hit rate >= 0.35); the prototypes never reached the precision bar, so the hit rate was 0 and nothing was skipped;
- ideas 68/69 gated on tree quality against SAH, not on inference removed;
- idea 99 measured frame time, but a miss rebuilt the whole mesh, and a hit needed the same small cell (audit 2026-11-14_052023, CODE-01);
- the report's "Idea 18 onion validity gating, PASS, skip rate >= 82 %" (`doc/repport/repport_1.tex:608,649`) has no playground idea or verdict; the engine code it describes exists in part (`include/nosp/neural/ValidityRadiusMap.hpp`, `AnisotropicRadiusMap.hpp`, `SpeculativeInferenceQueue.hpp`, `src/tools/OperationalLayerBenchmark.cpp`; plan `plan_onion_operational_inference_layer.md`, In Progress).

Idea 127 tests the hysteresis itself, under the playground rules, in front of three networks that already passed: idea 56's split classifier, idea 100's node-pruning network, idea 106's tile light-list network.

**The hysteresis rule (per network):** keep the last answer A computed at pose p0. At pose p, reuse A when ||x - x0|| <= r(theta) and angle(d, d0) <= beta(theta), where (r, beta) come from the engine's 16-bin anisotropic validity map for the direction theta of p0 (calibrated on training paths so that the reused answer stays within the fidelity budget below); otherwise run the network at p and set p0 = p. Optional second rule (an arm): a drift budget, recompute after K frames or when the accumulated motion exceeds a fraction of r.

## 2. Gate (PROPOSED, [ambigious] [need revision])

> for each of the three networks (idea 56's classifier on its three meshes, idea 100's network on idea 96's 9 merged meshes, idea 106's network on its 9 meshes), on held-out camera paths (8 per mesh, idea 99's orbit paths with idea 126's rotation walk, 240 frames, three speeds; the gate uses the middle speed), taking each mesh's worst of 3 seeds: (a) the median over meshes of the pooled per-frame decision time of the hysteresis arm (the envelope check on every frame plus the network's inference on the frames it recomputes, timed in C++ with a reused ONNX session) over that of running the network on every frame, < 0.5, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), < 0.5; and (b) fidelity: on at least 97 % of frames the reused answer equals the every-frame answer, or (where answers are masks or lists) differs by at most 0.1 % of its cells or pairs. An A/A control (two every-frame arms) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE. A PASS where the fixed-interval arm (recompute every K frames, K matched to the hysteresis arm's skip rate) is at least as fast at equal fidelity is recorded unearned with the verdict kept. Skip rate, fidelity per frame, worst-run streak of stale frames and the end-to-end frame-time effect are reported only.

Notes: the reference is the network's own every-frame answer, so the gate measures what the onion removes (inference), not whether the network is good; quality against the oracle is reported. The fixed-interval arm is the "no envelope" ablation; the isotropic-radius arm (one r, one beta) is reported.

## 3. Design and stages

| Stage | What | Outputs |
|---|---|---|
| `source` | pins: ideas 56, 100, 106 trained networks, states and configs; idea 99 / 126 path code by path; the engine gate headers (reused by linking, never edited) | checked pins |
| `tool` | this idea's tool at its pin, `--self-check` | log |
| `paths` | `split_hysteresis_paths`: training paths (calibration) and held-out paths per mesh, three speeds | `paths_*.csv` |
| `reference` | every-frame inference of each network along every path (the reference answers; CPU, untimed) | `ref_*.bin` |
| `calibrate` | the anisotropic map (r(theta), beta(theta)) per network and mesh on training paths, so the fidelity budget holds there (conformal quantile, as the engine's map) | `envelope_*.bin` |
| `guard` | the envelope must skip something and not everything (skip rate within [5 %, 99.5 %] on the calibration paths), else INCOMPLETE before timing; every mesh collected first | `guard_report.json` |
| `timing` | the tool replays each held-out path: arms every_frame, every_frame_b (A/A), hysteresis, hysteresis_iso, fixed_interval_K, drift_budget; per frame the decision time, whether it recomputed, the answer id | `frames.csv`, `phases.csv` |
| `score` | pooled time ratios, fidelity, unearned mark, failure breakdown | `scores.json` |
| `summary` | `gate_summary.md` with the failure-breakdown section | verdict |

Per-phase timing (`plan_failure_breakdown_standard.md` 2.1): lookup (envelope check), infer, decide; the inference runs in C++ ONNX Runtime with preallocated tensors; no allocation in the timed loop.

## 4. Cost

Reference inference along 3 networks x about 21 meshes x 8 paths x 3 speeds x 240 frames: minutes per network on CPU. Timing: CPU only (no GPU draw in the gate): about 1 h. Memory: small.

## 5. What this does not say

- Fidelity is to the network's answer, not to the true optimum; a hysteresis that keeps a wrong answer longer is still "faithful".
- Synthetic paths; abrupt real camera motion lowers the skip rate.
- The frame-time effect depends on how often the downstream work (rebuild, upload) follows a recompute; reported, not gated.

## 6. Execution log

2026-11-15: planned from the architecture audit (DOC-01) and the owner's statement of the onion's original goal; not coded.
2026-11-16 (owner request, performance rework; coded, not built, not run): (1) idea 100's network is read from idea 136's run (idea 100's layout and feature code; each seed's recorded ONNX file, e.g. T100k_1 seed 1337 kept train seed 1340; the path seeds keep the gate seed, they are camera paths, not a training split); the 136 state pins and the tool pin are empty until the main session fills them. (2) The per-frame check is O(1): a recompute caches the anchor's bin, r^2 and cos(beta) (the envelope lines are now `r beta r2 cosb`), so a frame costs 3 differences, 6 products and two compares; the network runs only on a miss (or the drift budget / first frame). The Python replay does the same (tested equal to the original rule); the tool's `--self-check` checks both and prints their cost. (3) The tool times check, feature copy, run, decode and idea 100's tree walk apart (`--tree`, the drawn mask, hashed and compared with the reference per frame), records the reason of each recompute (first frame, envelope miss, drift budget, fixed schedule, every frame: the fallback shares) and runs a measured ONNX Runtime thread count (1, 4, 8 on each network's first mesh and seed, logged in `thread_pick.json`). (4) The reference runs batched (`run_rows`, 65536 rows per call; idea 106 through a dynamic-row copy of its export) on 8 recorded threads. (5) The summary reports "lookup + miss inference per frame" (the gated number), the same with the walk and the feature copy, the reuse share, the fallback shares and the native hash match beside the gate.

### Proposals for the owner (2026-11-16; the gate is unchanged)

- The gate sentence names "idea 100's network"; it now comes from idea 136's run (the usable retrain, same layout). Proposed rewording: "idea 100's network (idea 136's usable retrain)". Not applied.
- The gated number is check + run + decode on recomputed frames; idea 100's walk and the feature copy are timed and reported apart. Proposed: count the walk inside the miss cost (the brief's "inference + walk"); it lowers the ratio slightly (it adds the same cost to every recompute of both arms). Not applied.
- INT8 / FP16 weights are not applied: the reference is the network's own every-frame answer, so quantising would change it. A reported quantised arm is the safe form.
- 2026-11-17 (tools/runq/record_verdict.py): full run INCOMPLETE (degenerate envelopes, timing not run: node_100|T100k_3|1337 DEGENERATE_NEVER_REUSES): numbers unknown. Hardware record VALID. owner_decisions item 92.
