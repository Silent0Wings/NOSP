# Gate of the adaptive splat ideas 230 and 231 (owner's pick of 2026-11-29, decision 397; before any full run)

Owner's words: "it doesn't need to beat 220, because 220 can't adapt to different scene while the new idea is capable
of learning and adapting to views and configuration; judging it based on 220 isn't really fair". Pick by multiple
choice: "Faster or equal to the best constant".

## The gate text (verbatim; put it word for word in the config `gate_text`, the README and the config test)

Idea 230:
"Idea 230 gate (owner's picks of 2026-11-29, decisions 392, 395 and 397, fixed before any full run). PASS when, on all four real scenes, the arm's median per-view frame time ratio against the best constant stop level of that scene (arm const_best) and the upper end of its 95 % range are at or below 1.015 (faster or equal, within the 1.5 % stopwatch tolerance), and every judged view is at 30 dB or more against the full sort, with the cache lookup and the model's inference time counted inside the frame time. The best constant of a scene is the loosest level of the ladder that keeps every calibration view at 30.5 dB or more, chosen on calibration views only before any timing. Winner 220's arm (stop 0.03) is timed and reported, not a criterion. A quality loss down to the floor and a larger memory use do not fail the arm: both are measured and stated. The benefit the idea claims over a constant, adapting to the view and the scene, is counted and stated. The three arms are judged separately; the idea passes if arm both passes; the other two are reported with their own pass or fail. Holes (wrongly hidden parts) are reported only, never a criterion, but the 30 dB bar is a criterion."

Idea 231: the same text with "Idea 231 gate (owner's picks of 2026-11-29, decisions 394, 395, 396 and 397, fixed
before any full run)", "the arm onion (warm cache)" in place of "the arm", and its last sentence pair replaced by:
"The cold cache reading and the other arms are reported. Holes (wrongly hidden parts) are reported only, never a
criterion, but the 30 dB bar is a criterion." The second baseline of decision 396 (the constant 0.05) is replaced by
`const_best`; `const_t05` is no longer an arm.

## What changes in each flow (the tool needs no change: `stop:<level>` is already an arm spec)

1. `const_best` per scene: after the truth pass on the calibration views, take from the truth file the PSNR of every
   calibration view at every ladder rung; the best constant is the LARGEST rung r such that every calibration view
   has PSNR >= `calib_level_db` (30.5) at rung r (rung 0 always qualifies by the stop guard; if even rung 0 fails,
   stop INCOMPLETE). Record the rung and level per scene in the policy stage's json and in the summary.
2. Arms: add `const_best` (spec `stop:<level of that scene>`, role baseline) and `const_twin` (the same spec, role
   control); both are rendered in the quality pass and timed. `base_t03` and `base_twin` stay timed, role reported.
   The arm spec differs per scene, so the arm list given to the tool is built per scene.
3. Gate rows per judged arm and scene: `median_ratio_vs_const` <= 1.015, `ci_upper_vs_const` <= 1.015,
   `all_views_at_level` == 1 (30 dB). Ratio per timed view = arm time / const_best time on the same view, median over
   the timed views; the 95 % range by the flow's existing seeded resampling routine. The ratio against `base_t03` is
   computed and reported the same way, with no criterion.
4. Validity: `const_twin` / `const_best` picture equal and time within 1.5 % (as `base_twin`). If `const_best` itself
   is under 30 dB on any judged view of a scene, that scene's leg is computed and reported with a plain note and the
   run ends INCOMPLETE for the owner to decide (the constant was not a fair baseline there).
5. The benefit, counted and stated in the summary (not criteria), per scene and for the judged arm: the histogram of
   rungs it used on the judged views; the number of distinct rungs; the share of judged views where its rung is looser
   than `const_best`, equal, tighter; and the count of judged views where `const_best` is under 30 dB while the arm is
   at 30 dB or more. Across scenes: the `const_best` level of each scene (do the scenes need different constants?).
6. Estimates: two more timed arms; raise the timing stage estimates in proportion and keep every limit at twice its
   estimate; correct the stated total.
7. `reported_arms.json`: the gated baseline is `const_best`.
8. Tests: the gate sentences word for word; the arm list and roles; `pick_const_best` on hand-made PSNR tables (all
   pass -> last rung; one calibration view failing at rung 3 -> rung 2; a NaN counts as failing; rung 0 failing ->
   error); the 1.015 thresholds.
9. README: the gate paragraph, the arms table, one sentence of history (the earlier gates: 35 dB against winner 220,
   decision 392; 30 dB, decision 395; for 231 the constant 0.05, decision 396), and the reason in the owner's words.
