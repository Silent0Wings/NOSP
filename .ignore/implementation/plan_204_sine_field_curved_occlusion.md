# Plan: idea 204, a small sine-activated field for the curved occlusion surface (variant of winner 183 and of 179)

Status: PLAN DRAFT, 2026-11-26 (owner: "add them to queue with plan md of the new model family to use"). Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any run that could be a verdict. Training on the GPU only; inference timed on the CPU and on the GPU, batch 1 and batched; every report carries the time by part.

**Model family (nn-models skill): #2 multilayer perceptron with sine activations (the SIREN form; the owner's pasted
proposal of 2026-11-26 on neural implicit surfaces). Not in the table as its own row.** Used so far: the curved field of
ideas 27, 179 and 183 (one weight set per anchor view, blended for the camera).

## Judgement recorded (owner asked yay or nay)
Nay to the pasted package (a network storing the shape itself, x y z in, distance out, four layers of 256, marching
cubes, photos): we have the mesh, the boundary we need moves with the camera, and that size dies on inference cost. Yay
to one piece: sine activations for the visible/hidden boundary, which is sharp and folded on self-hiding shapes, and a
distance-like output that gives a safety margin in real units ("hide only when at least this far behind").
Caution: in 188 sine and cosine inputs made the network worse (2026-11-26); this needs a count, not an assumption.

## Design
- 183's and 179's data, cells and views (pinned; winners are not edited). Hiding unit: spatial-partition cells.
- Field: (cell centre, camera position) -> two sine layers of about 32 -> one value; cells above a margin are hidden.
  The margin is the quality knob; wrongly hidden cells are reported, never gated.
- Scored for all cells in one GPU pass, as 183 does.

## Step 1: the count
On 183's four statues and 179's large meshes: cells wrongly hidden, cells wrongly kept, share hidden, and inference
time, against the current field at the same wrongly-hidden share. Go further only if it hides clearly more at the same
error with inference in the same range.
