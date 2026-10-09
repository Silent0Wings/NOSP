# build-variants/

Every build tree other than the canonical `build/` lives here, one subfolder
per variant. Contents are git-ignored; only this README is tracked.

| Folder | How it's made |
|---|---|
| `build/` (repo root, not here) | `cmake --preset release` — the standard build; everything reads `build/bin` |
| `debug/` | `cmake --preset debug` |
| `tracy/` | `cmake --preset tracy` (Tracy profiling on) |
| `warnings-noerror/` | `cmake --preset warnings-noerror` (warnings reported, not fatal) |
| `<task-name>/` | one-off isolated build: `cmake --preset release -B build-variants/<task-name>` |

Build and test with the matching preset, e.g.
`cmake --build --preset tracy`, `ctest --preset release`.

Never create a `build-x` folder at the repo root. Delete a one-off
`<task-name>/` folder when its task is done.
