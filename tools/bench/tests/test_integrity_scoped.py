"""
Integrity C5 (playground/_shared/integrity.py) with the scoped and cosmetic resumes of pipeline.py (owner item 70,
2026-11-16): a "scoped" resumed stage is OK when its resume_sha256 equals today's flow + imported-shared hash, a
"cosmetic" resumed stage is REVIEW with its reason, identical-code resumes stay OK, real mismatches stay BROKEN, and
provenance written before scoping (no resume_basis / resume_sha256) keeps the old behaviour.

Pure: synthetic provenance dicts and a verdict in a temporary folder; today's code hashes are injected. No flow run.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SHARED = REPO / "playground" / "_shared"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

import integrity  # noqa: E402

NOW = {"flow_sha256": "f" * 64, "shared_sha256": "s" * 64, "shared_scoped_sha256": "k" * 64,
       "imported_sha256": {}, "shared_modules": ["flow_common.py", "pipeline.py"]}


def _h(a: str, b: str) -> str:
    return hashlib.sha256((a + b).encode()).hexdigest()


COMBINED = _h(NOW["flow_sha256"], NOW["shared_sha256"])
SCOPED = _h(NOW["flow_sha256"], NOW["shared_scoped_sha256"])
OLD_CODE = _h(NOW["flow_sha256"], "o" * 64)          # same flow, a different (unimported) shared module


def test_identical_code_is_accepted():
    stages = [{"name": "a", "status": "ran", "code_sha256": COMBINED, "resume_sha256": SCOPED},
              {"name": "b", "status": "resumed", "code_sha256": COMBINED}]
    assert integrity.classify_stages(stages, NOW) == ([], [], [])


def test_scoped_resume_with_todays_scoped_hash_is_accepted():
    stages = [{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "scoped",
               "resume_sha256": SCOPED}]
    assert integrity.classify_stages(stages, NOW) == ([], ["a"], [])


def test_scoped_resume_with_another_scoped_hash_is_stale():
    other = _h(NOW["flow_sha256"], "x" * 64)   # an imported shared module changed after the run
    stages = [{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "scoped",
               "resume_sha256": other},
              {"name": "b", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "scoped"}]
    assert integrity.classify_stages(stages, NOW) == (["a", "b"], [], [])


def test_scoped_hash_without_scoped_basis_is_not_enough():
    # A stage that merely carries a matching resume_sha256 but no "scoped" basis keeps the old rule.
    stages = [{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_sha256": SCOPED}]
    assert integrity.classify_stages(stages, NOW) == (["a"], [], [])


def test_cosmetic_resume_is_listed_with_its_reason():
    stages = [{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "cosmetic",
               "resume_sha256": "z" * 64, "cosmetic_reason": "comment-only edit"},
              {"name": "b", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "cosmetic"}]
    prov = {"cosmetic_override": {"reason": "renamed a local variable"}}
    assert integrity.classify_stages(stages, NOW, prov) == (
        [], [], [("a", "comment-only edit"), ("b", "renamed a local variable")])


def test_old_provenance_keeps_todays_behaviour():
    stages = [{"name": "a", "status": "resumed", "code_sha256": OLD_CODE},
              {"name": "b", "status": "ran", "code_sha256": COMBINED}]
    assert integrity.classify_stages(stages, NOW) == (["a"], [], [])
    old_now = {k: v for k, v in NOW.items() if k != "shared_scoped_sha256"}
    stages[0].update(resume_basis="scoped", resume_sha256=SCOPED)
    assert integrity.classify_stages(stages, old_now) == (["a"], [], [])


# -- end to end through check_verdict_is_legitimate --------------------------------------------------------
@pytest.fixture
def verdict_env(tmp_path, monkeypatch):
    monkeypatch.setattr(integrity, "OUTPUT", tmp_path / "_output")
    monkeypatch.setattr(integrity, "code_hashes", lambda idea: dict(NOW))
    idea = tmp_path / "999_fake_idea"
    idea.mkdir()

    def write(stages, **prov_extra):
        out = tmp_path / "_output" / idea.name / "full"
        out.mkdir(parents=True, exist_ok=True)
        prov = {"flow_sha256": NOW["flow_sha256"], "shared_sha256": NOW["shared_sha256"],
                "shared_scoped_sha256": NOW["shared_scoped_sha256"], "imported_sha256": {},
                "binaries": [], "stages": stages,
                "gate_spec": {"quantifier": "all", "unit": "mesh", "min_units": 1}, **prov_extra}
        (out / "verdict.json").write_text(json.dumps(
            {"verdict": "PASS", "mode": "full", "total": 3, "passed": 3, "provenance": prov}), encoding="utf-8")
        return integrity.check_verdict_is_legitimate(idea)
    return write


def test_c5_ok_for_ran_and_identical_resume(verdict_env):
    r = verdict_env([{"name": "a", "status": "resumed", "code_sha256": COMBINED},
                     {"name": "b", "status": "ran", "code_sha256": COMBINED, "resume_sha256": SCOPED}])
    assert (r.status, r.reason) == ("OK", "")


def test_c5_ok_with_note_for_scoped_resume(verdict_env):
    r = verdict_env([{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "scoped",
                      "resume_sha256": SCOPED},
                     {"name": "b", "status": "ran", "code_sha256": COMBINED, "resume_sha256": SCOPED}])
    assert r.status == "OK"
    assert "scoped resume" in r.reason and "'a'" in r.reason


def test_c5_review_for_cosmetic_resume(verdict_env):
    r = verdict_env([{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "cosmetic",
                      "resume_sha256": "z" * 64, "cosmetic_reason": "docstring typo"}],
                    cosmetic_override={"reason": "docstring typo", "stages": ["a"]})
    assert r.status == "REVIEW"
    assert "NOSP_COSMETIC_CHANGE" in r.reason and "docstring typo" in r.reason


def test_c5_broken_beats_cosmetic_review(verdict_env):
    r = verdict_env([{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "cosmetic",
                      "cosmetic_reason": "docstring typo"},
                     {"name": "b", "status": "resumed", "code_sha256": OLD_CODE}])
    assert r.status == "BROKEN" and "['b']" in r.reason


def test_c5_broken_for_real_mismatch_and_old_state(verdict_env):
    r = verdict_env([{"name": "a", "status": "resumed", "code_sha256": OLD_CODE}])
    assert r.status == "BROKEN" and "resumed from older code" in r.reason
    r = verdict_env([{"name": "a", "status": "resumed", "code_sha256": OLD_CODE, "resume_basis": "scoped",
                      "resume_sha256": _h(NOW["flow_sha256"], "x" * 64)}])
    assert r.status == "BROKEN"
