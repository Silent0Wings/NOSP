# Tools and exact commands

Copies of the scratchpad tools are in `tools/` next to this file (also partly in the repo at `.ignore/context/tools/`: timed_gpu.sh, watch_silent.sh = watch_c.sh, watch_quiet_gpu.ps1, pin_config.py; `chain_quick.bat` is ONLY here). Fix the scratchpad path (`SP=` / `S=`) in each to the new session's scratchpad.

## timed_gpu.sh LOGNAME 'CMD'
Cooldown (50 min after the newest other `*.log` in the scratchpad, GPU temperature every 10 min, ends below 47 C), then the GPU-aware quiet watcher (`watch_quiet_gpu.ps1 -Need 6 -Threshold 1.5 -LimitMinutes 15`, up to 4 tries, then runs anyway), then `cmd.exe /c CMD`, logging to `<scratchpad>/LOGNAME.log`, ending with `EXIT n`.

## watch_c.sh LOGNAME
Silent watcher: heartbeats to `heartbeat.txt`, exits on EXIT, Traceback/StepFailed, or a stall (log unchanged >= 3600 s after QUIETSTART). Never queries the GPU. Run in the background beside each launch; it is the wake-up signal.

## chain_quick.bat <idea_folder> <N>
Build (`playground\<idea>\cpp\build_tool.bat > build<N>.txt`), pin every config (`pin_config.py`), `python -m pytest -q playground\<idea>\tests`, then `playground\run_measured.bat <idea> --quick`. Exit 11 build, 12 pin, 13 tests.

## pin_config.py <config.json> [--check]
Fills empty or 64-hex sha256 pins: a key that is a repo file path; `<x>_state_sha256` from the sibling `<x>_root`/state.json; `tool_sha256` from `tool`; and (added today) a `sha256` key whose ONE sibling string names an existing repo file (`path`, `obj`, ...). Reports "no rule" otherwise.

## Typical launch (Bash tool, run_in_background)
```
bash <SP>/timed_gpu.sh q120 '<SP-windows>\chain_quick.bat 120_frustum_early_stop 120'
sleep 5; bash <SP>/watch_c.sh q120
# after reading the quick verdict: mv q120.log q120_quick1.txt, commit, then
bash <SP>/timed_gpu.sh f120 'playground\run_measured.bat 120_frustum_early_stop'
sleep 5; bash <SP>/watch_c.sh f120
```
Re-run from a stage: `playground\run_measured.bat <idea> --from <stage>` (add `--quick` for quick).

## Recording a verdict (pattern used all day)
A small Python script that: appends a NOTE to the idea's catalog `gate_note` (doc/ideas/catalog.json, one idea per line), ticks the todo line `- [ ] **<backlog-name>** (idea N)` with "DONE 2026-11-15: ...", inserts a row before `| 121 | One mesh + per-cell mask` in doc/RESUME_CONTEXT.md, appends to the plan's execution log and to owner_decisions (next item number: 49), then `python tools/docs/build_ideas_docs.py`, `python tools/docs/build_idea_lineage.py`, `pytest tests/lint/test_todo_tick_consistency.py tests/lint/test_ideas_docs.py`, `git add -A playground/_output/<idea> playground/<idea> doc .ignore/todo/todo.md <plan> .ignore/owner_decisions.md`, commit title only.

## Other
- Skills: `stop-run-chain` (`pwsh -NoProfile -File "$env:USERPROFILE\.claude\skills\stop-run-chain\stop_run_chain.ps1" [-Kill]`), `hw-temps`.
- Python for numpy work: `tools/training/.venv/Scripts/python.exe` (system python has no numpy). Tests: `PYTHONDONTWRITEBYTECODE=1 python -m pytest -q -p no:cacheprovider ...`.
- Lineage artifact: https://claude.ai/artifact/CGgvyQkTGtgkbG2inqgbJF (rebuild from doc/ideas/lineage.json into the scratchpad template; the template is gone with the scratchpad: rebuild from the artifact's own page if needed).
