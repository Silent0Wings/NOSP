"""Idea 191: the pure helpers (no tool, no power plan, no training), then checks against the real frozen files of
winner 81 and the generated command file. The real-data checks skip when a file is not there yet."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

import retime191_core as RC

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SRC = REPO / "winning_ideas" / "_output" / "81_root_bvh_time_wider" / "full"
MANIFEST = REPO / "winning_ideas" / "81_root_bvh_time_wider" / "MANIFEST.sha256"
COMMANDS = IDEA / "configs" / "commands_from_81.json"
RUN_FLOW_81 = REPO / "playground" / "81_root_bvh_time_wider" / "scripts" / "run_flow.py"
HEADER = ["# nosp_x80_timer v1", "# kernel=TraverseCountedTree<false> uncounted single-thread steady_clock",
          "# order=shuffle: one mt19937 stream", "# rays=64 warmup=20 repeats=50 bucket=4 bins=16 ct=1 ci=1.2 "
          "order_seed=20261110", "# power_start=1 power_end=1 allow_battery=0", "# adjacent_same_tree=0"]


def _args():
    return ["{REPO}/build-variants/x80/bin/nosp_x80_timer.exe", "--poses", "{REPO}/p/poses.csv", "--arms",
            "{SRC}/03_time/m/arms.csv", "--out", "{OUT}", "--mesh", "{REPO}/m.obj", "--rays", "64", "--bucket", "4",
            "--bins", "16", "--ct", "1.0", "--ci", "1.2", "--warmup", "20", "--repeats", "50", "--order-seed",
            "20261110"]


def test_expand_replaces_tokens_and_out():
    out = RC.expand(_args(), Path("R"), Path("S"), out=Path("O.csv"))
    assert out[0] == "R/build-variants/x80/bin/nosp_x80_timer.exe"
    assert out[4] == "S/03_time/m/arms.csv"
    assert out[6] == "O.csv"


def test_expand_needs_out_when_out_token_present():
    with pytest.raises(ValueError):
        RC.expand(_args(), Path("R"), Path("S"))


def test_with_repeats_changes_only_repeats():
    a = _args()
    b = RC.with_repeats(a, 5)
    assert b[b.index("--repeats") + 1] == "5"
    assert b[b.index("--warmup") + 1] == "20"
    assert len(a) == len(b)
    changed = [i for i in range(len(a)) if a[i] != b[i]]
    assert changed == [a.index("--repeats") + 1]


def test_input_files_lists_each_src_path_once():
    args = ["x", "--arms", "{SRC}/03_time/m/arms.csv", "--arms2", "{SRC}/03_time/m/arms.csv"]
    assert RC.input_files(args) == ["03_time/m/arms.csv"]


def test_manifest_loader(tmp_path):
    p = tmp_path / "m.sha256"
    p.write_text("aa  _output/x.npz\nbb  other/y.csv\n", encoding="utf-8")
    assert RC.load_manifest(p) == {"_output/x.npz": "aa", "other/y.csv": "bb"}


def test_header_problems_match_and_mismatch():
    assert RC.command_header_problems(_args(), HEADER) == []
    bad = _args()
    bad[bad.index("--rays") + 1] = "32"
    problems = RC.command_header_problems(bad, HEADER)
    assert len(problems) == 1 and "--rays 32" in problems[0]


def test_header_ct_compared_as_number():
    a = _args()
    a[a.index("--ct") + 1] = "1"
    assert RC.command_header_problems(a, HEADER) == []


def test_repeats_skipped_in_quick_mode():
    a = RC.with_repeats(_args(), 5)
    assert RC.command_header_problems(a, HEADER) != []
    assert RC.command_header_problems(a, HEADER, skip=("repeats",)) == []


def test_compare_counted_exact_and_catches_one_change(tmp_path):
    frozen = tmp_path / "frozen.csv"
    new = tmp_path / "new.csv"
    body = "view,arm,composite,rejected\n1,sah,0.1234,0\n1,pick,0.5,1\n"
    frozen.write_text("\n".join(HEADER) + "\n\n" + body, encoding="utf-8")
    new.write_text("\n".join(HEADER) + "\n\n" + body, encoding="utf-8")
    assert RC.compare_counted(new, frozen) == []
    new.write_text("\n".join(HEADER) + "\n\n" + body.replace("0.1234", "0.1235"), encoding="utf-8")
    problems = RC.compare_counted(new, frozen)
    assert len(problems) == 1 and "view 1 arm sah" in problems[0]


def test_projection_arithmetic():
    frozen = {"a": 10.0, "b": 20.0, "c": 30.0}
    quick = {"a": 2.5, "b": 5.0}  # predicted quick: (10 + 20) * (20 + 5) / (20 + 50) = 10.714..., measured 7.5
    p = RC.projection(frozen, quick, ["a", "b"], warmup=20, quick_repeats=5, full_repeats=50)
    ratio = 7.5 / (30.0 * 25.0 / 70.0)
    assert abs(p["rate_ratio_turbo_to_record"] - ratio) < 1e-12
    assert abs(p["minutes"] - 60.0 * ratio / 60.0) < 1e-12
    assert abs(p["low"] - 0.8 * p["minutes"]) < 1e-12


def test_refusal_rules():
    ok = {"tool_sha256": "x", "minutes": 21.0}
    assert RC.refusal(ok, "x", 45) is None
    assert "another tool" in RC.refusal({"tool_sha256": "y", "minutes": 1}, "x", 45)
    assert "above the limit" in RC.refusal({"tool_sha256": "x", "minutes": 50}, "x", 45)


def test_summary_contains_every_mesh():
    rows = [{"unit": f"m{i}", "triangles": i, "turbo_ratio": 0.9, "turbo_hi": 0.95, "turbo_pass": True,
             "record_ratio": 0.91, "record_hi": 0.96, "fit_ms": 0.1} for i in range(26)]
    text = RC.summary_md({"mode": "full", "verdict": "PASS", "rows": rows, "aa": {}, "incomplete": []})
    for i in range(26):
        assert f"| m{i} |" in text


def test_check_code_flags_a_changed_copy(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "configs").mkdir()
    (tmp_path / "scripts" / "sweep_core.py").write_text("x", encoding="utf-8")
    manifest = {"81_root_bvh_time_wider/scripts/sweep_core.py": RC.sha256_file(tmp_path / "scripts" / "sweep_core.py")}
    problems = RC.check_code(manifest, tmp_path)
    assert any("run_flow.py" in p for p in problems)
    assert not any("sweep_core.py" in p for p in problems)


# -- real data ---------------------------------------------------------------------------------------------------------
def _commands():
    if not COMMANDS.is_file():
        pytest.skip("configs/commands_from_81.json not made yet (run scripts/make_commands.py)")
    return json.loads(COMMANDS.read_text(encoding="utf-8"))


def test_real_26_commands_in_81_order():
    doc = _commands()
    assert len(doc["time"]) == 26
    tri = [e["triangles"] for e in doc["time"]]
    assert tri == sorted(tri)
    assert all(e["rays"] == 64 for e in doc["time"])


def test_real_inputs_are_in_the_manifest_and_match():
    if not SRC.is_dir():
        pytest.skip("winner 81's frozen output is not present")
    doc = _commands()
    manifest = RC.load_manifest(MANIFEST)
    problems = RC.check_inputs(doc, manifest, SRC, REPO, quick=False)
    assert problems == []


def test_real_gate_string_equals_the_frozen_verdict():
    if not (SRC / "verdict.json").is_file():
        pytest.skip("winner 81's verdict is not present")
    gate = None
    for node in ast.parse(RUN_FLOW_81.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "GATE" for t in node.targets):
            gate = ast.literal_eval(node.value)
    assert gate == json.loads((SRC / "verdict.json").read_text(encoding="utf-8"))["gate"]
