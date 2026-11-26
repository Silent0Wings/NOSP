"""
Idea 196 (plan_196): winner 192 re-timed against a feedback baseline written for speed.

Nothing is trained and nothing is re-counted here. The inputs (decide inputs, need masks, view rows, uploads, weights and the
expected plans) are read from idea 192's stored full run, every file pinned by sha256. The baseline arm is `feedback_fast`
(the same plan rule as 192's feedback, float32 score, bucket plan step in the C++ tool), checked row by row against 192's
feedback plan before any timing. The gate is 192's gate with the baseline replaced by feedback_fast.

Stages (each one a step of the run):
    source        pins of every file read from idea 192 and idea 196's configuration; 192's stored inputs present; 192's
                  gate and timing settings equal this config's
    tool          the tool at its pin (sha256 in the config)
    self_check    the tool's --self-check, with 192's stored feature values (PlanStepFast toy cases included)
    parity        plans-only run per coarse combination; feedback_fast and feedback equal 192's feedback plan, oracle and the
                  learned arms equal 192's stored plans, on every view
    timing_coarse the timed arms on the coarse path (feedback_fast, its A/A twin, feedback, oracle, the 3 learned seeds);
                  power guard before and after; plan parity again on the timed run
    score         per tier: A/A control, the gated ratio of learned decision plus stall over feedback_fast, reported ratios
    summary       gate rows, the breakdown, and GateSpec for every tier

    python scripts/run_flow.py --quick          one combination, the first 36 scored views, 3 timed rounds: wiring only;
                                                the summary ends INCOMPLETE (never a verdict)
    python scripts/run_flow.py                  the full run (27 coarse combinations); the quick run must come first
    python scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SHARED = REPO / "playground" / "_shared"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))
sys.dont_write_bytecode = True  # never write __pycache__ into idea 192's or 113's folders

import flow_common as fc  # noqa: E402  (_shared, read only)
import power_guard  # noqa: E402  (_shared, standard library only; the Turbo check before every timed stage)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "fair_baseline.json").read_text(encoding="utf-8"))
OUT192 = str(CFG["out192"])
MIPS = int(CFG["mips"])
FIRST = int(CFG["first_scored_view"])
N_IDS = int(CFG["direction_ids"])
SHARE = float(CFG["budget_share"])
BOOT_N, BOOT_SEED = int(CFG["bootstrap"]["resamples"]), int(CFG["bootstrap"]["seed"])
LEVEL = float(CFG["bootstrap"]["level"])
MODEL_SEEDS = [int(s) for s in CFG["model_seeds"]]
QUICK_VIEWS = int(CFG["quick_views"])
TIMING = CFG["timing"]
WARM = int(TIMING["warmup"])
INNER = int(TIMING["inner"])
DECIDE_INNER = int(TIMING["decide_inner"])
ORDER_SEED = int(CFG["order_seed"])
RENDERER = str(CFG["renderer_required"])
FRAME_US = float(CFG["frame_us"])
TOOL = REPO / CFG["tool"]
CPP_SRC = IDEA / "cpp" / "src" / "nosp_x196_mip_fair.cpp"
RATIO_LIMIT = float(CFG["control"]["ratio_limit"])
HALF_LIMIT = float(CFG["control"]["half_width_limit"])
DEADLINE: Dict[str, float] = {"t": 0.0}
STATE: Dict[str, Any] = {}
CACHE: Dict[str, Any] = {}

# Arm names in the tool, their kinds, and the 192 uploads list each one replays (the same plan, by parity).
FAST, TWIN, FEEDBACK, ORACLE = "feedback_fast", "feedback_fast_b", "feedback", "oracle"
LEARNED = [f"learned_seed{s}" for s in MODEL_SEEDS]
ARMS: List[Tuple[str, str]] = ([(FAST, "feedback_fast"), (TWIN, "feedback_fast"), (FEEDBACK, "feedback"), (ORACLE, "oracle")]
                               + [(name, "learned") for name in LEARNED])
UPLOAD_OF = {FAST: "uploads_feedback", TWIN: "uploads_feedback", FEEDBACK: "uploads_feedback", ORACLE: "uploads_oracle",
             **{name: f"uploads_learned_seed{s}" for name, s in zip(LEARNED, MODEL_SEEDS)}}
EXPECTED_OF = {FAST: "feedback", TWIN: "feedback", FEEDBACK: "feedback", ORACLE: "oracle",
               **{name: name for name in LEARNED}}
ROLE_ORDER = (["expected"] + [f"weights_{s}" for s in MODEL_SEEDS] + ["uploads_feedback", "uploads_oracle"]
              + [f"uploads_learned_seed{s}" for s in MODEL_SEEDS] + ["decide", "rows", "need", "labels"])

GATE = ("idea 196: winner 192 re-timed against a feedback baseline written for speed (plan_196 section 3). On the coarse camera "
        "path (113's stored walk), the learned residency decision plus its stall uploads, against feedback_fast (the same plan "
        "rule as 192's feedback, float32 score, bucket plan step, whose plans equal 192's feedback on every row), at the same "
        "1 % byte budget, timed by idea 196's tool on the RTX 3080 with the laptop on mains in the Turbo power plan. Per round "
        "the sum of decide and stall; the median of that sum per view gives the pooled ratio, with 3 model seeds x 3 fresh "
        "texture seeds per mesh (the worst of the 9 per mesh, then the median over 3 meshes per tier) and a 95 % bootstrap over "
        "the 36 direction ids. PASS needs the ratio below 1 and the CI upper end below 1 for every tier. The A/A control "
        "(feedback_fast timed against its twin) must be within 1.5 % on the ratio and on the half-width. Reported only: "
        "192's feedback over feedback_fast, the learned arm over 192's feedback, prefetch time and bytes, the total with "
        "prefetch, and the time by part. A failed control, a parity failure, power not Turbo, a missing tier or a NaN ratio "
        "give INCOMPLETE. 192 is not edited.")
DECLARED = ("STEP 1, timed, fair re-time of 192 (plan_196): gate A of 192 with feedback_fast as the baseline. Gated: decision "
            "plus stall of the learned arm over feedback_fast, per tier, coarse path. Reported only: feedback over feedback_fast "
            "(the baseline's own speed-up), the learned arm over 192's feedback, prefetch, the total with prefetch, the parts.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("ratio_median", "<", 1.0), Criterion("ci_upper", "<", 1.0)),
    quantifier_phrase="for every tier",
    min_units=3,
    model_scored=True,
    baseline="feedback_fast: 192's feedback plan rule written for speed (float32, bucket plan step, plans equal to 192's "
             "feedback), timed twice as the A/A control",
    notes="one row per tier, coarse path: the median over the tier's 3 meshes of each mesh's worst-of-9 pooled ratio of the "
          "per-round sum (decide + stall) of the learned arms over feedback_fast, with its 95 % bootstrap CI over the 36 "
          "direction ids",
)


# -- helpers --------------------------------------------------------------------------------------------------------------
def load_private(name: str, rel: str) -> Any:
    """A module of another idea, loaded by path under a private name. Read only. No bytecode is written."""
    sys.dont_write_bytecode = True
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def core192() -> Any:
    """Idea 192's pure helpers (pinned in the config): bootstrap draws, pooled ratios, the A/A rule, plan parsing."""
    return load_private("idea192_timed_retry_core_for_196", CFG["core_192"])


def mode() -> str:
    return STATE["mode"]


def safe(key: str) -> str:
    return key.replace("|", "_")


def coarse_keys(run_mode: str) -> List[str]:
    if run_mode == "quick":
        return [f"{CFG['meshes'][0]}|{CFG['fresh_seeds'][0]}|coarse"]
    return [f"{m}|{s}|coarse" for m in CFG["meshes"] for s in CFG["fresh_seeds"]]


def tier_of(key: str) -> str:
    return key.split("|")[0].split("_")[0]


def combo_files(key: str) -> Dict[str, str]:
    """Idea 192's stored files of one combination, by role (paths relative to the repository)."""
    s = safe(key)
    base = f"{OUT192}/"
    sched = f"{base}07_schedule/schedule/{s}"
    files = {"expected": f"{base}06_export/expected/{s}.npz", "decide": f"{sched}/decide_inputs.csv",
             "rows": f"{sched}/view_rows.txt", "need": f"{sched}/need.bin", "labels": f"{base}02_labels/labels/{s}.npz",
             "uploads_feedback": f"{sched}/uploads_baseline.csv", "uploads_oracle": f"{sched}/uploads_oracle.csv"}
    for m in MODEL_SEEDS:
        files[f"weights_{m}"] = f"{base}06_export/weights/{s}_model{m}.bin"
        files[f"uploads_learned_seed{m}"] = f"{sched}/uploads_learned_seed{m}.csv"
    return files


def pin_problems(pins: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """(unpinned, bad): an empty pin is unpinned (INCOMPLETE); a missing or changed file is bad (ERROR)."""
    unpinned: List[str] = []
    bad: List[str] = []
    for rel, want in pins.items():
        path = REPO / rel
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            bad.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            bad.append(f"{rel} changed (pinned {want})")
    return unpinned, bad


def combo_pin_problems(keys: List[str]) -> Tuple[List[str], List[str]]:
    """The per-combination files: one row of pins per combination, in ROLE_ORDER."""
    unpinned: List[str] = []
    bad: List[str] = []
    for key in keys:
        shas = CFG["pins_per_combo"].get(key)
        if shas is None or len(shas) != len(ROLE_ORDER):
            unpinned.append(f"{key}: no pin row of {len(ROLE_ORDER)} values in the config")
            continue
        files = combo_files(key)
        for role, want in zip(ROLE_ORDER, shas):
            rel = files[role]
            if not want:
                unpinned.append(f"{rel} is not pinned")
            elif not (REPO / rel).is_file():
                bad.append(f"{rel} is missing")
            elif fc.sha256_file(REPO / rel) != want:
                bad.append(f"{rel} changed (pinned {want})")
    return unpinned, bad


def budget_table() -> Dict[str, Any]:
    """Idea 192's stored byte budget per combination (04_count/results.json, pinned)."""
    if "budget" not in CACHE:
        CACHE["budget"] = json.loads((REPO / f"{OUT192}/04_count/results.json").read_text(encoding="utf-8"))
    return CACHE["budget"]


def read_tool_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """The tool's output: '# key=value' header lines and the CSV rows after them."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "=" in line:
                key, value = line[1:].split("=", 1)
                header[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return header, list(csv.DictReader(body))


def prepare(key: str, folder: Path) -> Dict[str, Any]:
    """The tool's inputs of one combination. Full run: 192's files as they are. Quick run: the first QUICK_VIEWS scored views
    written as subset files into `folder` (decide inputs, need file, view rows and the uploads of every arm)."""
    f = combo_files(key)
    views_all = [int(x) for x in (REPO / f["rows"]).read_text(encoding="utf-8").split()]
    tm_bytes = (REPO / f["need"]).stat().st_size // (2 * len(views_all))  # textures * mips, one need mask
    textures = tm_bytes // MIPS
    take = views_all[:QUICK_VIEWS] if mode() == "quick" else views_all
    budget = float(budget_table()[key]["budget_bytes"])
    if mode() == "quick":
        folder.mkdir(parents=True, exist_ok=True)
        keep = set(take)
        (folder / "view_rows.txt").write_text("\n".join(str(v) for v in take) + "\n", encoding="utf-8")
        lines = (REPO / f["decide"]).read_text(encoding="utf-8").splitlines()
        head = [x for x in lines if x.startswith("#") or x.startswith("view,")]
        body = [x for x in lines if x and not x.startswith("#") and not x.startswith("view,")]
        (folder / "decide_inputs.csv").write_text("\n".join(head + body[:len(take)]) + "\n", encoding="utf-8")
        need = (REPO / f["need"]).read_bytes()
        row = 2 * tm_bytes
        (folder / "need.bin").write_bytes(need[:len(take) * row])
        uploads_paths: Dict[str, str] = {}
        for role in sorted({UPLOAD_OF[name] for name, _ in ARMS}):
            src = (REPO / f[role]).read_text(encoding="utf-8").splitlines()
            kept = [src[0]] + [x for x in src[1:] if x and int(x.split(",")[0]) in keep]
            (folder / f"{role}.csv").write_text("\n".join(kept) + "\n", encoding="utf-8")
            uploads_paths[role] = str((folder / f"{role}.csv").relative_to(REPO)).replace("\\", "/")
        paths = {"decide": str((folder / "decide_inputs.csv").relative_to(REPO)).replace("\\", "/"),
                 "rows": str((folder / "view_rows.txt").relative_to(REPO)).replace("\\", "/"),
                 "need": str((folder / "need.bin").relative_to(REPO)).replace("\\", "/")}
    else:
        uploads_paths = {role: f[role] for role in ("uploads_feedback", "uploads_oracle")}
        uploads_paths.update({f"uploads_learned_seed{s}": f[f"uploads_learned_seed{s}"] for s in MODEL_SEEDS})
        paths = {"decide": f["decide"], "rows": f["rows"], "need": f["need"]}
    uploads = {name: uploads_paths[UPLOAD_OF[name]] for name, _ in ARMS}
    weights = {name: f[f"weights_{int(name.split('learned_seed')[1])}"] for name in LEARNED}
    return {"key": key, "ids": take, "textures": int(textures), "budget": budget, "uploads": uploads, "weights": weights,
            **paths}


def tool_common(pre: Dict[str, Any]) -> List[str]:
    return ["--view-rows", str(REPO / pre["rows"]), "--decide-inputs", str(REPO / pre["decide"]),
            "--need-file", str(REPO / pre["need"]), "--textures", str(pre["textures"]), "--mips", str(MIPS),
            "--base-side", str(int(CFG["base_side"])), "--budget", repr(float(pre["budget"]))]


def arm_args(pre: Dict[str, Any], uploads: bool) -> List[str]:
    args: List[str] = []
    for name, kind in ARMS:
        args += ["--arm", f"{name}={kind}"]
        if uploads:
            args += ["--uploads", f"{name}={REPO / pre['uploads'][name]}"]
        if kind == "learned":
            args += ["--weights", f"{name}={REPO / pre['weights'][name]}"]
    return args


def _check_parity(plans_path: Path, pre: Dict[str, Any], key: str) -> None:
    """The tool's plan of every arm on every view must equal 192's stored plan exactly (feedback_fast and the twin against
    192's feedback). Raises INCOMPLETE on a difference."""
    t = core192()
    _, plan_rows = read_tool_csv(plans_path)
    ex = np.load(REPO / combo_files(key)["expected"])
    tm = pre["textures"] * MIPS
    n = len(pre["ids"])
    for name, _kind in ARMS:
        src = EXPECTED_OF[name]
        want = np.unpackbits(np.asarray(ex[src]), axis=1)[:, :tm].astype(bool)[:n]
        got_rows = [(int(r["view"]), int(r["tex"]), int(r["mip"])) for r in plan_rows if r["arm"] == name]
        got = t.plan_from_rows(got_rows, pre["ids"], pre["textures"], MIPS)
        if not np.array_equal(got, want):
            raise Incomplete(f"INCOMPLETE: plan parity failed for {name} on {key}: the tool's plan differs from 192's stored plan")


def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_tool(args: List[str], log: Path) -> int:
    """The tool with the stage deadline: past it the process tree is killed and the stage fails. Exit 3 is the battery refusal
    (INCOMPLETE); exit 4 is the fast-plan parity refusal inside the tool (INCOMPLETE, as the plan says); any other code fails."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/196_mip_residency_fair_baseline/cpp/build_tool.bat")
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(TOOL), *args], cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT)
        try:
            while proc.poll() is None:
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass
                if time.time() > DEADLINE["t"]:
                    raise fc.StepFailed(f"timeout: {TOOL.name} passed the stage deadline; its process tree was killed")
        finally:
            if proc.poll() is None:
                _kill(proc)
    if proc.returncode == 3:
        raise Incomplete("INCOMPLETE: the tool reports the laptop is not on mains; plug in and re-run")
    if proc.returncode == 4:
        raise Incomplete(f"INCOMPLETE: plan parity failed inside the tool: feedback_fast differs from feedback (see {log.name})")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log.name}")
    return proc.returncode


def _power_check(ctx: Context) -> Dict[str, Any]:
    """The power plan must read Turbo before any timed stage; an override or another plan is INCOMPLETE."""
    g = power_guard.check(ctx.mode)
    if not g["ok"] or g.get("override"):
        raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
    return g


def _reading(g: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": bool(g["ok"]), "override": bool(g.get("override")), "message": str(g.get("message", "")),
            "plan": str(g.get("plan", ""))}


def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def _dump(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else float(o)), encoding="utf-8")


# -- stage bodies ---------------------------------------------------------------------------------------------------------
def body_source(ctx: Context) -> Dict[str, Any]:
    keys = coarse_keys(mode())
    unpinned, bad = pin_problems(CFG["pins"])
    cu, cb = combo_pin_problems(keys)
    unpinned += cu
    bad += cb
    if bad:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad[:10]))
    if unpinned:
        raise Incomplete(f"the run is not set up: {len(unpinned)} pin(s) empty, for example " + "; ".join(unpinned[:5]))
    c192 = json.loads((REPO / CFG["config_192"]).read_text(encoding="utf-8"))
    for key in ("meshes", "fresh_seeds", "model_seeds", "base_side", "mips", "budget_share", "bootstrap", "direction_ids",
                "first_scored_view"):
        if c192[key] != CFG[key]:
            raise fc.StepFailed(f"{key}: idea 192 has {c192[key]}, this config has {CFG[key]}")
    if c192["timing"]["warmup"] != TIMING["warmup"] or c192["timing"]["repeats"] != TIMING["repeats"] or \
            c192["timing"]["inner"] != TIMING["inner"] or c192["timing"]["decide_inner"] != TIMING["decide_inner"]:
        raise fc.StepFailed("the timing settings differ from idea 192's third pass")
    models = json.loads((REPO / f"{OUT192}/03_train/models_index.json").read_text(encoding="utf-8"))
    sched = json.loads((REPO / f"{OUT192}/07_schedule/schedule_index.json").read_text(encoding="utf-8"))["index"]
    missing = [k for k in keys if k not in models or k not in sched]
    if missing:
        raise fc.StepFailed(f"idea 192's stored index lacks {len(missing)} combination(s), for example {missing[0]}")
    score192 = json.loads((REPO / f"{OUT192}/10_score/scores.json").read_text(encoding="utf-8"))
    record = {r["unit"]: {"ratio_median": float(r["ratio_median"]), "ci_upper": float(r["ci_upper"])}
              for r in score192["gate_rows"]}
    print(f"  {len(keys)} coarse combinations pinned; idea 192's record read for {len(record)} tiers", flush=True)
    return {"keys": keys, "record_192": record}


def body_tool(ctx: Context) -> Dict[str, Any]:
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/196_mip_residency_fair_baseline/cpp/build_tool.bat")
    if not CFG["tool_sha256"]:
        raise Incomplete(f"configs tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
    if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
        raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
    return {"tool": CFG["tool"]}


def body_self_check(ctx: Context) -> Dict[str, Any]:
    """The tool's self-check (PlanStepFast toy cases included) against 192's stored feature values (pinned)."""
    log = STATE["dir"] / "self_check.log"
    _run_tool(["--self-check", "--check-features", str(REPO / CFG["features_192"])], log=log)
    return {"self_check": _rel(log)}


def body_parity(ctx: Context) -> Dict[str, Any]:
    """Plans only, per coarse combination: the tool's plan of every arm checked against 192's stored plans, before timing."""
    done: Dict[str, str] = {}
    for key in ctx.out["keys"]:
        pre = prepare(key, STATE["dir"] / "inputs" / safe(key))
        folder = STATE["dir"] / "plans" / safe(key)
        args = tool_common(pre) + arm_args(pre, uploads=False) + ["--plans-only", "--out", str(folder / "plans")]
        _run_tool(args, log=folder / "plans_only.log")
        _check_parity(folder / "plans_plans.csv", pre, key)
        done[key] = "ok"
        print(f"  {key}: plans of {len(ARMS)} arms equal idea 192's stored plans on {len(pre['ids'])} views", flush=True)
    return {"parity": done}


def body_timing_coarse(ctx: Context) -> Dict[str, Any]:
    before = _power_check(ctx)
    repeats = int(TIMING["repeats"]) if mode() == "full" else int(TIMING["quick_repeats"])
    index: Dict[str, Any] = {}
    rows_all: List[Dict[str, str]] = []
    for key in ctx.out["keys"]:
        pre = prepare(key, STATE["dir"] / "inputs" / safe(key))
        folder = STATE["dir"] / "timing" / safe(key)
        folder.mkdir(parents=True, exist_ok=True)
        args = tool_common(pre) + arm_args(pre, uploads=True) + [
            "--width", str(int(TIMING["width"])), "--height", str(int(TIMING["height"])),
            "--warmup", str(WARM), "--repeats", str(repeats), "--inner", str(INNER),
            "--decide-inner", str(DECIDE_INNER), "--order-seed", str(ORDER_SEED)]
        if CFG["allow_battery"]:
            args.append("--allow-battery")
        prefix = folder / "run"
        _run_tool([*args, "--out", str(prefix)], log=folder / "tool.log")
        header, rows = read_tool_csv(Path(f"{prefix}_timing.csv"))
        if RENDERER not in header.get("renderer", ""):
            raise Incomplete(f"BLOCKED: the renderer is {header.get('renderer', 'unknown')!r}, not the {RENDERER}")
        if header.get("power_start") != "1" and not CFG["allow_battery"]:
            raise Incomplete("INCOMPLETE: the laptop was not on mains")
        if header.get("order_seed") != str(ORDER_SEED) or header.get("repeats") != str(repeats) or \
                header.get("inner") != str(INNER) or header.get("decide_inner") != str(DECIDE_INNER):
            raise fc.StepFailed(f"{key}: the timing header does not match the config")
        if len(rows) != len(pre["ids"]) * len(ARMS):
            raise fc.StepFailed(f"{key}: {len(rows)} timing rows, expected {len(pre['ids']) * len(ARMS)}")
        _check_parity(Path(f"{prefix}_plans.csv"), pre, key)
        for r in rows:
            r["key"] = key
        rows_all += rows
        index[key] = {"timing": _rel(Path(f"{prefix}_timing.csv")), "ids": pre["ids"], "tier": tier_of(key)}
        print(f"  {key}: {len(ARMS)} arms, {len(pre['ids'])} views, {repeats} timed rounds; plans equal idea 192's", flush=True)
    after = power_guard.check(ctx.mode)
    if (bool(after["ok"]), bool(after.get("override")), str(after.get("plan", ""))) != \
            (bool(before["ok"]), bool(before.get("override")), str(before.get("plan", ""))):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timing_coarse": index, "power": {"before": _reading(before), "after": _reading(after)}}


def _group_means(rows: List[Dict[str, str]], names: List[str], ids: List[int]) -> Dict[str, float]:
    """Per scored view, the mean over the given arms: times in microseconds, uploads and bytes as counts per view."""
    fields = ("decide_ns", "feature_ns", "forward_ns", "score_ns", "plan_ns", "stall_ns", "prefetch_ns", "sum_ns")
    picked = [r for r in rows if r["arm"] in names]
    n = max(len(picked), 1)
    out = {f: sum(float(r[f]) for r in picked) / n / 1000.0 for f in fields}
    for f in ("stall_uploads", "prefetch_uploads", "stall_bytes", "prefetch_bytes"):
        out[f] = sum(float(r[f]) for r in picked) / n
    return out


def _sum_ns(rows: List[Dict[str, str]], arm: str, ids: List[int]) -> np.ndarray:
    got = {int(r["view"]): float(r["sum_ns"]) for r in rows if r["arm"] == arm}
    return np.array([got[v] for v in ids], np.float64)


def body_score(ctx: Context) -> Dict[str, Any]:
    """Per tier (coarse path): the A/A control of feedback_fast against its twin; the gated pooled ratio of each learned arm
    over feedback_fast (worst of 9 per mesh, median over meshes, bootstrap CI over the 36 direction ids); reported ratios:
    feedback over feedback_fast, the learned arm over 192's feedback (the mean over its seeds)."""
    t = core192()
    counts = t.split_direction_draws(N_IDS, BOOT_N, BOOT_SEED)
    per_run: Dict[str, Dict[str, Any]] = {}
    for key, info in ctx.out["timing_coarse"].items():
        mesh = key.split("|")[0]
        _, rows = read_tool_csv(REPO / info["timing"])
        ids = [int(v) for v in info["ids"]]
        dirs = np.asarray(_dirs_of(key), np.int64)[ids]
        series = {name: _sum_ns(rows, name, ids) for name, _ in ARMS}
        den = t.dir_sums(series[FAST], dirs, N_IDS)
        aa_num = t.dir_sums(series[TWIN], dirs, N_IDS)
        aa_draws = t.ratio_draws(aa_num, den, counts)
        aa_lo, aa_hi = t.ci_bounds(aa_draws, LEVEL)
        learned = {}
        for name in LEARNED:
            num = t.dir_sums(series[name], dirs, N_IDS)
            learned[name] = (t.pooled_ratio(num, den), t.ratio_draws(num, den, counts))
        fb_num = t.dir_sums(series[FEEDBACK], dirs, N_IDS)
        per_run[key] = {"mesh": mesh, "tier": tier_of(key), "aa": (t.pooled_ratio(aa_num, den), aa_draws, aa_lo, aa_hi),
                        "learned": learned, "feedback_over_fast": t.pooled_ratio(fb_num, den),
                        "learned_over_feedback": {name: t.pooled_ratio(t.dir_sums(series[name], dirs, N_IDS), fb_num)
                                                  for name in LEARNED},
                        "groups": {"feedback_fast": _group_means(rows, [FAST], ids),
                                   "feedback": _group_means(rows, [FEEDBACK], ids),
                                   "learned": _group_means(rows, LEARNED, ids),
                                   "oracle": _group_means(rows, [ORACLE], ids)}}
    problems: List[str] = []
    stats: Dict[str, Dict[str, Any]] = {}
    gate_rows: List[Dict[str, Any]] = []
    for key, r in per_run.items():
        half = (r["aa"][3] - r["aa"][2]) / 2.0
        if not t.aa_pass(r["aa"][0], half, RATIO_LIMIT, HALF_LIMIT):
            problems.append(f"{key}: the A/A control failed on this run (ratio {r['aa'][0]:.4f}, half-width {half:.4f}; "
                            f"limits {RATIO_LIMIT} and {HALF_LIMIT})")
    for tier in CFG["tiers"]:
        runs = [r for r in per_run.values() if r["tier"] == tier]
        if not runs:
            problems.append(f"coarse {tier}: no runs")
            continue
        aa_points = [r["aa"][0] for r in runs]
        aa_half = [(r["aa"][3] - r["aa"][2]) / 2.0 for r in runs]
        aa_median, aa_half_med = float(np.median(aa_points)), float(np.median(aa_half))
        aa_ok = t.aa_pass(aa_median, aa_half_med, RATIO_LIMIT, HALF_LIMIT)
        mesh_names = sorted({r["mesh"] for r in runs})
        mesh_points: List[float] = []
        mesh_draws: List[np.ndarray] = []
        lo_points: List[float] = []
        for m in mesh_names:
            mine = [r for r in runs if r["mesh"] == m]
            pts = [v[0] for r in mine for v in r["learned"].values()]
            dr = [v[1] for r in mine for v in r["learned"].values()]
            mesh_points.append(float(np.nanmax(pts)) if pts else float("nan"))
            mesh_draws.append(t.worst_draws(dr))
            lo_points.append(float(np.nanmax([r["learned_over_feedback"][n] for r in mine for n in LEARNED])))
        point = float(np.median(mesh_points))
        lo, hi = t.ci_bounds(t.median_draws(mesh_draws), LEVEL)
        grp = {g: {f: float(np.mean([r["groups"][g][f] for r in runs])) for f in runs[0]["groups"][g]}
               for g in ("feedback_fast", "feedback", "learned", "oracle")}
        fb_over_fast = float(np.median([r["feedback_over_fast"] for r in runs]))
        stats[tier] = {"ratio_median": point, "ci_lower": lo, "ci_upper": hi, "mesh_points": mesh_points,
                       "aa_median": aa_median, "aa_half_width": aa_half_med, "aa_pass": aa_ok, "meshes": mesh_names,
                       "runs": len(runs), "feedback_over_fast": fb_over_fast,
                       "learned_over_feedback_192_arm": float(np.median(lo_points)), "groups": grp}
        # lo_points holds, per mesh, the worst (largest) of its 9 learned-over-feedback ratios, as 192's record does
        gate_rows.append({"unit": tier, "ratio_median": point, "ci_upper": hi, "ci_lower": lo, "aa_median": aa_median,
                          "aa_half_width": aa_half_med, "aa_pass": aa_ok})
        if not aa_ok:
            problems.append(f"{tier}: the A/A control failed (median ratio {aa_median:.4f}, half-width {aa_half_med:.4f})")
        if not (math.isfinite(point) and math.isfinite(hi)):
            problems.append(f"coarse {tier}: the ratio is NaN")
        STATE["metrics"][f"ratio_median_{tier}"] = round(point, 9) if math.isfinite(point) else float("nan")
        STATE["metrics"][f"ci_upper_{tier}"] = round(hi, 9) if math.isfinite(hi) else float("nan")
        STATE["metrics"][f"feedback_over_fast_{tier}"] = round(fb_over_fast, 9)
    sentences: Dict[str, str] = {}
    for tier, s in stats.items():
        fa, ln = s["groups"]["feedback_fast"], s["groups"]["learned"]
        d_dec = ln["decide_ns"] - fa["decide_ns"]
        d_stall = ln["stall_ns"] - fa["stall_ns"]
        d_pref = ln["prefetch_ns"] - fa["prefetch_ns"]
        biggest = max((abs(d_dec), "the decision"), (abs(d_stall), "the stall uploads"))
        sentences[tier] = (f"In {tier}, the part that decides the gated number is {biggest[1]}: learned minus feedback_fast is "
                           f"{d_dec:+.2f} us in the decision and {d_stall:+.2f} us in the stall per view. Prefetch is "
                           f"{d_pref:+.2f} us per view, reported only and not gated.")
    breakdown = {"frame_us": FRAME_US, "stats": stats, "sentences": sentences, "problems": problems,
                 "record_192": ctx.out["record_192"], "power": ctx.out["power"]}
    _dump(STATE["dir"] / "breakdown.json", breakdown)
    _dump(STATE["dir"] / "scores.json", {"gate_rows": gate_rows,
                                         "per_run": {k: {kk: vv for kk, vv in v.items() if kk not in ("aa",)}
                                                     for k, v in per_run.items()}})
    if problems and mode() == "full":
        raise Incomplete("INCOMPLETE: " + "; ".join(problems))
    provenance = []
    for m in CFG["meshes"]:
        keys_m = [k for k in ctx.out["timing_coarse"] if k.split("|")[0] == m]
        if not keys_m:
            continue
        sha: Dict[str, str] = {}
        for k in keys_m:
            for ms in MODEL_SEEDS:
                sha[f"{k.split('|')[1]}|model{ms}"] = fc.sha256_file(REPO / combo_files(k)[f"weights_{ms}"])
        provenance.append({"unit": m, "texture_seeds": [int(s) for s in CFG["fresh_seeds"]], "model_seeds": MODEL_SEEDS,
                           "model_sha256": sha})
    return {"gate_rows": gate_rows, "breakdown_file": _rel(STATE["dir"] / "breakdown.json"),
            "prediction_provenance": provenance}


_DIRS: Dict[str, np.ndarray] = {}


def _dirs_of(key: str) -> np.ndarray:
    """The direction id of every view of one combination, from 192's stored labels (pinned per combination)."""
    if key not in _DIRS:
        with np.load(REPO / combo_files(key)["labels"]) as z:
            _DIRS[key] = np.array(z["direction_index"], np.int64)
    return _DIRS[key]


def body_summary(ctx: Context) -> Dict[str, Any]:
    run_mode = mode()
    rows = ctx.out["gate_rows"]
    breakdown = json.loads((REPO / ctx.out["breakdown_file"]).read_text(encoding="utf-8"))
    stats = breakdown["stats"]
    tiers = list(CFG["tiers"]) if run_mode == "full" else sorted(stats)
    rec = breakdown["record_192"]
    lines = [f"# {IDEA.name} - fair re-time of 192 ({run_mode} run)", "", f"gate: {GATE}", "", DECLARED, "",
             "Gated (coarse path): decision plus stall of the learned arms over feedback_fast, median over meshes of the worst of 9.",
             "", "| tier | ratio (median) | CI lower | CI upper | A/A median | A/A half-width | A/A pass |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        lines.append(f"| {r['unit']} | {r['ratio_median']:.4f} | {r['ci_lower']:.4f} | {r['ci_upper']:.4f} | "
                     f"{r['aa_median']:.4f} | {r['aa_half_width']:.4f} | {'yes' if r['aa_pass'] else 'NO'} |")
    lines += ["", "## Reported only (never gated)", "",
              "| tier | feedback over feedback_fast (speed-up of the baseline, x) | learned over feedback_fast (gated) | "
              "learned over 192's feedback (this run) | 192's record (ratio, gate A) |", "|---|---:|---:|---:|---:|"]
    for tier in tiers:
        if tier not in stats:
            continue
        s = stats[tier]
        r192 = rec.get(tier, {}).get("ratio_median", float("nan"))
        lines.append(f"| {tier} | {s['feedback_over_fast']:.4f} | {s['ratio_median']:.4f} | "
                     f"{s['learned_over_feedback_192_arm']:.4f} | {r192:.4f} |")
    lines += ["", "## Breakdown by part (microseconds per view; total = decide + stall + prefetch)", "",
              "| tier | arm | score | plan | feature | forward | decide | stall | prefetch | total | total % of frame | "
              "decide % of total | stall % of total | prefetch % of total | feature % of decide | forward % of decide | "
              "score % of decide | plan % of decide | stall uploads | prefetch uploads | stall bytes | prefetch bytes |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    t = core192()
    for tier in tiers:
        if tier not in stats:
            continue
        for grp in ("feedback", "feedback_fast", "learned", "oracle"):
            g = stats[tier]["groups"][grp]
            total = g["decide_ns"] + g["stall_ns"] + g["prefetch_ns"]
            whole = t.part_shares({"decide": g["decide_ns"], "stall": g["stall_ns"], "prefetch": g["prefetch_ns"]})
            inside = t.part_shares({"feature": g["feature_ns"], "forward": g["forward_ns"], "score": g["score_ns"],
                                    "plan": g["plan_ns"]})
            lines.append(f"| {tier} | {grp} | {g['score_ns']:.2f} | {g['plan_ns']:.2f} | {g['feature_ns']:.2f} | "
                         f"{g['forward_ns']:.2f} | {g['decide_ns']:.2f} | {g['stall_ns']:.2f} | {g['prefetch_ns']:.2f} | "
                         f"{total:.2f} | {100.0 * total / FRAME_US:.4f} | "
                         f"{100.0 * whole['decide']:.1f} | {100.0 * whole['stall']:.1f} | {100.0 * whole['prefetch']:.1f} | "
                         f"{100.0 * inside['feature']:.1f} | {100.0 * inside['forward']:.1f} | "
                         f"{100.0 * inside['score']:.1f} | {100.0 * inside['plan']:.1f} | {g['stall_uploads']:.2f} | "
                         f"{g['prefetch_uploads']:.2f} | {g['stall_bytes']:.0f} | {g['prefetch_bytes']:.0f} |")
    lines += ["", "One sentence per tier, naming the part that decides:", ""]
    lines += [f"- {breakdown['sentences'][t]}" for t in tiers if t in breakdown["sentences"]]
    lines += ["", "Power plan readings: " + json.dumps(breakdown.get("power", {}), default=str), "",
              "## What this does not say", "",
              "- The timed number is decision plus stall on one laptop; GL uploads are replayed per round. It is not a frame time.",
              "- Prefetch is reported and does not decide; the total with prefetch is in the table above.",
              "- Synthetic textures; a centre-only visibility test, as in 113. 192 is not edited.", ""]
    report = STATE["dir"] / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    if run_mode == "quick":
        raise Incomplete("quick run: one combination, 36 scored views, 3 timed rounds: the wiring ran; never a verdict")
    bad = [t for t in CFG["tiers"] if not any(r["unit"] == t and math.isfinite(r["ratio_median"]) and
                                              math.isfinite(r["ci_upper"]) for r in rows)]
    if bad or len(rows) != 3:
        raise Incomplete("INCOMPLETE: a tier has no run or a NaN ratio: " + ", ".join(bad or ["row count"]))
    result = GATE_SPEC.evaluate(rows, expected=3)
    return ctx.decide_gate(result, report=_rel(report), note=DECLARED)


# -- stages ---------------------------------------------------------------------------------------------------------------
def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout. Past the timeout the stage is a step failure (ERROR)."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # handed back to the caller unchanged
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        STATE.update(dir=ctx.stage_dir, out=ctx.out, mode=ctx.mode, metrics=ctx.metrics, ctx=ctx)
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        DEADLINE["t"] = time.time() + limit - 15.0  # the tool's process tree is killed before the stage timeout
        return run_timed(name, lambda: body(ctx), limit)
    return Stage(name, fn, doc)


PARAMS = Params(
    full=dict(meshes=list(CFG["meshes"]), budget_share=SHARE, model_seeds=MODEL_SEEDS, fresh_seeds=list(CFG["fresh_seeds"]),
              tool_sha256=CFG["tool_sha256"], timing=dict(TIMING), order_seed=ORDER_SEED, renderer=RENDERER),
    quick=dict(meshes=[CFG["meshes"][0]], budget_share=SHARE, model_seeds=MODEL_SEEDS,
               fresh_seeds=[CFG["fresh_seeds"][0]], tool_sha256=CFG["tool_sha256"], timing=dict(TIMING),
               order_seed=ORDER_SEED, renderer=RENDERER),
)
STAGES = [
    _stage("source", body_source, "pins of idea 192's files and this config; 192's stored inputs present; settings equal"),
    _stage("tool", body_tool, "the tool at its pin (sha256 in the config)"),
    _stage("self_check", body_self_check, "the tool's --self-check with 192's feature values, PlanStepFast toy cases"),
    _stage("parity", body_parity, "plans only: feedback_fast and feedback equal 192's feedback plan; learned equal 192's plans"),
    _stage("timing_coarse", body_timing_coarse, "timed arms on the coarse path (feedback_fast, A/A twin, feedback, oracle, 3 seeds)"),
    _stage("score", body_score, "A/A first; per tier the worst-of-9 pooled ratio of learned over feedback_fast; reported ratios"),
    _stage("summary", body_summary, "gate rows per tier; breakdown table; GateSpec for every tier"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["timing_coarse"])

if __name__ == "__main__":
    PIPE.main()
