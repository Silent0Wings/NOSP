"""Static checks of idea 182: the pins, the confirmed gate and its machine-readable spec, the flow's shape, the units,
the shader's timed path (no read-back, barrier or sync), and that nothing outside this folder is touched."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import pins as P  # noqa: E402
import timing_rule as T  # noqa: E402

GATE = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
CFG = P.load_cfg()
PINS = json.loads((IDEA / "configs" / "pins.json").read_text(encoding="utf-8"))["pins"]
HEX = re.compile(r"^[0-9a-f]{64}$")
SRC = IDEA / "cpp" / "src"
SHADER = (IDEA / "cpp" / "shaders" / "trace.comp").read_text(encoding="utf-8")
TOOL_CPP = (SRC / "nosp_x182_gpu_trace.cpp").read_text(encoding="utf-8")
TRACER_CPP = (SRC / "x182_tracer.cpp").read_text(encoding="utf-8")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# -- pins ---------------------------------------------------------------------------------------------------------------

def test_every_pinned_input_is_listed_and_small_ones_match():
    assert set(PINS) == set(P.pinned_paths(CFG))
    assert len(PINS) >= 120
    for rel, want in PINS.items():
        if rel == CFG["tool"]:
            continue
        assert HEX.match(want or ""), f"{rel} is not pinned"
        path = REPO / rel
        assert path.is_file(), f"{rel} is missing"
        if path.stat().st_size < 8 << 20:
            assert _sha(path) == want, f"{rel} changed since it was pinned"


def test_the_pins_cover_winner_81s_26_meshes_and_every_family():
    assert sum(1 for k in PINS if "81_root_bvh_time_wider/full/02_picks/" in k) == 26
    assert sum(1 for k in PINS if "81_root_bvh_time_wider/full/03_time/" in k) == 26
    assert sum(1 for k in PINS if "80_root_bvh_retime/full/02_picks/" in k) == 2          # the quick run's bunny and dragon_res4
    for needed in ("62_classifier_rejittered_rays/full/03_score/scorer_seed1337.csv", "61_hybrid_root_confirm/full/08_score_arms/seed1337_H1.csv",
                   "47_hybrid_global_local_split/full/08_score_arms/heuristic_views.csv", "structures.nospstruct",
                   "winning_ideas/81_root_bvh_time_wider/configs/sweep.json", "81_root_bvh_time_wider/full/04_score/scores.json"):
        assert any(needed in k for k in PINS), needed


def test_the_tool_is_the_pinned_binary():
    tool = REPO / CFG["tool"]
    assert CFG["tool"] == "build-variants/x182/bin/nosp_x182_gpu_trace.exe"
    if not tool.is_file():
        pytest.skip("build the tool first (cpp/build_tool.bat), then scripts/pins.py --write")
    assert _sha(tool) == PINS[CFG["tool"]], "the tool was rebuilt: run scripts/pins.py --write"


def test_no_winner_file_is_written_by_this_idea():
    for path in list((IDEA / "scripts").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"(write_text|open\([^)]*['\"][wa]b?['\"])", text):
            line = text[text.rfind("\n", 0, m.start()) + 1:text.find("\n", m.end())]
            assert "winning_ideas" not in line, f"{path.name}: {line.strip()}"
    cm = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "winning_ideas" not in cm and "add_subdirectory(\"${NOSP_RAYLIB_SRC}\"" in cm
    assert "x182" not in (REPO / "CMakeLists.txt").read_text(encoding="utf-8", errors="replace")
    assert "build-variants\\x182" in (IDEA / "cpp" / "build_tool.bat").read_text(encoding="utf-8")


# -- the gate -----------------------------------------------------------------------------------------------------------

def test_the_gate_is_option_a_measurement_only_confirmed_by_the_owner_on_2026_11_25():
    assert GATE["status"] == "CONFIRMED" and GATE["confirmed_by"] == "owner" and str(GATE["confirmed_on"]) == "2026-11-25"
    assert GATE["option"] == "A" and GATE["kind"] == "measurement only"
    text = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
    assert "CONFIRMED by the owner 2026-11-25" in text and "PROPOSED" not in text
    assert set(GATE["result_table"]) == {"holds", "shrinks", "gone", "reverses", "not_feasible"}
    assert "never" in GATE["verdict_meaning"]["PASS"]


def test_the_gate_spec_matches_the_declared_sentence_and_only_judges_the_measurement():
    import gate_spec
    import run_flow

    spec = run_flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "timed mesh" and not spec.model_scored
    assert [c.describe() for c in spec.criteria] == ["aa_abs_error <= 0.0025", "aa_half_width <= 0.005", "picture_bad_rows == 0",
                                                     "baseline_parity_bad == 0"]
    assert gate_spec.spec_consistency_errors(spec.to_dict(), run_flow.PIPE.gate) == []
    assert GATE["quantifier_phrase"] == spec.quantifier_phrase and spec.quantifier_phrase in run_flow.GATE
    for needed in ("no pass or fail for any winner", "A/A control", "0.25 %", "0.5 %", "reproduced its winner's recorded cost",
                   "INCOMPLETE", "RTX 3080", "never a criterion"):
        assert needed in run_flow.GATE, needed
    assert " ".join(GATE["gate"].split()) in " ".join(run_flow.GATE.split())
    # No criterion is a winner's ratio: the table is the result, not a gate.
    assert not any("ratio" in c.metric and "aa" not in c.metric for c in spec.criteria)


def test_the_flow_has_the_plans_stages_and_a_quick_run_never_decides():
    import run_flow

    d = run_flow.PIPE.describe_gate()
    assert d["stages"] == ["source", "tool", "recipes", "picture", "parity", "estimate", "timing", "shots", "score", "summary"]
    assert d["timed_stages"] == ["timing"]
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert 'raise Incomplete("quick run: no decision' in flow
    assert "subprocess" not in flow and "fc.run(" not in flow          # every command goes through timed_run (timeout + stall)
    assert flow.count("timed_run.run(") == 1 and "_cooldown(ctx" in flow and "screenshots.json" in flow
    assert "ctx.decide(" not in flow and "decide_gate" in flow
    assert run_flow.PARAMS.resolve(True)["repeats"] == 5 and run_flow.PARAMS.resolve(False)["repeats"] == 20
    assert run_flow.PARAMS.resolve(False)["views"] == 216 and run_flow.PARAMS.resolve(True)["views"] == 36


def test_the_units_are_the_plans():
    full, quick = P.units(CFG, "full"), P.units(CFG, "quick")
    assert [u["name"] for u in quick] == ["root/bunny", "root/dragon_res4"]
    assert sum(1 for u in full if u["family"] == "root") == 26
    assert [u["name"] for u in full if u["family"] != "root"] == ["classifier/bunny", "hybrid61/bunny", "hybrid47/bunny", "structure/bunny"]
    winners = sorted(w for f in CFG["families"].values() for w in f["winners"])
    assert winners == ["14", "47", "56", "61", "62", "75", "81"]          # 09 and 59 are declared not feasible
    assert CFG["sizes"]["timed"] == [1920, 1080] and CFG["sizes"]["small"] == [64, 64]
    assert CFG["layouts"] == {"timed": ["n32"], "reported": ["n32", "n64", "wide4"]}
    assert CFG["aa"] == {"ratio_max": 0.0025, "half_width_max": 0.005}
    assert CFG["cooldown"] == {"heavy_s": 7200, "idle_s": 3000, "skip_below_c": 47, "poll_s": 60}
    assert CFG["estimate"]["limit_minutes"] == 180


# -- the shader and the timed path ---------------------------------------------------------------------------------------

def test_the_shader_is_one_dispatch_with_no_atomics_and_exact_cpu_maths():
    assert "layout(local_size_x = 8, local_size_y = 8) in;" in SHADER
    for banned in ("atomicCounter", "atomicAdd", "memoryBarrier", "barrier()", "imageLoad", "max(", "min("):
        assert banned not in SHADER, banned                    # the CPU's branches, never min/max (NaN takes the same side)
    assert SHADER.count("imageStore(") == 3                    # hits; counts and ray directions only in the untimed builds
    assert "#ifdef X182_COUNT\n    imageStore(uCounts" in SHADER and "#ifdef X182_DUMP_RAYS\n    imageStore(uRayDirs" in SHADER
    assert "precise float det" in SHADER and "Recip(det)" in SHADER and "fma(-b, y, 1.0)" in SHADER
    assert "const float kDetEps = 1e-8;" in SHADER and "const float kTMax = 1e30;" in SHADER
    assert "#if X182_LAYOUT == 0" in SHADER and "uint stack[X182_STACK];" in SHADER


def test_the_timed_frame_has_no_sync_readback_or_buffer_write():
    def body(name: str) -> str:
        start = TRACER_CPP.index(f"void Tracer::{name}(")
        return TRACER_CPP[start:TRACER_CPP.index("\n}\n", start)]

    for fn in ("Dispatch", "DispatchTimed"):
        b = body(fn)
        assert b.count("gl.DispatchCompute(") == 1
        for banned in ("Finish", "MemoryBarrier", "GetTexImage", "BufferSubData", "BufferData", "GetQueryObject", "Flush"):
            assert banned not in b, f"{fn}: {banned}"
    timed = body("DispatchTimed")
    assert timed.index("gl.Uniform1ui") < timed.index("gl.BeginQuery") < timed.index("gl.DispatchCompute") < timed.index("gl.EndQuery")
    # The tool's frame: glFinish BEFORE the query, results read after the view's last round.
    frame = TOOL_CPP[TOOL_CPP.index("const auto frame = [&]"):TOOL_CPP.index("int roundPrev = kNoKey;")]
    assert frame.index("tr.Prepare(") < frame.index("x149::gl.Finish();") < frame.index("tr.DispatchTimed(")
    assert "GetQueryObject" not in frame and "ReadHits" not in frame and "MemoryBarrier" not in frame
    assert TOOL_CPP.index("for (std::uint32_t r = 0; r < args.repeats; ++r) {\n                const std::vector<std::size_t> order") < \
        TOOL_CPP.index("// The results, read once the view's last timed frame is submitted.")


def test_the_tools_file_formats_are_the_ones_the_flow_reads():
    assert '"' + ",".join(T.SAMPLE_COLUMNS) + '\\n"' in TOOL_CPP
    joined = TOOL_CPP.replace('"\n          "', "")
    assert ",".join(T.TIME_COLUMNS) + "\\n" in joined
    common = (SRC / "x182_common.hpp").read_text(encoding="utf-8")
    assert '"' + T.ORDER_RULE + '"' in common
    assert '{ "view", "arm", "tree", "fallback" }' in TOOL_CPP
    for mode_file in ('"_count.csv"', '"_time.csv"', '"_samples.csv"', '"_trees.csv"'):
        assert mode_file in TOOL_CPP
    assert "NvOptimusEnablement" in TOOL_CPP                        # the discrete GPU on a two-GPU laptop


def test_the_gl_layer_is_a_copy_of_winner_149s_with_additions_only():
    ours = (SRC / "x149_gl.hpp").read_text(encoding="utf-8")
    theirs = (REPO / "winning_ideas" / "149_gpu_resident_visibility" / "cpp" / "src" / "x149_gl.hpp").read_text(encoding="utf-8")
    for line in theirs.splitlines():
        m = re.match(r"\s*X\((\w[\w \*]*), (\w+), ", line)
        if m:
            assert f", {m.group(2)}, " in ours, m.group(2)
    for added in ("GetTexImage", "PixelStorei", "DeleteProgram", "Uniform2i", "kRG32UI", "kRGBA32F"):
        assert added in ours


def test_the_launcher_calls_the_integrity_check_first_and_returns_the_flows_code():
    bat = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert bat.index("check_integrity.bat") < bat.index("run_flow.py")
    assert "exit /b %errorlevel%" in bat and "--static --write-verdict" in bat
