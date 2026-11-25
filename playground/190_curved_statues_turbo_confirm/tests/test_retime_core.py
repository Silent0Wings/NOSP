"""Idea 190: tests of the pure helpers (no GPU, no tool, no powercfg) and of the real command config."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import retime_core as RC

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
MANIFEST = REPO / "winning_ideas" / "183_curved_occlusion_statues" / "MANIFEST.sha256"
COMMANDS = json.loads((IDEA / "configs" / "commands_from_183.json").read_text(encoding="utf-8"))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_load_manifest(tmp_path):
    p = tmp_path / "MANIFEST.sha256"
    p.write_text("abc123  _output/183_curved_occlusion_statues/full/a.csv\n\n" "def456  _output/x/b.bin\n", encoding="utf-8")
    assert RC.load_manifest(p) == {"_output/183_curved_occlusion_statues/full/a.csv": "abc123",
                                   "_output/x/b.bin": "def456"}


def test_sha256_file(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"hello")
    assert RC.sha256_file(p) == _sha(b"hello")


def test_expand_replaces_tokens_inside_arm_specs():
    repo, src = Path("R"), Path("S")
    args = ["{REPO}/tool.exe", "--mode", "time", "--arm", "field=field:{SRC}/06/a.bin",
            "--arm", "stored_mask=mask:{SRC}/06/m.bin", "--out", "{OUT}", "--rows", "{ROWS}"]
    got = RC.expand(args, repo, src, out=Path("O"), rows=Path("W"))
    assert got[0] == str(repo) + "/tool.exe"
    assert got[4] == "field=field:" + str(src) + "/06/a.bin"
    assert got[6] == "stored_mask=mask:" + str(src) + "/06/m.bin"
    assert got[8] == str(Path("O"))
    assert got[10] == str(Path("W"))


def test_expand_missing_out_raises():
    try:
        RC.expand(["--out", "{OUT}"], Path("R"), Path("S"))
    except ValueError:
        return
    raise AssertionError("a missing {OUT} must raise ValueError")


def test_input_files_from_plain_and_arm_specs():
    args = ["--poses", "{SRC}/03_tool/views/a.csv", "--arm", "field=field:{SRC}/06_train/x/atlas.bin",
            "--arm", "whole=whole", "--poses", "{SRC}/03_tool/views/a.csv"]
    assert RC.input_files(args) == ["03_tool/views/a.csv", "06_train/x/atlas.bin"]


def test_arm_names_and_arg_value():
    args = ["--arm", "whole=whole", "--arm", "field=field:{SRC}/x.bin", "--repeats", "20"]
    assert RC.arm_names(args) == ["whole", "field"]
    assert RC.arg_value(args, "--repeats") == "20"
    assert RC.arg_value(args, "--warmup") is None


def test_with_rounds_replaces_only_the_values():
    args = ["--warmup", "5", "--repeats", "20", "--frames", "64"]
    assert RC.with_rounds(args, 2, 3) == ["--warmup", "2", "--repeats", "3", "--frames", "64"]


def test_select_by_mesh_and_seed():
    entries = [{"mesh": "a", "seed": 1}, {"mesh": "a", "seed": 2}, {"mesh": "b", "seed": 1}, {"mesh": "c"}]
    assert [e["mesh"] + str(e.get("seed")) for e in RC.select(entries, ["a", "c"], [1])] == ["a1", "cNone"]
    assert len(RC.select(entries, ["a", "b"])) == 3


def test_kv_and_lines():
    assert RC.kv("TIME_MS rounds=12.5 n=3") == {"rounds": "12.5", "n": "3"}
    assert RC.lines("x\nTIME_MS a=1\nSHOT file=q.png\n", "SHOT") == ["SHOT file=q.png"]


def test_read_samples_per_view_frame_and_stats(tmp_path):
    samples = tmp_path / "s_samples.csv"
    samples.write_text("# renderer=NVIDIA GeForce RTX 3080\n# triangles=1000\n# arm whole usable=1\n"
                       "arm,view,frame_ns\nwhole,0,100\nwhole,0,200\nwhole,1,300\n", encoding="utf-8")
    run = RC.read_samples(samples)
    assert run["meta"]["triangles"] == "1000"
    assert "RTX 3080" in run["meta"]["renderer"]
    assert run["arms"]["whole"]["usable"] == "1"
    assert len(run["rows"]) == 3
    assert RC.per_view_frame(run["rows"]) == {"whole": {"0": 150.0, "1": 300.0}}

    stats = tmp_path / "s_stats.csv"
    stats.write_text("arm,view,frames,sampled_frames,triangles_drawn,covered_px,wrong_px,fallback_frames\n"
                     "field,0,64,8,100,50,5,0\nfield,1,64,8,50,25,5,1\n", encoding="utf-8")
    got = RC.read_stats(stats)
    assert got["field"]["frames"] == 128.0
    assert got["field"]["triangles_drawn"] == 150.0
    assert got["field"]["fallback_frames"] == 1.0


def _tree(tmp_path, body: bytes = b"A"):
    repo = tmp_path / "repo"
    (repo / "bin").mkdir(parents=True)
    (repo / "bin" / "tool.exe").write_bytes(b"tool")
    (repo / "mesh.txt").write_text("m", encoding="utf-8")
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.csv").write_bytes(body)
    doc = {"tool": "bin/tool.exe", "tool_sha256_now": _sha(b"tool"), "tool_sha256_in_183_verdict": [_sha(b"tool")],
           "time": [{"args": ["{REPO}/bin/tool.exe", "--mode", "time", "--mesh", "{REPO}/mesh.txt",
                              "--poses", "{SRC}/a.csv"]}],
           "profile": [], "shots": []}
    manifest = {"_output/183_curved_occlusion_statues/full/a.csv": _sha(b"A")}
    return doc, manifest, src, repo


def test_check_inputs_ok_changed_and_missing(tmp_path):
    doc, manifest, src, repo = _tree(tmp_path)
    assert RC.check_inputs(doc, manifest, src, repo) == []

    doc2, manifest2, src2, repo2 = _tree(tmp_path / "second", body=b"CHANGED")
    problems = RC.check_inputs(doc2, manifest2, src2, repo2)
    assert any("changed" in p and "a.csv" in p for p in problems)

    doc3, manifest3, src3, repo3 = _tree(tmp_path / "third")
    (src3 / "a.csv").unlink()
    problems = RC.check_inputs(doc3, manifest3, src3, repo3)
    assert any("missing" in p and "a.csv" in p for p in problems)


def test_check_inputs_tool_sha_mismatch(tmp_path):
    doc, manifest, src, repo = _tree(tmp_path)
    doc["tool_sha256_now"] = _sha(b"other")
    assert any("tool changed" in p for p in RC.check_inputs(doc, manifest, src, repo))


def test_compare_rows_with_missing_silent_values():
    cells = {"armadillo": {"worst_median": 0.8, "worst_hi": 0.9}}
    rows = RC.compare_rows(cells, {"armadillo": {"worst_median": 0.85}, "dragon_res1": 0.7})
    by = {r["mesh"]: r for r in rows}
    assert by["armadillo"]["turbo_worst_median"] == 0.8
    assert by["armadillo"]["silent_worst_median"] == 0.85
    assert by["armadillo"]["silent_worst_hi"] is None
    assert by["dragon_res1"]["turbo_worst_median"] is None
    assert by["dragon_res1"]["silent_worst_median"] == 0.7


def test_summary_md_has_holes_sentence_and_every_mesh():
    data = {"mode": "full", "verdict": "PASS", "reason": "ok", "power_plan": "Turbo", "gate_name": "g",
            "meshes": [{"mesh": "armadillo", "triangles": 10, "cell": {"worst_median": 0.8, "worst_hi": 0.9},
                        "pass": True},
                       {"mesh": "dragon_res1", "triangles": None, "cell": {}, "pass": None}],
            "compare": [{"mesh": "armadillo", "silent_worst_median": 0.85}],
            "aa": {"armadillo": {"ratio": 1.0001, "aa_abs_error": 0.0001, "aa_halfwidth": 0.001, "ok": True}},
            "reported_ratios": {"armadillo": {"stored_mask/whole": {"1337": 0.9}}}, "incomplete": [],
            "screenshots": ["x.png"]}
    text = RC.summary_md(data)
    assert "Holes (wrongly hidden parts) are reported only; they are never a criterion." in text
    assert "armadillo" in text and "dragon_res1" in text
    assert "Power plan read by the flow: Turbo." in text


def test_real_command_config_shape():
    assert len(COMMANDS["time"]) == 15
    assert len(COMMANDS["profile"]) == 5
    assert len(COMMANDS["shots"]) == 5
    for e in COMMANDS["time"]:
        names = RC.arm_names(e["args"])
        for need in ("whole", "whole_b", "field", "stored_mask"):
            assert need in names, (e["key"], need)
        assert RC.arg_value(e["args"], "--repeats") == "20"
        assert RC.arg_value(e["args"], "--warmup") == "5"


def test_real_command_inputs_are_in_the_real_manifest():
    manifest = RC.load_manifest(MANIFEST)
    rels = set()
    for section in ("time", "profile", "shots"):
        for e in COMMANDS[section]:
            rels.update(RC.input_files(e["args"]))
    assert rels, "the commands read no {SRC} inputs"
    for rel in sorted(rels):
        assert "_output/183_curved_occlusion_statues/full/" + rel in manifest, rel
