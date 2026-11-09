"""Idea 68: _score_tree returns the prediction provenance, and the cache stage hands it on. Stubbed; no binary, no data."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import run_flow as F  # noqa: E402


class _Ctx(SimpleNamespace):
    pass


def _stub_all(monkeypatch, tmp_path):
    ctx = _Ctx(stage_dir=tmp_path)

    monkeypatch.setattr(F.S, "require_binary", lambda name, *a, **k: Path(name))
    monkeypatch.setattr(F.po, "sha256_file", lambda p: "0" * 64)
    monkeypatch.setattr(F.po, "write_predictions_csv",
                        lambda *a, **k: SimpleNamespace(model_sha256="abc"))

    def fake_run(cmd, log=None, ok_codes=(0,), **kwargs):
        out = Path(cmd[cmd.index("--out") + 1])
        with open(str(out) + "_views.csv", "w", newline="", encoding="utf-8") as f:
            f.write("view_id,pred_cost,sah_cost_rebuilt,degenerate\n")
            f.write("0,1.5,2.0,0\n")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(F.fc, "run", fake_run)
    return ctx


def test_score_tree_returns_the_prediction_provenance_as_a_fourth_value(monkeypatch, tmp_path):
    ctx = _stub_all(monkeypatch, tmp_path)
    result = F._score_tree(ctx, "unit", [[0.0]], Path("model.onnx"), Path("hier.bin"), Path("data.nospds"))
    assert len(result) == 4
    pred_cost, sah_cost, degenerate, prov = result
    assert pred_cost == {0: 1.5}
    assert sah_cost == {0: 2.0}
    assert degenerate == 0
    assert isinstance(prov, dict)
    assert prov["model_sha256"] == "abc"


def test_cache_stage_hands_on_prediction_provenance_and_appends_every_scoring_call():
    src = Path(F.__file__).read_text(encoding="utf-8")
    assert "prediction_provenance" in src
    assert src.count("provenance.append") >= 3
    # no call to _score_tree may drop the fourth value
    for line in src.splitlines():
        m = re.match(r"^\s*(.+?)\s*=\s*_score_tree\(", line)
        if m:
            assert m.group(1).count(",") == 3, line
