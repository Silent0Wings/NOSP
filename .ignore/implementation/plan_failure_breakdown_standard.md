# Plan: a failure-breakdown and optimal-form standard for timed ideas

**Plan Status:** helper built 2026-11-19; required for new ideas; no existing idea changed. Was PROPOSED 2026-11-15 (owner request after the failure audit `.ignore/audit/audit_2026-11-15_050502.md`). Nothing built. Backlog: `failure-breakdown-standard` and its sub-entries in `.ignore/todo/todo.md`. The shared code it touches (`playground/_shared/`, `include/nosp/benchmark/`, `tools/bench/`) is edited only with the owner's OK.

## 1. Problem

Two patterns from the audit of ideas 99-122:

1. **Losses that say nothing about the idea.** Several ideas could not win by construction: a vertex-bound draw where order cannot matter (104), a constant arm that is the cost floor (108), an order family that triples state runs (112), labels that stop at the root (102), a degenerate upstream network that blocks every child (100 seed 1337 -> 103, 121, 122). Others lost to a suboptimal implementation (99: whole-mesh rebuild per miss; 122: ranges rebuilt per frame and a mutex hand-over in the timed decision; 108: 64 framebuffer binds per pass).
2. **No breakdown.** Most tools time one total. After a FAIL nobody can say whether search, inference, CPU-GPU wait, traversal or the draw made the idea lose, so each failure needs a separate audit.

## 2. The standard (four parts)

### 2.1 Per-phase timing contract (`phases.csv`)

Every timed tool writes one row per mesh, seed, arm and event class (`hit`, `miss`, `all`):

`mesh, seed, arm, event, n_events, lookup_ns, traverse_ns, features_ns, infer_ns, decide_ns, upload_ns, sync_ns, gpu_draw_ns, gpu_compute_ns, cpu_total_ns, gpu_total_ns, n_infer_calls, n_draw_calls, bytes_uploaded, alloc_count`

- `lookup` cache or table search; `traverse` tree walk; `decide` mask and index or range build; `sync` any CPU wait on the GPU (`glFinish`, query readback).
- A phase the tool does not have is 0 and named in a `phases_na` header line.
- Timed in a **separate profile pass after the gated rounds**, same inputs, so the gate's loop and timers are untouched (CPU phases by monotonic stamps, GPU phases by timer queries).
- Consistency: the phase sum must be within 5 % of `cpu_total_ns` of the gated pass, else the breakdown is marked INVALID. Reported only, never a gate criterion.
- **The baseline is accounted the same way as the idea** (122 timed the idea's decision but not the baseline's back-face cull and upload).

### 2.2 Optimal-form review (before a full run)

A checklist in each plan, every line answered with path:line:

1. One inference per decision, not per item.
2. Inference in C++ with a reused session and preallocated tensors; cost per call stated and compared with the time it can save.
3. No allocation in the timed loop.
4. Persistent GPU buffers; a decision uploads a draw list or a delta, never a rebuilt mesh.
5. No blocking sync inside the timed frame.
6. Draws merged (multi-draw or indirect); the draw-call and range count stated.
7. Lookup and traversal complexity stated.
8. Break-even computed first: what each phase must cost for the idea to pass.
9. Guards run before any timed stage, and collect every reason before stopping.
10. A **no-network arm** of the same pipeline (separates pipeline cost from model cost).
11. An **oracle / headroom arm** (the best possible decision): if it cannot beat the baseline, the test is redesigned, not run.

### 2.3 Failure-breakdown section in every FAIL / BLOCKED summary

- The numerator split by phase in % and ns, with the worked formula.
- The dominant phase in one sentence.
- Class: idea / model degenerate / implementation overhead / measurement / gate rule.
- Break-even: what the dominant phase must cost to pass.
- Oracle headroom: would a perfect decision pass?
- Was the idea tested in the form it claims?
- Successor recommendation, or close the line.

### 2.4 Test-design rules

- Parent ideas whose networks are reused run the network-must-decide guard on themselves and publish a per-mesh-and-seed usable list; children follow an owner rule for flagged networks (owner decision; never a silent exclusion).
- Guard margins are checked against the pre-run measurement (109's limit 0.90 sat 1 point above its 0.89 pre-run maximum).
- A "no measurable difference" outcome when the CI spans 1 inside the A/A half-width (104: 1.0001 with CI lower 0.9998).
- A timed span is long enough for the clock (105's A/A failed on 1-2 µs spans): at least about 1 ms per span, or batched.

## 3. Where it would live (not edited without the owner)

- `playground/_shared/phase_timing.py`: the schema, reader, 5 % check and the Markdown section builder; called beside `write_verdict` (`playground/_shared/flow_common.py`).
- A check beside `check_verdict_is_legitimate` (`playground/_shared/integrity.py`) that a FAIL/BLOCKED verdict carries the breakdown section.
- A header-only phase-stamp helper under `include/nosp/benchmark/` with a no-allocation test (matches `.agents/AGENTS.md`'s segregated profiling phases).
- `tools/bench/run_measured.py` attaches `phases.csv` to the hardware record.
- New ideas adopt it inside their own folder first (no shared edit needed): idea 125 already writes per-phase miss columns.

## 4. Order

1. Owner decides the shared-code edits (2.1 and 2.3 helpers) and the usable-network rule (2.4).
2. New and redesigned ideas (the variants in the audit) adopt 2.1-2.3 in their own folders.
3. Backfill: the audit's per-idea successors (102b, 104b-d, 105b, 108b, 111b-c, 112b-c, 121b, 122b-c, 100b) each start with the oracle arm and the breakdown.

## 5. Execution log

2026-11-15: proposed from the eight-auditor failure audit; nothing built.

2026-11-19: helper built (wave task `failure_breakdown_standard`): `tools/runq/breakdown.py` (schema 1: `write_breakdown`, `read_breakdown`, `validate`, `render_markdown`, `--check` / `--show`); `tools/runq/failure_audit.py` prints the breakdown table first, or one line when the file is missing; tests `tools/runq/tests/test_breakdown_standard.py` (13). Real-folder check: reports of idea 124 (FAIL) and 100 (PASS) differ from before only by the one new line; their JSON is unchanged. No flow was run. Not yet built: the 2.1 phase timing and the 2.3 FAIL section (they touch shared code, owner's OK needed). Each new idea's flow writes its breakdown with `write_breakdown` (two lines: put `tools/runq` on the path, then call it).
