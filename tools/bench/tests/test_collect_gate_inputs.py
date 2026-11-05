"""collect_gate_inputs.py: box_tests / tri_tests come from the replay's counts CSV.

GateInputs.cpp re-hashes each metric's source and reads these two keys, so the entries
must name the counts file and carry its real sha256. No ctest is launched here: the
two CTest probes are replaced, because only the replay CSVs are under test.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect_gate_inputs as cgi  # noqa: E402

FRAMES = 3


def _write_replay(prefix: Path, counts=True, count_rows=FRAMES):
    rows = ["frame,inference_ran,cost_tree,cost_sah"]
    timing = ["frame,inference_ms,rebuild_ms"]
    for i in range(FRAMES):
        rows.append(f"{i},1,90,100")
        timing.append(f"{i},0.5,1.0")
    Path(f"{prefix}_slow_orbit.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    Path(f"{prefix}_slow_orbit_timing.csv").write_text("\n".join(timing) + "\n", encoding="utf-8")
    if counts:
        lines = ["frame,box_tests_tree,tri_tests_tree,box_tests_sah,tri_tests_sah"]
        lines += [f"{i},{10 + i},{20 + i},1,2" for i in range(count_rows)]
        Path(f"{prefix}_slow_orbit_counts.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run(tmp_path, monkeypatch):
    def fake_ctest(_dir, name, log):
        log.write_text(f"{name} passed\n", encoding="utf-8")
        return True

    monkeypatch.setattr(cgi, "ctest", fake_ctest)
    out = tmp_path / "gate_inputs.json"
    code = cgi.main(["--replay-prefix", str(tmp_path / "replay"), "--backend", "test", "--out", str(out),
                     "--min-inference-samples", "1"])
    assert code == 0
    return json.loads(out.read_text(encoding="utf-8"))["metrics"]


def test_counts_become_gate_metrics(tmp_path, monkeypatch):
    _write_replay(tmp_path / "replay")
    metrics = _run(tmp_path, monkeypatch)
    assert metrics["box_tests"]["value"] == 10 + 11 + 12
    assert metrics["tri_tests"]["value"] == 20 + 21 + 22
    source = Path(metrics["box_tests"]["source"])
    assert source.name == "replay_slow_orbit_counts.csv"
    assert metrics["box_tests"]["sha256"] == cgi.sha256(source)


def test_replay_without_counts_stays_not_measured(tmp_path, monkeypatch):
    _write_replay(tmp_path / "replay", counts=False)
    metrics = _run(tmp_path, monkeypatch)
    assert "box_tests" not in metrics and "tri_tests" not in metrics
    assert "composite_reduction_pct" in metrics


def test_frame_count_mismatch_is_refused(tmp_path, monkeypatch):
    _write_replay(tmp_path / "replay", count_rows=FRAMES - 1)
    with pytest.raises(SystemExit, match="frames"):
        _run(tmp_path, monkeypatch)
