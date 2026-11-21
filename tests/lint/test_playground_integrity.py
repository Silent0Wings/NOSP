"""
Playground integrity self-test (plan_playground_integrity_check.md Stage 3;
PLAYGROUND_RULES.md rule 10).

    python tests/lint/test_playground_integrity.py <repo_root>

1. Seeded fixture flows under tests/lint/fixtures/integrity/ (N1-N3, N4-N7, G1):
   each bad one must be reported BROKEN by the right check with the right reason,
   and the good one must be OK on every check. Their verdict.json files are
   generated here into a scratch output tree with today's code hashes.
2. G2: idea 01 (known real) passes the code checks (C1-C4) on the real tree.
3. I1: on the real tree, no idea 02-07 shows a trusted PASS/FAIL; ideas 13-17
   have a safe launcher; idea 11 decides through a GateSpec that matches its gate.
4. I2: a toy pipeline resumes unchanged stages and re-runs every stage after a
   code edit (the stale-resume fix).
5. P1: the static set over every idea finishes in < 1.5 s per idea (owner, 2026-11-21; was < 30 s for the whole run).
Exit 0 = all pass, 1 = any failure.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# `--perf` (perf-budget-tests-serial): run only the P1 wall-clock budget and
# assert it; the default run prints P1 as informational, never fails on it.
# Under pytest, sys.argv is pytest's own command line, so only a script run reads it.
_ARGV = sys.argv[1:] if __name__ == "__main__" else []
PERF_MODE = "--perf" in _ARGV
_POSITIONAL = [a for a in _ARGV if not a.startswith("--")]
REPO = Path(_POSITIONAL[0]).resolve() if _POSITIONAL else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import integrity  # noqa: E402
from pipeline import code_hashes  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "integrity"
FAILURES: list[str] = []


def expect(cond: bool, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILURES.append(what)


def results(idea: Path, static: bool = False) -> dict:
    return {r.check: r for r in integrity.check_idea(idea, static_only=static)}


# known old records: ran before the shared code changed; owner decision 2026-11-18,
# owner_decisions item 139; not re-run. Only the one check and one reason below are
# allowed for these folders; any other failure, or this one for another idea, still fails.
KNOWN_OLD_RECORDS = (
    "02_view_depth_shift",
    "03_camera_frame_split_family",
    "04_free_oriented_split_family",
    "05_pca_split_family",
    "06_multi_level_mixed_family_labels",
    "07_asymmetric_split_depth",
)
KNOWN_OLD_CHECK = "verdict-is-legitimate"
KNOWN_OLD_REASON = "shared_sha256 differs from today's code"


def is_known_old(idea_name: str, r) -> bool:
    return (idea_name in KNOWN_OLD_RECORDS and r.check == KNOWN_OLD_CHECK
            and r.status == "BROKEN" and r.reason.startswith(KNOWN_OLD_REASON))


def still_blocking(idea_name: str, found: list) -> list:
    """The BROKEN results left after the known-old allowance is applied."""
    return [r for r in found if r.status == "BROKEN" and not is_known_old(idea_name, r)]


def write_verdict(out_root: Path, idea: Path, *, mode: str = "full", stage_sha: str | None = None) -> None:
    now = code_hashes(idea)
    combined = hashlib.sha256((now["flow_sha256"] + now["shared_sha256"]).encode()).hexdigest()
    spec = integrity.describe_gate(idea)["gate_spec"]
    target = out_root / idea.name / "full"
    target.mkdir(parents=True, exist_ok=True)
    (target / "verdict.json").write_text(json.dumps({
        "idea": idea.name, "verdict": "PASS", "exit_code": 0, "gate": "fixture",
        "passed": 6, "total": 6, "key_metrics": {}, "mode": mode,
        "finished_utc": "2026-10-10T00:00:00+00:00",
        "provenance": {
            **now, "git_commit": None, "git_dirty": None, "binaries": [],
            "stages": [{"name": "eval", "status": "ran" if stage_sha is None else "resumed",
                        "code_sha256": stage_sha or combined, "finished_utc": None},
                       {"name": "summary", "status": "ran", "code_sha256": combined,
                        "finished_utc": None}],
            "gate_spec": spec, "units": {"views": 1000, "seeds": 3}, "predictions": []},
    }), encoding="utf-8")


def fixtures(scratch: Path) -> None:
    print("fixtures:")
    integrity.OUTPUT = scratch
    write_verdict(scratch, FIX / "good")
    write_verdict(scratch, FIX / "quick_as_full", mode="quick")
    write_verdict(scratch, FIX / "stale_resume", stage_sha="0" * 64)

    table = {
        # fixture: {check: (status, reason substring)}
        "good": {c: ("OK", "") for c in integrity.CHECKS},
        "noise_cost": {"no-fake-data": ("BROKEN", "oracle-plus-noise")},
        "block_errorlevel": {"launcher": ("BROKEN", "inside a ( ) block"),
                             "exit-code-propagates": ("BROKEN", "run_all.bat returned 0")},
        "any_vs_every": {"verdict-matches-gate": ("BROKEN", "declared gate says 'every'")},
        "quick_as_full": {"verdict-is-legitimate": ("BROKEN", "records mode 'quick'")},
        "stale_resume": {"verdict-is-legitimate": ("BROKEN", "resumed from older code")},
        "decorative": {"no-fake-data": ("BROKEN", "decorative-training")},
        "direct_decide": {"verdict-matches-gate": ("BROKEN", "direct ctx.decide")},
    }
    for name, wants in table.items():
        got = results(FIX / name)
        for check, (status, needle) in wants.items():
            r = got[check]
            expect(r.status == status and needle in r.reason,
                   f"{name}: {check} -> {status}{' (' + needle + ')' if needle else ''}"
                   f"  [got {r.status}: {r.reason}]")
    integrity.OUTPUT = integrity.fc.OUTPUT


def real_tree() -> None:
    print("real tree:")
    pg = REPO / "playground"
    idea = lambda prefix: next(pg.glob(f"{prefix}_*"))  # noqa: E731
    r01 = results(idea("01"))
    for c in ("launcher", "exit-code-propagates", "verdict-matches-gate"):
        expect(r01[c].status == "OK", f"G2: idea 01 {c} OK  [got {r01[c].text()}]")
    # no-fake-data also scans the tools/ modules a flow imports (2026-10-28): idea 01
    # imports dataset_preprocessor.py, whose one rule-9 hit is grandfathered in
    # tests/lint/rule9_imported_baseline.txt, which reads REVIEW (never BROKEN).
    expect(r01["no-fake-data"].status in ("OK", "REVIEW"),
           f"G2: idea 01 no-fake-data OK or REVIEW (grandfathered import)  [got {r01['no-fake-data'].text()}]")
    # Ideas 02-06 were rebuilt on measured data (2026-10-15/16): a full verdict that
    # exists must be a TRUSTED one (the integrity check finds nothing broken); a
    # missing one (fresh checkout, no run yet) is fine. (Before the rebuild this row
    # pinned the opposite: that no fake verdict could look trusted.)
    for n in ("02", "03", "04", "05", "06", "07"):
        d = idea(n)
        vf = integrity.OUTPUT / d.name / "full" / "verdict.json"
        v = json.loads(vf.read_text(encoding="utf-8"))["verdict"] if vf.is_file() else None
        blocking = still_blocking(d.name, integrity.check_idea(d))
        summary = integrity.summarize(blocking)
        decided = v in ("PASS", "FAIL")
        expect(not decided or not summary.startswith("BROKEN"),
               f"I1: idea {n}: a full PASS/FAIL on disk is trusted  [full={v}, {summary}]")
    for n in ("13", "14", "15", "16", "17"):
        r = results(idea(n), static=True)["launcher"]
        expect(r.status == "OK", f"I1: idea {n} launcher OK  [got {r.text()}]")
    r11 = results(idea("11"), static=True)["verdict-matches-gate"]
    expect(r11.status == "OK", f"I1: idea 11 decides through a matching GateSpec  [got {r11.text()}]")


def allowance_narrow() -> None:
    """The known-old allowance covers only the stale shared hash of 02-07 (never another idea,
    check or reason). Built from fake results, so it does not depend on the real tree."""
    print("I1 allowance narrowness:")
    stale = integrity.CheckResult(KNOWN_OLD_CHECK, "BROKEN", KNOWN_OLD_REASON + ": the verdict came from older code")
    other_reason = integrity.CheckResult(KNOWN_OLD_CHECK, "BROKEN", "flow_sha256 differs from today's code")
    other_check = integrity.CheckResult("launcher", "BROKEN", KNOWN_OLD_REASON)
    review = integrity.CheckResult(KNOWN_OLD_CHECK, "REVIEW", KNOWN_OLD_REASON)
    expect(still_blocking("02_view_depth_shift", [stale]) == [], "I1: 02 with the stale shared hash is allowed")
    expect(still_blocking("08_not_listed", [stale]) == [stale],
           "I1: an idea not in the list with the same stale hash still fails")
    expect(still_blocking("02_view_depth_shift", [other_reason]) == [other_reason],
           "I1: 02 with another failure reason still fails")
    expect(still_blocking("02_view_depth_shift", [other_check]) == [other_check],
           "I1: 02 with the same reason on another check still fails")
    expect(still_blocking("02_view_depth_shift", [review]) == [],
           "I1: REVIEW is never a failure (unchanged)")
    expect(len(KNOWN_OLD_RECORDS) == 6 and KNOWN_OLD_RECORDS[0] == "02_view_depth_shift",
           "I1: the known-old list holds exactly ideas 02-07")


TOY_FLOW = '''import sys
sys.path.insert(0, {shared!r})
from pathlib import Path
from gate_spec import RUN_UNIT, Criterion, GateSpec
from pipeline import Params, Pipeline, Stage
IDEA = Path(__file__).resolve().parents[1]
SPEC = GateSpec(quantifier="every", unit=RUN_UNIT, criteria=(Criterion("x", ">=", 1),),
                quantifier_phrase="toy gate", min_units=1)
def a(ctx):
    return {{"x": 1}}
def b(ctx):
    return ctx.decide_gate(SPEC.evaluate([{{"unit": "run", "x": ctx.out["x"]}}]))
PIPE = Pipeline(IDEA, gate="toy gate", gate_spec=SPEC, params=Params(full={{}}),
                stages=[Stage("a", a), Stage("b", b)])
if __name__ == "__main__":
    PIPE.main()
'''


def toy_resume(tmp: Path) -> None:
    print("I2 stale-resume:")
    toy = tmp / "zz_integrity_selftest_toy"
    (toy / "scripts").mkdir(parents=True)
    flow = toy / "scripts" / "run_flow.py"
    flow.write_text(TOY_FLOW.format(shared=str(REPO / "playground" / "_shared")), encoding="utf-8")
    out = integrity.fc.OUTPUT / toy.name
    shutil.rmtree(out, ignore_errors=True)

    def run() -> list:
        proc = subprocess.run([sys.executable, str(flow), "--quick"], capture_output=True, text=True)
        v = json.loads((out / "quick" / "verdict.json").read_text(encoding="utf-8"))
        return [proc.returncode] + [s["status"] for s in v["provenance"]["stages"]]

    try:
        expect(run() == [0, "ran", "ran"], "I2: first run executes every stage (exit 0)")
        expect(run() == [0, "resumed", "resumed"], "I2: unchanged code resumes every stage")
        flow.write_text(flow.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
        expect(run() == [0, "ran", "ran"], "I2: a code edit re-runs every stage")
    finally:
        shutil.rmtree(out, ignore_errors=True)


def perf() -> None:
    print("P1:")
    t0 = time.time()
    for d in integrity.ideas():
        integrity.check_idea(d, static_only=True)
    secs = time.time() - t0
    # Budget per idea (owner, 2026-11-21, decisions item 238): the old whole-run bound of 30 s was set for
    # 17 ideas; the checker starts one describe-gate process per idea and re-reads the shared modules per idea,
    # so the run grows with the idea count (171 ideas: about 180 s, measured). The bound now scales with the
    # count and still catches a real slowdown of one check: 1.5 s per idea (today about 1.05 s per idea).
    n = len(integrity.ideas())
    budget = 1.5 * n
    what = f"P1: static checks over {n} ideas in {secs:.1f} s ({secs / max(n, 1):.2f} s per idea; < 1.5 s per idea = {budget:.0f} s)"
    if PERF_MODE:
        expect(secs < budget, what)
    else:
        # Under `ctest -j8` this measured 33.0 s once in 10 sweeps (2026-10-15):
        # a wall-clock bound in the correctness suite. Asserted only under --perf.
        print(f"  info {what} [informational; asserted only under --perf]")


def main() -> int:
    if PERF_MODE:
        perf()
        print(f"\n{'FAILED: ' + str(len(FAILURES)) if FAILURES else 'P1 perf budget passed'}")
        return 1 if FAILURES else 0
    with tempfile.TemporaryDirectory() as tmp:
        fixtures(Path(tmp) / "out")
        toy_resume(Path(tmp))
    real_tree()
    allowance_narrow()
    perf()
    print(f"\n{'FAILED: ' + str(len(FAILURES)) if FAILURES else 'all integrity self-tests passed'}")
    return 1 if FAILURES else 0


def test_integrity_selftests() -> None:
    """pytest entry: the same run as the script with no arguments (P1 informational)."""
    assert main() == 0


if __name__ == "__main__":
    raise SystemExit(main())
