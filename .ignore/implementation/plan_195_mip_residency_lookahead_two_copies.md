# Plan: idea 195, mip residency with look-ahead prefetch (two copies of the model; variant of winner 192)

Status: PLAN, 2026-11-26. Folder `playground/195_mip_residency_lookahead/`. Winner 192 is frozen and is not edited; this
is a new variant that reads 192's outputs. Owner's idea (chat, 2026-11-26): "deploy the same model twice, one to the gpu
and one to the cpu, and the prefetch happens in the gpu since we know that a gpu inference will arrive late, so for now
we use cpu cause cheap". Owner's multiple choice: no preference, so the recommended option stands: **plan it, count
first**. Nothing built, nothing run. The gate for the timed step is NOT decided.

## 1. What 192 showed

Third timed pass, per view, learned against previous-frame feedback (microseconds; T100k / T250k / T500k):

| Part | Learned | Feedback |
|---|---|---|
| Decision (network 6 / 14 / 30, plan step 15 / 62 / 173) | 27.9 / 83.3 / 194.7 | 31.5 / 92.7 / 234.1 |
| Stall uploads | 1.7 / 2.4 / 4.6 | 3.1 / 6.6 / 16.2 |
| Prefetch uploads (reported only) | 23.1 / 66.8 / 136.5 | 4.4 / 7.7 / 15.0 |

192 wins on decision plus stall (11, 13, 19 % faster). With prefetch time added it is 35, 42 and 26 % slower: it uploads
4 to 5 times feedback's bytes, and about 95 % of its charged bytes are prefetch. The network swaps mips in and out.

## 2. What the owner's idea changes and what it does not

- The prefetch cost is the bytes sent to the GPU, not inference. A GPU copy of the model does not by itself reduce bytes.
- What holds: prefetch is about the future, so its decision can arrive late. A GPU copy can score a batch of predicted
  upcoming views in one call (192's step 1 measured 4 to 17 microseconds per view batched, about 300 for one view per
  call), which a per-view CPU call cannot afford.
- The batch of upcoming views gives a signal the single view lacks: whether a mip is wanted across several coming views
  (prefetch it once, keep it) or for one view only (do not prefetch, do not evict what was just loaded).

## 3. The design

- **CPU copy (now):** 192's network, unchanged weights, decides the current view's residency inside the frame, as in 192.
- **GPU copy (later):** the same weights, on the GPU, scores K predicted upcoming views in one batch every N views. The
  upcoming poses are extrapolated from the last two camera poses (constant velocity); K and N are settings.
- **Prefetch rule (the part that cuts bytes):** prefetch a mip only if the look-ahead batch wants it in at least M of the
  K views; never evict a mip uploaded in the last H views unless the byte budget forces it. M and H are tuned on training
  paths only.
- **Stalls:** unchanged from 192 (a needed mip that is missing is uploaded at once).
- Same 1 % byte budget as 192 and 113. Feedback is the baseline; 192's arm is the second reference.

## 4. Step 1: the count (no timing, no tool)

On 192's meshes, texture seeds and coarse path (fresh texture seeds, not the ones 192's test read), replay the three
arms in Python and count per view: stall bytes, prefetch bytes, uploads, missed needed bytes.

Read-out, per tier: look-ahead arm's total charged bytes against 192's arm and against feedback; its stall bytes against
both. The count is a measurement: PASS means valid only.

**Stop rule (my addition, named as such):** the timed step is built only if the look-ahead arm's total charged bytes
are below 192's arm in every tier while its stall bytes stay below feedback's. If not, the result is recorded and the
timed tool is not built.

Also counted: how wrong the extrapolated poses are (angle to the true next poses), since a poor guess is the first
suspect if the count disappoints.

## 5. Step 2: the timed run (only if the count says go; gate by the owner's multiple choice first)

Proposal for the gate question, with my additions named there: the gated number is the **total** per view, decision plus
stall uploads plus prefetch uploads, against feedback; the GPU batch call's time (transfer and read-back included) is
charged to the view that issues it. Reported beside it: decision plus stall alone (192's gated number), bytes, and the
time of each part with shares. Control limits 1.5 % (the owner's limits for 192). Turbo, power guard, no session
activity during timing.

## 6. Code

- New folder only; 192's flow, tool and outputs are read, never edited (pins on every file read).
- Step 1: `scripts/run_flow.py` and a small replay module; GPU inference through torch on CUDA for the batch (inference
  only; no training: 192's stored weights). Float32, no per-view allocation in the replay loop.
- Step 2 would copy 192's tool into the new folder (x195) and add the batch call and the prefetch rule.
- Tests: the prefetch rule on toy sequences, the pose extrapolation, byte accounting equal to 192's on the unchanged arm.

## 7. Risks

- Camera motion on the coarse path is jumpy (113's walk): constant-velocity extrapolation may be poor there. The fine
  path, where the previous frame is already a good guess, is where look-ahead should be easy but also where 192 lost to
  feedback in the count (reported only).
- Cutting churn may bring stalls back. The count shows both sides before anything is timed.

## 8. Added 2026-11-26: approximation arms (the owner's suggestion)

Counted beside the look-ahead arm, each as a rule on 192's stored network: (a) hold: no eviction for H views after an upload; (b) confident-only prefetch: only entries above a score threshold, budget may stay unused; (c) feedback plus extras: feedback's set plus the network's most confident entries; (d) averaged scores: an exponential average of the scores over the last views; (e) level hysteresis: a texture keeps its loaded level unless the wanted one is two or more levels away or has been wanted for several views; (f) nearest level in place of a stall: a missing level is served by a loaded neighbour, no upload. For (e) and (f) the quality loss is reported beside the gain: the share of views with a texture one level off, and for how many views. Settings tuned on the training path only.
