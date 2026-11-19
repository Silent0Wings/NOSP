# Graduation record: 56_classifier_vs_sah

- **Graduated:** 2026-11-08, from commit `94ff17ef0e3882383c6c583c989732fcdea01dff`
- **Verdict:** PASS 3/3, full run finished 2026-11-06T17:24:54+00:00
- **verdict.json sha256:** `ed5dcd79d34cc3914c3fb895226ec91e5de6ff8d732e0bfb368996bd85e4d056`
- **Integrity at graduation:** REVIEW: no-fake-data: 1 grandfathered rule-9 hit(s) in imported tools module(s): return np.random.default_rng(self.seed).permutation(n)
- **Confirmed by:** `62_classifier_rejittered_rays` (`winning_ideas/62_classifier_rejittered_rays/`)
- **Evidence:** Full run PASS 3/3 on the label grid. Confirmed by idea 62 on re-jittered rays (jitter seeds 1-4 pooled): classifier / SAH 0.99467, 0.99637, 0.99777 with CI upper bounds 0.99549, 0.99723, 0.99893, every seed below 1.
- **Runs with:** `playground/51_cost_model_distillation/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every seed: on the held-out unseen directions, pooled classifier cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1, and the upper bound of the same CI on pooled classifier cost / pooled best-constant cost < 1

**Detail:** every seed must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1 and ratio_vs_constant_ci_upper < 1: 3/3 pass; classifier / SAH: cap_holdout/1337 0.9946; cap_holdout/7 0.9964; cap_holdout/42 0.9977; interleaved/1337 0.9892; interleaved/7 0.9894; interleaved/42 0.9892; A fixed plane clears the same test here: best constant cell / SAH is below 1 and so is its CI's upper bound. So the gate also requires classifier / constant below 1 at its CI's upper bound. Gate confirmed by the owner on 2026-11-06, before any full run

## This is a frozen record

`winning_ideas/56_classifier_vs_sah/` and `winning_ideas/_output/56_classifier_vs_sah/full/` are byte copies of `playground/56_classifier_vs_sah/` and `playground/_output/56_classifier_vs_sah/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/56_classifier_vs_sah/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
