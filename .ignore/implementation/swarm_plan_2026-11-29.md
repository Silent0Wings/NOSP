# Swarm plan, 2026-11-29: close every coverage gap (60 haiku workers)

Owner's request 2026-11-29. Not launched: waits for the owner's word. Todo and queue id: `swarm-coverage-2026-11-29`.

## Coverage found (221 ideas, 36 winners, 185 others)

| What | Done | Missing |
|---|---|---|
| Catalog entry | 221 of 221 | none |
| Book section, winners | 29 of 36 | 190, 191, 211, 213, 220, 222, 223 |
| Book section, others | 160 of 185 | 178, 187, 189, 193, 195, 196, 197, 198, 199, 202, 203, 204, 206, 208, 214, 215, 216, 217, 218, 219, 221, 224, 225, 226, 227 |
| Drawing inside the book section | 186 of 189 | 177, 179, 181 |
| Stand-alone diagram (doc/repport/diagrams, .puml) | 79 of 221 (stops at idea 78) | 27 winners, 115 others |
| Site page, winners | 32 of 36 (59, 61, 62, 190, 191 on the winners page only) | 213, 220, 222, 223 |
| Site page, queued losers | 0 of 5 | 177, 184, 186, 188, 201 |
| App entry, winners | 22 runnable (confirm runs 59, 61, 62, 81, 190, 191 share their parent's entry; 209 and 211 are shown through 212) | 213, 220, 222, 223 |
| Installer | 0.1.3 built with 22 entries | a rebuild after the four new entries |

## Rules for every worker

Haiku, medium effort, edit only inside its listed files; no build, test, run or git; never the word "agent" in a file;
never edit `winning_ideas/`, a graduated folder, `playground/_shared`, the landing page counts or the installer line;
numbers copied from the catalog `gate_note` and the idea's README, never invented; first person in tex.
Shared files (book index files, `FeatureRegistry`, CMake lists, site landing page, package manifest, trackers) are
edited by the main session only, after the audit.

## Wave 1 (41 workers, documents; all at once)

| # | Workers | Task | Files each writes |
|---|---|---|---|
| 1-13 | 13 | Book sections for the 25 missing others, two per worker (last one takes 227 alone) | `doc/repport/ideas_book/others/<id>.tex` (new) |
| 14-17 | 4 | Book sections for winners: 190+191, 211+213, 220, 222+223 | `doc/repport/ideas_book/winners/<id>.tex` (new) |
| 18 | 1 | Drawings for the sections of 177, 179, 181 | those three tex files |
| 19 | 1 | Drift picker near miss, one summary section (ideas 217, 221, 224 to 227) | `others/drift_picker_near_miss.tex` (new) |
| 20-22 | 3 | Stand-alone diagrams for the 27 winners without one, nine each | `doc/repport/diagrams/<id>.puml` (new) |
| 23-32 | 10 | Stand-alone diagrams for the 115 others without one, about twelve each | `doc/repport/diagrams/<id>.puml` (new) |
| 33-36 | 4 | README check of the 185 non-winner playground folders (result line, what is not verified, how to run), about 46 each; fills gaps from the catalog only | `playground/<id>/README.md` (non-graduated only) |
| 37 | 1 | Site page, winner 220 (slider over the five stop levels) | `NOSP_DEPLOYED/nosp-220-opacity-stop/` (new) |
| 38 | 1 | Site page, winner 222 (sine field against the atlas) | `NOSP_DEPLOYED/nosp-222-sine-field/` (new) |
| 39 | 1 | Site page, winner 223 (move the light, see the skipped rays) | `NOSP_DEPLOYED/nosp-223-shadow-rays/` (new) |
| 40 | 1 | Site: winner 213's part on the many-copies page; the baseline note on the pages of 145, 149, 160 | those three existing page folders |
| 41 | 1 | Site: result notes for losers 177, 184, 186, 188, 201 | `NOSP_DEPLOYED/nosp-losers-<id>/` (new) |

## Wave 2 (14 workers, code; after wave 1 is audited)

| # | Workers | Task | Files each writes |
|---|---|---|---|
| 42-43 | 2 | App: mixed scenes in the port of winner 212 (idea 213): data reader; scene and controls | new `src/features/MixedScenes213*.{h,cpp}`; `SharedBatchCache212` untouched, called |
| 44-45 | 2 | App: winner 220 entry: the splat renderer with the stop level; the feature and controls | new `src/features/OpacityStop220*`, `Feature220OpacityStop*` |
| 46 | 1 | App: winner 222, the sine field as a second field beside winner 183's | new `src/features/SineField222*` |
| 47-48 | 2 | App: winner 223 entry: shadow rays core; feature and moving light | new `src/features/ShadowRays223*`, `Feature223ShadowRays*` |
| 49 | 1 | App: train-and-run session scripts for 220, 222, 223 | new files under `tools/sessions_sandbox/` |
| 50 | 1 | App chapter of the book: the four new entries | `doc/repport/ideas_book/app_chapter.tex` |
| 51-52 | 2 | Idea 209's four known defects in a new variant folder (flow scripts; tests) | new `playground/228_*` |
| 53 | 1 | Winner dependency hash in the graduation record and its lint | `tools/docs/graduate_idea.py`, `tests/lint/test_winning_ideas.py` |
| 54 | 1 | Shared pipeline: keep finished stages when only a time limit changes (only when no run uses it) | `playground/_shared/pipeline.py`, its test (main session's own exception to the rule above) |
| 55 | 1 | Package manifest lines and smoke entries for the four new app entries, as a patch file for the main session | `.ignore/package/manifest_additions.md` (new) |

## Auditors (5 workers, read only, one report each)

| # | Checks |
|---|---|
| 56 | Every new tex number against the catalog and README |
| 57 | Every new diagram against its idea's flow |
| 58 | Site pages against the record; phone width; no count or installer line changed |
| 59 | App code: no allocation per frame, RAII, fallbacks, inference on the right device |
| 60 | Code tasks 51 to 54 against their plans |

## Main session only (not delegated)

Index files and registries, PlantUML renders, the three PDFs, app build and smoke, tests and lints, installer rebuild
(build only), trackers, decisions, commits. Screenshots read for every page and app entry.

## Left out

Fair re-time of winner 169 (needs the owner's yes; a timed run). Push, deploy, release, install, landing counts,
repo rename, the owner-run items: the owner's.
