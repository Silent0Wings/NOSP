# Plan: idea 201, a radial basis network as the per-view tree picker (variant of loser 188)

Status: PLAN DRAFT, 2026-11-26 (owner: "add them to queue with plan md of the new model family to use"). Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any run that could be a verdict. Training on the GPU only; inference timed on the CPU and on the GPU, batch 1 and batched; every report carries the time by part.

**Model family (nn-models skill): #4 radial basis function network.** Used so far: #2 multilayer perceptron.

## Why this family
188's smooth 64x64 network lost to a nearest-view table on 7 of 9 meshes, after its training was repaired (run 2,
2026-11-26). The best plane changes sharply from view to view; a table of stored views holds that for free. A radial
basis network is a learned, compact nearest-neighbour: K centres in (direction, log distance) space, each with a width
and a vector of per-plane costs; the output is the kernel-weighted blend. Sharp where the data is sharp, K small.

## Room (188's record)
Claim mesh high_depth_complexity: default SAH 1.000, best kNN 0.944, oracle 0.846, the network 1.024. Almost 10 points
between the table and the perfect pick. crytek_sponza: the table already equals the oracle (0.842): no room there.

## Design
- Inputs, data, splits and references exactly as 188 (pinned; 188 is not edited). Centres initialised on the dense
  training views (k-means, the split seed fixed), then centres, widths and cost vectors trained on the GPU.
- K in a small grid (32, 64, 128, 256) chosen on the inner validation views only. Kernel: Gaussian on the angle and on
  log distance, two widths per centre.
- Native inference: K dot products and exponentials in float32, no allocation; a top-m shortcut (only the m nearest
  centres by angle) if K is large.
- Arms beside it, as in 188: the three kNN references, the oracle, the linear model, 188's network.

## Read-out
Per mesh: ratio to default SAH against the best kNN and the oracle; share of the kNN-to-oracle gap closed; pick time
(native CPU; GPU batch 1 and batched) against the kNN's; model size against the table's.

## Note on the test views
188 read its held-out views twice. A verdict here needs fresh held-out views (new dense directions with their own
seed); stated in the gate question.
