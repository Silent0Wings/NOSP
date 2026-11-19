# Brief: implement one playground idea

Implement the named playground idea in this repo, up to and including its unit tests and its `--quick` smoke run. You do not do the full run; the coordinator does.

## Read first
- The idea's plan in `.ignore/implementation/plan_<idea>.md`: build what it says.
- The idea's entry and sub-steps in `.ignore/todo/todo.md`, including its `Gate` and `Depends on:` lines.
- `playground/PLAYGROUND_RULES.md`: binding, especially rule 9 (no fake data) and rule 10.
- Any earlier idea it builds on: call its tools and scripts, never edit them.
- `playground/38_recursive_node_wise_with_view_selection/` and `playground/37_per_instance_view_bucket/` as recent patterns for layout, `cpp/CMakeLists.txt` if C++ is needed, `scripts/run_flow.py` on the `_shared` pipeline, and how the root `CMakeLists.txt` adds a subproject.

## Rules
- Everything new goes in the idea's own `playground/NN_*/` folder. Do not edit other ideas, the engine (`src/`, `include/`, `tools/`), or `playground/_shared`: call them. The only allowed edits outside the folder are a root `CMakeLists.txt` block adding this subproject, if it has C++, plus tracker lines for this idea.
- Editing `_shared` or another idea would make recorded verdicts stale. If something seems to need that, stop and report it.
- Keep the gate exactly as written in the plan or tracker. Don't invent or tune thresholds. The verdict is provisional because the owner has not confirmed the gate, so say so in the verdict's detail.
- If a plan's premise turns out false, say so with evidence, do the smallest correct thing inside the folder, and report it.
- Build target-only: `cmd /c '"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1 && cmake --build build --target <targets>'`. Reconfiguring is fine. NEVER run a full build of `build/`. Record `build/bin/*.exe` timestamps before and after and confirm no pre-existing binary was relinked. If one would be, stop and report it.
- C++ must compile cleanly as warnings-as-errors on MSVC and in `build-variants/gcc` (MinGW: `C:\mingw64\bin` and the VS CMake and Ninja bin folders on PATH).
- Line endings: many files are CRLF. Preserve what each file uses.
- Never commit or push. Never run `find /` or scan whole drives; stay inside the repo. Don't start long collections or trainings; only small tests and `run_all.bat --quick`.
- Match the surrounding code's style, comment density and naming.
- Keep tracker lints passing: `python tests/lint/test_todo_tick_consistency.py` and `python tests/lint/test_todo_mirror_consistency.py`. Tick sub-steps only when done and verified, stating what was verified. Don't tick the `-run` entry.
- Verify everything you claim by running it. Audit your own code once for correctness after it works, then fix what you find.
- Be economical: read what you need, not whole large files.

## Report back, briefly
What was built, files changed, test results with counts, the quick run's exit code and time, an estimate of the full run's time, confirmation that nothing else relinked, plan deviations, and anything needing the owner's decision. Say plainly if something failed or was skipped.
