# Full-size scene sessions on the bunny (2026-11-24)

Queue item `app-interactive-scene-full-runs`. Sandboxed runner as the app runs it
(`tools/training/.venv/Scripts/python.exe -I tools/sessions_sandbox/train_session.py --sandbox-session --idea <id> --mesh external/3d/bunny.obj.txt`),
full settings (not --quick), RTX 3080 Laptop GPU, one run at a time. Bunny: 4968 triangles, 89 groups.
GPU 43 to 48 C through the runs. Sessions in `%LOCALAPPDATA%\NOSP\sessions\20261124-0131*_bunny` / `20261124-0132*_bunny`.

Screenshots: the app (`build/bin/nosp_app.exe --gui-smoke-screen open --gui-smoke-shot ...`) opened each session from a scratch
LOCALAPPDATA holding only that session. 164's table load outlasts the 5 s hold, so its running screen was taken with
`--gui-smoke-main-menu-after 50` (`164_running_before.png`); `164_running.png` is the load screen at 32.4 s.

Live panel numbers below are a demo, not recorded.

| idea | status | estimate | actual (wall) | notes |
|---|---|---|---|---|
| 145 (base of 168/174) | failed, by design | 24.4 s | 3 s | stops at groups: "This mesh hides nothing from any view (0 removable cells), so 145 has nothing to learn." |
| 168 | failed, by design | 27.4 s | 3 s | same stop (it runs 145's stages first). No screenshot (no session to open). |
| 174 | failed, by design | 27.4 s | 3 s | same stop. No screenshot. |
| 149 (base of 171/175) | done | 9.3 s | 10 s (stages 5.9 s) | guard: shader vs torch 4.77e-06; hides 29.7 % of the parts on the held views, wrongly 1.77 % |
| 171 | done (reused the 149 session) | 5.0 s with base (12.3 s without) | 6 s (reuse 0.04 + scene 2.53 s) | scene S10/S40/S160 written |
| 169 | done | 33.1 s | 25 s (scene 2.5, fill 16.8, check 1.9 s) | FILL_CHECK 200 suns: wrongly_dropped_groups=0 of_visible_groups=11997 kept_share_pct=87.85 |
| 175 | done (reused the 149 session; fills its own sun table, the runner has no 169 reuse) | 36.1 s with base | 26 s (fill 17.6 s) | same FILL_CHECK line as 169 |
| 164 | done | 2.6 s + app open 38 s (298 to 463 MB) | 4 s + app open about 32 s | panel: 357.4 MB table |

Checks of the pictures (holes reported only, not a criterion):
- 149 (`149_running.png`): own camera path, bunny drawn at the bottom of the frame, panel complete. Demo: chosen 11 us vs whole mesh 11 us, 3 % slower; 60 of 89 groups drawn; 17.5 MB.
- 171 (`171_running.png`): S10, 10 bunnies, panel complete. Demo: chosen 37 us vs plain 29 us, 29 % slower; 606 vs 890 groups; 0.1 MB.
- 169 (`169_running.png`): S10 with ground plane and sun shadows. Demo: chosen 78 us vs all casters 62 us, 25 % slower; 810 vs 890 groups; 128.1 MB.
- 175 (`175_running.png`): S10 shaded frame with shadows. Demo: chosen 116 us vs plain shaded frame 130 us, 11 % faster; 1416 vs 1780 groups; 135.3 MB.
- 164 (`164_running_before.png`): tile grid with the 128 lights over the bunny. Demo: light-tile pairs 531 vs binned 214 (148.1 % more, counted, not time); list build 1.8 to 1.9 us, table hit 100 %; 357.4 MB.

Estimator: finished runs are within 30 % (169 -24 %, 175 -28 %; the fill stage alone is about 35 % high: 17 s vs 26.6 s).
It does not foresee the "nothing to learn" stop of 145/168/174 on the bunny (24 to 27 s shown, 3 s real): todo `app-interactive-estimates-scene-full`.
168 and 174 need a heavier mesh (the runner suggests dragon resolution 1) for a real full-size check: done below.

# Full-size scene sessions on the dragon, resolution 1 (2026-11-24, owner addition)

`external/3d/dragon_res1.obj.txt`, 871414 triangles, 13627 groups. Same runner, one at a time, each with a timeout (2x estimate,
at least 15 min) and a stall watch (log/progress unchanged AND GPU 0 % AND no CPU-time change for 15 min). No stall, no timeout.
GPU 41 to 52 C; heavy GPU work about 37 min in all (no cooldown due). Sessions `%LOCALAPPDATA%\NOSP\sessions\20261124-01*_dragon_res1`.
Order: 145, 168 and 174 (reuse 145), 149, 171 (reuses 149), 164, 169, 175 (reuses 149).
Screenshots in `dragon/`, taken with `--gui-smoke-screen open --gui-smoke-main-menu-after 25..60` (`<id>_running_before.png`).
Times are session.json start to end. Estimates: the first column is before the base existed, the second with the base present.

| idea | status | estimate (no base / with base) | actual | key log lines |
|---|---|---|---|---|
| 145 (base) | done | 229.7 s | 50 s (labels 21.1, train 19.1, table 3.3 s) | table of 288 buckets over 13627 groups; on 108 held-out far views keeps 94.8 % of the groups, 20.3 % visible, 0.09 % of visible groups dropped (holes, reported only) |
| 168 | done, reused 145 | 256.1 s / 6.3 s | 6 s | 288 buckets, 288 filled from training; scene S10/S40/S160 |
| 174 | done, reused 145 | 256.1 s / 6.3 s | 6 s | same table; bins built by the app at load |
| 149 (base) | done | 26.0 s | 18 s (stages 15.3 s) | guard: shader vs torch 4.34e-06; hides 45.0 % of the parts on the held views, wrongly 0.68 % |
| 171 | done, reused 149 | 52.4 s / 6.5 s | 6 s | scene written, network sha checked by the app |
| 169 | done | 2169.9 s | 1052 s (fill 1040.8 s) | FILL_CHECK 200 suns: wrongly_dropped_groups=6 of_visible_groups=1119126 kept_share_pct=68.42 |
| 175 | done, reused 149; refilled the sun table | 2189.8 s / 2170.2 s | 1045 s (fill 1033.2 s) | same FILL_CHECK; its mesh.sun.bin is byte-identical to the 169 session's |
| 164 | done | 3.5 s + app open 38 s | 3 s + app open under 60 s (not timed closer) | 128 lights, 108 held-out views |

175 does not reuse a 169 session: the runner (tools/sessions/ideas/x171.py) always runs 169's fill inside a 175 session, so the
17 min fill ran twice for the same table. Not changed (a missing reuse, not a runner bug); noted in todo `app-interactive-estimates-scene-full`.

Pictures (holes reported only, not a criterion); live numbers are a demo, not recorded:
- 168 (`dragon/168_running_before.png`): S10, 10 dragons, panel complete. Chosen 2680 us vs plain 2689 us, 0 % faster; 130620 vs 136270 groups; 5.0 MB.
- 174 (`dragon/174_running_before.png`): S10, panel complete. Chosen 2332 us vs plain 2897 us, 20 % faster; 130620 groups; 272.1 MB.
- 171 (`dragon/171_running_before.png`): S10, panel complete. Chosen 2041 us vs plain 3143 us, 35 % faster; 71485 vs 136270 groups; 11.4 MB.
- 169 (`dragon/169_running_before.png`): S10 with ground and sun shadows. Chosen 1115 us vs all casters 1409 us, 21 % faster; 96186 groups; 133.0 MB.
- 175 (`dragon/175_running_before.png`): shaded frame with shadows. Chosen 1787 us vs plain shaded frame 2561 us, 30 % faster; 167671 vs 272540 groups; 178.7 MB.
- 164 (`dragon/164_running_before.png`): tile grid on its own path, frame 15 of 108; the lit tiles sit mostly under the panel at this frame. Light-tile pairs 291 vs binned 171 (70.2 % more, counted, not time); 359.8 MB.

Estimate gaps on the dragon (more than 30 %): 145 -78 % (50 s vs 230 s), 149 -31 % (18 s vs 26 s), 169 -52 % (1052 s vs 2170 s),
175 -52 % (1045 s vs 2170 s). The fill model (28 min measured on 672k triangles) is about 2x high on this machine today.
168, 174, 171 and 164 are within 30 %.
