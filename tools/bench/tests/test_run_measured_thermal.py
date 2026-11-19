"""
Unit tests for the owner-decision-61 additions to tools/bench/run_measured.py: GPU readings and wall-clock boxes per
load sample, thermal pauses in the record (a paused sample never counts as foreign load; thermal slowdown marks the
run without making it INVALID), launcher waits, --pin-cores (fake Windows API) and --rerun-timed-only's choices.
The hardware probes are stubbed: no nvidia-smi, no PowerShell, no affinity change on this machine.
"""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import run_measured  # noqa: E402

preflight = run_measured.preflight
thermal = run_measured.thermal


# -- per-sample instrumentation ------------------------------------------------------------------------------------

class _TakeMonitor:
    def __init__(self, samples):
        self._queue = list(samples)
        self.samples, self.errors = [], []

    def _take(self, label):
        s = dict(self._queue.pop(0))
        s["label"] = label
        self.samples.append(s)


def test_instrument_adds_gpu_and_wallclock():
    m = _TakeMonitor([{"utc": "2026-11-16T10:00:00Z", "foreign_pct": 1.0}])
    ticks = iter([100.0, 102.5])
    run_measured.instrument_monitor(m, gpu_read=lambda: {"temp_c": 70, "thermal_slowdown": False},
                                    clock=lambda: next(ticks))
    m._take("during #1")
    s = m.samples[0]
    assert s["gpu"]["temp_c"] == 70 and s["sample_s"] == 2.5 and s["sample_start_utc"] < s["sample_end_utc"]


def test_instrument_survives_a_failed_gpu_reading():
    m = _TakeMonitor([{"utc": "x", "foreign_pct": 1.0}])

    def boom():
        raise RuntimeError("nvidia-smi hung")

    run_measured.instrument_monitor(m, gpu_read=boom)
    m._take("end")
    assert m.samples[0]["gpu"] is None and "GPU reading failed" in m.errors[0]


def test_instrument_leaves_a_stub_alone():
    class Stub:
        pass
    s = Stub()
    assert run_measured.instrument_monitor(s, gpu_read=lambda: 1) is s


def test_paused_samples_do_not_count_and_slowdown_is_listed():
    pauses = [{"start_utc": "2026-11-16T10:00:00+00:00", "end_utc": "2026-11-16T10:30:00+00:00"}]
    samples = [{"label": "during #1", "utc": "2026-11-16T09:50:00Z", "foreign_pct": 2.0,
                "gpu": {"thermal_slowdown": True}},
               {"label": "during #2", "utc": "2026-11-16T10:10:00Z", "foreign_pct": 40.0, "gpu": None},
               {"label": "end", "utc": "2026-11-16T10:40:00Z", "foreign_pct": 3.0}]
    counted, hot = run_measured.mark_samples(samples, pauses)
    assert [s["label"] for s in counted] == ["during #1", "end"]
    assert [s["label"] for s in hot] == ["during #1"]
    assert samples[1]["paused"] and preflight.check_during(counted, 8.0)[1] == "PASS"


def test_launcher_waits_and_thermal_env(tmp_path):
    assert run_measured.launcher_waits({}) == {}
    assert run_measured.launcher_waits({"NOSP_WAIT_COOLDOWN_S": "3000", "NOSP_WAIT_QUIET_S": "45.5"}) == \
        {"cooldown_s": 3000.0, "quiet_s": 45.5}
    args = types.SimpleNamespace(thermal_limit=78.0, thermal_resume=47.0, thermal_poll=60.0)
    env = run_measured.thermal_env(args, tmp_path / "t.jsonl", environ={"PATH": "x"})
    assert env["PATH"] == "x" and env[thermal.ENV_GUARD] == "1" and env[thermal.ENV_LIMIT] == "78"
    assert env[thermal.ENV_LOG] == str(tmp_path / "t.jsonl")


# -- the whole wrapper, stubbed probes, a real child that logs a pause ------------------------------------------------

class _FixedMonitor:
    """Returns pre-set samples; mimics the monitor contract without a thread."""
    samples_to_return = []

    def __init__(self, *_a):
        self.duration_s = 1.0
        self.errors = []

    def start(self):
        return self

    def stop(self):
        return [dict(s) for s in self.samples_to_return]


@pytest.fixture
def stub_probes(monkeypatch):
    monkeypatch.setattr(preflight, "load_machines", lambda: {})
    monkeypatch.setattr(preflight, "collect", lambda sampler=None: {})
    monkeypatch.setattr(preflight, "run_checks", lambda *a, **k: [])
    monkeypatch.setattr(preflight, "load_limit", lambda *a, **k: 8.0)
    monkeypatch.setattr(preflight, "markdown", lambda *a, **k: "")
    monkeypatch.setattr(preflight, "nvidia_state", lambda: None)
    monkeypatch.setattr(preflight, "LoadMonitor", _FixedMonitor)
    monkeypatch.setattr(preflight, "check_after_run", lambda *a: ("P6 thermal (after run)", "OK", "stub"))
    monkeypatch.setattr(thermal, "read_gpu", lambda *a, **k: pytest.fail("no GPU call in tests"))
    monkeypatch.setattr(run_measured, "load_nvml", lambda *a, **k: pytest.fail("no NVML call in tests"))
    monkeypatch.setenv("NOSP_WAIT_COOLDOWN_S", "120")
    monkeypatch.delenv("NOSP_WAIT_QUIET_S", raising=False)


CHILD = ("import json, os; p = os.environ['NOSP_THERMAL_LOG']; "
         "rec = {'id': 'a', 'where': 'draw: before m2', 'start_utc': '2026-11-16T10:00:00+00:00', "
         "'end_utc': '2026-11-16T10:20:00+00:00', 'seconds': 1200.0, 'temp_start_c': 79, 'temp_end_c': 46}; "
         "f = open(p, 'a'); f.write(json.dumps({'event': 'pause_start', **rec}) + '\\n'); "
         "f.write(json.dumps({'event': 'pause_end', **rec}) + '\\n'); f.close()")


def test_paused_heavy_sample_is_not_invalid(tmp_path, stub_probes):
    _FixedMonitor.samples_to_return = [
        {"label": "during #1", "utc": "2026-11-16T10:10:00Z", "foreign_pct": 50.0},   # inside the pause
        {"label": "end", "utc": "2026-11-16T10:30:00Z", "foreign_pct": 2.0,
         "gpu": {"temp_c": 80, "thermal_slowdown": True, "reasons": "0x20", "thermal_reasons": ["SW thermal slowdown"]}}]
    rc = run_measured.main(["--record-dir", str(tmp_path), "--no-gpu-samples", "--thermal-guard", "--",
                            sys.executable, "-c", CHILD])
    data = json.loads((tmp_path / "measured_run.json").read_text(encoding="utf-8"))
    md = (tmp_path / "measured_run.md").read_text(encoding="utf-8")
    assert rc == 0 and data["status"] == "VALID" and data["check_during"][1] == "PASS"
    assert data["thermal"]["paused_s"] == 1200.0 and data["thermal"]["samples_paused"] == ["during #1"]
    assert data["thermal_slowdown_samples"] == ["end"]
    assert set(data["wallclock"]) == {"preflight", "command", "record_write"}
    assert data["launcher_waits"] == {"cooldown_s": 120.0}
    assert "THERMAL SLOWDOWN seen" in md and "### Thermal pauses" in md and "(paused, not counted)" in md
    assert not (tmp_path / "measured_run.LOAD_INVALID").exists()


def test_heavy_sample_outside_a_pause_is_still_invalid(tmp_path, stub_probes):
    _FixedMonitor.samples_to_return = [{"label": "during #1", "utc": "2026-11-16T11:10:00Z", "foreign_pct": 50.0}]
    rc = run_measured.main(["--record-dir", str(tmp_path), "--thermal-guard", "--", sys.executable, "-c", CHILD])
    data = json.loads((tmp_path / "measured_run.json").read_text(encoding="utf-8"))
    assert rc == run_measured.EXIT_LOAD_INVALID and data["status"].startswith("INVALID")


def test_default_run_has_no_thermal_block_and_inherits_env(tmp_path, stub_probes):
    _FixedMonitor.samples_to_return = [{"label": "end", "utc": "2026-11-16T11:10:00Z", "foreign_pct": 1.0}]
    child = "import os, sys; sys.exit(0 if 'NOSP_THERMAL_GUARD' not in os.environ else 9)"
    rc = run_measured.main(["--record-dir", str(tmp_path), "--", sys.executable, "-c", child])
    data = json.loads((tmp_path / "measured_run.json").read_text(encoding="utf-8"))
    assert rc == 0 and "thermal" not in data and "thermal_slowdown_samples" not in data and "pin" not in data


def test_bad_thermal_limits_are_usage_errors(tmp_path, stub_probes):
    assert run_measured.main(["--record-dir", str(tmp_path), "--thermal-guard", "--thermal-resume", "80",
                              "--", sys.executable, "-c", "pass"]) == 3


# -- --pin-cores ---------------------------------------------------------------------------------------------------

def test_parse_cores():
    assert run_measured.parse_cores("2,3", 16) == 0b1100
    assert run_measured.parse_cores("0, 4-6", 16) == 0b1110001
    for bad in ("", "16", "-1", "5-3", "0-15"):
        with pytest.raises(ValueError):
            run_measured.parse_cores(bad, 16)


class FakeApi:
    def __init__(self, fail_assign=False):
        self.calls = []
        self.fail_assign = fail_assign

    def own_affinity(self):
        return 0xFFFF

    def set_own_affinity(self, mask):
        self.calls.append(("own", mask))

    def make_job(self, mask, prio):
        self.calls.append(("job", mask, prio))
        return "JOB"

    def assign(self, job, handle):
        if self.fail_assign:
            raise OSError("denied")
        self.calls.append(("assign", job, handle))

    def resume(self, handle):
        self.calls.append(("resume", handle))

    def close(self, handle):
        self.calls.append(("close", handle))


class FakeProc:
    def __init__(self, cmd, env=None, creationflags=0):
        self.cmd, self.flags, self._handle = cmd, creationflags, "H"
        self.killed = False

    def wait(self):
        return 0

    def kill(self):
        self.killed = True


def test_launch_pinned_order_and_record():
    api, made = FakeApi(), []

    def popen(cmd, **kw):
        made.append(FakeProc(cmd, **kw))
        return made[-1]

    rc, rec = run_measured.launch_pinned(["x"], 0b1100, popen=popen, api=api)
    assert rc == 0 and made[0].flags == run_measured.CREATE_SUSPENDED | run_measured.HIGH_PRIORITY_CLASS
    assert api.calls == [("own", 0xFFFF & ~0b1100), ("job", 0b1100, run_measured.HIGH_PRIORITY_CLASS),
                         ("assign", "JOB", "H"), ("resume", "H"), ("close", "JOB")]
    assert rec["child_affinity_mask"] == "0xc" and rec["wrapper_affinity_mask"] == hex(0xFFFF & ~0b1100)


def test_launch_pinned_kills_the_suspended_child_on_failure():
    api, made = FakeApi(fail_assign=True), []

    def popen(cmd, **kw):
        made.append(FakeProc(cmd, **kw))
        return made[-1]

    with pytest.raises(OSError):
        run_measured.launch_pinned(["x"], 0b1, popen=popen, api=api)
    assert made[0].killed and ("close", "JOB") in api.calls


# -- --rerun-timed-only --------------------------------------------------------------------------------------------

def test_rerun_allowed_only_for_invalid():
    assert run_measured.rerun_allowed({"status": "INVALID: measured under foreign load"})[0]
    assert not run_measured.rerun_allowed({"status": "VALID"})[0]
    assert not run_measured.rerun_allowed(None)[0]


def test_rerun_arguments():
    assert run_measured.rerun_arguments([], "draw") == ["--from", "draw"]
    assert run_measured.rerun_arguments(["--quick", "--from", "train", "--force", "--only=x"], "draw") == \
        ["--quick", "--from", "draw"]
    with pytest.raises(ValueError):
        run_measured.rerun_arguments([], None)


def test_describe_flow_reads_the_json(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "run_flow.py").write_text("", encoding="utf-8")
    out = json.dumps({"stages": ["a", "draw"], "timed_stages": ["draw"], "first_timed_stage": "draw"})
    run = lambda cmd, **kw: types.SimpleNamespace(returncode=0, stdout="noise\n" + out + "\n", stderr="")  # noqa: E731
    assert run_measured.describe_flow(tmp_path, run=run, python="py")["first_timed_stage"] == "draw"
    bad = lambda cmd, **kw: types.SimpleNamespace(returncode=1, stdout="", stderr="boom")  # noqa: E731
    with pytest.raises(RuntimeError):
        run_measured.describe_flow(tmp_path, run=bad, python="py")


def test_rerun_refuses_a_valid_record(tmp_path, stub_probes, monkeypatch):
    idea = tmp_path / "999_x"
    idea.mkdir()
    (idea / "run_all.bat").write_text("@echo off\n", encoding="utf-8")
    rec_dir = tmp_path / "out"
    rec_dir.mkdir()
    (rec_dir / "hardware_run.json").write_text(json.dumps({"status": "VALID"}), encoding="utf-8")
    monkeypatch.setattr(run_measured, "playground_target", lambda i, rest: (["cmd", *rest], rec_dir))
    monkeypatch.setattr(run_measured, "describe_flow", lambda *a, **k: pytest.fail("must not describe"))
    assert run_measured.main(["--rerun-timed-only", "--playground", str(idea)]) == 3


def test_rerun_runs_from_the_first_timed_stage(tmp_path, stub_probes, monkeypatch):
    idea = tmp_path / "999_x"
    idea.mkdir()
    rec_dir = tmp_path / "out"
    rec_dir.mkdir()
    (rec_dir / "hardware_run.json").write_text(json.dumps({"status": "INVALID: measured under foreign load",
                                                           "started_utc": "old"}), encoding="utf-8")
    seen = []

    def target(i, rest):
        seen.append(list(rest))
        return [sys.executable, "-c", "pass"], rec_dir

    monkeypatch.setattr(run_measured, "playground_target", target)
    monkeypatch.setattr(run_measured, "describe_flow", lambda *a, **k: {"first_timed_stage": "draw"})
    _FixedMonitor.samples_to_return = [{"label": "end", "utc": "2026-11-16T11:10:00Z", "foreign_pct": 1.0}]
    assert run_measured.main(["--rerun-timed-only", "--playground", str(idea), "--quick"]) == 0
    assert seen[-1] == ["--quick", "--from", "draw"]
    data = json.loads((rec_dir / "hardware_run.json").read_text(encoding="utf-8"))
    assert data["status"] == "VALID" and data["rerun_of"]["status"].startswith("INVALID")
    assert data["rerun_of"]["from_stage"] == "draw"


def test_launch_pinned_keeps_pinning_when_the_priority_limit_needs_a_privilege():
    class NoPrivApi(FakeApi):
        def make_job(self, mask, prio):
            self.calls.append(("job", mask, prio))
            if prio is not None:
                raise OSError("SetInformationJobObject failed: [WinError 1314] A required privilege is not held")
            return "JOB"

    api = NoPrivApi()
    rc, rec = run_measured.launch_pinned(["x"], 0x30, popen=lambda cmd, **kw: FakeProc(cmd, **kw), api=api)
    jobs = [c for c in api.calls if c[0] == "job"]
    assert jobs[-1] == ("job", 0x30, None)
    assert rec["child_affinity_mask"] == "0x30"
    assert "1314" in rec["child_priority"]
