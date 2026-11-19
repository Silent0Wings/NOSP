# U2 (surface-pruned partition query) — smoke evidence, 2026-10-11

> **SMOKE ONLY, SYNTHETIC FIELD. NOT GATE EVIDENCE (rule 9).** No trained
> conditional field exists yet (U1b not run), so every run here used
> `--smoke --smoke-synthetic-field`: a deterministic RFF field with random
> weights. These files prove the code paths and the parity properties; the
> timings show the *shape* of the cost only. G-Q and G3c are **not reached**.

Machine state: AC power (`Win32_Battery.BatteryStatus = 2`, recorded as
`ac_power: 1` in every report). Build: `build-variants/svm-u2` (Release, MSVC, Ninja).

## Files

| File | What |
|---|---|
| `test_surface_pruned_query_stdout.txt` | CTest `surface_pruned_query`: 93 checks, 0 failures; per-mesh parity counts and the bound-tightness tables (Lipschitz vs NodeDeviation) |
| `query/query_report.json`, `query/bound_tightness.csv` | `nosp_svm_surface query --meshes bunny,dragon_res4,dragon_res1 --smoke --smoke-synthetic-field` (16 views x 3 tau, 3 reps; 2.8 s) |
| `query/u2b_masks_<mesh>.bin` | U2b masks, 162 icosphere-2 bins (`NOSPMSK1` + CRC32); dragon_res1 = 278 KB (plan §4.6 estimate 276 KB) |
| `bench/bench_report.json` | `nosp_svm_surface bench --smoke --smoke-synthetic-field` (bunny, 1 ring x 8 frames x 2 trials) |
| `bench_dragon_res1/bench_report.json` | same on the pre-registered primary workload dragon_res1 (871,414 tris, 13,616 clusters) |

## What the smoke shows

1. **Parity holds everywhere.** Conservative pruned set == flat set, exactly (same rows), on
   bunny / dragon_res4 / dragon_res3 (test, 64 poses x 3 tau, both bound kinds) and
   bunny / dragon_res4 / dragon_res1 (tool, 16 views x 3 tau). Pruned == U1
   `EvaluateUnits` + frustum outside the float tie band (|f - tau| <= 1e-5 * sum|theta|;
   ties only occur because the qNN taus are chosen AT a cluster's own f). tau = -inf ==
   `BruteForceIndex` over cluster boxes. U2b mask baked at the camera == pruned set.
   Zero allocation on Query / QueryMasked / QueryFlat / EvaluateClustersFlat.
2. **The plan's Lipschitz bound (§4.6) is very loose.** Bunny, D = 256: root half-width
   L·r = 82.0 against an actual f half-range of 1.45 (56x); 0 % of clusters resolved
   above the leaves on bunny / dragon_res4 / dragon_res3. This is the risk plan §7 named.
3. **A tighter conservative bound (deviation from plan, added as `BoundKind::NodeDeviation`,
   context only, never gated):** per-node max |cos/sin A(centroid) − cos/sin A(node centre)|
   per feature. Root half-width 15.5 (5.3x tighter); resolved above leaves 0.5 % (bunny),
   11.8 % (dragon_res4), 32.5 % (dragon_res3), 74.5 % (dragon_res1, tool smoke). Same set.
4. **Even so, the flat GEMV is faster on CPU** (dragon_res1, synthetic D = 64): flat
   0.79 ms, pruned Lipschitz 3.1 ms (3.6x), pruned NodeDeviation 2.3 ms (2.7x), U2b masked
   0.42 ms (0.70x, but 6.0 % of frustum clusters disagree with the live field). The flat
   path is one contiguous GEMV; the tree pays a scattered 2D-dot per node. **Projection:
   G-Q timing is likely to FAIL with the Lipschitz bound** unless a trained field is far
   smoother than this synthetic one. U4 (baked envelopes) is the plan's answer.
5. **Bench baseline caveat (G3c).** On dragon_res1 the unsorted single draw (a) took
   ~2.0 ms while the "strong" baseline (b) — per-frame cluster sort + 13.6k-range
   glMultiDrawArrays — took ~5.0 ms. A G3c win against (b) alone would therefore not show a
   real gain; the report now also carries `saved_a_minus_d` (context). **Owner decision
   needed before the gate freeze:** should G3c compare (d) against min(a, b)?

## Projected full-run lengths (measured smoke, announced, NOT run)

| Run | Smoke | Full | Projection |
|---|---|---|---|
| `query` (3 meshes) | 16 views x 3 reps: 2.8 s | 256 views x 15 reps | ~80x -> ~4 min |
| `bench` dragon_res1 | 2 trials x 8 frames: 0.3 s render | 31 trials (incl. warm-up) x 4 rings x 360 frames x 3 arms (~134k arm-frames at ~4 ms) | ~9 min, AC only |
