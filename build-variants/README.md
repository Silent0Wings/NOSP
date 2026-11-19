# build-variants/

Every build tree other than the canonical `build/` lives here, one subfolder
per variant. Contents are git-ignored; only this README is tracked.

| Folder | How it's made |
|---|---|
| `build/` (repo root, not here) | `cmake --preset release` — the standard build; everything reads `build/bin` |
| `debug/` | `cmake --preset debug` |
| `tracy/` | `cmake --preset tracy` (Tracy profiling on) |
| `warnings-noerror/` | `cmake --preset warnings-noerror` (warnings reported, not fatal) |
| `msvc/` | `cmake --preset msvc` (MSVC `cl` with `/W4 /permissive- /WX`; run from a VS x64 developer prompt) |
| `gcc/` | `cmake --preset gcc` (GCC with `-Wall -Wextra -Werror`; MinGW on Windows) |
| `x72/`, `x74/`, `x75/`, `x77/` | standalone tool builds made by `cpp/build_tool.bat` of ideas 72, 74, 75 and 77. **Not disposable:** those flows run `x72/bin/nosp_x72_lbvh.exe`, `x74/bin/nosp_x74_avgcost.exe`, `x75/bin/nosp_x75_root_bvh.exe` and `x77/bin/nosp_x77_timer.exe`, and their verdicts record the binary. Deleting a folder means rebuilding it, and a changed binary makes the recorded verdict stale (integrity BROKEN) until the idea is re-run. |
| `<task-name>/` | one-off isolated build: `cmake --preset release -B build-variants/<task-name>` |

Folders that exist today besides the table: `dgpu`, `idea14`, `idea26`, `knn28`, `knn29`, `knn32`, `noonnx`, `splat33`, `svm-u1`, `svm-u2`, `svm-u3`. They are one-off task builds. Check that no idea's flow or recorded verdict names one before deleting it (search `playground/` for `build-variants/<name>`).

Build and test with the matching preset, e.g.
`cmake --build --preset tracy`, `ctest --preset release`. Build and test presets exist for `release`, `debug`, `msvc` and `gcc`, and a build preset for `tracy` and `warnings-noerror`.

Never create a `build-x` folder at the repo root. Delete a one-off
`<task-name>/` folder when its task is done, unless a flow or verdict depends on it
(see `x72`, `x74`, `x75`, `x77` above).
