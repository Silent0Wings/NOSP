# Graduation record: 14_per_view_structure_selection

- **Graduated:** 2026-11-08, from commit `94ff17ef0e3882383c6c583c989732fcdea01dff`
- **Verdict:** PASS 9/11, full run finished 2026-11-07T20:39:10+00:00
- **verdict.json sha256:** `462b67a3c7c143bd43849a0c7cc66d051a43aa826006ae9d9a57a90f92132a7c`
- **Integrity at graduation:** OK
- **Evidence:** Re-run 2026-11-07 PASS 9/11 (view-dependence index 0.3955, oracle gain 5.693 %). Its gate is structural (at least 7 of 10 applicable entrants Ok and the report written), so it needed no confirmation idea (owner round 7 item 7). The oracle gain is in-sample: it picks the best structure per view after counting them all.
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** G1: at least 7 of the 10 applicable entrants (every entrant except quadtree) have status Ok in the sidecar entrant table; G2: the report is written with a view-dependence index. PASS when both hold; the index value itself is a finding, not a pass/fail.

**Detail:** at least 7 applicable entrant must satisfy ok >= 1 (required: report): 9/11 pass; view-dependence index 0.3955 (finding, not gated)

## This is a frozen record

`winning_ideas/14_per_view_structure_selection/` and `winning_ideas/_output/14_per_view_structure_selection/full/` are byte copies of `playground/14_per_view_structure_selection/` and `playground/_output/14_per_view_structure_selection/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/14_per_view_structure_selection/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.
