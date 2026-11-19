"""
Unit tests for playground/_shared/thermal.py (owner decision 61: thermal pause / resume) and the pipeline's use of it.

Pure: a fake temperature source drives pause and resume (no nvidia-smi, no sleeping), a fake subprocess stands in for
nvidia-smi, and a tiny pipeline in a temporary folder shows a resumed stage skipping the meshes it finished.
"""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SHARED = REPO / "playground" / "_shared"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

import thermal  # noqa: E402


def _reading(temp, bits=0x0, sm=1800.0):
    return {"temp_c": temp, "reasons": f"{bits:#x}", "reason_bits": bits, "sm_mhz": sm,
            "thermal_slowdown": bool(bits & thermal.THERMAL_MASK), "thermal_reasons": [], "other_reasons": []}


class FakeGpu:
    """Hands out the given readings in order (the last one repeats); counts the calls."""

    def __init__(self, temps):
        self.temps = list(temps)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        t = self.temps[min(self.calls - 1, len(self.temps) - 1)]
        return t if (t is None or isinstance(t, dict)) else _reading(t)


class FakeClock:
    def __init__(self):
        self.t = 1_800_000_000.0
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def _guard(temps, tmp_path=None, **kw):
    clock = FakeClock()
    gpu = FakeGpu(temps)
    g = thermal.Guard(read=gpu, sleep=clock.sleep, now=clock.now, echo=None,
                      log_path=(tmp_path / "pauses.jsonl") if tmp_path else None, **kw)
    return g, gpu, clock


# -- parsing nvidia-smi ----------------------------------------------------------------------------------------------

def test_parse_query_units_and_bits():
    r = thermal.parse_query("81, 0x0000000000000020, 1450\n")
    assert r["temp_c"] == 81 and r["sm_mhz"] == 1450 and r["reason_bits"] == 0x20
    assert r["thermal_slowdown"] and r["thermal_reasons"] == ["SW thermal slowdown"]
    r = thermal.parse_query("70, 0x4, 1800 MHz")
    assert r["sm_mhz"] == 1800 and not r["thermal_slowdown"] and r["other_reasons"] == ["SW power cap"]
    assert thermal.parse_query("66, 0x40, [N/A]")["thermal_reasons"] == ["HW thermal slowdown"]
    assert thermal.parse_query("") is None and thermal.parse_query("garbage") is None


def test_read_gpu_falls_back_to_event_reasons_field():
    calls = []

    def run(cmd, **kw):
        calls.append(cmd[1])
        if "clocks_throttle_reasons" in cmd[1]:
            return types.SimpleNamespace(returncode=2, stdout="", stderr="not a valid field")
        return types.SimpleNamespace(returncode=0, stdout="55, 0x1, 210\n", stderr="")

    r = thermal.read_gpu(run=run, which=lambda _: "nvidia-smi.exe")
    assert r["temp_c"] == 55 and r["fields"] == ",".join(thermal.FALLBACK_FIELDS)
    assert len(calls) == 2 and "clocks.sm" in calls[0]
    assert thermal.read_gpu(run=run, which=lambda _: None) is None


# -- pause and resume ------------------------------------------------------------------------------------------------

def test_cool_gpu_never_pauses():
    g, gpu, clock = _guard([60, 77.9])
    assert g.check("a") is None and g.check("b") is None
    assert clock.slept == [] and g.pauses == [] and gpu.calls == 2


def test_hot_gpu_pauses_until_below_resume(tmp_path):
    g, gpu, clock = _guard([80, 75, 60, 48, 46.5, 30], tmp_path, poll_s=60)
    rec = g.check("before stage draw")
    assert rec is not None and rec["temp_start_c"] == 80 and rec["temp_end_c"] == 46.5
    assert clock.slept == [60, 60, 60, 60] and rec["seconds"] == 240 and not rec["timed_out"]
    assert g.paused_s == pytest.approx(240)
    # The next check reads 30 C: no pause.
    assert g.check("next") is None
    events = [json.loads(x)["event"] for x in (tmp_path / "pauses.jsonl").read_text().splitlines()]
    assert events == ["pause_start", "pause_end"]
    (log,) = thermal.read_log(tmp_path / "pauses.jsonl")
    assert log["end_utc"] and log["where"] == "before stage draw" and "event" not in log


def test_thermal_slowdown_below_the_limit_pauses_too():
    g, _, clock = _guard([_reading(70, 0x20), _reading(45, 0x0)])
    rec = g.check("x")
    assert rec is not None and rec["thermal_slowdown_start"] and len(clock.slept) == 1


def test_failed_reading_never_pauses_and_max_wait_ends_a_pause():
    g, _, clock = _guard([None])
    assert g.check("x") is None
    g, _, clock = _guard([90, None, 85], poll_s=60, max_wait_s=150)
    rec = g.check("y")
    assert rec["timed_out"] and len(clock.slept) == 3 and rec["temp_end_c"] == 85


def test_unfinished_pause_in_the_log(tmp_path):
    path = tmp_path / "log.jsonl"
    path.write_text(json.dumps({"event": "pause_start", "id": "1", "start_utc": "2026-11-16T10:00:00+00:00"}) + "\n"
                    + "not json\n", encoding="utf-8")
    (p,) = thermal.read_log(path)
    assert p["end_utc"] is None
    assert thermal.sample_paused("2026-11-16T12:00:00Z", [p])            # still paused: no end
    assert not thermal.sample_paused("2026-11-16T09:00:00Z", [p])


def test_sample_paused_window():
    p = [{"start_utc": "2026-11-16T10:00:00+00:00", "end_utc": "2026-11-16T10:10:00+00:00"}]
    assert thermal.sample_paused("2026-11-16T10:05:00Z", p)
    assert thermal.sample_paused("2026-11-16T10:10:03Z", p)               # its 2 s window began inside the pause
    assert not thermal.sample_paused("2026-11-16T10:11:00Z", p)
    assert not thermal.sample_paused("2026-11-16T09:59:50Z", p)
    assert not thermal.sample_paused(None, p)


def test_env_switch(tmp_path):
    assert thermal.from_env({}) is None
    g = thermal.from_env({thermal.ENV_GUARD: "1", thermal.ENV_LIMIT: "75", thermal.ENV_LOG: str(tmp_path / "l")})
    assert g.limit_c == 75 and g.resume_c == thermal.DEFAULT_RESUME_C and g.log_path == tmp_path / "l"
    with pytest.raises(ValueError):
        thermal.from_env({thermal.ENV_GUARD: "1", thermal.ENV_RESUME: "80"})


def test_between_is_a_no_op_when_off(monkeypatch):
    monkeypatch.delenv(thermal.ENV_GUARD, raising=False)
    thermal.reset()
    called = []
    monkeypatch.setattr(thermal, "read_gpu", lambda *a, **k: called.append(1))
    try:
        assert thermal.between("x") is None and called == []
    finally:
        thermal.reset()


# -- the done list ---------------------------------------------------------------------------------------------------

def test_done_list_fingerprint_and_stale_binaries(tmp_path):
    d = thermal.DoneList(tmp_path, "fp1")
    d.mark("m1", {"draw": "a.csv"}, [{"path": "tool.exe", "sha256": "1"}])
    d.mark("m2", {"draw": "b.csv"}, [{"path": "tool.exe", "sha256": "2"}])
    again = thermal.DoneList(tmp_path, "fp1")
    assert again.get("m1") == {"draw": "a.csv"} and again.binaries("m2")[0]["sha256"] == "2"
    assert thermal.DoneList(tmp_path, "other").get("m1") is None
    partly = thermal.DoneList(tmp_path, "fp1", stale=lambda bins: [b["path"] for b in bins if b["sha256"] == "1"])
    assert partly.get("m1") is None and partly.get("m2") is not None and partly.dropped == ["m1"]
    thermal.DoneList.clear(tmp_path)
    assert thermal.DoneList(tmp_path, "fp1").get("m2") is None


# -- the pipeline: pause before a stage, and a resumed stage skips done meshes ----------------------------------------

@pytest.fixture
def tiny_pipeline(tmp_path, monkeypatch):
    import flow_common as fc
    import pipeline as pl

    idea = tmp_path / "999_tiny"
    (idea / "scripts").mkdir(parents=True)
    (idea / "scripts" / "run_flow.py").write_text("X = 1\n", encoding="utf-8")
    out = tmp_path / "_output"
    monkeypatch.setattr(fc, "output_root", lambda i, mode: out / Path(i).name / mode)
    monkeypatch.setattr(pl, "_hardware", lambda: {"stub": True})
    monkeypatch.setattr(pl, "_git_state", lambda: {"git_commit": None, "git_dirty": None})
    verdicts = []
    monkeypatch.setattr(fc, "write_verdict", lambda *a, **k: verdicts.append((a, k)) or 0)
    return pl, fc, idea, out, verdicts


def _flow(pl, fc, idea, drawn_log, fail_after=None):
    def source(ctx):
        return {"order": ["m1", "m2", "m3"]}

    def draw(ctx):
        done = ctx.done_list()
        result = {}
        for m in ctx.out["order"]:
            prev = done.get(m)
            if prev is not None:
                result[m] = prev
                continue
            thermal.between(f"draw: before {m}")
            drawn_log.append(m)
            result[m] = {"rows": f"{m}.csv"}
            done.mark(m, result[m])
            if fail_after == m:
                raise fc.StepFailed("simulated crash after " + m)
        return {"drawn": result}

    def summary(ctx):
        return ctx.decide("PASS", passed=1, total=1, detail="ok")

    return pl.Pipeline(idea, gate="g", params=pl.Params(full={"k": 1}),
                       stages=[pl.Stage("source", source), pl.Stage("draw", draw), pl.Stage("summary", summary)])


def _args(**kw):
    import argparse
    base = dict(quick=False, dataset=None, from_stage=None, only=None, force=False, list=False, describe_gate=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_resumed_stage_skips_done_meshes_with_the_guard_on(tiny_pipeline):
    pl, fc, idea, out, verdicts = tiny_pipeline
    g, gpu, clock = _guard([80, 40] + [40] * 50)  # hot before the first stage: one pause
    thermal.set_guard(g)
    try:
        log = []
        assert _flow(pl, fc, idea, log, fail_after="m2").run(_args()) == 0  # ERROR verdict, stubbed writer
        assert log == ["m1", "m2"] and len(g.pauses) == 1 and g.pauses[0]["where"] == "before stage source"
        log2 = []
        _flow(pl, fc, idea, log2).run(_args())
        assert log2 == ["m3"]                      # m1 and m2 come from the done list
        state = json.loads((out / idea.name / "full" / "state.json").read_text(encoding="utf-8"))
        assert sorted(state["stages"]["draw"]["outputs"]["drawn"]) == ["m1", "m2", "m3"]
        assert "paused_s" in state["stages"]["draw"]
        # A deliberate re-run of the stage clears the list and draws everything again.
        log3 = []
        _flow(pl, fc, idea, log3).run(_args(from_stage="draw"))
        assert log3 == ["m1", "m2", "m3"]
    finally:
        thermal.reset()


def test_without_the_guard_an_interrupted_stage_redraws_everything(tiny_pipeline, monkeypatch):
    pl, fc, idea, out, _ = tiny_pipeline
    monkeypatch.delenv(thermal.ENV_GUARD, raising=False)
    thermal.set_guard(None)
    try:
        log = []
        _flow(pl, fc, idea, log, fail_after="m2").run(_args())
        log2 = []
        _flow(pl, fc, idea, log2).run(_args())
        assert log == ["m1", "m2"] and log2 == ["m1", "m2", "m3"]   # the old behaviour
        state = json.loads((out / idea.name / "full" / "state.json").read_text(encoding="utf-8"))
        assert "paused_s" not in state["stages"]["draw"]
    finally:
        thermal.reset()


# -- the timed-stage choice ------------------------------------------------------------------------------------------

def test_timed_stage_choice():
    import pipeline as pl
    names = ["source", "tool", "train", "masks", "draw", "score", "summary"]
    assert pl.timed_stages(names) == ["draw"] and pl.first_timed_stage(names) == "draw"
    assert pl.first_timed_stage(["a", "pick", "timing", "b"]) == "pick"
    assert pl.first_timed_stage(["source", "score"]) is None
    assert pl.timed_stages(names, ["score", "masks"]) == ["masks", "score"]   # flow order, the declared list wins
    with pytest.raises(ValueError):
        pl.timed_stages(names, ["nope"])
    for n in pl.DEFAULT_TIMED_NAMES:
        assert pl.first_timed_stage(["x", n]) == n


def test_describe_gate_lists_timed_stages():
    import pipeline as pl
    p = pl.Pipeline(Path("x"), gate="g", params=pl.Params(full={}),
                    stages=[pl.Stage("source", lambda c: {}), pl.Stage("live", lambda c: {})], timed_stages=None)
    d = p.describe_gate()
    assert d["timed_stages"] == ["live"] and d["first_timed_stage"] == "live"
    p2 = pl.Pipeline(Path("x"), gate="g", params=pl.Params(full={}),
                     stages=[pl.Stage("source", lambda c: {}), pl.Stage("live", lambda c: {})], timed_stages=["source"])
    assert p2.describe_gate()["first_timed_stage"] == "source"
