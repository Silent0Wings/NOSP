# Plan: idea 216, shadow rays with the learned surface from the light's side, TIMED

Status: PLAN DRAFT, 2026-11-27. Nothing built, nothing run. Folder `playground/216_shadow_ray_surface_timed/` (new).
Backlog id: `idea-197-shadow-timed`. The gate is NOT decided: section 9 lists the options for the owner's multiple
choice; no run before that answer.

**OWNER'S PICK (multiple choice, decision 340, 2026-11-27):** idea 197's shadow-ray count reads GO, so: a timed build,
with a classic shadow map as an extra arm, in a new folder. Idea 197 stays as the count.

## 1. Why

Idea 197's recount (untimed, CPU) on winner 183's five statues, point lights: a cell (64 triangles) that winner 183's
learned surface hides from the LIGHT's position is declared in shadow with no ray walk. That skips 12.7 / 19.2 / 15.7 /
18.3 / 16.9 % of the shadow-ray box and triangle tests (armadillo, happy_buddha, lucy_2m5, thai_statue_2m5,
dragon_res1). Cost: 0.4 / 0.4 / 0.3 / 1.8 / 0.4 % of lit rays wrongly shadowed. Best possible: 26.2 to 44.8 %.

Not counted there, and the reason for this idea: the cost of scoring the surface once per light, and any time at all.
A test count is not a frame time, least of all on a GPU, where skipped pixels sit in the same work groups as walking
pixels.

## 2. What exists (read, never edited)

- Winner 183 / idea 179: the surface is a field per mesh (file `.x179f`, 3 model seeds) plus a per-cell half-float
  table. At run time the host computes the light's coefficients in closed form (4 + 2 D floats, no network call) and
  one GPU compute pass (`179/cpp/shaders/score.comp`, one thread per cell) scores every cell. Winner 183 timed this on
  the GPU with the scoring counted. The field answers any eye position inside the trained distance range (3 to 12
  bounding radii for these statues, any direction); outside that range it keeps every cell.
- Idea 182: the GPU compute-shader tracer for our own trees (one dispatch per frame, 32-byte nodes, no read-back in a
  timed frame, shuffled rounds, an A/A control). It is CLOSEST-HIT only. No any-hit shader exists in the repository.
- Idea 197: the CPU count tool `nosp_x197_count` (any-hit walk, cell ids by `ClusterOfTriangle()`, false-shadow
  counting, back-facing rule). Untimed; it is the reference for the answers.
- Idea 176: a CPU shadow-ray count for the scene suns (count only). Winners 146, 162, 169: shadow-map depth passes in
  OpenGL (`x149_gl`, depth-only draws, GPU timer queries, shadow-texel comparison). No ray tracing in them.

So: the timed ray tool is idea 182's GPU tracer; an any-hit variant and a shadow-map arm must be written here.

## 3. Where it runs (device and format)

Shadow rays for a drawn frame are GPU work, so every arm's shadow pass runs on the GPU, and the surface is scored on
the GPU, where its answer is used (the mask stays in a GPU buffer; nothing is read back). Format: winner 183's own,
unchanged: closed-form coefficients on the host, the half-float table, one compute pass per light writing one word per
cell (a copy of 179's scoring shader with a mask output instead of draw commands, in this folder). No Python and no
network library in a timed frame. Reported beside it, not an arm: the same scoring timed on the CPU (179's AVX2
scorer), so the report has the inference on both devices.

Nothing is trained. Winner 183's three fields per mesh are pinned by hash and read. If the owner later asks for a
light-specific field, that is a new idea and its training is on the GPU only.

## 4. What is timed

One shadow pass per frame at 1920 x 1080, 3 point lights per frame:

- Shared by every arm and NOT timed: the primary picture (cell id, position, normal per pixel), made once per view.
- Timed, per arm: everything the arm needs to answer "lit or in shadow" for every visible pixel and each light.
  For the learned arm that is: the host's coefficient maths per light (CPU timer) + the scoring pass per light (GPU
  timer) + the shadow dispatch (GPU timer). The surface is rescored every frame for every light (a moving light); a
  static light could score once and keep the mask, and that case is a reported line, not the headline.
- In every arm alike: a pixel that missed the mesh sends no ray; a point facing away from the light (55 to 61 % of
  hit points in idea 197) is dark by the normal test with no walk. So the surface can only save on the facing points.
- Timing rules as ideas 182 and 183: shuffled rounds, 5 warm-up and 20 timed, GPU timer queries read after the view's
  last round, RTX 3080 on mains power, Turbo plan checked first, the machine quiet (no git, no session turns).

## 5. Arms

| arm | how a shadow ray is answered | role |
|---|---|---|
| `any_hit` | plain any-hit walk through the engine's triangle tree (bucket 4), stop at the first hit | baseline |
| `any_hit_b` | a second copy of the same | A/A control |
| `surface` | cell hidden from the light by the learned surface: in shadow, no walk; else the any-hit walk | the idea |
| `surface_static` | the same with the mask scored once, not per frame | reported |
| `best_possible` | exact per-cell mask built offline (a cell is declared only when all its rays are occluded), no scoring cost | ceiling, reported |
| `stored_mask` | idea 179's nearest-view stored mask in place of the field | reported (mine: winner 183's stored mask beat its field) |
| `shadow_map` | depth-only draw of the whole mesh from the light (frustum fitted to the mesh, 2048 x 2048, my choice), then one depth compare per pixel with a fixed bias | the owner's extra arm |

The shadow map is also run at 1024 and 4096 (reported). Its time = the depth pass + the compare pass.

## 6. Lights

- Point lights only. Directional lights stay blocked: the surface needs an eye position (idea 197).
- Idea 197 placed lights at winner 183's held eyes. Here the lights are NEW positions, in three sets, never averaged:
  1. `on_range`: fresh seeded positions on the trained distances (3, 6, 12 radii). The gated set.
  2. `between`: fresh positions at distances between the trained ones (about 4.2 and 8.5 radii). The field blends its
     3 nearest anchors there; quality is unknown and is measured. Reported.
  3. `outside`: closer than 3 radii and farther than 12. The field keeps every cell there, so `surface` falls back to
     the plain walk: no saving, no wrong shadow, and the scoring cost is still paid. Reported, and stated in the
     claim: a light near the statue gets nothing from this idea.
- A light the surface was never fitted for is therefore never "invented": inside the range it is scored, outside it
  falls back.

## 7. Data and fresh views

- The five statues of winner 183 (armadillo, happy_buddha, lucy_2m5, thai_statue_2m5, dragon_res1), its three model
  seeds, its fields and tables pinned by hash.
- Cameras: 36 NEW seeded views per mesh (a seed no idea has read; at least a few degrees from every training view and
  from winner 183's and idea 197's held views). 3 lights per view per set, so 108 camera-light pairs per mesh and set.
  The 12.7 to 19.2 % of idea 197 was read on 183's held views, so those are not used for the gate.
- Checks before any timing (untimed, each stops the flow on a mismatch):
  1. the GPU any-hit answer equals `nosp_x197_count`'s CPU answer for every ray of the check views;
  2. on idea 197's own views and lights, the counting build reproduces idea 197's skipped-test shares within 1 point;
  3. the GPU cell mask equals the CPU reference scorer's mask (179's self-check).

## 8. Quality loss: how it is measured and stated

Truth = the exact any-hit answer per facing pixel and light (the baseline arm, read back in an untimed pass).

- `surface`, `stored_mask`: lit points drawn as shadowed, as a share of the lit points and as a share of the declared
  points (idea 197's two figures), per mesh, seed and light set; median and worst pair. Missed shadows are zero by
  construction and are checked.
- `shadow_map`: both kinds of wrong pixel (lit drawn dark, dark drawn lit), per resolution.
- Screenshots for every arm at 3 views per mesh, with a difference picture against the truth; read before any result
  is accepted. A wrong cell is a dark patch of 64 triangles, so the picture matters more than the percentage.
- Every result line leads with the time ratio and carries the wrong-shadow share next to it, never one without the
  other. Reported, never a criterion, unless the owner picks otherwise in section 9.

## 9. Gate: options for the owner (NOT decided)

Shared by A, B and C: unit = one statue; statistic = time(`surface`) / time(`any_hit`) per camera-light pair of the
`on_range` set, median over the pairs, 95 % bootstrap range, worst of the 3 model seeds; scoring per light per frame
counted. Mine, named: the A/A twin within 0.25 % of 1 with half-width at most 0.5 % (else INCOMPLETE), RTX 3080 (else
INCOMPLETE), the three pre-timing checks, the bootstrap.

- **A. Faster than plain shadow rays on at least 4 of 5 statues** (median below 1 and upper end below 1).
  Consequence: the easiest fair claim, "cheaper shadow rays at a stated wrong-shadow share". A PASS graduates with
  limits: point lights inside the trained range only, large self-hiding statues only, and the shadow map's time and
  quality printed beside it even if the shadow map is faster.
- **B. The same on 5 of 5.** Consequence: no weak statue allowed; the armadillo (12.7 % of tests) is the likely one to
  decide it.
- **C. A, and also faster than the shadow map (2048) on at least 4 of 5.** Consequence: the claim "better than the
  classic way". Expected to FAIL: a depth pass plus one compare is usually far cheaper than any ray walk. The honest
  option if the owner only cares about beating the method engines use.
- **D. Measurement only** (as idea 182): the run is VALID when the checks and the A/A control hold; the table of arms
  is the result; no winner or loser. Consequence: nothing graduates; a later gated variant would need fresh views
  again.

Whichever is picked: `between`, `outside`, `surface_static`, `best_possible`, `stored_mask` and the shadow map sizes
are reported only.

## 10. Time by part (every report)

Per arm and mesh, in microseconds per frame with shares: host coefficient maths, scoring pass, shadow dispatch; for
the shadow map: depth pass, compare pass. Plus: the scoring on the CPU beside the GPU, the share of facing pixels that
skipped the walk, the break-even (scoring cost against the time saved), and which part lost it if it loses. Before
any verdict on a loss: the four checks (cost breakdown, device and format, test conditions, implementation).

## 11. Code (all inside the new folder)

- `cpp/src/nosp_x216_shadow_timed.cpp`, built into `build-variants/x216`: modes `verify`, `count`, `time`, `profile`,
  `shots`, `self-check`. It compiles idea 182's packing and GL helpers BY PATH (not copied, not edited).
- `cpp/shaders/shadow.comp`: the any-hit walk (182's walk, stopping at the first hit, ray ended at the light), with a
  mask test in front for the masked arms. `cpp/shaders/score_mask.comp`: 179's scoring written to a mask buffer.
  `cpp/shaders/shadow_map.*`: the depth pass and the compare pass.
- `scripts/run_flow.py` on `_shared/pipeline.py`: stages `source` (pins) -> `tool` -> `views` (fresh cameras and
  lights) -> `truth` (exact answers, offline masks) -> `verify` (the three checks) -> `timing` -> `profile` -> `shots`
  -> `quality` -> `summary`. Timed stage names declared. Every command has a timeout of about 2 times its estimate and
  a stall watch. A quick run ends INCOMPLETE and writes the measured projection for the full run.
- `configs/timed.json`, `configs/gate.yaml` (filled after the owner's answer), `configs/source_pins.json`.
- `tests/`: hand cases for the any-hit rule, the mask packing, the wrong-shadow counts, the gate maths; static checks.

Read-only: `playground/197_*`, `179_*`, `182_*`, `183_*`, `176_*`, `146_*`, `162_*`, `169_*`, `winning_ideas/`,
`playground/_shared/`, the engine. Nothing in them is edited; they are called or read by path.

## 12. Time estimate (rough, plus or minus a third; the quick run replaces it with measured rates)

| stage | minutes |
|---|---:|
| build the tool | 5 to 10 |
| source, views | 2 |
| truth and offline masks (CPU, untimed) | 15 |
| verify (three checks) | 10 |
| timing (5 statues x 3 seeds, 3 light sets, 108 pairs each, 25 rounds, 9 timed arms) | 40 |
| profile, screenshots, quality, summary | 15 |
| training | 0 (nothing is trained) |
| **full run** | **about 90**, under the 2-hour cooldown line |

Quick run: armadillo and dragon_res1, one seed, 6 views: about 10 minutes.

## 13. Not covered

- Directional lights (blocked), area lights, soft shadows, filtered shadow maps, cascades.
- Moving or deforming meshes; scenes with many objects (one statue per run, self-shadowing only).
- Lights closer than 3 radii get no saving (fallback), and that is the common place for a point light.
- A field trained for lights (labels from light positions, closer distances): not built here.
- Winner 183's surface used to thin the shadow MAP's depth pass (drawing only the cells the light sees): that is
  winner 183 applied to another pass, a different idea.
- Hardware ray tracing: it builds its own hidden tree; our tree and our walk only.
- Lucy and the Thai Statue run as copies of about 2.5 million triangles, as in winner 183.

## 14. What a result means

PASS (options A to C): a winner with the limits above stated first, and the wrong-shadow share in the claim's first
line. FAIL: the statue and the part that lost it (scoring cost, or skipped pixels that saved no GPU time), with the
time by part. Either way the shadow map row says how far a ray method is from the classic one.

## 15. Open questions

1. The gate (section 9).
2. Shadow map settings for a fair extra arm: 2048 x 2048, one fitted frustum, fixed bias, no filtering is my choice;
   the owner may want another size or a filtered map.
3. Whether the wrong-shadow share is "reported only" like holes, or should get a stated cap (quality for speed).
4. The idea number: 215 is unused in the folder list; 216 is the number given for this plan.

## Owner's picks (multiple choice, 2026-11-27, decision 345)

Gate (A) faster than plain any-hit shadow rays on at least 4 of 5 statues; wrongly shadowed lit points are REPORTED ONLY, never a pass condition. The shadow map settings (2048, one fitted frustum, fixed bias, no filtering) stay my choice, reported.
