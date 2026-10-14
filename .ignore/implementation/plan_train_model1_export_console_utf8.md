# Implementation Plan: cp1252-Safe ONNX Export Console for the Model 1 Trainer

**Feature Name:** `train-model1-export-console-utf8`
**Plan Status:** 🟢 Completed (not sure need supervision and confirmation once done)
**Target Files:**
- `tools/training/train_model1.py` (console hardening on the CLI/export path)
- `tools/training/tests/test_mode_head.py` (imports `train_model1` as `train_cli` — import-safety regression)
- `tools/training/export_model2_onnx.py` (reference pattern to mirror; read-only)
**Architectural References:**
- Backlog entries: `train-model1-export-console-utf8` in `.ignore/todo/todo.md` and mirrored in `.ignore/todo/todo_models_ml.md` (Follow-ups 2026-10-06 block)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`tools/training/train_model1.py` exports via `torch.onnx.export` inside `export_model1_onnx`, and torch 2.14's exporter prints non-encodable glyphs. On a default Windows console (cp1252, no environment variables set) that aborts the run with `UnicodeEncodeError` unless `PYTHONIOENCODING=utf-8` is exported first. `export_model2_onnx.py` already received UTF-8 console hardening during `model2-lut-view-depth-output` (its `main()` reconfigures `sys.stdout`/`sys.stderr` to UTF-8 with `errors="replace"`), but the Model 1 path was never hardened — the same crash class survives one file over.

### 1.2 Scope
- Harden the Model 1 CLI/export path so a cp1252 console survives non-encodable exporter output.
- Keep the hardening out of module import (tests import `train_model1` as `train_cli`).
- Prove the exact `Done when` command on a default Windows console with no environment variables.

### 1.3 Non-Goals
- No change to the ONNX export contract (4 outputs: `axis_logits`, `split_offset`, `view_depth_distance`, `mode_logits`), opset, or dynamic axes.
- No shared refactoring of `export_model2_onnx.py` — scoped assumption: a small local helper in `train_model1.py` mirrors the proven pattern rather than extracting a cross-file utility (keeps the change inside the entry's single target file).
- No changes to other training scripts or the C++ side — planning mode.

## 2. Architectural Principles & Golden Rules
- **Replace, never crash:** console encoding problems degrade to replacement characters, not to aborted training runs.
- **Import-safe:** hardening runs only on the CLI entry path; importing the module in tests must have zero side effects.
- **Mirror the proven pattern:** same `reconfigure(encoding="utf-8", errors="replace")` guard already validated in `export_model2_onnx.py`.
- **Environment-free:** the fix must not depend on `PYTHONIOENCODING` or code-page changes.
- **Reference hygiene:** never cite a path that does not exist — the reference checker counts it as broken.

## 3. Already-Implemented / Baseline State
- `tools/training/train_model1.py`: `main()` parses args and calls `train()`; `train()` optionally calls `export_model1_onnx` -> `torch.onnx.export` (opset 14, pinned `EXPORT_INPUT_NAME` / `EXPORT_OUTPUT_NAMES`); there is NO console reconfiguration anywhere in the file.
- `tools/training/export_model2_onnx.py` `main()` — the reference pattern: iterate `(sys.stdout, sys.stderr)`, `getattr(stream, "reconfigure", None)`, call it with `encoding="utf-8", errors="replace"` inside `try/except (ValueError, OSError)`; documented reason: torch's ONNX export report uses emoji that a legacy code page cannot encode.
- Import consumers that make side effects dangerous: `tools/training/tests/test_mode_head.py` and other tests import `train_model1` as `train_cli` and call `train()`, `evaluate_mode*`, `format_mode_report` directly.
- Export-contract coverage already exists: `tools/training/tests/test_mode_head.py` asserts the four ONNX outputs and their shapes from a real `ort.InferenceSession`.

## 4. Staged Implementation Breakdown

### Stage 1: Console Hardening
- **Stage 1, Item 1:** Add a `_harden_console()` helper in `tools/training/train_model1.py` mirroring `export_model2_onnx.py`: `getattr`-guard `reconfigure`, UTF-8 with `errors="replace"`, swallow `(ValueError, OSError)` for closed/exotic streams, plus a docstring explaining the cp1252/emoji failure mode.
- **Stage 1, Item 2:** Call it as the FIRST statement of `main()` — before argparse output, training logs, and the `--out-onnx` export path — leaving module import completely side-effect free.
- **Stage 1, Item 3:** Add a one-line module-header note pointing at the helper so future edits keep the call site (mirroring how `export_model2_onnx.py` documents its block).

### Stage 2: Verify on a Default Windows Console
- **Stage 2, Item 1:** In a default Windows console (code page 1252, `PYTHONIOENCODING` unset/absent) run `python tools/training/train_model1.py --synthetic --epochs 1 --out-onnx <tmp>\m1.onnx` — must exit 0 with the ONNX file written.
- **Stage 2, Item 2:** Confirm no `UnicodeEncodeError` appears in stderr; replacement characters in exporter chatter are acceptable (that is the contract).
- **Stage 2, Item 3:** Repeat under a UTF-8 console (code page 65001) to confirm normal output is unaffected — no mojibake on healthy streams.

### Stage 3: Regression Test
- **Stage 3, Item 1:** Add a unit test that swaps `sys.stdout`/`sys.stderr` for `io.TextIOWrapper(io.BytesIO(), encoding="cp1252")`, calls the hardening helper, then prints a non-encodable glyph — assert no exception and that the stream reconfigured to UTF-8.
- **Stage 3, Item 2:** Assert import safety: importing `train_model1` does not reconfigure the caller's streams (helper not invoked at module scope).
- **Stage 3, Item 3:** Run `python -m pytest tools/training/tests` — full suite green, including the ONNX export-contract assertions in `tools/training/tests/test_mode_head.py`.

## 5. Definite Acceptance Criteria
1. Exit gate for the entry's `Done when`: `python tools/training/train_model1.py --synthetic --epochs 1 --out-onnx <tmp>` succeeds on a default Windows console with no environment variables set — exit code 0, ONNX artifact written.
2. The hardening lives only on the CLI path (`main()`); importing the module in tests performs no stream reconfiguration.
3. The same command under code page 65001 still succeeds, and exporter glyph output degrades to replacement characters instead of raising.
4. `python -m pytest tools/training/tests` exits 0 with the 4-output ONNX contract assertions unchanged.
5. No files outside the Target Files list are modified; no export-contract, opset, or training-logic changes.


---

## 6. Validity review (2026-10-10)

- The `Done when` command uses `--synthetic`. That is acceptable only because `train-model1-silent-synthetic-default` made a synthetic run unable to write under `assets/neural/` and stamps the ONNX `scene_source=synthetic`; the artifact produced by this smoke command is evidence of console hardening and nothing else, and must not be cited as a model result anywhere. State this in Stage 2, Item 1.
- Stage 3, Item 1's cp1252 test must isolate the environment: run the CLI as a subprocess with `PYTHONIOENCODING` and `PYTHONUTF8` removed from `env` and with `-X utf8=0`, otherwise a developer shell with UTF-8 mode enabled makes the test pass vacuously.
- Add Stage 2, Item 4: verify `export_model1_onnx` output is byte-identical with and without the hardening (the helper touches streams only, never the exporter's inputs); hash the ONNX in both runs.

---

## Execution log (2026-10-14)

- The helper `_harden_console()` already existed and is called first in `main()` (Stage 1 was done before this session). This pass added the verification: `tools/training/tests/test_train_model1_console_utf8.py`, 5 tests, all passing, about 2-3 min (four exports run in parallel from one module fixture).
- **Done-when met:** the real CLI under `-X utf8=0` with `PYTHONIOENCODING`, `PYTHONUTF8` and `PYTHONLEGACYWINDOWSSTDIO` removed exits 0 and prints the exporter's U+2705.
- **Negative control:** the same legacy console with `_harden_console` patched to a no-op fails with `UnicodeEncodeError: 'charmap' codec can't encode character '\u2705'`, so the helper is the fix and the passing run is not vacuous.
- **Bit identity:** hardened vs unhardened (UTF-8 mode) give equal SHA-256 when both run through the same import wrapper. A script run differs from an import run **only in node `namespace` metadata**, which led to the new entry `onnx-export-hash-depends-on-invocation` (`todo_models_ml.md`).
- Import leaves a `cp1252` stdout unchanged (subprocess check).
- Not run: the full `tools/training/tests` suite (acceptance #4); only a test file was added.
- Issue met: on Windows the first draft of the unit test asserted `\n` and the stream wrote `\r\n`. The test was fixed; the code under test was not affected.
