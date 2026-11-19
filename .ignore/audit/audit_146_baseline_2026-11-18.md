# Audit: how strong is idea 146's flat light-frustum baseline (2026-11-18)

Read-only audit. Nothing in `playground/146_shadow_caster_table_frustum/`, its output, or `winning_ideas/` was changed.
Scratch files: `.ignore/audit/scratch_audit_146_baseline/` (win_calc.py, bench.cpp, build.bat, bench.exe).

## Verdict

**Weak (moderately).** The flat loop is a correct, standard engine technique, but it is scalar, branchy and untuned.
A plain structure-of-arrays loop is about 2 to 3 times faster per box in an indicative test. The box tree is sensibly built but loses, and it is not the strongest baseline. Taking the owner's rule, a new variant with a tuned flat baseline is warranted.

## Evidence

**Flat loop (the baseline).**
- `cpp/src/x146_table.hpp:127-140` `MakePlanes`: six planes, computed once per frame, with the positive-vertex index per axis (`sel`).
- `cpp/src/x146_table.hpp:143-149` `BoxInside`: AoS boxes (six floats per group, 24 bytes), an indexed gather per plane, and an early-out `return false` per plane. This is a data-dependent branch on roughly half the boxes (the kept share is 48 % on T100k_1), so mispredictions are likely.
- `cpp/src/x146_table.hpp:180-190` `PickFrustum`: one `BoxInside` call per group, then `EmitGroup` (167-176) for each kept group.
- Build: `cpp/CMakeLists.txt:63` `/O2 /Ob2 /DNDEBUG`, no `/arch:AVX2`, no `/fp:fast`. The loop is scalar. Nothing is vectorised.
- No SIMD intrinsics, no SoA copy, no bitmask output. Per box it costs about 5.4 ns in the real tool (7.88 us for 1,464 boxes on T100k_1, from the summary).
- Fairness of the frame setup: `MakeFrustum` and `MakePlanes` are inside the timed `RunPick` (`cpp/src/nosp_x146_shadow_table.cpp:424-445`, timed at 1225-1236). The table arm pays the same setup, so this is symmetric.

**Indicative micro-benchmark** (`scratch_audit_146_baseline/bench.cpp`, MSVC `/O2 /arch:AVX2`, 1,464 random boxes, 50 % kept, machine under load from other workers, so only the ratio counts):
- Flat AoS branchy, as in the tool: about 10.0 to 10.7 ns per box.
- Plane-outer SoA loop with no branches: about 3.9 to 6.7 ns per box, roughly 2.3 to 3 times faster.
- The tool's real 5.4 ns per box is about half of the loaded figure, so a tuned loop on a quiet machine would plausibly cost about 2 ns per box. That makes the 2x and 4x cases in the table bracket a realistic tuned loop.

**Box tree (second baseline).**
- `cpp/src/x146_table.hpp:199-271` builds a median split on the largest centre spread, leaves of 4 groups. This is sensible. Inverted boxes go into a `loose` list, and the self-check compares it with the flat result on 3,000 random frusta.
- `x146_table.hpp:286-320` `PickTree`: every visited node runs `BoxInside` and `BoxWithin` (two six-plane tests), then `std::sort` of the kept list (line 316). The sort, the double test and the scalar code cost it time. A tuned tree would emit in traversal order with a bitmask, and at 1,464 boxes it would hardly beat a tuned flat loop.
- Result: the tree is 58 % to 137 % slower than flat. The flat loop is therefore the strongest of the two, and the gate's "box tree" ratio is the weaker comparison.

**Fairness check (what is charged to whom).**
- Symmetric: the frustum setup, the planes, `EmitGroup`, and the hand-off (`MultiDrawBound`, lines 1238-1248). The hand-off is charged by range count, so the table's fewer ranges reduce its hand-off. That is inherent to the method, not a charge to the baseline.
- Not charged to either side: the table build (offline) and the box-tree build (offline). Both are outside the timed region. The table needs about 0.4 to 3.6 MB per mesh, which is not counted.
- The table's inner loop is the same `BoxInside`. Any tuning of the flat loop would also apply to the table arm, so the fair comparison is "both loops tuned".
- GPU pass: the table keeps fewer groups (19 % against 48 % on T100k_1), so its GPU saving comes from the table, not the loop. This part does not depend on the baseline loop.

## The win that remains (aggregated per tier, seed 4242 rows from the summary; flat decision made k times faster)

Baseline decision share of the flat frame: 42 % to 43 %. Win = 1 - table frame / flat frame.

| tier | as recorded (k = 1) | flat loop 2x faster | flat loop 4x faster | both loops 2x faster | both loops 4x faster | GPU pass only |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 50.0 % | 36.5 % | 26.5 % | 45.6 % | 42.3 % | 38.9 % |
| T250k | 49.2 % | 35.7 % | 25.8 % | 47.3 % | 45.9 % | 45.1 % |
| T500k | 56.9 % | 45.1 % | 36.3 % | 55.7 % | 54.9 % | 54.9 % |

Notes:
- The gate's worst-seed figures are 48.7 %, 49.3 % and 54.7 %. The table above uses seed 4242 rows, so it is close to the gate, not the same number.
- A tuned flat loop alone (2x to 4x) leaves a win of about 26 % to 45 %. If the table's own loop is tuned by the same factor, the win stays at about 42 % to 56 %.
- Roughly 57 % of the T100k win at k = 1 comes from the decision (about 28 points of 50), and about 43 % from the GPU pass. A tuned flat loop cuts the first part. It does not remove the table's advantage.

## Recommendation

Warranted. Create a NEW variant folder (not 146 itself) that:
1. re-tests the same table against a tuned flat loop (SoA, plane-outer, branch-free, SSE2 or AVX2, same frustum setup), and
2. runs the whole mesh under the standard gate (T100k, T250k, T500k, worst of 3 seeds, A/A control, all costs counted).

The tuned tree is optional. It is not needed for the verdict, because the flat loop is the strongest baseline. All tuning must be done on views other than the gate's held-out views, and frozen before the verdict run.

Caveats: the micro-benchmark is indicative only (machine under load, random boxes, no timed claim). The 146 numbers are taken from the recorded full-run summary and were not re-timed.
