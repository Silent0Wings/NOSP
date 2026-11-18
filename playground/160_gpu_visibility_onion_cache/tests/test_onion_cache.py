"""Unit tests of idea 160 (the onion-cache twin of idea 149). Small: the gate on synthetic numbers, the config pins, the
tool pin, and idea 149's cache rule on a synthetic camera path. The tool's self-check runs only when the tool is built.
No flow run, no timing.

    tools/training/.venv/Scripts/python.exe -m pytest playground/160_gpu_visibility_onion_cache/tests -q
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(REPO / "playground" / "149_gpu_resident_visibility" / "scripts"))  # idea 149 rules, imported
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import onion_gate as OG  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import GateSpec  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "gpu_visibility_onion_cache.json").read_text(encoding="utf-8"))
CFG149 = json.loads((REPO / "playground/149_gpu_resident_visibility/configs/gpu_resident_visibility.json")
                    .read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]
RIG = np.array([1.0, 0.5, 0.5])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _unit(v2_live=0.9, v2_whole=0.9, ci_live=0.97, ci_whole=0.97, others=None):
    """One tier of score-stage numbers. `others` overrides the medians of V1, V3, V4 against live."""
    def pair(med, ci):
        return {"median": med, "ci_upper": ci}
    vs_live = {v: pair(1.2, 1.3) for v in ("v1", "v3", "v4")}
    vs_live["v2"] = pair(v2_live, ci_live)
    for v, med in (others or {}).items():
        vs_live[v] = pair(med, 1.3)
    vs_whole = {v: pair(1.2, 1.3) for v in ("v1", "v3", "v4")}
    vs_whole["v2"] = pair(v2_whole, ci_whole)
    return {"meshes": ["T_1", "T_2", "T_3"], "vs_live": vs_live, "vs_whole": vs_whole}


def _three(**kw):
    return {"T100k": _unit(**kw), "T250k": _unit(**kw), "T500k": _unit(**kw)}


# -- the gate: V2 alone ------------------------------------------------------------------------------------------------

def test_gate_is_v2_alone_with_the_standard_criteria():
    assert OG.GATED == "v2" and OG.REPORTED == ("v1", "v3", "v4")
    assert OG.UNITS_EXPECTED == 3
    assert isinstance(OG.GATE_SPEC, GateSpec)
    assert OG.GATE_SPEC.quantifier == "every" and OG.GATE_SPEC.unit == "tier"
    assert [c.describe() for c in OG.GATE_SPEC.criteria] == [
        "median_ratio_vs_live < 1", "ci_upper_vs_live < 1", "median_ratio_vs_whole < 1", "ci_upper_vs_whole < 1"]
    assert OG.GATE_SPEC.model_scored is False  # a cache idea: no model's own predictions (as idea 147)


def test_v2_passes_when_it_beats_both_baselines_on_every_tier():
    res = OG.gated_result(_three(v2_live=0.9, v2_whole=0.95, ci_live=0.97, ci_whole=0.99))
    assert res.verdict == "PASS" and (res.passed, res.total) == (3, 3)


def test_v2_fails_when_one_tier_is_not_below_the_whole_mesh():
    units = _three()
    units["T250k"] = _unit(v2_whole=1.02)  # median above 1 against the whole mesh on one tier
    res = OG.gated_result(units)
    assert res.verdict == "FAIL" and res.passed == 2 and res.failing_units == ("T250k",)


def test_v2_fails_when_only_the_confidence_range_crosses_one():
    units = _three()
    units["T500k"] = _unit(ci_live=1.01)  # the median is below 1 but the 95 % upper end is not
    res = OG.gated_result(units)
    assert res.verdict == "FAIL" and res.failing_units == ("T500k",)


def test_a_reported_variant_faster_than_v2_does_not_change_the_gate_but_is_named():
    units = _three(v2_live=0.95)
    units["T100k"] = _unit(v2_live=0.95, others={"v1": 0.80})  # V1 faster than V2 on one tier
    res = OG.gated_result(units)
    assert res.verdict == "PASS"  # the gate is V2's numbers alone
    faster = OG.faster_than_gated(units)
    assert faster["T100k"] == ["v1"]
    assert faster["T250k"] == [] and faster["T500k"] == []


def test_a_tier_missing_is_a_fail_never_a_pass():
    units = _three()
    del units["T500k"]
    res = OG.gated_result(units)
    assert res.verdict == "FAIL" and "only 2/3" in res.detail


def test_a_nan_median_fails_that_tier():
    units = _three()
    units["T100k"] = _unit(v2_live=float("nan"))
    res = OG.gated_result(units)
    assert res.verdict == "FAIL" and res.failing_units == ("T100k",)


def test_rows_carry_only_v2_numbers():
    rows = OG.rows_for_gate(_three(v2_live=0.9))
    assert len(rows) == 3
    assert all(r["gated_variant"] == "v2" and r["median_ratio_vs_live"] == 0.9 for r in rows)


# -- config and pins ----------------------------------------------------------------------------------------------------

def test_config_declares_the_v2_gate_as_the_owner_split_it():
    g = CFG["gate"]
    assert g["declared"] is True and g["status"] == "DECLARED" and g["gated_variant"] == "v2"
    assert sorted(g["reported_variants"]) == ["v1", "v3", "v4"] and g["no_room_tiers"] == []


def test_config_points_at_the_parent_tool_and_its_pin():
    assert CFG["tool"] == CFG149["tool"]
    assert CFG["tool_sha256"] == CFG149["tool_sha256"]
    assert len(CFG["tool_sha256"]) == 64 and CFG["parent_idea"] == "playground/149_gpu_resident_visibility"


def test_config_keeps_the_measurement_settings_of_idea_149():
    for key in ("seeds", "quick_seeds", "quick_mesh", "frames", "path_amp_deg", "zone_deg", "shells_per_octave",
                "warmup", "repeats", "frames_per_sample", "order_seed", "aa_half_width_max", "aa_ratio_max",
                "renderer_required", "training", "guard", "pins", "source", "idea101_flow"):
        assert CFG[key] == CFG149[key], key
    assert CFG["quick_mesh"] == "T100k_1" and CFG["quick_views"] == 0 and CFG["quick_repeats"] == 20
    assert CFG["zone_deg"] == 2.0 and CFG["path_amp_deg"] == 4.0 and CFG["frames"] == 64
    assert CFG["zone_sensitivity_deg"] == [1.0, 4.0]


def test_imported_pins_match_idea_149_files():
    pins = CFG["imported_pins"]
    assert set(pins) == {"playground/149_gpu_resident_visibility/scripts/visibility_core.py",
                         "playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py"}
    for rel, want in pins.items():
        assert len(want) == 64, rel
        assert _sha(REPO / rel) == want, f"{rel} changed: re-pin configs/gpu_visibility_onion_cache.json"


def test_config_pins_match_the_files():
    for rel, want in CFG["pins"].items():
        assert _sha(REPO / rel) == want, rel


def test_tool_pin_matches_the_built_tool():
    if not TOOL.is_file():
        pytest.skip("idea 149's tool is not built here")
    assert fc.sha256_file(TOOL) == CFG["tool_sha256"], "tool rebuilt: re-pin tool_sha256 in this config"


def test_tool_self_check():
    if not TOOL.is_file():
        pytest.skip("idea 149's tool is not built here")
    proc = subprocess.run([str(TOOL), "--mode", "selfcheck"], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-500:]


# -- idea 149's cache rule on a synthetic camera path (zone sensitivity) ---------------------------------------------

def test_hit_rate_rises_with_zone_size_on_an_out_and_back_path():
    import visibility_core as V  # idea 149 pure rules (imported, not copied)
    frames = int(CFG["frames"])
    eyes = V.path_eyes(RIG + np.array([3.0, 0.0, 2.0]), RIG, np.array([0.0, 1.0, 0.0]), frames, float(CFG["path_amp_deg"]))
    runs = {z: V.expected_net_runs(eyes, RIG, 1.0, z, float(CFG["shells_per_octave"]))["v2"][0]
            for z in (1.0, 2.0, 4.0)}
    assert runs[4.0] <= runs[2.0] <= runs[1.0]          # a larger zone reuses the stored list more often
    assert runs[2.0] >= 1                                # the first frame always runs the network
    assert 1 - runs[2.0] / frames > 0                    # some hits on a path of 4 degrees out and back
