# Audit: Split Family Registry (one scorer, many plane families)

> [!IMPORTANT]
> **Agent Action Directives**:
> - **Case 1: Verdict GOOD (100% Alignment, 0 Open Items)**
>   - *Action*: Task is fully complete and verified. **Do not modify audited code.** Proceed to the next task in the roadmap.

- **Date:** 20261013-004937
- **Scope:** 
  - `include/nosp/spatial/SplitFamily.hpp`
  - `src/spatial/SplitFamily.cpp`
  - `include/nosp/spatial/FamilyDatasetSchema.hpp`
  - `src/spatial/FamilyDatasetFile.cpp`
  - `include/nosp/spatial/OptimalSliceEvaluator.hpp`
  - `src/spatial/OptimalSliceEvaluator.cpp`
  - `tests/spatial/test_split_family_registry.cpp`
  - `CMakeLists.txt`
  - `tools/training/nosp_family_schema.py`
  - `tools/training/tests/test_family_schema.py`
- **Target/Oracle:** [`.ignore/implementation/plan_split_family_registry.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_split_family_registry.md) and backlog entry `.ignore/todo/todo.md` (C. Split families: try all, measure which is best, entry C6)
- **Method:** Static code audit, full C++ compilation (`Release` preset with `-Wall -Wextra -Werror`), CTest unit & regression execution (7/7 suites pass, 24,166 checks in `split_family_registry`), and Python pytest suite verification (5/5 tests pass).
- **Overall verdict:** GOOD
- **Alignment score:** 100% (10 met, 0 partial, 0 missed of 10)

## Summary
The implementation unifies spatial partition plane candidate generation behind the `ISplitFamily` interface and `SplitFamilyRegistry`, strictly adhering to the "One Scorer" golden rule where split families only emit geometric planes into pre-allocated spans and traversal costs are exclusively measured by `OptimalSliceEvaluator::ScorePlaneOnRays`. Existing axis (153 candidates) and view-depth (19 candidates) split algorithms have been encapsulated into `AxisFamily` and `ViewDepthFamily` while preserving 100% bit-identity regression parity with legacy evaluation vectors. A binary sidecar serializer/deserializer (`FamilyDatasetFile` for `.nospfam` files) with CRC32 integrity validation and its Python reader counterpart (`nosp_family_schema.py`) were implemented and verified through automated test suites.

## Requirements Traceability

| ID | Requirement | Source | Verdict | Evidence (file:line) | Notes |
|----|-------------|--------|---------|----------------------|-------|
| R1 | Frozen Split Family IDs 0..4 & Registry | Explicit (`plan §1.2`) | GOOD | [`SplitFamily.hpp:19-23`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/SplitFamily.hpp#L19-L23), [`SplitFamily.cpp:218-272`](file:///c:/Users/silent/Github/NOSP-/src/spatial/SplitFamily.cpp#L218-L272) | IDs 0=axis, 1=view_depth, 2=camera_frame, 3=free_oriented, 4=pca. Duplicate registration returns false. |
| R2 | Pure Geometric Candidates / One Scorer Invariant | Explicit (`plan §2`) | GOOD | [`SplitFamily.hpp:39-74`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/SplitFamily.hpp#L39-L74), [`SplitFamily.cpp:115-216`](file:///c:/Users/silent/Github/NOSP-/src/spatial/SplitFamily.cpp#L115-L216) | Families emit `FamilyCandidate` without referencing tree builders, rays, or viewpoint profilers. |
| R3 | Shared PCA Frame Extraction | Explicit (`plan §3`) | GOOD | [`SplitFamily.cpp:58-111`](file:///c:/Users/silent/Github/NOSP-/src/spatial/SplitFamily.cpp#L58-L111) | Self-contained cyclic Jacobi 3x3 eigensolver with normalized orthonormal eigenvectors and descending eigenvalues. |
| R4 | Evaluator Delegation & Multi-Family Evaluation | Explicit (`plan §4`) | GOOD | [`OptimalSliceEvaluator.hpp:142-230`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/OptimalSliceEvaluator.hpp#L142-L230), [`OptimalSliceEvaluator.cpp:164-350`](file:///c:/Users/silent/Github/NOSP-/src/spatial/OptimalSliceEvaluator.cpp#L164-L350) | `EvaluateFamilies` iterates any registered family via `ScorePlaneOnRays`. Legacy method delegates to it. |
| R5 | Degenerate Candidates Flagged as `+inf` and Tallied | Explicit (`plan §2, §5`) | GOOD | [`SplitFamily.cpp:167-173`](file:///c:/Users/silent/Github/NOSP-/src/spatial/SplitFamily.cpp#L167-L173), [`OptimalSliceEvaluator.cpp:222-232`](file:///c:/Users/silent/Github/NOSP-/src/spatial/OptimalSliceEvaluator.cpp#L222-L232) | Degenerate candidate intervals set `cand.degenerate=true`; evaluator maps cost to `+inf`, tallies count, and skips profiling. |
| R6 | `.nospfam` Binary Sidecar Writer & Reader | Explicit (`plan §1.2, §4`) | GOOD | [`FamilyDatasetSchema.hpp:15-80`](file:///c:/Users/silent/Github/NOSP-/include/nosp/spatial/FamilyDatasetSchema.hpp#L15-L80), [`FamilyDatasetFile.cpp:8-212`](file:///c:/Users/silent/Github/NOSP-/src/spatial/FamilyDatasetFile.cpp#L8-L212) | Atomic temporary file replacement, IEEE 802.3 CRC32 verification, packed binary records. |
| R7 | Python Binary Reader Contract | Explicit (`plan §4, §5`) | GOOD | [`nosp_family_schema.py:35-148`](file:///c:/Users/silent/Github/NOSP-/tools/training/nosp_family_schema.py#L35-L148) | Strict `struct.calcsize` assertions, payload CRC32 validation, structured numpy cost parsing. |
| R8 | Heightened Test Protocol (C++) | Explicit (`plan §5`) | GOOD | [`test_split_family_registry.cpp:44-420`](file:///c:/Users/silent/Github/NOSP-/tests/spatial/test_split_family_registry.cpp#L44-L420) | 24,166 checks pass: frozen IDs, fixed candidate counts, 100% bit-identity on bunny poses, degenerate handling, `.nospfam` round-trip. |
| R9 | Python Test Suite (HTP) | Explicit (`plan §5`) | GOOD | [`test_family_schema.py:18-105`](file:///c:/Users/silent/Github/NOSP-/tools/training/tests/test_family_schema.py#L18-L105) | Valid roundtrip, rejects unknown family ID (99), rejects count mismatch, rejects corrupted CRC, rejects invalid magic. |
| R10 | Zero Allocation Invariant | Explicit (`AGENTS.md`) | GOOD | [`SplitFamily.cpp:141-216`](file:///c:/Users/silent/Github/NOSP-/src/spatial/SplitFamily.cpp#L141-L216) | `Generate` writes directly into caller-allocated `std::span<FamilyCandidate>`. Internal depth buffer is stack-allocated (64 entries). |

## Findings

### Bugs
None found.

### Needs Work
None found.

### Out of Scope / Misaligned
None found.

### Good
- **Bit-Identity Regression Verified:** Evaluator results for legacy `costVector` and `viewDepthCostVector` on canonical Stanford Bunny poses produce identical float values via `memcmp`.
- **Zero-Allocation Memory Safety:** `ISplitFamily::Generate` operations operate strictly on pre-allocated caller spans with stack-allocated temporary scratch.
- **Fail-Fast Binary Integrity:** Both C++ and Python readers immediately reject corrupted CRC32 hashes, truncated payloads, or mismatched candidate counts.
- **Strict Compiler Warnings:** Compiled cleanly under `-Wall -Wextra -Werror` with 0 warnings.

## Prioritized Action List
1. None required for `split-family-registry`. Proceed with downstream dependent tasks: `camera-frame-split-family` (entry C7) or `view-depth-camera-to-object-slide` (entry C8).

## Assumptions & Limits
- Verified on Windows x86_64 using MSYS2 UCRT64 GCC 16.1.0 with CMake Ninja Release build.
- Tested using the canonical Stanford Bunny mesh (`external/3d/bunny.obj.txt`).
