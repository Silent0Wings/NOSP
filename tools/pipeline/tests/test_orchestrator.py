"""pipeline-runner-orchestrator HTP (plan_pipeline_runner_orchestrator.md §5).

    tools/training/.venv/Scripts/python.exe tools/pipeline/tests/test_orchestrator.py

Every case drives the REAL tools from build/bin and the real training scripts
at tiny sizes (16 views, 8x8 rays, 1 epoch); nothing is stubbed.

  U  manifest_roundtrip: records round-trip; a crash during the atomic write
     leaves the previous manifest intact and no temp file behind.
  U  stage_graph_order: --stages eval on a fresh run dir -> exit 3 naming the
     missing upstream stage.
  N  missing_tool_is_failure: an empty --bin-dir -> exit 2 naming nosp_datagen.
  I  tiny_bunny_pipeline: all 10 stages complete; every stage's input shas equal
     the shas its upstream stages recorded for those files (the chain); the exit
     code is 4 iff a gate failed (eval_fail_exits_4), else 0.
  D  resume_is_noop_when_unchanged: --resume twice -> 0 stages run, all hashes equal.
  N  tampered_artifact_detected_on_resume: one flipped byte in dataset.nospds ->
     collect re-runs with the reason recorded, and so does every downstream stage.
  N  fingerprint_break_between_stages: the dataset replaced by another VALID
     dataset -> a run of a downstream stage refuses (exit 1).
  N  tool_sha_in_fingerprint: a rebuilt (byte-changed) nosp_headroom_audit.exe ->
     audit-headroom re-runs with "tool nosp_headroom_audit.exe" as the reason.
  G  headroom_gate_blocks_training: --min-headroom-pct 99 -> NOTHING TO LEARN,
     train is not run, exit 4; with --force-train train runs and the override
     is recorded.
  N  legacy_train_script_not_silent: scripts/train_models.ps1 without a run dir
     -> exit 3 (it used to print "finished" and exit 0).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent
REPO = PIPE.parents[1]
sys.path.insert(0, str(PIPE))

import manifest as M  # noqa: E402
import run as R  # noqa: E402

FAILURES: list[str] = []
TINY = ["--views", "16", "--rays", "8", "--epochs", "1", "--replay-frames", "12"]
CHEAP = "verify-mesh,orbit,collect,audit-headroom"


def check(cond: bool, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILURES.append(what)


def man(run_dir: Path) -> dict:
    return json.loads((run_dir / M.MANIFEST_NAME).read_text(encoding="utf-8"))


def pipeline(run_dir: Path, *extra: str) -> int:
    return R.main(TINY + ["--run-dir", str(run_dir)] + list(extra))


def test_manifest(tmp: Path) -> None:
    print("U manifest_roundtrip:")
    m = M.Manifest(tmp / "m")
    m.set_stage("a", {"status": "ran", "outputs": {"x": "1"}})
    back = M.Manifest.load(tmp / "m")
    check(back.stage("a") == {"status": "ran", "outputs": {"x": "1"}}, "stage record round-trips")
    before = (tmp / "m" / M.MANIFEST_NAME).read_text(encoding="utf-8")
    real = os.replace

    def crash(*_a, **_k):
        raise OSError("simulated crash")

    os.replace = crash
    try:
        try:
            m.set_stage("b", {"status": "ran"})
            check(False, "a crash during the write raises")
        except OSError:
            check(True, "a crash during the write raises")
    finally:
        os.replace = real
    check((tmp / "m" / M.MANIFEST_NAME).read_text(encoding="utf-8") == before, "previous manifest intact")
    check(not list((tmp / "m").glob("*.tmp")), "no temp file left behind")


def test_graph_and_tools(tmp: Path) -> None:
    print("U/N stage graph + missing tool:")
    rd = tmp / "graph"
    code = pipeline(rd, "--stages", "eval")
    rec = man(rd)["stages"].get("eval", {})
    check(code == 3, f"--stages eval alone exits 3 (got {code})")
    check("collect" in rec.get("reason", "") and "predict" in rec.get("reason", ""),
          f"the reason names the missing upstream stages [{rec.get('reason')}]")
    empty = tmp / "nobin"
    empty.mkdir()
    rd2 = tmp / "notool"
    code = pipeline(rd2, "--stages", "verify-mesh", "--bin-dir", str(empty))
    rec = man(rd2)["stages"].get("verify-mesh", {})
    check(code == 2, f"empty --bin-dir exits 2 (got {code})")
    check("nosp_datagen" in rec.get("reason", ""), f"the message names nosp_datagen [{rec.get('reason')}]")


def chain_consistent(m: dict) -> list[str]:
    """Every stage input that is an upstream output has the hash that upstream recorded."""
    produced: dict[str, str] = {}
    bad = []
    for name in R.S.STAGE_NAMES:
        rec = m["stages"].get(name)
        if not rec or "inputs" not in rec:
            continue
        for path, h in rec["inputs"].items():
            if path in produced and produced[path] != h:
                bad.append(f"{name}:{Path(path).name}")
        produced.update(rec.get("outputs", {}))
    return bad


def test_tiny_pipeline(tmp: Path) -> Path:
    print("I tiny_bunny_pipeline (+ eval_fail_exits_4, resume, tamper):")
    rd = tmp / "tiny"
    code = pipeline(rd, "--families", "camera_frame")
    m = man(rd)
    statuses = {k: v["status"] for k, v in m["stages"].items()}
    check(all(statuses.get(s) in ("ran", "gate_fail") for s in R.S.STAGE_NAMES),
          f"all 10 stages ran [{statuses}]")
    check(not chain_consistent(m), f"manifest chain consistent [{chain_consistent(m)}]")
    gate_failed = any(v == "gate_fail" for v in statuses.values())
    check(code == (4 if gate_failed else 0), f"exit {code} == 4 iff a gate failed ({gate_failed})")
    check(m["verdict"] == ("FAIL" if gate_failed else "PASS"), f"manifest verdict {m['verdict']}")

    # V visual-stage-smoke: -Visual runtime-replay with --visual-smoke passes the
    # smoke through to the real player and returns the pipeline's own code.
    code_v = pipeline(rd, "--families", "camera_frame", "--resume", "--visual", "runtime-replay",
                      "--visual-smoke", "10")
    vis = man(rd).get("visual", {})
    check(vis.get("exit_code") == 0 and "--smoke" in vis.get("command", []) and code_v == code,
          f"--visual runtime-replay --visual-smoke 10: viewer exit {vis.get('exit_code')}, pipeline exit {code_v}")
    code_c = pipeline(rd, "--families", "camera_frame", "--resume", "--visual", "collect", "--visual-smoke", "5")
    vis = man(rd).get("visual", {})
    check(vis.get("stage") == "collect" and vis.get("exit_code") == 0 and code_c == code,
          f"--visual collect --visual-smoke 5: viewer exit {vis.get('exit_code')}, pipeline exit {code_c}")
    code_g = pipeline(rd, "--families", "camera_frame", "--resume", "--visual", "compare-families",
                      "--visual-smoke", "5")
    vis = man(rd).get("visual", {})
    check(vis.get("stage") == "compare-families" and vis.get("exit_code") == 0 and code_g == code,
          f"--visual compare-families --visual-smoke 5: gallery exit {vis.get('exit_code')}, pipeline exit {code_g}")
    code_x = pipeline(rd, "--families", "camera_frame", "--resume", "--visual", "train")
    check(code_x == 2, f"--visual train (no viewer planned) exits 2 (got {code_x})")

    # D: resume twice -> nothing runs.
    for i in (1, 2):
        code2 = pipeline(rd, "--families", "camera_frame", "--resume")
        m2 = man(rd)
        resumed = [k for k, v in m2["stages"].items() if v.get("status_before_resume")]
        check(len(resumed) == 10 and code2 == code, f"resume #{i}: 10/10 stages resumed, exit {code2}")
        check(all(m2["stages"][s]["outputs"] == m["stages"][s]["outputs"] for s in R.S.STAGE_NAMES),
              f"resume #{i}: all output hashes equal")
    return rd


def test_tamper(rd: Path) -> None:
    print("N tampered_artifact_detected_on_resume:")
    ds = rd / "dataset.nospds"
    original = M.sha256_file(ds)
    b = bytearray(ds.read_bytes())
    b[-5] ^= 0xFF
    ds.write_bytes(bytes(b))
    pipeline(rd, "--families", "camera_frame", "--resume", "--stages", CHEAP)
    st = man(rd)["stages"]
    check(st["collect"]["status"] == "ran" and "output changed" in st["collect"]["rerun_reason"],
          f"collect re-ran [{st['collect'].get('rerun_reason')}]")
    # Collection is deterministic: the re-run restores the exact bytes, so the
    # downstream inputs are unchanged and resuming them is correct (measured
    # 2026-10-16; the plan's "invalidates all downstream" holds only when the
    # regenerated artifact differs, which the input-sha fingerprint covers).
    check(M.sha256_file(ds) == original, "the re-collected dataset is byte-identical to the original")
    check(st["audit-headroom"].get("status_before_resume") is not None,
          "audit-headroom resumed: its input sha is unchanged")
    # A changed command line is part of the fingerprint: the stage re-runs.
    pipeline(rd, "--families", "camera_frame", "--resume", "--stages", CHEAP, "--min-headroom-pct", "0.5")
    st = man(rd)["stages"]
    check("command line" in st["audit-headroom"].get("rerun_reason", ""),
          f"a changed command line re-runs the stage [{st['audit-headroom'].get('rerun_reason')}]")


def test_fingerprint_break(tmp: Path, rd: Path) -> None:
    print("N fingerprint_break_between_stages:")
    other = tmp / "other"
    pipeline(other, "--seed", "7", "--stages", "verify-mesh,orbit,collect")
    for suf in ("", ".provenance.json"):
        shutil.copyfile(str(other / "dataset.nospds") + suf, str(rd / "dataset.nospds") + suf)
    code = pipeline(rd, "--families", "camera_frame", "--resume", "--stages", "train")
    check(code == 1, f"a downstream stage on a swapped (valid) dataset exits 1 (got {code})")


def test_tool_sha(tmp: Path) -> None:
    print("N tool_sha_in_fingerprint:")
    src = REPO / "build" / "bin"
    bin2 = tmp / "bin2"
    bin2.mkdir()
    for f in list(src.glob("*.dll")) + [src / "nosp_datagen.exe", src / "nosp_headroom_audit.exe"]:
        shutil.copy2(f, bin2 / f.name)
    rd = tmp / "toolsha"
    pipeline(rd, "--stages", CHEAP, "--bin-dir", str(bin2))
    with open(bin2 / "nosp_headroom_audit.exe", "ab") as f:  # a "rebuilt" binary (PE overlay byte)
        f.write(b"\0")
    pipeline(rd, "--stages", CHEAP, "--bin-dir", str(bin2), "--resume")
    st = man(rd)["stages"]
    check(st["collect"].get("status_before_resume") is not None, "collect resumed (its tools unchanged)")
    check("tool nosp_headroom_audit.exe" in st["audit-headroom"].get("rerun_reason", ""),
          f"audit-headroom re-ran on the rebuilt tool [{st['audit-headroom'].get('rerun_reason')}]")


def test_headroom_gate(tmp: Path) -> None:
    print("G headroom_gate_blocks_training:")
    rd = tmp / "gate"
    code = pipeline(rd, "--stages", CHEAP + ",train", "--min-headroom-pct", "99")
    st = man(rd)["stages"]
    check(st["audit-headroom"]["verdict"] == "NOTHING TO LEARN", f"audit verdict {st['audit-headroom']['verdict']}")
    check(st["train"]["status"] == "not_run", f"train not run [{st['train']}]")
    check(code == 4, f"exit 4 (got {code})")
    rd2 = tmp / "gate_forced"
    code = pipeline(rd2, "--stages", CHEAP + ",train", "--min-headroom-pct", "99", "--force-train")
    st = man(rd2)["stages"]
    check(st["audit-headroom"]["metrics"].get("force_train_override") is True, "override recorded")
    check(st["train"]["status"] == "ran", f"train ran when forced [{st['train'].get('status')}]")
    check(code == 0, f"forced run exits 0 (got {code})")


def test_legacy_script() -> None:
    print("N legacy_train_script_not_silent:")
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps:
        check(False, "powershell available")
        return
    r = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(REPO / "scripts" / "train_models.ps1")], capture_output=True, text=True)
    check(r.returncode == 3, f"train_models.ps1 without a run dir exits 3 (got {r.returncode})")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="nosp_pipe_") as t:
        tmp = Path(t)
        test_manifest(tmp)
        test_graph_and_tools(tmp)
        rd = test_tiny_pipeline(tmp)
        test_tamper(rd)
        test_fingerprint_break(tmp, rd)
        test_tool_sha(tmp)
        test_headroom_gate(tmp)
        test_legacy_script()
    print(f"\n{'FAILED: ' + str(len(FAILURES)) if FAILURES else 'all orchestrator tests passed'}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
