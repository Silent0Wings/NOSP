# Implementation Plan: Wrong-Dataset-Version Must Fail, Not Skip

**Feature Name:** `dataset-version-mismatch-skips-instead-of-failing`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tools/training/tests/test_dataset_regeneration.py` (header-peek branch, comment, docstring)
**Architectural References:**
- Backlog entry: `dataset-version-mismatch-skips-instead-of-failing` in `.ignore/todo/todo.md` (line 1649)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The schema-v2 artifact test treats a WRONG-VERSION file as a skip. In `tools/training/tests/test_dataset_regeneration.py`, the header peek (lines 97-107) `pytest.skip`s when `m1_dataset_5000.nospds` is present with `version != 2`. That was correct while `regenerate-dataset-schema-v2` was OPEN — a v1 file was the expected state — but that entry is now closed and v2 is canonical, so a present-but-v1 (or stale) artifact means **regression** and would today skip GREEN, hiding exactly the "nothing can train" condition the regeneration entry existed to fix.

### 1.2 Scope
- Change the wrong-version branch from `pytest.skip` to `pytest.fail`.
- Keep the skip ONLY for an absent artifact (the gitignored-CI case); bad magic already fails and must keep failing.
- Update the now-stale comment and any wording that still cites the closed entry as an open state.

### 1.3 Non-Goals
- No changes to the artifact itself, to `nosp_schema`, or to the reader.
- No change to the absent-artifact skip semantics or to the bad-magic failure.
- No change to the other tests in the file that assert `header.version == 2` after a successful load.

## 2. Architectural Principles & Golden Rules
- **Skip means "cannot evaluate", fail means "is wrong":** an absent gitignored file cannot be evaluated; a present file with the wrong version is wrong.
- **Assertions must reflect the closed world:** a Done-when from a closed entry (`regenerate-dataset-schema-v2`) must not linger as a live tolerance.
- **Comments travel with behavior:** any comment justifying the old skip is updated in the same change.
- **English only; reference hygiene.**

## 3. Already-Implemented / Baseline State
- `tools/training/tests/test_dataset_regeneration.py` line 83-84: absent artifact -> `pytest.skip("dataset artefact not present: ...")` — correct, keep.
- Lines 97-100: header peek unpacks `<8sH` (magic, version); bad magic -> `pytest.fail` — already correct, keep.
- Lines 101-107: `if _version != 2: pytest.skip("artefact ... is still schema v{_version}; regeneration is tracked by backlog entry \`regenerate-dataset-schema-v2\`...")` — **the defect**; the cited entry is closed and v2 is canonical.
- Lines 86-92: the comment block justifying the skip ("That state is the backlog entry `regenerate-dataset-schema-v2` being open -- ... so it SKIPS") is now stale prose that must be rewritten with the behavior.
- Lines 74-82: the test docstring promises "Skips (never fails) when the artefact is absent" — accurate for absence, and stays.
- Downstream asserts (line 113 `header.version == 2`, line 179) are unreachable for a wrong-version file only because the reader rejects v1 first — the peek is the sole gate deciding skip vs fail today.

## 4. Staged Implementation Breakdown

### Stage 1: Reproduce Both Branches
- **Stage 1, Item 1:** Absent case: with the artifact moved aside, run `tools\training\.venv\Scripts\python.exe -m pytest tools/training/tests/test_dataset_regeneration.py` and confirm the test SKIPS (must remain green-skip).
- **Stage 1, Item 2:** Wrong-version case: write a v1 header (magic + `version = 1`, 10-byte prefix per the `<8sH` peek) into the artifact path, run the same command, and capture the current WRONG behavior: the test SKIPs today (this is the defect being fixed).
- **Stage 1, Item 3:** Restore the real artifact afterwards and confirm the file's full test body passes against the canonical v2 artifact.

### Stage 2: Tighten the Branch
- **Stage 2, Item 1:** `tighten-to-failure`: replace the `pytest.skip(...)` at lines 101-107 with `pytest.fail(...)` whose message states that v2 is canonical (closes: artifact present with version N is a regression, cite `regenerate-dataset-schema-v2` as CLOSED), so a wrong-version file is red with an actionable message.
- **Stage 2, Item 2:** Rewrite the stale comment (lines 86-92) to describe the new three-way contract: absent -> skip (gitignored CI), present + bad magic -> fail, present + wrong version -> fail; remove the "entry being open" rationale.
- **Stage 2, Item 3:** Review the docstring (lines 74-82) so it states the absent-skip promise without implying wrong-version tolerance.

### Stage 3: Verification
- **Stage 3, Item 1:** Wrong-version proof: write a v1 header into the artifact path -> pytest FAILS (nonzero exit) with the new message — the entry's Done-when first clause.
- **Stage 3, Item 2:** Absent proof: delete (move aside) the file -> pytest SKIPS and exits green — Done-when second clause.
- **Stage 3, Item 3:** Canonical proof: restore the real v2 artifact -> the whole file passes; then run the full suite and confirm the baseline (121 passed, 3 skipped) is unchanged.

## 5. Definite Acceptance Criteria
1. Writing a v1 header into the artifact path makes pytest fail, while deleting the file still skips — the entry's Done-when, demonstrated verbatim in Stage 3.
2. The `tighten-to-failure` sub-task is complete: no `pytest.skip` remains on any present-but-wrong-version path; the only skip left is the absent-artifact one at line 83-84.
3. The stale "regenerate-dataset-schema-v2 is open" justification is gone from both the comment and the skip/fail message.
4. The canonical v2 artifact still passes the full test, and the full-suite baseline is unchanged.
