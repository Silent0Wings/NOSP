# Plan: idea 241, winner 145's table against live culling that never waits

Owner's answer of 2026-12-01 to the open question of ideas 239 and 240: "Build the arm and run".

Scope line: no model infers on the spatial partition here. It is a check of the baseline of winner 145 (a stored table),
asked for by the owner.

## What was missing

Ideas 239 and 240 timed their fair baselines (live_prev, live_prev2) as mask draws: the previous frame's visible set drawn
with one multi-draw, and no occlusion query issued. A real culler of that kind must issue its queries every frame.

## The arm

A copy of winner 145's tool in this idea's folder (cpp/), built as build-variants/x241. One more arm kind, `prev` and
`prev:K`. Per draw iteration, inside the timed region:

1. read the previous frame's query results without waiting (result available, then the result; a late result counts as
   visible);
2. build the merged draw ranges of the clusters that passed and draw them with one multi-draw;
3. issue one any-samples query per cluster box for this frame (colour and depth writes off), for the next frame.

Two sets of query objects swap after each frame. Before the first timed frame one untimed pass draws everything and issues
that frame's queries. Arms: live_nw (K = 1) and live_nw16 (K = 16). Winner 145's own tool and folder are not edited.

## Run

Idea 240's paths, frames, timing settings and all its arms, plus the two new arms. Validity gate only (the A/A control).
Reading rule fixed before the run: the table against the FASTER of live_nw and live_nw16 on each mesh and path.
Holes of the new arms are counted from the sets the tool reports it drew, against the waiting culler's visible sets.

Estimate 85 minutes (idea 240 took 51; the two arms add about 16 by the quick run's times), limit twice that per stage.

## Result

See the catalog's gate note and decision 420.
