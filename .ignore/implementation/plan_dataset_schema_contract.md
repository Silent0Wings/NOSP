# Implementation Plan: Dataset schema contract (`.nospds` v2)

**Feature Name:** `dataset-schema-contract`
**Plan Status:** 🟢 Completed in code (backfilled 2026-10-28; this plan records what ALREADY exists, it adds no new work and no new results)
**Backlog entry:** `.ignore/todo/todo.md` (`dataset-schema-contract`, ticked `[x]`, line ~1019; Difficulty: Low, Effort: Low)
**Depends on:** `spec-contract-reconciliation`
**Target Files (all exist):**
- `include/nosp/spatial/DatasetSchema.hpp` (C++ writer / reader, header-only)
- `tools/training/nosp_schema.py` (Python mirror)
- `tests/spatial/test_dataset_schema.cpp` (CTest `dataset_schema_contract`, CMake `CMakeLists.txt:1496-1506`)
- Python cross-language readers exercised in `tools/training/tests/test_dataset_provenance.py`, `tools/pipeline/tests/test_e2e.py`

**Architectural References:**
- `include/nosp/Core.hpp` (`kSplitOffsetCount`, `CameraPoseRecord`; the 153-slot candidate vector is `3 x kSplitOffsetCount`)
- `include/nosp/math/Crc32.hpp` (the one CRC-32 implementation)

---

## 1. Problem Statement & Scope
### 1.1 Problem
The C++ collector and the Python training scripts must never disagree silently about the byte layout of a dataset. The contract is a fixed 64-byte header plus fixed-size records, a version number that is refused (never reinterpreted) on mismatch, and a CRC32 over the record payload.

### 1.2 Scope
In: header layout, record layout, version policy, CRC policy, the Python numpy mirror, the tests. Out: the provenance sidecar (`DatasetProvenance`, plan `plan_dataset_fingerprint_chain.md`) and family / structure schemas (`FamilyDatasetSchema.hpp`, `StructureDatasetSchema.hpp`).

## 2. Architectural Principles & Golden Rules
1. **Frozen field order.** `DatasetRecord` fields are mirrored byte for byte by Python; new fields are appended after `costVector`, never inserted (`DatasetSchema.hpp:52-57`).
2. **Refuse, do not guess.** A version, record-size, file-size or CRC mismatch makes `DatasetFile::Read` return false with a message (`DatasetSchema.hpp:154-196`).
3. **Compile-time size pins.** `static_assert` on `sizeof(DatasetHeader) == 64` (`:50`) and `sizeof(DatasetRecord) == 684` (`:79`); Python asserts the numpy `itemsize` equals the record size (`nosp_schema.py:74`).

## 3. Already-Implemented / Baseline State (read from code 2026-10-28)
| Backlog sub-task | Where it exists |
|---|---|
| `file-header` | `DatasetHeader` (`DatasetSchema.hpp:34-50`): magic `NOSPDS\0\0`, `uint16 version` (=2, `:19`), `recordCount`, `candidateCount` (153), `axesCount` (3), `tMin` / `tMax` / `tStep`, `ct` / `ci`, `recordSize`, `payloadCrc32`, 12 reserved bytes |
| `record-layout` | `DatasetRecord` (`:58-78`): `CameraPoseRecord pose` (36 B), `bestAxis`, `bestT`, `bestCost`, `sahCost`, `headroomPct`, `nearTie`, `costVector[153]`, then the schema-v2 trailing floats `viewDepthBestT`, `viewDepthBestDistance`, `viewDepthHeadroomPct` |
| `python-mirror` | `CAMERA_POSE_DTYPE` (itemsize assert `nosp_schema.py:54`), `DATASET_RECORD_DTYPE` (assert `:74`), `MAGIC` (`:18`), `CURRENT_VERSION = 2` (`:19`), `load_nosp_dataset` (`:92`), `write_nosp_dataset` (`:171`) |
| `integrity-checksum` | C++ `ComputeCRC32` (`DatasetSchema.hpp:27`), written in `Write` (`:100`), verified in `Read` (`:191-196`); Python `zlib.crc32` check (`nosp_schema.py:145-148`) |
| `cross-language-test` | C++ `tests/spatial/test_dataset_schema.cpp` (`TestStructSizes:34`, `TestWriteAndReadRoundTrip:49`, `TestVersion1Rejection:119`, `TestCorruptedPayloadRejection:155`, `TestInvalidMagicRejection:183`); Python side reads C++-written fixtures (`tools/training/tests/test_dataset_provenance.py`, fixture `cxx_dataset`) |
| Done-when: "version-mismatched or corrupted file fails loudly on both sides" | C++ `Read` error strings (`DatasetSchema.hpp:158-164`, `:193-195`); Python `ValueError` (`nosp_schema.py:127-128`, `:146-148`) |

History visible in code: version 2 appended the view-aligned depth label; a v1 file (672-byte records) is rejected (`DatasetSchema.hpp:16-19`, `:154-164`).

## 4. Staged Implementation Breakdown
No stage is open. If the layout changes again: (1) append fields after the last one, (2) bump `kDatasetSchemaVersion` and `CURRENT_VERSION` together, (3) update both `static_assert`s and the numpy dtype, (4) regenerate every dataset (old files are refused by design).

## 5. HTP Test Matrix (existing coverage only)
| Cat | Test | Assertion |
|---|---|---|
| I | `dataset_schema_contract` (`TestStructSizes`) | `sizeof(DatasetRecord) == 684`, `kDatasetSchemaVersion == 2`, `kCandidateCount == 153`, `offsetof(costVector)` pinned |
| I | `TestWriteAndReadRoundTrip` | write then read returns the same records |
| N | `TestVersion1Rejection`, `TestInvalidMagicRejection`, `TestCorruptedPayloadRejection` | each makes `Read` return false |

## 6. Risks
1. The Python mirror is hand-written beside the C++ struct (not generated from one field list, as the backlog sub-task `python-mirror` words it); only the itemsize assert and the cross-language reads keep them aligned. A same-size field reorder would pass the size assert; the fixture reads are the guard.
2. No measured result is claimed by this plan.

## 7. Verification Commands
```bash
ctest --test-dir build -R dataset_schema_contract --output-on-failure
python -m pytest tools/training/tests/test_dataset_provenance.py
```

## 8. Definite Acceptance Criteria
- A version-mismatched or corrupted `.nospds` is refused with a message by both `DatasetFile::Read` and `load_nosp_dataset` (met in code as cited above; re-run the commands in section 7 to refresh the evidence).
