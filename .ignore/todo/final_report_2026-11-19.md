# Final report: the queue of 2026-11-18 and 2026-11-19

Written 2026-11-19, late morning, by the machine's clock. Plain language. Every number is from a recorded run;
where a number is an estimate, it says so.

## In one paragraph

The queue is worked to its end. Six ideas became winners, one more passed and waits for the owner's word, and
one measurement showed the limit of the two biggest winners. Every other item is at rest or waits for the owner.
The closing checks pass. Everything is committed and pushed.

## New winners (17 now in `winning_ideas/`)

| idea | what it is | result, at 100k / 250k / 500k triangles |
|---|---|---|
| 146 | shadow casters from a light-pose table | 49 %, 51 %, 55 % faster than plain frustum culling (a weak baseline, see 162) |
| 162 | the same table against a tuned baseline | 33 %, 39 %, 46 % faster than the tuned frustum test; 46 %, 51 %, 58 % faster than the whole mesh |
| 149 | visibility decided on the graphics card, answers stored in a table | 37 %, 37 %, 52 % faster than the whole mesh; 83 %, 69 %, 67 % faster than live culling |
| 160 | the same with an "onion" cache | 15 %, 29 %, 45 % faster than the whole mesh |
| 147 | winner 145's table plus normal bins | 18 %, 22 %, 33 % faster than the whole mesh under winner 145's frame rule |
| 157 | a split chooser with offset bins | 0.9 % below the main baseline on 3 seeds (a counted cost, not a frame time) |

## Passed, waiting for the owner

- **165, the configurable onion (the owner's idea):** 42 %, 40 %, 52 % faster than the whole mesh and 31 %, 15 %,
  12 % faster than winner 160. Audited clean. One load sample out of about 70 was disturbed by OneDrive, so its
  hardware record is invalid and it was not graduated.

## What limits these wins

- **Camera speed (idea 163, measured, one seed).** The caches of 149 and 160 win for a slow camera only. Idea 149's
  best variant against the whole mesh: 31 %, 37 %, 46 % faster at 0.125 degrees per frame; 23 % slower, 13 %
  faster, 32 % faster at 0.5; 148 %, 47 % and 3 % slower at 2 degrees per frame.
- **Baselines.** Winner 146's first baseline was weak; against a tuned one the win is 33 % to 46 %, not 49 % to 55 %.
- **Counting rule.** Winner 147 wins only under winner 145's frame rule; with graphics-card and processor time
  added it is 29 % to 52 % slower than the whole mesh.
- **Skipped parts.** The caches skip 0.4 % to 1 % of visible parts; the tables for shadows skip 0.2 % to 0.8 %.
- **Scope.** One machine, nine meshes of one object each, 108 views per mesh.

## What failed or was put to rest

- 129 failed 0 of 2; 156 showed at most 0.34 % to gain in time by choosing a structure per view: the whole
  structure-selection family (129, 133, 143, 144) is at rest.
- 148 could not be judged (its table covered 33 % of the views); its wide-table variant 164 is built but not compiled.
- 150, 154, 158 and 161 are at rest: a network that runs every frame costs more than it saves, and moving a few
  microseconds of work to the graphics card costs more than it saves.
- 124 failed 1 of 3. 126, 131, 153 are at rest.
- Older topics: 88 entries closed or put to rest by pre-checks; none showed more than 2 % of room in real time.
- The impostor idea has no room on single-object meshes; it needs a scene with many objects.

## What waits for the owner (all in `owner_inbox.md`, each with options and a recommendation)

1. Graduate 165?
2. Compile idea 164's tool (the build was refused for a worker) and confirm its gate?
3. Idea 155: which baseline (it beats the whole mesh by 51 % but is 2 times slower than winner 125's mask)?
4. Idea 159: the 40 dB rule and a 4.8-hour run?
5. 108 or 256 views per verdict?
6. Ideas 15 and 27: the standard gate does not fit them.
7. Idea 63; the leftovers of the doc review (ideas 32 and 36 never ran their own method); the impostor idea.
8. The "tie" outcome change in shared code; the snapshot review sitting; the RenderDoc checklist.
9. Seven sub-tasks of the failure-breakdown standard that need shared code (phase timing, guard report and others): open them or leave them as backlog?

## What went wrong on the way, and what was done about it

- Three runs got invalid hardware records because other programs ran (GitHub Desktop twice, OneDrive three times).
  Idea 149 was re-timed quietly and is valid; 165 still waits.
- A queued "re-run" of 149 only resumed old stages and was marked valid; caught, noted, re-timed for real.
- Three time estimates were wrong (157 ten times too high; 163 and 165 too low). Idea 163 ran 13 minutes over
  the 3-hour limit. The rule for estimates is now in the handbook.
- A worker's 242 MB scratch file got into a local commit; the push was refused and nothing reached GitHub; the
  commit was redone without it and scratch folders are now ignored.
- The owner's merge from his other machine cut 283 lines of the todo file on GitHub; on his ruling the local
  state was kept and pushed without rewriting history.
- Two wrong sentences the main session put into graduation records were corrected before their commits.
- An earlier warning about a user name inside the 145 page was a false alarm.

## Closing checks (all pass)

- Idea cards and catalog: 161 ideas, nothing stale. Idea graph: up to date.
- Lints: 111 pass, the integrity self-test included. Run-queue tool tests: 140 pass.
- Winners: 17 folders, 17 catalog entries, every copy matches its manifest.
- Todo files: tick and mirror checks pass; the critical-path drift check is OK.

## New tools and rules from these two days

- The run queue refuses processor-side network work, stops on an invalid record, and holds a lock during timing.
- A standard "where did the time go" file per run (`tools/runq/breakdown.py`), shown first by the failure audit.
- Rules sections 14 to 17 and the handbook's section 17: device rule, quick runs first, the standard gate,
  graduation of clean passes, frozen ideas, estimates, resumed runs, commits.

## Added at the very end

- The two new pages were checked at phone width and in dark theme. Dark theme was fine. At phone width the read-out and the
  controls overlapped; one layout rule per page fixed it, and it was checked again. Neither page is published.
- A monitor of an older published artifact that the session had re-armed on resume was stopped. Nothing is running.
- The handbook's ten chapters were fact-checked line by line by ten workers: about 2,900 statements checked, about 700 corrected (mostly stale line
  numbers and counts), about 150 not verifiable. Its diagrams were read for syntax, not rendered.
- That review found six gaps between rules and code, the main one being that the graduation checker can never say "clean", so every graduation
  of these two days was checked by hand. They are in the inbox as one question.
- Closing checks run again after all of this: 111 lints pass; idea cards, idea graph and the winners test are fine.
