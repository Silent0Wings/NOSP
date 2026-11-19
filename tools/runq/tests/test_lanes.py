"""lanes.py with a fake system: queue parsing, the skip rules on hashes, lane ordering. No subprocess, no GPU."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import lanes
import timed_lock as TL


# ------------------------------------------------------------------------------------------------ fixtures

def make_idea(repo: Path, name: str, cpp: bool = False, tool_bytes: bytes = b"tool", pin: str = "auto") -> Path:
    d = repo / "playground" / name
    (d / "scripts").mkdir(parents=True)
    (d / "scripts" / "run_flow.py").write_text("print('flow')\n", encoding="utf-8")
    (d / "tests").mkdir()
    (d / "tests" / "test_x.py").write_text("def test_x():\n    pass\n", encoding="utf-8")
    (d / "configs").mkdir()
    (d / "run_all.bat").write_text("@echo off\n", encoding="utf-8")
    cfg = {"x": 1}
    if cpp:
        (d / "cpp").mkdir()
        (d / "cpp" / "build_tool.bat").write_text("@echo off\n", encoding="utf-8")
        (d / "cpp" / "main.cpp").write_text("int main(){}\n", encoding="utf-8")
        tool = repo / "build-variants" / name / "tool.exe"
        tool.parent.mkdir(parents=True)
        tool.write_bytes(tool_bytes)
        cfg["tool"] = f"build-variants/{name}/tool.exe"
        cfg["tool_sha256"] = hashlib.sha256(tool_bytes).hexdigest() if pin == "auto" else pin
    (d / "configs" / "c.json").write_text(json.dumps(cfg), encoding="utf-8")
    return d


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "playground" / "_shared").mkdir(parents=True)
    (r / "playground" / "_shared" / "pipeline.py").write_text("# shared\n", encoding="utf-8")
    return r


@pytest.fixture(autouse=True)
def no_pin_tool(monkeypatch):
    monkeypatch.setattr(lanes, "pin_problems", lambda cfg_path, pin_tool=None: [])


@pytest.fixture(autouse=True)
def no_cpu_train_env(monkeypatch):
    monkeypatch.delenv(lanes.ALLOW_CPU_TRAIN_ENV, raising=False)


def config(repo: Path, tmp_path: Path, **kw) -> lanes.Config:
    base = dict(repo=repo, state=tmp_path / "state" / "hashes.json", log=tmp_path / "state" / "lanes.log",
                timed_lock=tmp_path / "lock" / "TIMED_RUN.lock",
                poll_s=60.0, cooldown_max_s=3000.0, heartbeat_s=1e9, stall_s=1e9, python=Path("py.exe"),
                audit_pause=False, audit_pending=tmp_path / "state" / "AUDIT_PENDING.json",
                run_limits=False)   # the run-limit tests below switch it on; the older tests have no estimates
    base.update(kw)
    return lanes.Config(**base)


class FakeSystem(lanes.System):
    """A clock that moves only when a box runs or the scheduler sleeps; temperatures from a function of time."""

    def __init__(self, temp=lambda t: 40.0, durations=None, exits=None, quiet=True):
        self.t = 1_700_000_000.0
        self.t0 = self.t
        self.temp = temp
        self.durations = durations or {}
        self.exits = exits or {}
        self.quiet_ok = quiet
        self.ran = []          # (lane, idea, box, start, end, env)
        self.captured = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += max(0.0, s)

    def gpu_temp(self):
        return self.temp(self.t - self.t0)

    def quiet_wait(self, log):
        self.t += 120
        return self.quiet_ok

    def on_ac(self):
        return True

    def run(self, box, env, out_path, cfg, log):
        start = self.t
        self.t += self.durations.get(box.kind, 100.0)
        self.ran.append((box.lane, box.idea, box.name, start, self.t, env))
        return self.exits.get((box.idea, box.name), 0)

    def capture(self, cmd, cfg):
        self.captured.append(cmd)
        return 0, "draft"


def windows(lz: lanes.Lanes):
    starts = [e for e in lz.events if e["kind"] == "window_start"]
    ends = [e for e in lz.events if e["kind"] == "window_end"]
    return [(s["t"], e["t"], s["idea"]) for s, e in zip(starts, ends)]


# ------------------------------------------------------------------------------------------------ queue

def test_parse_queue_flags_and_comments():
    q = lanes.parse_queue("""
# the queue
136_a                      # plain
playground\\137_b --no-quick --untimed=source,tool,tree
138_c --quick-only --no-build --no-tests
139_d --untimed labels,train --force-quick
""")
    assert [i.idea for i in q] == ["136_a", "137_b", "138_c", "139_d"]
    assert (q[0].quick, q[0].full, q[0].untimed) == (True, True, [])
    assert (q[1].quick, q[1].untimed) == (False, ["source", "tool", "tree"])
    assert (q[2].quick, q[2].full, q[2].build, q[2].tests) == (True, False, False, False)
    assert q[3].untimed == ["labels", "train"] and q[3].force_quick
    assert q[1].line == 4


@pytest.mark.parametrize("text,msg", [
    ("136_a --bogus", "unknown flag"),
    ("136_a\n136_a", "queued twice"),
    ("136_a --untimed=source,draw", "look timed"),
    ("136_a --untimed", "needs a stage list"),
    ("--no-quick", "idea folder comes first"),
])
def test_parse_queue_errors(text, msg):
    with pytest.raises(ValueError, match=msg):
        lanes.parse_queue(text)


# ------------------------------------------------------------------------------------------------ skip rules

def test_build_skip_rule(repo):
    d = make_idea(repo, "1_pinned", cpp=True)
    assert lanes.build_skip_reason(d, repo) == "tool sha256 equals the pinned tool_sha256"
    d2 = make_idea(repo, "2_stale", cpp=True, pin="0" * 64)
    assert lanes.build_skip_reason(d2, repo) is None
    d3 = make_idea(repo, "3_empty", cpp=True, pin="")
    assert lanes.build_skip_reason(d3, repo) is None
    (repo / "build-variants" / "1_pinned" / "tool.exe").unlink()
    assert lanes.build_skip_reason(d, repo) is None
    d4 = make_idea(repo, "4_nocpp")
    assert lanes.build_skip_reason(d4, repo) == "no cpp/build_tool.bat"


def test_tests_hash_rule(repo, tmp_path):
    d = make_idea(repo, "5_t")
    lz = lanes.Lanes(lanes.parse_queue("5_t"), config(repo, tmp_path), FakeSystem())
    box = next(b for b in lz.lane_b["5_t"] if b.kind == "tests")
    assert lz.skip_reason(box) is None
    lz.state.put("tests", "5_t", lanes.tests_hash(d))
    assert "equals the last passing pass" in lz.skip_reason(box)
    (d / "configs" / "c.json").write_text('{"x": 2}', encoding="utf-8")
    assert lz.skip_reason(box) is None
    lz.state.put("tests", "5_t", lanes.tests_hash(d))
    (d / "tests" / "__pycache__").mkdir()
    (d / "tests" / "__pycache__" / "x.pyc").write_bytes(b"junk")      # caches do not count
    assert lz.skip_reason(box) is not None


def test_quick_hash_rule_and_tool_binary(repo, tmp_path):
    d = make_idea(repo, "6_q", cpp=True)
    lz = lanes.Lanes(lanes.parse_queue("6_q"), config(repo, tmp_path), FakeSystem())
    quick = lz.lane_a["6_q"][0]
    assert quick.kind == "quick" and lz.skip_reason(quick) is None
    lz.state.put("quick", "6_q", lanes.code_hash(d, repo))
    assert lz.skip_reason(quick) == "code hash equals the last quick run's"
    (repo / "build-variants" / "6_q" / "tool.exe").write_bytes(b"rebuilt")
    assert lz.skip_reason(quick) is None
    lz.state.put("quick", "6_q", lanes.code_hash(d, repo))
    (repo / "playground" / "_shared" / "pipeline.py").write_text("# changed\n", encoding="utf-8")
    assert lz.skip_reason(quick) is None
    lz.item("6_q").force_quick = True
    lz.state.put("quick", "6_q", lanes.code_hash(d, repo))
    assert lz.skip_reason(quick) is None


def test_state_file_survives_reload(tmp_path):
    s = lanes.State(tmp_path / "s" / "h.json")
    s.put("tests", "a", "abc")
    assert lanes.State(tmp_path / "s" / "h.json").get("tests", "a") == "abc"


# ------------------------------------------------------------------------------------------------ scheduling

def test_lane_b_never_overlaps_a_window_and_uses_the_cooldown(repo, tmp_path):
    for n in ("10_a", "11_b", "12_c"):
        make_idea(repo, n, cpp=(n == "11_b"), pin="")
    q = lanes.parse_queue("10_a\n11_b --untimed=source,tool\n12_c --no-quick")
    # hot for the first 2000 s of each lane-A gap, never cool below 47 C before that
    fake = FakeSystem(temp=lambda t: 60.0 if t < 6000 else 40.0, durations={"full": 1500, "quick": 300})
    lz = lanes.Lanes(q, config(repo, tmp_path), fake)
    assert lz.run() == 0
    wins = windows(lz)
    assert [w[2] for w in wins] == ["10_a", "10_a", "11_b", "11_b", "12_c"]
    lane_b = [r for r in fake.ran if r[0] == "B"]
    for _, idea, name, s, e, _ in lane_b:
        for ws, we, _ in wins:
            assert e <= ws or s >= we, f"lane B {idea} {name} overlaps a window"
    # every idea's lane B ended before its first window
    for ws, _, idea in wins:
        assert all(e <= ws for _, i, _, _, e, _ in lane_b if i == idea)
    # the later ideas' lane B ran during 10_a's first cooldown (before 10_a's first window)
    first_win = wins[0][0]
    assert {i for _, i, _, _, e, _ in lane_b if e <= first_win} == {"10_a", "11_b", "12_c"}


def test_env_of_the_children(repo, tmp_path, monkeypatch):
    make_idea(repo, "20_e")
    monkeypatch.setenv("NOSP_ORT_THREADS", "8")
    fake = FakeSystem(temp=lambda t: 50.0 if t < 1000 else 40.0)
    lz = lanes.Lanes(lanes.parse_queue("20_e --untimed=source"), config(repo, tmp_path), fake)
    lz.run()
    by = {(r[0], r[2]): r[5] for r in fake.ran}
    assert by[("B", "untimed:source")]["NOSP_ORT_THREADS"] == "3"
    for kind in ("quick", "full"):
        env = by[("A", kind)]
        assert "NOSP_ORT_THREADS" not in env
        assert env["NOSP_WAIT_COOLDOWN_S"].isdigit() and env["NOSP_WAIT_QUIET_S"] == "120"
    assert int(by[("A", "quick")]["NOSP_WAIT_COOLDOWN_S"]) > 0
    a_cmd = next(b for b in lz.lane_a["20_e"] if b.kind == "full").cmd
    assert a_cmd[-2:] == [str(repo / "playground" / "run_measured.bat"), "20_e"] and "git" not in " ".join(a_cmd)


def test_record_draft_after_each_full_verdict(repo, tmp_path):
    make_idea(repo, "30_r")
    out = repo / "playground" / "_output" / "30_r" / "full"
    out.mkdir(parents=True)
    (out / "verdict.json").write_text("{}", encoding="utf-8")
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("30_r --no-quick"), config(repo, tmp_path), fake)
    lz.run()
    assert len(fake.captured) == 1 and fake.captured[0][-2:] == ["30_r", "--dry-run"]
    assert (tmp_path / "state" / "records" / "30_r.txt").read_text(encoding="utf-8") == "draft"
    rec = next(e for e in lz.events if e["kind"] == "record")
    assert rec["t"] >= windows(lz)[-1][1]


def test_quick_skipped_on_second_pass_and_tests_cached(repo, tmp_path):
    make_idea(repo, "40_s")
    cfg = config(repo, tmp_path)
    lanes.Lanes(lanes.parse_queue("40_s"), cfg, FakeSystem()).run()
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("40_s"), cfg, fake)
    lz.run()
    assert [(r[0], r[2]) for r in fake.ran] == [("A", "full")]
    skipped = {e["box"] for e in lz.events if e["kind"] == "skip"}
    assert {"tests", "quick"} <= skipped


def test_failed_tests_block_lane_a(repo, tmp_path):
    make_idea(repo, "50_f")
    make_idea(repo, "51_ok")
    fake = FakeSystem(exits={("50_f", "tests"): 1})
    lz = lanes.Lanes(lanes.parse_queue("50_f\n51_ok"), config(repo, tmp_path), fake)
    assert lz.run() == 1
    assert not [r for r in fake.ran if r[0] == "A" and r[1] == "50_f"]
    assert [r[2] for r in fake.ran if r[0] == "A" and r[1] == "51_ok"] == ["quick", "full"]
    assert lz.state.get("tests", "50_f") is None


def test_failed_quick_skips_full_and_untimed_failure_drops_later_stages(repo, tmp_path):
    make_idea(repo, "60_q")
    fake = FakeSystem(exits={("60_q", "quick"): 1, ("60_q", "untimed:source"): 1})
    lz = lanes.Lanes(lanes.parse_queue("60_q --untimed=source,tool"), config(repo, tmp_path), fake)
    lz.run()
    names = [r[2] for r in fake.ran]
    assert "untimed:tool" not in names and "full" not in names and "quick" in names
    assert lz.state.get("quick", "60_q") is None


def test_cooldown_ends_at_the_max_when_always_hot(repo, tmp_path):
    make_idea(repo, "70_h")
    fake = FakeSystem(temp=lambda t: 80.0)
    lz = lanes.Lanes(lanes.parse_queue("70_h --no-quick --no-tests"), config(repo, tmp_path, cooldown_max_s=600), fake)
    lz.run()
    cool = next(e for e in lz.events if e["kind"] == "cool_end")
    assert cool["seconds"] == pytest.approx(600)
    assert any("WAIT cooldown_s=600 (max time)" in ln for ln in lz.lines)


def test_cooldown_ends_early_when_cool(repo, tmp_path):
    make_idea(repo, "71_c")
    fake = FakeSystem(temp=lambda t: 50.0 if t < 130 else 46.0)
    lz = lanes.Lanes(lanes.parse_queue("71_c --no-quick --no-tests"), config(repo, tmp_path), fake)
    lz.run()
    cool = next(e for e in lz.events if e["kind"] == "cool_end")
    assert cool["seconds"] == pytest.approx(180)        # temperature read every 60 s: 0, 60, 120 hot, 180 cool


def test_plan_mode_runs_nothing(repo, tmp_path):
    make_idea(repo, "80_p", cpp=True, pin="")
    fake = FakeSystem()
    cfg = config(repo, tmp_path)
    lz = lanes.Lanes(lanes.parse_queue("80_p --untimed=source"), cfg, fake, plan=True)
    lz.run()
    assert fake.ran == [] and fake.captured == []
    text = "\n".join(lz.lines)
    for want in ("WOULD RUN B 80_p build", "WOULD RUN B 80_p tests", "WOULD RUN B 80_p untimed:source",
                 "WOULD WAIT cooldown", "WOULD WAIT quiet", "WOULD RUN (measured window) A 80_p quick",
                 "WOULD RUN (measured window) A 80_p full",
                 "WOULD RUN R 80_p record"):
        assert want in text
    assert not cfg.log.exists() and not cfg.state.exists()
    assert "WINDOW START" not in text


def test_log_has_start_end_and_waits(repo, tmp_path):
    make_idea(repo, "90_l")
    cfg = config(repo, tmp_path)
    lanes.Lanes(lanes.parse_queue("90_l --no-quick"), cfg, FakeSystem()).run()
    log = cfg.log.read_text(encoding="utf-8")
    for want in ("START B 90_l tests", "END B 90_l tests exit=0", "WAIT cooldown_s=", "WAIT quiet_s=120 (quiet)",
                 "WINDOW START 90_l full", "END A 90_l full exit=0 seconds=100", "WINDOW END 90_l full", "DONE"):
        assert want in log


# ------------------------------------------------------------------------------------------------ lane-B heat (2026-11-16)

def test_lane_b_runs_below_normal_priority():
    cfg = lanes.Config()
    b, a = lanes.Box("B", "x", "build"), lanes.Box("A", "x", "full")
    assert lanes.popen_flags(b, cfg, "nt") == lanes.BELOW_NORMAL_PRIORITY_CLASS == 0x4000
    assert lanes.popen_flags(a, cfg, "nt") == 0 and lanes.popen_flags(b, cfg, "posix") == 0
    assert lanes.popen_flags(b, lanes.Config(below_normal=False), "nt") == 0


def test_builds_are_capped_only_while_lane_a_cools(repo, tmp_path, monkeypatch):
    monkeypatch.delenv(lanes.BUILD_JOBS_ENV, raising=False)
    make_idea(repo, "100_a", cpp=True, pin="")
    make_idea(repo, "101_b", cpp=True, pin="")
    fake = FakeSystem(temp=lambda t: 60.0 if t < 2000 else 40.0)
    lz = lanes.Lanes(lanes.parse_queue("100_a --no-quick\n101_b --no-quick"), config(repo, tmp_path), fake)
    lz.run()
    env = {(r[1], r[2]): r[5] for r in fake.ran}
    # 100_a's build runs before any cooldown (lane A is not cooling yet): no cap; 101_b's during 100_a's cooldown
    assert lanes.BUILD_JOBS_ENV not in env[("100_a", "build")]
    assert env[("101_b", "build")][lanes.BUILD_JOBS_ENV] == "2"
    assert any("START B 101_b build" in ln and "CMAKE_BUILD_PARALLEL_LEVEL=2 (lane A cooling)" in ln
               for ln in lz.lines)
    lz2 = lanes.Lanes(lanes.parse_queue("100_a --no-quick\n101_b --no-quick"),
                      config(repo, tmp_path / "2", cooling_build_jobs=0), FakeSystem(temp=lambda t: 60.0 if t < 2000 else 40.0))
    lz2.run()
    assert all(lanes.BUILD_JOBS_ENV not in r[5] for r in lz2.sys.ran)


def test_heavy_lane_b_goes_first_right_after_a_lane_a_run(repo, tmp_path):
    make_idea(repo, "110_a")
    make_idea(repo, "111_b")
    make_idea(repo, "112_c")                       # light: pins, tests
    make_idea(repo, "113_d", cpp=True, pin="")     # heavy: build first
    # cool until 110_a's window has ended (t = 1720), then hot for a while
    fake = FakeSystem(temp=lambda t: 60.0 if 1720 <= t < 4000 else 40.0, durations={"full": 1500})
    q = lanes.parse_queue("110_a --no-quick\n111_b --no-quick\n112_c --no-quick\n113_d --no-quick")
    lz = lanes.Lanes(q, config(repo, tmp_path), fake)
    assert lz.run() == 0
    order = [(r[1], r[2]) for r in fake.ran if r[0] == "B"]
    assert order.index(("113_d", "build")) < order.index(("112_c", "tests"))
    start = next(e for e in lz.events if e["kind"] == "start" and e.get("idea") == "113_d" and e["box"] == "build")
    assert start["heavy_slot"] and start["build_jobs"] == "2"
    for _, idea, name, s, e, _ in [r for r in fake.ran if r[0] == "B"]:
        for ws, we, _ in windows(lz):
            assert e <= ws or s >= we, f"lane B {idea} {name} overlaps a window"


def test_prefer_heavy_keeps_each_ideas_own_order(repo, tmp_path):
    make_idea(repo, "120_a", cpp=True, pin="")
    lz = lanes.Lanes(lanes.parse_queue("120_a --untimed=source"), config(repo, tmp_path), FakeSystem())
    lz.lane_b["120_a"][0].done = True              # build done: next is pins (light), untimed comes after tests
    assert lz.pending_b(prefer_heavy=True).kind == "pins"


def test_temp_slope():
    flat = [(t, 49.0) for t in range(0, 301, 60)]
    assert lanes.temp_slope(flat, 300, 300) == pytest.approx(0.0)
    falling = [(t, 55.0 - t / 60 * 0.5) for t in range(0, 301, 60)]
    assert lanes.temp_slope(falling, 300, 300) == pytest.approx(-0.5)
    assert lanes.temp_slope(flat[:3], 120, 300) is None     # does not span the window yet


def test_stable_start_is_off_by_default(repo, tmp_path):
    make_idea(repo, "130_s")
    fake = FakeSystem(temp=lambda t: 49.0)
    lz = lanes.Lanes(lanes.parse_queue("130_s --no-quick --no-tests"), config(repo, tmp_path, cooldown_max_s=900), fake)
    lz.run()
    cool = next(e for e in lz.events if e["kind"] == "cool_end")
    assert cool["seconds"] == pytest.approx(900) and cool["ended_by"] == "max_time"
    assert not any("STABLE" in ln for ln in lz.lines)


def test_stable_start_ends_a_flat_cooldown_and_is_logged(repo, tmp_path):
    make_idea(repo, "131_s")
    fake = FakeSystem(temp=lambda t: 49.0)
    cfg = config(repo, tmp_path, cooldown_max_s=3000, stable_start=True)
    lz = lanes.Lanes(lanes.parse_queue("131_s --no-quick --no-tests"), cfg, fake)
    lz.run()
    cool = next(e for e in lz.events if e["kind"] == "cool_end")
    assert cool["ended_by"] == "stable" and cool["seconds"] == pytest.approx(300)
    log = cfg.log.read_text(encoding="utf-8")
    assert "stable-temperature start ON (opt-in)" in log and "STABLE START (opt-in --stable-start)" in log


def test_stable_start_waits_while_the_gpu_still_falls(repo, tmp_path):
    make_idea(repo, "132_s")
    fake = FakeSystem(temp=lambda t: 55.0 - t / 60 * 0.5)
    lz = lanes.Lanes(lanes.parse_queue("132_s --no-quick --no-tests"),
                     config(repo, tmp_path, cooldown_max_s=3000, stable_start=True), fake)
    lz.run()
    cool = next(e for e in lz.events if e["kind"] == "cool_end")
    assert cool["ended_by"] == "temp_limit" and cool["seconds"] == pytest.approx(1020)   # 55 - 17 * 0.5 < 47


def test_lane_b_log_says_below_normal(repo, tmp_path):
    make_idea(repo, "140_l")
    lz = lanes.Lanes(lanes.parse_queue("140_l --no-quick"), config(repo, tmp_path), FakeSystem())
    lz.run()
    line = next(ln for ln in lz.lines if "START B 140_l tests" in ln)
    assert ("below-normal priority" in line) == (__import__("os").name == "nt")


# ------------------------------------------------------------------------------------------------ audit pause

def _verdict(repo: Path, idea: str, verdict: str) -> None:
    run = repo / "playground" / "_output" / idea / "full"
    run.mkdir(parents=True, exist_ok=True)
    (run / "verdict.json").write_text(json.dumps({"verdict": verdict, "key_metrics": {}}), encoding="utf-8")
    (run / "state.json").write_text(json.dumps({"stages": {"draw": {"seconds": 5.0}}}), encoding="utf-8")


def test_fail_pauses_lane_a_until_the_pending_file_is_deleted(repo, tmp_path):
    for name in ("140_a", "141_b"):
        make_idea(repo, name)
    _verdict(repo, "140_a", "FAIL")
    _verdict(repo, "141_b", "PASS")
    pending = tmp_path / "state" / "AUDIT_PENDING.json"
    cfg = config(repo, tmp_path, audit_pending=pending, audit_beat_s=60.0, audit_pause=True)

    class Sys(FakeSystem):
        def sleep(self, s):
            super().sleep(s)
            self.slept = getattr(self, "slept", 0.0) + s
            if pending.exists() and self.slept >= 300:
                pending.unlink()                          # the main session finished the agent audit

    fs = Sys()
    lz = lanes.Lanes(lanes.parse_queue("140_a --no-quick\n141_b --no-quick"), cfg, system=fs)
    lz.run()
    log = cfg.log.read_text(encoding="utf-8")
    assert "AUDIT PAUSE 140_a full" in log and "AUDIT RESUME 140_a" in log
    assert "AUDIT PAUSE 141_b" not in log                  # a clean PASS does not pause
    start_141 = [r for r in fs.ran if r[1] == "141_b" and r[2] == "full"][0][3]
    end_140 = [r for r in fs.ran if r[1] == "140_a" and r[2] == "full"][0][4]
    assert start_141 - end_140 >= 300                      # lane A waited for the audit
    assert not pending.exists()
    assert (repo / "playground/_output/140_a/full/failure_audit.md").is_file()


def test_no_audit_pause_only_writes_the_report(repo, tmp_path):
    make_idea(repo, "140_a")
    _verdict(repo, "140_a", "FAIL")
    pending = tmp_path / "state" / "AUDIT_PENDING.json"
    cfg = config(repo, tmp_path, audit_pending=pending, audit_pause=False)
    lanes.Lanes(lanes.parse_queue("140_a --no-quick"), cfg, system=FakeSystem()).run()
    log = cfg.log.read_text(encoding="utf-8")
    assert "AUDIT 140_a full: FAIL" in log and "AUDIT PAUSE" not in log and not pending.exists()



def test_a_timed_window_waits_while_on_battery(repo, tmp_path):
    make_idea(repo, "140_a")
    cfg = config(repo, tmp_path)

    class Sys(FakeSystem):
        def on_ac(self):
            return self.t - self.t0 > 1800            # unplugged for the first 30 minutes

    fs = Sys()
    lanes.Lanes(lanes.parse_queue("140_a --no-quick"), cfg, system=fs).run()
    log = cfg.log.read_text(encoding="utf-8")
    assert "WAIT battery" in log and "AC back after" in log
    start = [r for r in fs.ran if r[2] == "full"][0][3]
    assert start - fs.t0 > 1800


# ------------------------------------------------------------------------------------------------ CPU network guard (2026-11-18)

CPU_TEXT = "import onnxruntime as ort\ns = ort.InferenceSession(p, providers=['CPUExecutionProvider'])\n"


def make_cpu_idea(repo: Path, name: str, exempt: list | None = None) -> Path:
    d = make_idea(repo, name)
    (d / "scripts" / "run_flow.py").write_text(CPU_TEXT, encoding="utf-8")
    if exempt is not None:
        (d / "configs" / "c.json").write_text(json.dumps({"x": 1, "cpu_network_work": exempt}), encoding="utf-8")
    return d


def test_cpu_idea_is_blocked_and_no_box_starts(repo, tmp_path):
    make_cpu_idea(repo, "160_cpu")
    make_idea(repo, "161_clean")
    cfg = config(repo, tmp_path)
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("160_cpu\n161_clean"), cfg, fake)
    assert lz.run() == 1
    assert not [r for r in fake.ran if r[1] == "160_cpu"]               # no pins, tests, quick or full
    assert [r[2] for r in fake.ran if r[0] == "A" and r[1] == "161_clean"] == ["quick", "full"]
    log = cfg.log.read_text(encoding="utf-8")
    assert "BLOCKED 160_cpu: CPU network work: scripts/run_flow.py: CPUExecutionProvider" in log
    assert "BLOCKED 160_cpu: CPU network work: scripts/run_flow.py: InferenceSession" in log
    assert "SUMMARY blocked 160_cpu" in log and "CPU guard 161_clean: no CPU network work" in log


def test_cpu_guard_lines_are_capped_at_ten(repo, tmp_path):
    d = make_idea(repo, "162_many")
    for i in range(12):                      # one hit per file (the scanner counts one per pattern and file)
        (d / "scripts" / f"step_{i:02d}.py").write_text("s = ort.InferenceSession(p)\n", encoding="utf-8")
    cfg = config(repo, tmp_path)
    lz = lanes.Lanes(lanes.parse_queue("162_many"), cfg, FakeSystem())
    lz.run()
    assert sum(ln.count("BLOCKED 162_many: CPU network work:") for ln in lz.lines) == 10
    assert any("... and 2 more CPU network hit(s) in 162_many" in ln for ln in lz.lines)


def test_exempted_cpu_work_runs_and_the_reason_is_logged(repo, tmp_path):
    make_cpu_idea(repo, "163_ex", exempt=[{"where": "scripts/run_flow.py", "why": "export check, 8 rows"}])
    cfg = config(repo, tmp_path)
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("163_ex"), cfg, fake)
    assert lz.run() == 0
    assert [r[2] for r in fake.ran if r[0] == "A" and r[1] == "163_ex"] == ["quick", "full"]
    log = cfg.log.read_text(encoding="utf-8")
    assert ("CPU EXEMPT 163_ex: scripts/run_flow.py: CPUExecutionProvider exempted: configs/c.json: "
            "export check, 8 rows") in log
    assert "BLOCKED 163_ex" not in log


def test_exemption_without_a_reason_does_not_exempt(repo, tmp_path):
    make_cpu_idea(repo, "164_noreason", exempt=[{"where": "scripts/run_flow.py", "why": " "}])
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("164_noreason"), config(repo, tmp_path), fake)
    assert lz.run() == 1 and not [r for r in fake.ran if r[1] == "164_noreason"]


def test_env_variable_refuses_to_start(repo, tmp_path, monkeypatch):
    make_idea(repo, "165_ok")
    fake = FakeSystem()
    cfg = config(repo, tmp_path)
    monkeypatch.setenv(lanes.ALLOW_CPU_TRAIN_ENV, "1")
    lz = lanes.Lanes(lanes.parse_queue("165_ok"), cfg, fake)
    assert lz.run() == 2
    assert fake.ran == []
    assert any("REFUSED" in ln and "NOSP_ALLOW_CPU_TRAIN" in ln for ln in lz.lines)
    assert "REFUSED" in cfg.log.read_text(encoding="utf-8")
    monkeypatch.setenv(lanes.ALLOW_CPU_TRAIN_ENV, "0")               # "0" does not count
    assert lanes.Lanes(lanes.parse_queue("165_ok"), config(repo, tmp_path / "2"), FakeSystem()).run() == 0


def test_env_refusal_values():
    assert lanes.env_refusal({}) is None
    assert lanes.env_refusal({lanes.ALLOW_CPU_TRAIN_ENV: ""}) is None
    assert lanes.env_refusal({lanes.ALLOW_CPU_TRAIN_ENV: "0"}) is None
    assert "REFUSED" in lanes.env_refusal({lanes.ALLOW_CPU_TRAIN_ENV: "yes"})


def test_override_flag_lets_one_named_idea_through(repo, tmp_path):
    make_cpu_idea(repo, "166_ov")
    make_cpu_idea(repo, "167_other")
    cfg = config(repo, tmp_path, allow_cpu_network=("166_ov",))
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("166_ov\n167_other --no-quick"), cfg, fake)
    assert lz.run() == 1
    assert [r[2] for r in fake.ran if r[0] == "A" and r[1] == "166_ov"] == ["quick", "full"]
    assert not [r for r in fake.ran if r[1] == "167_other"]
    log = cfg.log.read_text(encoding="utf-8")
    assert "OWNER OVERRIDE 166_ov: CPU network work let through by --allow-cpu-network: scripts/run_flow.py: " in log
    assert "BLOCKED 167_other: CPU network work" in log


def test_allow_cpu_network_flag_is_repeatable(tmp_path, monkeypatch):
    q = tmp_path / "q.txt"
    q.write_text("168_a\n", encoding="utf-8")
    seen = {}

    class Stub:
        def __init__(self, items, cfg, system=None, plan=False):
            seen["cfg"] = cfg

        def run(self):
            return 0

    monkeypatch.setattr(lanes, "Lanes", Stub)
    assert lanes.main([str(q), "--allow-cpu-network", "168_a", "--allow-cpu-network", "169_b"]) == 0
    assert seen["cfg"].allow_cpu_network == ("168_a", "169_b")
    assert lanes.main([str(q)]) == 0 and seen["cfg"].allow_cpu_network == ()


def test_missing_scanner_blocks_every_idea_and_no_override_reaches_it(repo, tmp_path):
    make_idea(repo, "170_m")
    make_idea(repo, "171_m")
    cfg = config(repo, tmp_path, cpu_scanner=tmp_path / "missing_scanner.py", allow_cpu_network=("170_m",))
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("170_m\n171_m"), cfg, fake)
    assert lz.run() == 1
    assert fake.ran == []
    log = cfg.log.read_text(encoding="utf-8")
    assert "BLOCKED 170_m: CPU network scanner unusable" in log and "BLOCKED 171_m: CPU network scanner unusable" in log
    assert "nothing runs without it" in log


def test_plan_mode_reports_the_blocks_and_runs_nothing(repo, tmp_path):
    make_cpu_idea(repo, "172_p")
    make_idea(repo, "173_c")
    cfg = config(repo, tmp_path)
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("172_p\n173_c --no-quick --no-tests --no-build"), cfg, fake, plan=True)
    lz.run()
    text = "\n".join(lz.lines)
    assert fake.ran == [] and fake.captured == []
    assert "WOULD BLOCK 172_p: CPU network work: scripts/run_flow.py: CPUExecutionProvider" in text
    assert "WOULD RUN (measured window) A 172_p" not in text and "WOULD RUN B 172_p" not in text
    assert "WOULD RUN (measured window) A 173_c full" in text
    assert not cfg.log.exists()


# ------------------------------------------------------------------------------------------------ owner guards (2026-11-18)

class HwSystem(FakeSystem):
    """A fake that writes each measured run's hardware record (status by run mode) where run_measured.py writes it."""

    def __init__(self, status=None, **kw):
        super().__init__(**kw)
        self.status = status or {}
        self.lock_seen = []

    def run(self, box, env, out_path, cfg, log):
        if box.lane == "A":
            self.lock_seen.append((box.kind, cfg.timed_lock.exists()))
        rc = super().run(box, env, out_path, cfg, log)
        if box.lane == "A" and box.kind in self.status:
            started = dt.datetime.fromtimestamp(self.ran[-1][3], tz=dt.timezone.utc).isoformat()
            d = cfg.repo / "playground" / "_output" / box.idea / box.kind
            d.mkdir(parents=True, exist_ok=True)
            (d / "hardware_run.json").write_text(json.dumps({"status": self.status[box.kind], "started_utc": started}),
                                                encoding="utf-8")
        return rc


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def read_log(tmp_path) -> str:
    return (tmp_path / "state" / "lanes.log").read_text(encoding="utf-8")


def test_hardware_record_kinds(tmp_path):
    d = tmp_path / "run"
    assert lanes.hardware_record(d) == ("MISSING", "no hardware_run.json")
    d.mkdir()
    (d / "hardware_run.json").write_text(json.dumps({"status": "INVALID: measured under foreign load",
                                                     "started_utc": "2026-11-18T10:00:00+00:00"}), encoding="utf-8")
    assert lanes.hardware_record(d) == ("INVALID", "INVALID: measured under foreign load")
    (d / "hardware_run.json").write_text(json.dumps({"status": "VALID", "started_utc": "2026-11-18T10:00:00+00:00"}),
                                         encoding="utf-8")
    assert lanes.hardware_record(d)[0] == "VALID"
    (d / "hardware_run.json").write_text(json.dumps({"status": "PREFLIGHT FAIL (P4), ran anyway"}), encoding="utf-8")
    assert lanes.hardware_record(d)[0] == "OTHER"
    (d / "hardware_run.json").write_text("{broken", encoding="utf-8")
    assert lanes.hardware_record(d)[0] == "MISSING"


def test_hardware_record_from_an_earlier_run_is_missing(tmp_path):
    d = tmp_path / "run"
    d.mkdir()
    old = dt.datetime.fromtimestamp(1_700_000_000 - 3600, tz=dt.timezone.utc).isoformat()
    (d / "hardware_run.json").write_text(json.dumps({"status": "VALID", "started_utc": old}), encoding="utf-8")
    kind, why = lanes.hardware_record(d, since=1_700_000_000.0)
    assert kind == "MISSING" and "earlier run" in why
    assert lanes.hardware_record(d, since=1_700_000_000 - 3600 - 30)[0] == "VALID"   # within the slack


def test_invalid_full_run_is_flagged_logged_and_not_rerun(repo, tmp_path):
    make_idea(repo, "40_v")
    fake = HwSystem(status={"quick": "VALID", "full": "INVALID: measured under foreign load"})
    cfg = config(repo, tmp_path)
    lanes.Lanes(lanes.parse_queue("40_v"), cfg, fake).run()
    log = read_log(tmp_path)
    assert "HARDWARE VALID 40_v quick" in log
    assert "HARDWARE INVALID 40_v full: INVALID: measured under foreign load" in log
    assert "NOT CLEAN 40_v full: its hardware record is INVALID, so it does not graduate" in log
    assert "SUMMARY hardware INVALID 40_v full: INVALID: measured under foreign load" in log
    flag = tmp_path / "state" / "flags" / "40_v__full.HARDWARE_INVALID"
    assert flag.read_text(encoding="utf-8").strip() == "INVALID: measured under foreign load"
    assert len([r for r in fake.ran if r[0] == "A"]) == 2       # nothing re-run


def test_invalid_quick_run_is_flagged_without_the_graduation_note(repo, tmp_path):
    make_idea(repo, "41_q")
    fake = HwSystem(status={"quick": "INVALID: load", "full": "VALID"})
    cfg = config(repo, tmp_path)
    lanes.Lanes(lanes.parse_queue("41_q"), cfg, fake).run()
    log = read_log(tmp_path)
    assert "HARDWARE INVALID 41_q quick: INVALID: load" in log and "does not graduate" not in log
    assert (tmp_path / "state" / "flags" / "41_q__quick.HARDWARE_INVALID").is_file()


def test_later_valid_record_clears_the_flag(repo, tmp_path):
    cfg = config(repo, tmp_path)
    flag = tmp_path / "state" / "flags" / "42_r__full.HARDWARE_INVALID"
    flag.parent.mkdir(parents=True)
    flag.write_text("old\n", encoding="utf-8")
    lz = lanes.Lanes(lanes.parse_queue("42_r --quick-only"), cfg, FakeSystem())
    lz.hardware_check("42_r", "full", 0.0)     # no full record: MISSING, the flag stays
    assert flag.is_file()
    rec = repo / "playground" / "_output" / "42_r" / "full"
    rec.mkdir(parents=True)
    (rec / "hardware_run.json").write_text(
        json.dumps({"status": "VALID", "started_utc": "2026-11-18T10:00:00+00:00"}), encoding="utf-8")
    lz.hardware_check("42_r", "full", 0.0)
    assert not flag.exists()


def test_lock_exists_only_during_the_measured_window(repo, tmp_path):
    make_idea(repo, "43_l")
    fake = HwSystem(status={"quick": "VALID", "full": "VALID"})
    cfg = config(repo, tmp_path)
    lanes.Lanes(lanes.parse_queue("43_l"), cfg, fake).run()
    assert fake.lock_seen == [("quick", True), ("full", True)]
    assert not cfg.timed_lock.exists()


def test_lock_released_when_the_window_errors(repo, tmp_path):
    make_idea(repo, "44_e")
    class Boom(FakeSystem):
        def run(self, box, env, out_path, cfg, log):
            if box.lane == "A":
                assert cfg.timed_lock.exists()
                raise RuntimeError("the measured command broke")
            return super().run(box, env, out_path, cfg, log)

    cfg = config(repo, tmp_path)
    with pytest.raises(RuntimeError):
        lanes.Lanes(lanes.parse_queue("44_e --quick-only"), cfg, Boom()).run()
    assert not cfg.timed_lock.exists()


def test_stale_lock_is_replaced_and_logged(repo, tmp_path):
    make_idea(repo, "45_s")
    cfg = config(repo, tmp_path)
    cfg.timed_lock.parent.mkdir(parents=True)
    cfg.timed_lock.write_text(json.dumps({"idea": "old", "mode": "full", "pid": dead_pid()}), encoding="utf-8")
    fake = HwSystem(status={"quick": "VALID"})
    lanes.Lanes(lanes.parse_queue("45_s --quick-only"), cfg, fake).run()
    log = read_log(tmp_path)
    assert "TIMED LOCK stale lock ignored" in log and "old full" in log
    assert fake.lock_seen == [("quick", True)] and not cfg.timed_lock.exists()


def test_live_lock_of_another_run_is_waited_for(repo, tmp_path):
    make_idea(repo, "46_w")
    cfg = config(repo, tmp_path)
    cfg.timed_lock.parent.mkdir(parents=True)
    cfg.timed_lock.write_text(json.dumps({"idea": "other", "mode": "full", "pid": os.getpid()}), encoding="utf-8")

    class Releasing(HwSystem):
        def sleep(self, s):
            super().sleep(s)
            if self.t > self.t0 + 60 and cfg.timed_lock.exists():
                cfg.timed_lock.unlink()     # the other run ends

    fake = Releasing(status={"quick": "VALID"})
    lanes.Lanes(lanes.parse_queue("46_w --quick-only"), cfg, fake).run()
    assert "WAIT timed lock held" in read_log(tmp_path) and fake.lock_seen == [("quick", True)]


def test_graduate_check_after_a_full_pass_is_logged_not_applied(repo, tmp_path):
    make_idea(repo, "47_g")
    cfg = config(repo, tmp_path)
    run = repo / "playground" / "_output" / "47_g" / "full"
    run.mkdir(parents=True)
    (run / "verdict.json").write_text(json.dumps({"verdict": "PASS", "mode": "full", "passed": 1, "total": 1}),
                                      encoding="utf-8")
    fake = HwSystem(status={"full": "VALID"})
    lanes.Lanes(lanes.parse_queue("47_g --no-quick"), cfg, fake).run()
    assert "GRADUATE CHECK 47_g: clean (not applied)" in read_log(tmp_path)
    grad = [c for c in fake.captured if lanes.GRADUATE_TOOL.name in " ".join(c)]
    assert len(grad) == 1 and "--apply" not in grad[0]


def test_auto_graduate_applies_the_check(repo, tmp_path):
    make_idea(repo, "48_g")
    cfg = config(repo, tmp_path, auto_graduate=True)
    run = repo / "playground" / "_output" / "48_g" / "full"
    run.mkdir(parents=True)
    (run / "verdict.json").write_text(json.dumps({"verdict": "PASS", "mode": "full"}), encoding="utf-8")
    fake = HwSystem(status={"full": "VALID"})
    lanes.Lanes(lanes.parse_queue("48_g --no-quick"), cfg, fake).run()
    grad = [c for c in fake.captured if lanes.GRADUATE_TOOL.name in " ".join(c)]
    assert grad and grad[0][-1] == "--apply"
    assert "GRADUATE CHECK 48_g: clean (graduated by --auto-graduate)" in read_log(tmp_path)


def test_not_clean_reasons_are_logged(repo, tmp_path):
    make_idea(repo, "49_n")
    class Refusing(HwSystem):
        def capture(self, cmd, cfg):
            if lanes.GRADUATE_TOOL.name in " ".join(cmd):
                self.captured.append(cmd)
                return 4, "PASS verdict: PASS 1/1\nFAIL arms: cannot tell\nNOT CLEAN: park for the owner\n"
            return super().capture(cmd, cfg)

    cfg = config(repo, tmp_path)
    run = repo / "playground" / "_output" / "49_n" / "full"
    run.mkdir(parents=True)
    (run / "verdict.json").write_text(json.dumps({"verdict": "PASS", "mode": "full"}), encoding="utf-8")
    lanes.Lanes(lanes.parse_queue("49_n --no-quick"), cfg, Refusing(status={"full": "VALID"})).run()
    assert "GRADUATE CHECK 49_n: not clean: arms: cannot tell" in read_log(tmp_path)


def test_plan_mode_takes_no_lock_and_writes_no_flag(repo, tmp_path):
    make_idea(repo, "50_p")
    cfg = config(repo, tmp_path)
    lz = lanes.Lanes(lanes.parse_queue("50_p"), cfg, HwSystem(status={"full": "INVALID: x"}), plan=True)
    assert lz.run() == 0
    assert not cfg.timed_lock.exists() and not (tmp_path / "state" / "flags").exists()


# ------------------------------------------------------------------------------------------------ run limits (2026-11-19)

# copies of the real estimate.json shapes (trimmed to the keys the reader looks at)
REAL_ESTIMATE_SHAPES = {
    # 149: no minutes at all
    "149": ({"mode": "quick", "formula": {"meshes": 9, "arms": 15}, "note": "the full run scales from quick_rates.json"},
            None),
    # 155: seconds of the planned full run, timing plus pool
    "155": ({"mode": "quick", "estimate": {"full_planned_pool_seconds": 7.50189,
                                          "full_planned_timing_seconds": 8378.981130240001,
                                          "planned": True, "scaled_from_quick": False}},
            (8378.981130240001 + 7.50189) / 60),
    # 157: a minutes key at the top level
    "157": ({"mode": "quick", "full_run_minutes_estimate": 0.4, "max_full_run_minutes": 180.0}, 0.4),
    # 159: hours at estimate.hours_known
    "159": ({"estimate": {"mode": "quick", "hours_known": 0.05205062240391111, "limit_hours": 3.0}},
            0.05205062240391111 * 60),
    # 162: planned, no full minutes: refused
    "162": ({"estimated": False, "planned": True, "total_s": 29.292930048000002}, None),
    # 163: one seed projection (seeds_used lists one seed)
    "163": ({"mode": "quick", "projection_from_this_quick_run": {"full_minutes_three_seeds": 231.9,
                                                                 "full_minutes_one_seed": 115.9,
                                                                 "seeds_used": [1337]}}, 115.9),
    # 165: top-level full_minutes_estimate
    "165": ({"from": "the completed quick run", "full_minutes_estimate": 33.242695852500006,
             "limit_minutes": 180.0}, 33.242695852500006),
}


@pytest.mark.parametrize("name", sorted(REAL_ESTIMATE_SHAPES))
def test_estimate_reader_on_real_shapes(name):
    data, want = REAL_ESTIMATE_SHAPES[name]
    got = lanes.estimate_minutes_from(data)
    if want is None:
        assert got is None
    else:
        assert got[0] == pytest.approx(want, rel=1e-6)


@pytest.mark.parametrize("data", [
    {"full_minutes_estimate": 0}, {"full_minutes_estimate": -4}, {"full_minutes_estimate": "33"},
    {"full_minutes_estimate": True}, {"full_minutes_estimate": float("nan")}, {"estimate": {"hours_known": None}},
    {"timing": {"minutes": "x"}}, [1, 2], None,
])
def test_estimate_reader_refuses_bad_values(data):
    assert lanes.estimate_minutes_from(data) is None


def test_estimate_reader_pool_seconds_are_optional():
    got = lanes.estimate_minutes_from({"estimate": {"full_planned_timing_seconds": 600.0}})
    assert got == (pytest.approx(10.0), "estimate.full_planned_timing_seconds")


def test_newest_quick_estimate_file_decides(repo, tmp_path):
    q = repo / "playground" / "_output" / "91_n" / "quick"
    old, new = q / "01_estimate" / "estimate.json", q / "02_estimate" / "estimate.json"
    for p, data in ((old, {"full_minutes_estimate": 10.0}), (new, {"mode": "quick"})):
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps(data), encoding="utf-8")
    os.utime(old, (1_000_000_000, 1_000_000_000))
    os.utime(new, (2_000_000_000, 2_000_000_000))
    assert lanes.newest_estimate_file(q) == new
    assert lanes.file_figure(q, repo) is None    # the newest file has no key: no figure, not the older file's value


def test_file_figure_tags_quick_run_sizes_only(repo, tmp_path):
    q = repo / "playground" / "_output" / "92_t" / "quick" / "04_estimate"
    q.mkdir(parents=True)
    f = q / "estimate.json"
    f.write_text(json.dumps({"mode": "quick", "estimate": {"hours_known": 0.05}}), encoding="utf-8")
    minutes, rel, key, tag = lanes.file_figure(q.parent, repo)
    assert minutes == pytest.approx(3.0) and key == "estimate.hours_known" and tag is True
    assert rel == "playground/_output/92_t/quick/04_estimate/estimate.json"
    f.write_text(json.dumps({"mode": "quick", "full_run_minutes_estimate": 4.0}), encoding="utf-8")
    assert lanes.file_figure(q.parent, repo)[3] is False     # a key that says full is not tagged
    f.write_text(json.dumps({"mode": "full", "timing": {"minutes": 9.0}}), encoding="utf-8")
    assert lanes.file_figure(q.parent, repo)[3] is False     # not a quick file
    f.write_text(json.dumps({"estimate": {"mode": "quick", "hours_known": 0.05}}), encoding="utf-8")
    assert lanes.file_figure(q.parent, repo)[3] is True      # mode nested under estimate, as in idea 159


def test_estimate_mismatch_is_more_than_a_factor_of_two():
    assert lanes.estimate_mismatch(175.0, 3.1)
    assert lanes.estimate_mismatch(3.1, 175.0)
    assert not lanes.estimate_mismatch(175.0, 100.0)
    assert not lanes.estimate_mismatch(10.0, 20.0)           # exactly 2 is not more than 2


def test_queue_estimate_flag_and_its_errors():
    it = lanes.parse_queue("80_e --estimate-min 42 --no-quick")[0]
    assert it.estimate_min == 42.0 and not it.quick
    assert lanes.parse_queue("80_e --estimate-min=7.5")[0].estimate_min == 7.5
    assert lanes.parse_queue("80_e")[0].estimate_min is None
    for bad in ("80_e --estimate-min", "80_e --estimate-min abc", "80_e --estimate-min 0",
                "80_e --estimate-min -3", "80_e --estimate-min nan", "80_e --estimate-min inf"):
        with pytest.raises(ValueError):
            lanes.parse_queue(bad)


def test_refusal_reasons():
    assert lanes.refusal_reason(None, 180.0) == "no estimate in the queue file (write --estimate-min N)"
    assert lanes.refusal_reason(200.0, 180.0) == "estimate 200.0 min is over the limit 180 min"
    assert lanes.refusal_reason(180.0, 180.0) is None         # equal to the limit may start
    assert lanes.refusal_reason(3.1, 180.0) is None


def test_overrun_decision_at_one_and_a_half_times_the_estimate():
    limit = lanes.overrun_limit_s(10.0, 1.5)
    assert limit == pytest.approx(900.0)
    assert not lanes.overrun_due(899.9, limit)
    assert lanes.overrun_due(900.0, limit)                    # at 150 % it stops
    assert not lanes.overrun_due(10_000.0, None)              # no limit (run limits off or refused): never stops


def test_full_run_without_an_estimate_is_refused(repo, tmp_path):
    make_idea(repo, "90_r")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("90_r --no-quick"), cfg, fake)
    assert lz.run() == 1
    log = read_log(tmp_path)
    assert "REFUSE 90_r full: no estimate in the queue file (write --estimate-min N)" in log
    assert not [r for r in fake.ran if r[0] == "A"]           # no measured window at all
    assert "WINDOW START" not in log and "WAIT cooldown" not in log   # refused before any cooldown
    assert "SUMMARY blocked 90_r: full run refused: no estimate in the queue file" in log


def test_a_file_figure_alone_never_allows_a_full_run(repo, tmp_path):
    make_idea(repo, "90_r")
    est = repo / "playground" / "_output" / "90_r" / "quick" / "05_estimate" / "estimate.json"
    est.parent.mkdir(parents=True)
    est.write_text(json.dumps({"mode": "quick", "full_minutes_estimate": 33.2}), encoding="utf-8")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    assert lanes.Lanes(lanes.parse_queue("90_r --no-quick"), cfg, fake).run() == 1
    log = read_log(tmp_path)
    assert "ESTIMATE FILE 90_r: 33.2 min from playground/_output/90_r/quick/05_estimate/estimate.json key " \
           "full_minutes_estimate" in log
    assert "REFUSE 90_r full: no estimate in the queue file (write --estimate-min N)" in log
    assert not [r for r in fake.ran if r[0] == "A"]


def test_the_queue_flag_wins_and_drives_the_start_and_the_stop(repo, tmp_path):
    make_idea(repo, "90_r")
    est = repo / "playground" / "_output" / "90_r" / "quick" / "05_estimate" / "estimate.json"
    est.parent.mkdir(parents=True)
    est.write_text(json.dumps({"mode": "quick", "full_minutes_estimate": 100.0}), encoding="utf-8")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    assert lanes.Lanes(lanes.parse_queue("90_r --no-quick --estimate-min 175"), cfg, fake).run() == 0
    log = read_log(tmp_path)
    assert "ESTIMATE 90_r full: 175.0 min, from queue file --estimate-min" in log
    assert "START A 90_r full (estimate 175.0 min, limit 180 min, overrun stop at 262.5 min)" in log
    assert "WARN estimate mismatch" not in log                # 175 against 100 is within a factor of 2


def test_mismatch_between_flag_and_file_warns_and_refuses_nothing(repo, tmp_path):
    make_idea(repo, "90_r")
    est = repo / "playground" / "_output" / "90_r" / "quick" / "04_estimate" / "estimate.json"
    est.parent.mkdir(parents=True)
    est.write_text(json.dumps({"mode": "quick", "estimate": {"hours_known": 0.05205062240391111}}), encoding="utf-8")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    assert lanes.Lanes(lanes.parse_queue("90_r --no-quick --estimate-min 175"), cfg, fake).run() == 0
    log = read_log(tmp_path)
    assert "ESTIMATE FILE 90_r: 3.1 min from playground/_output/90_r/quick/04_estimate/estimate.json key " \
           "estimate.hours_known (quick-run figure)" in log
    assert "WARN estimate mismatch 90_r full: queue file 175.0 min against the estimate file's 3.1 min" in log
    assert "END A 90_r full exit=0" in log


def test_quick_only_item_needs_no_estimate(repo, tmp_path):
    make_idea(repo, "90_q")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    assert lanes.Lanes(lanes.parse_queue("90_q --quick-only"), cfg, fake).run() == 0
    log = read_log(tmp_path)
    assert "REFUSE" not in log and "ESTIMATE" not in log
    assert [r for r in fake.ran if r[0] == "A" and r[2] == "quick"]
    assert not [r for r in fake.ran if r[0] == "A" and r[2] == "full"]


def test_estimate_over_the_limit_is_refused(repo, tmp_path):
    make_idea(repo, "90_r")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    assert lanes.Lanes(lanes.parse_queue("90_r --no-quick --estimate-min 200"), cfg, fake).run() == 1
    log = read_log(tmp_path)
    assert "ESTIMATE 90_r full: 200.0 min, from queue file --estimate-min" in log
    assert "REFUSE 90_r full: estimate 200.0 min is over the limit 180 min" in log
    assert not [r for r in fake.ran if r[0] == "A"]


def test_queue_flag_lets_the_full_run_start_and_is_logged(repo, tmp_path):
    make_idea(repo, "90_r")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    assert lanes.Lanes(lanes.parse_queue("90_r --no-quick --estimate-min 33.2"), cfg, fake).run() == 0
    log = read_log(tmp_path)
    assert "ESTIMATE 90_r full: 33.2 min, from queue file --estimate-min" in log
    assert "START A 90_r full (estimate 33.2 min, limit 180 min, overrun stop at 49.8 min)" in log
    assert "END A 90_r full exit=0 seconds=100" in log


def test_no_run_limits_starts_without_an_estimate_and_says_so(repo, tmp_path):
    make_idea(repo, "90_r")
    cfg = config(repo, tmp_path, run_limits=False)
    fake = FakeSystem()
    assert lanes.Lanes(lanes.parse_queue("90_r --no-quick"), cfg, fake).run() == 0
    log = read_log(tmp_path)
    assert "RUN LIMITS OFF (--no-run-limits)" in log
    assert "RUN LIMITS OFF 90_r full: starting without the check (no estimate)" in log
    assert "START A 90_r full (no estimate; run limits OFF)" in log
    assert [r for r in fake.ran if r[0] == "A" and r[2] == "full"]


def test_plan_prints_the_estimate_and_the_refusal_and_runs_nothing(repo, tmp_path):
    make_idea(repo, "90_p")
    make_idea(repo, "90_q")
    est = repo / "playground" / "_output" / "90_p" / "quick" / "04_estimate" / "estimate.json"
    est.parent.mkdir(parents=True)
    est.write_text(json.dumps({"mode": "quick", "estimate": {"hours_known": 0.05205062240391111}}), encoding="utf-8")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem()
    lz = lanes.Lanes(lanes.parse_queue("90_p --no-quick --estimate-min 175\n90_q --no-quick"), cfg, fake, plan=True)
    assert lz.run() == 0
    text = "\n".join(lz.lines)
    assert "ESTIMATE 90_p full: 175.0 min, from queue file --estimate-min" in text
    assert "ESTIMATE FILE 90_p: 3.1 min from playground/_output/90_p/quick/04_estimate/estimate.json key " \
           "estimate.hours_known (quick-run figure)" in text
    assert "WOULD RUN (measured window) A 90_p full" in text
    assert "WOULD REFUSE 90_q full: no estimate in the queue file (write --estimate-min N)" in text
    assert fake.ran == [] and not cfg.log.exists()


def test_stopped_on_overrun_is_its_own_outcome_not_a_fail(repo, tmp_path):
    make_idea(repo, "90_r")
    cfg = config(repo, tmp_path, run_limits=True)
    fake = FakeSystem(exits={("90_r", "full"): lanes.OVERRUN_EXIT})
    lz = lanes.Lanes(lanes.parse_queue("90_r --no-quick --estimate-min 33.2"), cfg, fake)
    assert lz.run() == 1
    log = read_log(tmp_path)
    assert f"END A 90_r full exit={lanes.OVERRUN_EXIT} seconds=100 stopped-on-overrun" in log
    assert "STOPPED ON OVERRUN 90_r full" in log
    assert "RECORD 90_r" not in log and "GRADUATE CHECK 90_r" not in log and "AUDIT 90_r" not in log
    assert "SUMMARY stopped on overrun 90_r full (estimate 33.2 min)" in log
    assert "blocked 90_r" not in log
    assert [e for e in lz.events if e["kind"] == "end" and e.get("outcome") == "stopped-on-overrun"]


def test_the_running_process_tree_is_stopped_at_the_limit(tmp_path):
    """A real child that sleeps far longer than its limit is stopped by System.run (taskkill of its own tree)."""
    import time
    cfg = lanes.Config(repo=tmp_path, log=tmp_path / "lanes.log", box_tick_s=0.05, heartbeat_s=1e9, stall_s=1e9)
    box = lanes.Box("A", "90_s", "full", [sys.executable, "-c", "import time; time.sleep(120)"],
                    estimate_min=0.01, limit_s=0.5)
    lines = []
    t0 = time.time()
    rc = lanes.System().run(box, dict(os.environ), tmp_path / "out.txt", cfg, lines.append)
    assert rc == lanes.OVERRUN_EXIT
    assert time.time() - t0 < 60
    assert any(ln.startswith("OVERRUN 90_s full: ") and "against an estimate of 0.01 min: stopping" in ln for ln in lines)
