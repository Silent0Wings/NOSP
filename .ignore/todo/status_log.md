# Status log

Plain-language notes for the owner, appended after every verdict and at least every 6 hours: what ran, results in
%, what is running, what waits for him. Newest at the bottom.

## 2026-11-18 14:30

**Goal set:** multi-day, owner away: work the queue to its end by the repository's rules.

**Ran today**
- Idea 124, full run: FAIL, 1 of 3 mesh sizes (19 % faster on small meshes, 0.7 % and 9 % slower on the larger).
- Quick runs of 11 ideas, each audited. Two passed as wiring checks (146, 147). Two had wiring faults, fixed
  (156: CPU core pinning; 148: ran on the built-in graphics). Three used a mesh too small to judge, fixed
  (150, 154, 155). Idea 149's network decided nothing, fixed.
- Quick re-runs on a quiet machine, all hardware records valid:
  - 149: incomplete (its control varied 0.82 % against a 0.5 % limit). On the small mesh, V3 was about 30 % faster
    than the whole-mesh draw and V2 about 8 % faster; V1 and V4 lost to the whole mesh. Indicative only.
  - 150: fail. The live network is 3.7 to 7.1 times slower than the frustum test.
  - 154: fail. The live network is 7 times slower than the distance rule.
  - 155: a tie with the whole mesh on the one mesh where its mask removes nothing.
  - 156: 3 of 4 units met its measurement gate. 148: incomplete (control too noisy in quick mode).
- Full runs approved by the owner: 157 ended PASS (not yet read), 129 ended FAIL (not yet read), 147 is next.

**Running now:** the full run of idea 147.

**At rest:** 126, 131, 153, 128, the variants of 120 and 102.

**Waits for the owner:** see `owner_inbox.md` (rest 150 and 154; what to do with 155 and 158; idea 156's gate;
gates not yet declared; two guards for unattended work; the privacy points before publishing; older grouped
topics; the impostor plan).

**Next:** record 157, 129 and 147; then builds by workers (steadier timing for 149, the V2-only twin, the tree
baseline for 146, the adaptive-onion pre-check); then quick runs and audits; then idea 149's full run.

## 2026-11-18 15:25

**Three full runs finished** (quiet machine, hardware records valid):
- Idea 147: PASS, 3 of 3 mesh sizes: 18 %, 22 % and 33 % faster than the whole mesh. Not graduated yet: on the
  smallest size winner 145's plain table is 0.5 % faster than this version, so by the rule it comes to the owner
  first. Parked in the inbox.
- Idea 157: PASS, 1 of 1: 0.9 % cheaper than the baseline, decision time 1.3 millionths of a second. Not
  graduated: its gate was only proposed and it rests on one seed. Parked in the inbox.
- Idea 129: FAIL, 0 of 2. Its nearest-neighbour method passes one of its two tests; the other reaches 0.41
  against 0.51 needed. Audit started.

**Decisions taken by the owner today** are in `owner_decisions.md` item 129 and in the rules file, section 16.

**Running now:** no run. Workers start: steadier timing for idea 149, the tree baseline for 146, the adaptive
onion pre-check, the table variant of 154 (pre-check), completing 158, the run-queue guards, the pages clean-up.

**Waits for the owner:** graduate 147? graduate 157? (inbox).

## 2026-11-18 15:50

**Audit of idea 129's fail:** its nearest-neighbour method is close on one test and short on the other (0.41 against 0.51); the tree method picks unusable answers on 28 % of views; the run's 8 seeds were one measurement repeated. Whether to drop the family or try one more variant is parked in the inbox.

**Running now:** no run. Eight workers still building and fixing.

## 2026-11-18 16:00

**Adaptive onion, pre-check from stored data:** the idea's premise holds (how far an answer stays valid varies 10 to 30 times from place to place), but spheres sized on one camera path gave wrong answers on another (47 % wrong behind one network, no hits behind the other two at tight tolerances). The sample was small (2 paths of 60 frames). Nothing was built. Parked in the inbox with a recommendation: a better pre-check on the slow-changing kind of answer winner 125 serves.

**Running now:** no run. Seven workers still building.
