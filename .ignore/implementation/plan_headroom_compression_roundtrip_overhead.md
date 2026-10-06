# Implementation Plan: Headroom Compression Round-Trip Overhead

**Feature Name:** `headroom-compression-roundtrip-overhead`
**Plan Status:** 🟡 Planned
**Target Files:**
- `.ignore/todo/todo.md` (tracker entry — observation log and closure notes; harness findings are tracked here per "all findings recorded in tracker")
- DeepSeek Harness tooling (external to this repository — the threshold behaviour and its report live upstream; no NOSP production file is a fix target)
**Architectural References:**
- Backlog entry: `headroom-compression-roundtrip-overhead` in `.ignore/todo/todo.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
Headroom compresses tool output at ratios of roughly 0.98 to 1.00 — effectively no byte saving — yet the compressed form still requires a `headroom_retrieve()` round-trip, costing at least one turn per near-incompressible read. The overhead is pure loss: no storage is saved, but an extra round-trip is mandatory before the content can be used. This session itself exhibited the pattern (hints reporting ratios of 0.98-1.00 forcing retrieves of content that was already ~full size).

### 1.2 Scope
- Quantify the waste: collect the ratios of recent compressed tool results and show the saving is below any useful threshold while the round-trip cost is unconditional.
- File the threshold-review observation upstream alongside the existing lossy-CCR report so both CCR behaviours are triaged together.
- Record the observation and any upstream response on the tracker entry.

### 1.3 Non-Goals
- No NOSP code changes — this is harness tooling behaviour, tracked in the backlog only per "all findings recorded in tracker".
- No workaround bookkeeping beyond what the entry asks: unlike `headroom-ccr-compression-lossy` (wrong content), this entry is about compression that does not pay for itself.

## 2. Architectural Principles & Golden Rules
- **Distinct defect classes stay distinct:** wrong content is `headroom-ccr-compression-lossy`; pointless compression is this entry — do not merge the reports, file this one alongside.
- **Measure before filing:** the report carries observed ratios and the forced-retrieve count, not a vague complaint.
- **Findings recorded in tracker:** `.ignore/todo/todo.md` is the durable index; the upstream report is the deliverable.

## 3. Already-Implemented / Baseline State
- The entry itself records the symptom: ratios ~0.98-1.00 with a mandatory `headroom_retrieve()` round-trip costing a turn per retrieval.
- This session provides live samples: multiple tool results were compressed at ratios between 0.90 and 1.00 (several at 0.98-1.00), each requiring retrieve before use — evidence is available in-session for the report.
- Sibling entry `headroom-ccr-compression-lossy` owns the fabricated-content defect; its upstream report is the anchor this observation should be filed next to.
- The existing workaround pattern (fresh small reads/greps) mitigates *trust* problems but does not mitigate *overhead* — no in-repo mitigation exists or is in scope.

## 4. Staged Implementation Breakdown

### Stage 1: Observation Package
- **Stage 1, Item 1:** (`compression-threshold-review`, evidence) Tabulate recent compression hints: ratio, approximate byte delta saved, and whether a retrieve was still required; compute the average saving per forced round-trip to show it approaches zero at ratios ≥ 0.98.
- **Stage 1, Item 2:** Restate the proposed rule precisely for the maintainers: compress only when the ratio falls below a useful threshold (e.g. saving exceeds a fixed byte floor), otherwise pass the output through uncompressed — near-incompressible output should not be wrapped.

### Stage 2: Upstream Filing
- **Stage 2, Item 1:** (`report-harness-observation`) File the observation with the DeepSeek Harness maintainers, explicitly linked to the existing lossy-CCR report from `headroom-ccr-compression-lossy` so both CCR behaviours are triaged together; capture the issue identifier/link.
- **Stage 2, Item 2:** Record the identifier plus a one-line status on the tracker entry in `.ignore/todo/todo.md` (execution phase).

### Stage 3: Verification & Closure
- **Stage 3, Item 1:** Re-run one near-incompressible read after any upstream fix: verify the output arrives uncompressed (no compression hint, no retrieve call) when the ratio would be ≥ threshold.
- **Stage 3, Item 2:** If upstream answers "intended behaviour", paste that answer onto the tracker entry — the entry's `Done when` explicitly allows documented-as-intended as an exit.

## 5. Definite Acceptance Criteria
1. A filed upstream observation exists, id/link recorded on the tracker entry, filed alongside the lossy-CCR report (`report-harness-observation` done; both CCR behaviours triaged together).
2. Either near-identical tool output passes through uncompressed (verified by re-running one high-ratio read with no `headroom_retrieve()` round-trip) or the behaviour is documented as intended with the upstream answer quoted on the entry (`Done when`).
3. The Stage 1 ratio table is attached to the report so the threshold claim is numeric, not anecdotal.
4. No NOSP source or test changes are shipped with this plan (scope guard).
