"""Idea 231 config checks (no GPU, no tool, seconds). Run: python -B test_config.py"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
CFG = json.loads((HERE / "configs" / "splat_onion.json").read_text(encoding="utf-8"))
REF220 = json.loads((REPO / "playground" / "220_opacity_stop_real_scenes" / "configs" / "opacity_stop.json").read_text(encoding="utf-8"))
REF230 = json.loads((REPO / "playground" / "230_splat_cells_view_stop" / "configs" / "splat_cells.json").read_text(encoding="utf-8"))
RUN_FLOW = (HERE / "scripts" / "run_flow.py").read_text(encoding="utf-8")


def _ints_under(obj, keys, out):
    """Collect every integer stored under a key named in keys (seeds and id bases), recursively."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in keys and isinstance(v, int):
                out.append(v)
            _ints_under(v, keys, out)
    elif isinstance(obj, list):
        for v in obj:
            _ints_under(v, keys, out)
    return out


def test_arms_and_roles():
    names = [a["name"] for a in CFG["arms"]]
    assert len(names) == 11 and len(set(names)) == 11
    assert CFG["baseline_arm"] == "base_t03" and CFG["twin_arm"] == "base_twin"
    assert CFG["second_baseline_arm"] == "const_t05" and CFG["second_twin_arm"] == "const_twin"
    assert CFG["judged_arms"] == ["onion"] and CFG["deciding_arm"] == "onion"
    spec = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert spec["base_t03"] == "stop:0.03" and spec["const_t05"] == "stop:0.05"


def test_timed_arms():
    timed = CFG["timed_arms"]
    assert len(timed) == 9 and len(set(timed)) == 9
    assert set(timed) <= {a["name"] for a in CFG["arms"]}
    for needed in ("base_t03", "base_twin", "const_t05", "const_twin", "onion"):
        assert needed in timed


def test_gate_text_owner_sentences():
    gate = CFG["gate_text"]
    assert "PASS when, on all four real scenes" in gate
    assert "30 dB or more" in gate
    assert "winner 220's arm (stop 0.03)" in gate
    assert "`const_t05`" in gate
    assert "memory" in gate


def test_gate_criteria_in_flow():
    for crit in ("median_ratio_below_1", "ci_upper_below_1", "median_ratio_vs_const_below_1",
                 "ci_upper_vs_const_below_1", "all_views_at_level"):
        assert f'"{crit}"' in RUN_FLOW, crit


def test_floor_and_calib():
    assert CFG["quality"]["level_db"] == 30.0
    assert CFG["quality"]["calib_level_db"] == 30.5


def test_ladder_and_grid():
    assert CFG["ladder"] == [0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20]
    assert len(CFG["ladder"]) == 8
    assert CFG["contrib_eps_grid"][-1] == 0
    assert CFG["contrib_eps_grid"] == [0.02, 0.01, 0.005, 0.002, 0]


def test_seeds_and_id_bases_new():
    mine = _ints_under(CFG["views"], {"seed", "id_base"}, [])
    other = []
    for ref in (REF220, REF230):
        other += _ints_under(ref, {"seed", "id_base"}, [])
    other += _ints_under(json.loads((REPO / "playground" / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json")
                                    .read_text(encoding="utf-8")), {"seed", "id_base"}, [])
    assert not set(mine) & set(other), sorted(set(mine) & set(other))


def test_limits_twice_estimates():
    for name, rec in CFG["stages"].items():
        if isinstance(rec, dict):
            assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name


def test_pins_equal_220():
    ref = {s["name"]: s for s in REF220["scenes"]}
    for sc in CFG["scenes"]:
        for field in ("file", "sha256", "splats", "up", "position", "look_at"):
            assert sc[field] == ref[sc["name"]][field], (sc["name"], field)
    assert CFG["quick_scene"]["sha256"] == REF220["quick_scene"]["sha256"]


def test_parent_scripts_match():
    assert CFG["parent_scripts"] == "playground/230_splat_cells_view_stop/scripts"
    assert set(CFG["parent_pins"]) == {f"{CFG['parent_scripts']}/{f}"
                                       for f in ("cells_core.py", "tree_flat.py", "fit_trees.py")}


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
