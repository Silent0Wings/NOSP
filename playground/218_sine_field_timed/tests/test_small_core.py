"""Idea 218: the smaller-network path's pure rules (network set, stage names, candidates, done record, time estimate,
skip comparison). Small, deterministic, no GPU, no tool, nothing trained."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE / "scripts") not in sys.path:
    sys.path.insert(0, str(HERE / "scripts"))

import small_core as SM  # noqa: E402

CFG = json.loads((HERE / "configs" / "timed.json").read_text(encoding="utf-8"))
SMALL = CFG["small_network"]
BASE = ["source", "views", "labels", "reproduce", "match", "fresh", "export", "timing", "profile", "shots", "side", "gate"]


def _raises(call) -> bool:
    try:
        call()
    except ValueError:
        return True
    return False


def test_the_flag_wins_and_is_taken_out_of_the_arguments():
    assert SM.pick_network_set([], "204") == ("204", [])
    assert SM.pick_network_set(["--quick"], "204") == ("204", ["--quick"])
    assert SM.pick_network_set(["--quick", "--small"], "204") == ("small", ["--quick"])
    assert SM.pick_network_set(["--small", "--from", "match_small"], "204") == ("small", ["--from", "match_small"])
    assert SM.pick_network_set(["--list"], "small") == ("small", ["--list"])       # the config switch
    assert _raises(lambda: SM.pick_network_set([], "tiny"))


def test_the_suffix_and_the_stage_names_of_each_set():
    assert SM.set_suffix("204") == "" and SM.set_suffix("small") == "_small"
    assert _raises(lambda: SM.set_suffix("tiny"))
    assert SM.stage_names(BASE, "204") == BASE
    small = SM.stage_names(BASE, "small")
    assert len(small) == len(BASE) + 1 and small[3] == "train_small" and small[2] == "labels_small" and small[4] == "reproduce_small"
    assert all(n.endswith("_small") for n in small)
    assert SM.base_name("timing_small") == "timing" and SM.base_name("train_small") == "train_small"
    assert SM.base_name("gate") == "gate"
    assert _raises(lambda: SM.stage_names(["source", "gate"], "small"))            # no labels stage to train after


def test_the_candidates_are_idea_204s_three_for_this_size():
    cands = SM.candidates(SMALL)
    assert [(c["w0"], c["lr"]) for c in cands] == [(10.0, 0.0003), (30.0, 0.0003), (30.0, 0.0001)]
    assert all(c["hidden"] == [32, 32] for c in cands)
    assert SM.runs_per_mesh(SMALL) == 5                                            # 3 candidates, then 2 more seeds
    assert _raises(lambda: SM.candidates(dict(SMALL, hidden=[32, 64])))
    assert _raises(lambda: SM.candidates(dict(SMALL, w0=[20.0])))                  # no learning rate listed for it


def _cfg204():
    return {"validation_views": 256, "selection_seed": 1337, "kappa": 1.0, "batch_views": 64, "chunk_views": 32,
            "lr_by_w0": {"10": [0.0003], "30": [0.0003, 0.0001]}, "sizes": {"2x32": [32, 32], "2x64": [64, 64]}}


def test_settings_that_idea_204s_function_reads_must_be_equal():
    assert SM.settings_differ(SMALL, _cfg204()) == []
    assert len(SM.settings_differ(dict(SMALL, batch_views=32), _cfg204())) == 1
    assert len(SM.settings_differ(SMALL, dict(_cfg204(), lr_by_w0={"10": [0.001], "30": [0.0003, 0.0001]}))) == 1
    assert len(SM.settings_differ(SMALL, dict(_cfg204(), sizes={"2x32": [16, 16]}))) == 1
    assert len(SM.settings_differ(dict(SMALL, selection_seed=5), _cfg204())) == 2  # differs, and is not among the seeds


def test_the_done_key_follows_settings_and_inputs():
    s = SM.mesh_settings(SMALL)
    assert s["max_epochs"] == 400 and s["batch_views"] == 64 and s["chunk_views"] == 32 and len(s["candidates"]) == 3
    inputs = {"labels/train_pixels.bin": "aa", "views/train.csv": "bb", "code/sine_core.py": "cc"}
    key = SM.run_key(s, inputs)
    assert len(key) == 64 and key == SM.run_key(s, dict(reversed(list(inputs.items()))))   # the order does not matter
    assert key != SM.run_key(s, dict(inputs, **{"code/sine_core.py": "dd"}))                # a code file changed
    assert key != SM.run_key(SM.mesh_settings(dict(SMALL, max_epochs=200)), inputs)         # a setting changed
    assert _raises(lambda: SM.run_key(s, dict(inputs, **{"views/train.csv": ""})))          # an input without a hash
    assert _raises(lambda: SM.run_key(s, {}))


def test_a_statue_is_done_only_with_the_same_key_and_the_same_files():
    files = {"m/seed1337/sine.npz": "h1", "m/seed1337/meta.json": "h2"}
    record = {"key": "k", "files": dict(files)}
    assert SM.done_ok(record, "k", files) is True
    assert SM.done_ok(record, "other", files) is False                              # inputs or settings changed
    assert SM.done_ok(record, "k", dict(files, **{"m/seed1337/sine.npz": "changed"})) is False
    assert SM.done_ok(record, "k", dict(files, **{"m/seed1337/meta.json": None})) is False   # a file is gone
    assert SM.done_ok(None, "k", files) is False and SM.done_ok({"key": "k", "files": {}}, "k", files) is False


def test_the_time_estimate_is_the_line_through_idea_204s_two_statues():
    est = SMALL["estimate"]
    assert abs(SM.estimate_seconds(5406, est) - 90.0) < 1e-9
    assert abs(SM.estimate_seconds(38276, est) - 470.0) < 1e-9
    mid = SM.estimate_seconds(13616, est)                                          # dragon_res1
    assert 180.0 < mid < 190.0
    assert SM.estimate_seconds(10, est) >= 9.0                                     # never near zero
    units = {"armadillo": 5406, "happy_buddha": 16992, "lucy_2m5": 38276, "thai_statue_2m5": 38750, "dragon_res1": 13616}
    plan = SM.plan_seconds(units, SMALL)
    assert plan["runs_per_mesh"] == 5 and abs(plan["per_mesh_seconds"]["armadillo"] - 450.0) < 1e-6
    assert 110.0 < plan["total_seconds"] / 60.0 < 130.0                            # about 2 hours for the five statues
    quick = SM.plan_seconds({m: units[m] for m in CFG["quick"]["meshes"]}, SMALL)
    assert 20.0 < quick["total_seconds"] / 60.0 < 26.0                             # about 23 minutes for the quick statues
    # the stage limit is about twice the estimate of the longest case (all five statues in one run)
    assert SMALL["stage_timeout_minutes"] * 60.0 >= SMALL["timeout_factor"] * plan["total_seconds"]
    assert _raises(lambda: SM.estimate_seconds(1.0, dict(est, units_b=est["units_a"])))


def test_skip_compare_gives_points():
    c = SM.skip_compare(0.30, 0.40, 0.36)
    assert abs(c["small_minus_2x64_pp"] + 4.0) < 1e-9
    assert abs(c["small_minus_atlas_pp"] - 6.0) < 1e-9
    assert abs(c["net_2x64_minus_atlas_pp"] - 10.0) < 1e-9
    assert c["atlas"] == 0.30 and c["net_2x64"] == 0.40 and c["net_small"] == 0.36
