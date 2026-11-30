# Idea 223, shadow rays with the learned surface on small statues (quick run)

Gate reading: not judged (quick)

Size limit of the claim, stated before the run: statues up to 1100000 triangles. Nothing above 1.1 million triangles is claimed.

Scoring pass of the surface arm: vertex. Renderer: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3).

## Gate: per statue, the gated set (on_range, filled frame of 3 moving lights), worst of the model seeds

1 of 2 statues pass; the gate needs at least 4 of 5 statues. (quick run: not judged)

| statue | triangles | cells | largest median (surface / any_hit per frame) | largest upper end (95 %) | pass |
|---|---:|---:|---:|---:|---|
| armadillo | 345944 | 5406 | 0.9365 (seed 1337) | 0.9667 (seed 1337) | pass |
| lucy_1m | 996938 | 15578 | 1.0324 (seed 1337) | 1.0475 (seed 1337) | fail |

## Controls

A/A control (any_hit_b / any_hit, on_range frames; per statue and seed):

- armadillo|1337: ratio 0.99824, half-width 0.00399, clean
- lucy_1m|1337: ratio 1.00113, half-width 0.04550, NOT clean

Pins checked: 18; hashes of the two new statues' files checked by every later stage: 5 files.
Turbo before the timing: yes; after: yes (Turbo).

Checks before timing, per statue:

- armadillo: GPU answers equal the CPU walk (4781643 rays); ray floor: median 238810 rays per light (filled); nearest camera to winner 183's held views 8.74 deg, to idea 216's views 8.59 deg; check 2: 8.68 % of weighted tests skipped, counted, not compared
- lucy_1m: GPU answers equal the CPU walk (4029976 rays); ray floor: median 238368 rays per light (filled); nearest camera to winner 183's held views 16.74 deg, to idea 216's views n/a; check 2: 0.00 % of weighted tests skipped, counted, not compared

## Time by part, seed 1337, on_range (median per frame, microseconds; share of the arm's frame)

| statue | arm | host | scoring pass | shadow dispatch | total | scoring pass as share of the frame |
|---|---|---:|---:|---:|---:|---:|
| armadillo | any_hit | 0.5 (0.0 %) | 0.0 (0.0 %) | 2199.6 (100.0 %) | 2200.1 | - |
| armadillo | surface | 10.2 (0.5 %) | 55.3 (2.6 %) | 2066.9 (96.9 %) | 2132.4 | 2.6 % |
| lucy_1m | any_hit | 0.7 (0.0 %) | 0.0 (0.0 %) | 2940.4 (100.0 %) | 2941.1 | - |
| lucy_1m | surface | 5.3 (0.2 %) | 109.6 (3.6 %) | 2962.9 (96.3 %) | 3077.8 | 3.6 % |

Break-even of the surface arm (its host step and scoring pass, over the shadow-dispatch time it saves; below 1 the scoring pays for itself):

- armadillo|1337: 0.490
- lucy_1m|1337: n/a

## Inference

The scoring pass runs on the GPU inside the timed frame (the answer is used on the GPU). Beside it, the same scoring on the CPU (AVX2) from the profile stage:

- armadillo: GPU scoring pass 55.3 microseconds per frame of 3 lights
- lucy_1m: GPU scoring pass 109.6 microseconds per frame of 3 lights
- profile statue armadillo: scoring pass for a frame on the GPU, vertex build 53.2 and compute build 59.4 microseconds; the CPU scoring of one light 131.3 microseconds (393.9 for the 3 lights of a frame)

## Every arm against any_hit, on_range, per frame (reported; time ratio first, wrong answers beside it)

| statue | seed | arm | time ratio (median) | 95 % range (views resampled) | ratio on wall time | lit wrongly shadowed (of lit) | shadowed wrongly lit (of shadowed) |
|---|---:|---|---:|---|---:|---:|---:|
| armadillo | 1337 | any_hit_b | 0.9982 | 0.9919 to 0.9999 | 1.0008 | 0.00 % | 0.00 % |
| armadillo | 1337 | surface | 0.9365 | 0.8116 to 0.9667 | 0.9492 | 0.30 % | 0.00 % |
| armadillo | 1337 | surface_per_light | 0.9848 | 0.8522 to 1.0170 | 0.9947 | 0.30 % | 0.00 % |
| armadillo | 1337 | surface_static | 0.9006 | 0.7864 to 0.9345 | 0.8997 | 0.30 % | 0.00 % |
| armadillo | 1337 | best_possible | 0.8065 | 0.7148 to 0.8943 | 0.8063 | 0.00 % | 0.00 % |
| armadillo | 1337 | stored_mask | 0.7706 | 0.6324 to 0.8158 | 0.7710 | 4.35 % | 0.00 % |
| armadillo | 1337 | shadow_map_1024 | 0.1844 | 0.1505 to 0.2074 | 0.2223 | 2.43 % | 1.61 % |
| armadillo | 1337 | shadow_map_2048 | 0.2358 | 0.1953 to 0.2759 | 0.2763 | 0.82 % | 0.94 % |
| armadillo | 1337 | shadow_map_4096 | 0.4656 | 0.3516 to 0.5689 | 0.5045 | 0.27 % | 0.54 % |
| lucy_1m | 1337 | any_hit_b | 1.0011 | 0.9139 to 1.0049 | 1.0033 | 0.00 % | 0.00 % |
| lucy_1m | 1337 | surface | 1.0324 | 0.9532 to 1.0475 | 1.0380 | 0.08 % | 0.00 % |
| lucy_1m | 1337 | surface_per_light | 1.1149 | 1.0196 to 1.1592 | 1.1207 | 0.08 % | 0.00 % |
| lucy_1m | 1337 | surface_static | 0.9974 | 0.9132 to 1.0054 | 0.9951 | 0.08 % | 0.00 % |
| lucy_1m | 1337 | best_possible | 0.7297 | 0.6653 to 0.7892 | 0.7325 | 0.00 % | 0.00 % |
| lucy_1m | 1337 | stored_mask | 0.6684 | 0.5678 to 0.7676 | 0.6798 | 16.06 % | 0.00 % |
| lucy_1m | 1337 | shadow_map_1024 | 0.2485 | 0.2162 to 0.3342 | 0.2782 | 2.66 % | 1.73 % |
| lucy_1m | 1337 | shadow_map_2048 | 0.2667 | 0.2230 to 0.3590 | 0.2990 | 1.07 % | 1.11 % |
| lucy_1m | 1337 | shadow_map_4096 | 0.3849 | 0.3356 to 0.5067 | 0.4136 | 0.27 % | 0.76 % |

## Wrong shadows of the surface arm (reported only)

| statue | seed | lit points wrongly shadowed | of the declared points | facing points that skipped the walk |
|---|---:|---:|---:|---:|
| armadillo | 1337 | 0.30 % | 1.81 % | 11.88 % |
| lucy_1m | 1337 | 0.08 % | 15.31 % | 0.38 % |

## Training of the two new statues (idea 179's stages, GPU)

Device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU); training views 256, view seed 20261798 (offset 7); positions in the run's mesh list {'lucy_1m': 0}.

| statue | triangles | cells | labels seconds (training views, held views) | fit seconds per seed |
|---|---:|---:|---|---|
| lucy_1m | 996938 | 15578 | 0.7, 0.0 | 1337: 1.0 |

## Run time by stage (seconds)

- source: 3.6
- train_new: 33.4
- tool: 0.5
- views: 14.9
- truth: 3.6
- verify: 13.4
- timing: 7.2
- profile: 2.1
- shots: 4.2
- quality: 0.0
- summary: n/a

## Cautions

- One statue per run, self-shadowing only; point lights inside 3 to 12 bounding radii only; a light closer than 3 radii gets no saving.
- lucy_1m and thai_statue_1m are decimated copies (uniform vertex clustering) of shapes that lost at 2.5 million triangles in idea 216; they tell size apart from shape, they are not the original scans.
- Nothing above 1.1 million triangles is claimed. Idea 216's record (3 of 5, the two large statues failed) stays.
- The far-camera load and the between and outside light sets of idea 216 are not timed here.
- Screenshots: the shots stage; read them before accepting a result.

