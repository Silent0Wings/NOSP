# Pre-build checklist (resume file section 3, plus today's lessons)

Check every item BEFORE building an idea:

1. Every stage creates its own output folder before the tool or torch writes there (113's train stage missed it).
2. Config: no empty source roots or empty pin dicts that the flow rejects; `cpu_required` and `renderer_required` set; pins filled by pin_config.py after the build.
3. **`cpu_required` must match what the check compares**: 117 compares against the tool's PROCESSOR_IDENTIFIER header, so it needs "AMD64 Family 25 Model 80", not "AMD Ryzen 9 5900HS". 116 passed with the product name (its check reads another source); 126 and 131 still list the product name: check which source each compares before their runs.
4. The tool exports `NvOptimusEnablement` and `AmdPowerXpressRequestHighPerformance` when the gate needs the RTX 3080.
5. Stage outputs stored relative to `ctx.root`, read back with `ctx.root`; **source states read from the right idea** (113 read idea 95's state, idea 96's own source, instead of idea 96's run: `run96` vs `run`).
6. Module names unique.
7. Tests that assert empty pins or no README card must accept filled pins (113 test fixed).
8. **The network guard runs before any timed stage.** Missed for 117 (its guard sits in score; the whole timing ran before "keeps everything" stopped it). Added to 115 (output-only removal check at the start of the timing stage). 118's guard needs the tool's per-frame records, so it stays late. For ideas that read idea 100's or 103's networks, the early guard saves hours (114, 115 blocked before timing).
9. Build logs named `.txt`, not `.log`.
10. **Self-check cases must be feasible**: 114's self-check expected an order for keys {7, 7, 8} with no repeat across rounds, impossible by construction (fixed to {7, 8, 9}).
11. **Worker-added arms**: check every call site of a function whose signature the worker changed (118: `arm_tokens(weights)` missed the new `growth_tau`).
12. **Degenerate-by-data vs bug**: when a guard says "keeps everything", compare the learned table with the constant and quantile ablations (117: all equal to the full radius, so it is the data, BLOCKED, not a bug).
13. Quick runs use tiny meshes (quick_pair): a quick result that looks good (117 0.76, 119 0.82) or bad (116 1.88, 118 5.3) does not predict the full run; a quick A/A failure with 3 rounds is normal.
14. The pinned A/A needs enough rounds: 112 needed 25 (10 failed); 118 failed even at 150 (systematic offset at T100k), so more rounds do not always help.
15. Large outputs: run outputs are committed (106 is ~1 GB, 116 ~0.5 GB); `.gitattributes` now marks *.f32, *.bin, *.npy, *.npz, *.onnx, *.pt, *.mask, *.nospds, *.nospvis binary (autocrlf is true).
