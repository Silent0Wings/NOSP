# Implementation Plan: Actionable `outError` Diagnostics for `HierarchicalDatasetFile::Write`

**Feature Name:** `hierarchical-export-write-diagnostics`
**Plan Status:** 🟢 Completed
**Target Files:**
- `include/nosp/spatial/HierarchicalDatasetExporter.hpp` (`Write` declaration + contract comment)
- `src/spatial/HierarchicalDatasetExporter.cpp` (refusal-path error messages)
- `tests/spatial/test_hierarchical_dataset_exporter.cpp` (error-text assertions)
**Architectural References:**
- Backlog entry: `hierarchical-export-write-diagnostics` — `.ignore/todo/todo.md` line 493, mirrored in `.ignore/todo/todo_spatial_splitting.md` line 112
- Contract precedent: the `Read` `std::string* outError` contract in the same header (one actionable sentence per refusal)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`HierarchicalDatasetFile::Write` returns a bare `bool`, while `Read` carries a full actionable-`outError` contract. A refused write is therefore indistinguishable from an I/O failure: a caller cannot tell "your data is malformed" (wrong cost-vector size) from "the disk is full / path unopenable". The tests compound this — `TestWriteValidation` asserts only the `false`, never a reason.

### 1.2 Scope
- `out-error-channel`: give `Write` the same trailing `std::string* outError = nullptr` contract as `Read`, one actionable sentence per refusal path.
- `refusal-path-tests`: extend `test_hierarchical_dataset_exporter` to assert the error text for each refusal, not just the `false`.

### 1.3 Non-Goals
- No change to what is refused (validation rules, validate-fully-before-open ordering, "no partial file" guarantee) — only the reporting channel.
- No change to `Read`, the on-disk format, or any caller call-site semantics.
- No new callers: production use arrives with `hierarchical-collector-integration`.

## 2. Architectural Principles & Golden Rules
- **Same contract on both directions:** `Write` mirrors `Read`'s `outError` shape — trailing defaulted pointer, one sentence, cleared on success.
- **Fail before touching the disk:** all refusals still fire in Phase 1 (validate-everything) before the file is opened — messages change nothing about partial-file safety.
- **Actionable, not descriptive:** each message names the offending view/node/path plus expected vs found values.
- **Test the text, not just the bit:** every practically constructible refusal gets an assertion on its message keyword, following the existing `tryRead` pattern.

## 3. Already-Implemented / Baseline State
- `src/spatial/HierarchicalDatasetExporter.cpp` `Write` has four refusal sites: (1) scored node with `costVector.size() != 153`, (2) unlabelled node carrying a non-empty vector, (3) total node count exceeding `uint32` max, (4) `!out.is_open()` after the payload is fully serialized — all return bare `false`; the header documents "validate fully before opening the file".
- `Read` (same file) uses a local `fail(...)` lambda writing `*outError` and clears `*outError` on success; its ordered messages (magic, version, "Node record size mismatch", "Unsupported candidate count", size, "CRC32 checksum mismatch", "Structural validation failed: ...") are the style to match.
- `tests/spatial/test_hierarchical_dataset_exporter.cpp` (CTest `hierarchical_dataset_exporter`, 665 checks): `TestWriteValidation` covers refusals (1) and (2) asserting only `!Write` and file-not-created; `TestCorruptionRejections` shows the message-keyword assertion pattern (`err.find("CRC32") != npos`, etc.) for `Read`.
- `HierarchicalDatasetFile::Write` is called only from that test file today (repo-wide grep) — appending a defaulted parameter is source-compatible for every existing call.

## 4. Staged Implementation Breakdown

### Stage 1: Error Channel Contract
- **Stage 1, Item 1:** In `HierarchicalDatasetExporter.hpp`, append `std::string* outError = nullptr` as the last parameter of `Write` and document it exactly like `Read`: on refusal one actionable sentence; on success the string is cleared; `nullptr` keeps current behavior (`out-error-channel`).
- **Stage 1, Item 2:** Decide and document the clear-on-success semantic to mirror `Read` (clear at entry vs at successful return) and apply the same one in both functions' comments so the two contracts read identically.

### Stage 2: Refusal-Path Messages
- **Stage 2, Item 1:** Message for refusal (1): name the view and node index, the expected 153 and the found `costVector.size()`; refusal (2): name the unlabelled node that illegally carries a vector (`out-error-channel`).
- **Stage 2, Item 2:** Message for refusal (3): report the total node count overflowing the `uint32` record index space; refusal (4): report the exact `path` that could not be opened for writing and restate that no partial file was written (`out-error-channel`).
- **Stage 2, Item 3:** Keep Phase-1 ordering untouched — every message must be produced before the output stream is opened (header contract).

### Stage 3: Refusal-Path Tests
- **Stage 3, Item 1:** Extend `TestWriteValidation`: pass `&err` to both existing bad-cost-vector cases and assert non-empty text containing the expected keyword (e.g. "cost vector" / "153"); add a success case asserting `err` is empty after a good `Write` (`refusal-path-tests`).
- **Stage 3, Item 2:** Add an unopenable-path case — write into a non-existent subdirectory — and assert the message contains that path (`refusal-path-tests`).
- **Stage 3, Item 3:** Overflow refusal (3) is not constructible without >4.29 billion node records; cover it with a source comment + inspection note in the test instead of a synthetic 4-billion-node fixture (scoped assumption, recorded here).
- **Stage 3, Item 4:** Run the full exporter suite; keep the existing no-partial-file checks green.

## 5. Definite Acceptance Criteria
1. Every `Write` refusal returns `false` AND fills `outError` with one actionable sentence; a successful write leaves it empty — `out-error-channel` closed for all four paths.
2. `tests/spatial/test_hierarchical_dataset_exporter.cpp` asserts message text (keyword-level, `tryRead` style) for every practically constructible refusal: wrong-size vector, vector-on-unlabelled-node, unopenable path — `refusal-path-tests` closed.
3. The validate-fully-before-open guarantee is unchanged: refused writes still create no file (existing assertions stay green).
4. CTest `hierarchical_dataset_exporter` fully green with check count >= the 665 baseline.
5. Existing `Write(path, views, ct, ci)` call sites compile without edits (defaulted parameter), and `Read`'s contract is untouched.
