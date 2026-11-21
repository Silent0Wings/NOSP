# Playground Rules

Binding for every folder under `playground/`. A flow that breaks a rule is not
finished, whatever its numbers say.

## 1. One folder per idea

`playground/NN_idea_name/` holds exactly one end-to-end idea:

```
run_all.bat            the only entry point
README.md              idea, status, latest result
scripts/run_flow.py    a Pipeline declaration (rule 8)
configs/               idea-specific configs
```

Outputs live outside the code folder under `playground/_output/<idea_name>/<mode>/` (`full/` or `quick/`), with one numbered folder per stage (`01_dataset/`, `02_audit/`, `03_train/`, `04_export/`, `05_eval/`, `06_summary/`, ...), plus `verdict.json` and `state.json` at the `<mode>/` root.

Shared engine code (`src/`, `include/nosp/`, `tools/training/`, `build/bin`)
is used in place, never copied in. Shared flow helpers live in `_shared/`.

## 2. `run_all.bat` must return the decision as its exit code

| Exit | Verdict | Meaning |
|---:|---|---|
| **0** | `PASS` | flow completed and the idea **passed** its gate |
| **4** | `FAIL` | flow completed and the idea **failed** its gate (a valid result, not a crash) |
| **3** | `INCOMPLETE` / `NOT_IMPLEMENTED` | flow is not (fully) implemented; no gate decision exists |
| **1** | `ERROR` | a step crashed; no gate decision exists |
| **2** | — | environment missing (no build / no venv); `_shared/env.bat` stops before the flow |

Never exit 0 just because the flow ran to the end. Exit 0 means PASS, nothing else.

## 3. Every run writes `verdict.json`

Full runs write `_output/<idea>/full/verdict.json`; quick runs write
`_output/<idea>/quick/verdict.json` (so a smoke run never overwrites a result).
Written for exits 0, 1, 3 and 4 (exit 2 happens before the flow starts).
Flows built on the pipeline engine (rule 8) get this for free, including an
`ERROR` verdict when a stage crashes.

```json
{
  "idea": "01_axis_split_model1",
  "verdict": "FAIL",
  "exit_code": 4,
  "gate": "M2: mean eta >= 0.85 on every seed x split",
  "passed": 0,
  "total": 6,
  "key_metrics": {"meanEta_interleaved": -3.88, "meanEta_cap_holdout": -2.84},
  "mode": "full",
  "dataset": "...",
  "report": "reports/m2_gate_summary.md",
  "detail": "free text",
  "finished_utc": "2026-10-09T12:00:00+00:00"
}
```

`verdict` is one of `PASS`, `FAIL`, `INCOMPLETE`, `NOT_IMPLEMENTED`, `ERROR`.
`exit_code` always equals the `run_all.bat` exit code.

## 4. Every idea declares its gate before it has results

The gate (`"gate"` above) is fixed in the idea's README before the first full
run and does not move to fit the result. A pre-check such as a headroom audit
may end the flow early with `FAIL` when it says there is nothing to learn.

## 5. `--quick` is a smoke test, never a verdict

`run_all.bat --quick` must work and must write `"mode": "quick"`. Quick runs
prove the wiring; only `"mode": "full"` results go into READMEs and `todo.md`.

## 6. Compare

`playground/compare_all.bat` reads every idea's
`_output/<idea>/full/verdict.json` and `quick/verdict.json` and
prints one table (idea, verdict, passed/total, key metrics, mode, age).
`compare_all.bat --run [args]` runs every `run_all.bat` first (args such as
`--quick` are forwarded). Its exit code is 1 if any idea reports `ERROR`,
else 0.

## 7. Backlog link

Each idea's `todo.md` entry carries `**Playground:** \`playground/NN_.../\``;
work for that entry happens in that folder.

## 8. Build flows on the shared pipeline engine

`scripts/run_flow.py` declares a `pipeline.Pipeline` (see
`01_axis_split_model1/scripts/run_flow.py`); do not hand-write a flow loop.

```python
PIPE = Pipeline(IDEA, gate="...",
                params=Params(common={...}, full={...}, quick={...}),
                stages=[S.datagen(), S.headroom_audit(), ..., S.m2_summary(0.85, splits)])
if __name__ == "__main__":
    PIPE.main()
```

- **Declare the gate twice, decide once.** Next to the free-text `gate=...`,
  pass `gate_spec=GateSpec(...)` (`_shared/gate_spec.py`): the quantifier over
  the gate's units, the measured criteria, and `quantifier_phrase`, a verbatim
  quote of the gate sentence that names those units. The deciding stage
  returns `ctx.decide_gate(GATE_SPEC.evaluate(rows))`. A direct `ctx.decide(...)`
  is rejected by the integrity check (rule 10). Where the free text and old
  decision code disagreed, the declared text won (2026-10-10: ideas 11, 15, 16, 17).
- **Reuse stages from `_shared/stages.py`** (`datagen`, `headroom_audit`,
  `train_model1`, `export_predictions`, `nosp_eval`, `m2_summary`,
  `run_script`, `not_implemented`). A new stage is a function
  `fn(ctx) -> dict` wrapped in `Stage(name, fn)`; if it is useful to more
  than one idea, add it to `stages.py` instead of the idea folder.
- **Exactly one stage decides** the verdict by returning `ctx.decide(...)`.
  A stage may end the flow early with `raise GateFailed(...)` (FAIL, e.g.
  nothing to learn) or `raise Incomplete(...)` (INCOMPLETE).
- **Unimplemented steps are declared**, as `S.not_implemented(name, what)`,
  so the flow shows its full shape and stops with INCOMPLETE where it ends.
- **Resume is automatic:** a stage that finished in an earlier run with the
  same parameters **and the same code** (sha256 of the idea's `scripts/` and of
  `_shared/*.py`) is skipped (`_output/<idea>/<mode>/state.json`); changing any
  parameter or any flow code re-runs everything. (Resuming outputs made by
  older code is how replaced fake stages republished their numbers.) Flags every flow gets:
  `--quick`, `--dataset P`, `--from STAGE`, `--only STAGE` (developer mode,
  leaves verdict.json untouched), `--force`, `--list`, `--describe-gate`.
- **Datasets are shared:** `S.datagen()` caches by parameters in
  `playground/_cache/datasets/`, so ideas with the same datagen settings
  generate once.

## 9. Fake data is FORBIDDEN

Every number that reaches a gate, a report, `verdict.json`, a README or
`todo.md` must be **measured**: produced by building the real structure and
tracing real rays (the C++ tools in `build/bin`), or by running the real
trained model. No exceptions.

Forbidden, whatever the comment says it "models":
- **Invented costs or gains**: hard-coded constants or formulas standing in
  for a measurement (e.g. `near_advantage = np.where(..., 2.8, 1.1)`).
- **Simulated model output**: deriving "model cost" from the oracle plus
  noise (e.g. `opt + (sah - opt) * (0.09 + 0.05 * np.random.randn(n))`)
  instead of evaluating the model's own predictions.
- **Formula labels**: training targets computed from a rule (e.g.
  `clip(radius * 2)`) instead of measured optima.
- **Random fallbacks**: `np.random` predictions when a dependency (torch,
  a binary) is missing. A missing dependency is exit 2 or `Incomplete`
  (exit 3), never a result.
- **Decorative training**: training a model whose predictions are never fed
  into the evaluation.

If a step cannot be measured yet, declare it with `S.not_implemented(...)`
and let the flow end INCOMPLETE (exit 3). An honest INCOMPLETE is always
better than a PASS or FAIL built on fake data. A flow that breaks this rule
is invalid: its verdict is void and must be marked as such in its README and
`todo.md` until the flow is rebuilt on measured data.

## 10. A verdict counts only with integrity OK

A flow must not certify itself. `playground/check_integrity.bat` (one checker,
`_shared/integrity.py`, the same for every idea, outside every idea folder)
reports per idea, each check OK / BROKEN / REVIEW / N/A with file:line evidence:

| Check | BROKEN when |
|---|---|
| `no-fake-data` | any rule-9 pattern in `scripts/*.py` (shared with the `playground_rule9_lint` CTest), including a trained model whose outputs nothing reads |
| `launcher` | `run_all.bat` has `%errorlevel%` inside a `( )` block, does not call the checker before the flow, or does not return the flow's exit code |
| `exit-code-propagates` | the launcher, run in a scratch copy against stub flows, does not return 0/1/3/4 as given, or 3 without a flow |
| `verdict-matches-gate` | a direct `ctx.decide(...)`, a deciding flow without a `GateSpec`, or a spec whose quantifier contradicts the quoted gate sentence |
| `verdict-is-legitimate` | the full `verdict.json` is not `mode: full`, has no `provenance`, was produced by older flow/shared code or by stages resumed from older code, used a binary that has since changed, has fewer unit rows than the spec requires, or claims a model-scored gate without recorded predictions |
| `verdict-is-not-trivial` | never BROKEN: REVIEW when the baseline is undeclared or nested in the model's choices, or the sample is small |

- Every `run_all.bat` calls `check_integrity.bat --static --write-verdict` first;
  a BROKEN idea ends with exit 1 and an `ERROR` verdict naming the reason, and
  never reaches its gate.
- `compare_all.bat` runs the full check and shows a PASS/FAIL of a BROKEN idea
  as `UNTRUSTED (...)`; its exit code is 1 while any idea is BROKEN.
- A verdict written before 2026-10-10 has no provenance and is BROKEN ("cannot
  verify") until the flow is re-run.
- Every executable a flow runs is a verdict input, and that includes CTest
  executables. Ideas 11 and 12 run `nosp_mesh_chunk_layout_tests` and
  `nosp_frustum_cell_layout_tests` as stages. Adding a test case to either
  source changes that binary (even a comment shifts the `__LINE__` its checks
  embed), so the verdict becomes BROKEN until the idea is re-run. Put unrelated
  tests in another test file. To see which verdicts record a binary, grep
  `playground/_output/*/full/verdict.json` for its name.

## 11. Winners graduate to `winning_ideas/`

An idea graduates when its full run is a clean PASS: every cost counted, a
VALID hardware record, integrity not BROKEN, and no reported arm faster than
the gated one. A clean PASS is graduated at once, as it is, and the owner is
told afterwards (owner, 2026-11-18, owner_decisions item 122; this replaces
the wait for a confirmation idea of round 7). A PASS that is not clean is
reported to the owner first. A graduated idea is frozen: anything further is
a new variant in its own folder (section 13).

- Graduate with `tools/docs/graduate_idea.py <idea> --evidence "..."`. It
  copies `playground/<idea>/` to `winning_ideas/<idea>/` and the full run to
  `winning_ideas/_output/<idea>/full/`, with every CSV and log. It writes
  `GRADUATION.md` and `MANIFEST.sha256` there, and leaves
  `playground/<idea>/GRADUATED.md` in the source.
- Add `"graduated": "winning_ideas/<idea>/"` to the idea's entry in
  `doc/ideas/catalog.json`, then regenerate the docs.
- The copy is frozen. Never edit it, build its `cpp/` or run it. The idea stays
  runnable in `playground/`, and a later re-run there does not change the copy.
- `tests/lint/test_winning_ideas.py` (CTest `winning_ideas_lint`) fails when a
  copy no longer matches its manifest, or when the catalog and the folder
  disagree.

## 12. Every idea is wired into the idea graph

Every new idea, and every variant of an existing idea, is a node in the idea
lineage graph (`doc/ideas/LINEAGE.md`, `doc/ideas/lineage.json`,
`doc/ideas/lineage.puml`) before its folder is committed (owner 2026-11-15).

- A **variant** names its parent in the first words of its catalog one-line
  description, for example `Idea 99 rebuilt so ...` or `Idea 96's ... with ...`.
  An idea may have **more than one parent** (owner 2026-11-15): every earlier
  idea named in the one-line description is a parent, the first being the main
  line (`Ideas 71 and 131 combined: ...`). Ideas it only reuses go in the
  abstract, not the one-line description (they become builds-on links).
- A **root** (a new question) names no earlier idea in its one-line
  description, and its plan says it is a root.
- After adding the catalog entry, run
  `tools/training/.venv/Scripts/python.exe -B tools/docs/build_idea_lineage.py`
  and commit the three graph files with the idea. Check the new node's
  `parent` in `lineage.json`; if the text rule picked the wrong parent, fix the
  catalog wording, never the generated files.
- `tests/lint/test_idea_lineage.py` fails when the graph is stale, when a
  catalog idea is missing from it, or when a parent link points to a later
  idea.

## 13. Winning ideas are frozen

WINNING IDEAS ARE FROZEN (owner rule, 2026-11-17): never change a winning idea (anything under `winning_ideas/`, a graduated idea's playground folder, or an idea recorded as a win, e.g. 125, 145): no edit, rebuild, re-pin or re-run of its code, config, tool or recorded output, unless the owner confirms through a multiple-choice question: "Are you sure you want to change winning idea <id>?" with the options [yes] [no] [create a variant winning idea instead] [other]. No answer is NOT a yes. Improvements go in a new variant folder. Reading and copying from a winner are allowed. Subagents get this rule in their brief.

## 14. Network work runs on the GPU

Owner, 2026-11-18 (owner_decisions item 123): no CPU training; train on the
GPU. The rule covers every stage of a flow that trains or evaluates a
network, timed or not: labels, anchors, envelopes, tables, guards, training.

- Training uses `playground/_shared/gpu_train.py` (`resolve_device()`): CUDA,
  or a loud error. The CPU is allowed only with `NOSP_ALLOW_CPU_TRAIN=1`
  (unit tests) and is recorded.
- Build-time inference over many poses runs on the GPU in large batches. Its
  answers are checked equal to the CPU path's on a sample.
- Before a full run is queued, the pre-check lists every stage that runs a
  network: network rows (poses x rows per pose x meshes x seeds), device, and
  a time estimate scaled from the quick run. A stage over about 30 min is
  fixed before the run, not after.
- The device, GPU name and seconds per network are written to the stage's
  output.
- Winners are not changed for this (section 13). An idea that already has a
  full-run verdict keeps it; the rule applies to runs from 2026-11-18 on.

Run-time inference (owner, 2026-11-18, owner_decisions item 124). A network
runs on the GPU when:

- its answer is used by work done on the GPU: the model then lives on the GPU
  (a compute pass, weights in a GPU buffer) and the two interact there
  directly; nothing is read back to the CPU in the timed path;
- the inference is live (during the run): always;
- the inference is expensive.

Global rule (owner, 2026-11-18, his words: "if work is done by cpu then
inference is at cpu , unless the network is too large then we infere form
gpu"): inference runs where its answer is used. Work done on the CPU (tree
building, ray walks, structure choice): the network runs on the CPU, in
native code, counted in the gate. It moves to the GPU only when the GPU
wins drastically with everything counted: GPU inference + the wait for the
answer + the hand-off overhead must be clearly below the CPU inference time
(owner: "if [ gpu inference + wait + overhead ] is faster than cpu
inference then we go with gpu for a cpu intended work"; "gpu inference is
for when it drastically wins or when the work is already being done in
gpu"). When in doubt, measure both paths and record the two numbers. Work
done on the GPU: the network runs on the GPU as above. Training is on the
GPU in every case.

A CPU inference path is declared in the idea's config as
`"cpu_network_work": [{"where": ..., "why": ...}]` and in its README, and the
owner confirms it. Both sides of a gate use the same device path, and every
cost of the method is inside the gated time.

No CPU training, ever (owner, 2026-11-18). Three guards enforce it:

- `tests/lint/test_no_cpu_network_work.py` fails when an idea adds CPU network
  work without a declared reason;
- the run queue (`tools/runq/lanes.py`) refuses to start an idea with
  undeclared CPU network work, baseline or not, and refuses to start at all
  when `NOSP_ALLOW_CPU_TRAIN` is set;
- a new idea's flow ends BLOCKED, never PASS or FAIL, when a network stage is
  not on CUDA (`scripts/cpu_network_rule.py` in ideas 149 and later).

An idea with no room to win is put to rest, not run (owner, 2026-11-18): the
pre-check states the room in %; under about 2 % it is not queued.

Quick runs first (owner, 2026-11-18). No full run starts before the quick run
of that idea has been run and audited: wiring, time per stage, the estimate
for the full run, CPU network work, cache hit rates, the room to win. When
several ideas wait, all their quick runs are done and audited first, and the
owner gets one table before any long run is spent.

## 15. Working rules that were only spoken until 2026-11-18

The workflow handbook (`doc/workflow/`) found these rules in use but written
in no file of the repository. They are rules.

- Stop means stop. When the owner says stop, all work stops and his question
  is answered before anything else. Work cut off by a stop is listed and
  re-queued afterwards, not silently dropped.
- Record in the same turn. What the owner says is written into
  `.ignore/todo/todo.md` and `.ignore/todo/queue.md` in the turn he says it.
  Every task is a todo entry and a queue line with the same id.
- Strong baseline. A gate compares against the strongest reasonable baseline,
  timed the same way and on the same device path as the method (same warm-up,
  views and timer). A weak or untimed baseline makes a PASS unearned.
- Every cost inside the gate: inference, lookup, cache upkeep, hand-off, draw.
- Holes (wrongly hidden parts) are counted and reported, never a pass or fail
  criterion.
- Commit rules. Title only: no body, no co-author line. Never during a timed
  run. Commit and push after each recorded verdict and after each merged
  build wave. No file over 100 MB in a commit. Only the main session commits;
  workers run no git command that changes anything.
- Timed-run quiet. While a run is timing: no session turns, commits, workers
  or file changes, except small edits to the todo and queue files with no git
  command. The preview server is stopped first. A silent watcher reports the
  end, an audit pause or a stall.
- An INVALID hardware record never yields a clean PASS; such a PASS is
  reported to the owner first (section 11).
- The owner's own: the power plan, GPU clocks and driver settings (recorded,
  never changed); logins, deploys and publishing; changing a winner;
  declaring a gate; accepting a CPU inference path; resting or reviving an
  idea.
- Questions go to the owner by multiple choice, the recommended option first.
  No answer means the recommended option, except for anything that touches a
  winner, where no answer is not a yes.
- Workers: one worker per folder, never shared code, the engine, winners,
  the catalog, the todo or the queue. A worker's report is a claim: the main
  session re-runs the tests and checks the numbers before merging.

Enforcement today: the commit, quiet and stop rules are manual; the handbook's
open points list which rules still have no guard.

## 16. Unattended work (owner, 2026-11-18, owner_decisions item 129)

- `.ignore/todo/queue.md` is the lifeline: it is updated at the end of every
  step, before the next one starts.
- A decision that is the owner's is never taken and never blocks: it goes to
  `.ignore/todo/owner_inbox.md` with the facts, the options and a
  recommendation; the item is marked "waits for owner" in the queue file and
  work continues with the next item that does not depend on it.
- `.ignore/todo/status_log.md` gets an entry after every verdict and at
  least every 6 hours: what ran, results in %, what runs, what waits.
- Standard gate. For an idea built while the owner is away the main session
  may declare this gate and no other: the idea's whole frame time is below
  its strongest baseline and below the plain whole-mesh draw, on every mesh
  size, worst of 3 seeds, the confidence range's upper end below 1, every
  cost inside the timed number, the baseline on the same device path, holes
  reported only. A gate that does not fit waits for the owner.
- A full run is started only when its estimate is 3 hours or less. A run
  that passes 150 % of its estimate is stopped, recorded and parked.
- A PASS graduates by itself only when it is clean (section 11) AND its gate
  was declared by the owner or is the standard gate. Otherwise it is parked.
- Each new winner gets its interactive page (not published).
- If the usage budget runs low: runs, records and commits first; workers one
  at a time; new builds wait.

## 17. Rules added by the owner on 2026-11-18, evening (owner_decisions items 138-140)

- **Sibling winner.** A full-run PASS whose only faster reported arm is another variant of the same idea family that is itself a
  winner graduates at once; the owner is told afterwards. A faster arm that is not a winner still goes to him first (extends section 11).
- **Frozen, not graduated.** Ideas 23, 24, 98, 100 and 108 (recorded PASS, never graduated) are treated as winners: no edit, no
  rebuild, no re-pin, no re-run. They are not copied to `winning_ideas/` until the owner reviews each (extends section 13).
- **Standard gate for new ideas.** Every new idea born from the owner's answers of 2026-11-18 carries the standard gate of section 16
  without asking again, once its pre-check shows room and its quick run is audited. A measurement (for example the jumpy-camera test of
  idea 149) has no pass or fail. Anything that does not fit the standard gate goes to the owner.
- **Order of unattended work.** Records and docs; read-only audits and pre-checks; builds only where a pre-check shows room; quick runs,
  each audited; full runs in one quiet block; a page for each new winner. When workers are short: the configurable onion and the 149 line
  first, the older topics after.
- **Tuning.** A tuned method (the configurable onion) is tuned on views that are not the gate's held-out views, the settings are frozen
  before the verdict, and the tuning target is the whole frame time with every cost counted.
- **Limits.** A full run is estimated at 3 hours at most and stopped at 150 % of its estimate; longer ones wait for the owner.
- **Small gains.** Work that costs a few microseconds on the CPU is not moved to the GPU: one compute pass costs about 6 microseconds on
  these meshes whatever it computes (the finding of idea 161's pre-check).
- **Stopping.** Unattended work stops only when every queue item is run, at rest, or waiting for the owner.
- **Worker budget (owner, 2026-11-18 22:53).** The daily budget of 50 small-model workers is a guide, not a hard limit; it may be exceeded when
  the work needs it. Unchanged: no workers while a run is timing, at most 20 at once.
- **Foreign tools during a run.** A git client left open (GitHub Desktop) starts `git` by itself and makes a run's hardware record INVALID;
  the main session cannot close the owner's applications, so it says so in the inbox.
- **Winners as of 2026-11-19.** `winning_ideas/` holds 09, 14, 47, 56, 59, 61, 62, 75, 81, 125, 145, 146, 147, 149, 157, 160 and 162. All are frozen with their playground
  folders and outputs. Ideas 160, 163 and 165 call idea 149's tool by its pinned sha256; a change to that tool is a new variant.
- **A resume is not a re-run.** To time an idea again, start its flow from the timing stage and check the timing files' dates; a queued run that only resumes finished
  stages proves nothing, whatever the queue's hardware mark says.
- **A verdict's code stays as it ran.** Between a full run and the owner's decision on it, the idea's code, config and tool are not edited (not even to fix its estimate
  stage): the fix goes into a later variant or waits for the decision.
- **Reported arms (2026-11-19).** A new idea's flow writes `reported_arms.json` into its run folder through `tools/runq/reported_arms.py`: the gated arm and every other
  arm timed on the gate's views, with its cost against the gated arm and whether it is a real method. `tools/runq/graduate_if_clean.py` reads it to decide "no faster
  reported arm". For a run without the file the main session answers that question from the gate summary and writes the evidence into the graduation record.
- **Estimates are written down.** Before a full run starts, its estimate is written into `queue.md`, however short the run.
- **Views per verdict (owner, 2026-11-19).** On the 9 merged meshes a verdict rests on 108 held-out views per mesh (972 in all). That is the accepted standard; a new idea
  declares it in its gate, so the integrity check's default of 256 does not print a review note for it. Winners keep their note; nothing is re-run.
- **Load rule stays strict (owner, 2026-11-19).** Any load sample over the limit makes a hardware record invalid; such a pass waits for the owner or is re-run quietly.
- **Shared code (owner, 2026-11-19).** A change to `playground/_shared` is prepared as a patch with tests under `.ignore/patches/` and shown to the owner before it is
  applied, one change at a time.
- **Quick runs have a steady control (owner, 2026-11-19).** A quick run times enough views (about 36 on one real mesh) that its control meets the same limits as a full
  run. A quick run always writes its measured rate and the full-run estimate when its timing stage finished; a full run refuses to start only when there is no measured
  rate. A quick run whose control failed ends INCOMPLETE and the main session decides.
- **Estimates go into the queue file.** A full run starts only with `--estimate-min N` on its line; the run queue refuses it over 180 minutes and stops it at 150 %.
- **A conditional win is a win (owner, 2026-11-19).** A result that holds only under a stated condition (for example: the caches of 149, 160 and 165 win when
  the camera moves slowly, below about 0.3 / 0.7 / 1.8 degrees per frame at 100k / 250k / 500k triangles) counts as a win, provided the condition is written next
  to the claim wherever the result is stated. It does not change a declared gate: a variant that passes on one path set only is reported as a conditional
  result and goes to the owner.
- **From one mesh to many (2026-11-19, after idea 167's invalid pass).** A tool copied from a one-mesh tool and extended to several meshes carries a self-check with at
  least two different meshes in one scene, and a check of what each arm really puts on screen (pixels from its own draw call), not only of a list read back from a
  buffer. Without both, its timed result is not accepted.
- **Winner 171 (2026-11-19).** `171_scene_visibility_caches_fixed` is graduated and frozen like every winner. Idea 167 is its invalid predecessor: never graduated, never quoted.
- **An invalid hardware record on a pass (owner, 2026-11-19).** A full-run pass whose hardware record is invalid through outside load gets ONE quiet re-timing from the
  timing stage. If that record is valid the pass counts; otherwise it waits for the owner. The load rule itself stays strict.
- **Winner 168 (2026-11-19).** `168_scene_stored_tables` is graduated and frozen: its winning arm is t145; its t147 arm is a recorded fail.
- **Winner 169 (2026-11-19).** `169_scene_shadow_tables` is graduated and frozen. Quote it with its conditions: a fixed sun (one stored caster list per object), and the
  comparison that binds is against drawing all casters.
- **Sample length (2026-11-19).** A timed sample shorter than about 32 frames gave an unsteady control at the largest scene; a new scene flow uses at least 32 frames per sample.
- **Winner 174 (2026-11-20, owner's decision).** `174_scene_table_gpu_bins_pass` is graduated and frozen as a CONDITIONAL win: it pays only in large scenes (about 5 % over
  winner 168's table at 160 objects, level at 40, 12 % slower at 10).
- **Owner's answers of 2026-11-20.** (1) The guard report lives in `tools/runq/guard_report.py`, outside shared code; no shared-code patch. (2) The phase-timing helper
  `playground/_shared/phase_timing.py` is accepted; new ideas may use it. (3) New ideas that publish networks write a list of usable networks per mesh and seed; an idea
  that reuses them reads the list. (4) A third outcome, 'no measurable difference' (the range spans 1 inside the control's own noise), is wanted for NEW ideas only; it
  takes effect when its shared-code patch has been shown to the owner and applied; until then such a result is a FAIL whose summary says 'tie'.
- **Ties (owner, 2026-11-20).** The 'no measurable difference' outcome is ON HOLD: its shared-code patch (`.ignore/patches/tie_outcome_2026-11-20/`) is prepared and not
  applied, because it would mark 36 recorded verdicts, four winners among them, as from older code. Until the owner says otherwise a result whose range spans 1 inside the
  control's own noise is a FAIL, and its summary carries the line 'tie: within the control's noise'.
- **Winner 175 (2026-11-20).** `175_scene_combined` is graduated and frozen: winners 171 and 169 together in one shaded frame, 30 % faster than the plain
  pipeline; quote it with its limit (an untuned shadow bias, the same for every arm).
- **Screenshots of every run (owner, 2026-11-21, standing).** Every run that draws anything (quick and full runs of ideas that render, the app, idea tools) takes
  screenshots while it runs, and the main session looks at them and confirms the picture is right (no black frame, nothing missing, nothing
  miscoloured, the expected objects drawn) before the run's result is accepted. A result whose pictures were not checked is not accepted.
