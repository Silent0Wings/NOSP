# Plan: time idea 75 again with a clean A/A control (idea 80)

**Plan Status:** DONE 2026-11-09: full run PASS 4/4 with a clean A/A control; see the execution log.

**Source:** the owner's decision of 2026-11-09, round 18 (MCQ after idea 77's result). Backlog: `retime-root-bvh-clean`. Folder: `playground/80_root_bvh_retime/`.

## 1. Why

Idea 77 passed 4/4, but its A/A control read 0.989-0.994 instead of 1, and that bias is larger than dragon_res3's margin (0.4-0.6 %). Its gate limited only the A/A half-width. In idea 77 `sah_b` was usually traced right after the same tree object, and on views with a rejected plane `pick` followed the same `plain` tree and was also faster. The likely cause is a warm cache or a trained branch predictor. A tree copy alone would not remove a predictor effect, because a copy repeats the same branches, so the order must change as well.

This idea does not replace idea 77's verdict, which stands. It decides whether idea 75's gain survives a control that is unbiased, and graduation is decided after it (round 18).

## 2. Gate (declared before any code or run)

for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index, with every arm traced from its own copy of its tree and two arms of one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `mesh`, 4 units, `model_scored=False`. Row criteria: `ratio_vs_sah < 1`, `ci_upper_vs_sah < 1`, `ratio_vs_plain < 1`, `ci_upper_vs_plain < 1`. The A/A check runs before the gate and raises `Incomplete`.

The 0.25 % ratio limit was chosen by the owner (MCQ, 2026-11-09). Idea 77's bias of 0.6-1.1 % would have failed it.

## 3. Recipe (fixed before any run)

Everything is idea 77's recipe (`plan_root_bvh_timing.md` section 3): the same 216 cap views per mesh, 64 x 64 rays, jitter 0, the same picks recomputed from idea 75's `joined.npz` and checked against its `scores.json`, 20 warm-up and 50 timed rounds, the median of the 50 passes, the same counted parity checks, and the same bootstrap (idea 56's `split_bootstrap_draws` and `ratio_ci`, 10000 resamples, seed 20261109, level 0.95). The differences are:

| Item | Idea 77 | Idea 80 |
|---|---|---|
| Tree objects | Two arms naming one tree share one object and scratch | Every arm traces a fresh deep copy with its own scratch, made per view in a shuffled order, so no arm keeps the builder's allocation. `sah` and `sah_b` are two copies of one tree, and a rejected `pick` is a copy of `plain` |
| Arm order | Rotation, so `sah_b` usually followed `sah` | A shuffle per round from one `std::mt19937` stream, seed 20261110, redrawn until no two arms of one tree are adjacent. The check spans round boundaries, warm-up rounds included. Orders are drawn before each round, outside every timed pass. The tool counts any pass that followed the same tree, from the arms' source trees and independently of the rule, and writes `adjacent_same_tree` to the header. The flow requires 0 |
| A/A check | Half-width at most 0.5 % | Half-width at most 0.5 % and ratio within 0.25 % of 1 |

## 4. Reported, not gated

Everything idea 77 reports, and the A/A ratio per mesh as a metric.

## 5. Tool

`cpp/`, standalone CMake, into `build-variants/x80`: idea 77's tool copied (C++ cannot be called) with the two changes of section 3 and a required `--order-seed` argument. The self-check also tests the order rule (never adjacent, including across rounds) and that a copy is a distinct object with the same closest hits. Python imports idea 77's `timing_core.py` by pinned path; idea-local rules are in `scripts/retime_core.py`. Never added to the root `CMakeLists.txt`; never writes to `build/bin`.

Quick mode: bunny only, repeats 5, never a verdict.

## 6. Limits

Traversal only, single thread, one laptop, as idea 77. Copies and the order rule remove the same-tree effect; they do not remove every order effect between different trees. The A/A ratio can only detect a bias between two copies of one tree. On a view with a rejected plane only the alternating patterns are legal, so the first draw fixes which pair goes first for that view, and only the order inside each pair is shuffled. `sah` and `sah_b` are always within a few passes of each other, so a branch predictor may still help the later one, while a non-rejected `pick` has no twin. That would push pick / SAH up: it risks a false FAIL, not a false PASS, and it is not measured.

## 7. Execution log

Built 2026-11-09: the tool compiles with no warnings into `build-variants/x80`, its `--self-check` passes, and the 31 tests in `tests/test_retime.py` pass. Static integrity is OK. An independent read-only audit found no blockers, 2 major and 4 minor issues, all fixed the same day: every arm now traces a fresh copy, the tool checks the running loop itself (`adjacent_same_tree`, distinct tree objects), the A/A figures are saved before a BLOCKED, and the pins are checked again when scoring. Its one suspicion, a remaining branch-predictor effect, is recorded in section 6. Not yet in `doc/ideas/catalog.json`: another session has uncommitted edits to it for idea 79.

DONE 2026-11-09: quick run, bunny, wiring proven, INCOMPLETE on the A/A half-width (0.534 %, 5 rounds), A/A ratio 0.9985. Full run: PASS 4/4 (full run 2026-11-09, local time 22:33-22:37, 0.49 of 16 cores busy just before it). Time of the pick / default SAH: bunny 0.982, dragon_res4 0.978, dragon_res3 0.983, crytek_sponza 0.816. Time of the pick / plain bvh-index: 0.983, 0.987, 0.995, 0.966. Every CI upper is below 1. The A/A control is clean: ratio 1.0002, 1.0000, 0.9992, 1.0001 (limit 0.25 % from 1), half-width 0.07-0.12 % (limit 0.5 %), and no pass followed the same tree.

Compared with idea 77, the control moved from 0.989-0.994 to 0.999-1.000, which supports the explanation that the arm following the same tree ran faster. The owner reported that another session started during this run and was stopped; the timer's seconds per mesh are close to idea 77's and the control shows no effect. One thing is unexplained and is not gated: on views with a rejected plane, `pick` is another copy of `plain`, and pick / plain there reads 0.996 on the bunny (12 views), 0.9996 on dragon_res3 (12) and 0.992 on crytek_sponza (81). Leaving those views out, all four stay below 1 (pick / SAH 0.809-0.983, pick / plain 0.963-0.995; point estimates from `timing.csv`, no CI). A joined tree pays back its build against the default SAH after 1.1-12 million rays.
