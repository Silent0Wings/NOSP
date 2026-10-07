# Directive: `examples-category-folders` — dashboard and launcher half

You are a senior front-end and PowerShell engineer. Your repository is
`C:\Users\silent\Github\NOSP-` on Windows. The shell is Windows PowerShell 5.1
(no `pwsh`).

## Your goal

Make the local demonstrator dashboard a pure view of the generated example
manifest: cards, category filter buttons, their counts, and the launcher's
executable resolution all come from `build/examples/examples_manifest.json`
instead of being hand-maintained in HTML. Today's dashboard has drifted from
reality — it shows "All (13)" for 16 cards and "Spatial (3)" while 5 cards are
tagged Spatial Indexing, because the counts and the cards were typed by hand.

## Read these first, in order

1. `C:\Users\silent\Github\NOSP-\.ignore\implementation\plan_examples_category_folders.md` — the specification (sections 1.2 items 5–6, Stage 2 items 3–4, Stage 3 item 3).
2. `C:\Users\silent\Github\NOSP-\cmake\NospExamples.cmake` — **read-only for you**. Its `nosp_write_examples_manifest()` function defines the exact manifest schema you must consume. The schema is frozen.
3. `C:\Users\silent\Github\NOSP-\scripts\dashboard.html` — the existing dashboard (about 39 KB, 16+ hand-written cards, hard-coded filter counts).
4. `C:\Users\silent\Github\NOSP-\scripts\dashboard_server.ps1` — the existing HTTP listener (58 lines, hard-coded `$ExamplesDir` flat path).
5. `C:\Users\silent\Github\NOSP-\build\examples\examples_manifest.json` — the real generated manifest. If it does not exist yet, another agent is still generating it: poll for it (up to about 20 minutes, sleeping between checks) before you finish, because your verification depends on it. Meanwhile you may develop against the schema documented in `cmake/NospExamples.cmake`.

## Manifest schema (frozen — do not ask for changes)

```json
{
  "version": 1,
  "generated_by": "cmake/NospExamples.cmake",
  "schema": "nosp.examples.manifest",
  "categories": [ { "label": "Camera & Rig", "folder": "camera_rig" }, ... ],
  "category_folders": ["camera_rig", "spatial_indexing", ...],
  "count": 17,
  "examples": [
    {
      "target": "nosp_orbit_demo",
      "exe": "nosp_orbit_demo.exe",
      "rel_path": "examples/camera_rig/nosp_orbit_demo.exe",
      "category": "Camera & Rig",
      "folder": "camera_rig",
      "title": "...",
      "summary": "...",
      "keys": "...",
      "order": 5000,
      "example_id": "",
      "moved_from": "",
      "smoke": true,
      "verify": false
    }
  ]
}
```

`examples` is already sorted by (order, target) — that is the intended display
order, and pipeline-stage examples carry an `example_id` like `E04`. Show the
`example_id` as a badge on the card when it is non-empty. When `moved_from` is
non-empty, the card should say so (e.g. "moved from Benchmark") — that is the
recorded provenance for a recategorization.

## Exclusive file ownership

You may create and edit **only**:

- `scripts/dashboard.html`
- `scripts/dashboard_server.ps1`

You must **not** edit `CMakeLists.txt`, `cmake/NospExamples.cmake`, anything under
`src/`, `include/`, or `tests/` — other agents own those and are editing them
right now. Do not modify `build/examples/examples_manifest.json`.

## Work items

### 1. `dashboard_server.ps1`

- **New `/manifest` endpoint** returning `build/examples/examples_manifest.json` as `application/json`, status 200. If the file is missing, return 503 with a message that says the project has not been configured yet.
- **`/launch?app=<target>`** must resolve the executable **through the manifest** — look the target up in `examples`, use its `rel_path` under the repository root. Never probe or guess a path.
  - Unknown target → HTTP **404** whose body explicitly names `examples_manifest.json` as the source of truth.
  - On success start the process with the **repository root as the working directory** — the same working directory the CTest smoke tests use, so `external/3d/bunny.obj.txt` resolves through the examples' relative-path candidates exactly as it does under test. The current script starts examples with the examples directory as cwd, which would break asset resolution from a category folder.
  - Support an optional non-interactive pass-through so launching can be tested, e.g. `/launch?app=<target>&args=--smoke%205` or a `dryRun=1` flag that returns the resolved command line without starting anything. Whatever you choose, it must let a test assert both the 404 path and a successful launch **without leaving a GUI window open on the tester's desktop** — prefer dry-run for the automated check and exercise the real launch path once manually.
- **Configurable port** so a test can bind a free port instead of the hard-coded 8123 (e.g. a `-Port` parameter, defaulting to 8123).
- Keep it a dependency-free `System.Net.HttpListener` script.
- Serve `/` with the dashboard HTML as today, and keep CORS headers.

### 2. `dashboard.html`

- On load, `fetch('/manifest')`, then render **everything** from it: the cards, the category filter buttons and the counts.
- **Remove all hand-written per-card markup and all hard-coded counts.** A category filter button's count is the number of manifest rows in that category (plus the "All" button, whose count is the manifest total). The two new categories (Data Collection, Training & Evaluation) must appear automatically from `categories` — do not special-case them.
- Each card shows the title, the summary, the keyboard legend (`keys`), the category, and — as a badge — the `example_id` when present. Keep the existing visual design, colour scheme and layout language; this is a data-source change, not a redesign.
- Launch via `GET /launch?app=<target>` using the manifest `target` value.
- Keep the page working when opened directly from disk without the server: `fetch('/manifest')` will fail there, so show a clear message telling the user to start `scripts/dashboard_server.ps1` rather than rendering an empty page.
- Order the cards by the manifest's `examples` array order; do not re-sort client-side.
- Escape all manifest-supplied text before inserting it into the DOM. Titles and summaries come from build files, but a dashboard that innerHTMLs unescaped data is a defect regardless.

## Verification you must perform and report

1. Start the server on a free port and `Invoke-RestMethod http://127.0.0.1:<port>/manifest` — report the parsed `count` and the number of category entries.
2. `Invoke-WebRequest "http://127.0.0.1:<port>/launch?app=does_not_exist"` — report the **status code (must be 404)** and the body text.
3. Dry-run a real launch, e.g. `Invoke-WebRequest "http://127.0.0.1:<port>/launch?app=nosp_orbit_demo&dryRun=1"` — report the resolved absolute path and confirm it exists on disk.
4. Perform **one real launch** of `nosp_orbit_demo` and confirm it starts with the repository root as its working directory (report how you confirmed the cwd — e.g. the process's working directory or a log line). Close the window afterwards.
5. Grep `scripts/dashboard.html` to prove no hard-coded category counts remain: report the grep you ran and its (empty) result.
6. Report the per-category counts your page will display, computed from the real manifest, and state them explicitly (e.g. "Camera & Rig 4, Spatial Indexing 5, ...") so they can be compared with the manifest.
7. If a browser is available to you, load the page and report the rendered card count. If not, say so plainly and explain what you verified instead — do not claim a visual check you did not perform.

## Reporting

Finish with a summary beginning with the line `AGENT RESULT: agent_dashboard`,
then for each verification step the exact command and its observed result. State
clearly any check you could not perform and why. An honest blocker is far more
useful than a claim of success.
