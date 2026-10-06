# m1_dataset_5000.nospds — schema-v2 regeneration provenance

Regenerated for backlog entry `regenerate-dataset-schema-v2` (schema bump v1 ->
v2: `DatasetRecord` 672 -> 684 bytes, three view-depth label fields appended
after `costVector`).

## Invocation

```
build-w1-datagen\bin\nosp_datagen.exe ^
    --out .ignore\benchmark_results\m1_dataset_5000.nospds ^
    --views 5000 --threads 0 --rays 64 --steps 50 --radius 0 --seed 1337 --checkpoint 16
```

(exit code 0; telemetry: `views=5000 skipped=0 records=5000`,
final payload `crc32=0xE843A0A1`.) Configuration mirrors the M1-era evidence in
`audits/audit_20261002-153829_Batch_Data_Collector.md` ("standard configuration
uses M = 64 ray grid resolution and K = 50 steps (153 candidate planes)") plus
the repo defaults: views 5000 (M1 record count), seed 1337, radius 0
(OrbitRig auto-fit), threads 0 (hardware). `--steps 50` is mandatory for
schema v2.

## Output evidence

- header: magic `NOSPDS\0\0`, version 2, recordCount 5000, candidateCount 153,
  axesCount 3, tMin 0, tMax 1, tStep 0.02, ct 1.0, ci 1.2, recordSize **684**,
  payloadCrc32 `0xE843A0A1`
- file size 3,420,064 = 64 + 5000 * 684
- loads via `tools/training/nosp_schema.py::load_nosp_dataset` (CRC + schema
  validated)
- `m1_dataset_5000.nospds.ckpt` is the CLI's own final-close sidecar
  (lastViewId 4999, recordsWritten 5000, crc32 0xE843A0A1), left in place
  because it is coherent with the finished file (the CLI rewrites it at final
  close; `--resume` against the completed file is a no-op finalize).

## View-depth label statistics (schema-v2 columns, n = 5000)

| column | min | max | mean | std | non-zero fraction |
|---|---|---|---|---|---|
| `viewDepthBestT` | 0.116355 | 0.900824 | 0.537138 | 0.211374 | 1.0000 |
| `viewDepthBestDistance` | 5.675944 | 8.963477 | 7.425151 | 0.796230 | 1.0000 |
| `viewDepthHeadroomPct` | -17.922285 | 0.000000 | -5.718690 | 4.096111 | 0.8382 |

All 5000 records carry a measured depth label (`viewDepthBestDistance > 0`);
the 16% zero `viewDepthHeadroomPct` values are measurements where the depth
split matched the SAH baseline cost exactly, not missing labels.

## Known drift vs the historical v1 file (for follow-up)

The previous v1 artefact (CRC32 `0x3A9793EA`, deleted after this file was
verified) was generated from a PRE-COMMIT working tree (file mtime
2026-10-02 15:35, predating commit `b152d7f` 16:53). Sphere-fitting its 5,000
orbit poses shows its scene was `GenerateSyntheticScene(seed=1337,
triangleCount=64)` — the header default — while the committed CLI hardcodes
600 triangles (`DatagenMain.cpp`: "~600-triangle two-cluster scene per the
datagen brief"). Orbit geometry therefore differs slightly:

| | old v1 file | this v2 file (current CLI) |
|---|---|---|
| orbit center | (0.0754, 0.0731, 0.0011) | (0.0538, 0.0579, 0.0121) |
| orbit radius | 7.19128 | 7.32611 |

views/seed/rays/steps/radius are mirrored exactly; only the baked-in scene
triangle count (not a CLI knob) differs. If byte-comparable viewpoints with the
historical M1 baselines are needed, the CLI's scene call would have to be
parameterized — out of scope here (the CLI already emits v2 records).

---

## Coordinator addendum (2026-10-06) - artifact refresh

The file at the canonical path was regenerated a second time at 2026-10-06 03:55:06
(payload CRC32 0xA184FB77) before the earlier run's provenance above could be
finalized as canonical. The second build compiled the concurrent workstream's newer
OptimalSliceEvaluator / BatchDataCollector / ViewAlignedSplitter sources (edits
landing 03:00-03:48), which changed the depth-band sweep and therefore the label values
(e.g. viewDepthBestT range moved from 0.116-0.901 to 0.250-0.734, mean 0.605;
viewDepthBestDistance mean 7.716; viewDepthHeadroomPct mean -6.68). The CLI
invocation, viewpoint count (5,000), seed (1337), rays (64) and steps (50) were
identical to the first run.

Coordinator decision: the 0xA184FB77 artifact is CANONICAL - its labels reflect the
evaluator implementation currently in the working tree. The record above is retained
unchanged as the historical provenance of the first (superseded 0xE843A0A1) run.
Verified state: schema v2, recordSize 684, 5,000 records, viewDepthBestT /
viewDepthBestDistance / viewDepthHeadroomPct all non-trivial (5,000/5,000 depth
labels measured), tools/training/tests/test_dataset_regeneration.py 2/2 passing, and
no schema-v1 file remains anywhere in the repository.

---

## NON-CANONICAL (2026-10-06, bunny-ground-truth-dataset)

This dataset was collected on `BatchDataCollector::GenerateSyntheticScene(seed, 600)`: two clusters of small triangles, **not the Stanford Bunny**. It does not satisfy the M1 gate. The canonical M1 dataset is now `bunny_dataset_5000.nospds` (see `bunny_dataset_5000_provenance.md`). This file is kept for forensics only. It has no provenance sidecar, so `load_nosp_dataset_with_provenance` refuses it.
