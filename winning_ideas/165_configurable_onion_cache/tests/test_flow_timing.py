"""Idea 165: the timing rules of the flow (frame rule, quick settings, the pinned measured command). These tests do not
run the flow or the tool; they check the rules the flow applies. Run with the other tests in this folder."""
import importlib.util
import json
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
IDEA = os.path.abspath(os.path.join(HERE, ".."))
REPO = os.path.abspath(os.path.join(IDEA, "..", ".."))
sys.path.insert(0, os.path.join(IDEA, "scripts"))
sys.path.insert(0, os.path.join(REPO, "playground", "_shared"))

import run_flow as F  # noqa: E402
import pipeline as P  # noqa: E402


def _load_149_core():
    """Idea 149's visibility_core, read only (its frame_cost is the rule the flow must follow)."""
    path = os.path.join(REPO, "playground", "149_gpu_resident_visibility", "scripts", "visibility_core.py")
    spec = importlib.util.spec_from_file_location("v149_for_tests", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_frame_rule_is_149s_frame_cost():
    V = _load_149_core()
    rng = np.random.default_rng(3)
    for _ in range(200):
        cold = rng.uniform(9e3, 3e4)
        warm = rng.uniform(9e3, 3e4)
        sub = rng.uniform(0.0, 4e3)
        dec = rng.uniform(0.0, 200.0)
        rec = {"cold_ns": str(cold), "warm_ns": str(warm), "host_submit_ns": str(sub), "host_decide_ns": str(dec)}
        want = float(V.frame_cost([cold], [warm], [sub], [dec], "x")[0])
        assert F._frame(rec) == pytest.approx(want, rel=1e-12)


def test_frame_rule_takes_the_max_of_gpu_and_submit():
    rec = {"cold_ns": "10000", "warm_ns": "8000", "host_submit_ns": "20000", "host_decide_ns": "100"}
    assert F._frame(rec) == pytest.approx(20100.0)  # submit wins; the GPU mean is 9000
    rec = {"cold_ns": "10000", "warm_ns": "8000", "host_submit_ns": "2000", "host_decide_ns": "100"}
    assert F._frame(rec) == pytest.approx(9100.0)  # GPU mean wins


def test_quick_settings_are_149s_rounds():
    cfg = json.load(open(os.path.join(IDEA, "configs", "configurable_onion_cache.json"), encoding="utf-8"))
    assert cfg["repeats"]["quick"] == 20 and cfg["warmup"]["quick"] == 5
    assert cfg["warm_cycles"] == 4 and cfg["frames"] == 64
    assert cfg["pin_cores"] == "4,5"
    assert len(cfg["quick_grid"]) == 2
    assert {p["protocol"] for p in cfg["quick_grid"]} == {"per_view", "tour"}


def test_v2_setting_args_per_protocol():
    base = F._setting_args({"K": 1, "zone_deg": 2.0, "search": "linear"}, "per_view")
    assert base[:2] == ["--anchors", "1"]
    assert "--protocol" in base and base[base.index("--protocol") + 1] == "view"
    tour = F._setting_args({"K": 1, "zone_deg": 2.0, "search": "linear"}, "tour")
    assert tour[tour.index("--protocol") + 1] == "tour"
    assert base[base.index("--zone-deg") + 1] == "2.0"


def test_timed_run_is_not_nested_in_a_measured_window(tmp_path, monkeypatch):
    """The run queue times the whole flow in ONE measured window (cores 4,5, the hardware record). A tool call must not
    start tools/bench/run_measured.py again (the inner call exits 3: the lock is already held)."""
    captured = {}

    def fake_run(cmd, **kw):
        captured["cmd"] = list(cmd)
        captured["ok"] = kw.get("ok_codes")
        raise F.fc.StepFailed("stop after capture")

    monkeypatch.setattr(F.fc, "run", fake_run)
    with pytest.raises(F.fc.StepFailed):
        F._run_time(None, "", "T100k_1", [924], "poses.csv", ["whole=whole"], [], tmp_path, "t",
                    rig=[1.0, 0.5, 0.5], unit=3.0, frames=64, repeats=20, warmup=5)
    cmd = captured["cmd"]
    assert "run_measured.py" not in " ".join(cmd)
    assert "--pin-cores" not in cmd and "--record-dir" not in cmd
    assert cmd[0] == str(F.TOOL)
    assert cmd[cmd.index("--warm-cycles") + 1] == "4"
    assert cmd[cmd.index("--repeats") + 1] == "20" and cmd[cmd.index("--warmup") + 1] == "5"
    assert captured["ok"] == (0, 3, 5)


def test_power_and_gl_exit_codes_are_incomplete(tmp_path, monkeypatch):
    for code in (3, 5):
        monkeypatch.setattr(F.fc, "run", lambda cmd, code=code, **kw: type("P", (), {"returncode": code})())
        with pytest.raises(F.Incomplete):
            F._run_time(None, "", "T100k_1", [924], "poses.csv", ["whole=whole"], [], tmp_path, "t",
                        rig=[1.0, 0.5, 0.5], unit=3.0, frames=64, repeats=20, warmup=5)


def test_first_view_is_primed_and_the_timed_copy_wins(tmp_path, monkeypatch):
    """The rows file starts with a priming copy of the first view; the parser keeps the last copy of each view."""
    def fake_run(cmd, **kw):
        raise F.fc.StepFailed("stop after capture")

    monkeypatch.setattr(F.fc, "run", fake_run)
    with pytest.raises(F.fc.StepFailed):
        F._run_time(None, "", "T100k_1", [924, 925], "poses.csv", ["whole=whole"], [], tmp_path, "t",
                    rig=[1.0, 0.5, 0.5], unit=3.0, frames=64, repeats=20, warmup=5)
    lines = (tmp_path / "t_rows.txt").read_text(encoding="utf-8").split()
    assert lines == ["924", "924", "925"]
    text = "\n".join([
        "view,arm,cold_ns,warm_ns,host_submit_ns,host_decide_ns",
        "924,base,1,1,1,1",
        "924,base,5000,5000,5000,50",
        "925,base,6000,6000,6000,60",
    ]) + "\n"
    path = tmp_path / "x_time.csv"
    path.write_text(text, encoding="utf-8")
    rows = F._parse_time(path)["rows"]
    assert rows[(924, "base")]["cold_ns"] == "5000"
