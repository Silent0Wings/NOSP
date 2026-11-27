# Plan: idea 217, a learned per-node rebuild picker for drifting motion (variant of winner 205; follows idea 203)

Status: PLAN DRAFT, 2026-11-27. Folder `playground/217_drift_node_picker/` (new). Nothing built, nothing run.
Backlog and queue id: `idea-203-drift-network`.

**OWNER'S PICK (multiple choice, decision 340):** "build the graph network for drifting motion only", trained on the
GPU, inference counted in the gate.

**THE GATE IS NOT DECIDED.** Section 11 lists four candidate gates. The owner picks one by multiple choice before any
run that reads the held paths. No answer is not a yes.

**Model families (nn-models and ml-inference-speed skills):** tree ensembles first (random forest, gradient-boosted
trees), as the memory rule tree-models-first-for-tabular requires; then #95 graph neural network in the sampled-neighbour
form of #98 over the fixed 31-node top of the tree. A per-node network (#2, idea 184's shape) is an extra reported arm.

## 1. What is known (all read from the repository)

- Winner 205's growth rule: refit every box; rebuild a top-five-level subtree when its box area passes 2.5 times its
  area at its last rebuild. Frozen. Its threshold was chosen on short motion that returns to its start.
- Idea 214, drift, 400 frames, 12 test meshes: an update with the growth rule costs 20.40 microseconds. Refit 13.27
  (65 %), rebuilds 6.16 (30 %), second refit 0.81, the rest 0.17. It is 26 % faster than the engine rule. Its tree is
  18 % worse than the engine's in frames 1 to 32 and equal after frame 200. It rebuilds mostly early: 0.52 subtrees per
  frame in frames 1 to 32, 0.016 after frame 200.
- Idea 203's recount, drift: a perfect picker avoids 76.9 % of the growth rule's rebuilt nodes with a tree no worse
  (median; per mesh 64.1 to 82.1 %). Bound on update time saved: 23.2 %, about 4.7 of the 20.40 microseconds, before
  the picker's own cost. This bound is a model, not a measurement.
- Idea 184, same tool, T100k: the feature build cost 1.01 microseconds per frame and its 7-8-1 network 0.54 (0.46 in
  the README's summary). So a picker like 184's costs about 1.5 microseconds per frame: 7 % of the drift update.

Three cautions I found while reading the recount file (`recount.json`, drift):

1. The "perfect picker" is the tool's oracle arm: rebuild a node when its refit cost is above R times the cost of a
   fresh split, R from a grid of 15. The 76.9 % uses the best R **per mesh, chosen after the fact** (1.35 to 3.0). With
   one R for all meshes the figure is lower: at R = 1.2 the tree is no worse on 12 of 12 meshes and 50 to 71 % of rebuilt
   nodes are avoided; at R = 1.35 it is 62 to 74 % with one mesh 0.4 % worse.
2. The tree cost is not smooth in R (for example mesh F1_T100k_1: 1.6 % worse at R 1.75, 18.5 % worse at R 2.0). A
   picker near that edge can lose quality suddenly. The plan keeps a safety rule (section 6).
3. Inference is paid on all 400 frames, while most of the saving is in the first 100. Budget: 4.7 microseconds of
   possible saving, minus about 1.5 for a picker like 184's, leaves about 3.2 (16 %). A graph network with 16 hidden
   units and two rounds is about 54 thousand multiply-adds per frame, which I estimate at 2 to 3 microseconds even with
   AVX2: most of the saving. So the network's size is part of the test, and it is chosen under a cost limit (section 5).

## 2. The four failure checks (memory learned-idea-failure-pattern)

- **Model for the data:** per-node inputs are about 12 numbers, tabular, and the answer is a yes or no with jumps. Trees
  fit that; they go first. The graph network is the owner's pick and is built beside them; its claim is that a node's
  answer depends on its parent and children.
- **Data density:** 96 training paths of 400 frames on 8 meshes, 31 nodes per frame, several trajectories: about 5
  million rows. Frames of one path are alike, so the real sample is 96 mesh-path pairs; idea 184 calibrated on 4 paths
  and swung from 0.30 to 1.56 by mesh. Validation is on separate paths, with folds by mesh.
- **Inference format:** flat float32 arrays inside the C++ update, no allocation, no Python, one thread, AVX2 over the
  31 nodes. Measured alone before any timed run.
- **Where it runs:** the update is CPU work, so inference is on the CPU (owner's rule, memory gpu-inference-rule). The
  GPU round trip is measured and reported, not used.

## 3. Data: meshes, paths, seeds

Trees and group tables are read from winner 205's frozen output (pinned by sha256, as idea 214 does). Motion is idea
214's drift generator (`long_motion.py`, `drift_path`), called by path, same settings (400 frames, slab share 0.25,
shift 0.1), `motion_seed` 20261118. Path ids used so far: 0 to 95 (winner 205), 96 to 103 (idea 214 and the recount).
This idea uses ids 104 to 139 only.

| split | meshes | path ids | paths | used for |
|---|---|---|---:|---|
| train | 205's 8 calibration meshes (C1 to C3) | 104 to 115 | 12 each | labels, fitting |
| validation | the same 8 meshes | 116 to 123 | 8 each | sizes, thresholds, the choice of the gated arm; folds by mesh (4 folds of 2 meshes) |
| held | 205's 12 test meshes (F1 to F4) | 124 to 139 | 16 each | the timed run and the gate, read once |

Stated plainly: the held paths are new, the held meshes are not. Winner 205's gate, idea 214 and the recount read those
12 meshes on other paths. The calibration meshes were never read on drift. Drawing new meshes is an open question
(section 14). Disk: about 14.4 MB per path, so about 5 GB of motion files; free space is checked first.

## 4. Labels and inputs

**Labels.** Per frame and per candidate node (31 nodes, depth 0 to 4), from the live tree after the refit:
- the true ratio: refit cost of the node's subtree over the cost of a fresh split of the same groups (idea 184's dump
  target, in log form);
- the oracle's choice at R*: does the oracle rebuild this node as a root, yes or no. R* is ONE ratio for all meshes,
  chosen on the training paths as the ratio that avoids the most rebuilt nodes with a tree no worse than the growth
  rule on every training mesh.

Trajectories dumped: the growth rule at 2.5 (the states the gate's reference sees), the oracle at R* and at one grid
step each side (the states a good picker sees). Then one more round: the first trained picker is replayed, its own
states are dumped and labelled, and the models are refitted on the union (my addition; idea 184 trained only on
growth-rule states).

**Inputs per node** (float32; read from the boxes the refit already produced):
1. to 7. idea 184's seven: triangles under the node, depth, area growth since the last rebuild, centre move since the
   previous frame, frames since the last rebuild, area growth since the previous frame, the parent's area growth;
8. overlap of the two children's boxes over the node's area (what a fresh split would cure);
9. the children's summed area over the node's area, and 10. the same value at the last rebuild;
11. the largest area growth among the children;
12. centre travel since the last rebuild over the diagonal at the last rebuild (drift is steady, so travel is the signal).

Inputs 7 and 11 give the tree models the neighbours by hand, so they are not handicapped against the graph network.
Tree arms get raw ratios (no logarithms: trees do not need them, and 184's feature build with logarithms cost 1.01
microseconds). Features reset at every rebuild, as idea 184 fixed.

## 5. Model arms

Every learned arm is trained two ways: on the choice (yes or no at R*) and on the ratio (then a threshold calibrated
on validation). Three seeds each.

| arm | what | fitted on | size limit |
|---|---|---|---|
| `tau_drift` | no model: the growth rule with a threshold tuned on the training drift paths (grid of winner 205) | CPU | none |
| `one_input` | no model: one threshold on input 8 or 9 | CPU | none |
| `rf` | random forest (scikit-learn 1.6.1, `tools/tabular/.venv`) | CPU (allowed: not a network) | up to 8 trees, depth up to 6 |
| `gbt` | boosted trees (LightGBM 4.6.0, same environment) | CPU | up to 32 trees, up to 8 leaves |
| `mlp` | per-node network, 12-8-1 (idea 184's family; reported only) | GPU | fixed |
| `gnn` | graph network: 12 inputs, H hidden units, K rounds over parent and child edges (own, parent and mean-of-children weights), one score per node; H in {8, 16}, K in {1, 2} | GPU only, through `_shared/gpu_train.py`'s device and seed helpers; no CPU fit path | chosen under the cost limit |

If either library of the tree arms cannot be imported, the build stops and the owner is asked. No arm is dropped quietly.

**Cost limit (mine, stated):** features plus model at most 1.5 microseconds per frame, measured natively on the
validation paths before the timed run. A size above the limit is not a candidate. Levers, each chosen on validation
only: a cheap pre-filter (score only the nodes whose area grew at all since their last rebuild; the growth test costs
0.09 microseconds), deciding every second or fourth frame, fewer trees, smaller H.

**The ONE gated learned arm** is chosen before the held paths are read: among `rf`, `gbt` and `gnn` within the cost
limit, the one with the largest predicted net saving on validation at a tree within the tolerance (section 8). The
others are timed and reported. If the owner wants the graph network gated whatever validation says, that is section 14.

## 6. Native inference and fallbacks

New tool `nosp_x217_drift_picker` in `playground/217_drift_node_picker/cpp/`, built into `build-variants/x217`. It
compiles idea 184's `x184_tree.cpp` by path (pinned, not edited) and copies the engine-rule and growth-rule update
functions from 184's main file, since they live there.

- Forest and boosted trees: one flat node array (feature id, threshold, child offsets, leaf value), float32.
- Graph network: flat weight file with a header; the 31-node graph is fixed, so it is dense products with AVX2 and a
  scalar path for the check. No allocation in the timed loop.
- New arm specs: `rf:FILE:TAU`, `gbt:FILE:TAU`, `gnn:FILE:TAU`, `mlp:FILE:TAU`, `replay:FILE` (applies recorded roots
  with no decision cost; this times the perfect picker), `oracle:R` (replay only, as 184).
- Fallbacks: a missing or bad model file means the growth rule at 2.5; a non-finite score means the growth rule's answer
  for that node; **safety rule:** a node whose area passed 6.0 times its area at its last rebuild (the top of winner
  205's grid) is rebuilt whatever the picker says. The count of frames where each fallback fired is reported.
- Parity checks before any count: on the same paths, x217's engine rule, growth rule and oracle give the same rebuilt
  nodes and tree cost per frame as the pinned x184 tool; the C++ scores equal the Python scores within 0.0001 on 1000
  frames; `replay` reproduces the oracle's tree exactly.
- Guard before timing: a picker that never rebuilds, or rebuilds everything, on any validation mesh is not usable.

## 7. Count first (untimed; decides whether a timed run is spent)

1. Ceiling: the oracle at R* on the validation paths. Rebuilt nodes avoided and tree cost against the growth rule,
   per mesh. This is the honest one-ratio ceiling.
2. Each arm replayed on the validation paths: rebuilt nodes avoided, tree cost, per mesh and per seed.
3. Features plus model timed alone, natively, per frame.
4. Predicted net saving = share of rebuilt nodes avoided times 6.16, minus the measured cost of step 3, over 20.40.

**Go rule (my proposal; the owner can change it with the gate pick):** the timed run starts only if the gated arm's
predicted net saving is at least 3 % of the update (twice the stopwatch tolerance) with the tree inside the tolerance
on validation. Otherwise the result is reported as a count, the held paths stay unread, and the owner decides.

## 8. Tree quality

Statistic: the tree cost (SAH sum) summed over the 400 frames of every held path of a mesh, picker over growth rule;
the median over the 12 meshes. The tolerance is part of the gate options: equal (at most 0.0 % worse) or at most 1.0 %
worse, with no single mesh more than 3 % worse. Also reported: the same per frame bin (1 to 32, 33 to 100, 101 to 200,
201 to 400), and against the engine rule (the growth rule itself is 18 % worse than the engine in frames 1 to 32).

## 9. Timed run (held paths, CPU, one thread, Turbo, the machine alone)

| arm | spec | role |
|---|---|---|
| `baseline` | engine rule | reference of the control |
| `baseline_b` | engine rule | A/A control, within 1.5 % |
| `growth` | `growth:2.5` | winner 205's rule: the gate's reference |
| `tau_drift` | growth rule, drift-tuned threshold | the best plain rule (reported, or gated under option C) |
| picker | the gated learned arm, 3 seeds | gated; features and inference inside the timed block |
| other learned arms | `rf`, `gbt`, `gnn`, `mlp` not gated | reported |
| `perfect` | `replay:` the oracle's roots at R* | ceiling, timed with no decision cost |
| `always_refit` | never rebuilding | reported |

Timing as idea 214: 3 warm-up and 20 timed rounds, shuffled order with a new order seed, blocks of at least 5 ms,
bootstrap over whole paths and meshes. Statistic: time of the picker over time of the growth rule per mesh, median over
meshes, 95 % range; worst seed. No commits and no other session work during the timing.

## 10. What every report carries

- Time by part per arm, microseconds and shares: refit, area terms, feature build, inference, root choice, rebuilds,
  second refit, the rest; and one sentence naming the part that decided.
- Inference on the CPU (inside the frame, and alone: p50, p95, p99) and on the GPU (batch 1 with the full round trip,
  and batched): reported, never gated. The CPU path is the owner's rule for CPU work; the GPU numbers are there to show
  the round trip against a 20 microsecond frame.
- Rebuilt nodes and subtrees per frame, per bin; fallback counts; the gap closed between the growth rule and `perfect`.
- Per mesh and per seed tables (184 swung by mesh; a median alone would hide it).
- No picture is produced (no rendering), so there are no screenshots.

## 11. Candidate gates (the owner picks one; I do not)

Common to all four: the held paths; features and inference inside the timed number; worst of 3 seeds; A/A control
within 1.5 % or the run is INCOMPLETE; the picker also below the engine rule on time.

- **A. Faster, tree equal.** Picker faster than the growth rule (median below 1, range's upper end below 1) and tree
  cost at most the growth rule's (median over meshes). *Consequence:* the cleanest claim, "same quality, less time".
  A picker 15 % faster with a tree 0.3 % worse fails.
- **B. Faster, tree within 1 %.** Time as A; tree at most 1.0 % worse at the median and no mesh more than 3 % worse; the
  loss is stated beside the gain. *Consequence:* follows the owner's quality-for-speed rule. Easier to pass; the win
  carries a small stated loss.
- **C. B, and faster than the best plain rule.** B's legs, plus the picker faster than `tau_drift` at a tree no worse
  than `tau_drift`'s. *Consequence:* a pass means the model itself is needed, not just a threshold retuned for drift
  (idea 184's lesson: its win belonged to the simple rule). Hardest. If `tau_drift` takes most of the saving, the
  finding is a plain drift threshold, and that would be a variant of winner 205 needing its own decision.
- **D. B, and at least 5 % faster.** B's legs, plus the median time at least 5 % below the growth rule's.
  *Consequence:* a pass is clearly outside stopwatch noise (1.5 %) and worth the added code. A real 2 to 4 % gain fails.

Whatever is picked, `tau_drift`, `perfect` and the tree cost per bin are reported, so the other readings are visible.

## 12. Stages and time estimates

| stage | device | estimate | timeout | rests on |
|---|---|---:|---:|---|
| source (pins, tool self-check, parity) | CPU | 3 min | 10 min | idea 214's source stage plus the parity replays |
| motion (about 5 GB) | CPU | 10 min | 25 min | idea 214: 2.8 GB estimated at 5 min |
| ceiling (R* on the training paths) | CPU | 20 min | 45 min | the recount: 1156 s for 96 mesh-paths and 15 ratios, same size here |
| dump (labels, 4 trajectories, binary rows) | CPU | 15 min | 40 min | about the oracle's cost per path; my estimate |
| train trees | CPU | 15 min | 40 min | 5 million rows, small grid; my estimate |
| train networks | GPU | 10 min | 30 min | 4 sizes, 3 seeds, dense 31-node graphs; idea 184 trained in 2 min |
| second dump and refit | CPU, GPU | 20 min | 45 min | one more round of the two rows above, smaller |
| count (section 7) | CPU | 15 min | 35 min | replays of about 8 arms on 64 mesh-paths |
| inference timing, CPU and GPU | CPU, GPU | 4 min | 10 min | idea 184's `gpu_infer` stage |
| timing (the gated run) | CPU | 130 min | 260 min | idea 214's 70 min for the same frame count with 5 arms, scaled to about 9 timed arms |
| score, summary | CPU | 3 min | 8 min | bootstrap and tables |

Untimed part about 1 h 50 min; the timed run about 2 h 10 min, so a cooldown falls between them. None of these is
measured; each stage reports its real time. The quick run (2 meshes, 2 paths, 64 frames) is wiring only.

## 13. Folders

- New: `playground/217_drift_node_picker/` (`configs/`, `cpp/`, `scripts/`, `tests/`, `README.md`, `run_all.bat`),
  output in `playground/_output/217_drift_node_picker/`, tool in `build-variants/x217/`.
- Read only, never edited: `playground/205_growth_rule_five_percent` and `winning_ideas/` (winner, frozen),
  `playground/184_refit_or_rebuild_reset`, `194_growth_rule_small_meshes`, `203_graph_network_node_decisions`,
  `214_growth_rule_longer_motion`, `118`, `100`, `79`, `95`, `playground/_shared`, `build-variants/x184`, the engine.
- Tests in the new folder: text and arithmetic only (splits do not overlap, path ids 104 to 139, flat-array readers,
  the hand-made forest and network that must equal the growth rule, the fallbacks).

## 14. Open questions for the owner

1. The gate: A, B, C or D (section 11).
2. Held meshes: the 12 test meshes on new paths (this plan), or newly drawn meshes (about 40 more minutes of
   preparation, fully fresh)?
3. Gated arm: the best of trees and graph network on validation (this plan), or the graph network whatever validation
   says, with the trees reported?
4. The go rule of section 7 (3 % predicted net saving) and the cost limit of section 5 (1.5 microseconds): accept or
   change.

## 15. Not covered

- Growing and short motion: not trained on, not gated. The picker's numbers there are not measured; outside drift the
  growth rule at 2.5 stays the rule.
- Rays: none are traced. Tree cost (SAH sum) stands in for traversal cost, as in ideas 205 and 214.
- Triangles: the tool's tree holds group boxes (cubes), not triangles. Synthetic drift only: translation, no turn.
- Larger meshes (T250k, T500k): not run.
- The app, the site and the tex pages: follow-ups after a verdict, not part of this plan.
- Winner 205 is not changed by any result here.

## Owner's picks (multiple choice, 2026-11-27, decision 345)

Gate (C) faster than the growth rule with the tree at most 1 % worse (no mesh more than 3 % worse) AND faster than the drift-tuned plain threshold at a tree no worse than its; gated arm = the best arm on validation (trees and networks), the rest reported; held meshes = newly drawn meshes no idea has read; the count's go rule (3 % predicted net saving) and the inference limit (1.5 microseconds per frame) accepted.
