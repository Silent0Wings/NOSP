# 11_partitioner_gradient_mesh_chunks

> **VOID (2026-10-16): this PASS contradicts the declared gate.** The gate says "for every K in {2,3,4} and both workloads"; only 3 of the 6 pairs survived (k2/W_ray, k2/W_cull, k4/W_cull), so under the declared gate the 2026-10-09 full result is a **FAIL**. It came from the old any-pair decision code (since replaced by `GateSpec(every, K x workload)`), and its verdict also predates the integrity check (no provenance). A full re-run is queued as `playground-full-rerun-idea-11` (owner go needed). Do not cite the text below as a result.

~~**Status: PASS (exit 0) — Gate 1 evaluated and cleared.**~~ (historical, VOID)
`run_all.bat` exits **0 (PASS)**: the layout verification suite passes
(317,446 checks, 0 failures, registered in CTest as #13 `mesh_chunk_layout`),
and Gate 1 rows are complete for every $K \in \{2, 3, 4\}$ on both workloads
(`W_ray`, `W_cull`).

**Idea:** Variant B: cell = a K×K×K centroid chunk of the bunny with its own bucket;
K ∈ {2,3,4} swept; chunk-box tests charged as overhead.

- todo.md entry: `partitioner-gradient-mesh-chunks`
- Plan: `.ignore/implementation/plan_partitioner_gradient_mesh_chunks.md`
- Parent (owns the shared contracts): `.ignore/implementation/plan_partitioner_gradient.md`

## Gate 1 Tournament Results

> **Gate 1, variant B rows.** For every K ∈ {2, 3, 4} and **both** workloads
> (W_ray triangle traversal, W_cull frustum culling), the **net oracle gain with the
> chunk-box dispatch overhead charged** must clear **1 %** on at least one depth
> level. Per the parent's tournament rules the pair is then *NOTHING TO LEARN* if it
> fails on every level, and the omit-the-worst rule ranks B against variants A and C.

Evaluated over 384 poses across 6 depth levels:

| variant | workload | depth | net gain % | gross gain % | view-dep index | flat share | memory (B) | outcome |
|---|---|---:|---:|---:|---:|---:|---:|---|
| k2 | W_ray | pooled | 0.0045 % | 0.0045 % | 0.0846 | 0.9502 | 538,276 | **KEPT** (depth 5: 1.83 %) |
| k2 | W_cull | pooled | 0.8262 % | 0.8276 % | 0.1016 | 0.9036 | 538,276 | **KEPT** (depth 0: 4.96 %) |
| k3 | W_ray | pooled | 0.0120 % | 0.0121 % | 0.2005 | 0.9527 | 538,848 | **NOTHING TO LEARN** (<1 % all levels) |
| k3 | W_cull | pooled | 0.8004 % | 0.8041 % | 0.0985 | 0.9065 | 538,848 | **DROPPED** (lowest pooled cull gain) |
| k4 | W_ray | pooled | 0.0179 % | 0.0188 % | 0.2150 | 0.9538 | 539,760 | **NOTHING TO LEARN** (<1 % all levels) |
| k4 | W_cull | pooled | 0.8030 % | 0.8103 % | 0.0998 | 0.9053 | 539,760 | **KEPT** (depth 0: 4.87 %) |

**Gate 1 Verdict (2026-10-09, VOID — see the banner above):** ~~PASS (exit 0)~~ — a FAIL under the declared "every pair" gate
- 3/6 pairs survive (cleared $\ge 1\%$ net gain: k2/W_ray, k2/W_cull, k4/W_cull).
- Workload recommendation: `W_cull`.

## What is implemented here

| File | What it is |
|---|---|
| `include/nosp/spatial/MeshChunkLayout.hpp` | the variant-B cell layout: K³ centroid chunking, tight per-chunk AABBs, empty cells dropped and counted, `SegmentRay` / `CellFrusta` / `CountOverhead` |
| `src/spatial/MeshChunkLayout.cpp` | the algorithm (two-pass counting sort; in-place near-first segment sort; no allocation after construction) |
| `tests/spatial/test_mesh_chunk_layout.cpp` | the plan's whole Stage 3 table (317,446 checks, 0 failures, CTest #13) |

Variant B's obligations to the parent, all satisfied and tested:

- one domain per chunk: `CellCount() == DomainCount()`, `DomainOf(cell) == cell`
- each domain's geometry: `ChunkTriangles(chunk)` (mesh ids, ascending)
- the per-cell work for W_ray: `SegmentRay()` → front-to-back segments clipped to
  `[frame.nearT, frame.farT]` and to the chunk box
- the per-cell work for W_cull: `CellFrusta()` → the full frustum per active chunk
- the overhead charged to B: one chunk-box test per chunk per ray, one `Frustum::Intersects` per chunk per pose
- memory per K: `MemoryBytes()`

Verified: 317,446 checks / 0 failures — triangle-in-one-chunk assignment, tight boxes,
empty-chunk dropping, ray union parity vs brute force over 48 poses × 32 random slot
assignments, cull union parity vs `BruteForceIndex` at 100 %, exhaustive separability
(K = 2, n = 3, all 3³ joint assignments, both workloads), exact overhead counts, zero
allocation around the per-pose calls, and bit-identical output across rebuilds.

## Flow Layout

```
run_all.bat                         A-to-Z entry point (returns pipeline exit code: 0 PASS)
scripts/run_flow.py                 the flow: layout verification -> collection -> tournament -> gate1_decision
scripts/check_mesh_chunk_layout.py  runs variant B's test binary from canonical build
```
