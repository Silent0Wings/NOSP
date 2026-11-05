"""
Idea 07 run as a whole flow when the sweep tool leaves no JSON behind.

The gate is decided from the tool's JSON only, so a missing file must stop the flow: no PASS or
FAIL, a non-zero exit, and the summary stage never runs. The tool is a stand-in (`fc.run` is
replaced), output goes to a temporary folder, and nothing touches the recorded verdict.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
import run_flow as flow  # noqa: E402

HELP = "--out --shells --directions --mode --report --mesh " + " ".join(flow.MESHES)
GATE_JSON = {"gatePassed": False, "bestGainPct": 0.1, "passingShells": 0, "buildTimeIncreasePct": 0.0}


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / flow.SWEEP_BIN).write_bytes(b"stand-in")
    monkeypatch.setattr(fc, "BIN", bin_dir)
    monkeypatch.setattr(fc, "OUTPUT", tmp_path / "_output")
    return tmp_path


def _stand_in_tool(write_json):
    def run(cmd, **_kwargs):
        if "--help" in map(str, cmd):
            return SimpleNamespace(stdout=HELP, stderr="", returncode=0)
        args = [str(c) for c in cmd]
        out = Path(args[args.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.md").write_text("prose is never parsed\n", encoding="utf-8")
        if write_json:
            (out / "verdict.json").write_text(json.dumps(GATE_JSON), encoding="utf-8")
        return SimpleNamespace(stdout="", stderr="", returncode=0)
    return run


def _run_flow():
    with pytest.raises(SystemExit) as exit_info:
        flow.PIPE.main(["--quick", "--force"])
    return exit_info.value.code


def _verdict(sandbox):
    path = fc.output_root(IDEA, "quick") / "verdict.json"
    assert sandbox in path.parents, "the test must not write to the real output folder"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def test_flow_with_the_json_decides_the_gate(sandbox, monkeypatch):
    monkeypatch.setattr(fc, "run", _stand_in_tool(write_json=True))
    assert _run_flow() == 4
    assert _verdict(sandbox)["verdict"] == "FAIL"


def test_flow_with_the_json_deleted_stops_without_a_gate_result(sandbox, monkeypatch, capsys):
    monkeypatch.setattr(fc, "run", _stand_in_tool(write_json=False))
    code = _run_flow()
    assert code not in (0, 4)
    verdict = _verdict(sandbox)
    assert verdict is None or verdict["verdict"] not in ("PASS", "FAIL")
    captured = capsys.readouterr()
    assert "no verdict.json or report.json" in captured.out + captured.err
