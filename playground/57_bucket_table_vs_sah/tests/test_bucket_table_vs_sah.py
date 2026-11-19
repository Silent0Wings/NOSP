"""
Idea 57: small tests, on small data. No full run. Costs here are test fixtures and never reach a flow;
the only measured files read are the lead's recorded outputs, read-only, and skipped where absent.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/57_bucket_table_vs_sah/tests -p no:cacheprovider
"""
from __future__ import annotations

import ast
import json
import struct
import sys
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import bucket_core as B  # noqa: E402
import gate_spec  # noqa: E402
import integrity  # type: ignore # noqa: E402
import pipeline  # noqa: E402
import rule9_patterns as r9  # noqa: E402
import run_flow as F  # noqa: E402

SCRIPTS = sorted((IDEA / "scripts").glob("*.py"))
FLOW = IDEA / "scripts" / "run_flow.py"
REPO = IDEA.parents[1]
LEAD_DIR = REPO / ".ignore" / "benchmark_results" / "buckets_table_2026-11-05"
LEAD_DATASET = REPO / F.CFG["lead"]["dataset"]


def _need(*paths):
    for p in paths:
        if not Path(p).is_file():
            pytest.skip(f"{p} is not on this machine")


# -- .nospbkt ------------------------------------------------------------------------------

def _template():
    return B.BucketFile(mesh_hash=0x1122334455667788, provenance_hash=42, center=(0.5, -0.25, 1.0),
                        planes=((1.0, 0.0, 0.0, 0.5),), cube=bytes(B.CUBE_BYTES))


def test_a_written_table_reads_back(tmp_path):
    path = tmp_path / "t.nospbkt"
    cube = bytes((i % 2) for i in range(B.CUBE_BYTES))
    path.write_bytes(B.nospbkt_bytes(_template(), [(1.0, 0.0, 0.0, 0.5), (0.0, 0.0, 1.0, -2.0)], cube))
    got = B.read_nospbkt(path)
    assert got.mesh_hash == 0x1122334455667788 and got.provenance_hash == 42 and got.center == (0.5, -0.25, 1.0)
    assert got.planes == ((1.0, 0.0, 0.0, 0.5), (0.0, 0.0, 1.0, -2.0)) and got.cube == cube


def test_the_one_entry_table_has_one_plane_and_one_region(tmp_path):
    path = tmp_path / "s.nospbkt"
    path.write_bytes(B.single_tree_bytes(_template(), (0.0, 1.0, 0.0, 0.125)))
    got = B.read_nospbkt(path)
    assert got.planes == ((0.0, 1.0, 0.0, 0.125),) and set(got.cube) == {0}
    assert path.stat().st_size == 52 + 16 + B.CUBE_BYTES + 4  # the layout's size for one bucket


def test_a_corrupt_or_inconsistent_table_is_refused(tmp_path):
    good = B.nospbkt_bytes(_template(), [(1.0, 0.0, 0.0, 0.5)], bytes(B.CUBE_BYTES))
    bad = tmp_path / "bad.nospbkt"
    bad.write_bytes(good[:-5] + bytes([good[-5] ^ 1]) + good[-4:])
    with pytest.raises(ValueError, match="CRC"):
        B.read_nospbkt(bad)
    with pytest.raises(ValueError):
        B.nospbkt_bytes(_template(), [(1.0, 0.0, 0.0, 0.5)], bytes([1]) * B.CUBE_BYTES)  # names bucket 1 of 1


def test_the_lead_table_parses_and_round_trips():
    path = LEAD_DIR / "bunny.nospbkt"
    _need(path)
    got = B.read_nospbkt(path)
    assert len(got.planes) == 10
    assert B.nospbkt_bytes(got, got.planes, got.cube) == path.read_bytes()


# -- axis candidates -------------------------------------------------------------------------

def test_a_candidate_is_an_axis_and_a_step():
    assert B.axis_candidate(0)[:2] == (0, 0) and B.axis_candidate(73)[:2] == (1, 22) and B.axis_candidate(152)[:2] == (2, 50)
    assert B.axis_candidate(73)[2] == np.float32(22) / np.float32(50)
    with pytest.raises(ValueError):
        B.axis_candidate(153)


def test_a_plane_is_the_box_fraction_on_its_axis():
    assert B.axis_candidate_plane(51 + 25, [0.0, -1.0, 0.0], [1.0, 3.0, 1.0]) == (0.0, 1.0, 0.0, 1.0)
    assert B.axis_candidate_plane(102, [0.0, 0.0, 2.0], [1.0, 1.0, 4.0]) == (0.0, 0.0, 1.0, 2.0)


def test_planes_and_centre_reproduce_the_lead_selector_bit_for_bit():
    """The premise of the single tree: the Python plane is the one the C++ selector writes."""
    sug, table = LEAD_DIR / "select" / "suggestion.json", LEAD_DIR / "bunny.nospbkt"
    _need(sug, table, str(LEAD_DATASET) + ".provenance.json")
    prov = json.loads(Path(str(LEAD_DATASET) + ".provenance.json").read_text(encoding="utf-8"))
    low, high = F.bounds(prov)
    got = B.read_nospbkt(table)
    buckets = json.loads(sug.read_text(encoding="utf-8"))["buckets"]
    assert [B.plane_bytes(B.axis_candidate_plane(c, low, high)) for c in buckets] == [B.plane_bytes(p) for p in got.planes]
    assert B.look_centre(low, high) == got.center


# -- the best single tree --------------------------------------------------------------------

def test_the_single_tree_is_the_lowest_pooled_cost_and_skips_rejected_candidates():
    costs = np.array([[5.0, 1.0, np.inf], [5.0, 20.0, 1.0], [5.0, 1.0, 1.0]])
    assert B.best_single_candidate(costs, np.array([0, 1, 2])) == 0  # 15 < 22; candidate 2 is rejected once
    assert B.best_single_candidate(costs, np.array([0, 2])) == 1     # 2 < 10


def test_the_single_tree_never_reads_a_held_out_pose():
    costs = np.array([[1.0, 2.0], [np.nan, np.nan], [1.0, 2.0]])  # pose 1 held out: a read would poison both
    assert B.best_single_candidate(costs, np.array([0, 2])) == 0


def test_selection_rows_are_the_selectors_non_held_out_poses(tmp_path):
    path = tmp_path / "assignment.csv"
    path.write_text("pose_index,heldout\n0,1\n1,0\n2,0\n3,0\n4,0\n5,1\n", encoding="utf-8")
    assert B.selection_rows(path).tolist() == [1, 2, 3, 4]


def test_on_the_lead_dataset_the_single_tree_uses_only_selection_poses():
    assign = LEAD_DIR / "select" / "assignment.csv"
    _need(assign, LEAD_DATASET)
    rows = B.selection_rows(assign)
    assert len(rows) == 4800 and (rows % 5 != 0).all()
    _, records = F.N.load_nosp_dataset(LEAD_DATASET)
    assert 0 <= B.best_single_candidate(np.asarray(records["costVector"], np.float64), rows) < 153


# -- the block bootstrap ---------------------------------------------------------------------

def test_draws_are_reproducible_and_in_range():
    a = B.split_block_draws(6, 10, 50, 3)
    assert a.shape == (50, 6, 10) and a.min() >= 0 and a.max() < 10
    assert (a == B.split_block_draws(6, 10, 50, 3)).all() and not (a == B.split_block_draws(6, 10, 50, 4)).all()
    with pytest.raises(ValueError):
        B.split_block_draws(6, 0, 50, 3)


def test_frames_must_split_into_whole_blocks():
    assert B.block_sums(np.arange(12.0).reshape(2, 6), 3).tolist() == [[3.0, 12.0], [21.0, 30.0]]
    with pytest.raises(ValueError):
        B.block_sums(np.ones((1, 7)), 3)


def test_the_ratio_is_of_sums_and_not_a_mean_of_ratios():
    cost, sah = np.array([[1.0, 90.0]]), np.array([[2.0, 100.0]])
    assert B.pooled_ratio(cost, sah) == pytest.approx(91.0 / 102.0)
    assert B.mean_frame_ratio(cost, sah) == pytest.approx((0.5 + 0.9) / 2)


def test_a_constant_ratio_has_no_width():
    sah = np.arange(1.0, 13.0).reshape(2, 6)
    got = B.ratio_ci(0.9 * sah, sah, 3, B.split_block_draws(2, 2, 200, 1), 0.95)
    assert got == pytest.approx((0.9, 0.9, 0.9))


def test_blocks_stay_within_their_path():
    """Two paths of two blocks. A resample keeps two blocks of each path, so path 1's heavy cost is
    always in, at its own weight: no resample can drop a path."""
    cost = np.array([[9.0, 9.0, 11.0, 11.0], [100.0, 100.0, 100.0, 100.0]])
    sah = np.array([[10.0, 10.0, 10.0, 10.0], [100.0, 100.0, 100.0, 100.0]])
    draws = np.array([[[0, 0], [0, 1]], [[1, 1], [1, 0]]])
    _, low, high = B.ratio_ci(cost, sah, 2, draws, 1.0)
    assert (low, high) == pytest.approx((436.0 / 440.0, 444.0 / 440.0))


def test_whole_blocks_are_wider_than_frames_when_neighbours_repeat():
    gen = np.random.default_rng(5)  # test fixture
    per_block = gen.normal(0.0, 0.05, (6, 10))
    sah = np.full((6, 300), 10.0)
    cost = sah * (1.0 + np.repeat(per_block, 30, axis=1))
    wide = B.ratio_ci(cost, sah, 30, B.split_block_draws(6, 10, 2000, 1), 0.95)
    narrow = B.ratio_ci(cost, sah, 1, B.split_block_draws(6, 300, 2000, 1), 0.95)
    assert wide[2] - wide[1] > 1.5 * (narrow[2] - narrow[1])


def test_a_cost_that_is_not_finite_gives_nan_and_no_ci():
    got = B.ratio_ci(np.array([[1.0, np.inf]]), np.ones((1, 2)), 1, B.split_block_draws(1, 2, 5, 1), 0.95)
    assert all(np.isnan(x) for x in got)


def test_arms_on_different_sah_rows_are_refused():
    rows = {p: {"cost": np.ones(30), "sah": np.ones(30)} for p in F.PATHS}
    other = {p: {"cost": np.ones(30), "sah": np.full(30, 2.0)} for p in F.PATHS}
    with pytest.raises(ValueError, match="same SAH"):
        B.measure_mesh({"bucket": rows, "single": other}, F.PATHS, block=30, draws=B.split_block_draws(6, 1, 5, 1), level=0.95)


# -- the flow's own checks -------------------------------------------------------------------

def test_the_lead_settings_are_checked_in_a_suggestion():
    sug = {"retention_threshold": 0.899999976, "epsilon_flat": 0.00499999989, "heldout_every": 5, "max_buckets": 32,
           "chosen_source": "knee", "candidates": 153, "records": 6000, "chosen_n": 2, "buckets": [1, 2]}
    assert F.check_suggestion(sug, 6000) == []
    assert F.check_suggestion({**sug, "chosen_source": "override"}, 6000)
    assert F.check_suggestion({**sug, "retention_threshold": 0.8}, 6000)
    assert F.check_suggestion(sug, 5999)


def test_the_lead_suggestion_reproduces_against_itself_and_not_a_change():
    path = LEAD_DIR / "select" / "suggestion.json"
    _need(path)
    lead = json.loads(path.read_text(encoding="utf-8"))
    assert F.check_suggestion(lead, 6000) == []
    assert F.same_except_dataset({**lead, "dataset": "elsewhere"}, lead)
    assert not F.same_except_dataset({**lead, "buckets": lead["buckets"][::-1]}, lead)


def test_a_dataset_config_must_be_the_leads_with_only_the_mesh_changed():
    _need(REPO / F.CFG["lead"]["dataset_config"])
    p = F.PIPE.params.resolve(False)
    lead = F.lead_config()
    assert F.config_problems("bunny", lead, p) == []
    assert F.config_problems("dragon_res4", {**lead, "mesh": "x.obj"}, p) == []
    assert F.config_problems("dragon_res4", lead, p)                           # no mesh named
    assert F.config_problems("dragon_res4", {**lead, "mesh": "x", "rays": "32"}, p)
    assert F.config_problems("dragon_res4", {**lead, "mesh": "x", "fovy": "60"}, p)  # an extra flag


def test_the_cross_check_finds_a_tree_that_is_not_the_single_one():
    bucket = {"active": [0, 0, 3, 3], "cost": [1.0, 2.0, 3.0, 4.0]}
    assert F.cross_check_mismatches(bucket, {"cost": [9.0, 9.0, 3.0, 4.0]}, 3) == (2, 0)
    assert F.cross_check_mismatches(bucket, {"cost": [9.0, 9.0, 3.0, 5.0]}, 3) == (2, 1)


def test_the_lead_replay_ray_count_and_frames_are_the_full_runs():
    """The lead ran the replay defaults (300 frames, 32 rays): its recorded CSVs have 300 rows."""
    path = LEAD_DIR / "buckets_static.csv"
    _need(path)
    assert len(B.read_replay_csv(path)["cost"]) == 300
    full = F.PIPE.params.resolve(False)
    assert full["frames"] == 300 and full["replay_rays"] == 32 and full["frames"] % F.CFG["block_frames"] == 0


# -- the decision ----------------------------------------------------------------------------

def _rows(cost, sah=10.0, frames=60, active=0):
    return {"cost": [cost] * frames, "sah": [sah] * frames, "active": [active] * frames, "flips": 0, "used": 1}


def _arms(bucket, single=10.0, reported=None):
    """bucket / single map a mesh to its per-frame cost on every path (SAH is 10)."""
    arms = {}
    for mesh in F.MESHES:
        b = reported if (mesh in F.REPORTED and reported is not None) else bucket(mesh)
        arms[mesh] = {"bucket": {p: _rows(b) for p in F.PATHS}, "single": {p: _rows(single) for p in F.PATHS}}
    return arms


def _ctx(tmp_path, arms):
    path = tmp_path / "arms.json"
    path.write_text(json.dumps(arms), encoding="utf-8")
    single = {m: {"candidate": 7, "axis": 0, "step": 7, "slot_in_buckets": -1, "selection_vs_sah": 1.0} for m in F.MESHES}
    sel = {m: {"buckets": [7, 8]} for m in F.MESHES}
    return SimpleNamespace(idea=IDEA, mode="quick", stage_dir=tmp_path, root=tmp_path, metrics={},
                           p={"frames": 60, "replay_rays": 16, "views": 8, "rays": 16, "shells": "1", "bootstrap_resamples": 300},
                           out={"arms": str(path), "single": single, "selections": sel}, decide_gate=pipeline.Context.decide_gate)


def _decide(tmp_path, arms):
    ctx = _ctx(tmp_path, arms)
    return F.summary().fn(ctx)["_decision"], ctx


def test_every_unseen_mesh_below_sah_and_the_single_tree_passes(tmp_path):
    decision, ctx = _decide(tmp_path, _arms(lambda m: 9.9, single=10.0))
    assert decision["verdict"] == "PASS" and decision["passed"] == 3 and decision["total"] == 3
    assert ctx.metrics["bucket_vs_sah_dragon_res3"] == pytest.approx(0.99)
    assert "declared by the owner" in decision["detail"]


def test_one_mesh_at_sah_fails(tmp_path):
    decision, _ = _decide(tmp_path, _arms(lambda m: 10.0 if m == "suzane_lvl_1" else 9.9))
    assert decision["verdict"] == "FAIL" and decision["passed"] == 2


def test_beating_sah_but_not_the_single_tree_fails(tmp_path):
    decision, ctx = _decide(tmp_path, _arms(lambda m: 9.9, single=9.9))
    assert ctx.metrics["bucket_vs_sah_ci_upper_dragon_res4"] < 1.0
    assert ctx.metrics["bucket_vs_single_ci_upper_dragon_res4"] >= 1.0
    assert decision["verdict"] == "FAIL" and decision["passed"] == 0


def test_a_ratio_below_one_with_a_ci_reaching_one_fails(tmp_path):
    """One block of one path loses badly: the pooled ratio is below 1, but a resample can draw it twice."""
    arms = _arms(lambda m: 9.0)
    for mesh in F.GATED:
        arms[mesh]["bucket"]["static"]["cost"] = [9.0] * 30 + [19.0] * 30  # pooled 3540 / 3600; both blocks drawn: 3840
    decision, ctx = _decide(tmp_path, arms)
    assert ctx.metrics["bucket_vs_sah_dragon_res4"] < 1.0 and ctx.metrics["bucket_vs_sah_ci_upper_dragon_res4"] >= 1.0
    assert decision["verdict"] == "FAIL"


def test_the_bunny_is_reported_and_decides_nothing(tmp_path):
    decision, ctx = _decide(tmp_path, _arms(lambda m: 9.9, reported=50.0))
    assert decision["verdict"] == "PASS"
    assert ctx.metrics["bucket_vs_sah_bunny"] == pytest.approx(5.0)
    report = (tmp_path / "gate_summary.md").read_text(encoding="utf-8")
    assert "### bunny (reported, not gated)" in report


def test_a_missing_mesh_cannot_pass():
    row = {"unit": "dragon_res4", "ratio_vs_sah": 0.9, "ratio_vs_sah_ci_upper": 0.95, "ratio_vs_single_ci_upper": 0.97}
    assert F.GATE_SPEC.evaluate([row, {**row, "unit": "dragon_res3"}]).verdict == "FAIL"
    assert B.gate_rows({"dragon_res4": {"bucket_vs_sah": (0.9, 0.8, 0.95), "bucket_vs_single": (0.9, 0.8, 0.97)}}, F.GATED) == [
        {"unit": "dragon_res4", "ratio_vs_sah": 0.9, "ratio_vs_sah_ci_upper": 0.95, "ratio_vs_single_ci_upper": 0.97}]


def test_the_report_has_per_path_tables_the_lead_statistic_and_its_limits(tmp_path):
    _decide(tmp_path, _arms(lambda m: 9.9))
    report = (tmp_path / "gate_summary.md").read_text(encoding="utf-8")
    for text in ("mean per-frame bucket / SAH", "| fast_orbit |", "What this does not show", "Swap time is not counted",
                 "One seed per mesh", "deterministic", "proxy"):
        assert text in report


# -- the declaration and the rules -------------------------------------------------------------

def test_gate_is_the_owners_sentence_verbatim():
    decisions = REPO / ".ignore" / "owner_decisions.md"
    _need(decisions)
    assert F.GATE in decisions.read_text(encoding="utf-8")


def test_gate_and_spec_agree():
    assert gate_spec.spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []
    assert F.GATE_SPEC.unit == "mesh" and F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.min_units == 3
    assert {(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria} == {
        ("ratio_vs_sah", "<", 1.0), ("ratio_vs_sah_ci_upper", "<", 1.0), ("ratio_vs_single_ci_upper", "<", 1.0)}
    assert F.GATED == ("dragon_res4", "dragon_res3", "suzane_lvl_1") and F.REPORTED == ("bunny",)


def test_the_full_run_is_the_leads_recipe():
    full = F.PIPE.params.resolve(False)
    assert full["views"] == 1000 and full["rays"] == 64 and full["datagen_seed"] == 1337
    assert full["shells"] == "0.4,0.6,1,2,4,8" and full["bootstrap_resamples"] == 10000
    assert F.CFG["block_frames"] == 30 and F.CFG["ci_level"] == 0.95
    assert F.CFG["select"] == {"retention": 0.9, "epsilon_flat": 0.005, "heldout_every": 5, "max_buckets": 32,
                               "chosen_source": "knee", "candidates": 153}
    assert len(F.PATHS) == 6


def test_the_mesh_pins_hold():
    for mesh, spec in F.CFG["meshes"].items():
        path = REPO / spec["path"]
        if path.is_file():
            assert F.fc.sha256_file(path) == spec["sha256"], mesh


def test_exactly_one_gate_decision_and_no_direct_one():
    calls = integrity._decision_calls(SCRIPTS)
    assert calls["direct"] == [] and len(calls["gate"]) == 1


def test_scripts_pass_the_rule9_scan():
    assert [(v.path.name, v.line, v.rule) for v in r9.check_files(SCRIPTS)] == []
    assert [(v.path.name, v.line, v.rule) for v in r9.decorative_check(SCRIPTS)] == []


def test_imported_tools_modules_add_no_rule9_hit():
    assert integrity.check_no_fake_data(IDEA).status == "OK"


def test_random_draws_only_in_split_functions():
    tree = ast.parse((IDEA / "scripts" / "bucket_core.py").read_text(encoding="utf-8"))
    for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        if "random" in ast.unparse(fn):
            assert fn.name.startswith("split"), fn.name


def test_the_launcher_is_accepted():
    assert integrity.check_launcher(IDEA).status == "OK"
    data = (IDEA / "run_all.bat").read_bytes()
    assert data.count(b"\r\n") == data.count(b"\n")


def test_struct_layout_matches_the_header_comment():
    """magic + version + meshHash + provenanceHash + center + faces + resolution + count = 52 bytes."""
    assert B._HEADER.size == 8 + 4 + 8 + 8 + 12 + 4 + 4 + 4
    assert zlib.crc32(b"123456789") == 0xCBF43926 and struct.calcsize("<ffff") == 16
