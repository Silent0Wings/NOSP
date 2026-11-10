# Goal: settle idea 79's audit entries and make it ready to run

You are the Main Session (orchestrator) in `c:\Users\Gica\Github_Clones\NOSP-`. Work autonomously until the "Done when" section is met. Do not stop to ask: the owner's answers are below.

`.agents/parallel_prompt.md` governs every edit and code implementation in this goal. Read it first and follow its six phases. Where this file is stricter or names an exception, this file wins.

## Scope: exactly these six backlog items in `.ignore/todo/todo.md`

Current work:
- `view-culled-imposter-buckets` and its open sub-item `run-view-culled-imposter-buckets`.

The five todos:
1. `x79-open-meshes-precheck`
2. `x79-calibration-set`
3. `x79-network-arm-design`
4. `x79-far-shell-ray-grid`
5. `x79-audit-minor-findings`

Read before planning:
- `.ignore/implementation/plan_view_culled_imposter_buckets.md`
- `.ignore/audit/audit_2026-11-09_223440.md` and its layer reports `audit_2026-11-09_223440_{code,train,data,infer,model,cpp,gfx}.md`
- `.ignore/owner_decisions.md` round 19
- `playground/PLAYGROUND_RULES.md`
- `playground/79_view_culled_imposter_buckets/README.md`

State of the idea at the time of writing: built, audited (RESULTS AT RISK, 0 S0, 6 S1 confirmed, 1 S1 plausible), compiled once, and never executed. Not even its self-check or unit tests have run. The plan expects FAIL. Do not tune anything to make it pass.

## Owner answers (2026-11-10, by multiple choice; do not re-ask)

| # | Question | Answer |
|---|---|---|
| A1 | Meshes with nothing removable (bunny, dragon_res4) | Reported beside the gate. The gate covers every mesh with removable triangles. |
| A2 | Minimum gated meshes | At least 5 (was 8). |
| A3 | Gated network arm | The exact back-face set plus predicted groups, on view-relative features. |
| A4 | Far views | Cost keeps its 64 x 64 rays. Labels and the hole check use a 64 x 64 grid aimed tightly at the mesh's bounding disc. |
| A5 | What may execute | Compile the tool, unit tests, `--self-check`, tracker lints and the docs generator. No flow stage: no prepare, measure, quick run, collection or training. |
| A6 | Share-aware label | Soft target: the group's measured maximum share of hit rays, clipped to the budget. |
| A7 | Back-face tie rule | Tolerance is max(1 ray, share). Hole counting is unchanged. |
| A8 | Back-face hole above tolerance | Report it and treat that mesh as open (beside the gate). The flow continues. |
| A9 | Cap rejection | Calibration uses only entries whose whole ball is below the cap. Training keeps pose-level rejection. |
| A10 | Label-stage mesh skip | Project from counted work, not wall clock. A skipped mesh is a missing unit and makes the run INCOMPLETE. |
| A11 | Round 19 item 6 choices | Confirmed: 32 directions per shell, 64 label poses, groups of at most 64, and the pre-check, now applying to gated meshes only. |
| A12 | Training recipe | Report calibration-ring AUC and removed fraction per seed, and stop early on the ring. No sweep. |
| A13 | "Culling" columns at far shells | Rename them as tree size (kept triangles, nodes). The per-view normal-cone row stays the only culling comparison. |
| A14 | Model-free arms | Add a nearest labelled entry arm and a thresholded back-face margin arm, reported only and outside the gate. |
| A15 | End of goal | One commit of idea 79 at the end (Step 7). This is a named exception to the git ban, for the Main Session only. |

## Step 1: reserve and record

1. Re-read the lines you will change, because another session writes to these files. On each item you take, add both `[currently being worked on , avoid edits ]` right after the checkbox and `[task occupied by [<your session id>]]`.
2. Skip any item another session has already marked.
3. Write A1 to A15 as the next free round in `.ignore/owner_decisions.md` (23 was the highest when this was written), stating that it amends round 19 before any run. Do not rewrite round 19. Remove the `[ambigious] [need revision]` marks in the plan that A11 settles.
4. Rewrite the gate sentence for A1, A2, A3 and A4 so the new text is identical in plan section 2, `GATE` in `scripts/run_flow.py`, and the README. Round 19's "on the same views and rays" no longer holds for holes: state that cost and holes use the same views, and that holes use the tight grid.
5. Update plan sections 2 to 5 and 12. This includes the audit's correction to sections 5 and 12: no calibration entry serves a cap view.

## Step 2: freeze the contract (Main Session only)

Edit `cpp/src/x79_contract.hpp` for A3, A4 and, if the tool must compute it, the margin arm of A14. Copy the new signatures into plan section 12. Workers receive them verbatim and may not change them.

## Step 3: fan out by file, not by todo

The five todos share files, so lanes follow files. Give each finding to the lane that owns the file named in its Evidence line. A finding that needs two lanes is split, with the interface stated in both briefs. All paths are under `playground/79_view_culled_imposter_buckets/`.

| Lane | Exclusive files | Main content |
|---|---|---|
| L1 | `scripts/bucket_core.py`, `tests/test_bucket_core.py` | A9 calibration per shell, rig-relative, whole balls, minimum traced count ([DATA-01], [TRAIN-02], [DATA-02], [TRAIN-06], [DATA-03]); `tau = inf` surfaced as a calibration failure ([CODE-02]); [MODEL-04]; [TRAIN-03]; A6 label ([TRAIN-01]); A3 features ([MODEL-02], [MODEL-05]); A14 arm masks |
| L2 | `scripts/train_masks.py`, `tests/test_train_masks.py` | A6 soft target; A12 ring metrics and early stopping ([TRAIN-05], [MODEL-03]) |
| L3 | `scripts/run_flow.py`, `configs/buckets.json`, new `tests/test_run_flow.py` | A1, A2, A8, A11 gate and pre-check; a closed `quick_mesh` (use `.ignore/benchmark_results/occ_split_g1/occ_split_audit.md`); A7 ([GFX-03]); A10 ([INFER-01]); A13 ([INFER-02]); [CODE-04], [INFER-03] to [INFER-05], [INFER-L1]; A14 reported rows |
| L4 | `cpp/src/x79_measure.cpp`, `cpp/src/x79_removal.cpp` | A3 arm ([MODEL-01]); A4 hole rays ([GFX-02]); findings cited in these files |
| L5 | `cpp/src/x79_labels.cpp`, `cpp/src/nosp_x79_buckets.cpp` | A4 label rays and CLI flags; findings cited in these files |
| L6 | `cpp/src/x79_bucket.cpp`, `cpp/src/x79_selfcheck.cpp`, `cpp/src/x79_groups.cpp`, `cpp/src/x79_topology.cpp` | Covering radius ([CODE-03], [GFX-04]); a self-check of the hole path ([CODE-01]) and of a ray through a shared edge; findings cited in these files |

Main Session keeps: `x79_contract.hpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `run_all.bat`, the README, the plan, `owner_decisions.md`, `catalog.json` and every tracker file.

`x79-audit-minor-findings` also covers the S3 notes: [CODE-05], [CODE-06], [CODE-07], [TRAIN-07], [TRAIN-08], [DATA-05], [INFER-06], [INFER-07], [CPP-04], [CPP-05], [GFX-06]. Each is fixed or closed with a reason. [CPP-H1] is settled by the parity check in a later flow run, so leave it open.

Dispatch up to 6 workers, one per lane that has work, with Agent `model: haiku`, `effort: medium`. Every brief contains:
- the exact findings, the owner answers that apply, the frozen signatures, and the layer-report paths to read
- the allow-list of its files, stated as the whole write set; a worker that needs another path stops and reports
- the build-prohibition notice and the git-ban notice from `parallel_prompt.md` Phase 2, word for word
- no python, no scripts, no binaries, and no background shells left open
- a budget of 40 tool rounds, with a first file edit by round 20
- searches stay inside the repo, never a whole drive and never `tools/training/.venv`
- the NOSP invariants: no heap allocation in per-frame paths, `nosp::*` namespaces, and no fake data or formula labels (rule 9)

Probe workers. A worker past its budget, or with no file progress across two probes, is stopped and re-briefed narrower.

## Step 4: harvest and audit

1. Run `git status --porcelain` and attribute every changed path to a lane or to yourself. Paths from ideas 80 to 84 and their tracker lines belong to another session: leave them alone and do not report them as unattributed.
2. Dispatch one read-only auditor with Agent `model: fable`, `effort: medium`, using the checklist and verdict schema in `parallel_prompt.md` Phase 4. Also ask it to confirm that:
   - A1 to A15 are each implemented as written
   - each finding in the five entries is fixed or closed with a reason
   - the gate sentence matches in all places
   - no calibration entry serves a cap view
   - nothing tunes toward a pass
3. On REVISE, send the findings back to the owning lane. Allow at most two revise rounds, then record what remains in the backlog.

## Step 5: execute only what A5 allows

Main Session only, one at a time, in this order. Stop at the first failure and fix it:
1. `cpp/build_tool.bat`, building into `build-variants/x79`.
2. Idea 79's `tests/` using `tools/training/.venv/Scripts/python.exe -m pytest`, in sequence.
3. The tool's `--self-check` (RUN-04).

Do not run `--mode prepare`, `--mode labels`, `--mode measure`, `run_all.bat` or `train_masks.py` as a job. If this step passes, it is the local verification for the commit. Skip the GitHub CI check.

## Step 6: synchronise (Main Session only)

- Tick an item only when its "Done when" line is literally met, and replace its tags with `[completed by [<your session id>]]`. Otherwise remove the tags and add one line saying what is left.
- `x79-far-shell-ray-grid` needs the hit-ray count from a measure run, and A5 bars one. It stays open with the rule declared and RUN-02 named as what is left.
- `run-view-culled-imposter-buckets` stays open and HIGH PRIORITY. Update its text to the exact remaining commands and an estimated time, and remove "Settle the four audit entries below first".
- RUN-01, RUN-02 and RUN-03 stay listed as deferred.
- Update the plan status, `doc/ideas/catalog.json` if the purpose or backlog keys changed, and the README text outside the card. Regenerate with `tools/training/.venv/Scripts/python.exe -B tools/docs/build_ideas_docs.py`, run `tests/lint/test_todo_tick_consistency.py`, and update the critical-path graph if entries closed.
- Anything found and not fixed goes into `.agents/todo.md`. Any off-target improvement gets a `⭐ SIDE BENEFIT:` line and a row in `.ignore/implementation/secondary_benefits_findings.md`.

## Step 7: one commit (A15, Main Session only)

Commit only if the auditor's last verdict is PASS and every command in Step 5 exited 0. Otherwise leave everything uncommitted and say why.

- Commit on master, as with idea 79's first commit.
- Stage `playground/79_view_culled_imposter_buckets/`, the idea 79 plan, this goal file and any new audit report in full. Never stage `playground/_output/` paths of other ideas or anything of ideas 80 to 84.
- The shared files (`.ignore/owner_decisions.md`, `.ignore/todo/todo.md`, `doc/ideas/catalog.json`, `doc/ideas/README.md`, `.agents/AGENTS.md`) hold another session's uncommitted lines. Stage only idea 79's lines with `git apply --cached --unidiff-zero` and a patch written with the file-write tool. Then confirm with `git diff --cached` that no other session's line is included.
- The message is a title only, with no body and no co-author line: `playground: idea 79 audit findings fixed and owner round applied, run still open`.
- Do not push.

## Decisions you meet on the way

For anything not covered here that does not change a gate, arm, mesh set, budget or seed: take the conservative option, mark it `[ambigious] [need revision]` in the plan, and continue. For doubts about training, loss functions or C++ optimisation, search the web first. Anything that would change a declared gate, arm, mesh set, budget or seed beyond A1 to A15 is left open for the owner and recorded in the backlog.

## Hard limits

- Write only to `playground/79_view_culled_imposter_buckets/`, the idea 79 plan, this goal's owner round, idea 79's backlog lines and the generated docs. Never edit `_shared`, the engine or any other idea.
- `root-bvh-practical` and ideas 80 to 84 belong to another session.
- Workers run no git command that changes anything. The only mutating git commands in this goal are the Main Session's in Step 7.
- Never run anything beyond A5. The owner has objected strongly to unapproved runs.
- At most 20 subagents at once. Stop background shells, and check for leftovers at the end.

## Done when

All six items are ticked or carry a one-line statement of what is left, the auditor's last verdict is recorded, Step 7 has committed or stated why not, and no reservation tag of yours remains on an unfinished item.

End with one reply in Situation, Task, Action, Result form:
- Start with anything not verified, naming each step that was skipped.
- Give the state of each of the six items, the audit verdict, which commands really ran with their exit codes, and the commit hash if there is one.
- List anything still needing the owner.
