# NOSP Review Viewer

One entry point to run, inspect and **keep / omit** every runnable example:

```
scripts\viewer.bat                 http://127.0.0.1:8130, opens the browser
scripts\viewer.bat --port N        another port
scripts\viewer.bat --no-browser    server only
```

Stdlib Python only. It uses `tools/training/.venv` when present and falls back to `py -3`. Plan: `.ignore/implementation/plan_example_review_viewer.md`.

## What it shows

| Source | Discovery | Actions | Result read from |
|---|---|---|---|
| Step-player examples | `build/examples/examples_manifest.json` (one row per example) | verify (all levels), snapshot, smoke, open live | `build/viewer_runs/<target>/verify.log` + `.exit`, snapshot `*_step*.png/.json` |
| Playground ideas | `playground/NN_*/` | reload, quick run, full run (confirm + estimate) | `playground/_output/<idea>/{full,quick}/verdict.json`, `state.json`, stage folders |

The viewer never judges good or bad itself. It reports the example's own validation:

- **Step examples:** the invariants and the `VERIFY OK/FAILED` line, plus the exit code. Exit 0 without the final line is **error**, never good.
- **Playground ideas:** the gate verdict, with the same exit-code mismatch check as `compare_all.py`. A quick verdict is labelled "smoke, not a verdict".

Opening the viewer runs nothing. Jobs run one at a time. A full playground run always asks first and shows an estimate from the last full run's `state.json`, or "unknown" when there is none.

## Decisions

Keep / omit / clear and a note go to `tools/viewer/decisions.json`:

- **Storage:** writes are atomic, keys are sorted and the indent is 2 spaces.
- **Fingerprint:** each decision is tied to the run that was reviewed: exe mtime and size plus the verify-log mtime, or the verdict's mode, finish time and exit code.
- **Stale:** when a rebuild or a new run changes the fingerprint, the item shows **stale**. The decision is kept.
- **Orphans:** decisions for items that no longer exist are listed as orphaned, never deleted.
- **Export:** `GET /api/decisions/export?fmt=md|csv`.

## Adding a family of examples

Drop one module into `tools/viewer/sources/` that exposes `make_source(repo)` and returns an object with:

- `id`, `label`
- `discover()`, `actions(item)`, `command(item, action)`
- `collect(item)`, `fingerprint(item)`, `allowed_roots()`

The contract is in `sources/__init__.py`, and no core file changes. A module that raises during import or discovery is shown as a broken source; the others still load.

## Security

- The server binds to `127.0.0.1` only.
- Every POST needs `X-NOSP-Viewer: 1`, and any `Origin` header must be this server's.
- A run request names `{key, action}` only. The command line always comes from the adapter, never from the client.
- `/file` serves only paths under the sources' allowed roots (`playground/_output/`, `build/viewer_runs/`, the idea READMEs), after resolving `..` and symlinks.
- Children run in their own process group. Cancel, Ctrl+C and exit kill the whole tree with `taskkill /T /F`.

## Tests

`ctest -R viewer_` runs two lint-labelled tests:

- `viewer_unit` covers the sources, decisions, wording, security helpers and the stdlib-only import check.
- `viewer_server_contract` starts a real server on a fixture repo and checks the HTTP contract, a fake verify job, staleness, and cancel with no leftover child.
