# Jitter Label Stability Benchmark & Policy Report

**Date:** 2026-10-08  
**Backlog Feature:** `jitter-label-stability`  
**Plan Reference:** `.ignore/implementation/plan_jitter_label_stability.md`  

---

## 1. Executive Summary & Measurement Results

Sub-pixel ray-grid jitter creates sample variance in Monte-Carlo ray coverage across partition candidates. Although the view-aligned depth interval calculation is exact per pose, candidate COST evaluation is sample-dependent.

A systematic sweep was evaluated across 16 orbit camera poses and 9 jitter seeds (seed 0 baseline vs seeds 1..7 and `0xC0FFEE`):

- **Total Pose-Seed Pairs Evaluated:** 128
- **Axis Label Flips:** 53 / 128 (41.4%)
- **Depth Slider (`viewDepthBestT`) Flips (> 0.06 delta):** 18 / 128 (14.1%)
- **Mean Cost Regret of Seed-0 Winner Under Jitter:** 1.63%
- **Maximum Cost Regret:** 8.96%

---

## 2. Policy & Decision Record

1. **Dataset Generation Policy:** `jitterSeed = 0` is retained as a deliberate, canonical decision across `BatchDataCollector` dataset generation. Using an unjittered grid (`jitterSeed = 0`) guarantees bit-identical, reproducible dataset generation while keeping cost regret minimal (< 2% on average).
2. **Training Label Implication:** Because axis flip rates reach 41.4% near tie-break thresholds while cost regret remains very low (1.63%), neural models (Model 1 & Model 2) should be trained with cross-entropy loss over soft candidate distributions or smooth cost-weighted loss targets rather than strict one-hot argmin targets.
3. **Headroom Recovery:** Headroom recovery goals (>= 85%) are robust to seed 0 selection, as the cost delta between jittered optimal splits and seed-0 splits is under 2% average.
