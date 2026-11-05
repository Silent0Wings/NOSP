# Idea 35 summary (quick run): k-means bucket gate

**Verdict:** not stated. A quick run is a smoke test of the wiring (rule 5), never a result.

Gate: PASS when, on the held-out scenes S08, S09 and S10, the k-means gate (G, the mean over the three Model D seeds) avoids running Model D on at least 30 % of the 18 held-out buckets, its mean composite ray cost pooled over the three scenes is no more than 1 % worse than always running Model D (E2, same seeds), and on every held-out scene G's mean composite ray cost and mean culling cost are each no more than 1 % worse than static SAH (E0).

Fit: any_feasible = True, control C1 (k = 1) any_feasible = True, train rows = 36.

## Held-out scenes (gated; G, E2 and E0 per scene; G and E2 = seed mean)

| scene | G C_ray | E2 C_ray | E0 C_ray | G vs E0 ray | G vs E0 cull | G skipped (of 6) | row meets every criterion |
|---|---:|---:|---:|---:|---:|---:|---|
| S08 | 2680.581250 | 2680.581250 | 3006.902083 | -10.85 % | -26.06 % | 0.00 | no |

Pooled over the held-out scenes (ratio of sums): skip rate 0.0000 (0.00 of 6 buckets, seed mean; gate needs >= 0.30); G vs E2 ray +0.00 % (gate needs <= 1 %); E2 vs E0 ray -10.85 %, i.e. a pooled reduction of 10.85 %.

## Controls and the other arms (held-out, pooled)

| arm | skip rate | ray vs E2 (pooled) | ray vs E0 (pooled) | meets the declared gate |
|---|---:|---:|---:|---|
| G (k-means) | 0.0000 | +0.00 % | -10.85 % | not stated (quick) |
| C1 (single global decision, k = 1) | 0.0000 | +0.00 % | -10.85 % | not stated (quick) |
| C2 (shuffled tiers) | 0.0000 | +0.00 % | -10.85 % | not stated (quick) |

Chosen calibration row (kbg_fit calibration.json, chosen):

```json
{
  "k": 2,
  "param_regret_max": 0.01,
  "pooled_regret": 0.0,
  "radius_quantile": 0.95,
  "skip_rate": 0.0,
  "static_gain_max": 0.01,
  "worst_fold_regret": 0.0
}
```

## Tier counts per scene and face (G, per seed; T0 static, T1 centroid params, T2 Model D)

### S08 (held-out)

| face | G seed 0 |
|---|---|
| 0 | T2 |
| 1 | T2 |
| 2 | T2 |
| 3 | T2 |
| 4 | T2 |
| 5 | T2 |
- G seed 0: T0 0, T1 0, T2 6; outside_radius: 6

### S01 (train)

| face | G seed 0 |
|---|---|
| 0 | T2 |
| 1 | T2 |
| 2 | T2 |
| 3 | T2 |
| 4 | T2 |
| 5 | T2 |
- G seed 0: T0 0, T1 0, T2 6; outside_radius: 1

### S03 (train)

| face | G seed 0 |
|---|---|
| 0 | T2 |
| 1 | T2 |
| 2 | T2 |
| 3 | T2 |
| 4 | T2 |
| 5 | T2 |
- G seed 0: T0 0, T1 0, T2 6; outside_radius: 1

## What E2 achieved on the T0 and T1 buckets (per face, ray cost of the face's served tree)

| scene | G seed | face | G tier | E2 face C_ray | E0 face C_ray | E2 vs E0 |
|---|---:|---:|---|---:|---:|---:|

## ONNX calls, trees built and memory (seed mean; reference: E2 = 1 batched call and 6 trees)

| scene | entrant | ONNX calls | trees built | memory (bytes) |
|---|---|---:|---:|---:|
| S08 | E0 | 0 | 0 | 5105408 |
| S08 | E2 | 1 | 6 | 18028992 |
| S08 | G | 1 | 6 | 18028992 |
| S08 | C1 | 1 | 6 | 18028992 |
| S08 | C2 | 1 | 6 | 18028992 |
| S01 | E0 | 0 | 0 | 124352 |
| S01 | E2 | 1 | 6 | 784192 |
| S01 | G | 1 | 6 | 784192 |
| S01 | C1 | 1 | 6 | 784192 |
| S01 | C2 | 1 | 6 | 784192 |
| S03 | E0 | 0 | 0 | 4834656 |
| S03 | E2 | 1 | 6 | 17605664 |
| S03 | G | 1 | 6 | 17605664 |
| S03 | C1 | 1 | 6 | 17605664 |
| S03 | C2 | 1 | 6 | 17605664 |

## Scene start breakdown vs E2 (ms, seed mean; wall clock, not deterministic)

| scene | entrant | static build | descriptor | gate | inference | workload | build |
|---|---|---:|---:|---:|---:|---:|---:|
| S08 | E2 | n/a | 52.043 | n/a | 0.163 | n/a | 1462.217 |
| S08 | G | 102.836 | 49.203 | 0.001 | 0.168 | 4.513 | 1402.455 |
| S01 | E2 | n/a | 2.999 | n/a | 1.265 | n/a | 285.005 |
| S01 | G | 2.100 | 3.294 | 0.001 | 0.127 | 4.634 | 293.074 |
| S03 | E2 | n/a | 41.377 | n/a | 0.168 | n/a | 1399.456 |
| S03 | G | 84.017 | 41.123 | 0.001 | 0.162 | 4.405 | 1460.526 |

## Train scenes: G vs E2 and G vs E0

| scene | skipped (of 6, seed mean) | G vs E2 ray | G vs E0 ray | G vs E0 cull |
|---|---:|---:|---:|---:|
| S01 | 0.00 | +0.00 % | -4.19 % | -3.24 % |
| S03 | 0.00 | +0.00 % | -8.18 % | -25.16 % |

## Parity, decision latency and cross-check

- oracle parity: ray 2880/2880, cull 720/720
- ONNX calls after scene start: 0 for every entrant (checked)
- BucketGate::Decide p99 (max over scenes): 0.0001 ms, reference 0.1 ms (within the reference; reported, not gated)
- E0 and E2 rows vs idea 34's bench.csv: 42 rows compared, max relative difference 0.000e+00 (limit 1e-9)

## Review notes

The conditional notes are evaluated only for a full run (rule 5). The small-sample note always applies.

- REVIEW: 6 buckets from 1 scenes; one bucket moves the skip rate by 16.7 percentage points.

## Reported, not gated

- tier counts per scene and face, outside_radius count (above)
- ONNX calls and trees built vs 1 and 6; memory vs 7 trees (above)
- scene-start breakdown vs E2 (above)
- G vs E2 and G vs E0 on train scenes S01-S07 (above)
- per-tier cost: what E2 achieved on T0 and T1 buckets (above)
- the k sweep from calibration: see calibration.csv in the stage folder
- C1 and C2 controls (above)

