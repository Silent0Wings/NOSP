"""pictures.py: the file, confirm, status codes, the render rule, the gate in record_verdict and graduate_if_clean,
and lanes.py's PICTURES pass (never inside the measured window). Fake PNGs, no PowerShell, no RenderDoc."""
from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import pytest

import lanes
import pictures as P
import record_verdict as rv
import test_lanes as TLN
from conftest import IDEA, VERDICT
from test_graduate_if_clean import IDEA as GIDEA, VERDICT_OK, make_tree, run_main

NEW = "2026-11-22T10:00:00+00:00"      # after the cut-over
OLD = "2026-11-17T00:20:00+00:00"      # before it


def fake_png(path: Path, w: int = 8, h: int = 6) -> Path:
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d))
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * w for _ in range(h))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


def with_pictures(run: Path, n: int = 2, renders: bool = True) -> dict:
    ents = [P.picture_entry(run, fake_png(run / "pictures" / f"w{i}.png"), P.HOW_WINDOW, f"t={i} s", False, "PrintWindow")
            for i in range(n)]
    return P.write_pictures(run, renders, "test", ents)


# ---------------------------------------------------------------------------------------------- file and status

def test_schema_round_trip_and_entry_fields(tmp_path):
    rec = with_pictures(tmp_path, 2)
    back = P.load(tmp_path)
    assert back == rec and back["schema"] == 1 and back["checked"] is None
    e = back["pictures"][0]
    assert e["path"] == "pictures/w0.png" and len(e["sha256"]) == 64 and (e["width"], e["height"]) == (8, 6)
    assert e["how"] == P.HOW_WINDOW and e["at"] == "t=0 s"


def test_invalid_file_is_reported(tmp_path):
    (tmp_path / P.FILE_NAME).write_text(json.dumps({"schema": 9, "renders": 1, "pictures": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        P.load(tmp_path)


def test_status_codes(tmp_path):
    assert P.status(tmp_path)[0] == 2                        # no file
    P.write_pictures(tmp_path, True, "r", [], "tool exits at once")
    assert P.status(tmp_path)[0] == 2                        # file, zero pictures
    with_pictures(tmp_path)
    assert P.status(tmp_path)[0] == 3                        # unchecked
    P.confirm(tmp_path, "grid and box drawn")
    assert P.status(tmp_path)[0] == 0
    P.confirm(tmp_path, "black frame", ok=False)
    assert P.status(tmp_path)[0] == 4
    assert P.load(tmp_path)["checked"]["by"] == "main session"


def test_confirm_needs_pictures_note_and_untouched_files(tmp_path):
    with pytest.raises(ValueError):
        P.confirm(tmp_path, "x")
    with_pictures(tmp_path)
    with pytest.raises(ValueError):
        P.confirm(tmp_path, " ")
    (tmp_path / "pictures" / "w0.png").write_bytes(b"other")
    with pytest.raises(ValueError, match="changed"):
        P.confirm(tmp_path, "x")


def test_cli_status_exit_codes(tmp_path):
    assert P.main(["status", str(tmp_path)]) == 2
    with_pictures(tmp_path)
    assert P.main(["status", str(tmp_path)]) == 3
    assert P.main(["confirm", str(tmp_path), "--note", "ok picture"]) == 0
    assert P.main(["status", str(tmp_path)]) == 0
    assert P.main(["confirm", str(tmp_path), "--note", "black", "--bad"]) == 0
    assert P.main(["status", str(tmp_path)]) == 4


def test_adding_pictures_clears_an_earlier_check(tmp_path):
    with_pictures(tmp_path, 1)
    P.confirm(tmp_path, "fine")
    P.add_pictures(tmp_path, [P.picture_entry(tmp_path, fake_png(tmp_path / "pictures" / "new.png"), P.HOW_OWN, "frame 1")])
    assert P.status(tmp_path)[0] == 3


def test_grab_output_parser():
    pics, err = P.parse_grab_output("PIC|C:\\a\\w01.png|PrintWindow|1302|776|False\n"
                                    "PIC|C:\\a\\w02.png|screen region|10|10|True\n")
    assert [p["method"] for p in pics] == ["PrintWindow", "screen region"] and pics[1]["blank"] and err == ""
    assert P.parse_grab_output("ERR|no visible window")[1] == "no visible window"


def test_grab_uses_the_runner(tmp_path):
    seen = {}

    def runner(script, args, timeout):
        seen["args"] = args
        return 0, f"PIC|{tmp_path / 'w01.png'}|PrintWindow|8|6|False"
    pics, err = P.grab(tmp_path, count=1, pid=42, runner=runner)
    assert len(pics) == 1 and err == "" and "42" in seen["args"]
    with pytest.raises(ValueError):
        P.grab(tmp_path)


# ---------------------------------------------------------------------------------------------- the render rule

def idea_tree(root: Path, cpp_text=None, cfg=None) -> Path:
    d = root / "i"
    (d / "configs").mkdir(parents=True)
    (d / "configs" / "c.json").write_text(json.dumps(cfg or {"x": 1}), encoding="utf-8")
    if cpp_text is not None:
        (d / "cpp" / "src").mkdir(parents=True)
        (d / "cpp" / "src" / "t.cpp").write_text(cpp_text, encoding="utf-8")
    return d


def test_render_rule_heuristic(tmp_path):
    ok, rule = P.renders_decision(idea_tree(tmp_path / "a", 'int main(){ InitWindow(1,1,"x"); }'))
    assert ok and "heuristic" in rule and "InitWindow" in rule
    ok, rule = P.renders_decision(idea_tree(tmp_path / "b", "auto w = glfwCreateWindow(1,1,0,0,0);"))
    assert ok and "glfwCreateWindow" in rule
    ok, rule = P.renders_decision(idea_tree(tmp_path / "c", "int main(){}"))
    assert not ok and "heuristic" in rule
    ok, _ = P.renders_decision(idea_tree(tmp_path / "d"))
    assert not ok


def test_render_rule_config_key_wins(tmp_path):
    ok, rule = P.renders_decision(idea_tree(tmp_path / "a", "InitWindow(", {"renders": False}))
    assert not ok and '"renders": false' in rule
    ok, rule = P.renders_decision(idea_tree(tmp_path / "b", "int main(){}", {"renders": True}))
    assert ok and '"renders": true' in rule


# ---------------------------------------------------------------------------------------------- the gate

def gate_repo(tmp_path: Path, finished: str, renders: bool = True) -> Path:
    root = make_tree(tmp_path, verdict={**VERDICT_OK, "finished_utc": finished})
    if renders:
        (root / "playground" / GIDEA / "configs" / "r.json").write_text('{"renders": true}', encoding="utf-8")
    return root


def run_dir_of(root: Path) -> Path:
    return root / "playground" / "_output" / GIDEA / "full"


def test_gate_blocks_unchecked_then_passes_after_confirm(tmp_path):
    root = gate_repo(tmp_path, NEW)
    g = P.gate(root, GIDEA)
    assert not g.ok and "no pictures" in g.text and str(run_dir_of(root)) in g.text
    with_pictures(run_dir_of(root))
    g = P.gate(root, GIDEA)
    assert not g.ok and "unchecked" in g.text and "pictures.py confirm" in g.text
    P.confirm(run_dir_of(root), "looked, fine")
    assert P.gate(root, GIDEA).ok
    P.confirm(run_dir_of(root), "black", ok=False)
    g = P.gate(root, GIDEA)
    assert not g.ok and "BAD" in g.text


def test_gate_old_run_and_non_rendering_pass(tmp_path):
    assert P.gate(gate_repo(tmp_path / "o", OLD), GIDEA).ok                       # before the cut-over
    root = gate_repo(tmp_path / "n", NEW, renders=False)                          # heuristic: no cpp -> not rendering
    assert P.gate(root, GIDEA).ok
    P.write_pictures(run_dir_of(root), False, "cfg", [])
    assert P.gate(root, GIDEA).ok


def test_gate_zero_pictures_blocks_a_rendering_idea(tmp_path):
    root = gate_repo(tmp_path, NEW)
    P.write_pictures(run_dir_of(root), True, "cfg", [], "tool draws offscreen")
    g = P.gate(root, GIDEA)
    assert not g.ok and "offscreen" in g.text


def test_gate_override_is_recorded(tmp_path):
    root = gate_repo(tmp_path, NEW)
    g = P.gate(root, GIDEA, "full", "tool renders offscreen only")
    assert g.ok and g.override_used
    P.record_override(root, GIDEA, "full", "tool renders offscreen only")
    assert P.load(run_dir_of(root))["override"]["reason"] == "tool renders offscreen only"


def test_graduate_refuses_until_confirmed(tmp_path, capsys):
    root = gate_repo(tmp_path, NEW)
    rc, calls = run_main(root, "--apply")
    out = capsys.readouterr().out
    assert rc == 4 and calls == [] and "FAIL pictures:" in out and "REFUSED" in out
    with_pictures(run_dir_of(root))
    P.confirm(run_dir_of(root), "fine")
    rc, calls = run_main(root, "--apply")
    assert rc == 0 and len(calls) == 1


def test_graduate_override_recorded_and_old_run_unaffected(tmp_path):
    root = gate_repo(tmp_path / "a", NEW)
    rc, calls = run_main(root, "--apply", "--no-pictures-reason", "offscreen tool")
    assert rc == 0 and len(calls) == 1
    assert P.load(run_dir_of(root))["override"]["reason"] == "offscreen tool"
    rc, _ = run_main(gate_repo(tmp_path / "b", OLD), "--apply")
    assert rc == 0


def test_record_verdict_gate(repo, handoffs, capsys):
    out = repo / "playground" / "_output" / IDEA / "full"
    (out / "verdict.json").write_text(json.dumps({**VERDICT, "finished_utc": NEW}), encoding="utf-8")
    (repo / "playground" / IDEA / "configs").mkdir(parents=True, exist_ok=True)
    (repo / "playground" / IDEA / "configs" / "r.json").write_text('{"renders": true}', encoding="utf-8")
    argv = [IDEA, "--repo", str(repo), "--no-docs", "--handoff", str(handoffs[0])]
    assert rv.main(argv + ["--dry-run"]) == 0                        # a dry run is never gated
    assert rv.main(argv) == 4 and "REFUSED" in capsys.readouterr().out
    with_pictures(out)
    assert rv.main(argv) == 4                                        # unchecked
    P.confirm(out, "fine")
    assert rv.main(argv) == 0
    assert P.load(out)["override"] is None


def test_record_verdict_override_and_old_run(repo, handoffs):
    out = repo / "playground" / "_output" / IDEA / "full"
    (repo / "playground" / IDEA / "configs").mkdir(parents=True, exist_ok=True)
    (repo / "playground" / IDEA / "configs" / "r.json").write_text('{"renders": true}', encoding="utf-8")
    argv = [IDEA, "--repo", str(repo), "--no-docs", "--handoff", str(handoffs[0])]
    assert rv.main(argv) == 0                                        # the fixture verdict ended 2026-11-17: old
    (out / "verdict.json").write_text(json.dumps({**VERDICT, "finished_utc": NEW}), encoding="utf-8")
    assert rv.main(argv + ["--no-pictures-reason", "offscreen"]) == 0
    assert P.load(out)["override"]["reason"] == "offscreen"


# ---------------------------------------------------------------------------------------------- lanes

@pytest.fixture
def lrepo(tmp_path, monkeypatch):
    monkeypatch.setattr(lanes, "pin_problems", lambda cfg_path, pin_tool=None: [])
    monkeypatch.delenv(lanes.ALLOW_CPU_TRAIN_ENV, raising=False)
    r = tmp_path / "lrepo"
    (r / "playground" / "_shared").mkdir(parents=True)
    (r / "playground" / "_shared" / "pipeline.py").write_text("# shared\n", encoding="utf-8")
    return r


class PicSystem(TLN.FakeSystem):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.pic_calls = []

    def take_pictures(self, idea, mode, cfg):
        self.pic_calls.append((idea, mode, self.t))
        self.t += 5
        run = cfg.repo / "playground" / "_output" / idea / mode
        f = fake_png(run / "pictures" / "window_01.png")
        return P.Outcome(True, "heuristic: x", P.HOW_WINDOW, [f])


def render_idea(repo, name):
    d = TLN.make_idea(repo, name, cpp=True)
    (d / "cpp" / "main.cpp").write_text('int main(){ InitWindow(1,1,"x"); }\n', encoding="utf-8")
    (repo / "playground" / "_output" / name / "quick").mkdir(parents=True)


def test_lanes_logs_pictures_after_the_window_never_inside(lrepo, tmp_path):
    render_idea(lrepo, "40_r")
    fake = PicSystem(durations={"quick": 300})
    lz = lanes.Lanes(lanes.parse_queue("40_r --quick-only"), TLN.config(lrepo, tmp_path), fake)
    lz.run()
    log = "\n".join(lz.lines)
    assert "PICTURES 40_r window grab: 1 taken, unchecked" in log and "window_01.png" in log
    assert "SUMMARY pictures unchecked 40_r quick" in log
    (idea, mode, t), = fake.pic_calls
    (ws, we, _), = TLN.windows(lz)
    assert mode == "quick" and t >= we                      # after the window ended, never inside it
    assert not (tmp_path / "lock" / "TIMED_RUN.lock").exists()   # the timed lock was already released


def test_lanes_non_rendering_idea_and_no_pictures_switch(lrepo, tmp_path):
    TLN.make_idea(lrepo, "41_n")
    lz = lanes.Lanes(lanes.parse_queue("41_n --quick-only"), TLN.config(lrepo, tmp_path), TLN.FakeSystem())
    lz.run()
    assert any("PICTURES 41_n quick: not a rendering idea" in l for l in lz.lines)
    render_idea(lrepo, "42_r")
    fake = PicSystem()
    lz = lanes.Lanes(lanes.parse_queue("42_r --quick-only"), TLN.config(lrepo, tmp_path / "b", pictures=False), fake)
    lz.run()
    assert fake.pic_calls == []


def test_lanes_none_is_logged_with_the_reason(lrepo, tmp_path):
    render_idea(lrepo, "43_r")

    class NoPics(PicSystem):
        def take_pictures(self, idea, mode, cfg):
            return P.Outcome(True, "heuristic: x", "", [], "window grab: no visible window; renderdoc: no frame")
    lz = lanes.Lanes(lanes.parse_queue("43_r --quick-only"), TLN.config(lrepo, tmp_path), NoPics())
    lz.run()
    assert any("PICTURES 43_r: none (window grab: no visible window" in l for l in lz.lines)


def test_lanes_plan_takes_no_pictures(lrepo, tmp_path):
    render_idea(lrepo, "46_r")
    fake = PicSystem()
    lz = lanes.Lanes(lanes.parse_queue("46_r --quick-only"), TLN.config(lrepo, tmp_path), fake, plan=True)
    lz.run()
    assert fake.pic_calls == []


def test_capture_for_run_writes_file_for_non_rendering_idea(lrepo):
    TLN.make_idea(lrepo, "44_n")
    run = lrepo / "playground" / "_output" / "44_n" / "quick"
    run.mkdir(parents=True)
    o = P.capture_for_run(lrepo, "44_n", "quick")
    assert not o.renders and P.load(run)["renders"] is False


def test_capture_for_run_window_then_renderdoc_then_none(lrepo, monkeypatch):
    render_idea(lrepo, "45_r")
    run = lrepo / "playground" / "_output" / "45_r" / "quick"

    class Proc:
        pid = 1
    monkeypatch.setattr(P, "_start", lambda exe, args: Proc())
    monkeypatch.setattr(P, "kill_tree", lambda pid: None)

    def good_grab(out_dir, count, interval, pid=None, **kw):
        return [{"path": fake_png(Path(out_dir) / f"window_{i}.png"), "method": "PrintWindow", "width": 8, "height": 6,
                 "blank": False} for i in range(count)], ""
    monkeypatch.setattr(P, "grab", good_grab)
    o = P.capture_for_run(lrepo, "45_r", "quick")
    assert o.mode == P.HOW_WINDOW and len(o.files) == 3 and P.status(run)[0] == 3

    def rd_ok(exe, png, *a, **k):
        fake_png(Path(png))
        return {"frame": 7, "source": "swap chain texture"}, ""
    monkeypatch.setattr(P, "grab", lambda *a, **k: ([], "no visible window found"))
    monkeypatch.setattr(P, "grab_renderdoc", rd_ok)
    o = P.capture_for_run(lrepo, "45_r", "quick")
    assert o.mode == P.HOW_RENDERDOC and len(o.files) == 1
    assert P.load(run)["pictures"][0]["at"] == "frame 7"
    monkeypatch.setattr(P, "grab_renderdoc", lambda *a, **k: (None, "no frame was presented"))
    o = P.capture_for_run(lrepo, "45_r", "quick")
    assert o.files == [] and "no visible window" in o.reason and "no frame was presented" in o.reason
    assert P.status(run)[0] == 2
