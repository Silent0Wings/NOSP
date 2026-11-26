# Plan: idea 198, motion-aware prefetch (velocity inputs first, a recurrent network only if it earns its place)

Status: PLAN DRAFT, 2026-11-26, from the owner's chat of that day. Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any timed build. Count first.

## Owner's idea
The path-based ideas never used a recurrent network. Train on thousands of slices of camera paths (4 continuous points),
collected at several velocities; the network learns the next likely value; at run time it takes one camera input plus
the velocity and says whether to infer, and how the prefetch should work, so that prefetch no longer hurts.

## My evaluation, recorded
- Right: motion is the missing input (192's network sees one pose); feedback lags by one step of movement; training
  across speeds is needed (at tiny steps feedback is already very good, at jumpy steps nothing predicts); the output
  "should we infer or prefetch at all" is the best part.
- Change: one pose plus velocity, or a fixed window of 4 points, needs no recurrent network; a plain network with those
  inputs does it with no state. A recurrent network earns its place only if longer history (acceleration, a turn
  building up) is shown to matter.
- Baseline to beat: next position = current + velocity (195's count measures its error).
- Limit: better prediction cuts stalls, not bytes; in 192 even the perfect predictor only tied feedback on total time
  with uploads counted. 196 may show the baseline's decision is much cheaper; then the win has to come from stalls.

## Steps
1. Read 195's count: error of the plain velocity guess; does look-ahead help.
2. Plain network with velocity and the last 4 poses as inputs, trained on the GPU on paths at several speeds; tested on
   speeds and path shapes it never saw; an output that gates prefetch on or off.
3. Only if step 2 beats the plain guess and history clearly helps: a small recurrent network against it.

The gate must count uploads (decision + stalls + prefetch). The same inputs are worth testing on 180's onion.
