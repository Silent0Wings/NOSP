# Tick-correction source evidence — 2026-10-07

**Collection date (local):** 2026-10-07
**Repository:** `C:\Users\silent\Github\NOSP-`
**Purpose:** Evidence extraction for the backlog tick-correction pass. Two items:
Task A — verbatim recovery of the vacuous-pass inventory (and any per-example P/F/A table) from a
prior agent log; Task B — fresh, independent re-measurement of pixel parity for the
`demo_scenedraw_parity` PNG corpus.

**Nature of this document:** Task A content is reproduced **verbatim** from the source log (a
UTF-16LE file authored by a previous pass, not by this pass). Task B numbers are **freshly
measured** in this pass and are the authoritative numbers to cite going forward, even where the
prior audit's reference values are confirmed.

---

## Task A — Verbatim extract from `.ignore/agent_patches/logs/agent_invariant_na.log`

### A.0 Source file identity

| Property | Value |
|---|---|
| Path | `.ignore/agent_patches/logs/agent_invariant_na.log` |
| Size | 12,726 bytes |
| Last write time | 2026-10-07 04:47:45 (local) |
| Encoding | UTF-16LE with BOM — first four bytes `FF FE 41 00` (`FF FE` = UTF-16LE BOM, `41 00` = `A`) |
| Total lines | 51 |
| Read command | `Get-Content -Encoding Unicode -LiteralPath .ignore\agent_patches\logs\agent_invariant_na.log` |

`-Encoding Unicode` succeeded on the first attempt; no fallback encoding was needed.

### A.1 Section headings (for citation / location)

Extracted with `Select-String -Pattern '^#{1,4}\s'`. These give the coordinator stable anchors for
citing location inside the log:

| Log line | Heading |
|---|---|
| L7 | `## What was implemented` |
| L11 | `## Verification (commands + observed results)` |
| **L25** | **`## Vacuous-Pass inventory (model, line, invariant, classification)`** |
| L47 | `## Blockers / out-of-scope notes (honest)` |

The vacuous-pass inventory therefore occupies **log lines 25–43** (heading at L25, table at
L27–41, genuine-pass paragraph at L43), sitting between the verification section (L11–L23) and the
blockers section (L47).

### A.2 "vacuous" mention counts

`Select-String -Pattern 'vacuous' -AllMatches` over the log:

| Metric | Count |
|---|---|
| Lines matching `vacuous` (case-insensitive) | **13** |
| Total occurrences of the token `vacuous` | **13** |
| Lines matching the compound `vacuous-pass` / `vacuous pass` | 1 (the L25 heading only) |

Breakdown of the 13 matching lines: 1 section heading (L25) + **12 inventory table rows**
(L29–L40). The token `vacuity` (a distinct word, appearing in the "vacuity rule" discussion at
L9, L21 and L41) is **not** included in the count above.

### A.3 The vacuous-pass inventory — VERBATIM

Reproduced exactly as found in the source log, including the table header, the badge `**vacuous →
n/a**`, the arrow character `→`, and the line numbers embedded in the table's `Line` column.
Log line numbers are shown in the left margin column (added by this document; not present in the
log). **The table was recorded BEFORE editing**, as required.

<!-- BEGIN VERBATIM: log lines 25–41 -->

```text
L25: ## Vacuous-Pass inventory (model, line, invariant, classification)
L26: 
L27: | Model | Line | Invariant | Classification |
L28: |---|---|---|---|
L29: | FibonacciOrbitModel (E02) | 424 | every shown pose lies on the sphere | **vacuous → n/a** (no pose shown yet) |
L30: | FibonacciOrbitModel (E02) | 526 | tour visits the final poses in order | **vacuous → n/a** (non-tour level) |
L31: | CameraRaysModel (E03) | 549 | every ray direction lies inside the frustum | **vacuous → n/a** (no ray revealed yet) |
L32: | InferenceRebuildModel (E10) | 677 | cost rays belong to the rebuild camera | **vacuous → n/a** (no cost measurement) |
L33: | InferenceRebuildModel (E10) | 709 | cost is finite and non-negative | **vacuous → n/a** (no cost measurement) |
L34: | InferenceRebuildModel (E10) | 724 | revisit reproduces the slow-orbit poses | **vacuous → n/a** (not in revisit phase) |
L35: | TrainingReplayModel (E09) | 972 | e09_curve_equals_run_data | **vacuous → n/a** (no per-epoch series) |
L36: | TrainingReplayModel (E09) | 1131 | e09_replay_reaches_last_epoch | **vacuous → n/a** (no per-epoch series) |
L37: | CollectionLoopModel (E06) | 567 | running CRC equals the file CRC | **vacuous → n/a** (CRC chain incomplete) |
L38: | HeadroomAuditModel (E08) | 845 | e08_running_means_match_prefix_audit | **vacuous → n/a** (not at a prefix checkpoint) |
L39: | HeadroomAuditModel (E08) | 859 | e08_running_means_reach_full_audit | **vacuous → n/a** (accumulation incomplete) |
L40: | HeadroomAuditModel (E08) | 893 | e08_verdict_matches_audit | **vacuous → n/a** (accumulation incomplete) |
L41: | TrainingReplayModel (E09) | 1029–1046 | e09_held_out_state_is_honest | **removed-from-registry when no predictions** (plan §3.4): the bound fixture has no held-out predictions, so registering it would be n/a everywhere and trip the vacuity rule; it is now registered only when `heldOutAvailable_` (justification recorded) |
```

<!-- END VERBATIM: log lines 25–41 -->

#### A.3.1 Counting the vacuous sites

The inventory table contains **13 data rows (L29–L41)**, of which **12 are classified
`**vacuous → n/a**`** (L29–L40) and **1 is a distinct third category** — a removal from the
registry, L41 (`TrainingReplayModel (E09)` line 1029–1046), which is *not* a vacuous site but a
site eliminated by de-registration.

This matches the audit's expectation **exactly: 12 vacuous sites**.

Per-example distribution of the 12 vacuous sites:

| Example | Model | Vacuous sites | Log lines |
|---|---|---|---|
| E02 | FibonacciOrbitModel | 2 | L29 (src 424), L30 (src 526) |
| E03 | CameraRaysModel | 1 | L31 (src 549) |
| E06 | CollectionLoopModel | 1 | L37 (src 567) |
| E08 | HeadroomAuditModel | 3 | L38 (src 845), L39 (src 859), L40 (src 893) |
| E09 | TrainingReplayModel | 2 | L35 (src 972), L36 (src 1131) |
| E10 | InferenceRebuildModel | 3 | L32 (src 677), L33 (src 709), L34 (src 724) |
| **Total** | | **12** | |

Example set covered: **E02, E03, E06, E08, E09, E10** — the same six examples named in the audit.

### A.4 The genuine-Pass counterpart — VERBATIM

The inventory continues past the table with the complementary classification of Pass sites left
untouched. Reproduced verbatim:

<!-- BEGIN VERBATIM: log line 43 -->

```text
L43: Genuine Pass returns left untouched (property actually evaluated): the "honest-absence / missing-dependency" checks (CandidateSweep `dataset cost comparison not claimed` + `split-family-registry is unavailable`, CollectionLoop `existing dataset verifies` "not present", SplitGallery `no substitute family`, InstanceCulling `missing dependencies`, CompareBackends `missing scenario catalogue`, MeshAsset non-canonical `--mesh`) and trivial-over-empty-set results (CameraRays `hit set == brute-force oracle` at 0 revealed rays, CandidateSweep `best is the argmin` at 0 candidates).
```

<!-- END VERBATIM: log line 43 -->

### A.5 Per-example P/F/A data — VERBATIM

**Present in the log**, but **not** presented as a markdown table. It appears as a single bolded
prose line at log line 45, under the `## Vacuous-Pass inventory` heading and immediately after the
genuine-Pass paragraph. Reproduced verbatim:

<!-- BEGIN VERBATIM: log line 45 -->

```text
L45: Pinned per-example P/F/A in model tests: **E02 959/0/115**, **E06 169/0/31**, **E08 15036/0/15000**, **E10 469/0/35** (the four examples with non-zero n/a — the observable migration sites). The zero-n/a examples are pinned structurally: every model test already asserts 0 red across all steps, and `ctest verify_*` asserts `VERIFY OK` for all 13.
```

<!-- END VERBATIM: log line 45 -->

#### A.5.1 Normalized P/F/A view

The log states the triple as `P/F/A` (pass/fail/not-applicable). Parsed into a table for
readability — **the values are the log's, the table layout is this document's**:

| Example | Pass | Fail | n/a | Total checks | Log line |
|---|---|---|---|---|---|
| E02 | 959 | 0 | 115 | 1074 | L45 |
| E06 | 169 | 0 | 31 | 200 | L45 |
| E08 | 15036 | 0 | 15000 | 30036 | L45 |
| E10 | 469 | 0 | 35 | 504 | L45 |

The log explicitly labels these four as **"the four examples with non-zero n/a — the observable
migration sites"**. All other examples are asserted to have zero n/a, and the log states that for
those the value is pinned *structurally* rather than numerically ("every model test already
asserts 0 red across all steps, and `ctest verify_*` asserts `VERIFY OK` for all 13") — i.e. **no
explicit numeric P/F/A row exists in the log for the zero-n/a examples.**

#### A.5.2 Corroborating E02 figure elsewhere in the log

Log line 19 independently corroborates the E02 row: running
`build-h/examples/camera_rig/nosp_ex_fibonacci_orbit.exe --verify-all-levels` produced
`VERIFY OK (179 steps, 1074 checks: 959 pass, 0 red, 115 n/a, 3 level(s))`, with the note that
"tour invariant's n/a is **115 = 179 − 64**". This is consistent with the E02 `959/0/115` row.

### A.6 Task A — presence summary

| Requested item | Present in log? | Location |
|---|---|---|
| Vacuous-pass inventory (genuine vs vacuous classification of every Pass site) | **YES** | Log L25–L43 (heading L25; table L27–L41) |
| 12 vacuous sites across E02/E03/E06/E08/E09/E10 | **YES — confirmed, exactly 12** | Log L29–L40 |
| Recorded BEFORE editing | **YES** (log L25 heading; L41 references "plan §3.4"; L43 speaks of sites "left untouched" in past tense) | — |
| Per-example P/F/A table | **PARTIAL — present, but as prose, not a table** | Log L45 (4 examples only: E02, E06, E08, E10) |
| Per-example P/F/A for the zero-n/a examples | **NO — explicitly absent by design** | Log L45 states they are pinned "structurally" instead |

No content in this section was invented or paraphrased: every quoted line is a byte-for-byte copy
of the corresponding log line.

---

## Task B — Fresh pixel-parity re-measurement

### B.0 Method

| Property | Value |
|---|---|
| Method used | **Python 3.12.10 + Pillow 12.3.0** (native, not a fallback) |
| Pillow availability | Already installed — **no `pip install` was attempted or needed** |
| Invocation | `python -` with the script piped in via a PowerShell here-string (`$code \| python -`) |
| Fallback used | **None.** The `.NET System.Drawing` bitmap-compare fallback was **not** needed. |
| Files written by Task B | **None** (no temp script was written; the script was streamed over stdin) |
| Code changes / git mutations | **None** |

Note on invocation: an initial `python -c $code` attempt failed because PowerShell's native-argument
passing stripped the embedded double quotes (`SyntaxError: unexpected character after line
continuation character`). Piping the same script into `python -` over stdin avoids argument
quoting entirely and was used for all measurements below.

Exact measurement semantics (per pixel):

1. Both images opened and converted to `RGB`.
2. Dimension equality tested first; a mismatch is reported rather than compared.
3. `diff = ImageChops.difference(a, b)`; the three channels are reduced to a per-pixel **maximum
   channel delta** via `ImageChops.lighter`. **A pixel counts as differing when that maximum delta
   > 0** — i.e. a difference in any one of the R, G, B channels, as specified.
4. `diff_px` = total pixels − histogram bin 0 of the max-delta image.
5. `bbox` = `maxdelta.getbbox()`, PIL convention `(left, upper, right, lower)` with **right/lower
   exclusive**. `null` means fully identical.
6. `max_channel_delta` = largest max-channel delta present (0–255).
7. SHA-256 over raw file bytes, for byte-identity.

Corpus: `1280 × 720` for every pair except `viewpointprofiler`, which is `1400 × 800`.

### B.1 PNG pairs actually present (globbed from disk)

The directory was enumerated by `Get-ChildItem -Recurse` **and** independently by
`os.listdir()` inside the measurement script; both agree.

* `base/*.png` — **15 files**: `benchmarkgui`, `instancedrenderer`, `meshsplitter`,
  `meshsplitter_again`, `meshsplitter_test`, `neuralruntime`, `optimalsliceevaluator`, `orbitrig`,
  `orientedsplit`, `partitiongizmo`, `telemetryhud`, `telemetryhud_again`, `tinybvh`,
  `viewerpresets`, `viewpointprofiler`.
* `new/*.png` — **23 files**, including four repeat-capture pairs (`_r1`/`_r2`).
* **Matched `base/<demo>.png` ↔ `new/<demo>.png` pairs: 12.**
* `base/` files with **no** `new/` counterpart (not comparable, reported for completeness):
  `meshsplitter_again.png`, `meshsplitter_test.png`, `telemetryhud_again.png`.
* `new/` files that are **not** part of a `base`-matched pair (auxiliary/experimental captures):
  `instanced_dbg.png`, `viewerpresets_rawmodel.png`, `vp_dbg.png`, `vp_oldcam.png`
  (plus the `_r1`/`_r2` files, handled separately in B.3).
* Also present at the corpus root (not in `base/` or `new/`): `neuralruntime_diff.png`,
  `viewerpresets_diff.png` — pre-existing diff artifacts, **not** inputs to this measurement.

### B.2 `base/<demo>.png` vs `new/<demo>.png` — fresh measurements (12 pairs)

Sorted by differing-pixel count, descending.

| # | Demo | Dimensions identical? | Size | Differing px | Diff bbox `(l, t, r, b)` | Max channel Δ | Diff % | Byte-identical? |
|---|---|---|---|---|---|---|---|---|
| 1 | **tinybvh** | YES | 1280×720 | **460** | `(1180, 12, 1258, 26)` | 255 | 0.049913 % | no |
| 2 | **instancedrenderer** | YES | 1280×720 | **373** | `(128, 146, 206, 158)` | 246 | 0.040473 % | no |
| 3 | **neuralruntime** | YES | 1280×720 | **222** | `(552, 58, 592, 69)` | 192 | 0.024089 % | no |
| 4 | benchmarkgui | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 5 | meshsplitter | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 6 | optimalsliceevaluator | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 7 | orbitrig | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 8 | orientedsplit | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 9 | partitiongizmo | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 10 | telemetryhud | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 11 | viewerpresets | YES | 1280×720 | 0 | `null` | 0 | 0 % | **yes** |
| 12 | viewpointprofiler | YES | 1400×800 | 0 | `null` | 0 | 0 % | **yes** |

**All 12 pairs have identical dimensions — no dimension-mismatch case exists in this corpus.**

**Exactly 3 of 12 pairs differ; 9 of 12 are byte-for-byte identical.**

SHA-256 of the three differing pairs (full digests):

| Demo | `base` SHA-256 | `new` SHA-256 |
|---|---|---|
| tinybvh | `5540259a984dd781da57b739b6a9b7410022d60f82e2b9c8ae1f386d3d0e0359` | `aa0bc576039ccb75c976d96d94c3c881d2fb531812f324927653f87659eb57a9` |
| instancedrenderer | `4048d40c9fcc053e86d72345b85b51e7b8dc1bad4f2a04d579c0c5e73052b22d` | `841d06f29efec27b0a42f841904ebbdcf5c1e6ade7e03705001d6d7d22590337` |
| neuralruntime | `240ec15172ed30ce694bccfcefdeb59739523cf9c3b1df10baae88846b4ae5f1` | `ab16ff0c740881228baa0eaebc6af4db1a0d84642036784790b3e957e7427a15` |

#### B.2.1 Comparison against the prior audit's reference values

| Demo | Prior audit reference | **This pass (fresh)** | Agreement |
|---|---|---|---|
| neuralruntime | 222 px | **222 px** | **exact match** |
| instancedrenderer | 373 px | **373 px** | **exact match** |
| tinybvh | 460 px | **460 px** | **exact match** |

All three reference pixel counts are **reproduced exactly** by an independent measurement. The
prior audit's numbers are therefore corroborated, not merely repeated.

#### B.2.2 Geometry of the differing regions vs "inside the live timing-text areas"

The prior audit asserts the three bboxes fall *inside the live timing-text areas*. This pass can
**confirm the geometry** and **can confirm it is consistent with** that claim, but does **not**
independently verify the semantic content of those screen regions (identifying on-screen text
would require rendering/scene-source inspection, which is outside this read-only extraction task).
What the fresh data shows:

| Demo | bbox | Width × Height (px) | Aspect | Consistency with a single line of timing text |
|---|---|---|---|---|
| neuralruntime | `(552, 58, 592, 69)` | 40 × 11 | ~3.6 : 1 | Consistent — a short, low-height horizontal band |
| instancedrenderer | `(128, 146, 206, 158)` | 78 × 12 | ~6.5 : 1 | Consistent — a low-height horizontal band |
| tinybvh | `(1180, 12, 1258, 26)` | 78 × 14 | ~5.6 : 1 | Consistent — a low-height horizontal band, top-right corner |

All three regions are **flat, wide, short bands (11–14 px tall)**, the signature of a single line of
rendered text, and each is small (40–78 px wide × 11–14 px tall). None is a full-frame or
scene-geometry-sized change; in all three cases **>99.95 % of the frame is bit-identical**. This
**supports** the "live timing-text area" interpretation, and — importantly — no differing pixel
lies outside such a band. The `max_channel_delta` values (255, 246, 192) are large, which is
expected for **glyph substitution** (different digit shapes / antialiasing), as opposed to
sub-threshold rendering noise.

Caveat for the coordinator: the claim "inside the live timing-text areas" is **consistent with, but
not proven by** this measurement. The measurement establishes *where* the pixels differ and *that*
the changed region is a small text-shaped band; it does not establish *what* text is drawn there.

### B.3 Repeat-capture determinism: `new/<demo>_r1.png` vs `new/<demo>_r2.png` (4 pairs)

Four `_r1`/`_r2` pairs exist on disk and were each measured directly.

| Demo | Dimensions identical? | Size | Differing px | bbox | Byte-identical? | Shared SHA-256 (r1 = r2) |
|---|---|---|---|---|---|---|
| instancedrenderer | YES | 1280×720 | **0** | `null` | **YES** | `841d06f29efec27b0a42f841904ebbdcf5c1e6ade7e03705001d6d7d22590337` |
| neuralruntime | YES | 1280×720 | **0** | `null` | **YES** | `64254a1241cfb9e4626342316baeef7b8d50ea3a10aab2466b639492b203f961` |
| tinybvh | YES | 1280×720 | **0** | `null` | **YES** | `aa0bc576039ccb75c976d96d94c3c881d2fb531812f324927653f87659eb57a9` |
| viewerpresets | YES | 1280×720 | **0** | `null` | **YES** | `2d61447fab2f9ea37a6221c4370e0fb1b91edafabc656c768394cfc62053c624` |

**Result: all 4 r1/r2 pairs are byte-identical. Repeated capture is fully deterministic on this
corpus — zero pixels differ between repeat runs, and the SHA-256 digests match exactly.**

### B.4 Auxiliary cross-capture comparisons — IMPORTANT CAVEAT

While validating the corpus, this pass noticed that the `_r1`/`_r2` captures are **not always the
same image as the corresponding `new/<demo>.png`**. This is a property of the corpus layout that
matters for the tick-correction pass, so it is recorded here.

Grouping every `new/` PNG by SHA-256 short digest:

| Digest (short) | Byte size | Files sharing it |
|---|---|---|
| `fbb514b4028528fb` | 172,339 | `viewerpresets.png`, `vp_oldcam.png` |
| `2d61447fab2f9ea3` | 172,246 | `viewerpresets_r1.png`, `viewerpresets_r2.png`, `viewerpresets_rawmodel.png`, `vp_dbg.png` |
| `841d06f29efec27b` | 684,310 | `instancedrenderer.png`, `instancedrenderer_r1.png`, `instancedrenderer_r2.png`, `instanced_dbg.png` |
| `aa0bc576039ccb75` | 268,993 | `tinybvh.png`, `tinybvh_r1.png`, `tinybvh_r2.png` |
| `ab16ff0c74088122` | 197,624 | `neuralruntime.png` **only** |
| `64254a1241cfb9e4` | 197,612 | `neuralruntime_r1.png`, `neuralruntime_r2.png` |

So for **instancedrenderer** and **tinybvh**, the main file and the repeat captures are all one
identical image. But for **neuralruntime** and **viewerpresets**, the main `new/<demo>.png` is a
*different* capture from `_r1`/`_r2`:

| Comparison | Differing px | bbox | Max Δ | Note |
|---|---|---|---|---|
| `base/neuralruntime` vs `new/neuralruntime_r1` | **241** | `(552, 58, 808, 452)` | 192 | Diffuse — bbox reaches y=452, far below the timing band |
| `new/neuralruntime` vs `new/neuralruntime_r1` | **19** | `(692, 215, 808, 452)` | 40 | The two `new` variants differ from each other |
| `base/viewerpresets` vs `new/viewerpresets_r1` | **137** | `(37, 70, 1199, 610)` | 42 | Large scattered region across most of the frame |
| `new/viewerpresets` vs `new/viewerpresets_r1` | **137** | `(37, 70, 1199, 610)` | 42 | Identical to the row above — `new/viewerpresets` ≡ `base/viewerpresets` |
| `base/viewerpresets` vs `new/vp_oldcam` | **0** | `null` | 0 | Byte-identical |
| `base/viewerpresets` vs `new/vp_dbg` | **137** | `(37, 70, 1199, 610)` | 42 | Same as `_r1` variant |
| `base/viewerpresets` vs `new/viewerpresets_rawmodel` | **137** | `(37, 70, 1199, 610)` | 42 | Same as `_r1` variant |
| `base/instancedrenderer` vs `new/instanced_dbg` | **373** | `(128, 146, 206, 158)` | 246 | Same as its main pair |
| `base/instancedrenderer` vs `new/instancedrenderer_r1` | **373** | `(128, 146, 206, 158)` | 246 | Same as its main pair |
| `base/tinybvh` vs `new/tinybvh_r1` | **460** | `(1180, 12, 1258, 26)` | 255 | Same as its main pair |

Interpretation, stated carefully:

* The **canonical, tight, text-band-sized parity results are the B.2 numbers** (222 / 373 / 460
  px in 40×11, 78×12 and 78×14 bands respectively).
* The `neuralruntime_r1`/`_r2` and `viewerpresets_r1`/`_r2` captures are **a different, noisier
  capture** of those two demos — their diffs spill far outside any timing-text band (bboxes
  257×394 and 1162×540 respectively) at low per-pixel magnitude (max Δ 192 and 42).
* Because `_r1` ≡ `_r2` byte-for-byte in every case, this is **not** run-to-run nondeterminism
  within a single capture session; it is a difference **between capture variants** (the
  `_r1`/`_r2`/`_dbg`/`_rawmodel` files were evidently produced under a different code/config
  state than the main files, and for viewerpresets the main file additionally equals `base`).
* **Recommendation:** attribute the tick-correction parity claim to the **B.2 main-file pairs**
  (222/373/460 px, tight bands). Do **not** use `new/neuralruntime_r1` or `new/viewerpresets_r1`
  as parity evidence for those two demos — they would report 241 px / 137 px over
  scene-sized regions and would be misleading.

### B.5 Task B — summary of fresh results

| Question | Answer |
|---|---|
| Method | Python 3.12.10 + Pillow 12.3.0 (script piped via stdin; no temp file; no fallback) |
| `base`↔`new` pairs measured | 12 (all dimension-matched) |
| Pairs with zero differing pixels | 9 of 12 (byte-identical) |
| Pairs with differing pixels | 3 of 12 |
| neuralruntime | **222 px**, bbox `(552, 58, 592, 69)` — matches reference |
| instancedrenderer | **373 px**, bbox `(128, 146, 206, 158)` — matches reference |
| tinybvh | **460 px**, bbox `(1180, 12, 1258, 26)` — matches reference |
| r1 vs r2 determinism | **all 4 pairs byte-identical, 0 px** |
| Dimension mismatches | **none** |

---

## Provenance and scope

* **Today's date (local, `(Get-Date).ToString('yyyy-MM-dd')`): 2026-10-07.**
* **File writes by this pass: exactly one** — this document,
  `.ignore/benchmark_results/tick_correction_source_evidence_2026-10-07.md`.
* No source code was modified. No git mutation commands were run; `git status --porcelain` was
  used read-only for confirmation, and the sole new entry it reports for this pass is this
  document. No temp script, no cache, and no intermediate file was written: the Task B measurement
  script was streamed to `python -` over stdin.
* The parity corpus was **opened read-only only**. Verified: the newest file under
  `demo_scenedraw_parity/` is `benchmarkgui.png` at 2026-10-07 05:25:16, i.e. the entire corpus was
  produced by an earlier pass; **no file in the corpus was written within 60 minutes of this
  measurement run** (run at 21:31 local). The measurement therefore reflects the corpus exactly as
  the earlier pass left it, with no interference from this pass.
* Task A content is a verbatim transcription of a pre-existing UTF-16LE log and carries that log's
  provenance, not this pass's verification. **This pass did not re-verify the source line numbers
  or invariant names in the inventory against the model sources** — they are reported as the prior
  pass recorded them.
* Task B numbers are freshly measured by this pass and are reproducible by re-running the described
  Pillow procedure against the same corpus.
