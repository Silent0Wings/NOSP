# Owner answers given today (full text in `.ignore/owner_decisions.md`)

- **35**: 112 recorded FAIL despite an INVALID record (A/A passed under the same load, margin 13-36 %); owner option: re-time from timing (~25 min).
- **36**: 128 gate reworded to "direction-cell pick", one value per mesh; 130 guard reported only, a PASS the most-common class matches is unearned (owner: "some algorithms perform consistently better depending on the mesh ... one algorithm can be best in all views for some kinds of meshes"); 131 one camera speed, gated; 133 runs with the families idea 72 counts (octree, k-d tree absent).
- **37**: guard rule split: selection ideas (128, 129, 130, 133 and similar) report the network-must-decide guard and mark unearned; culling/mask ideas keep the early stop. 121 and 122 stay BLOCKED.
- **38**: 129 gates only the kNN and boosted-tree arms; the train-chosen constant is the reported ablation; numpy booster fixed in config (no sklearn in the venv).
- **39**: gates of 130 and 133 confirmed; 131 for idea 56 = "the same split picked on >= 97 % of frames"; 132 masks: keep a group if ANY training view in the bucket keeps it; 132 CI over whole directions, the camera-path part removed. Reading without asking: a constant host answer makes 100 % reuse correct in 127/131 (report + unearned); idea 106's light-ball offset = 0.
- **40**: (a) 125 gate speed only; (b) 126 confirmed with A/A half-width 1 % (override of round 51 for 126 only); (c) 127, 131, 132 gates confirmed; (d) build idea 100b = idea 134; (e) 109 guard 95 % at shell 1.75, fresh seeds; (f) failure-breakdown helpers may be added to playground/_shared (new files only; done); (g) engine HeadroomEvaluator best constant train-only (done, not compiled).
- **41**: 113 full run 1 INCOMPLETE was a bug (read idea 95's state instead of idea 96's); fixed; that was its one re-run.
- **42**: 113 BLOCKED (budget); budget is a design value, not lowered without the owner.
- **43**: 114 BLOCKED; 114 added to the ideas re-run on 134 ([ambigious]).
- **44**: 115 BLOCKED; 103 and 115 added to the re-run-on-134 list ([ambigious]).
- **45**: 116 FAIL despite one INVALID load sample (as 112).
- **46**: 117 BLOCKED: culling-type, so item 37 keeps the stop; its guard sat after timing.
- **47**: 118 run 1 INCOMPLETE (A/A); fix: 50 -> 150 timed rounds.
- **48**: 118 BLOCKED (A/A at T100k still fails; looks systematic).
- Earlier, still in force: the owner rejected "some ideas fail because the gate is tight" only for 126's A/A; elsewhere the A/A limits are never loosened (round 51 item 9: only stop-the-run guards may be loosened, step by step, logged, confirmed on fresh seeds).
