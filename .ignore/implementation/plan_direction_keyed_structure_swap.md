# Plan: idea 71 with idea 65's direction-cell keying instead of k-means on position (idea 128)

**Plan Status:** PLANNED 2026-11-15 from the verified architecture audit `.ignore/audit/audit_2026-11-15_060923.md` (claim P, CONFIRMED by the Opus auditor). Gate PROPOSED: idea 71's own gate, unchanged; the owner confirms before any run. Folder: `playground/128_direction_keyed_structure_swap/`. Backlog: `direction-keyed-structure-swap`. Lineage: a variant of idea 71; it builds on idea 65 (the direction table and its per-view records).

## 1. Idea

Idea 71 clusters camera positions with k-means and swaps to one structure per cluster; it failed (1 of 3 meshes). Cost depends on view direction and distance in different ways, so Euclidean k-means on position mixes them. Idea 65 keys a table by view-direction cells on the sphere. On the same per-view records, the Opus auditor found idea 65's direction table at 0.99726 (CI 0.998) on dragon_res4 cap and 0.99456 (CI 0.996) on dragon_res3 cap, against k-means 1.0327 and 1.0000 (`playground/_output/71_structure_kmeans_swap/full/verdict.json:28,36`), and bunny cap 0.8588: it would pass idea 71's "< 1 with CI < 1" gate on all three meshes. This idea makes that a governed result: idea 71's flow and gate with the keying swapped.

## 2. Gate (PROPOSED: idea 71's gate verbatim)

Idea 71's declared gate (its plan section 2 and `scripts/run_flow.py` GATE), applied to the direction-keyed swap. The k-means keying is a reported arm. Counted cost on idea 65's recorded per-view costs; no new data, no GPU.

## 3. Design

Copy idea 71's flow into the new folder; replace the k-means assignment with idea 65's direction-cell lookup (reused by path); keep idea 71's records, splits, seeds, CI and summary. Report: cells used, views per cell, the k-means arm, the oracle per view.

## 4. Cost and risk

Minutes (counted cost). Upside capped by the oracle room on the dragons (0.35-0.7 %). Risk: the cell count chosen on the training views must not be tuned on the test views.

## 5. Execution log

2026-11-15: planned; not coded.
