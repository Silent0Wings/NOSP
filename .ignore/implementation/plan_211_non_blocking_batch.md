# Plan: idea 211, the shared hide-mask cache with one batched network call that never stalls the frame

Status: PLAN, 2026-11-26. Folder `playground/211_shared_cache_non_blocking_batch/`. A VARIANT of winner 209 in its own
folder: idea 209 (playground and winning_ideas) is read and copied, never edited.

## 1. Why (decision 315)

In idea 209's run 2 the shared cache loses to live culling on 3 to 6 of 27 paths. On those paths the network call takes
1.4 to 6.2 ms per frame on average at 640 copies; a frame with a call costs about 10 to 13 ms against a median frame of
0.58 ms. The hit rate does not separate winners from losers. The cost is how a miss is answered: separate network calls
whose results are read back inside the same frame, which makes the frame wait for the GPU.

## 2. Method (new arm `shared_async`)

Same cache, same distance-aware zone, same budget of 16 answers per frame ranked by screen size as 209's `shared`. Two
changes only:
1. A frame's misses go to the GPU as ONE batched call (one dispatch over all missing poses).
2. The result is NOT read back in that frame. It is read when the GPU reports it ready (a fence or an asynchronous
   buffer read, polled without waiting, at the start of later frames). Until then the copy is drawn whole (never a stale
   mask), exactly as 209 does for a miss that the budget did not answer. A key already in flight is not requested twice.

Reported arm `shared_batch_sync`: change 1 only (one batch, read back in the same frame), to separate the two effects.

## 3. Arms timed, same run, same 27 paths and scenes as 209's run 2 (160 and 640 copies of T100k_1)

`shared_async` (gated), `shared` (209's arm, unchanged code), `shared_batch_sync`, `per_copy`, `obj_frustum`,
`obj_frustum_pyr`, `tables_168`, `draw_all` and its A/A twin. 209's retrained networks are reused (pinned), nothing is
trained.

## 4. Gate: TO BE PUT TO THE OWNER by multiple choice before the full run

Proposed: whole frame time of `shared_async` below 209's `shared` at both scene sizes (ratio and upper end of the 95 %
range below 1, worst of 3 model seeds), and still below live culling and winner 168's tables at both sizes. Reported,
never gated: the number of paths where it loses to live culling (209: 3 and 6 of 27), the worst path ratio, the 99th
percentile frame time, wrongly hidden pixels weighted by screen size, copies drawn whole while an answer is in flight,
frames of delay until an answer arrives. Mine, named: the A/A control within 1.5 %, Turbo, the run alone, priming with
64 frames (as 209).

## 5. Fixes carried from idea-209-fixes

The summary's per-path line computed from the raw timing rows (209 prints 0 of 27); a hole count for `tables_168`; the
mixed scene stays a reported note.

## 6. Code

Copy of 209's tool as x211 (new target name, new file prefix), the new arms added beside the old ones; flow: source
(pins on 209's scenes, paths, networks) -> tool self-check -> parity (async masks, once arrived, equal the sync masks
for the same keys) -> timing -> score -> summary. Per-frame profile columns as 209 plus `inflight` and `arrived`.

## 7. OWNER'S GATE (multiple choice, 2026-11-26)

"Beat 209, live and tables": whole frame time of `shared_batch` below idea 209's `shared`, below live culling (the faster live arm per size) and below winner 168's tables, at 160 and 640 copies, ratio and upper end of the 95 % range below 1, worst of 3 model seeds. The gated arm is `shared_batch` (one batched call, no read-back), not `shared_async`: decisions 317 and 318. Mine: the stopwatch check within 1.5 %, Turbo, the run alone.
