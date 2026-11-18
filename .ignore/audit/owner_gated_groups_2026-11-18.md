# Owner-gated entries, grouped for multiple choice (2026-11-18)

Source: `.ignore/audit/todo_sweep_2026-11-17.tsv` (class `owner`, 121 rows).
Matched by id against today's `.ignore/todo/todo.md`. Read-only work; nothing was changed.
Todo entry: `owner-gated-entries-grouped-mcq`.

Rules used for the recommendations (owner_decisions items 112-123, PLAYGROUND_RULES 11, 13, 14):
- Winners are frozen: only "new variant" or "close".
  Winners today: 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145.
- Holes are never a pass/fail criterion.
- No CPU training, no needless CPU inference.
- A clean full-run PASS graduates by itself.
- Near-miss ideas with under 2 % room are dropped (item 117):
  04, 21, 41, 42, 46, 58, 65, 66, 67, 73, 74, 76, 102, 120.
- Idea 79 is closed.

Topics are ordered by how much work they unblock.
Ask one topic at a time. Option 1 is the recommended one.

---

## Topic 1. Fast inference: shared kit or fix per idea (3 entries)

- `inference-fast-kit`: shared fast-inference kit, or fix each idea in place
- `retest-with-inference-counted`: re-run 13 older ideas with inference counted
- `retrain-seed-variance-gpu`: more seeds on the GPU for ideas 21-24, 63, 64

Why first: it is HIGH PRIORITY and decides how every learned idea gets built.

Options:
1. **Fix per idea, GPU first** (recommended): each idea gets its own fast path in its own folder, on the GPU, as done for 131, 139, 140; the kit entry closes.
2. **Shared kit first**: build one shared kit, then move the ideas onto it; slower start, less repeated code.
3. **Close all three**: no kit and no re-tests; only new ideas follow the inference rules.

Own question needed:
- `retest-with-inference-counted`: its list has winners 75 and 81 (variant or close only);
  106 and 111 are already done as 140 and 139; ask which of the rest (77, 80, 83, 84, 100, 134-136, 69) to re-test as variants.
- `retrain-seed-variance-gpu`: idea 21 is dropped and 23 / 24 stand as PASS (item 122c); recommend close.

---

## Topic 2. Changes that touch a frozen winner (13 entries)

- `fix-before-run-125`: faster miss inference inside winner 125
- `live-cache-125-audit`: read-only audit, fixes applied inside winner 125
- `125-nearest-ball-arm`: add a no-inference nearest-ball arm to 125
- `onion-adoption:99/122/125/126`: re-run live-mask ideas with an onion layer
- `latency-09-59`: get winners 09 and 59 under 200 us p99
- `impl-fix-09`: code-overhead fix for winner 09
- `multi-mesh-rerun-09`: wider-mesh re-test of winner 09
- `multi-mesh-rerun-14`: wider-mesh re-test of winner 14
- `multi-mesh-rerun-47`: wider-mesh re-test of winner 47
- `multi-mesh-rerun-56`: wider-mesh re-test of winner 56
- `multi-mesh-rerun-59`: wider-mesh re-test of winner 59
- `multi-mesh-rerun-61`: wider-mesh re-test of winner 61
- `multi-mesh-rerun-62`: wider-mesh re-test of winner 62

Options:
1. **Close all** (recommended): the winners stay as recorded; no variants are built from these entries.
2. **Variants for 125 only**: close the rest; the 125 entries become new variant ideas in new folders, build only.
3. **Variant for each**: every entry becomes a new variant idea with its own gate; about 13 new folders.

Own question needed:
- `onion-adoption:99/122/125/126`: item 122(a) already said yes to a 125 variant with idea 131's onion (build only); 99 and 122 are DROP, 126 has no verdict. Recommend: mark as answered, close the line.
- `latency-09-59`: a real latency target, not a re-test; ask "new variant of 09 with a native MLP" or close.
- `125-nearest-ball-arm`: small and cheap; could ride in the already approved 125 variant.
- `multi-mesh-rerun-56`: its classifier was already tried on 9 meshes (66, 74, both dropped); close.

---

## Topic 3. Wider-mesh re-tests of non-winners (30 entries)

- `multi-mesh-reruns`: parent; one-mesh ideas need a wider-mesh re-test
- `multi-mesh-rerun-01`: idea 01 again on a wider mesh set
- `multi-mesh-rerun-02`: idea 02 again on a wider mesh set
- `multi-mesh-rerun-03`: idea 03 again on a wider mesh set
- `multi-mesh-rerun-04`: idea 04 again; dropped near-miss, under 2 % room
- `multi-mesh-rerun-05`: idea 05 again on a wider mesh set
- `multi-mesh-rerun-06`: idea 06 again on a wider mesh set
- `multi-mesh-rerun-08`: idea 08 again on a wider mesh set
- `multi-mesh-rerun-10`: idea 10 again on a wider mesh set
- `multi-mesh-rerun-11`: idea 11 again on a wider mesh set
- `multi-mesh-rerun-12`: idea 12 again on a wider mesh set
- `multi-mesh-rerun-13`: idea 13 again on a wider mesh set
- `multi-mesh-rerun-15`: bunny only, 40 views, failed on cost (sweep: B)
- `multi-mesh-rerun-16`: bunny, 1 seed, 1.1 % margin, loss mismatch (B)
- `multi-mesh-rerun-17`: 5 meshes, verdict holds when pooled (C)
- `multi-mesh-rerun-18`: one 192-triangle mesh; Model 1 is frozen
- `multi-mesh-rerun-22`: FAIL 5/8, weaker than dropped sibling 21 (C)
- `multi-mesh-rerun-23`: verdict stands PASS 8/8, not reproduced by 63 (B)
- `multi-mesh-rerun-24`: verdict stands PASS 4/4, not reproduced by 64 (B)
- `multi-mesh-rerun-25`: 0/24, gross gain negative, unlikely to flip (C)
- `multi-mesh-rerun-26`: one mesh; about 1 % oracle room (C)
- `multi-mesh-rerun-27`: 2 meshes; dragon clears the bar by far (B)
- `multi-mesh-rerun-28`: bunny only; 3 of 4 criteria fail (C)
- `multi-mesh-rerun-29`: bunny only; fails the calibration rule (C)
- `multi-mesh-rerun-30`: bunny only; gap of 10-15 points (C)
- `multi-mesh-rerun-31`: 4-mesh pool too small; Objaverse sets exist (B)
- `multi-mesh-rerun-32`: bunny only; hit rule never fires (C)
- `multi-mesh-rerun-33`: one splat scene; miss is gate design (C)
- `multi-mesh-rerun-36`: bunny only, FAIL 0/6 (C)
- `multi-mesh-rerun-98`: PASS on one real model, no wider run

Options:
1. **Keep the best four** (recommended): 15, 16, 27 and 31 become new wider-mesh ideas (new folder, gate declared first, GPU training); the other 26 close.
2. **Close all**: no wider-mesh re-tests; the old one-mesh verdicts stand as they are.
3. **Pre-check all first**: a read-only room check per idea; under 2 % room closes, the rest become new ideas.

Own question needed:
- `multi-mesh-rerun-23`, `-24`: the owner ruled the PASS verdicts stand (item 122c). Ask: graduate them as recorded, or leave; a re-test would be a variant only.
- `multi-mesh-rerun-98`: a clean PASS, so it may graduate by the rule; a wider test would then be a new variant.
- `multi-mesh-rerun-01` to `-13`: the sweep gave them no worth grade; under option 1 they close unseen. Say so in the question.

---

## Topic 4. Ideas that may have lost to their own code (11 entries)

- `impl-overhead-fixes`: parent; results caused by code, not the idea
- `impl-fix-13`: idea 13 code-overhead fix as a fresh idea
- `impl-fix-16`: idea 16 code-overhead fix as a fresh idea
- `impl-fix-39`: idea 39 code-overhead fix as a fresh idea
- `impl-fix-40`: idea 40 tier-fit rule fix as a fresh idea
- `impl-fix-55`: idea 55 code-overhead fix as a fresh idea
- `impl-fix-78`: idea 78 code-overhead fix as a fresh idea
- `impl-fix-82`: idea 82 harness fix; idea 84 partly did it
- `impl-fix-90`: idea 90 with a ray-plane early-out
- `impl-fix-91`: idea 91 on hit rays only; 94 re-decided it
- `impl-maybes`: 32 more ideas to check before any work

Options:
1. **Pre-check, then build** (recommended): a read-only room check per idea; those with over 2 % room become new variant ideas, the rest close.
2. **Close all**: the old results stand; no fix ideas are built.
3. **Build all ten**: every named fix becomes a new idea now, with no pre-check.

Own question needed:
- `impl-maybes`: the list holds winner 14 and dropped ideas 41, 42, 58, 65, 66. Recommend: drop those six, pre-check the other 26, or close the line.
- `impl-fix-82`: idea 82 sits beside winners 75 and 81; a fix is a new variant only.
- `impl-fix-91`: idea 94 passed on the same question; recommend close.

---

## Topic 5. Successors of the failed occlusion ideas (8 entries)

- `failure-audit-successors`: parent; successors the 2026-11-15 audit recommends
- `101b-descend-walk`: idea 101 with a descending walk
- `104b-fragment-bound`: idea 104 with a fixed fragment bound
- `105b-prefetch-policy`: idea 105 with a prefetch policy
- `108b-single-dispatch`: idea 108 with one GPU dispatch
- `111b-expensive-target`: idea 111 aimed at an expensive target
- `112b-cost-aware-split`: idea 112 with a cost-aware split
- `122b-precomputed-ranges`: idea 122 with cached ranges, lock-free hand-off

Options:
1. **Pre-check, then build** (recommended): each successor gets its oracle arm and room check first; only those with over 2 % room are built, on the GPU.
2. **Close all**: only the already chosen variants (146, 147, 148) go on.
3. **Build all seven**: each becomes a new idea folder now, build only.

Own question needed:
- `122b-precomputed-ranges`: item 122(b) already chose a different 122 variant (pooled mask alone, whole-mesh gate). Recommend close as replaced.
- `111b-expensive-target`: the table arm (idea 139) already passed; ask whether this one is still wanted.
- `104b-fragment-bound`: its small fix would edit a recorded idea; only as a new variant.
- `108b-single-dispatch`: idea 108 is recorded as PASS; a variant only.

---

## Topic 6. Old audit leftovers: strict guards and cheap checks (13 entries)

- `strict-guard-reruns`: parent; ideas that may have failed a strict guard
- `guard-27-g1c-threshold`: idea 27 with a re-tuned threshold
- `guard-78-every-mesh`: idea 78 without the every-mesh rule
- `guard-maybes`: about 20 more possible guard victims
- `audit-cheap-checks`: parent; eight quick checks from round 25
- `cheap-15-nearest-anchor`: idea 15 with a nearest-anchor lookup
- `cheap-26-free-swap-ceiling`: idea 26 free-swap ceiling at alpha 1.0
- `cheap-28-32-dense-dataset`: ideas 28 and 32 on the denser bunny
- `cheap-29-rejitter-floor`: idea 29 re-jitter noise-floor check
- `cheap-34-eval-density-labels`: idea 34 labels at evaluation density
- `cheap-37-off-axis-rays`: idea 37 scored on rays 15 degrees off
- `cheap-51-listwise-retrain`: idea 51 retrained with a listwise loss
- `cheap-58-aa-timing-control`: idea 58 with an A/A timing control

Options:
1. **Close all** (recommended): most of these ideas were dropped for under 2 % room or answered by later ideas; nothing is run.
2. **Run the cheap checks**: the eight checks run one at a time as plain measurements outside a flow; the guard entries close.
3. **Keep as backlog**: nothing closes; the entries wait with low priority.

Own question needed:
- `guard-27-g1c-threshold`: idea 27 is one of the "worth it" wider-mesh ideas (topic 3). Recommend: fold it into the new idea 27 variant.
- `guard-maybes`: lists dropped ideas 04, 46, 73, 74, 76 and a hole limit for 89 (holes no longer count); close those parts whatever is chosen.
- `cheap-51-listwise-retrain`: it trains; GPU only if it runs.
- `cheap-58-aa-timing-control`: idea 58 is a dropped near-miss; close.

---

## Topic 7. New directions: node pruning v2 and impostor visibility (5 entries)

- `occlusion-node-pruning-v2`: idea 100 follow-up with exact labels, per-mesh gate
- `pruning-v2-degeneracy-guards`: guards against a network that decides nothing
- `pruning-v2-ablations`: constant, distance and kNN arms for v2
- `pruning-v2-options`: open design options for v2
- `learned-impostor-visibility`: neural visible-set over impostor cells with Hi-Z check

Options:
1. **Plan impostor, close v2** (recommended): the impostor idea gets its plan by multiple choice; the four v2 entries close (ideas 134-136 and the shared guards cover most of it, and its hole budget no longer counts).
2. **Build v2 without holes**: v2 becomes a new variant of 100 with the hole budget removed, GPU training; the impostor idea waits.
3. **Close all five**: no new direction is opened from these entries.

Own question needed:
- `learned-impostor-visibility`: needs its own plan questions (scene, impostors, Hi-Z, network); it names idea 79's partitions, and 79 is closed.

---

## Topic 8. Gate and baseline rules (4 entries)

- `baseline-panel`: compare against a panel of baselines, not SAH alone
- `structsel-sah-depth-cap`: the SAH baseline is capped at depth 12
- `no-measurable-difference`: a "tie" outcome when the CI spans 1
- `session-2026-11-08-decisions`: record entry with two open points

Options:
1. **New ideas only** (recommended): the panel and the tie outcome apply to gates declared from now on; old verdicts and winners stay as they are; the record entry closes.
2. **Leave the rules alone**: all four close; gates stay as they are today.

Own question needed:
- `structsel-sah-depth-cap`: the capped baseline is part of winner 14's recipe. Ask: a new variant of 14 against the uncapped baseline, or close.
- `no-measurable-difference`: a rule change in `_shared/gate_spec.py`; worth a clear yes of its own.
- `baseline-panel`: panel timing and the octree / kd-tree members are still unresolved; ask which baselines are in.

---

## Topic 9. Docs, records and leftover questions (11 entries)

- `docs-sweep-followups`: parent; seven doc findings awaiting a decision
- `docs-sweep-followups/rule-conflicts`: agent prompt files contradict each other
- `docs-sweep-followups/stale-comments`: old comments in flow code of 11, 14, 17, 78
- `docs-sweep-followups/ideas-32-36-identical`: ideas 32 and 36 report identical numbers
- `docs-sweep-followups/benchmark-folders-absent`: READMEs name benchmark folders that are missing
- `docs-sweep-followups/idea-13-gate-idea-40-readme`: idea 13 gate provisional; idea 40 README outdated
- `docs-sweep-followups/open-questions`: old open questions with no owner answer
- `docs-sweep-followups/onnx-names`: an unused default model name; one missing table row
- `cw-owner-mcq`: open questions of the 2026-11-15 handoff
- `oriented-bsp-builder`: built and tested; leaf-parity limit left open
- `orbit-generator-reconciliation`: open until the pipeline test landed; it has

Options:
1. **Apply the safe fixes** (recommended): READMEs, doc tables and names are corrected and the 32 / 36 check is done read-only; flow code and winners are not touched; then the entries close.
2. **Close all**: nothing is fixed; the findings stay only in the sweep records.
3. **Keep open**: the entries wait as they are.

Own question needed:
- `docs-sweep-followups/rule-conflicts`: five separate conflicts; each needs the owner's pick.
- `docs-sweep-followups/stale-comments`: idea 14 is a winner (no edit); editing 11, 17, 78 makes their verdicts stale. Recommend: leave all four, close.
- `docs-sweep-followups/open-questions` and `cw-owner-mcq`: lists of questions, not one decision. The hole-budget question (117) is settled by item 113; ask the rest in one later round.
- `oriented-bsp-builder`, `orbit-generator-reconciliation`: engine entries; ask "close as done" for each.

---

## Topic 10. Things only a person can look at (11 entries)

- `split-gallery-viewer`: owner checks the gallery focus view by eye
- `hoist-draw-helpers`: code done; visual check of the focus view left
- `example-step-player-framework`: blocked on the examples closure gate
- `pipeline-stage-examples`: blocked on the same gate; two E08 steps failed
- `example-hud-overlay-layout`: last step is the layout review
- `layout-review`: view fresh snapshots, write the layout review
- `section-i-examples-closure-gate`: only the tick pass is left
- `tick-pass`: per-row visual review against the fresh build
- `hud-overlay-rects-single-source`: last step is viewing all snapshots
- `view-all-snapshots`: view all 36 snapshots and record them
- `fitting-tests-and-snapshots`: tests pass; the viewing half is left

Options:
1. **One review sitting** (recommended): the snapshots are regenerated once and the owner looks through them in one go, about 30 minutes; all 11 close after it.
2. **Accept without viewing**: all 11 close on the passing tests (384 of 384) alone.
3. **Keep open**: nothing changes; they stay marked as needing a person.

Own question needed:
- `pipeline-stage-examples`: two E08 snapshot steps failed on 2026-11-03 and were not re-checked; it should not close without that check.

---

## Topic 11. Tasks only the owner's hands or other machines can do (12 entries)

- `hardware-environment-preflight`: open only for its Intel machine child
- `intel-machine-registry-row`: run the preflight print on the Intel 155U
- `renderdoc-capture-validation`: install RenderDoc, about 30 minutes by hand
- `in-app-api-hook`: code exists; needs one try under RenderDoc
- `capture-checklist`: checklist unverified until real captures exist
- `capture-archive`: store real capture files with scenario ids
- `ci-workflow-minimal`: waits on the first CI push
- `ci-first-push`: first real push and the CI log
- `frame-plateau-diagnosis`: five diagnostic runs on the Intel 155U
- `diagnostic-flags`: flags built; runs on the Intel 155U left
- `cross-gpu-transfer-benchmark`: RTX side done; Intel side missing
- `runner-and-metadata`: runner built; Intel runs and exe choice open

Options:
1. **One owner checklist** (recommended): the 12 entries are replaced by one short owner checklist entry (Intel 155U, RenderDoc); the agent backlog no longer carries them.
2. **Close all**: the tasks are dropped; the built code stays as it is.
3. **Keep open**: nothing changes.

Own question needed:
- `ci-workflow-minimal`, `ci-first-push`: the later "local CI only" rule may retire both; recommend close.
- `runner-and-metadata`: its `-Exe` choice is still marked unclear; one small question.

---

## Count check

| Topic | Entries |
|---|---|
| 1. Fast inference | 3 |
| 2. Frozen winners | 13 |
| 3. Wider-mesh re-tests | 30 |
| 4. Code-overhead fixes | 11 |
| 5. Failure successors | 8 |
| 6. Guards and cheap checks | 13 |
| 7. New directions | 5 |
| 8. Gate and baseline rules | 4 |
| 9. Docs and records | 11 |
| 10. Visual reviews | 11 |
| 11. Owner hands-on | 12 |
| **Total** | **121** |

- Owner-gated rows in the sweep: 121.
- Now ticked `[x]` in todo.md: 0.
- Owner-gated and still open: 121. Grouped: 121. The counts match.

## Ids not found

None are missing, but 8 have no id of their own in todo.md and were matched by their text:
- The seven `docs-sweep-followups/...` ids: unnamed bullets under `docs-sweep-followups` (todo.md line 61). All seven are open; the one ticked bullet there (old verdict.json of idea 01) was not an owner-gated row.
- `onion-adoption:99/122/125/126`: the bullet "99 / 122 / 125 / 126 live and predictive masks" under `onion-adoption-candidates` (line 213), open.

Another 26 ids are sub-entries written with backticks, not bold (for example `fix-before-run-125`, `cheap-15-nearest-anchor`, `tick-pass`); all were found and are open.

## Notes for whoever asks the questions

- Ideas 23, 24, 98, 100 and 108 are recorded as PASS but are not under `winning_ideas/`. Whether they count as frozen winners changes topics 3, 5 and 7; worth settling first.
- The "worth" grades in topic 3 come from the sweep's evidence text; ideas 01-13 have no grade there.
- Nothing here was run or re-measured; every recommendation rests on the sweep's evidence and the owner's recorded rules.
