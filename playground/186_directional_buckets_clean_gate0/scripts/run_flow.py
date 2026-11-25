"""
Idea 186: clean Gate 0 retry of idea 34 (plan .ignore/implementation/plan_186_directional_buckets_clean_gate0.md).

Idea 34's Gate 0, unchanged (5 %). Arm G (new builder with kMin 64 and cold leaf size, built on P_B, selected on P_S,
scored on P_E) is the gated arm. The tool writes the gate file in idea 34's row format and idea 34's own binary
decides the pooled number. This flow decides only through GateSpec.evaluate and ctx.decide_gate.

    python scripts/run_flow.py --quick          S01 + S03, 64 directions: wiring only; ends INCOMPLETE
    python scripts/run_flow.py                  the full run (about 65 minutes)
    python scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (_shared, read only)
import report as R  # noqa: E402  (this idea's pure helpers)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "gate.json").read_text(encoding="utf-8"))
SOURCE34 = REPO / CFG["source_idea"]
GATE0_MIN_IMPROVEMENT = 0.05        # idea 34's constant (scripts/run_flow.py:50)
PHRASE = "the pooled mean ray composite on the P_E workloads of S01-S07 over static SAH by at least 5 %"
# Idea 34's own five compiled sources (the tool compiles these in place, read only).
SOURCE34_COMPILED = ["src/DsbScene.cpp", "src/FaceWorkload.cpp", "src/DirectionalBuildParams.cpp",
                     "src/DsbScorer.cpp", "src/DsbDatasetFile.cpp"]

GATE = ("idea 186: clean Gate 0 retry of idea 34, with idea 34's gate unchanged. Arm G (the new builder with kMin 64 "
        "and cold leaf size, built on the P_B rays, selected on the P_S rays, scored on the P_E rays) must improve "
        "the pooled mean ray composite on the P_E workloads of S01-S07 over static SAH by at least 5 %. Idea 34's own "
        "sentence: the direct-optimized buckets (E1) must improve the pooled mean ray composite on the P_E workloads of "
        "S01-S07 over static SAH by at least 5 %. Otherwise the flow ends FAIL 'NOTHING TO LEARN'. Reported, never "
        "gated: the other arms, the overfit gaps, the controls and the replay of idea 34's stored costs.")
DECLARED = ("Only arm G is gated. Its verdict is idea 34's Gate 0 read by idea 34's own binary (dsb_collect gate0 "
            "--threshold 0.05). A PASS never means idea 34's model stages win; nothing is trained here.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pooled_improvement", ">=", GATE0_MIN_IMPROVEMENT),),
    quantifier_phrase=PHRASE,
    min_units=1,
    model_scored=False,
    baseline="static SAH (BuildDefaultSAH), P_E",
    notes="one aggregate row: the pooled P_E improvement of arm G, read from idea 34's dsb_collect gate0",
)

STATE: Dict[str, Any] = {}   # set by each stage wrapper: dir, out, mode, metrics, ctx
WALL: Dict[str, float] = {}  # wall seconds per finished stage (this flow's own timer)


# -- helpers ------------------------------------------------------------------------------------------------------
def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def _dump(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def _limit(stage: str) -> float:
    return float(CFG["stage_limits"][stage]["timeout_s"])


def fingerprint(folder: Path) -> str:
    """SHA-256 over every file of idea 34's folder (relative path and content), without caches. Read only."""
    h = hashlib.sha256()
    files = sorted(p for p in folder.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
    for p in files:
        h.update(p.relative_to(folder).as_posix().encode("utf-8") + b"\0")
        h.update(fc.sha256_file(p).encode("ascii") + b"\n")
    return h.hexdigest()


def cpp_hash() -> str:
    """Resume key for the C++: this idea's cpp/ tree, idea 34's five compiled sources and its dsb headers."""
    h = hashlib.sha256()
    files = sorted(p for p in (IDEA / "cpp").rglob("*") if p.is_file())
    files += [SOURCE34 / "cpp" / rel for rel in SOURCE34_COMPILED]
    files += sorted((SOURCE34 / "cpp" / "include" / "nosp" / "dsb").glob("*.hpp"))
    for p in files:
        h.update(p.relative_to(REPO).as_posix().encode("utf-8") + b"\0")
        h.update(fc.sha256_file(p).encode("ascii") + b"\n")
    return h.hexdigest()


def _tool() -> Path:
    return REPO / CFG["tool_exe"]


def run_cmd(cmd: List[Any], *, cwd: Path, log: Path, limit_s: float, ok_codes=(0,)) -> subprocess.CompletedProcess:
    """Run one command with a timeout. At the timeout the whole process tree is killed (taskkill /T), then the stage
    fails. Output goes to `log`; a non-listed exit code is a step failure."""
    args = [str(c) for c in cmd]
    print("$ " + " ".join(args), flush=True)
    t0 = time.time()
    proc = subprocess.Popen(args, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    try:
        out, _ = proc.communicate(timeout=limit_s)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
        proc.communicate()
        raise fc.StepFailed(f"{Path(args[0]).name} passed its {limit_s:.0f} s timeout and was stopped")
    out = out or ""
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(out, encoding="utf-8")
    tail = "\n".join(out.strip().splitlines()[-15:])
    if tail:
        print(tail, flush=True)
    print(f"  -> exit {proc.returncode} ({time.time() - t0:.1f}s)", flush=True)
    if proc.returncode not in ok_codes:
        raise fc.StepFailed(f"command failed with exit {proc.returncode}: {Path(args[0]).name}")
    return subprocess.CompletedProcess(args, proc.returncode, out, None)


def _arm_args(arm: str, out: Path, ids: List[str], quick: bool) -> List[Any]:
    args: List[Any] = [_tool(), "--arm", arm, "--out", out, "--ids", ",".join(ids),
                       "--threads", CFG["threads"], "--repo-root", REPO]
    if quick:
        args.append("--quick")
    return args


def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout. Past the timeout the stage is a step failure."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:   # handed back to the caller unchanged
            box["exc"] = exc

    t0 = time.time()
    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    WALL[name] = round(time.time() - t0, 3)
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


# -- stage bodies (no arguments; they read STATE and return the stage outputs) -------------------------------------
def body_build() -> Dict[str, Any]:
    fp = fingerprint(SOURCE34)          # taken before the build, so the build cannot change what is compared
    STATE["fp34"] = fp
    print(f"  idea 34 folder fingerprint {fp[:16]}...", flush=True)
    run_cmd(["cmd", "/c", IDEA / CFG["build_tool"]], cwd=REPO, log=STATE["dir"] / "build.log",
            limit_s=_limit("build"))
    if not _tool().is_file():
        raise fc.StepFailed(f"the build finished but {CFG['tool_exe']} is missing")
    return {"tool": CFG["tool_exe"], "idea34_fingerprint": fp}


def body_build_check() -> Dict[str, Any]:
    if not _tool().is_file():
        raise fc.StepFailed(f"{CFG['tool_exe']} is missing")
    if fingerprint(SOURCE34) != STATE["out"]["idea34_fingerprint"]:
        raise fc.StepFailed("idea 34's folder changed during the build; the gate is not decided")
    newest = max(p.stat().st_mtime for p in list((IDEA / "cpp" / "src").glob("*")) + [IDEA / "cpp" / "CMakeLists.txt"])
    if newest > _tool().stat().st_mtime:
        raise fc.StepFailed("the tool is older than its sources; rebuild it")
    dsb = REPO / CFG["dsb_collect_exe"]
    if not dsb.is_file():
        raise Incomplete(f"idea 34's {CFG['dsb_collect_exe']} is missing; build it first")
    replay = REPO / CFG["replay_file"]
    if not replay.is_file():
        raise Incomplete(f"idea 34's stored benchmark file {CFG['replay_file']} is missing")
    return {"tool_sha256": fc.sha256_file(_tool())}


def body_self_check() -> Dict[str, Any]:
    cmd = [_tool(), "--self-check", "--replay", CFG["replay_file"], "--repo-root", REPO]
    run_cmd(cmd, cwd=REPO, log=STATE["dir"] / "self_check.log", limit_s=_limit("self_check"))
    return {"self_check": "ok"}


def body_collect_gate_arm() -> Dict[str, Any]:
    quick = STATE["mode"] == "quick"
    ids = CFG["quick"]["ids"] if quick else CFG["gate_scenes"]
    out = STATE["dir"] / "gate_arm"
    gate = out / "gate_G.nospdsb"
    cmd = _arm_args("G", out, ids, quick) + ["--gate-out", str(gate)]
    run_cmd(cmd, cwd=REPO, log=STATE["dir"] / "collect_gate_arm.log", limit_s=_limit("collect_gate_arm"))
    return {"gate_file": _rel(gate), "gate_csv": _rel(out / "arm_G.csv"),
            "gate_times": _rel(out / "arm_G_times.csv")}


def body_collect_reported_arms() -> Dict[str, Any]:
    quick = STATE["mode"] == "quick"
    ids = CFG["quick"]["ids"] if quick else CFG["gate_scenes"]
    base = STATE["dir"] / "reported"
    csvs: Dict[str, str] = {}
    times: Dict[str, str] = {}
    deadline = time.time() + _limit("collect_reported_arms")   # one budget for all four arms
    for arm in ("R1", "R2", "C_LEAF", "C_ALL"):
        out = base / arm
        left = deadline - time.time()
        if left <= 0:
            raise fc.StepFailed("the reported arms ran out of their stage budget before " + arm)
        run_cmd(_arm_args(arm, out, ids, quick), cwd=REPO, log=base / f"{arm}.log", limit_s=left)
        csvs[arm] = _rel(out / f"arm_{arm}.csv")
        times[arm] = _rel(out / f"arm_{arm}_times.csv")
    return {"reported_csvs": csvs, "reported_times": times}


def body_gate0_summary() -> Dict[str, Any]:
    ctx: Context = STATE["ctx"]
    out = STATE["out"]
    if fingerprint(SOURCE34) != out["idea34_fingerprint"]:
        raise fc.StepFailed("idea 34's folder changed during this run; the gate is not decided")
    gate_file = REPO / out["gate_file"]
    gate0_json = STATE["dir"] / "gate0.json"
    dsb = REPO / CFG["dsb_collect_exe"]
    proc = run_cmd([dsb, "gate0", "--in", gate_file, "--out", gate0_json, "--threshold", GATE0_MIN_IMPROVEMENT],
                   cwd=REPO, log=STATE["dir"] / "gate0.log", limit_s=_limit("gate0_summary"), ok_codes=(0, 4))
    g = json.loads(gate0_json.read_text(encoding="utf-8"))
    pooled = float(g["pooled_improvement"])
    if (proc.returncode == 4) != (pooled < GATE0_MIN_IMPROVEMENT):
        raise fc.StepFailed("idea 34's exit code and its pooled number disagree")
    if STATE["mode"] == "full":
        want_rows = 6 * len(CFG["gate_scenes"])
        want_scenes = {s + "@E" for s in CFG["gate_scenes"]}
        if int(g["rows"]) != want_rows or set(g["per_scene"]) != want_scenes:
            raise fc.StepFailed(f"idea 34's gate read {g['rows']} rows over {sorted(g['per_scene'])}; "
                                f"expected {want_rows} rows over S01-S07")

    # Cross-check: the same pooled number from the arm CSV (must match what idea 34's binary read).
    csv_pooled = R.pooled(R.read_rows(REPO / out["gate_csv"]))
    if abs(csv_pooled - pooled) > 1e-9:
        raise fc.StepFailed(f"the CSV pools to {csv_pooled:.12f}, idea 34's binary to {pooled:.12f}")

    result = GATE_SPEC.evaluate([{"unit": "run", "pooled_improvement": pooled}], expected=1)
    passed = result.verdict == "PASS"
    csvs = {"G": REPO / out["gate_csv"]}
    times = {"G": REPO / out["gate_times"]}
    for arm, rel in out["reported_csvs"].items():
        csvs[arm] = REPO / rel
        times[arm] = REPO / out["reported_times"][arm]
    csvs = {k: csvs[k] for k in ("G", "R1", "R2", "C_LEAF", "C_ALL")}
    times = {k: times[k] for k in csvs}
    r0 = None
    r0_path = REPO / CFG["reported_r0"]["source"]
    if r0_path.is_file():
        r0 = float(json.loads(r0_path.read_text(encoding="utf-8"))["pooled_improvement"]) * 100.0
    summary = R.build_summary(STATE["dir"], csvs, times, r0, passed, STATE["mode"], dict(WALL))
    _dump(STATE["dir"] / "scores.json", {"gate0": g, "pooled_by_arm": summary["pooled"],
                                         "per_scene": summary["per_scene"], "review": summary["review"]})
    STATE["metrics"]["pooled_G_pct"] = 100.0 * pooled
    for arm, v in summary["pooled"].items():
        STATE["metrics"][f"pooled_{arm}_pct"] = 100.0 * float(v)
    print(f"  gate0 pooled improvement {100.0 * pooled:.3f} % (threshold {100.0 * GATE0_MIN_IMPROVEMENT:.1f} %)",
          flush=True)
    for arm, v in summary["pooled"].items():
        print(f"  reported {arm}: {100.0 * float(v):.3f} %", flush=True)
    if STATE["mode"] == "quick":
        raise Incomplete(f"quick run: S01 and S03 with 64 directions, wiring only; the gate would read {result.verdict}")
    note = (f"{DECLARED} {summary['review']}").strip()
    return ctx.decide_gate(result, report=_rel(STATE["dir"] / summary["summary"]), note=note)


# -- stages: the timeout helper and the wrapper that hands each stage its state -------------------------------------
def _stage(name: str, body: Callable[[], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(dir=ctx.stage_dir, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics, ctx=ctx)
        return run_timed(name, body, _limit(name))
    return Stage(name, fn, doc)


PARAMS = Params(
    full=dict(scenes=list(CFG["gate_scenes"]), threads=int(CFG["threads"]), threshold=GATE0_MIN_IMPROVEMENT),
    quick=dict(scenes=list(CFG["quick"]["ids"]), threads=int(CFG["threads"]), threshold=GATE0_MIN_IMPROVEMENT),
    common=dict(cpp_sha256=cpp_hash()),
)
STAGES = [
    _stage("build", body_build, "cpp/build_tool.bat: nosp_x186_dsb_gate0 into build-variants/x186; fingerprint first"),
    _stage("build_check", body_build_check, "tool present and newer than its sources; idea 34's fingerprint unchanged"),
    _stage("self_check", body_self_check, "--self-check on S01: replay of idea 34's stored P_L costs, parity, pose sets"),
    _stage("collect_gate_arm", body_collect_gate_arm, "arm G on S01-S07 (7 threads); writes the gate file"),
    _stage("collect_reported_arms", body_collect_reported_arms, "R1, R2, C_LEAF, C_ALL; CSV only, never the gate file"),
    _stage("gate0_summary", body_gate0_summary, "idea 34's dsb_collect gate0 on the gate file; summary; verdict"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
