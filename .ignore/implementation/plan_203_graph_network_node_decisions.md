# Plan: idea 203, a graph network over the tree for per-node decisions (variant of loser 184; held until idea 194 is read)

Status: PLAN DRAFT, 2026-11-26 (owner: "add them to queue with plan md of the new model family to use"). Nothing built, nothing run. The gate is NOT decided: it goes to the owner as a multiple choice before any run that could be a verdict. Training on the GPU only; inference timed on the CPU and on the GPU, batch 1 and batched; every report carries the time by part.

**Model family (nn-models skill): #95 graph neural network, in the sampled-neighbour form of #98 GraphSAGE.** Used so
far: #1 a single logistic unit per node (118), a small network per node (184), #2 for the node pruning family (100 to 136).

## Why this family
184 scored each of the 31 candidate nodes (top five levels) on its own features. A node's need to rebuild depends on
its parent and children: rebuilding a parent makes the children's rebuilds useless, and growth in a child shows first
in the child. Scoring nodes alone gave results that swung from 0.30 to 1.56 against the growth rule by mesh and by seed.
One or two rounds of message passing over the fixed 31-node top of the tree let each score see its neighbours.

## Condition
Only if idea 194 (the growth rule on small meshes, no network) shows that the rule leaves something behind: an oracle
arm clearly ahead of the rule at the same tree quality. If the rule is at the oracle, this plan is closed unbuilt.

## Design
- Data and tool as 184 (pinned; 184 is not edited): the dumps of per-node features per frame, the oracle labels.
- Network: node features -> two message-passing rounds over the parent-child edges of the 31-node top (mean of the
  neighbours, 16 hidden units) -> a keep/rebuild score per node; the top-most rule and tau calibration as 184, on more
  calibration paths than 184's 4 (my addition: 184's threshold was noisy).
- Native inference: the graph is fixed and tiny, so it is two small matrix products per frame in float32; expected a
  few microseconds (184's per-node network took 0.46 microseconds per frame; the frame is 20 to 370).
- The same model shape is a candidate for the node pruning family (100, 134 to 136) and node detail (102); noted, not
  built here.

## Read-out
Time and SAH against the growth rule and the engine rule per tier, per mesh and per seed; rebuilds per frame; the time by
part; inference on CPU and GPU.
