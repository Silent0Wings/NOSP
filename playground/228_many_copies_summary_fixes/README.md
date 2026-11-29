# Idea 228 - the summary fixes for idea 209 (an untimed re-score of its recorded rows)

Status: Built 2026-11-29, NOT RUN.

## What this is

Idea 209 (many copies of one mesh, one shared cache of hide masks, timed) passed its gate on 27 camera paths. Its README lists four known defects. This idea fixes two of them, defects 1 and 4, by re-scoring idea 209's recorded raw rows. Nothing is timed, trained, picked or re-run here. Defects 2 and 3 are closed by winners 211, 212 and 213, which I read and cite below.

Not a win. A PASS from this flow means only that the re-score reproduces idea 209's recorded medians exactly (within 0.0001) before it prints the corrected counts.

## The defects

1. The per-path count against live culling printed 0. Idea 209's summary prints "live_frustum 0 of 27" at both sizes. The cause is in the summary code: the table looks up the arm name "live", but the recorded timing rows name that arm "live_frustum", so the count never goes up. Idea 209's README records counts it worked out by hand: shared is faster than live frustum culling on 24 of 27 paths at 160 copies and on 21 of 27 at 640 copies. The flow prints its own corrected counts from the recorded rows. I have not run it, so this idea does not yet confirm those numbers.
2. Closed by winner 213 (see below). Not re-run.
3. Closed by winners 211, 212 and 213 (see below). Not re-run.
4. No hole count for the tables arm. The recorded holes files of idea 209 hold rows for the shared arm and its variants, but none for the tables arm (winner 168's stored tables). Idea 209's config says its holes were not measured. The flow reports the tables arm's hole count only if the rows hold it; otherwise it prints "not recorded".

## Sources (read by path, never written)

- `playground/_output/209_many_copies_shared_cache_timed/full/state.json`: names the recorded timing runs (the csv of each run, cold runs excluded).
- `playground/_output/209_many_copies_shared_cache_timed/full/07_timing/<size>/*.csv`: the timed rounds, frame time per arm (in nanoseconds).
- `playground/_output/209_many_copies_shared_cache_timed/full/06_parity/S160_single/S160_single_holes.csv` and `S640_single/S640_single_holes.csv`: the hidden and visible pixels per arm and distance band.
- `playground/_output/209_many_copies_shared_cache_timed/full/09_summary/summary.json`: the recorded per-seed median ratios that the re-score must reproduce.
- `playground/_output/209_many_copies_shared_cache_timed/full/09_summary/summary.md`: the printed count lines (the "0 of 27" line and the others).
- `playground/209_many_copies_shared_cache_timed/scripts/run_flow.py`: the summary code that builds the count line (pinned, cited for defect 1).

Idea 209's folder, its outputs and its winner copy in `winning_ideas/` are not written.

## What the re-score does

- Per recorded run: the median frame time of each arm over the timed rounds.
- Per path: the median over the three seed models of that path's per-seed median. This is the statistic idea 209's summary table uses.
- Win counts: the paths where the shared arm's per-path median is below the baseline's, out of the paths both have. Baselines: drawing every copy whole, live frustum culling, live culling with the depth pyramid, a cache per copy, and winner 168's stored tables.
- Ratios: per seed model, the median over paths of the shared arm's frame time over the baseline's. This is the statistic on record.
- Holes: wrongly hidden pixels over visible pixels, per arm, summed over the distance bands. Reported only.

## Consistency, before anything is printed

The re-scored ratios must reproduce idea 209's recorded per-seed medians within 0.0001 on both scene sizes and every baseline. A mismatch ends the run INCOMPLETE and lists the first differing rows. Only then does the flow print the corrected counts.

## Gate

Quoted in the config: on every scene size (S160 and S640, two units), the re-scored median ratios reproduce idea 209's recorded ones within 0.0001. A PASS is a consistency line, not a win. No win count, hole count or timing is a pass criterion here, and nothing in idea 209's gate changes.

## Closed by winners (read, not re-run)

- Defect 2 (the mixed scene: the tool and the Python replay disagreed on parity, 173 frames). Winner 213 (`winning_ideas/213_batched_cache_mixed_scenes/`, PASS 2 of 2 scene sizes, 27 new paths). Its README says that idea 209's shared arm gave wrong plans and wrong holes on mixed scenes, because of a buffer of the wrong size and a replay with one table for all meshes, and that both faults are fixed there. Its batch parity is 0 hash differences on both mixed scenes.
- Defect 3 (a frame's cache misses went out as separate network calls). Winner 211 built the batched arm: one batched call per frame with misses (its gate failed on the median frame time, 0 of 2 scene sizes; its README records the batch on the same 27 paths). Winner 212 (`winning_ideas/212_batched_cache_mean_frame/`, GRADUATION.md: PASS 2/2). Winner 213 (PASS 2 of 2 on mixed scenes, mean frame gate, one batched GPU call per mesh among a frame's misses).

## Not in the record: what a new run would need

- The tables arm's hole count (defect 4). The holes pass of the tool must write rows for the tables arm. Idea 209's config says its holes were not measured, and no later record holds them. This needs a new holes run of the tool, which this idea does not do.
- Per-path counts on the mixed scene. Not re-scored here; defect 2 is closed by winner 213.
- Idea 209's summary labels live_hiz and tables_168 as "not built", although the recorded rows hold both arms. I do not change that label here.

## How to launch

    playground\228_many_copies_summary_fixes\run_all.bat --list
    playground\228_many_copies_summary_fixes\run_all.bat --quick     wiring only (first 2 paths of S160), always INCOMPLETE
    playground\228_many_copies_summary_fixes\run_all.bat             full run, after the pins are filled

Output goes to `playground/_output/228_many_copies_summary_fixes/`. Tests are written by another worker.

## Pins to fill (main session)

In `configs/summary_fixes.json`, the empty strings in `pins` (the 209 script, state file, summary.json, summary.md and the two holes CSVs) and in `raw_pins` (the sha256 of each non-cold timing CSV of S160_single and S640_single that the state file names: 27 paths by 3 seed models per size, 162 files). An empty pin ends the run INCOMPLETE. A pin that does not match its file is a failed step.

## Not covered

Timing (nothing is timed here); the mixed scene; any path or seed model outside the recorded runs; the tables arm's holes (not recorded); new runs of any kind. The catalog entry, the card and the trackers are not edited here; the main session adds them.
