# Note: the build-time winners and the real scene (idea 170, not built)

Date: 2026-11-19. Owner's decision (multiple choice): "Short written note, no build". Nothing was built or run for this note.
Source: the read-only pre-check `precheck_170_scene_build_time_winners_2026-11-19.md` (a worker's reading of records and code; not re-checked line by line).

## What the winners are

- 75 and 81 are one rule: for each view, the first split of a search tree is picked among 153 planes. 75 counted the cost; 81 timed it.
  Recorded on single meshes: about 4.8 % fewer box tests than the default tree on average (1.5 % to 15.5 % per mesh), 0.2 % to 7.2 % against the plain variant.
- 157 is a small classifier that picks the cut; it was trained on one mesh only.

## Why no scene measurement

- Objects in the scene are independent for a count, so each mesh's recorded gain would simply carry over; a scene run would mostly repeat the single-mesh records.
- The scene's cameras sit mostly at four object radii and beyond, where the rule's gain is small: weighted by the scene's view distances the expected gain is about
  0.5 % to 2.4 % fewer box tests. That is at or below the 2 % line under which an idea is not built.
- 157 cannot be used in the scene without training it for each of the nine meshes.

## What stays true

- 75, 81 and 157 remain winners on what they were measured on. Nothing here weakens those records.
- The scene test therefore has three measured groups (caches: winner 171; stored tables: winner 168; shadow tables: idea 169) and this note.

## Not verified

- The expected 0.5 % to 2.4 % is an estimate from recorded per-distance gains and an approximate count of the scene's view distances; it was not measured.
