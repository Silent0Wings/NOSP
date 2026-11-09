# Playground — one folder per idea

Each folder is one end-to-end idea we are testing. Its `run_all.bat` runs the
whole flow A to Z (dataset → audit → train → eval → report) and writes
everything inside that folder.

```
playground/
  _shared/                  env.bat (paths + build/venv checks), flow_common.py (helpers),
                            pipeline.py (flow engine), stages.py (reusable stages),
                            gate_spec.py (declared gates), integrity.py (checker),
                            compare_all.py, predict_onnx.py and others
  NN_idea_name/
    run_all.bat             A-to-Z entry point
    README.md               idea, status, results
    scripts/run_flow.py     the flow
    configs/                idea-specific configs
    data/  runs/            generated, git-ignored
    reports/                results
```

Prerequisites: a Release build (`build/bin/`) and the training venv
(`tools/training/.venv`). `_shared/env.bat` checks both and exits 2 if missing.

**Rules: [`PLAYGROUND_RULES.md`](PLAYGROUND_RULES.md)** (binding for every folder).
In short, `run_all.bat` returns the decision as its exit code: **0 PASS**,
**4 FAIL**, **3 INCOMPLETE / NOT_IMPLEMENTED**, **1 ERROR**, **2 environment
missing**, and every run writes `_output/<idea>/<mode>/verdict.json`. All generated
outputs live under `playground/_output/<idea_name>/<mode>/` (`full/` or `quick/`) in numbered stage directories.

Compare all ideas: `compare_all.bat` (read verdicts) or
`compare_all.bat --run [--quick]` (run every flow first).

Check every idea's integrity: `check_integrity.bat`. Run one idea with a hardware
preflight and CPU load record: `run_measured.bat <idea folder> [args]`.

Review every idea's verdict, gate, stage plots and reports in the browser, and record
keep / omit decisions: `scripts\viewer.bat` (see `tools/viewer/README.md`).

Shared engine code (C++ tools, `tools/training/`) is used in place, not
copied into each folder. Idea folders own their scripts, configs, data,
runs and reports.

**Every idea, with its status, document, folder and plan: [`doc/ideas/README.md`](../doc/ideas/README.md).** That page is generated from each flow's declared gate and its `verdict.json`, so it is the one place to read current status.

Not given folders (infrastructure or reporting, not a testable idea on its
own): `split-family-registry`, `family-comparison-report`, the
inference-cache entries (section K), engine/runtime entries.
