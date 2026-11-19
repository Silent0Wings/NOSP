# Chapter review 08 (artifact pages), 2026-11-19

Chapter: `doc/workflow/chapters/08_artifact_pages.md`. Backup of the pre-review text: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\08_backup.md`.

## Scope and counts

- Statements checked: about 150 (file paths, line numbers, hub entries, folder lists, launcher and Vercel config, todo and queue line numbers, owner items 119 and 122, colour and camera values, dataset values, gain arithmetic, engine/loop/theme diffs, log strings, ids, winner list, lint allowlist).
- Corrected: about 45 places (see table).
- Not verified: about 12 (see below).
- Mermaid blocks: 5 (sections 2.1 to 2.5). Read by hand; no renderer run. No syntax fault found, so none changed.
- Nothing was run, served or opened in a browser. Only reads, `wc`, `grep`, `diff` and `ls`.

## Corrections

| Line (after) | Old text (short) | New text (short) | Evidence |
|---|---|---|---|
| 3 | "read ... on 2026-11-18" | adds the 2026-11-19 line-by-line check | this review |
| 11 | "Vercel steps in section 3.5" | section 3.6 | section 3.6 is the Publish section |
| 97 | UI brief path `.dsh/artifacts/UI_ROUND_2/3.md`; "three pages rebuilt 2026-11-18" | `.ignore/context/artifact_briefs/`; "reworked pages, from 2026-11-18" | `ls .dsh/artifacts` (no briefs); `.ignore/context/artifact_briefs/UI_ROUND_2.md`, `UI_ROUND_3.md` |
| all | every `.dsh/artifacts/UI_ROUND_*.md` reference (about 8) | `.ignore/context/artifact_briefs/UI_ROUND_*.md` | same |
| 103 | todo `winning-ideas-interactive-examples` line 123 | line 193 (5 places, incl. R-5, R-21, section 9, O-16 via todo.md line 193) | `.ignore/todo/todo.md` line 123 is now `tree-baseline-146`; line 193 holds the entry and the "module pages are blank from file://" text |
| 104 | hub "lists 10 entries" | 12 entries; adds 146 and 149-160 (165 named) | `.dsh/artifacts/index.html` lines 187-198 |
| 116 (3.2 note) / 97 | "the three pages" | "the reworked pages" | index: 125, 134-136, 145, 146, 149-160 |
| 147 | index "lines 126 to 187" | "lines 126 to 199" | `</ul>` at index.html line 199 |
| 154 (3.6 step 2) | owner decides on UI briefs and quotes, "DEPLOY lines 40 to 51" | only `verify-imports.mjs` and `serve.bat` remain open; briefs already moved (2026-11-18); quotes reworded | `DEPLOY_VERCEL.md` lines 40 to 55 |
| 4.1 | index "lines 1 to 211"; "10 example entries"; DEPLOY "73 lines"; verify-imports "line 48" | 223 lines; 12 entries; 77 lines; line 47 | `wc -l`; `DEPLOY_VERCEL.md` line 47 |
| 4.1 | `DEPLOY_VERCEL.md` lines 61 to 66 (R-3, R-23, section 9, O-13) | lines 65 to 70 | `DEPLOY_VERCEL.md` "Checks made" at line 65 |
| R-4, O-13 | `DEPLOY_VERCEL.md` line 63 | line 67 (sub-path sentence) | `DEPLOY_VERCEL.md` line 67 |
| R-19 | `DEPLOY_VERCEL.md` lines 40 to 51 | lines 40 to 55 | `DEPLOY_VERCEL.md` lines 40 to 55 |
| 4.2 | (no rows for new pages) | rows for 146 (hub line 191) and 149-160 (hub line 197) | `index.html` lines 187-198; `winning_ideas` folders |
| 4.3 heading | "The three reworked pages" | "The reworked pages"; rows added for 146 and 149-160 | `index.html` h1 lines 16 of both pages |
| D3 status | "in code: section 4.3" | "in code on 125, 134-136 and 145; not on 146 and 149-160" | `grep "Network at run time"` finds the line only in 125, 134, 145 |
| 4.4 | hub theme key "index.html line 191" | line 203 | `.dsh/artifacts/index.html` line 203 |
| 4.4 | engine identical (only) | engine, loop and theme identical (checked) | `diff` of core/engine.js, loop.js, theme.js (125 vs 145): no output |
| 4.7 | 145 CPU "AMD Ryzen 9 5900HS" | "... with Radeon Graphics" | `config/dataset.js` 145 `RUN.cpu` |
| 3.3 item 3 | "three reworked pages" | "12 pages" (babylonVersion 8.56.2 on all) | `grep babylonVersion` on all 12 `config/constants.js` |
| 7.2 heading | lines 73 to 81 | lines 72 to 81 | `config/constants.js` 145 |
| 7.2 text, 8.B 9, 9, O-8 | "about 55 ns" in the 145 tour | removed: the tour no longer gives a lookup time; the comment (line 53) gives "43 to 95 ns" | `grep "about 55"` in 145 `config/constants.js`: no match |
| 7.3 | verdict.json excerpt with `finished`, `hardwareRecord`, `detail` | keys as in the file: `mode`, `finished_utc`, `gate` (truncated); hardwareRecord comes from provenance per dataset header | `playground/_output/145_table_vs_live_occlusion/full/verdict.json`; `config/dataset.js` lines 3 to 5 |
| 7.6 | queue line 71 | line 175 | `.ignore/todo/queue.md` line 175 |
| 8.B 8 | 125 `hit` 0.9943 "for T100k_2" | the value is 0.9943 on 7 of 9 meshes; T100k_2's own value not read | `config/dataset.js` 125 lines 19, 87 |
| O-5 | queue line 58 records DONE | queue line 159 | `.ignore/todo/queue.md` line 159 |
| O-6 | `.dsh/` "retired", AGENTS rule 10 line 237 | AGENTS line 244 says `.dsh/artifacts/` holds the live pages; `.ignore/archive/` holds only the retired PDF material; root allowlist still lacks `.dsh` | `.agents/AGENTS.md` line 244; `grep dsh tests/lint/root_allowlist.txt` (no match) |
| O-8 | open, "about 55 ns" | resolved in the text; comment numbers still unchecked | as above |
| O-19 | venv existence not checked | venv exists | `tools/training/.venv/Scripts/python.exe` present |
| O-21 | DEPLOY line 48 | line 47 | `DEPLOY_VERCEL.md` line 47 |

Unchanged and confirmed: launch.json entry, serve.bat (12 lines, port 8765, python fallback), vercel.json (14 lines), all hub line numbers for the first ten entries, 145 constants (camera, snapFill, markerRadius, path, capAngle, playSeconds), 145 `world/views.js` (MESH_NAME T100k_3, TABLE_SEED 1337, LOOKUP_NS 43.75), 145 `world/mesh_faces.js` (TRI_COUNT 86431), 125 constants (playFps unused, cellGrid 6), 125 main.js (PLAY_RATE 96, MISS_HOLD_S 0.9), 125 readout FLASH_MS 700, 134 constants (fov 0.42, shellRadius, shellSplit, treeDepth 4), 134 data ratios and 145 and 125 TIERS ratios and gain percentages (section 4.11, recomputed), owner items 119 and 122, todo lines 35, 36, 42 and 30, 145 `js/main.js` headline (largest ratio), 145 `ui/guide.js` id reads and the missing-element message, log strings `[scene3d] ...`, engine CDN order, 145 scene.js limits, 125 bunny file sizes (63,410 and 67,920 bytes).

## Statements not verified

- 145 tour step 2 numbers and the "0 to 1.3 parts" source (README.md and GRADUATION.md of idea 145 were not opened).
- 145 `MESHES` lookup range "43.0 to 94.5 ns" (O-8); the field name did not match a simple grep.
- 145 comparison block lines 74 to 81 and O-9 lines 77 to 79 (index.html); 145 index lines 19 to 56 were not read in full.
- 125 `ui/panel.js` line 217 (verdict line) and the R-22 wording.
- 125 `js/main.js` line 292 total and the TOUR text (only line 20 start read).
- 134 `js/main.js` after line 129, 134 `ui/panel.js` 188 to 200 (run line wording).
- Hub text and numbers of 146 and 149-160 (PASS, graduated, 49-55 %, 67-81 %, 37-52 %, 40-52 %): not checked against the idea records.
- Keyboard arrow handler named `onKey` in `ui/guide.js` (2.4).
- All CSS files (O-18 keeps this open).
- The 146 and 149-160 pages were not compared with the 145 layout file by file (folder layout in 2.2 holds generally; 149-160 has `cache/` and no `systems/`).

## Findings outside the chapter

1. Pages 146 and 149-160 have no "Network at run time" line (owner item 122 (m) and the D3 rule). Only 125, 134-136 and 145 have it. Not changed (outside the chapter).
2. `.dsh/` is not in `tests/lint/root_allowlist.txt`, while `.agents/AGENTS.md` line 244 names `.dsh/artifacts/` as the live pages. The root lint would flag the folder if it runs. Not run.
3. The hub entry for 149-160 names idea 165, which still waits for the owner (`.dsh/artifacts/index.html` line 195). The hub text should follow the record.
4. `.ignore/todo/todo.md` line 30 (`babylon-node-pruning-page`) is still `[ ]`, while queue line 159 records the page as DONE (item 119). Left as it is.
5. `.ignore/todo/todo.md` line 123 is now `tree-baseline-146`; the chapter's old citation of it is wrong (fixed in the chapter only).
6. `.ignore/context/artifact_briefs/UI_ROUND_2.md` and `UI_ROUND_3.md` are the only copies of the brief rules; the chapter now points there.
7. `doc/workflow/chapters/01_todo_file.md` shows as modified in the working copy (another worker's file; not touched here).
