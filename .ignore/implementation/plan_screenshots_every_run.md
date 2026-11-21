# Plan: screenshots of every run (owner rule 2026-11-21, PLAYGROUND_RULES 17, owner_decisions 226-227)

Code: `tools/runq/pictures.py` (grab, grab_renderdoc, pictures.json, gate), hooks in `lanes.py`, `record_verdict.py`,
`graduate_if_clean.py`; tests `tools/runq/tests/test_pictures.py`.

- Taking: after the measured window of a quick or full run of a rendering idea (timed lock already released, lane A
  idle), `lanes.py` calls `pictures.capture_for_run`: (a) start the idea's tool (config `pictures` declaration, else
  config `tool` + `--mode selfcheck` when its source has one), PowerShell/user32 window grab x3 (PrintWindow, screen
  copy when flat); (b) else RenderDoc: `qrenderdoc.exe --python` injects, triggers a capture, saves the swap-chain
  texture of the frame, minimized without focus; (c) else zero pictures with a reason. Logged as `PICTURES <idea> <mode>: N taken, unchecked`.
- Rendering or not: config key `"renders"`; else heuristic on `cpp/` (glfwCreateWindow, InitWindow, GL context calls);
  the deciding rule is written into pictures.json.
- Gate: `record_verdict.py` (not --dry-run) and `graduate_if_clean.py` (check `pictures`) refuse on status 3 / 4 / 2
  (2 only for rendering ideas). The main session opens the PNGs and runs `pictures.py confirm <run> --note "..."` (`--bad`).
- Cut-over: `pictures.CUTOVER_UTC` (one place); runs that ended before it (verdict `finished_utc`) are not gated.
- Override: `--no-pictures-reason WHY` on both tools; written into pictures.json (`override`).
- Known limits: tools that open a hidden window (FLAG_WINDOW_HIDDEN, e.g. x175) give no window grab; RenderDoc sees a
  present but no draw in a selfcheck. Such ideas need a `pictures` declaration or the override until their tool has a
  visible screenshot mode (an idea-side change, not done here).
