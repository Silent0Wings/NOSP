# Brief for the batch-2 workers: the remaining 19 winners in the app (owner, 2026-11-21)

Read FIRST the batch-1 brief `.ignore/implementation/WORKER_BRIEF_runnable_winners.md` and follow all of its
hard rules (main folder shared with nine other workers; only your own files; never edit playground/ or
winning_ideas/; your own build folder `build-<unit>`; `-j 2` builds (ten workers build at once); pictures opened;
no commits; no timed idea runs; stop your background shells). Then this brief.

## The pattern: copy from ONE similar built feature, read only

Your task names one already-built feature as your EXAMPLE. Read it (read only, never edit it) and copy its pattern:
the class shape (SceneFeature: Load / Decide / Submit / Stats / Limit / ExtraMemoryBytes / OwnBaselineStats),
how it loads inputs, how it times CPU and GPU, how it fills FrameStats, how its same-answers check is written.
Then build YOUR winner in YOUR files: `src/features/Feature<ID>*.cpp` (replace the not-built file) and any new
`src/features/<Name><ID>*.cpp`, `include/nosp/features/<Name><ID>*.hpp`, `tests/features/*<ID>*.cpp`. Reuse built
engine code by calling it (read only): src/scene (WinnerScene, MeshGroups), StoredTable168Io, VisibilityCache171,
SunShadow169, GpuBins174, src/render/gl/GlApi, src/render/MeshAsset (LoadObjMesh, ResolveAssetPath), the
spatial backends, src/neural (RecursivePredictor, OnnxRuntimeBridge). If you need a change in someone else's
file, write the code in your own file instead, and say so in the report.

## Your own scene

Most batch-2 winners do not run on the nine-mesh scene. Implement `OwnScene() -> true`, load your winner's own
mesh(es) and views/path inside Load (the WinnerScene passed in is empty), and give `OwnPathLength()` and
`CameraAt(frame, out)` from the winner's recorded views or path (the same views it was measured on, from its
pinned files; if it has only a view set, walk through it as a path). Read include/nosp/features/SceneFeature.hpp.

## Honesty (from the survey; the panel must not claim more than the record)

- COUNTED winners (09, 59, 47, 61, 56, 62, 157, 14, 75): fill `FrameStats::countedCost` and
  `countedCostName` for the chosen method AND the baseline (via OwnBaselineStats), computed live for the current
  view with the same counted kernel the winner used. Never present it as time or fps. 47/61 lose to SAH: show SAH
  as the baseline. 14's gain is in-sample: say so in Limit.
- TIMED winners: GPU/CPU time as in batch 1, the 2 s average is done by the panels.
- Put the recorded result in your Summary/Limit text (one plain sentence each), from .ignore/owner_decisions.md
  and the book page `doc/repport/ideas_book/winners/<id>*.tex` (it names its sources). The main session adds the
  RecordedFor sentence to the registry from your report: give the exact sentence and its decisions item.
- Show the flagged comparisons: 125 beside its constant-mask arm; 146 beside 162's tuned baseline; 160 beside V3;
  165: say its hardware record was invalid; 81: its time excludes the lookup and the 153 prebuilt trees.

## Same answers

Prove your feature decides as the winner did on the winner's own views: at least 4 views (or path frames), compare
your decisions (chosen split / cell / list / structure / tile lists) with the winner's recorded per-view outputs
in its run folder (preferred) or with its code run read only. Report the numbers. Any difference: find out why.

## Report (under 350 words)

Files and line counts; the example you copied from; your scene (mesh, views/path, source files); the same-answers
result; smoke results (`nosp_app --winners S10 --feature <ID> --smoke 120`: an own-scene feature ignores S10);
the live or counted comparison; ExtraMemoryBytes; the pictures you opened (direct mode and
`--gui-smoke 200 --gui-smoke-feature <ID>`); the exact RecordedFor sentence + item; what is not done.
