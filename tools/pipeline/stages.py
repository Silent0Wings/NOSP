"""The 10 pipeline stages (plan_pipeline_runner_orchestrator.md §1.2).

Each stage is a `Stage` with:
  * `deps`: upstream stages whose outputs it reads (their records must exist);
  * `plan(ctx)`: the fully expanded command lines, the input artifacts, the
    tools (executables / scripts) it invokes and the outputs it will produce;
  * `run(ctx, plan)`: runs the commands, verifies the outputs and their
    fingerprints against the upstream records (defence in depth, golden rule 2)
    and returns a StageOutcome.

Every failure raises StageError(code, message) with the PLAYGROUND_RULES exit
code: 1 integrity / unexpected tool exit, 2 environment (missing tool, mesh,
python). A gate FAIL is not an error: it returns status "gate_fail".
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from manifest import sha256_file

EXIT_PASS = 0
EXIT_ERROR = 1
EXIT_ENV = 2
EXIT_INCOMPLETE = 3
EXIT_FAIL = 4


class StageError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Plan:
    commands: List[List[str]]
    inputs: List[Path]
    tools: List[Path]
    outputs: Dict[str, Path]          # artifact key -> path (file or directory)


@dataclass
class StageOutcome:
    status: str = "ran"               # ran | skipped | gate_fail
    verdict: Optional[str] = None     # PASS / FAIL / LEARNABLE / ... (stage-specific)
    reason: str = ""
    metrics: Dict[str, Any] = field(default_factory=dict)
    stop: bool = False                # stop the pipeline after this stage
    exit_codes: List[int] = field(default_factory=list)


@dataclass
class Context:
    repo: Path
    run_dir: Path
    bin_dir: Path
    python: Path
    views: int
    rays: int
    seed: int
    epochs: int
    radius_scales: str
    families: str
    replay_frames: int
    force_train: bool
    min_headroom_pct: Optional[float]
    artifacts: Dict[str, Path]        # key -> path, filled from upstream records
    log: Callable[[str], None] = print

    def exe(self, name: str) -> Path:
        p = self.bin_dir / (name + (".exe" if sys.platform == "win32" else ""))
        if not p.is_file():
            raise StageError(EXIT_ENV, f"tool not found: {p} (build it: cmake --build build --target {name})")
        return p

    def script(self, rel: str) -> Path:
        p = self.repo / rel
        if not p.is_file():
            raise StageError(EXIT_ENV, f"script not found: {p}")
        return p

    def art(self, key: str) -> Path:
        if key not in self.artifacts:
            raise StageError(EXIT_INCOMPLETE, f"missing upstream artifact '{key}'")
        return self.artifacts[key]

    def training_tools(self) -> List[Path]:
        """Every module the training stages can import (tool-sha-in-fingerprint)."""
        root = self.repo / "tools" / "training"
        return sorted(list(root.glob("*.py")) + list((root / "configs").glob("*.yaml")))


def run_cmd(ctx: Context, cmd: Sequence[str], log_name: str, ok_codes: Sequence[int] = (0,)) -> int:
    """Run one command as an argument list (never a shell string), tee it to a log."""
    log_path = ctx.run_dir / "logs" / log_name
    log_path.parent.mkdir(parents=True, exist_ok=True)
    ctx.log("  $ " + subprocess.list2cmdline([str(c) for c in cmd]))
    with open(log_path, "w", encoding="utf-8", errors="replace") as log:
        log.write(subprocess.list2cmdline([str(c) for c in cmd]) + "\n")
        log.flush()
        proc = subprocess.run([str(c) for c in cmd], cwd=str(ctx.repo), stdout=log, stderr=subprocess.STDOUT)
    if proc.returncode not in ok_codes:
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]
        raise StageError(EXIT_ERROR, f"{Path(str(cmd[0])).name} exited {proc.returncode} "
                                     f"(log {log_path}):\n    " + "\n    ".join(tail))
    return proc.returncode


def fresh(*paths: Path) -> None:
    """Remove a stage's previous outputs before it re-runs (no stale artefact survives)."""
    for p in paths:
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()


def orbit_args(ctx: Context) -> List[str]:
    a = ["--views", str(ctx.views), "--seed", str(ctx.seed)]
    if ctx.radius_scales:
        a += ["--radius-scales", ctx.radius_scales]
    return a


# ---------------------------------------------------------------------------
# 1 verify-mesh
# ---------------------------------------------------------------------------
def bunny_sha(repo: Path) -> str:
    text = (repo / "include" / "nosp" / "render" / "MeshAsset.hpp").read_text(encoding="utf-8")
    m = re.search(r'kBunnyAssetSha256\s*=\s*"([0-9a-f]{64})"', text)
    if not m:
        raise StageError(EXIT_ENV, "kBunnyAssetSha256 not found in MeshAsset.hpp")
    return m.group(1)


def plan_verify_mesh(ctx: Context) -> Plan:
    exe = ctx.exe("nosp_datagen")
    mesh = ctx.repo / "external" / "3d" / "bunny.obj.txt"
    return Plan([[str(exe), "--check-mesh"]], [mesh], [exe], {"mesh_json": ctx.run_dir / "mesh.json"})


def run_verify_mesh(ctx: Context, plan: Plan) -> StageOutcome:
    code = run_cmd(ctx, plan.commands[0], "verify-mesh.log")
    text = (ctx.run_dir / "logs" / "verify-mesh.log").read_text(encoding="utf-8", errors="replace")
    fields = dict(re.findall(r"^(\w+)\s{2,}(.+)$", text, flags=re.M))
    mesh_path = Path(fields.get("mesh", "").strip())
    if not mesh_path.is_file():
        raise StageError(EXIT_ENV, f"--check-mesh printed no readable mesh path: {mesh_path}")
    sha = sha256_file(mesh_path)
    want = bunny_sha(ctx.repo)
    if sha != want:
        raise StageError(EXIT_ERROR, f"mesh sha256 {sha} != kBunnyAssetSha256 {want}")
    info = {"path": mesh_path.as_posix(), "sha256": sha, "triangles": int(fields.get("triangles", "0")),
            "vertices": int(fields.get("vertices", "0")), "aabb_min": fields.get("aabb", "").strip()}
    plan.outputs["mesh_json"].write_text(json.dumps(info, indent=2), encoding="utf-8")
    return StageOutcome(verdict="OK", metrics={"triangles": info["triangles"], "sha256": sha}, exit_codes=[code])


def mesh_info(ctx: Context) -> Dict[str, Any]:
    return json.loads(ctx.art("mesh_json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 2 orbit
# ---------------------------------------------------------------------------
def plan_orbit(ctx: Context) -> Plan:
    exe = ctx.exe("nosp_datagen")
    out = ctx.run_dir / "poses.csv"
    return Plan([[str(exe), "--dump-poses", str(out)] + orbit_args(ctx)], [ctx.art("mesh_json")], [exe],
                {"poses": out})


def read_poses(path: Path) -> tuple[Dict[str, str], List[List[float]]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    header = dict(kv.split("=", 1) for kv in lines[0].lstrip("# ").split(" ") if "=" in kv)
    rows = [list(map(float, r)) for r in csv.reader(lines[2:])]
    return header, rows


def run_orbit(ctx: Context, plan: Plan) -> StageOutcome:
    fresh(plan.outputs["poses"])
    code = run_cmd(ctx, plan.commands[0], "orbit.log")
    header, rows = read_poses(plan.outputs["poses"])
    shells = len(ctx.radius_scales.split(",")) if ctx.radius_scales else 1
    want = ctx.views * shells
    if len(rows) != want or int(header.get("poses", "-1")) != want:
        raise StageError(EXIT_ERROR, f"poses.csv has {len(rows)} poses, expected {want}")
    if header.get("mesh_sha256") != mesh_info(ctx)["sha256"]:
        raise StageError(EXIT_ERROR, "poses.csv was generated on a different mesh than verify-mesh recorded")
    return StageOutcome(verdict="OK", exit_codes=[code],
                        metrics={"poses": len(rows), "min_nn_raw_deg": float(header.get("min_nn_raw_deg", 0)),
                                 "min_nn_relaxed_deg": float(header.get("min_nn_relaxed_deg", 0))})


# ---------------------------------------------------------------------------
# 3 collect
# ---------------------------------------------------------------------------
def plan_collect(ctx: Context) -> Plan:
    exe = ctx.exe("nosp_datagen")
    ds = ctx.run_dir / "dataset.nospds"
    cmd = [str(exe), "--out", str(ds), "--rays", str(ctx.rays)] + orbit_args(ctx)
    outputs = {"dataset": ds, "provenance": Path(str(ds) + ".provenance.json")}
    if ctx.families:
        cmd += ["--families", ctx.families]
        outputs["nospfam"] = Path(str(ds) + ".nospfam")
    return Plan([cmd], [ctx.art("mesh_json"), ctx.art("poses")], [exe], outputs)


def run_collect(ctx: Context, plan: Plan) -> StageOutcome:
    ds = plan.outputs["dataset"]
    fresh(ds, Path(str(ds) + ".ckpt"), plan.outputs["provenance"], Path(str(ds) + ".nospfam"))
    code = run_cmd(ctx, plan.commands[0], "collect.log")
    prov = json.loads(plan.outputs["provenance"].read_text(encoding="utf-8"))
    if prov.get("mesh_sha256") != mesh_info(ctx)["sha256"]:
        raise StageError(EXIT_ERROR, "dataset provenance mesh_sha256 differs from verify-mesh's sha")
    # Defence in depth: the dataset's camera positions are the orbit stage's poses, bit for bit.
    sys.path.insert(0, str(ctx.repo / "tools" / "training"))
    import numpy as np  # noqa: E402  (venv; the training stages need it anyway)
    from nosp_schema import load_nosp_dataset  # noqa: E402
    _, recs = load_nosp_dataset(ds)
    _, poses = read_poses(ctx.art("poses"))
    pos = np.stack([recs["pose"]["posX"], recs["pose"]["posY"], recs["pose"]["posZ"]], axis=1)
    want = np.array([[p[1], p[2], p[3]] for p in poses], dtype=np.float32)
    if pos.shape != want.shape or not np.array_equal(pos.astype(np.float32), want):
        raise StageError(EXIT_ERROR, f"dataset camera positions differ from poses.csv ({pos.shape} vs {want.shape})")
    return StageOutcome(verdict="OK", exit_codes=[code], metrics={"records": int(len(recs))})


# ---------------------------------------------------------------------------
# 4 audit-headroom
# ---------------------------------------------------------------------------
def plan_audit(ctx: Context) -> Plan:
    exe = ctx.exe("nosp_headroom_audit")
    prefix = ctx.run_dir / "audit"
    cmd = [str(exe), "--dataset", str(ctx.art("dataset")), "--out", str(prefix)]
    if ctx.min_headroom_pct is not None:
        cmd += ["--min-headroom-pct", repr(float(ctx.min_headroom_pct))]
    return Plan([cmd],
                [ctx.art("dataset")], [exe], {"audit_md": Path(str(prefix) + ".md"),
                                              "audit_csv": Path(str(prefix) + ".csv")})


def run_audit(ctx: Context, plan: Plan) -> StageOutcome:
    fresh(*plan.outputs.values())
    code = run_cmd(ctx, plan.commands[0], "audit-headroom.log", ok_codes=(0, 5))
    if code == 0:
        return StageOutcome(verdict="LEARNABLE", exit_codes=[code])
    if ctx.force_train:
        return StageOutcome(verdict="NOTHING TO LEARN", exit_codes=[code],
                            reason="NOTHING TO LEARN overridden by --force-train (recorded override)",
                            metrics={"force_train_override": True})
    return StageOutcome(status="gate_fail", verdict="NOTHING TO LEARN", exit_codes=[code], stop=True,
                        reason="nosp_headroom_audit exit 5: the pipeline stops before train "
                               "(pass --force-train to override)")


# ---------------------------------------------------------------------------
# 5 compare-families
# ---------------------------------------------------------------------------
def plan_compare(ctx: Context) -> Plan:
    exe = ctx.exe("nosp_family_compare")
    out = ctx.run_dir / "families.md"
    mesh = Path(mesh_info(ctx)["path"])
    inputs = [ctx.art("dataset"), ctx.art("mesh_json")]
    if "nospfam" in ctx.artifacts:
        inputs.append(ctx.art("nospfam"))
    return Plan([[str(exe), "--dataset", str(ctx.art("dataset")), "--mesh", str(mesh), "--out", str(out)]],
                inputs, [exe], {"families_md": out})


def run_compare(ctx: Context, plan: Plan) -> StageOutcome:
    if "nospfam" not in ctx.artifacts:
        plan.outputs.clear()
        return StageOutcome(status="skipped", reason="no extra families collected (--families empty): "
                                                     "nosp_family_compare needs PATH.nospfam")
    fresh(plan.outputs["families_md"])
    try:
        code = run_cmd(ctx, plan.commands[0], "compare-families.log")
    except StageError as e:
        raise StageError(EXIT_ERROR, f"compare-families: {e} (exit 4 = a per-view winner violates the guard)")
    return StageOutcome(verdict="OK", exit_codes=[code])


# ---------------------------------------------------------------------------
# 6 train (model1_generalizer, both splits)
# ---------------------------------------------------------------------------
STRATEGIES = ("interleaved", "cap_holdout")


def plan_train(ctx: Context) -> Plan:
    script = ctx.script("tools/training/model1_generalizer.py")
    cmds, outs = [], {}
    for st in STRATEGIES:
        d = ctx.run_dir / "train" / st
        cmds.append([str(ctx.python), str(script), "--dataset", str(ctx.art("dataset")), "--epochs",
                     str(ctx.epochs), "--seed", str(ctx.seed), "--strategy", st, "--out-dir", str(d)])
        outs[f"run_{st}"] = d
    return Plan(cmds, [ctx.art("dataset")], [ctx.python] + ctx.training_tools(), outs)


def run_dir_of(base: Path) -> Path:
    runs = [p for p in base.iterdir() if p.is_dir() and (p / "manifest.json").is_file()]
    if len(runs) != 1:
        raise StageError(EXIT_ERROR, f"{base}: expected exactly one run directory, found {len(runs)}")
    return runs[0]


def run_train(ctx: Context, plan: Plan) -> StageOutcome:
    ds_sha = sha256_file(ctx.art("dataset"))
    codes, metrics = [], {}
    for st, cmd in zip(STRATEGIES, plan.commands):
        base = plan.outputs[f"run_{st}"]
        fresh(base)
        base.mkdir(parents=True)
        codes.append(run_cmd(ctx, cmd, f"train-{st}.log"))
        rd = run_dir_of(base)
        man = json.loads((rd / "manifest.json").read_text(encoding="utf-8"))
        got = (man.get("dataset") or {}).get("sha256")
        if got != ds_sha:
            raise StageError(EXIT_ERROR, f"train/{st}: run manifest dataset sha {got} != collect's {ds_sha} "
                                         "(fingerprint break between stages)")
        plan.outputs[f"run_{st}"] = rd
        metrics[f"run_{st}"] = rd.as_posix()
    return StageOutcome(verdict="OK", exit_codes=codes, metrics=metrics)


# ---------------------------------------------------------------------------
# 7 export (the deployable ONNX: train_model1.py trains and stamps it)
# ---------------------------------------------------------------------------
def plan_export(ctx: Context) -> Plan:
    script = ctx.script("tools/training/train_model1.py")
    onnx_path = ctx.run_dir / "model1.onnx"
    pt = ctx.run_dir / "model1.pt"
    return Plan([[str(ctx.python), str(script), "--dataset", str(ctx.art("dataset")), "--epochs", str(ctx.epochs),
                  "--out-pt", str(pt), "--out-onnx", str(onnx_path)]],
                [ctx.art("dataset")], [ctx.python] + ctx.training_tools(), {"onnx": onnx_path, "pt": pt})


def run_export(ctx: Context, plan: Plan) -> StageOutcome:
    fresh(*plan.outputs.values())
    code = run_cmd(ctx, plan.commands[0], "export.log")
    probe = ("import json,sys,onnx; m=onnx.load(sys.argv[1]); "
             "print(json.dumps({p.key: p.value for p in m.metadata_props}))")
    out = subprocess.run([str(ctx.python), "-c", probe, str(plan.outputs["onnx"])], capture_output=True, text=True)
    if out.returncode != 0:
        raise StageError(EXIT_ERROR, f"cannot read ONNX metadata: {out.stderr.strip()[-300:]}")
    meta = json.loads(out.stdout)
    ds_sha = sha256_file(ctx.art("dataset"))
    if meta.get("nosp.dataset_sha256") != ds_sha:
        raise StageError(EXIT_ERROR, f"model1.onnx nosp.dataset_sha256 {meta.get('nosp.dataset_sha256')} "
                                     f"!= collect's {ds_sha}")
    return StageOutcome(verdict="OK", exit_codes=[code],
                        metrics={"pose_features": meta.get("nosp.pose_features", "")})


# ---------------------------------------------------------------------------
# 8 predict
# ---------------------------------------------------------------------------
def plan_predict(ctx: Context) -> Plan:
    script = ctx.script("tools/training/export_predictions.py")
    outdir = ctx.run_dir / "predictions"
    ri, rc = ctx.art("run_interleaved"), ctx.art("run_cap_holdout")
    return Plan([[str(ctx.python), str(script), "--dataset", str(ctx.art("dataset")), "--run-interleaved", str(ri),
                  "--run-cap", str(rc), "--outdir", str(outdir)]],
                [ctx.art("dataset"), ri, rc], [ctx.python] + ctx.training_tools(),
                {f"pred_{st}": outdir / f"m2_predictions_{st}.csv" for st in STRATEGIES})


def run_predict(ctx: Context, plan: Plan) -> StageOutcome:
    fresh(*plan.outputs.values())
    code = run_cmd(ctx, plan.commands[0], "predict.log")
    ds_sha = sha256_file(ctx.art("dataset"))
    for st in STRATEGIES:
        text = plan.outputs[f"pred_{st}"].read_text(encoding="utf-8")
        train = re.search(r"train_dataset_sha256=([0-9a-f]*)", text)
        ev = re.search(r"eval_dataset_sha256=([0-9a-f]*)", text)
        if not (train and ev and train.group(1) == ds_sha and ev.group(1) == ds_sha):
            raise StageError(EXIT_ERROR, f"predictions_{st}: header shas do not both equal collect's {ds_sha}")
    return StageOutcome(verdict="OK", exit_codes=[code])


# ---------------------------------------------------------------------------
# 9 eval
# ---------------------------------------------------------------------------
def plan_eval(ctx: Context) -> Plan:
    exe = ctx.exe("nosp_eval")
    cmds, outs, inputs = [], {}, [ctx.art("dataset")]
    for st in STRATEGIES:
        p = ctx.art(f"pred_{st}")
        inputs.append(p)
        out = ctx.run_dir / f"m2_gate_{st}.md"
        cmds.append([str(exe), "--dataset", str(ctx.art("dataset")), "--predictions", str(p), "--out", str(out),
                     "--split-name", st])
        outs[f"gate_{st}"] = out
    return Plan(cmds, inputs, [exe], outs)


def run_eval(ctx: Context, plan: Plan) -> StageOutcome:
    fresh(*plan.outputs.values())
    codes, verdicts = [], {}
    for st, cmd in zip(STRATEGIES, plan.commands):
        try:
            c = run_cmd(ctx, cmd, f"eval-{st}.log", ok_codes=(0, 1))
        except StageError as e:
            raise StageError(EXIT_ERROR, f"eval/{st}: {e} (exit 4 = predictions not bound to the dataset)")
        codes.append(c)
        verdicts[st] = "PASS" if c == 0 else "FAIL"
    passed = all(v == "PASS" for v in verdicts.values())
    return StageOutcome(status="ran" if passed else "gate_fail", verdict="PASS" if passed else "FAIL",
                        exit_codes=codes, metrics={"verdicts": verdicts},
                        reason="" if passed else "the M2 gate failed (a valid outcome, recorded; pipeline exit 4)")


# ---------------------------------------------------------------------------
# 10 runtime-replay
# ---------------------------------------------------------------------------
def plan_replay(ctx: Context) -> Plan:
    exe = ctx.exe("nosp_runtime_replay")
    prefix = ctx.run_dir / "replay"
    return Plan([[str(exe), "--model", str(ctx.art("onnx")), "--out", str(prefix), "--frames",
                  str(ctx.replay_frames), "--rays", str(ctx.rays)]],
                [ctx.art("onnx")], [exe], {"replay_md": Path(str(prefix) + ".md"),
                                           "replay_static": Path(str(prefix) + "_static.csv")})


def run_replay(ctx: Context, plan: Plan) -> StageOutcome:
    fresh(*plan.outputs.values())
    code = run_cmd(ctx, plan.commands[0], "runtime-replay.log")
    with open(plan.outputs["replay_static"], encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise StageError(EXIT_ERROR, "replay_static.csv has no telemetry rows")
    # Gate: a static camera never re-infers. Frame 0 is the cold start (the first
    # tree must be predicted), so the plan's "0 inferences" means none AFTER it.
    inferences = sum(int(r["inference_ran"]) for r in rows)
    after_first = sum(int(r["inference_ran"]) for r in rows if int(r["frame"]) > 0)
    ok = after_first == 0
    return StageOutcome(status="ran" if ok else "gate_fail", verdict="PASS" if ok else "FAIL", exit_codes=[code],
                        metrics={"static_frames": len(rows), "static_inferences": inferences,
                                 "static_inferences_after_frame0": after_first},
                        reason="" if ok else f"{after_first} inferences after frame 0 on the static path (gate: 0)")


@dataclass
class Stage:
    name: str
    deps: Sequence[str]
    plan: Callable[[Context], Plan]
    run: Callable[[Context, Plan], StageOutcome]


STAGES: List[Stage] = [
    Stage("verify-mesh", (), plan_verify_mesh, run_verify_mesh),
    Stage("orbit", ("verify-mesh",), plan_orbit, run_orbit),
    Stage("collect", ("verify-mesh", "orbit"), plan_collect, run_collect),
    Stage("audit-headroom", ("collect",), plan_audit, run_audit),
    Stage("compare-families", ("verify-mesh", "collect"), plan_compare, run_compare),
    Stage("train", ("collect", "audit-headroom"), plan_train, run_train),
    Stage("export", ("collect", "audit-headroom"), plan_export, run_export),
    Stage("predict", ("collect", "train"), plan_predict, run_predict),
    Stage("eval", ("collect", "predict"), plan_eval, run_eval),
    Stage("runtime-replay", ("export",), plan_replay, run_replay),
]
STAGE_NAMES = [s.name for s in STAGES]
