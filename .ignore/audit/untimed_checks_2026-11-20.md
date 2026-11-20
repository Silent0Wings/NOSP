# Untimed checks, 2026-11-20

Read-only. No repository file was edited. No build, no flow run, no timed run, no training.
One smoke run of `nosp_datagen` (2 views) wrote only into the scratch folder:
`C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\untimed_checks\`

---

## Check 1: hierarchical-collector-integration

Todo entry: `.ignore/todo/todo.md:1561` (also `.ignore/todo/todo_spatial_splitting.md:92`).

The entry is still open as a whole. Its three main sub-tasks are ticked. Two items are still open.

| Sub-task | Status | Where |
|---|---|---|
| per-view-hier-export | Done (ticked in the todo, batch 37, 2026-10-28) | `src/spatial/DatagenMain.cpp:608-617` (flags `--hier`, `--hier-max-depth`, range check 1 to 3); `src/spatial/BatchDataCollector.cpp:109-115` (sidecar design), `:1216` (`LabelViewpointWithCachedRays` on the cached rays), `:1062` (`HierarchicalDatasetFile::Write`, one NOSPHIE serializer). Tests: `tests/spatial/datagen_hier_sidecar.cmake`, `CMakeLists.txt:2806`; `TestHierSidecar` in `tests/spatial/test_batch_data_collector.cpp:1231`. |
| resume-checkpoint-parity | Done | `src/spatial/BatchDataCollector.cpp:755-812` (hier checkpoint, journal trim, depth-change refusal, non-hier resume refusal). |
| determinism-contract | Done (todo says threads 1 vs 4 give identical `.nospds` and `.hier`) | `CMakeLists.txt:3002` (`hier_datagen_threads`), `tests/spatial/hier_datagen_threads.cmake`. |
| python-cross-check | Done (owner closed it 2026-11-05) | `tools/training/tests/test_hier_schema.py:2044` ff. (Python root parity against a fresh `nosp_datagen --hier` run). |
| hier-provenance (`PATH.hier.provenance.json`) | Not done, but accepted as a deviation | Owner decision 2026-11-05: maxDepth stays in `PATH.hier.ckpt`, no sidecar. |
| `--hier-families` (extra split families in the hier collector) | Not done | No such flag in `src/` or `tools/` (grep). Follow-up named at `.ignore/todo/todo.md:3472`. |
| `full-orbit-bunny-evidence` (`todo_spatial_splitting.md:112`) | Not done here | Needs the full-orbit bunny `--hier` run and its artefact `.ignore/benchmark_results/bunny_hier_dataset_provenance.md`. Not run (out of scope: no full runs). |

### Binary and smoke run

- Binary: `build/bin/nosp_datagen.exe` (mtime 2026-10-28 22:25). It is newer than the last change to `DatagenMain.cpp` and `BatchDataCollector.cpp` (both 2026-10-28 22:12). It contains the `--hier` strings. `--help` lists `--hier` and `--hier-max-depth` (help text `DatagenMain.cpp:146-150`). Two other variants also contain the flag: `build-variants/gcc/bin/nosp_datagen.exe` and `build-variants/noonnx/bin/nosp_datagen.exe`.
- Whether this binary includes the later batch-39 thread-local fix: not verified.
- Input: the default mesh, `external/3d/bunny.obj.txt` (2503 vertices, 4968 triangles, the only mesh input in the repo).
- Command run once:
  `build/bin/nosp_datagen.exe --out <scratch>\hier_smoke.nospds --views 2 --threads 1 --rays 16 --hier --hier-max-depth 2`
  Exit 0. Elapsed 1476 ms.
- Output checked in scratch:
  - `hier_smoke.nospds.hier` starts with `NOSPHIE\0`.
  - Header fields: version 1, viewCount 2, nodeCount 14, candidateCount 153.
  - File size 9744 bytes = 64 (header) + 2 x 52 (view records) + 14 x 684 (node records). This matches the v1 layout (`include/nosp/spatial/HierarchicalDatasetExporter.hpp:58, 68, 90`).
  - The flat `.nospds` holds 2 records, matching viewCount 2.
  - The run log reports `hier: ... nodes=14 ... root_demoted=0`.

### Suggested todo text (for the main session to merge)

- Keep `hierarchical-collector-integration` open. Done: per-view export, resume, determinism, python cross-check. Open: `--hier-families` (collector) and `full-orbit-bunny-evidence` (needs the full-orbit run, owner-approved).

---

## Check 2: prerun-audit-cleanup (ideas 103, 105, 115, 116, 117, 123)

Audit: `.ignore/audit/prerun_audit_103_123_2026-11-13.md`. Todo entry: `.ignore/todo/todo.md:400`.
Owner decisions: `.ignore/owner_decisions.md`. Catalog: `doc/ideas/catalog.json`.

Verdict files checked: `playground/_output/<idea>/full/verdict.json` and `quick/verdict.json`.

### Summary table

| Idea | Catalog gate_note (2026-11-20) | Verdict on disk | Owner decision | Audit fixes in code | Conclusion |
|---|---|---|---|---|---|
| 103 | BLOCKED 2026-11-13 (network removes nothing on T100k_1) | full: INCOMPLETE, exit 3 | item 80 (2026-11-17): dropped from the queue, cause no headroom | Most S0/S1/S2 fixed. README still stale | nothing left (dropped) |
| 105 | BLOCKED, final (full run 2026-11-13, re-run 2026-11-14) | full: INCOMPLETE, exit 3 | item 10: "No re-run" | Fixed: random control arm, budget 50 %, frame-size check | nothing left (BLOCKED final) |
| 115 | BLOCKED 2026-11-15 and INCOMPLETE 2026-11-16 | full: INCOMPLETE, exit 3 | items 44, 77 (blocked); item 80 (2026-11-17): DROP, no headroom | Most fixed. Header key not verified | nothing left (dropped) |
| 116 | FAIL 2026-11-15 (learned 57-72 % slower) | full: FAIL, exit 4 | rule in round 51 (`owner_decisions.md:875`) and item 45: "A PASS or FAIL is final" | Fixed before the run (see below) | nothing left (FAIL final) |
| 117 | BLOCKED 2026-11-15 (network keeps everything) | full: INCOMPLETE, exit 3 | item 46 (blocked); no later decision | Most fixed. Found-share guard not added | nothing left unless a new run is asked; one fix still open (see below) |
| 123 | PROPOSED, not run; pins refilled and GPU batch 2026-11-18 | quick only: INCOMPLETE (2026-11-15, before the 2026-11-18 changes); no full verdict | item 86 declared the gate "to run after 121"; not in the item 124 staged list | All 8 mechanical items fixed | nothing left in code; owner decision open on whether to run |

### Per idea

**103 (ray subtree skip).**
- Catalog and verdict agree: BLOCKED, the network removed nothing on T100k_1 seed 1337.
- Owner item 80 (`.ignore/owner_decisions.md:1028`) dropped 103 from the queue, for the same reason as 115.
- Audit fixes checked:
  - S0 degenerate-arm guard: done. `playground/103_occlusion_ray_subtree_skip/scripts/run_flow.py:421-425`.
  - S1 walk-mismatch tolerance (1e-4 of rays): done. `run_flow.py:369-375`.
  - S2 order rule (reshuffle while first arm equals previous last): done. `cpp/src/nosp_x103_ray_skip.cpp:600-603`.
  - S3 stale text: not done. `README.md:68` still says `--width` and `--height`.
  - S2 unused config keys: not applicable. `tool100` is read at `run_flow.py:80`.
- Size of the README fix: one line. Would matter only if 103 were run again. No owner decision asks for that.

**105 (streaming prefetch).**
- Catalog: BLOCKED, final. Full run 2026-11-13 and re-run 2026-11-14 both INCOMPLETE. The learned prefetch was 50-90 % slower than load on demand.
- Owner item 10 (`.ignore/owner_decisions.md:864`): "No re-run". The owner item 7 also moved the budget to 50 %.
- Audit fixes checked:
  - S0 seeded random prefetch control arm: done. `playground/105_occlusion_streaming_prefetch/scripts/run_flow.py:90, 637-638, 729`.
  - S1 frame larger than the budget: done as a check and as the owner's 50 % budget. `scripts/prefetch_core.py:39-40, 157-158`; `run_flow.py:21`.
  - S1 test that asserted the holes sentence in the gate: done. `tests/test_prefetch.py:50-51` now asserts it is not in `Q.GATE`.
  - S1 `threads: 1` in the config: not verified (config file name not checked).
- Conclusion: nothing left. The A/A control failed on two meshes, so a re-run would not help.

**115 (gameplay ray skip).**
- Catalog: BLOCKED 2026-11-15, then INCOMPLETE 2026-11-16 (hardware preflight failed, numbers unknown).
- Owner item 80 (`owner_decisions.md:1028`): DROP, cause no headroom.
- Audit fixes checked:
  - S0 trace writes removed triangles, blocks off, and hits: done. `cpp/src/nosp_x115_gameplay_ray_skip.cpp:623`.
  - S0 degenerate-arm guard: done. `scripts/run_flow.py:316-322`.
  - S1 missing `DatasetProvenance.hpp` include: done. `cpp:37`.
  - S0 segment end (99 % of the length): done with a closest-hit walk at tMax 1 and a 0.99 direction scale. `cpp:13, 69-70, 522-527`.
  - S1 header key: the tool writes `adjacent_same_arm` (`cpp:616`), the flow checks `adjacent_same_mesh` through `Q.tool_header_problems` (`run_flow.py:253`). Not verified against that function.
- Conclusion: nothing left (dropped).

**116 (broad-phase pair pruning).**
- Catalog and verdict agree: FAIL, exit 4, 57-72 % slower than sort-and-sweep (pooled A/A 0.999-1.000).
- Rule (owner round 51, `.ignore/owner_decisions.md:875`): a PASS or FAIL is final.
- Timing of the code: `cpp/src/x116_broadphase.hpp` has mtime 2026-11-13 20:03. The FAIL verdict is from 2026-11-15 13:09. So the FAIL ran on the current code.
- Audit fixes checked:
  - S0 region lookup by brute force: fixed before the run. Descent of the k-d tree, at most six compares. `x116_broadphase.hpp:128-141` (comment "Six compares at most").
  - S1 `group_table` stub: fixed. `run_flow.py:126, 207-216` read `groups.csv`.
  - S2 degenerate-network guard (kept share at or above keep_max): done. `scripts/broadphase_pair_pruning_core.py:381-392`.
  - S2 sort-and-sweep warm order (sap re-sorts each pass): not done. It affects only a new run.
  - S3 test asserts empty pins: not done. `tests/test_broadphase_pair_pruning.py:159-162` would fail once pins are filled.
- Conclusion: nothing left (FAIL is final). The two open items matter only if the owner asks for a new 116 run, which no decision does.

**117 (proximity query radius).**
- Catalog and verdict agree: BLOCKED. The network keeps everything on 18 of 27 mesh-seed pairs (owner item 46, `owner_decisions.md:962`).
- No later owner decision mentions 117.
- Audit fixes checked:
  - S1 prediction provenance: done. `playground/117_proximity_query_radius/scripts/run_flow.py:338`.
  - S1 processor check: present. `run_flow.py:290-291, 318` (substring of `PROCESSOR_IDENTIFIER`).
  - S2 worst seed for found share: done. `run_flow.py:411-412`.
  - S2 divide by zero: done. `run_flow.py:284` (NaN, never a division by zero).
  - S2 order rule: done. `playground/117_proximity_query_radius/cpp/src/` tool at lines 380 and 395-396.
  - S0 found-share guard (pooled found over oracle at or above 0.99, INCOMPLETE otherwise): not done. Found share is reported only (`run_flow.py:23, 374`).
  - S3 test asserts `DECLARED` starts with "DECLARED 2026-11-13 by the owner": `tests/...py:47-49`. The catalog says "PROPOSED, not declared". Not resolved.
- Size of the open fix: about 10 lines in the score stage of `run_flow.py` plus one gate sentence. The owner must confirm the gate wording (audit item 1). It matters only if a new 117 run is wanted. No owner decision asks for one.
- Conclusion: nothing left unless the owner asks for a new run.

**123 (GPU-driven culling).**
- Catalog: PROPOSED, not run. Pins refilled and CPU network inference replaced by one GPU batch per mesh and seed on 2026-11-18.
- Quick verdict (INCOMPLETE, 2026-11-15 23:36) is older than the 2026-11-18 changes. No full verdict exists.
- Conflict: the catalog says "not declared". Owner item 86 (`owner_decisions.md:886`) says the gate is declared, to run after 121. Owner item 124 (`owner_decisions.md:1131`) does not list 123 among the ideas staged for a re-run.
- Audit fixes checked (all 8 mechanical items):
  1. Per-view GPU mask file: done. Tool writes `_gpu_mask_<arm>.bin`, `cpp/src/nosp_x123_gpu_culling.cpp:1375`. Flow reads it at `scripts/run_flow.py:629`.
  2. Compute-only arm: done. Tool flag `--compute-arm` at `cpp:229`, `scripts/gpu_core.py:90`.
  3. Weight header: done on the Python side (`uint32 L`, then L pairs), `scripts/gpu_core.py:164-177`. The C++ parser reads `4 + 8 L` header bytes (`cpp/src/x123_net.cpp:49`).
  4. CLI tokens: done. Tool flags `--net-arm`, `--compute-arm`, `--mask-arm` at `cpp:228-230`. Tests `tests/test_gpu_culling.py:328-332`.
  5. CSV columns: done. Tool header `view,arm,cells_drawn,median_ns,min_ns,upload_bytes` at `cpp:1408`, flow `scripts/gpu_core.py:89`.
  6. `WordsForCells` marked inline: done. `cpp/src/x123_net.hpp:73`.
  7. GL 4.3 raylib build: done. `cpp/CMakeLists.txt:9-11, 53-59` (OPENGL_VERSION 4.3).
  8. Tests lock in the new CLI: done (see item 4).
  - Also checked: `const` in shaders (none found in `cpp/shaders/*.comp`), and the distance-rule budget now comes from calibration poses (`run_flow.py:531-534`).
  - Not checked: the memory criterion (audit item 11), camera bytes note (item 12), and README stale text (items 14).
- Conclusion: nothing left in code. Open decision for the owner: whether the 123 timed run should run (item 86 says yes, after 121; 121 is closed FAIL and dropped; not in the item 124 list). The run itself is estimated at 2 to 4 h (audit item 13). No run was done here.

---

## Not verified

- Check 1: whether `build/bin/nosp_datagen.exe` includes the batch-39 thread-local fix (binary is from 2026-10-28 22:25; source 22:12).
- Check 1: the full-orbit bunny run and its artefact (not run; out of scope).
- Check 1: whether `--hier` output is fully identical across 1 and 4 threads in this build (only the todo's claim and the CTest entry were read).
- Check 2, 105: `threads` in the prefetch config (audit item S1 "threads: 1"). Config file not opened.
- Check 2, 115: whether the header keys match `Q.tool_header_problems` (`adjacent_same_arm` vs `adjacent_same_mesh`).
- Check 2, 116: the sort-and-sweep warm order and the pins test (open, matters only for a new run).
- Check 2, 117: the `DECLARED` test versus the catalog's "not declared" note (not resolved).
- Check 2, 123: memory criterion, camera-bytes note, README and plan stale text (items 11, 12, 14).
- Catalog and owner-decision wording was read by search and excerpt, not in full for every item.
- No idea was run, built or tested in this check. Verdict and catalog text were read as recorded.
