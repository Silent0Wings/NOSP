"""
Idea 132 tests: pure only (no tool, no GPU, no training, no host run). Synthetic tables are deterministic.
Run: python -m pytest -q playground/132_bucket_answer_table/tests
"""
from __future__ import annotations

import ast
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(PLAYGROUND / "_shared") not in sys.path:
    sys.path.insert(0, str(PLAYGROUND / "_shared"))

import bucket_answer_core as Q  # noqa: E402

CFG = json.loads((IDEA / "configs" / "bucket_answer.json").read_text(encoding="utf-8"))
PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_bucket_answer_table.md"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _common(views: int):
    i = np.arange(views)
    z = 1.0 - 2.0 * (i + 0.5) / views
    r = np.sqrt(1.0 - z * z)
    theta = i * 2.399963229728653
    direction = np.stack([r * np.cos(theta), r * np.sin(theta), z], axis=1)
    return {"kind": np.array("column"), "view": i.astype(np.int64), "direction": direction,
            "direction_id": i.astype(np.int64), "shell": (i % 6).astype(np.int64),
            "split": np.where(i % 4 == 0, "heldout", "train")}


def synthetic(views: int = 240, columns: int = 4):
    """Deterministic column table: golden-spiral directions, shells cycling 0..5, every 4th view held out."""
    t = _common(views)
    i = t["view"]
    j = np.arange(columns)
    t["network_answer"] = (i % columns).astype(np.int64)
    t["costs"] = 1.0 + ((i[:, None] * 7 + j[None, :] * 3) % 5) / 10.0
    return t


def synthetic_mask(views: int = 240, groups: int = 8):
    t = _common(views)
    t["kind"] = np.array("mask")
    del t["direction_id"]
    t["direction_id"] = (np.arange(views) // 2).astype(np.int64)  # two views per direction
    i = t["view"][:, None]
    g = np.arange(groups)[None, :]
    t["keep"] = (((i + g) % 3) != 0).astype(np.uint8)
    t["visible"] = (((i * (g + 1)) % 2) == 0).astype(np.uint8)
    return t


# -- config, plan, pins ----------------------------------------------------------------------------------------------------

def test_pins_are_empty_or_64_char_hex():
    for rel, digest in {**CFG["pins"], **CFG["tool_pins"]}.items():
        assert digest == "" or HEX64.match(digest), f"{rel}: {digest!r}"


def test_this_ideas_own_core_is_not_pinned():
    assert not any("132_bucket_answer_table" in rel for rel in CFG["pins"])


def test_gate_is_the_plan_section_2_with_only_the_camera_path_part_removed():
    plan = PLAN.read_text(encoding="utf-8")
    quoted = [line[2:] for line in plan.splitlines() if line.startswith("> for each of the three networks")]
    assert len(quoted) == 1, "the plan's section 2 gate is one blockquote line"
    removed = CFG["gate_removed_text"]
    assert removed in quoted[0]
    assert CFG["gate"] == quoted[0].replace(removed, "", 1) and removed not in CFG["gate"]
    assert "camera path" in CFG["gate_note"]
    assert "PROPOSED [ambigious] [need revision]" in CFG["gate_status"]
    assert CFG["quantifier_phrase"] in CFG["gate"]


def test_kinds_seeds_and_mesh_sources_are_declared():
    for net, spec in {**CFG["cost_tables"], **CFG["quick_cost_tables"]}.items():
        assert spec["kind"] in Q.KINDS, net
        assert spec["seeds"], net
        assert spec["mesh_source"] in ("names", "idea95_group_names"), net
    assert CFG["cost_tables"]["idea56"]["seeds"] == [1337, 7, 42]
    assert CFG["cost_tables"]["idea100"]["seeds"] == [1337, 2024, 7]
    assert CFG["cost_tables"]["idea106"]["seeds"] == [1337, 2024, 7]
    assert CFG["cost_tables"]["idea56"]["kind"] == "column"
    assert CFG["cost_tables"]["idea100"]["kind"] == "mask" and CFG["cost_tables"]["idea106"]["kind"] == "mask"


def test_idea106_shell_rule_is_stated_and_the_timing_seed_is_declared():
    assert "2, 4, 8" in CFG["shell_rules"]["idea106"] and "0, 1, 2" in CFG["shell_rules"]["idea106"]
    assert isinstance(CFG["timing"]["order_seed"], int)


def test_export_modules_and_cpp_files_exist():
    import export_idea56 as E56  # noqa: E402
    import export_masks as EM  # noqa: E402
    assert callable(E56.export_idea56)
    for name in ("export_idea100", "export_idea106", "bucket_viewmask_file", "bucket_probs_file", "timed_views_100",
                 "timed_views_106", "_export_mlp_onnx"):
        assert callable(getattr(EM, name)), name
    for rel in ("cpp/CMakeLists.txt", "cpp/build_tool.bat", "cpp/src/nosp_x132_bucket_lookup.cpp"):
        assert (IDEA / rel).is_file(), rel


# -- the table contract ----------------------------------------------------------------------------------------------------

def test_accepts_both_kinds():
    assert Q.check_table(synthetic(), name="column")["costs"].shape == (240, 4)
    assert Q.check_table(synthetic_mask(), name="mask")["keep"].shape == (240, 8)


@pytest.mark.parametrize("breakage", ["nan", "negative", "no_heldout", "bad_answer", "bad_shell", "no_direction_id", "no_kind"])
def test_rejects_bad_column_tables(breakage):
    t = synthetic()
    if breakage == "nan":
        t["costs"][3, 1] = np.nan
    elif breakage == "negative":
        t["costs"][3, 1] = -1.0
    elif breakage == "no_heldout":
        t["split"] = np.full(t["split"].shape, "train")
    elif breakage == "bad_answer":
        t["network_answer"][0] = 99
    elif breakage == "bad_shell":
        t["shell"][0] = 6
    elif breakage == "no_direction_id":
        del t["direction_id"]
    elif breakage == "no_kind":
        del t["kind"]
    with pytest.raises(ValueError):
        Q.check_table(t, name="bad")


@pytest.mark.parametrize("breakage", ["non_binary", "shape", "no_visible"])
def test_rejects_bad_mask_tables(breakage):
    t = synthetic_mask()
    if breakage == "non_binary":
        t["keep"][0, 0] = 2
    elif breakage == "shape":
        t["visible"] = t["visible"][:, :4]
    else:
        del t["visible"]
    with pytest.raises(ValueError):
        Q.check_table(t, name="bad")


# -- keys, fill (training views only), any-view-keeps, empty buckets, guard -----------------------------------------------

def test_view_keys_are_idea_73_keys_in_range():
    t = Q.check_table(synthetic())
    keys = Q.view_keys(t, "cell_band")
    assert keys.min() >= 0 and keys.max() < Q.n_keys("cell_band") == 288


def test_column_fill_does_not_read_held_out_costs():
    t = Q.check_table(synthetic())
    keys = Q.view_keys(t, "cell_band")
    a = Q.fill_columns(keys, t["split"], t["network_answer"], t["costs"], Q.n_keys())
    spoiled = t["costs"].copy()
    spoiled[t["split"] == "heldout"] *= 100.0
    b = Q.fill_columns(keys, t["split"], t["network_answer"], spoiled, Q.n_keys())
    assert np.array_equal(a, b)


def test_column_fill_picks_the_lowest_mean_among_network_answers_only():
    keys = np.zeros(6, np.int64)
    split = np.array(["train"] * 6)
    network_answer = np.array([0, 1, 0, 1, 0, 1], np.int64)  # column 2 is never the network's answer in this bucket
    costs = np.tile(np.array([1.0, 2.0, 0.1]), (6, 1))
    assert Q.fill_columns(keys, split, network_answer, costs, 1)[0] == 0


def test_mask_fill_is_any_training_view_keeps():
    keys = np.zeros(4, np.int64)
    split = np.array(["train", "train", "train", "heldout"])
    keep = np.array([[0, 1], [1, 0], [0, 0], [1, 1]], np.uint8)  # the held-out row must not count
    masks, filled = Q.fill_masks(keys, split, keep, 1)
    assert filled[0] and masks[0].tolist() == [1, 1]


def test_empty_bucket_takes_nearest_same_band_or_constant():
    mod = Q.keys_module()
    cell_of, band_of = mod.key_cell_and_band("cell_band")
    centres = np.asarray(mod.cell_centres(), np.float64)
    kA, kB, kE, kC = 0 * 3, 95 * 3, 1 * 3, 2 * 3 + 2
    answers = np.full(Q.n_keys("cell_band"), -1, np.int64)
    answers[kA], answers[kB] = 5, 7
    dots = {k: float(centres[cell_of[k]] @ centres[cell_of[kE]]) for k in (kA, kB)}
    expected = 5 if dots[kA] > dots[kB] else 7
    out, source = Q.fill_columns_full(answers, constant=3)
    assert out[kE] == expected and source[kE] == 1
    assert out[kC] == 3 and source[kC] == 2  # band 2 has no filled bucket: the constant
    assert out[kA] == 5 and source[kA] == 0


def test_mask_empty_fill_copies_nearest_row():
    mod = Q.keys_module()
    _, band_of = mod.key_cell_and_band("cell_band")
    count = Q.n_keys("cell_band")
    masks = np.zeros((count, 3), np.uint8)
    filled = np.zeros(count, bool)
    filled[0] = True
    masks[0] = [1, 0, 1]
    out, source = Q.fill_masks_full(masks, filled, np.array([0, 0, 0], np.uint8))
    same_band_empty = [k for k in range(count) if band_of[k] == band_of[0] and k != 0]
    assert all(out[k].tolist() == [1, 0, 1] and source[k] == 1 for k in same_band_empty)


def test_degenerate_is_reported_for_columns_and_masks():
    assert Q.degenerate(np.array([3, 3, 3]))
    assert not Q.degenerate(np.array([3, 4, 3]))
    assert Q.degenerate(np.array([[1, 0], [1, 0]], np.uint8))
    assert not Q.degenerate(np.array([[1, 0], [0, 0]], np.uint8))


def test_nearest_source_keeps_filled_keys_and_marks_no_source():
    filled = np.zeros(Q.n_keys("cell_band"), bool)
    src = Q.nearest_source(filled)
    assert (src == -1).all()
    filled[5] = True
    src = Q.nearest_source(filled)
    assert src[5] == 5


# -- scoring, direction bootstrap, measure ----------------------------------------------------------------------------------

def test_bootstrap_identical_costs_give_ratio_one_with_a_tight_ci():
    x = np.linspace(1.0, 2.0, 50)
    point, lo, hi = Q.split_bootstrap_ci(x, x.copy(), np.arange(50), resamples=200, seed=20261109)
    assert point == pytest.approx(1.0)
    assert lo == pytest.approx(1.0) and hi == pytest.approx(1.0)


def test_bootstrap_resamples_whole_directions():
    # two directions: direction 0 has cost ratio 1.0 on both views, direction 1 has 3.0; a per-view bootstrap would mix them
    num = np.array([1.0, 1.0, 3.0, 3.0])
    den = np.array([1.0, 1.0, 1.0, 1.0])
    did = np.array([0, 0, 1, 1])
    point, lo, hi = Q.split_bootstrap_ci(num, den, did, resamples=2000, seed=20261109)
    assert point == pytest.approx(2.0)
    assert lo >= 1.0 - 1e-12 and hi <= 3.0 + 1e-12  # every resample is a mix of whole directions
    again = Q.split_bootstrap_ci(num, den, did, resamples=2000, seed=20261109)
    assert again == (point, lo, hi)


def test_measure_column_reports_consistent_arms():
    t = Q.check_table(synthetic())
    keys = Q.view_keys(t, "cell_band")
    raw = Q.fill_columns(keys, t["split"], t["network_answer"], t["costs"], Q.n_keys())
    const = Q.constant_column(t["split"], t["costs"])
    answers, _ = Q.fill_columns_full(raw, const)
    m = Q.measure_table(t, keys, answers, const, resamples=200, seed=20261109)
    assert m["kind"] == "column"
    assert m["ratio_vs_oracle"] >= 1.0 - 1e-12
    assert 0.0 <= m["fidelity"] <= 1.0
    assert m["ci_lower"] <= m["ratio_vs_network"] <= m["ci_upper"] + 1e-12
    assert math.isnan(m["holes_per_view_bucket"])


def test_measure_mask_has_holes_and_no_counted_ratio():
    t = Q.check_table(synthetic_mask())
    keys = Q.view_keys(t, "cell_band")
    raw, filled = Q.fill_masks(keys, t["split"], t["keep"], Q.n_keys())
    const = Q.constant_mask(t["split"], t["keep"])
    masks, _ = Q.fill_masks_full(raw, filled, const)
    m = Q.measure_table(t, keys, masks, const, resamples=200, seed=20261109)
    assert m["kind"] == "mask"
    assert math.isnan(m["ratio_vs_network"])  # the timed ratio is not counted
    assert m["holes_per_view_bucket"] >= 0.0 and m["holes_per_view_network"] >= 0.0
    assert m["holes_per_view_constant"] >= 0.0 and 0.0 <= m["fidelity"] <= 1.0


# -- reductions, unearned mark, failure breakdown ----------------------------------------------------------------------------

def _unit(ratio, ci, dec=0.05, const=1.2, fid=0.5):
    return {"ratio_vs_network": ratio, "ci_upper": ci, "decision_fraction": dec, "ratio_vs_constant": const,
            "fidelity": fid, "holes_per_view_bucket": 1.0, "holes_per_view_network": 0.5, "holes_per_view_constant": 2.0,
            "nonconstant_bucket_share": 0.5, "table_bytes": 10.0}


def test_reduce_takes_worst_seed_then_worst_mesh_for_gated_fields_and_mean_otherwise():
    per = {"idea56/bunny/seed1": _unit(1.001, 1.002, fid=0.2),
           "idea56/bunny/seed7": _unit(1.004, 1.003, fid=0.6),
           "idea56/cow/seed1": _unit(1.000, 1.001, fid=0.4),
           "idea56/cow/seed7": _unit(1.000, 1.001, fid=0.4)}
    r = Q.reduce_units(per, ["ratio_vs_network", "ci_upper", "fidelity"])["idea56"]
    assert r["ratio_vs_network"] == pytest.approx(1.004)  # bunny's worst seed, the worst mesh
    assert r["ci_upper"] == pytest.approx(1.003)
    assert r["fidelity"] == pytest.approx((0.2 + 0.6 + 0.4 + 0.4) / 4)
    assert r["meshes"] == 2 and r["seeds_min"] == 2


def test_missing_gated_value_propagates_as_nan_never_a_pass():
    per = {"idea100/a/seed1": _unit(float("nan"), 1.0), "idea100/a/seed7": _unit(1.0, 1.0)}
    assert math.isnan(Q.reduce_units(per, ["ratio_vs_network"])["idea100"]["ratio_vs_network"])


def test_unearned_only_for_a_pass_the_constant_matches():
    assert Q.unearned_reason(True, 1.0) is not None
    assert Q.unearned_reason(True, 0.97) is None
    assert Q.unearned_reason(False, 1.5) is None
    assert Q.unearned_reason(True, float("nan")) is None


def test_failing_criteria_names_each_miss():
    crit = {"ratio_vs_network": ("<=", 1.005), "ci_upper": ("<=", 1.005)}
    assert Q.failing_criteria({"ratio_vs_network": 1.01, "ci_upper": 1.0}, crit) == ["ratio_vs_network 1.0100 > 1.005"]
    assert "ci_upper missing" in Q.failing_criteria({"ratio_vs_network": 1.0}, crit)


# -- the flow declaration and the rule-9 random rule -------------------------------------------------------------------------

def test_flow_declares_the_gate_units_and_ordered_stages():
    import run_flow as R  # noqa: E402  (declaration only: nothing runs at import)
    assert R.GATE_SPEC.quantifier == "every"
    assert len(R.GATE_SPEC.criteria) == 3
    assert R.GATE_SPEC.quantifier_phrase in R.GATE
    # rework 2026-11-16: timing runs before measure (idea 100's served masks come from the timing stage)
    assert [s.name for s in R.STAGES] == ["source", "export", "tables", "keys", "fill", "guard", "timing", "measure", "summary"]
    assert R.PARAMS.resolve(quick=False)["expected_units"] == 3
    assert R.PARAMS.resolve(quick=True)["expected_units"] == 1


def test_mesh_lists_come_from_the_declared_sources():
    import run_flow as R  # noqa: E402
    assert R._meshes(CFG["cost_tables"]["idea56"]) == ["bunny"]
    assert len(R._meshes(CFG["cost_tables"]["idea100"])) == CFG["cost_tables"]["idea100"]["meshes"] == 9
    assert len(R._meshes(CFG["cost_tables"]["idea106"])) == CFG["cost_tables"]["idea106"]["meshes"] == 9


def _random_calls_outside_split_or_train(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = []

    class V(ast.NodeVisitor):
        def __init__(self):
            self.fn = []

        def visit_FunctionDef(self, node):
            self.fn.append(node.name)
            self.generic_visit(node)
            self.fn.pop()

        def visit_Call(self, node):
            name = ast.unparse(node.func)
            if name.startswith(("np.random.", "numpy.random.", "random.")):
                inside = bool(self.fn) and self.fn[-1].startswith(("split_", "train_"))
                if not inside:
                    bad.append((node.lineno, name))
            self.generic_visit(node)

    V().visit(tree)
    return bad


def test_random_draws_only_inside_split_or_train_functions():
    for path in sorted(SCRIPTS.glob("*.py")):
        assert _random_calls_outside_split_or_train(path) == [], path.name


# -- timing inputs, the lookup tool's files and the mask timing (added 2026-11-16; pure, no tool, no host file) -----------

TIMING = CFG["timing"]


def test_timing_inputs_write_float32_features_and_a_json_naming_them(tmp_path):
    feats = np.arange(15, dtype=np.float64).reshape(5, 3)
    meta_path = Q.write_timing_inputs(tmp_path, "bunny", 1337, "column", onnx=tmp_path / "m.onnx", features=feats,
                                      out_dim=4, decode="argmax")
    assert meta_path.name == Q.timing_meta_name("bunny", 1337) == "bunny__seed1337__timing.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["rows"] == 5 and meta["in_dim"] == 3 and meta["out_dim"] == 4 and meta["decode"] == "argmax"
    assert meta["features"] == "bunny__seed1337__timing_features.f32"
    raw = np.fromfile(tmp_path / meta["features"], np.float32)
    assert raw.size == 5 * 3 and np.array_equal(raw.reshape(5, 3), feats.astype(np.float32))


@pytest.mark.parametrize("kind,decode,features", [
    ("column", "prob:0.5", np.ones((2, 2))),       # prob decode goes with mask units only
    ("mask", "argmax", np.ones((2, 2))),           # argmax goes with column units only
    ("column", "argmax", np.array([[np.nan, 0.0]])),
    ("column", "argmax", np.ones(3)),              # not 2-D
    ("bogus", "argmax", np.ones((2, 2))),
    ("mask", "prob:nan", np.ones((2, 2))),
])
def test_timing_inputs_reject_bad_declarations(tmp_path, kind, decode, features):
    with pytest.raises(ValueError):
        Q.write_timing_inputs(tmp_path, "m", 1, kind, onnx="x.onnx", features=features, out_dim=2, decode=decode)


def test_key_table_layout_is_the_tool_layout_and_round_trips(tmp_path):
    n = Q.n_keys()
    entries = np.arange(n + 1) % 7
    entries[3] = -1                                 # a key the table did not fill: the lookup falls back to the last entry
    path = Q.write_key_table(tmp_path / "keys.bin", entries, n)
    raw = np.fromfile(path, np.int32)
    assert raw[0] == n + 1 and raw[1] == n and raw.size == 2 + n + 1
    back_n, back = Q.read_key_table(path)
    assert back_n == n and np.array_equal(back, entries)
    with pytest.raises(ValueError):
        Q.write_key_table(tmp_path / "bad.bin", entries[:-1], n)          # K must be in_key_count + 1
    with pytest.raises(ValueError):
        Q.write_key_table(tmp_path / "bad2.bin", np.r_[entries[:-1], -1], n)   # the constant fallback must be >= 0


def test_column_entries_put_the_constant_last():
    e = Q.column_entries(np.array([2, 0, 1]), 3)
    assert e.tolist() == [2, 0, 1, 3]
    with pytest.raises(ValueError):
        Q.column_entries(np.array([-1, 0]), 0)


def test_mask_rows_for_tool_are_bucket_rows_then_the_constant_with_row_numbers():
    masks = np.array([[1, 0, 1], [0, 0, 1]], np.uint8)
    constant = np.array([1, 1, 0], np.uint8)
    rows, entries = Q.mask_rows_for_tool(masks, constant)
    assert rows.dtype == np.uint8 and rows.shape == (3, 3)
    assert np.array_equal(rows[:2], masks) and np.array_equal(rows[2], constant)
    assert entries.tolist() == [0, 1, 2]           # bucket k -> row k; the constant's row is last
    with pytest.raises(ValueError):
        Q.mask_rows_for_tool(masks, np.array([1, 2, 0]))          # not binary
    with pytest.raises(ValueError):
        Q.mask_rows_for_tool(masks, np.array([1, 0]))             # width mismatch


def test_mask_keys_file_points_each_bucket_at_its_row(tmp_path):
    masks = np.array([[1, 0], [0, 1], [1, 1]], np.uint8)
    rows, entries = Q.mask_rows_for_tool(masks, np.array([0, 1], np.uint8))
    keys = Q.write_key_table(tmp_path / "k.bin", entries, 3)   # three buckets, the constant row is entry 3
    _, back = Q.read_key_table(keys)
    rows.tofile(tmp_path / "r.bin")
    stored = np.fromfile(tmp_path / "r.bin", np.uint8).reshape(-1, 2)
    assert stored.shape == (4, 2)
    for bucket in range(3):
        assert np.array_equal(stored[back[bucket]], masks[bucket])
    assert np.array_equal(stored[back[-1]], np.array([0, 1]))   # the constant mask


def _meta(kind: str, decode: str):
    return {"kind": kind, "onnx": "m.onnx", "features": "f.f32", "rows": 4, "in_dim": 7, "out_dim": 9, "decode": decode}


def test_timing_command_column_uses_the_table_arm_and_no_mask_flags(tmp_path):
    cmd = Q.timing_command("tool.exe", meta=_meta("column", "argmax"), onnx="m.onnx", features="f.f32",
                           keys_file="k.bin", poses="p.f64", prefix="out/lookup", timing=TIMING, kind="column")
    assert "bucket=table:k.bin" in cmd and "--mask-rows" not in cmd and "--mask-width" not in cmd
    assert cmd[cmd.index("--decode") + 1] == "argmax"
    assert cmd[cmd.index("--rows") + 1] == "4" and cmd[cmd.index("--out-dim") + 1] == "9"
    assert cmd[cmd.index("--order-seed") + 1] == str(TIMING["order_seed"])


def test_timing_command_mask_uses_the_masktable_arm_with_its_rows(tmp_path):
    cmd = Q.timing_command("tool.exe", meta=_meta("mask", "prob:0.25"), onnx="m.onnx", features="f.f32", keys_file="k.bin",
                           poses="p.f64", prefix="out/lookup", timing=TIMING, kind="mask", mask_rows="r.bin", mask_width=6)
    assert "bucket=masktable:k.bin" in cmd and "bucket=table:k.bin" not in cmd
    assert cmd[cmd.index("--mask-rows") + 1] == "r.bin" and cmd[cmd.index("--mask-width") + 1] == "6"
    assert cmd[cmd.index("--decode") + 1] == "prob:0.25"
    with pytest.raises(ValueError):
        Q.timing_command("tool.exe", meta=_meta("mask", "prob:0.25"), onnx="m.onnx", features="f.f32", keys_file="k.bin",
                         poses="p.f64", prefix="o", timing=TIMING, kind="mask")          # no rows file


def test_cpp_tool_declares_the_mask_arm_the_prob_decode_and_the_rows_flags():
    src = (IDEA / "cpp" / "src" / "nosp_x132_bucket_lookup.cpp").read_text(encoding="utf-8")
    for token in ("masktable:", "--mask-rows", "--mask-width", "prob:", "DecodeProb", "Decode::kProb"):
        assert token in src, token


def test_timed_mask_bootstrap_is_the_same_whole_direction_bootstrap_as_the_columns():
    rng = np.random.default_rng(5)
    dirs = np.repeat(np.arange(6), 4)              # 6 held-out directions, 4 views each
    net = rng.uniform(100.0, 200.0, size=dirs.size)
    bucket = net * rng.uniform(0.98, 1.02, size=dirs.size)
    point, lo, hi = Q.split_bootstrap_ci(bucket, net, dirs, 2000, 20261109)
    assert point == pytest.approx(bucket.sum() / net.sum())
    assert lo <= point <= hi
    again = Q.split_bootstrap_ci(bucket, net, dirs, 2000, 20261109)
    assert again == (point, lo, hi)                # seeded: the same interval every time


def test_mask_timing_declares_the_mask_units_and_the_gate_is_unchanged():
    import run_flow as R  # noqa: E402  (declaration only)
    assert R.CRITERIA_FOR_BREAKDOWN["ci_upper"][1] == CFG["criteria"]["ci_upper_max"] == 1.005
    assert R.CFG["gate"] == CFG["gate"]
    assert callable(R.timing_stage) and callable(R._mask_timed_views)
