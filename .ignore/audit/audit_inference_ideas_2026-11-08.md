# Audit: why so many ideas lose to SAH (2026-11-08)

**Asked by:** the owner, who suspected bad implementation across the old inference-saving ideas and across the whole project.

**Method:** independent read-only audits, one per idea or pair, plus cross-cutting audits of the C++ cost layer, data, training and loss, validation and inference, and gates. Numbers were recomputed from recorded files. Nothing was re-run for these audits. No recorded verdict changes. Onion details: `audit_onion_2026-11-08.md`.

## Verdict

The owner's suspicion is **partly right**. There are real flaws, and they changed the diagnosis of many ideas. They do not hide a large win: the measured gain available from choosing one root split per view is small on the meshes tested.

| Finding | Status |
|---|---|
| The core cost kernel and SAH build are wrong | **No.** The default SAH and candidate trees are built and counted the same way |
| The labels are noisy | **Yes**, shared by every idea that learns the best plane |
| Some training is flawed | **Yes**, in the Model 1 regression family and the recursive family |
| Some gates could not be passed | **Yes**, about 9 of 53 FAILs |
| A baseline was weak | **Yes**: `flatbvh-sah` in the structure ideas |
| Most FAILs are false | **No**: about 30 of 53 are genuine |
| Tests covered too few meshes | **Yes**: most ideas ran on the bunny only |

## Per idea

| Idea | Classification | Confidence | True gain and notes | What would prove it |
|---|---|---|---|---|
| 15 learned LUT | Bad model and bad data, secondary bad loss | medium-high | Network interpolates erratically between 40 scattered anchors. A nearest-anchor lookup prices at eta 0.22-0.90 on the same costs, passing every in-trust shell | Score a nearest-anchor CSV on the recorded probe (seconds) |
| 18 family (18-24, 63, 64) | Partly real; bad test, bad data, early stop off-objective | medium | The quoted 0.944 is cap_holdout, where a fixed plane reaches 0.857 and no model of 58 beats it. Interleaved: 0.951-0.956 against oracle 0.947, about 4.7 % pooled, on a 192-triangle mesh, and a 1-NN lookup beats every model | Fresh dataset with another ray jitter; score model and 1-NN |
| 26 path swaps | Genuine negative; secondary bad test | high | Even free swaps gain at most 0.9-2.1 % over one whole-path tree. Gate 2 was unreachable | Free-swap ceiling at alpha 1.0 |
| 53 | Inconclusive: never tested | high | Inherits 26's stop. Should read as not tested | Follows 26 |
| 28 | Genuine negative; secondary bad test | high | Joint target above its own ceiling; 3 seeds are one dataset | Rerun on the denser v6670 dataset |
| 29 | Bad test and bad data | high | Unreachable numerically; pass label below measurement noise | Re-jitter test of the pass label |
| 32, 36 onion | Real 0 %, no bug; bar too strict | high | See the onion audit. Exploratory total-cost gain 82-94 % of the possible on the easy split | Idea 70 and the denser dataset |
| 34 | Bad implementation and bad data | medium | Builder overfits sparse label rays: +5.65 % on its rays, -2.17 % on fresh ones. Likely still below the 5 % bar | Labels at evaluation density |
| 35 | Inconclusive: never tested | high | Its tiers cannot be reached with 34's labels | Fix 34's labels first |
| 37 | Bad loss and bad test | high | Variants selected on their own build rays; ceiling negative; 5 % bar unreachable | Score on rays 15 degrees off |
| 51 | Bad loss (interleaved), genuine negative (cap_holdout) | high / medium | Pointwise MSE cannot resolve near-ties; same-size classifier gets eta 0.72-0.76. Interleaved 2 of 3 split is noise | Retrain with a listwise loss |
| 54 | Genuine negative; undertrained members | medium-high | Vote adds nothing; disagreement is a weak signal; 40 views cannot resolve 1 % | Random-sweep control |
| 55 | Partly real; bad data (proxy) and bad test | high | Policy adds at most 0.2 % in time. See the panel below for the "11 %" | Timer with a mesh option |
| 57 | Bad implementation and bad test; not a genuine negative | high | **Real gain over SAH: 0.7-1.7 %**, CI upper below 1 on all 4 meshes. Cube map ignores distance and resolves ties by rounding; two of six paths are one pose, 33 % of the cost. Switching adds 0.2-0.6 % on moving paths (point estimates only: the auditor's bootstrap job never finished, so this switching counterfactual has no CI) | Rebuild the table from shell-matched labels (seconds) |
| 58 | Bad test: no statistical power | high | Timing noise is 10-15 x the effect. With inference, the classifier path is 2.4-3.4 % slower than SAH | A/A timing control |

## Flaws shared across ideas

1. **Labels are mostly sampling noise.** The best plane comes from one fixed ray grid. Across jitter seeds the argmin flips on 52-68 % of views, and single-seed regret is 1-2.4 %, the same size as the signal. Affects every idea trained on the best plane. Fix: average costs over several ray grids, or use soft targets.
2. **The pass label is below measurement noise** (rho >= 0.97). On 56 of 64 anchors a re-measured pose fails its own test. Affects 28, 29, 32 and 36.
3. **"Different seeds" are one dataset.** `nosp_datagen --seed` is recorded but never used, so the five "seed" datasets are byte-identical. Ideas 29, 32 and 36's 6 units are really 2.
4. **Regression loses to classification on the same inputs.** Model 1 gets almost no gradient on cost and stops on an unrelated head; the same inputs as a 153-way classifier reach 0.989 x SAH (ideas 01 vs 56; 51 confirms).
5. **The recursive family is undertrained.** One Adam step per epoch: 120 epochs means 120 steps. 60 to 120 improved 0.962 to 0.934. Effect is likely small, because the signal is small.
6. **The recursive family's gates use a substitute cost.** It truncates the tree with no SAH below, so a model can "beat" its own labels (468 of 768 views). On the deployed path those models cost about 1.02 x SAH. PASS verdicts of 09, 59, 43, 47, 61 mean "beats a weak rule", not "beats SAH".
7. **`flatbvh-sah` is a weak baseline** (see below).
8. **Mesh bias.** Most ideas ran on the bunny, near the low end of room for gain.
9. **Gates.** Of 53 FAILs: about 30 genuine, about 9 impossible given their own recorded ceiling, 6-8 within noise of the threshold, and 1-2 hide a real gain over SAH (57, 51). "Every seed" rules without CIs and side criteria decided more FAILs than SAH did.

## The baseline panel (counted cost / default SAH, unseen region)

Exploratory, on idea 65's recorded sidecars against the datasets' `sahCost` on the same views; not a gated result. It also corrects an earlier reading: tinybvh's "8 % over SAH" was only against the weak `flatbvh-sah`.

| Method | bunny | dragon_res4 | dragon_res3 |
|---|---:|---:|---:|
| Default SAH (leaf 4, depth 48) | 1.000 | 1.000 | 1.000 |
| tinybvh | 0.989 | 1.024 | 1.029 |
| bvh-index | 1.052 | 1.030 | 1.028 |
| flatbvh-sah (bucket 8, depth 12) | 1.059 | 1.048 | 1.262 |
| uniform-grid | 1.152 | 1.330 | 1.791 |

**Correction from idea 72 (2026-11-09).** The table above ran the other structures at bucket 8, depth 12. With the default SAH's own leaf 4 and depth 48, on 1440 views per mesh, bvh-index beats the default SAH: 0.988 on the bunny, 0.984 on dragon_res4, 0.983 on dragon_res3. So "default SAH strongest on the dragons" holds only at those weaker settings. It also weakens the claim that our methods beat every structure on the dragons: idea 69's 0.989 on dragon_res3, on different views, is no better than bvh-index's 0.983. Panel table: `playground/_output/72_baseline_panel/full/03_score/panel_table.md`.

## Room for gain per mesh (best root split per view / default SAH)

high_depth_complexity 0.947, dragon_res4 0.964, ellipsoid_cluster 0.964, suzane_lvl_1 0.965, dragon_res3 0.978, bunny 0.980, curved_torus 0.986, elongated_diagonal 0.989.

## Web research (general queries; no learned builder claim is verified)

- Ray-aware builders usually report modest gains; SRDH's large figures are for occluded shadow rays, as counted steps.
- No learned builder was found that beats SAH on render speed. That is unknown, not disproved.
- Decision-aware losses against plain regression is contested: SPO+ and Fenchel-Young do well in some studies, and MSE can match them when the model is well specified.
- Compressed wide BVHs report 1.9-2.1 x on incoherent GPU traversal, much larger than tree-quality gains here.
- Layout effects can exceed 1 % (Mytkowicz 2009, Stabilizer 2013), so sub-1 % timing needs randomised setups.

## Diagnostics from the goal

These are diagnostics and change no verdict. They used only recorded data, wrote only to the scratchpad, and edited nothing.

| Diagnostic | Result |
|---|---|
| Idea 15, nearest-anchor lookup | Priced by the idea 15 audit from `05_probe/probe.nospds`: pooled eta 0.900, 0.810, 0.218, 0.874, 0.780, 0.641 on radial 0.05/0.10/0.25 and angular 5/10/15, every in-trust shell above 0. Supports "the network's interpolation failed, not the task". |
| Idea 28, denser anchors (bunny_v6670, about 7 x, 3-NN window) | Non-flat pass rate at W = 10/15/25/50: 0.922, 0.941, 0.951, 0.952 (evaluated 21-46 % of candidates), against 0.908, 0.923, 0.937, 0.937 at v1000. Density helps a little: it reaches 95 % only at 41-46 % evaluated, against a target of at most 15 %. The FAIL stands. |
| Idea 51, surrogate retrained with a listwise loss (same model, 60 epochs, interleaved) | MSE eta 0.548, 0.513, 0.487 (cost / SAH 0.9920-0.9929); listwise eta **0.784, 0.742, 0.734** (cost / SAH 0.9884-0.9892). The loss was the limit, as the audit suspected. All three seeds would clear the idea's 0.5 eta bar on this split; cap_holdout was not rerun. |

A first run of the idea 51 diagnostic gave negative eta because of a sign bug in the diagnostic script's mask (unmeasured planes got the top score). It was corrected and re-run; those numbers were discarded.
