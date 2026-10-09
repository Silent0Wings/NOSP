# Playground Rules

Binding for every folder under `playground/`. A flow that breaks a rule is not
finished, whatever its numbers say.

## 1. One folder per idea

`playground/NN_idea_name/` holds exactly one end-to-end idea:

```
run_all.bat            the only entry point
README.md              idea, status, latest result
scripts/run_flow.py    the flow (dataset -> audit -> train -> eval -> verdict)
configs/               idea-specific configs
data/  runs/           generated, git-ignored
reports/               results; always contains verdict.json after a run
```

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

## 3. Every run writes `reports/verdict.json`

Written for exits 0, 1, 3 and 4 (exit 2 happens before the flow starts).
Write it through `flow_common.write_verdict(...)` and run `main` through
`flow_common.run_main(...)`, which also writes `ERROR` when a step crashes.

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
