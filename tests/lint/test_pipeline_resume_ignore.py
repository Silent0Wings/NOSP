"""Tests for the resume key of playground/_shared/pipeline.py: resume_config and the params entry resume_ignore_keys.

The old key formula is copied here as the reference. With no resume_ignore_keys, the new code must give the same key.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "playground" / "_shared"))

from pipeline import resume_config  # noqa: E402


def _old_config(p, dataset, stage_names):
    """The config Pipeline.run built before resume_ignore_keys existed (copied as the reference)."""
    return {"params": p, "dataset": dataset, "stages": stage_names}


def _old_config_fp(config):
    """The config fingerprint Pipeline.run stored before resume_ignore_keys existed (copied as the reference)."""
    return hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _old_fingerprint(config, code):
    """The code-inclusive fingerprint Pipeline.run stored before resume_ignore_keys existed (copied as the reference)."""
    return hashlib.sha256(json.dumps({**config, "code": code}, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _key(config):
    """The config part of the resume key, as the engine computes it."""
    return _old_config_fp(config)


SAMPLES = [
    ({"views": 4, "seeds": [1, 2], "gate": "x"}, "None", ["datagen", "score"]),
    ({"config": {"stage_limits": {"meshes": {"timeout_s": 360}}, "k": 3}, "seeds": [1]},
     "D:\\data\\a.nospds", ["source", "meshes", "summary"]),
    ({"fit_passes": 5, "max_seconds": 120.5, "flags": [True, None, "a"], "nested": {"b": {"c": 1}}},
     "None", ["one"]),
]


def test_default_key_equals_old_key() -> None:
    """With no resume_ignore_keys, the config, its fingerprint and the code fingerprint equal the old code's."""
    for p, dataset, stages in SAMPLES:
        new_config, ignored = resume_config(p, dataset, stages)
        old = _old_config(p, dataset, stages)
        assert json.dumps(new_config, sort_keys=True, default=str) == json.dumps(old, sort_keys=True, default=str)
        assert _key(new_config) == _old_config_fp(old)
        assert _old_fingerprint(new_config, "abc") == _old_fingerprint(old, "abc")
        assert ignored == {}


def test_listed_key_change_keeps_key() -> None:
    """A listed top-level key and a listed dotted path can change without changing the resume key."""
    base = {"fit_passes": 3, "max_seconds": 60, "resume_ignore_keys": ["max_seconds"]}
    later = {**base, "max_seconds": 600}
    assert _key(resume_config(base, "None", ["s"])[0]) == _key(resume_config(later, "None", ["s"])[0])

    limits = {"meshes": {"timeout_s": 360}, "score": {"timeout_s": 240}}
    before = {"config": {"stage_limits": limits, "k": 3}, "resume_ignore_keys": ["config.stage_limits"]}
    after = copy.deepcopy(before)
    after["config"]["stage_limits"]["meshes"]["timeout_s"] = 720
    assert _key(resume_config(before, "None", ["s"])[0]) == _key(resume_config(after, "None", ["s"])[0])


def test_unlisted_key_change_changes_key() -> None:
    """A key that is not listed still changes the resume key, also a sibling of a listed dotted path."""
    base = {"fit_passes": 3, "max_seconds": 60, "resume_ignore_keys": ["max_seconds"]}
    changed = {**base, "fit_passes": 4}
    assert _key(resume_config(base, "None", ["s"])[0]) != _key(resume_config(changed, "None", ["s"])[0])

    nested = {"config": {"stage_limits": {"m": {"timeout_s": 1}}, "k": 3}, "resume_ignore_keys": ["config.stage_limits"]}
    sibling = copy.deepcopy(nested)
    sibling["config"]["k"] = 4
    assert _key(resume_config(nested, "None", ["s"])[0]) != _key(resume_config(sibling, "None", ["s"])[0])


def test_ignored_values_are_recorded() -> None:
    """The values the run has for the listed keys are returned for the stage state; absent keys are not recorded;
    the caller's params are not changed."""
    p = {"config": {"stage_limits": {"m": {"timeout_s": 120}}, "k": 3}, "max_seconds": 60,
         "resume_ignore_keys": ["config.stage_limits", "max_seconds", "absent_timeout_s"]}
    before = copy.deepcopy(p)
    _, ignored = resume_config(p, "None", ["s"])
    assert ignored == {"config.stage_limits": {"m": {"timeout_s": 120}}, "max_seconds": 60}
    assert p == before


def test_bad_list_is_refused() -> None:
    """A resume_ignore_keys that is not a list of names is a ValueError, not a silent change of the key."""
    try:
        resume_config({"resume_ignore_keys": "max_seconds"}, "None", ["s"])
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_a_key_that_is_not_a_time_limit_is_refused():
    """Main session's guard: only a time limit may be left out of the resume key."""
    import pytest
    with pytest.raises(ValueError):
        resume_config({"resume_ignore_keys": ["learning_rate"], "learning_rate": 0.1}, "None", ["a"])


def test_the_list_itself_never_enters_the_key():
    """An empty list in a config gives the same key as no list at all."""
    a, _ = resume_config({"x": 1}, "None", ["a"])
    b, _ = resume_config({"x": 1, "resume_ignore_keys": []}, "None", ["a"])
    assert a == b


def test_the_pipeline_run_uses_resume_config():
    """Wiring: Pipeline.run builds its resume key from resume_config and not from an inline dict of the raw params."""
    import inspect
    import pipeline as _p
    src = inspect.getsource(_p.Pipeline.run)
    assert "resume_config(p," in src
    assert '"params": p' not in src
