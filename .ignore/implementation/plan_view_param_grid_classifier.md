# Plan: idea 16's view-conditioned predictor as a 21-normal grid classifier (idea 130)

**Plan Status:** PLANNED 2026-11-15 from the verified architecture audit `.ignore/audit/audit_2026-11-15_060923.md` (claim B, PLAUSIBLE). Gate PROPOSED: idea 16's gate, unchanged; the owner confirms before any run. Folder: `playground/130_view_param_grid_classifier/`. Backlog: `view-param-grid-classifier`. Lineage: a variant of idea 16; it builds on idea 56 (a grid classifier that beat SAH by 0.2-0.5 %).

## 1. Idea

Idea 16 regresses one unit normal with a 1-cos² loss and snaps it to one of 21 icosphere normals (`tools/training/view_parameter_predictor.py:204,224,229-241`), with one shared offset head (:206). Only 62 % of snapped normals are right (`val_snapped_normal_acc` 0.6233), and the offset is wrong whenever the normal snaps to the wrong class. The target is a discrete choice, so a classifier fits it directly: a 21-way softmax over the normals, with a per-class offset head (or a 21 x 25 grid over normal and offset bins, as idea 56).

## 2. Gate (PROPOSED: idea 16's gate verbatim)

Idea 16's declared gate (its plan section 2), on the same 600 held-out views. Arms: `grid_classifier` (21-way + per-class offset), `grid_21x25` (joint bins), `regress_snap` (idea 16, reported), `exhaustive` (the per-view best of the 21 normals, the oracle, reported). Realistic upside: at most 1.1 % against SAH (exhaustive 0.9886).

## 3. Design

Reuse idea 16's dataset, features, cost evaluation and summary by path; the classifier and its training live in this idea's own scripts (no edit of `tools/training/`). Cost-aware cross-entropy over the 21 classes, weighted by each view's cost vector.

## 4. Cost

Minutes (counted cost, CPU).

## 5. Execution log

2026-11-15: planned; not coded.
