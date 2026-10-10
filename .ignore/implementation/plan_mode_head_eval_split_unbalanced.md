# Implementation Plan: Statistically Trustworthy Mode-Head Evaluation

**Feature Name:** `mode-head-eval-split-unbalanced`
**Plan Status:** 🟡 Planned
**Target Files:**
- `tools/training/train_model1.py` (stratified split helper, per-class metrics, report format)
- `tools/training/tests/test_mode_head.py` (unbalanced-fixture coverage for the new split)
**Architectural References:**
- Backlog entries: `mode-head-eval-split-unbalanced` in `.ignore/todo/todo.md` and mirrored in `.ignore/todo/todo_models_ml.md` (Follow-ups 2026-10-06 block)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The mode-head held-out evaluation uses a fixed "last 20%" contiguous split. On the real dataset that tail carries ZERO class-Y rows and 96.6% class X, so the reported 4-way accuracy (0.9180) sits BELOW the trivial all-X baseline (0.966) — the number is honest but statistically weak evidence (VIEW_DEPTH recall 81.8% = 9/11, Z recall 91.3% = 21/23). The report prints raw accuracy plus a 4x4 confusion matrix only: no per-class precision/recall, no macro-F1, and nothing that would have flagged the class-starved tail. The existing test cannot catch this because its fixture deliberately cycles all four classes through the tail.

### 1.2 Scope
- Replace (or augment) the contiguous holdout with a stratified split — or repeated k-fold — covering all four classes.
- Report per-class recall/precision and macro-F1 beside raw accuracy.
- Extend the test suite with an unbalanced fixture that reproduces the original failure mode.

### 1.3 Non-Goals
- No retraining changes, no mode-head architecture or loss changes, no threshold retuning (see the separate `view-depth-mode-label-skew` entry for label skew).
- The family-level axis-vs-view-aligned decision (99.6%) is out of scope.
- No scikit-learn dependency — scoped assumption: hand-rolled NumPy stratification to keep the pinned dependency set unchanged (see `python-training-environment`).

## 2. Architectural Principles & Golden Rules
- **Measure what you claim:** any printed accuracy must come with the class support that makes it meaningful.
- **Baseline honesty:** a metric below the trivial all-X baseline must be visibly detectable in the report.
- **Determinism:** splits and reports are reproducible from a fixed seed, matching the trainer's `seed` contract.
- **Pure helpers:** split and per-class metrics are pure functions testable without training.
- **Reference hygiene:** never cite a path that does not exist — the reference checker counts it as broken.

## 3. Already-Implemented / Baseline State
- `tools/training/train_model1.py`: `evaluate_mode_on_dataset` holds out the LAST `val_fraction` (default 0.2) contiguous records; `train()` splits with `train_size = int(0.8 * len(poses))`; `format_mode_report` prints raw accuracy + 4x4 confusion only; `evaluate_mode` derives accuracy from the confusion trace; `mode_confusion_matrix` validates class ranges.
- No per-class precision/recall or macro-F1 exists anywhere in `tools/training/`.
- `tools/training/tests/test_mode_head.py`: `_write_mode_dataset` builds labels with `np.arange(n) % 4` so the held-out tail contains all four classes by construction (assert `n_heldout == 80` for 400 records); existing assertions cover accuracy in [0,1], confusion sum == held-out count, accuracy > 0.5, and the report's "Confusion matrix" line.
- The trainer already prints a per-epoch `Mode Acc` on the validation split (`train()` in `train_model1.py`), also uncontested by per-class detail.

## 4. Staged Implementation Breakdown

### Stage 1: Stratified Split & Metric Primitives
- **Stage 1, Item 1:** Add a deterministic stratified-holdout helper in `tools/training/train_model1.py`: per-class index round-robin at `val_fraction`, covering every class present in the dataset; raise a clear warning (not a crash) for classes with fewer than 2 rows.
- **Stage 1, Item 2:** Add pure metric functions beside `mode_confusion_matrix`: per-class precision, recall, support, and macro-F1 computed from the 4x4 confusion matrix (unweighted mean of the four per-class F1 values, absent class counted with support 0 and reported as such).
- **Stage 1, Item 3:** Decide split strategy — stratified holdout (default) or repeated k-fold — and document the choice plus the small-class fallback in the helper's docstring (sub-task coverage for the entry's "stratified (or repeated k-fold)" clause).

### Stage 2: Wire Into the Held-Out Report
- **Stage 2, Item 1:** Switch `evaluate_mode_on_dataset` from the contiguous tail to the stratified helper (same `val_fraction=0.2` semantics); return the per-class metrics alongside accuracy and confusion.
- **Stage 2, Item 2:** Extend `format_mode_report` to print per-class precision/recall/support rows and macro-F1 beside raw accuracy, and to print the class distribution of the held-out split so a starved class is immediately visible.
- **Stage 2, Item 3:** Update the stale "LAST `val_fraction` of the records" docstrings in `evaluate_mode_on_dataset` and the `train()` mode-report comment to describe the stratified convention.

### Stage 3: Verification
- **Stage 3, Item 1:** In `tools/training/tests/test_mode_head.py`, add an UNBALANCED fixture whose naive last-20% tail would carry a zero-support class; assert the new held-out report covers all four classes (support > 0 each) and that the old contiguous slice would not have.
- **Stage 3, Item 2:** Keep the balanced-fixture test green — `n_heldout == 80` still holds under stratified holdout of 400 records; assert per-class precision/recall in [0,1] and macro-F1 in [0,1] beside the accuracy line in the printed report.
- **Stage 3, Item 3:** Run `python -m pytest tools/training/tests/test_mode_head.py`, then the full `python -m pytest tools/training/tests`; all green.

## 5. Definite Acceptance Criteria
1. The held-out report's split covers all four classes on both the balanced and the unbalanced fixture — zero classes with support 0 (`Done when`, clause 1).
2. Per-class recall AND precision plus macro-F1 are printed beside raw accuracy in `format_mode_report` output (`Done when`, clause 2).
3. A regression test reproduces the original defect: the contiguous tail slice has a zero-support class while the stratified split does not.
4. Held-out sample count matches the stratified expectation (`n_heldout == 80` for the 400-record balanced fixture at 0.2), and confusion-matrix sums still equal the held-out count.
5. `python -m pytest tools/training/tests` exits 0; no files outside `tools/training/train_model1.py` and `tools/training/tests/test_mode_head.py` are modified.


---

## 6. Validity review (2026-10-10)

1. **The quoted numbers are from the retired synthetic dataset.** On the canonical bunny files the picture is worse (measured 2026-10-10, `plan_view_depth_mode_label_skew.md` §1.1): whole-set class counts X/Y/Z/VIEW are 2238/2756/**1**/**5** (`bunny_dataset_5000`) and 2540/2899/535/**26** (`bunny_dataset_multidist`); the contiguous last-20 % tail carries Z = 1, VIEW = 0 on the first and VIEW = 18 on the second. Stratification cannot make a class with 1 or 5 rows evaluable. The report must print per-class **support** and mark any class with support < 10 as `n/a` (excluded from macro-F1 and from any gate) instead of reporting a recall from one or two rows.
2. **Leakage trap in Stage 2, Item 1.** `train()` trains on the FIRST 80 % of records (`train_model1.py:321`). If `evaluate_mode_on_dataset` draws a stratified 20 % from ALL records, most of its rows are training rows and the accuracy is inflated. The stratified split must be the split `train()` used: (a) `train()` builds its indices through the same seeded helper and persists them in the run dir (`split_indices.npz`); (b) `evaluate_mode_on_dataset` loads those indices (or receives them) and refuses to evaluate without them. "Same `val_fraction = 0.2` semantics" becomes "same indices".
3. **Trivial baseline must be printed:** majority-class accuracy of the held-out split (0.966 on the synthetic tail; about 0.56 on the bunny tails) beside the model's accuracy, so a below-baseline number is visible without arithmetic.
4. **Macro-F1 definition:** unweighted mean over classes with support > 0 only; absent classes are listed as `absent`, never counted as F1 = 0 (which biases macro-F1 toward 0.5 on a 2-class tail) nor as 1.
5. **Stage 3, Item 1's unbalanced fixture** must mirror the real skew (one class ≤ 5 rows, one class absent from the tail) so the `n/a` path is exercised; Stage 3 gains a leakage test: with persisted indices, `evaluate_mode_on_dataset` on a 1-epoch run evaluates exactly the rows of `train()`'s validation set (index-set equality).
