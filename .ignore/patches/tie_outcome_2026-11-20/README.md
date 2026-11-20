# Patch: "no measurable difference" outcome (shared code, prepared, NOT applied)

Status: prepared for the owner. Nothing under `playground/`, `tools/`, `tests/`, `doc/`, the engine, todo or queue
was changed. This folder is the only thing written. The patch changes three existing shared files.

## Read this first: the integrity effect

`shared_sha256` covers every top-level `playground/_shared/*.py` (`pipeline.py:246`, hash function at `pipeline.py:111-118`).
The patch edits three of them: `gate_spec.py`, `flow_common.py`, `integrity.py`. So `shared_sha256` changes for
every idea. The integrity check compares it for each full verdict (`integrity.py:342`, "the verdict came from older
code").

Measured by reading the hash code and recomputing it in a scratch script (read only; `integrity.py` was not run):

- Today's `shared_sha256` is `cc4dd83c21917a37`. The patch makes it `245d42ddda30419d`.
- 155 full verdicts carry provenance. **36 of them** have a `shared_sha256` equal to today's value, so 36 are
  "clean" today by that check. After the patch, those 36 would be marked BROKEN. Their verdict files do not change.
  The other 119 already differ from today's hash, so they are not changed by this patch.
- The 36: 109, 115, 121, 122, 124, 125, 127, 129, 130, 132, 139, 140, 141, 142, 144, 145, 146, 147, 148, 149, 155,
  156, 157, 159, 160, 162, 163, 164, 165, 166, 167, 168, 169, 171, 173, 174. Four are winners (125, 145, 146, 160).
  They are frozen, so they cannot be re-run to fix the mark.
- The docs builder then says these verdicts "do not count" (`tools/docs/build_ideas_docs.py:188-189, 229`).
- Resume: `code_hashes` also has `shared_scoped_sha256` (`pipeline.py:400-402`). `gate_spec` and `flow_common` are
  imported by every pipeline flow (`pipeline.py:61`, `stages.py:31-33`, `family_root.py:31-33`), so their scoped
  hash changes too. The next run of any pipeline flow would re-run its stages instead of resuming them.

**Can this be avoided?** No, not for a new verdict word. `flow_common.write_verdict` rejects any word not in
`VERDICT_EXIT` (`flow_common.py:61`), and that is a top-level shared file. Moving the rule into a sub-folder of
`_shared/` (not hashed, because the hash glob is not recursive) still needs the one-line change in `flow_common.py`.
Putting the rule in `tools/` does not help either, because the word still has to pass through `write_verdict`.
Adding the word by an import-time patch of the dictionary would hide the change from the integrity check. I did not
do that.

Undo restores the old hash, so the 36 marks return to valid (`git apply -R`, see below).

If both this patch and `guard_report_2026-11-19` are applied, the same 36 flip once, not twice.

## What the patch does, in plain words

- A gate spec can opt in with `tie_outcome=True` and a `tie_metric` (the ratio's name, for example `"ratio"`). The
  flow then reads `<tie_metric>_lo` and `<tie_metric>_hi` from each row. The default is off.
- The flow passes the A/A control's half-width to `evaluate(..., control_half_width=h)`. The flow must measure `h`
  itself, in the same run. No shared helper for it exists today (grep of `_shared/` found none). Opt-out ignores `h`.
- Each unit is one of three classes:
  - PASS: its criteria hold (the same test as today).
  - TIE: its range spans 1 AND its distance from 1 is inside the band: `lo <= 1 <= hi  and  |ratio - 1| <= h`.
  - FAIL: anything else. The inclusive edge counts as a tie. A missing, NaN or boolean number is never a tie.
- The overall verdict, in this order:
  1. The quantifier decides on PASS units only, exactly as today. If it gives PASS, the verdict is PASS.
  2. Otherwise, if every unit is TIE, the verdict is `NO_DIFFERENCE`.
  3. Otherwise, the verdict is FAIL. Only FAIL units are listed as failing, never TIE units.
  4. Too few rows, or a required unit not measured, is never a tie. It stays FAIL, as today.
- So: any FAIL outside the band gives FAIL. Any pass with no fail follows the quantifier (with "any", one pass is
  enough). See option B below for "every" with a pass and a tie.
- Exit code: `NO_DIFFERENCE` returns **7** (`EXIT_NO_DIFFERENCE`, `flow_common.py`). The run's `verdict.json` says
  `"verdict": "NO_DIFFERENCE"` with `"exit_code": 7`.
- With the option off, the spec's `to_dict()` is the same as before (the two new keys are removed), and `evaluate`
  runs the same original code (`_evaluate_plain`).

## Where a verdict word is read today (file:line, original repo)

The word is decided and written in these places. Each needs to know `NO_DIFFERENCE`:

| Place | What it does with the word | Change in this patch? |
|---|---|---|
| `_shared/gate_spec.py:69` (`GateResult.verdict`) | the only type that carries PASS/FAIL out of a gate | yes (Literal) |
| `_shared/gate_spec.py:104` (`evaluate`) | decides the word | yes (opt-in branch) |
| `_shared/flow_common.py:45-47` (`VERDICT_EXIT`) | word to exit code | yes (7) |
| `_shared/flow_common.py:50, 61` (`write_verdict`) | rejects any word not in the map | none (uses the map) |
| `_shared/pipeline.py:327-335` (`decide`, `decide_gate`) | passes the word through | none |
| `_shared/pipeline.py:516-529` (`_verdict`) | GateFailed to FAIL, Incomplete to INCOMPLETE, decision to word | none |
| `_shared/integrity.py:83` (`DECIDED`) | which words get the legitimacy and not-trivial checks | yes (added) |
| `_shared/integrity.py:207-237` (exit codes 0,1,3,4 propagation) | launcher check | none, it does not need 7 |
| `_shared/integrity.py:331, 393, 475` | uses `DECIDED` | none |
| `_shared/failure_breakdown.py:36` (`NEEDS_SECTION` = FAIL, BLOCKED) | section required | none: NO_DIFFERENCE needs no breakdown |
| `_shared/family_root.py:480` | `== "PASS"` only | none |
| `tools/runq/lanes.py:93` (`OK_QUICK_EXITS` = 0,3,4) | a quick run whose exit is not in this list BLOCKS the idea (`lanes.py:868-871`) | **needed before any quick run of an opt-in flow**: add 7 |
| `tools/runq/lanes.py:1151-1165` (graduate check) | reads the verdict word, graduates only PASS | none: NO_DIFFERENCE never graduates |
| `tools/runq/graduate_if_clean.py:79-84` | `word == "PASS"` | none |
| `tools/docs/graduate_idea.py:87` | only PASS | none |
| `tools/runq/failure_audit.py:195-199` (`needs` list) | FAIL, INCOMPLETE, BLOCKED, ERROR, UNKNOWN | none: no audit pause, unless flags |
| `tools/runq/record_verdict.py:208, 306, 581` | label and note; PASS/FAIL special-cased | optional: shows label and detail |
| `tools/docs/build_ideas_docs.py:95-101, 216` | status text and order list | **needed for the docs**: show "no measurable difference" |
| `tools/docs/build_idea_lineage.py:40, 78-82, 167, 235` | status, styles, colours | **needed**: style and colour (grey or white, not a failure) |
| `tools/bench/run_measured.py:15, 22, 25` and `playground/run_measured.bat:14, 29-33` | wrapper's own exits 4 (preflight), 6 (load), 3 (launch) | none, but this is why 4 was not reused |
| `playground/PLAYGROUND_RULES.md` section 2 (table) | documents 0,4,3,1,2 | **needed**: add row 7 (owner's document) |

These tool changes are NOT in the patch. They are a second, small step, to make before the first opt-in flow runs.

## Choice of the exit code: 7

- Reusing **4** (FAIL) is wrong. Rule section 2 says 4 means FAIL, `lanes.py:93` treats 4 as an OK quick exit, and
  `run_measured.py:15` already uses 4 for its own preflight failure. A tie would be hard to tell apart from both.
- Exit **0** is forbidden: "Exit 0 means PASS only" (rule section 2).
- Exit **7** is free: no `tools/` or `_shared/` exit uses it (grep). `run_measured` uses 3, 4, 6; `headroom audit`
  uses 5 and maps it to FAIL inside the stage. The launcher must return the flow's code (`integrity.py:188-190`).

## Owner's questions (multiple choice; recommended option first)

**A. When to apply** (this decides the 36 BROKEN marks):
1. Hold it, and apply it together with `guard_report_2026-11-19` so the 36 flip once. (recommended)
2. Apply it now and accept that 36 recorded full verdicts show BROKEN until undone or re-verified.
3. Drop the third outcome and keep PASS and FAIL only.

**B. "every" with one pass and one tie** (the owner's words: "any pass and none fail, as the quantifier says"):
1. FAIL, because "every" needs every unit to pass and a tie is not a pass. (recommended, the literal rule)
2. NO_DIFFERENCE, because nothing failed outside the band.

**C. Source of the band:** the A/A control's own 95 % half-width, measured in the same run (recommended), or a fixed
number written in the spec.

## Files in this folder

- `README.md`: this file.
- `tie_outcome.patch`: unified diff of the three changed files, with repo paths (`git apply --check` passes; 132 lines).
- `files/playground/_shared/gate_spec.py`, `flow_common.py`, `integrity.py`: the full new versions.
- `tests/test_tie_outcome.py`: 30 test cases (23 test functions; 4 cases from one parametrised test, 5 from another).
  Made-up numbers only. They load the patched files from `files/` and the untouched original from
  `tests/baseline/gate_spec_before.py`.
- `tests/baseline/gate_spec_before.py`: the original `gate_spec.py` (for the byte-for-byte opt-out check).

Tests covered: clear pass; clear fail; tie inside the band (the idea 104 shape: 1.0001, range 0.9998 to 1.0004);
range spans 1 but outside the band is FAIL; the band edge is inclusive, zero band works; missing, NaN and boolean
numbers are not ties; all-tie is NO_DIFFERENCE; one fail outside the band makes FAIL; "any" with a pass; "any" with
only ties; "every" with a pass and a tie is FAIL (option B); too few rows never tie; required-unit rules; the band must
be a valid number; `tie_metric` is required; `to_dict` shows the keys only when on; opt-out matches the original
byte for byte on five real-shaped specs, with and without a passed half-width; exit codes; `DECIDED` includes the word.

Mutation check (done in scratch): making the band strict (`<`) fails 1 test; "any tie" instead of "all tie" fails 3.

## How to apply (after the owner agrees; from the repo root)

    git apply --check .ignore/patches/tie_outcome_2026-11-20/tie_outcome.patch
    git apply .ignore/patches/tie_outcome_2026-11-20/tie_outcome.patch
    python -m pytest .ignore/patches/tie_outcome_2026-11-20/tests -q -p no:cacheprovider

Then the tool-side step (not in the patch): add 7 to `OK_QUICK_EXITS` in `tools/runq/lanes.py:93`, the docs labels,
and the rules table row.

## How to undo

    git apply -R .ignore/patches/tie_outcome_2026-11-20/tie_outcome.patch

This restores the original hash, so the 36 marks return to valid. Nothing else needs undoing.

## What I could not verify

- `integrity.py` itself was not run. The 36 figure comes from recomputing the hash with the same algorithm
  (`pipeline.py:111-118`) in a scratch script, which reproduced the current value `cc4dd83c21917a37` that the
  guard-report README recorded.
- The writer path (`write_verdict` to `verdict.json`) was not run end to end. The tests check the word-to-exit map
  and the `DECIDED` list (the latter by reading the file's syntax tree).
- No flow was run and no flow uses the new option yet. The opt-out check covers `gate_spec` only, on five specs
  with the same shape as `stages.m2_gate_spec` and `family_root.gate_spec`, not on the real idea files.
- The repo lint (`tests/lint`) was not run on the changed files.
- The tests were run in a scratch copy of this folder (30 passed) and then from this folder (see the report).
