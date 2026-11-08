# Graduation record: 62_classifier_rejittered_rays

- **Graduated:** 2026-11-08, from commit `94ff17ef0e3882383c6c583c989732fcdea01dff`
- **Verdict:** PASS 3/3, full run finished 2026-11-07T22:25:25+00:00
- **verdict.json sha256:** `7a4c6b98996db9fc6253a3a1b702c997656493197d337efc364abab7783bc76f`
- **Integrity at graduation:** REVIEW: no-fake-data: 1 grandfathered rule-9 hit(s) in imported tools module(s): return np.random.default_rng(self.seed).permutation(n)
- **Confirms:** `56_classifier_vs_sah` (`winning_ideas/56_classifier_vs_sah/`)
- **Evidence:** Confirms idea 56 with its thresholds and quantifier on re-jittered rays: classifier / SAH 0.99467, 0.99637, 0.99777 (CI upper 0.99549, 0.99723, 0.99893) and classifier / constant CI upper 0.99605, 0.99777, 0.99943, every seed below 1. Reads idea 56's models and picks.
- **Runs with:** `playground/56_classifier_vs_sah/`, `playground/51_cost_model_distillation/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every seed of idea 56's cap_holdout split, on ray grids with jitter seeds 1-4 pooled: pooled classifier cost / pooled SAH cost < 1, the upper bound of its 95 % bootstrap CI < 1, and the upper bound of the same CI on pooled classifier / pooled best-constant cost < 1

**Detail:** every seed must satisfy ratio_vs_sah < 1 and ratio_vs_sah_ci_upper < 1 and ratio_vs_constant_ci_upper < 1: 3/3 pass; re-jittered classifier / SAH: 1337 0.99467; 7 0.99637; 42 0.99777. Gate declared 2026-11-07 under owner round 7 (owner_decisions.md, 'Round 7 confirmation-idea gates' item 4), before any code or run

## This is a frozen record

`winning_ideas/62_classifier_rejittered_rays/` and `winning_ideas/_output/62_classifier_rejittered_rays/full/` are byte copies of `playground/62_classifier_rejittered_rays/` and `playground/_output/62_classifier_rejittered_rays/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/62_classifier_rejittered_rays/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
