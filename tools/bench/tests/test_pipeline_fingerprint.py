"""
Fingerprint scoping in playground/_shared/pipeline.py (owner request 2026-11-16): the resume key hashes only the
shared modules a flow imports, a logged NOSP_COSMETIC_CHANGE override resumes across a declared-cosmetic change, and
state.json files written before the change still resume.

Pure: a fake _shared folder and a tiny flow in a temporary folder; no tool, no GPU, no subprocess.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SHARED = REPO / "playground" / "_shared"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

import thermal  # noqa: E402


def _w(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def fake_shared(tmp_path):
    sh = tmp_path / "shared"
    _w(sh / "pipeline.py", "import flow_common\n")
    _w(sh / "flow_common.py", "X = 1\n")
    _w(sh / "a.py", "A = 1\n")
    _w(sh / "b.py", "import c\n")
    _w(sh / "c.py", "C = 1\n")
    _w(sh / "d.py", "D = 1\n")
    _w(sh / "e.py", "E = 1\n")
    _w(sh / "unused.py", "U = 1\n")
    return sh


def _names(paths):
    return sorted(p.name for p in paths)


def test_shared_imports_follows_the_graph(tmp_path, fake_shared):
    import pipeline as pl
    scripts = tmp_path / "idea" / "scripts"
    flow = _w(scripts / "run_flow.py", "import a\nimport helper\nSCRIPT = SHARED / 'd.py'\n")
    helper = _w(scripts / "helper.py", "from b import thing\n")
    got = pl.shared_imports([flow, helper], shared=fake_shared, repo=tmp_path)
    # pipeline (the engine) and its import flow_common always count; b brings c; d is named as a script
    assert _names(got) == ["a.py", "b.py", "c.py", "d.py", "flow_common.py", "pipeline.py"]
    dyn = _w(scripts / "dyn.py", "import importlib\nm = importlib.import_module('e')\n")
    assert "e.py" in _names(pl.shared_imports([flow, helper, dyn], shared=fake_shared, repo=tmp_path))
    assert "unused.py" not in _names(pl.shared_imports([flow, helper, dyn], shared=fake_shared, repo=tmp_path))


def test_shared_imports_follows_a_path_literal_and_survives_a_syntax_error(tmp_path, fake_shared):
    import pipeline as pl
    _w(tmp_path / "playground" / "7_other" / "scripts" / "core.py", "import e\n")
    flow = _w(tmp_path / "idea" / "scripts" / "run_flow.py",
              "p = REPO / 'playground/7_other/scripts/core.py'\n")
    assert "e.py" in _names(pl.shared_imports([flow], shared=fake_shared, repo=tmp_path))
    _w(fake_shared / "a.py", "def broken(:\n")
    flow2 = _w(tmp_path / "idea2" / "scripts" / "run_flow.py", "import a\n")
    assert "a.py" in _names(pl.shared_imports([flow2], shared=fake_shared, repo=tmp_path))


def test_real_flows_do_not_import_every_shared_module():
    """On the real tree: every flow gets the engine; the resolver never returns a file outside _shared."""
    import pipeline as pl
    idea = next(p for p in sorted((REPO / "playground").iterdir()) if (p / "scripts" / "run_flow.py").is_file())
    h = pl.code_hashes(idea)
    assert "pipeline.py" in h["shared_modules"] and "flow_common.py" in h["shared_modules"]
    assert set(h["shared_modules"]) <= {p.name for p in SHARED.glob("*.py")}
    assert len(h["shared_sha256"]) == 64 and len(h["shared_scoped_sha256"]) == 64


# -- the engine: resume across an unrelated shared edit, the cosmetic override, old state files ----------------------

@pytest.fixture
def tiny(tmp_path, monkeypatch, fake_shared):
    import flow_common as fc
    import pipeline as pl

    idea = tmp_path / "999_tiny"
    _w(idea / "scripts" / "run_flow.py", "import a\n")
    out = tmp_path / "_output"
    monkeypatch.setattr(pl, "SHARED", fake_shared)
    monkeypatch.setattr(fc, "output_root", lambda i, mode: out / Path(i).name / mode)
    monkeypatch.setattr(pl, "_hardware", lambda: {"stub": True})
    monkeypatch.setattr(pl, "_git_state", lambda: {"git_commit": None, "git_dirty": None})
    monkeypatch.delenv(pl.ENV_COSMETIC, raising=False)
    monkeypatch.delenv(thermal.ENV_GUARD, raising=False)
    thermal.set_guard(None)
    verdicts = []
    monkeypatch.setattr(fc, "write_verdict", lambda *a, **k: verdicts.append(k) or 0)
    yield pl, idea, out / idea.name / "full" / "state.json", verdicts
    thermal.reset()


def _pipe(pl, idea, ran, k=1):
    def source(ctx):
        ran.append("source")
        return {"n": 3}

    def summary(ctx):
        ran.append("summary")
        return ctx.decide("PASS", passed=1, total=1, detail="ok")

    return pl.Pipeline(idea, gate="g", params=pl.Params(full={"k": k}),
                       stages=[pl.Stage("source", source), pl.Stage("summary", summary)])


def _args(**kw):
    base = dict(quick=False, dataset=None, from_stage=None, only=None, force=False, list=False, describe_gate=False)
    base.update(kw)
    return argparse.Namespace(**base)


def _stages(verdicts):
    return {s["name"]: s for s in verdicts[-1]["provenance"]["stages"]}


def test_unrelated_shared_edit_resumes_imported_edit_reruns(tiny, fake_shared):
    pl, idea, state_file, verdicts = tiny
    ran = []
    _pipe(pl, idea, ran).run(_args())
    assert ran == ["source", "summary"]
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert state["config_fingerprint"] and state["stages"]["source"]["resume_sha256"]

    _w(fake_shared / "unused.py", "U = 2\n")             # the flow does not import it
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == []
    st = _stages(verdicts)
    assert st["source"]["status"] == "resumed" and st["source"]["resume_basis"] == "scoped"
    assert verdicts[-1]["provenance"]["shared_modules"] == ["a.py", "flow_common.py", "pipeline.py"]

    _w(fake_shared / "a.py", "A = 2\n")                  # the flow imports it: every stage runs again
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == ["source", "summary"]
    _w(fake_shared / "flow_common.py", "X = 2\n")        # the engine's import counts for every flow
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == ["source", "summary"]
    ran.clear()
    _pipe(pl, idea, ran, k=2).run(_args())               # other parameters: a fresh state, as before
    assert ran == ["source", "summary"]


def test_cosmetic_override_is_recorded_and_needs_a_reason(tiny, fake_shared, monkeypatch, capsys):
    pl, idea, state_file, verdicts = tiny
    ran = []
    _pipe(pl, idea, ran).run(_args())
    _w(idea / "scripts" / "run_flow.py", "import a  # a comment\n")

    monkeypatch.setenv(pl.ENV_COSMETIC, "1")              # a bare flag is not a reason: ignored
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == ["source", "summary"] and "ignored" in capsys.readouterr().out

    _w(idea / "scripts" / "run_flow.py", "import a  # another comment\n")
    monkeypatch.setenv(pl.ENV_COSMETIC, "comment only in run_flow.py")
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == []
    state = json.loads(state_file.read_text(encoding="utf-8"))
    ov = state["cosmetic_overrides"]
    assert len(ov) == 1 and ov[0]["reason"] == "comment only in run_flow.py" and ov[0]["stages"] == ["source", "summary"]
    assert ov[0]["from_code_sha256"]["source"] == state["stages"]["source"]["code_sha256"]
    assert state["stages"]["source"]["code_sha256"] != ov[0]["code_sha256"]     # the record keeps the code it ran with
    prov = verdicts[-1]["provenance"]
    assert prov["cosmetic_override"]["reason"] == "comment only in run_flow.py"
    assert _stages(verdicts)["source"]["resume_basis"] == "cosmetic"

    monkeypatch.delenv(pl.ENV_COSMETIC)                   # the accepted code resumes later without the variable
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == [] and _stages(verdicts)["source"]["cosmetic_reason"] == "comment only in run_flow.py"
    assert len(json.loads(state_file.read_text(encoding="utf-8"))["cosmetic_overrides"]) == 1
    _w(idea / "scripts" / "run_flow.py", "import a\nREAL = 2\n")   # a later real change re-runs
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == ["source", "summary"]


def _legacy_state(pl, idea, k=1):
    """A state.json as the engine wrote it before 2026-11-16 (no config_fingerprint, no resume_sha256)."""
    h = pl.code_hashes(idea)
    code_sha = hashlib.sha256((h["flow_sha256"] + h["shared_sha256"]).encode()).hexdigest()
    fp = hashlib.sha256(json.dumps({"params": {"k": k}, "dataset": "None", "stages": ["source", "summary"],
                                    "code": code_sha}, sort_keys=True, default=str).encode()).hexdigest()[:16]
    rec = {"outputs": {"n": 3}, "seconds": 1.0, "metrics": {}, "code_sha256": code_sha,
           "finished_utc": "2026-11-15T00:00:00+00:00", "binaries": []}
    summ = dict(rec, outputs={"_decision": {"verdict": "PASS", "passed": 1, "total": 1, "report": None,
                                            "detail": "ok"}})
    return {"fingerprint": fp, "stages": {"source": rec, "summary": summ}}


def test_old_state_file_still_resumes(tiny):
    pl, idea, state_file, verdicts = tiny
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(_legacy_state(pl, idea)), encoding="utf-8")
    ran = []
    _pipe(pl, idea, ran).run(_args())
    assert ran == [] and _stages(verdicts)["source"]["status"] == "resumed"
    assert "resume_basis" not in _stages(verdicts)["source"]
    # nothing ran, so the file is not rewritten (as before); a re-run of one stage writes the new keys
    _pipe(pl, idea, ran).run(_args(from_stage="summary"))
    state = json.loads(state_file.read_text(encoding="utf-8"))
    assert ran == ["summary"] and "config_fingerprint" in state and "resume_sha256" in state["stages"]["summary"]
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == []


def test_old_state_file_from_other_parameters_or_code_is_not_resumed(tiny, fake_shared):
    pl, idea, state_file, verdicts = tiny
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(_legacy_state(pl, idea, k=5)), encoding="utf-8")
    ran = []
    _pipe(pl, idea, ran).run(_args())
    assert ran == ["source", "summary"]
    state_file.write_text(json.dumps(_legacy_state(pl, idea)), encoding="utf-8")
    _w(fake_shared / "unused.py", "U = 3\n")          # an old record has no scoped hash: any code change re-runs
    ran.clear()
    _pipe(pl, idea, ran).run(_args())
    assert ran == ["source", "summary"]


def test_list_shows_the_resume_basis(tiny, fake_shared, capsys):
    pl, idea, state_file, verdicts = tiny
    _pipe(pl, idea, []).run(_args())
    _w(fake_shared / "unused.py", "U = 4\n")
    capsys.readouterr()
    assert _pipe(pl, idea, []).run(_args(list=True)) == 0
    assert "done (scoped)" in capsys.readouterr().out
