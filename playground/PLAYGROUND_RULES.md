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

`playground/compare_all.bat` reads every idea's `reports/verdict.json` and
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
  same parameters is skipped (`runs/<mode>/state.json`); changing any
  parameter re-runs everything. Flags every flow gets:
  `--quick`, `--dataset P`, `--from STAGE`, `--only STAGE` (developer mode,
  leaves verdict.json untouched), `--force`, `--list`.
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
