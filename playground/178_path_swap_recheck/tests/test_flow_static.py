"""Idea 178: folder layout, the flow's declaration and its guard rails. Reads files and imports the flow; runs nothing."""
import json
import re

import conftest  # noqa: F401
from conftest import IDEA, REPO

SCRIPTS = ("run_flow.py", "recheck_math.py", "make_paths.py", "timed_run.py", "regen_report.py")


def text(rel):
    return (IDEA / rel).read_text(encoding="utf-8")


def test_the_folder_layout_is_complete():
    for rel in ("README.md", "run_all.bat", "configs/gate.yaml", "configs/recheck.json", "cpp/src/nosp_x178_swap_cost.cpp",
                "cpp/src/x178_win.cpp", "cpp/src/x178_win.hpp", "tests/conftest.py", *(f"scripts/{s}" for s in SCRIPTS)):
        assert (IDEA / rel).is_file(), rel


def test_the_flow_declares_its_stages_and_the_timed_ones():
    import run_flow
    names = [s.name for s in run_flow.PIPE.stages]
    assert names == ["paths", "build_control", "build_first", "build_paths", "measure", "control", "oracle_paths",
                     "build_sweeps", "measure_sweeps", "oracle_sweeps", "decision"]
    gate = run_flow.PIPE.describe_gate()
    assert gate["timed_stages"] == ["measure", "measure_sweeps"] and gate["first_timed_stage"] == "measure"
    assert gate["gate_spec"]["quantifier"] == "any" and gate["gate_spec"]["model_scored"] is False
    json.dumps(run_flow.PARAMS.resolve(False)), json.dumps(run_flow.PARAMS.resolve(True))   # JSON-serializable
    assert run_flow.PARAMS.resolve(True)["segments"] == 16 and run_flow.PARAMS.resolve(False)["segments"] == 64


def test_every_tool_command_goes_through_the_timed_runner():
    flow = text("scripts/run_flow.py")
    assert "fc.run(" not in flow and "subprocess" not in flow and "os.system" not in flow
    assert flow.count("timed_run.run(") == 1                      # inside run_tool, the one way out
    runner = text("scripts/timed_run.py")
    for needle in ("timeout_s", "stall_s", "kill_tree", "heartbeat_s", "fc._record_binary"):
        assert needle in runner, needle


def test_only_one_stage_decides_and_only_through_the_gate_spec():
    flow = text("scripts/run_flow.py")
    assert flow.count("ctx.decide_gate(") == 1 and "ctx.decide(" not in flow
    assert "GATE_SPEC.evaluate(rows)" in flow


def test_stage_one_has_no_network_and_no_training():
    for script in SCRIPTS:
        body = text(f"scripts/{script}")
        for needle in ("import torch", "onnxruntime", "sklearn", "train_model", "NOSP_ALLOW_CPU_TRAIN"):
            assert needle not in body, (script, needle)
    tool = text("cpp/src/nosp_x178_swap_cost.cpp")
    assert "onnx" not in tool.lower() and "SwapScheduler.hpp" not in tool


def test_the_tool_is_registered_in_the_root_build_and_writes_nothing_of_idea_26():
    cmake = (REPO / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "add_executable(nosp_x178_swap_cost" in cmake
    assert "playground/178_path_swap_recheck/cpp/src" in cmake
    tool = text("cpp/src/nosp_x178_swap_cost.cpp")
    for writer in ("SaveSwapBucket", "ds.Save(", ".Save("):
        assert writer not in tool, writer                          # it reads buckets and datasets, never writes one
    for name in ('"load_times_warm.csv"', '"load_times_cold.csv"', '"load_times_warm_gpu.csv"', '"ray_work.csv"',
                 '"ray_work_reps.csv"', '"swap_cost.csv"', '"measure.json"'):
        assert name in tool, name
    assert "tree,role,bytes,reps,median_ms,p99_ms,store,ac_line_status" in tool   # the label tool's --load-ms format
    # the cost breakdown's two counts, after the columns older readers know
    assert "tree,role,segment,frames,cost_units,median_ms,p99_ms,box_tests,tri_tests" in tool
    assert '"cost_unit_weights"' in tool


def test_the_report_can_be_written_again_without_running_or_measuring_anything():
    regen = text("scripts/regen_report.py")
    for needle in ("timed_run", "run_tool", "subprocess", "os.system", "PIPE.main", "verdict"):
        assert needle not in regen.split('"""', 2)[2], needle       # the code after the docstring
    flow = text("scripts/run_flow.py")
    body = flow[flow.index("def regenerate_report("):flow.index("# -- stages ---")]
    for needle in ("run_tool(", "tool(", "write_verdict", "state.json\").write", "decide_gate"):
        assert needle not in body, needle


def test_the_flow_never_edits_idea_26_or_shared_code():
    flow = text("scripts/run_flow.py")
    assert "26_path_segment_swap_scheduler" not in flow            # the record is read from the config, by the tests
    for script in SCRIPTS:
        body = text(f"scripts/{script}")
        assert "winning_ideas" not in body and "build-variants" not in body


def test_the_launcher_runs_the_integrity_check_first_and_returns_the_flows_code():
    bat = text("run_all.bat")
    assert bat.index("check_integrity.bat") < bat.index("run_flow.py")
    assert re.search(r'run_flow\.py" %\*\s*\r?\nexit /b %errorlevel%', bat)


def test_the_readme_gives_the_owner_run_commands_with_time_estimates():
    readme = text("README.md")
    for needle in (r"playground\178_path_swap_recheck\run_all.bat --quick", r"playground\178_path_swap_recheck\run_all.bat",
                   "about 4 minutes", "4 to 7 hours", "CONFIRMED", "2026-11-24", "quiet", "BUILT, NOT RUN"):
        assert needle in readme, needle
