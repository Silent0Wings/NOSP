"""
Idea 179: curved occlusion field on large meshes (a variant of idea 27; idea 27 is not edited, its FAIL stays).

Per camera position a curved "draw / skip" surface scores every unit (64 triangles) of a mesh. The model is an ATLAS of
per-view weight sets: the 3 nearest anchor views are blended for the camera and the coefficients follow in closed form.
Training is on the GPU (CUDA only), scoring is one GPU compute pass, and the result is judged on whole frame time.

GATE (option A, CONFIRMED by the owner 2026-11-24; configs/gate.yaml): PASS when arm `field` is faster than the whole-mesh
draw on at least 8 of the 12 large-mesh units (worst of 3 seeds, median over the held-out views below 1 and the 95 %
bootstrap upper end below 1, every cost inside the frame). Winner 145's table is reported beside it on the 9 tier
meshes, not gated. bunny and dragon_res4 are reported only (the stated limitation). Holes are reported only.

Stages (the pipeline engine of playground/_shared):

    source     the pins; the meshes; idea 101's rig, unit and held-out rows of the tier meshes; winner 145's tables
    tool       the native tool at its pin; its self-check; the renderer; the units of every mesh; the view files;
               pictures of the whole-mesh arms on every mesh (the A/A twin must draw the same pixels)
    estimate   full: the minutes of the run from the quick run's measured rates; above 180 minutes the run is refused
    labels     exact labels on the GPU (unit-id picture): training views and held-out views of every mesh
    headroom   EARLY STOP 1 and 2, no timing: per-view curved fit against the planar cut and against the nearest-view
               stored mask, at the same hide budget, on the held-out views (idea 27's G1c on large meshes)
    train      per mesh and seed, on CUDA: the atlas (all anchors at once), one_set, hyper, the D sweep, the stored
               mask; the threshold on validation views; held-out skipped share and holes; the data density check
    check      every model on the GPU against the CPU reference (0 differing units); pictures of every arm
    probe      EARLY STOP 3, timed, short: an uncached rescoring at the smallest D against the whole-mesh draw
    timing     per mesh and seed: every arm in shuffled rounds (5 warm-up, 20 timed), GPU timer queries
    score      ratios per held-out view; the gate's cells; the A/A control; the table; what is drawn; holes
    summary    gate_summary.md, reported_arms.json, breakdown.json and the gate's decision (full)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

A quick run (dragon_res3 and T100k_1, 256 training views, 12 held-out views, seed 1337) checks the wiring and measures the
rates for the full run's estimate; it is never a result and ends INCOMPLETE (EARLY STOP 4 is read from it).
An early stop ends the run INCOMPLETE with its reason and waits for the owner (configs/gate.yaml owner_go_after_early_stop).
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import yaml

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# The GPU tool needs the discrete GPU (the flow checks the renderer is the RTX 3080).
os.environ.setdefault("NvOptimusEnablement", "1")
os.environ.setdefault("AmdPowerXpressRequestHighPerformance", "1")

import flow_common as fc  # type: ignore # noqa: E402
import field_core as FC  # noqa: E402
import flow_math as F  # noqa: E402
import headroom as H  # noqa: E402
import stored_mask as SM  # noqa: E402
import table_export as TE  # noqa: E402
import reported_arms as RA  # type: ignore # noqa: E402
import breakdown as BD  # type: ignore # noqa: E402
import pictures as PIC  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from guard_report import GuardReport  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

GATE: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
CFG: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "field.yaml").read_text(encoding="utf-8"))
PINS: Dict[str, Any] = json.loads((IDEA / "configs" / "pins.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
GATED, BASE, AA_ARM = GATE["gated_arm"], GATE["baseline_arm"], GATE["aa_arm"]
LARGE: List[str] = list(GATE["large_meshes"])
SMALL: List[str] = list(GATE["small_meshes"])
TIER: List[str] = list(GATE["tier_meshes"])
SEEDS: List[int] = [int(s) for s in GATE["seeds"]]
RENDERER = GATE["renderer_required"]
STOP = GATE["early_stop"]
OWNER_GO = bool(GATE.get("owner_go_after_early_stop", False))
LIMIT_MIN = float(GATE["estimate_limit_minutes"])
QUICK_RATES = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "quick_rates.json"
TABLE_ARM, MASK_ARM = GATE["reported"]["table_arm"], GATE["reported"]["mask_arm"]

if GATE.get("status") != "CONFIRMED":
    raise SystemExit("configs/gate.yaml is not CONFIRMED: the flow does not run on a proposed gate")

# The gate: one verdict unit per large mesh; at least 8 of the 12 must pass (median and 95 % upper end below 1, worst seed).
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=int(GATE["at_least"]), unit=GATE["unit"],
    criteria=(Criterion("med_whole", "<", 1.0), Criterion("hi_whole", "<", 1.0)),
    quantifier_phrase=GATE["quantifier_phrase"], min_units=len(LARGE), model_scored=bool(GATE["model_scored"]),
    baseline="the whole-mesh draw (one draw call, hardware back-face culling), same tool, same rounds, every cost inside",
    min_views_full=int(GATE["min_views_full"]), min_seeds_full=len(SEEDS),
    notes="option A, confirmed by the owner 2026-11-24: field faster than the whole-mesh draw on at least 8 of the 12 "
          "large meshes, worst of 3 seeds, upper end below 1; winner 145's table reported on the 9 tier meshes, not gated; "
          "bunny and dragon_res4 reported only; holes reported only.")


def guarded(fn):
    """A ValueError from a pure rule ends the stage as StepFailed, so the run writes a verdict, not a traceback."""
    def run(ctx: Context):
        try:
            return fn(ctx)
        except ValueError as exc:
            raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
    return run


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _pin_check(pins: Dict[str, str]) -> None:
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            problems.append(f"{rel} is not pinned")
        elif not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed")
    if problems:
        raise fc.StepFailed("pinned inputs changed or are missing: " + "; ".join(problems[:8]))


def _lines_with(text: str, prefix: str) -> List[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip().startswith(prefix)]


def _kv(line: str) -> Dict[str, str]:
    """The key=value fields of a tool line (the first token is the line's tag)."""
    out: Dict[str, str] = {}
    for tok in line.split()[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def _tool_json(proc: Any) -> Dict[str, Any]:
    """The one JSON line the tool prints on stdout for info and labels."""
    for line in reversed((proc.stdout or "").splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    raise fc.StepFailed("the tool printed no result line")


def _stop(ctx: Context, reason: Optional[str], name: str) -> Optional[str]:
    """An early stop: full mode ends INCOMPLETE with the reason unless the owner's switch is on. Quick: reported only."""
    if reason is None:
        return None
    text = f"EARLY STOP ({name}): {reason}"
    print("  " + text)
    if ctx.mode == "full" and not OWNER_GO:
        raise Incomplete(text + "; waits for the owner (rest the idea, or set owner_go_after_early_stop: true in "
                                "configs/gate.yaml to go on as measurement only)")
    return text


def _mesh_set(m: str) -> str:
    return "large" if m in LARGE else "small"


def _tool_mesh_args(info: Dict[str, Any], table: bool = False) -> List[str]:
    args = ["--mesh", str(fc.REPO / info["path"]), "--cluster", str(int(CFG["cluster"])),
            "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
            "--zone-deg", str(CFG["zone_deg"]), "--shells-per-octave", str(CFG["shells_per_octave"]),
            "--score-pass", str(CFG["score_pass"])]
    if table:
        args += ["--max-group", str(int(CFG["max_group"])),
                 "--table-rig", ",".join(f"{float(v):.9g}" for v in info["table_rig"]),
                 "--table-unit", f"{float(info['table_unit']):.9g}"]
    return args


def _views_args(ctx: Context, info: Dict[str, Any], which: str) -> List[str]:
    args = ["--poses", str(ctx.root / info[f"{which}_csv"]) if not Path(info[f"{which}_csv"]).is_absolute()
            else info[f"{which}_csv"]]
    if info.get(f"{which}_rows"):
        args += ["--rows", str(ctx.root / info[f"{which}_rows"])]
    return args


def _held_eyes(ctx: Context, info: Dict[str, Any]) -> np.ndarray:
    csv_path = Path(info["held_csv"])
    csv_path = csv_path if csv_path.is_absolute() else ctx.root / csv_path
    rows = None
    if info.get("held_rows"):
        rows = [int(x) for x in (ctx.root / info["held_rows"]).read_text(encoding="utf-8").split()]
    return FC.read_views_csv(csv_path, rows)


def _model_path(ctx: Context, mesh: str, seed: int, model: str) -> Path:
    """Model, mask and table files end in .bin: the repo ignores heavy run data by that suffix."""
    if model == "table":
        return ctx.root / ctx.out["tables"][mesh][str(seed)]
    name = {"mask": "mask.x179m.bin"}.get(model, f"{model}.x179f.bin")
    return ctx.root / ctx.out["models"][mesh][str(seed)]["dir"] / name


def _arms_for(ctx: Context, mesh: str, seed: int) -> List[Tuple[str, str]]:
    """The arms of one timing run as (name, tool spec). An arm whose model this run did not train is left out
    (the D sweep outside the first seed, the table arm outside the tier meshes)."""
    out: List[Tuple[str, str]] = []
    trained = ctx.out["models"][mesh][str(seed)]["files"]
    for name, a in CFG["arms"].items():
        if a.get("meshes") == "tier" and mesh not in TIER:
            continue
        if a.get("seeds") == "first" and seed != ctx.p["seeds"][0]:
            continue
        model = a.get("model")
        if model is None:
            out.append((name, f"{name}={a['kind']}"))
            continue
        if model != "table" and model not in trained:
            continue
        out.append((name, f"{name}={a['kind']}:{_model_path(ctx, mesh, seed, model)}"))
    return out


def _read_samples(path: Path) -> Dict[str, Any]:
    """The meta lines and the timed rows of one tool samples CSV."""
    meta: Dict[str, str] = {}
    arms: Dict[str, Dict[str, str]] = {}
    body = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# arm "):
            arms[line.split()[2]] = _kv(line[2:])
        elif line.startswith("#"):
            if "=" in line:
                k, v = line[1:].split("=", 1)
                meta[k.strip()] = v.strip()
        else:
            body.append(line)
    return {"meta": meta, "arms": arms, "rows": list(csv.DictReader(body))}


def _per_view_frame(rows: List[Dict[str, str]]) -> Dict[str, Dict[str, float]]:
    """arm -> view -> the median over the timed rounds of the frame time (ns)."""
    acc: Dict[str, Dict[str, List[float]]] = {}
    for r in rows:
        acc.setdefault(r["arm"], {}).setdefault(r["view"], []).append(float(r["frame_ns"]))
    return {arm: {v: F.median(vals) for v, vals in views.items()} for arm, views in acc.items()}


def _read_stats(path: Path) -> Dict[str, Dict[str, float]]:
    """arm -> the sums of the stats pass over the views of a run."""
    out: Dict[str, Dict[str, float]] = {}
    for row in csv.DictReader(path.read_text(encoding="utf-8").splitlines()):
        a = out.setdefault(row["arm"], {k: 0.0 for k in row if k not in ("view", "arm")})
        for k in a:
            a[k] += float(row[k])
    return out


# -- stages ---------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(PINS["pins"])
        state = json.loads((fc.REPO / CFG["idea101_state"]).read_text(encoding="utf-8"))
        rec101 = state["stages"]["source"]["outputs"]["meshes"]
        meshes: Dict[str, Any] = {}
        for m in ctx.p["meshes"]:
            spec = CFG["meshes"][m]
            if not (fc.REPO / spec["path"]).is_file():
                raise fc.StepFailed(f"mesh {m} is missing: {spec['path']}")
            info: Dict[str, Any] = {"path": spec["path"], "set": _mesh_set(m), "tier": m in TIER, "fovy": float(CFG["fovy"])}
            if spec["source"] == "idea101":
                e = rec101[m]
                rows = [int(v) for v in e["cap_far_rows"]]
                n = min(int(ctx.p["held_views"]), len(rows))
                pick = np.linspace(0, len(rows) - 1, n).round().astype(int).tolist()
                info.update(table_rig=[float(v) for v in e["rig_centre"]], table_unit=float(e["unit_radius"]),
                            view_centre=[float(v) for v in e["rig_centre"]], fovy=float(e["fovy"]),
                            shell_distances=[float(v) for v in e["distances"]],
                            held_csv=(fc.REPO / CFG["idea95_root"] / "05_costs" / m / "poses.csv").as_posix(),
                            held_pick=[rows[i] for i in pick])
            meshes[m] = info
        # Winner 145's tables (idea 132's answers), one per tier mesh and seed; numpy check against idea 145's rows.
        tables: Dict[str, Dict[str, str]] = {}
        checks = []
        for m in ctx.p["meshes"]:
            if m not in TIER:
                continue
            tables[m] = {}
            for seed in ctx.p["seeds"]:
                tables[m][str(seed)] = _rel(ctx, TE.export(m, seed, ctx.stage_dir / "tables"))
                res = TE.check(m, seed)
                checks.append(res)
                if res["rows_differing_idea145"]:
                    raise fc.StepFailed(f"table {m} seed {seed} differs from idea 145's rows: {json.dumps(res)}")
        (ctx.stage_dir / "table_checks.json").write_text(json.dumps(checks, indent=1), encoding="utf-8")
        print(f"  {len(meshes)} mesh(es), {len(checks)} table(s) exported and checked, {len(PINS['pins'])} pins hold")
        return {"meshes": meshes, "tables": tables, "pins_checked": len(PINS["pins"])}
    return Stage("source", guarded(fn), "the pins; the meshes; idea 101's rig and held-out rows; winner 145's tables")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if fc.sha256_file(TOOL) != PINS["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {PINS['tool_sha256']}")
        proc = fc.run([TOOL, "--mode", "selfcheck"], cwd=fc.REPO, log=ctx.stage_dir / "self_check.log")
        text = proc.stdout + proc.stderr
        result = _lines_with(text, "SELFCHECK_RESULT")
        if len(result) != 1 or int(_kv(result[0])["failures"]) != 0:
            raise fc.StepFailed(f"the tool's self-check did not read 0 failures: {result}")
        if RENDERER not in text:
            raise Incomplete(f"the renderer is not the {RENDERER} (the gate needs it)")
        meshes = dict(ctx.out["meshes"])
        views_dir = ctx.stage_dir / "views"
        pictures: List[Path] = []
        shot_lines: List[str] = []
        for k, (m, info) in enumerate(meshes.items()):
            info = dict(info)
            base = ["--mesh", str(fc.REPO / info["path"]), "--cluster", str(int(CFG["cluster"]))]
            rec = _tool_json(fc.run([TOOL, "--mode", "info", *base], cwd=fc.REPO, log=ctx.stage_dir / "info" / f"{m}.log"))
            # The field's frame is the mesh bounds (idea 27's frame): centre and bounding radius, as the tool reads them.
            info.update(triangles=int(rec["triangles"]), units=int(rec["units"]), rig=[float(v) for v in rec["centre"]],
                        unit=float(rec["radius"]))
            if "shell_distances" not in info:
                # No recorded rig: the cameras orbit the bounds centre at shells that keep the whole mesh in view.
                info.update(view_centre=info["rig"], shell_distances=[float(s) * info["unit"] for s in CFG["shells_units"]])
            # The view files. Training: a seeded sphere over the distance shells. Held-out: idea 149's rows of idea 95's
            # poses for a tier mesh, else 36 directions x 3 shells with their own seed.
            train = FC.split_shell_views(int(ctx.p["train_views"]), info["shell_distances"], info["view_centre"], 1.0,
                                         int(CFG["view_seed"]) + 100 * k)
            info["train_csv"] = _rel(ctx, FC.write_views_csv(views_dir / f"{m}_train.csv", train, info["view_centre"],
                                                             info["fovy"]))
            if "held_pick" in info:
                rows_file = views_dir / f"{m}_held_rows.txt"
                rows_file.write_text("".join(f"{v}\n" for v in info["held_pick"]), encoding="utf-8")
                info["held_rows"] = _rel(ctx, rows_file)
            else:
                held = FC.split_shell_views(int(ctx.p["held_views"]), info["shell_distances"], info["view_centre"], 1.0,
                                            int(CFG["held_view_seed"]) + 100 * k)
                info["held_csv"] = _rel(ctx, FC.write_views_csv(views_dir / f"{m}_held.csv", held, info["view_centre"],
                                                                info["fovy"]))
            # No training view may sit on a held-out view (the nearest pair is reported in degrees).
            to, tr = FC.view_terms(train, info["rig"], info["unit"])
            ho, hr = FC.view_terms(_held_eyes(ctx, info), info["rig"], info["unit"])
            same = np.abs(hr[:, None] - tr[None, :]) < 0.05
            ang = np.degrees(np.arccos(np.clip(ho @ to.T, -1.0, 1.0)))
            info["nearest_train_deg_min"] = float(np.where(same, ang, 360.0).min())
            if info["nearest_train_deg_min"] < 0.05:
                raise fc.StepFailed(f"{m}: a training view coincides with a held-out view; change view_seed")
            # Pictures of the whole-mesh arms: the twin and the OBJ-order arm must draw the pixels of `whole`.
            prefix = ctx.root / PIC.PICS_DIR / f"{m}_whole"
            prefix.parent.mkdir(parents=True, exist_ok=True)
            shot = fc.run([TOOL, "--mode", "shots", *_tool_mesh_args(info), *_views_args(ctx, info, "held"),
                           "--arm", "whole=whole", "--arm", "whole_b=whole", "--arm", "whole_orig=whole_orig",
                           "--arm", "whole_mdi=whole_mdi", "--out", prefix], cwd=fc.REPO, log=ctx.stage_dir / "shots" / f"{m}.log")
            for ln in _lines_with(shot.stdout, "SHOT"):
                kv = _kv(ln)
                shot_lines.append(f"{m} {ln}")
                if int(kv["differing_px"]) != 0 or int(kv["covered_px"]) < 100:
                    raise fc.StepFailed(f"{m}: the whole-mesh arms do not draw the same picture: {ln}")
                pictures.append(Path(kv["file"]))
            meshes[m] = info
        PIC.write_pictures(ctx.root, True, "idea 179 flow: the tool's own pictures (--mode shots)",
                           [PIC.picture_entry(ctx.root, p, PIC.HOW_OWN, "tool stage: whole-mesh arms") for p in pictures])
        (ctx.stage_dir / "shots.txt").write_text("\n".join(shot_lines) + "\n", encoding="utf-8")
        print("  units: " + ", ".join(f"{m} {i['units']} ({i['triangles']} triangles)" for m, i in meshes.items()))
        return {"meshes": meshes, "tool": CFG["tool"], "tool_sha256": PINS["tool_sha256"],
                "self_check": _rel(ctx, ctx.stage_dir / "self_check.log"), "pictures_whole": len(pictures)}
    return Stage("tool", guarded(fn), "the tool at its pin; self-check; renderer; units; view files; whole-mesh pictures")


def _first_seed_only(arm: Dict[str, Any]) -> bool:
    return arm.get("seeds") == "first"


def _models_needed(seed: int, first_seed: int) -> set:
    """The models some arm of this seed's timing run uses. A model only first-seed arms use is trained once."""
    return {a["model"] for a in CFG["arms"].values()
            if a.get("model") and (int(seed) == int(first_seed) or not _first_seed_only(a))}


def _full_plan(meshes: Dict[str, Any]) -> Dict[str, Any]:
    """The work of a full run, as the estimate counts it: which arms every seed times and which only the first seed
    does (the D-sweep arms are left out of a seed by their missing model, the table arm outside the tier meshes)."""
    arms = {"core": 0, "core_tier": 0, "extra": 0, "extra_tier": 0}
    for a in CFG["arms"].values():
        arms[("extra" if _first_seed_only(a) else "core") + ("_tier" if a.get("meshes") == "tier" else "")] += 1
    per_model = {model: (len(SEEDS) if model in _models_needed(SEEDS[-1], SEEDS[0]) else 1)
                 for model in ("one_set", "hyper") if model in _models_needed(SEEDS[0], SEEDS[0])}
    return {"meshes": {m: {"triangles": i["triangles"], "units": i["units"], "tier": m in TIER, "large": m in LARGE}
                       for m, i in meshes.items()},
            "seeds": len(SEEDS), "train_views": int(CFG["train_views"]), "held_views": int(CFG["held_views"]),
            "frames": int(CFG["frames"]), "rounds": int(CFG["warmup"]) + int(CFG["repeats"]), "arms": arms,
            "fits": {"sweep": len(CFG["D_sweep"]), "one_set": per_model.get("one_set", 0), "hyper": per_model.get("hyper", 0)},
            "steps": {"atlas": int(CFG["per_view"]["steps"]), "one_set": int(CFG["one_set"]["steps"]),
                      "hyper": int(CFG["hyper"]["steps"])}}


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        if ctx.mode != "full":
            print("ESTIMATE_MIN n/a (quick run: wiring and rates only; the full-run estimate is written at its summary)")
            return {"estimate_minutes": None}
        if not QUICK_RATES.is_file():
            raise Incomplete("no measured rate: run the quick run first (its summary writes quick_rates.json)")
        stored = json.loads(QUICK_RATES.read_text(encoding="utf-8"))
        if stored.get("tool_sha256") != PINS["tool_sha256"]:
            raise Incomplete(f"{QUICK_RATES.name} was made by another build of the tool; run the quick run again")
        _stop(ctx, stored.get("early_stop"), "quick run, stop 4")
        est = F.estimate_minutes(_full_plan(ctx.out["meshes"]), stored["rates"])
        payload = {"minutes": round(est["minutes"], 1), "per_mesh_minutes": {k: round(v, 1) for k, v in est["per_mesh"].items()},
                   "parts_minutes": {k: round(v, 1) for k, v in est["parts"].items()},
                   "limit_minutes": LIMIT_MIN, "rates": stored["rates"],
                   "basis": "the quick run's measured rates (labels per view and triangle; fits per view and unit for each "
                            "model kind as a line per optimiser step; the wall time of a timed frame as a line in the mesh size, apart for the every-seed "
                            "arms and the first-seed arms; the stats pass per view and arm; the fixed cost per tool run); "
                            "cooldowns are not in this number"}
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
        print(f"ESTIMATE_MIN {est['minutes']:.1f}")
        try:
            F.check_estimate(est["minutes"], LIMIT_MIN)
        except ValueError as exc:
            raise Incomplete(f"{exc}; the run is refused and waits for the owner") from exc
        return {"estimate_minutes": est["minutes"], "estimate": _rel(ctx, ctx.stage_dir / "estimate.json")}
    return Stage("estimate", guarded(fn), "full: the minutes of the run from the quick run's measured rates (limit 180)")


def labels_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        rates: List[float] = []
        for m, info in ctx.out["meshes"].items():
            rec: Dict[str, Any] = {}
            for which in ("train", "held"):
                prefix = ctx.stage_dir / m / which
                prefix.parent.mkdir(parents=True, exist_ok=True)
                proc = fc.run([TOOL, "--mode", "labels", *_tool_mesh_args(info), *_views_args(ctx, info, which),
                               "--out", prefix], cwd=fc.REPO, log=ctx.stage_dir / m / f"{which}.log")
                j = _tool_json(proc)
                want = int(ctx.p["train_views"]) if which == "train" else len(_held_eyes(ctx, info))
                if int(j["views"]) != want or int(j["units"]) != int(info["units"]) or not float(j["mean_covered_pixels"]) > 0:
                    raise fc.StepFailed(f"{m} {which}: the labels are not as planned: {j}")
                if RENDERER not in j["renderer"]:
                    raise Incomplete(f"the renderer is not the {RENDERER}")
                rec[which] = {"prefix": _rel(ctx, prefix), "views": int(j["views"]), "seconds": float(j["seconds"]),
                              "mean_covered_pixels": float(j["mean_covered_pixels"])}
                rates.append(float(j["seconds"]) / (int(j["views"]) * info["triangles"] / 1.0e6))
            out[m] = rec
        return {"labels": out, "label_s_per_view_mtri": F.median(rates)}
    return Stage("labels", guarded(fn), "exact labels on the GPU: training and held-out views of every mesh")


def _load_labels(ctx: Context, m: str, which: str) -> FC.Labels:
    info = ctx.out["meshes"][m]
    if which == "held":
        eyes = _held_eyes(ctx, info)
    else:
        eyes = FC.read_views_csv(ctx.root / info["train_csv"])
    return FC.read_labels(ctx.root / ctx.out["labels"][m][which]["prefix"], eyes)


def headroom_stage() -> Stage:
    def fn(ctx: Context):
        import field_train_gpu as TG

        dev = TG.resolve_cuda()
        rff = FC.train_sample_rff(int(CFG["D"]), float(CFG["sigma_x"]), float(CFG["sigma_omega"]), float(CFG["sigma_rho"]),
                                  int(CFG["rff_seed"]))
        mesh_rows = []
        for m, info in ctx.out["meshes"].items():
            train, held = _load_labels(ctx, m, "train"), _load_labels(ctx, m, "held")
            xn = FC.normalized_points(held.points, info["rig"], info["unit"])
            omega, rho = FC.view_terms(held.eyes, info["rig"], info["unit"])
            W, rec = TG.train_per_view(xn, rff, omega, rho, held.pixels, held.flags, reg=float(CFG["reg"]),
                                       kappa=float(CFG["kappa"]), steps=int(CFG["per_view"]["steps"]),
                                       lr=float(CFG["per_view"]["lr"]), device_info=dev,
                                       max_elements=int(CFG["max_elements"]))
            f = TG.scores_cuda(xn, rff, W, omega, rho, device_info=dev, max_elements=int(CFG["max_elements"]))
            mask_rows = SM.evaluate(train, held, info["rig"], info["unit"], float(CFG["rho_weight"]))
            rows = H.view_rows(f.astype(np.float64), omega @ xn.T, held.pixels, held.front_facing(), float(CFG["budget_B"]),
                               mask_rows)
            (ctx.stage_dir / f"{m}_views.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
            row = H.mesh_row(m, rows, float(STOP["headroom_delta_points"]))
            row.update(set=info["set"], fit_seconds=rec["seconds"], device=rec["device"])
            mesh_rows.append(row)
            print(f"  {m}: curved {100 * row['curved_S']:.1f} %, planar {100 * row['planar_S']:.1f} %, "
                  f"stored mask {100 * row['mask_S']:.1f} % skipped; curved minus planar {row['delta_points']:.1f} points")
        (ctx.stage_dir / "headroom.json").write_text(json.dumps(mesh_rows, indent=1), encoding="utf-8")
        large = [m for m in LARGE if m in ctx.out["meshes"]]
        notes: List[str] = []
        if ctx.mode == "full":
            for name, reason in (("stop 1, no headroom", F.stop_no_headroom(mesh_rows, large, int(STOP["headroom_min_meshes"]))),
                                 ("stop 2, a table does this job", F.stop_mask_does_the_job(mesh_rows, large))):
                note = _stop(ctx, reason, name)
                if note:
                    notes.append(note)
        return {"headroom": _rel(ctx, ctx.stage_dir / "headroom.json"), "headroom_rows": mesh_rows,
                "early_stop_notes": notes}
    return Stage("headroom", guarded(fn), "EARLY STOP 1 and 2: per-view curved fit against the planar cut and the stored mask")


def _held_metrics(f: np.ndarray, held: FC.Labels, tau: float) -> Dict[str, Any]:
    ff = held.front_facing() | held.visible()
    ps = [FC.pixel_loss_and_skip(f[v], held.pixels[v], ff[v], tau) for v in range(len(f))]
    aucs = [FC.view_auc(f[v][ff[v]], held.visible()[v][ff[v]]) for v in range(len(f))]
    aucs = [a for a in aucs if a == a]
    return {"hidden_pixel_share_median": float(np.median([p for p, _ in ps])),
            "hidden_pixel_share_p95": float(np.quantile([p for p, _ in ps], 0.95)),
            "skipped_share_median": float(np.median([s for _, s in ps])),
            "auc_median": float(np.median(aucs)) if aucs else None,
            "per_view_P": [float(p) for p, _ in ps], "per_view_S": [float(s) for _, s in ps]}


def train_stage() -> Stage:
    def fn(ctx: Context):
        import field_train_gpu as TG

        dev = TG.resolve_cuda()  # CUDA or an error: this idea never trains on the CPU
        cap = int(CFG["max_elements"])
        models: Dict[str, Dict[str, Any]] = {}
        fit_rates: List[float] = []
        step_points: Dict[str, List[Tuple[float, float]]] = {k: [] for k in F.FIT_KINDS}   # (views x kunit, seconds per step)
        head = {r["mesh"]: r for r in ctx.out["headroom_rows"]}
        for m, info in ctx.out["meshes"].items():
            train, held = _load_labels(ctx, m, "train"), _load_labels(ctx, m, "held")
            xn = FC.normalized_points(train.points, info["rig"], info["unit"])
            omega, rho = FC.view_terms(train.eyes, info["rig"], info["unit"])
            h_omega, h_rho = FC.view_terms(held.eyes, info["rig"], info["unit"])
            ucrc = FC.units_hash(train.points)
            models[m] = {}
            for seed in ctx.p["seeds"]:
                anchors, val = FC.split_anchor_validation(len(train.eyes), int(ctx.p["validation_views"]), int(seed))
                need = _models_needed(seed, ctx.p["seeds"][0])
                per_kunit = len(anchors) * info["units"] / 1.0e3
                folder = ctx.stage_dir / m / f"seed{seed}"
                rec: Dict[str, Any] = {"dir": _rel(ctx, folder), "files": {}, "metrics": {}, "seconds": {}}
                a_eyes = train.eyes[anchors].astype(np.float32)
                a_omega, a_rho = omega[anchors], rho[anchors]
                val_px = [train.pixels[v].astype(np.float64) for v in val]

                def finish(name: str, model: FC.FieldModel, rff: FC.Rff) -> None:
                    """The threshold on the validation views (the camera's own weights, never an anchor's own view),
                    then the held-out numbers, then the file."""
                    w_val = model.weights_for(train.eyes[val])
                    f_val = TG.scores_cuda(xn, rff, w_val, omega[val], rho[val], device_info=dev, max_elements=cap)
                    model.tau, tau_stats = FC.select_tau(list(f_val.astype(np.float64)), val_px, float(CFG["budget_B"]),
                                                         float(CFG["p95_cap"]), float(CFG["p99_cap"]))
                    f_held = TG.scores_cuda(xn, rff, model.weights_for(held.eyes), h_omega, h_rho, device_info=dev,
                                            max_elements=cap)
                    met = _held_metrics(f_held.astype(np.float64), held, model.tau)
                    met.update(tau=model.tau, **tau_stats)
                    path = FC.write_field(folder / f"{name}.x179f.bin", model)
                    rec["files"][name] = _rel(ctx, path)
                    met["bytes"] = path.stat().st_size
                    rec["metrics"][name] = met

                def new_model(kind: int, rff: FC.Rff) -> FC.FieldModel:
                    return FC.FieldModel(kind, rff, 0.0, np.asarray(info["rig"], np.float64), float(info["unit"]),
                                         int(info["units"]), ucrc, float(CFG["rho_weight"]), float(a_rho.min()),
                                         float(a_rho.max()))

                sweep = [int(CFG["D"])] + ([int(d) for d in ctx.p["D_sweep"]] if seed == ctx.p["seeds"][0] else [])
                rff_main = FC.train_sample_rff(int(CFG["D"]), float(CFG["sigma_x"]), float(CFG["sigma_omega"]),
                                               float(CFG["sigma_rho"]), int(CFG["rff_seed"]))
                for D in sweep:
                    rff = FC.train_sample_rff(D, float(CFG["sigma_x"]), float(CFG["sigma_omega"]), float(CFG["sigma_rho"]),
                                              int(CFG["rff_seed"]))
                    W, r = TG.train_per_view(xn, rff, a_omega, a_rho, train.pixels[anchors], train.flags[anchors],
                                             reg=float(CFG["reg"]), kappa=float(CFG["kappa"]),
                                             steps=int(CFG["per_view"]["steps"]), lr=float(CFG["per_view"]["lr"]),
                                             device_info=dev, max_elements=cap)
                    name = "atlas" if D == int(CFG["D"]) else f"atlas_d{D}"
                    mdl = new_model(FC.KIND_ATLAS, rff)
                    mdl.anchors, mdl.weights = a_eyes, W
                    finish(name, mdl, rff)
                    rec["seconds"][name] = r["seconds"]
                    if name == "atlas":
                        fit_rates.append(r["seconds"] / (len(anchors) * info["units"] / 1.0e3))
                        step_points["atlas"].append((per_kunit, r["seconds"] / int(CFG["per_view"]["steps"])))
                if "one_set" in need:
                    W1, r1 = TG.train_one_set(xn, rff_main, a_omega, a_rho, train.pixels[anchors], train.flags[anchors],
                                              reg=float(CFG["reg"]), kappa=float(CFG["kappa"]), steps=int(CFG["one_set"]["steps"]),
                                              lr=float(CFG["one_set"]["lr"]), device_info=dev, max_elements=cap)
                    mdl = new_model(FC.KIND_ONE_SET, rff_main)
                    mdl.anchors, mdl.weights = a_eyes[:1], W1
                    finish("one_set", mdl, rff_main)
                    rec["seconds"]["one_set"] = r1["seconds"]
                    step_points["one_set"].append((per_kunit, r1["seconds"] / int(CFG["one_set"]["steps"])))
                if "hyper" in need:
                    layers, r2 = TG.train_hyper(xn, rff_main, a_omega, a_rho, train.pixels[anchors], train.flags[anchors],
                                                hidden=CFG["hyper"]["hidden"], reg=float(CFG["reg"]), kappa=float(CFG["kappa"]),
                                                steps=int(CFG["hyper"]["steps"]), lr=float(CFG["hyper"]["lr"]), seed=int(seed),
                                                device_info=dev, max_elements=cap)
                    mdl = new_model(FC.KIND_HYPER, rff_main)
                    mdl.layers = layers
                    finish("hyper", mdl, rff_main)
                    rec["seconds"]["hyper"] = r2["seconds"]
                    step_points["hyper"].append((per_kunit, r2["seconds"] / int(CFG["hyper"]["steps"])))
                # The stored mask of the same anchors (no model), and its held-out numbers.
                sub = FC.Labels(train.units, train.pixels[anchors], train.flags[anchors], train.eyes[anchors])
                mask_path = SM.write(folder / "mask.x179m.bin", sub, info["rig"], info["unit"], float(CFG["rho_weight"]))
                rec["files"]["mask"] = _rel(ctx, mask_path)
                mrows = SM.evaluate(sub, held, info["rig"], info["unit"], float(CFG["rho_weight"]))
                rec["metrics"]["mask"] = {"hidden_pixel_share_median": float(np.median([r["P"] for r in mrows])),
                                          "skipped_share_median": float(np.median([r["S"] for r in mrows])),
                                          "bytes": mask_path.stat().st_size}
                # Blend against the exact per-view fits (the risk of blurring), and the data density check.
                atlas = rec["metrics"]["atlas"]
                rec["blend_vs_exact"] = {"atlas_skipped_share": atlas["skipped_share_median"],
                                         "exact_per_view_skipped_share": head[m]["curved_S"] if m in head else None}
                rec["density"] = H.density_rows(np.asarray([r["angle_deg"] for r in mrows]),
                                                np.asarray(atlas["per_view_P"]), np.asarray(atlas["per_view_S"]))
                for met in rec["metrics"].values():
                    met.pop("per_view_P", None)
                    met.pop("per_view_S", None)
                rec["device"] = dev["device"]
                models[m][str(seed)] = rec
                print(f"  {m} seed {seed}: atlas skips {100 * atlas['skipped_share_median']:.1f} % of the facing units at "
                      f"{100 * atlas['hidden_pixel_share_median']:.3f} % hidden pixels (held-out medians); "
                      f"nearest anchor {rec['density']['angle_deg_median']:.1f} degrees; "
                      f"fits {rec['seconds']['atlas']:.1f} s on {dev['device']}")
        (ctx.stage_dir / "models.json").write_text(json.dumps(models, indent=1), encoding="utf-8")
        sparse = [f"{m} seed {s}" for m, per in models.items() for s, r in per.items() if r["density"]["grows_with_distance"]]
        if sparse:
            print("  DATA DENSITY: the held-out loss grows with the distance to the nearest anchor at " + ", ".join(sparse)
                  + ": raise train_views (4096 or 8192) before the full run")
        probe = None
        if ctx.mode != "full":
            # The quick run's fits are too small to show how a step grows with the size of a fit: one more point per
            # trainer at a full-run size, on a synthetic toy (a timing aid of the estimate; nothing is kept).
            probe = TG.fit_step_probe(dev, views=int(CFG["train_views"]) - int(CFG["validation_views"]),
                                      units=int(CFG["fit_probe_units"]), D=int(CFG["D"]), hidden=CFG["hyper"]["hidden"])
            for k, sec in probe["step_seconds"].items():
                step_points[k].append((probe["views"] * probe["units"] / 1.0e3, sec))
            print("  fit step probe (" + f"{probe['views']} views x {probe['units']} units, synthetic, timing only): "
                  + ", ".join(f"{k} {1000 * v:.2f} ms per step" for k, v in probe["step_seconds"].items()))
        lines = {k: list(F.fit_line(v)) for k, v in step_points.items() if v}
        return {"models": models, "fit_s_per_view_kunit": F.median(fit_rates), "fit_step_lines": lines,
                "fit_step_probe": probe, "train_device": dev["device"],
                "train_device_name": dev.get("device_name", ""), "density_sparse": sparse}
    return Stage("train", guarded(fn), "per mesh and seed on CUDA: atlas, one_set, hyper, D sweep, stored mask; thresholds")


def check_stage() -> Stage:
    def fn(ctx: Context):
        results = []
        pictures: List[Path] = []
        shot_lines: List[str] = []
        for m, info in ctx.out["meshes"].items():
            for seed in ctx.p["seeds"]:
                for name, rel in ctx.out["models"][m][str(seed)]["files"].items():
                    if name == "mask":
                        continue
                    proc = fc.run([TOOL, "--mode", "check", *_tool_mesh_args(info), *_views_args(ctx, info, "held"),
                                   "--model", ctx.root / rel, "--max-views", str(int(CFG["check_views"]))], cwd=fc.REPO,
                                  log=ctx.stage_dir / "logs" / f"{m}_seed{seed}_{name}.log", ok_codes=(0, 1))
                    lines = _lines_with(proc.stdout, "FIELD_CHECK")
                    if len(lines) != 1:
                        raise fc.StepFailed(f"{m} seed {seed} {name}: expected one FIELD_CHECK line, found {len(lines)}")
                    kv = _kv(lines[0])
                    if int(kv.get("ok", "0")) != 1 or int(kv.get("differing_units", "1")) != 0:
                        raise fc.StepFailed(f"ERROR: {m} seed {seed} {name}: {lines[0]}")
                    results.append({"mesh": m, "seed": seed, "model": name, **{k: v for k, v in kv.items() if k != "model"}})
            # Pictures of every arm of the first seed at three fixed views (read and confirmed before a result counts).
            seed0 = ctx.p["seeds"][0]
            prefix = ctx.root / PIC.PICS_DIR / f"{m}_seed{seed0}"
            specs = [s for _, s in _arms_for(ctx, m, seed0)]
            shot = fc.run([TOOL, "--mode", "shots", *_tool_mesh_args(info, table=m in TIER), *_views_args(ctx, info, "held"),
                           *[x for s in specs for x in ("--arm", s)], "--out", prefix], cwd=fc.REPO,
                          log=ctx.stage_dir / "shots" / f"{m}.log")
            for ln in _lines_with(shot.stdout, "SHOT"):
                shot_lines.append(f"{m} {ln}")
                pictures.append(Path(_kv(ln)["file"]))
        PIC.add_pictures(ctx.root, [PIC.picture_entry(ctx.root, p, PIC.HOW_OWN, "check stage: every arm, first seed")
                                    for p in pictures], rule="idea 179 flow: the tool's own pictures (--mode shots)")
        (ctx.stage_dir / "checks.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
        (ctx.stage_dir / "shots.txt").write_text("\n".join(shot_lines) + "\n", encoding="utf-8")
        print(f"  {len(results)} model(s) equal the CPU reference on the GPU; {len(pictures)} picture(s) written")
        return {"checks": _rel(ctx, ctx.stage_dir / "checks.json"), "models_checked": len(results),
                "pictures": len(pictures), "shots": _rel(ctx, ctx.stage_dir / "shots.txt")}
    return Stage("check", guarded(fn), "every model on the GPU against the CPU reference; pictures of every arm")


def _time_args(ctx: Context, warmup: int, repeats: int, seed: int) -> List[str]:
    return ["--frames", str(int(CFG["frames"])), "--path-amp", str(CFG["path_amp_deg"]), "--warmup", str(warmup),
            "--repeats", str(repeats), "--order-seed", str(int(CFG["order_seed"]) + int(seed)),
            "--stats-stride", str(int(CFG["stats_stride"]))]


def probe_stage() -> Stage:
    def fn(ctx: Context):
        seed0 = ctx.p["seeds"][0]
        rows = []
        for m, info in ctx.out["meshes"].items():
            if m not in LARGE:
                continue
            trained = ctx.out["models"][m][str(seed0)]["files"]
            small = min([int(CFG["D"])] + [int(d) for d in ctx.p["D_sweep"]])
            name = "atlas" if small == int(CFG["D"]) else f"atlas_d{small}"
            model = ctx.root / trained[name]
            held = _held_eyes(ctx, info)
            pick = np.linspace(0, len(held) - 1, min(int(CFG["probe"]["views"]), len(held))).round().astype(int)
            rows_file = ctx.stage_dir / f"{m}_rows.txt"
            if info.get("held_rows"):
                all_rows = (ctx.root / info["held_rows"]).read_text(encoding="utf-8").split()
                rows_file.write_text("".join(f"{all_rows[i]}\n" for i in pick), encoding="utf-8")
            else:
                rows_file.write_text("".join(f"{int(i)}\n" for i in pick), encoding="utf-8")
            csv_path = Path(info["held_csv"])
            csv_path = csv_path if csv_path.is_absolute() else ctx.root / csv_path
            prefix = ctx.stage_dir / m
            fc.run([TOOL, "--mode", "time", *_tool_mesh_args(info), "--poses", csv_path, "--rows", rows_file,
                    "--arm", "whole=whole", "--arm", f"probe=field:{model}", "--arm", f"probe_nocache=field_nocache:{model}",
                    *_time_args(ctx, int(CFG["probe"]["warmup"]), int(CFG["probe"]["repeats"]), seed0), "--out", prefix],
                   cwd=fc.REPO, log=ctx.stage_dir / f"{m}.log")
            run = _read_samples(Path(f"{prefix}_samples.csv"))
            if RENDERER not in run["meta"].get("renderer", ""):
                raise Incomplete(f"the renderer is not the {RENDERER}")
            per = _per_view_frame(run["rows"])
            st = _read_stats(Path(f"{prefix}_stats.csv"))
            hit = 1.0 - st["probe"]["rescorings"] / max(st["probe"]["frames"], 1.0)
            cached, nocache = F.median(list(per["probe"].values())), F.median(list(per["probe_nocache"].values()))
            rows.append({"mesh": m, "D": small, "whole_ns": F.median(list(per["whole"].values())), "cached_ns": cached,
                         "nocache_ns": nocache, "hit_rate": hit, "rescoring_ns": F.rescoring_ns(nocache, cached, hit)})
            print(f"  {m} (D = {small}): one rescoring {rows[-1]['rescoring_ns'] / 1000:.1f} us, whole mesh "
                  f"{rows[-1]['whole_ns'] / 1000:.1f} us, zone cache hit rate {100 * hit:.0f} %")
        (ctx.stage_dir / "probe.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
        notes: List[str] = []
        if rows and ctx.mode == "full":
            note = _stop(ctx, F.stop_cannot_win_on_time(rows, [r["mesh"] for r in rows], float(STOP["probe_min_hit_rate"])),
                         "stop 3, cannot win on time")
            if note:
                notes.append(note)
        return {"probe": _rel(ctx, ctx.stage_dir / "probe.json"), "probe_rows": rows,
                "early_stop_notes": list(ctx.out.get("early_stop_notes", [])) + notes}
    return Stage("probe", guarded(fn), "EARLY STOP 3 (timed, short): an uncached rescoring at the smallest D against whole")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        guard = GuardReport()
        outputs: Dict[str, Dict[str, Any]] = {}
        warmup, repeats = int(CFG["warmup"]), int(CFG["repeats"])
        for m, info in ctx.out["meshes"].items():
            n_views = len(_held_eyes(ctx, info))
            for seed in ctx.p["seeds"]:
                arms = _arms_for(ctx, m, seed)
                key = f"{m}_seed{seed}"
                prefix = ctx.stage_dir / "runs" / key
                prefix.parent.mkdir(parents=True, exist_ok=True)
                log = ctx.stage_dir / "logs" / f"{key}.log"
                t0 = time.time()
                proc = fc.run([TOOL, "--mode", "time", *_tool_mesh_args(info, table=m in TIER), *_views_args(ctx, info, "held"),
                               *[x for _, s in arms for x in ("--arm", s)], *_time_args(ctx, warmup, repeats, seed),
                               "--out", prefix], cwd=fc.REPO, log=log)
                wall = time.time() - t0
                ms = _lines_with(proc.stdout, "TIME_MS")
                if len(ms) != 1:
                    raise fc.StepFailed(f"{key}: expected one TIME_MS line, found {len(ms)}")
                run = _read_samples(Path(f"{prefix}_samples.csv"))
                stats = _read_stats(Path(f"{prefix}_stats.csv"))
                names = [n for n, _ in arms]
                guard.collect(key, "renderer", run["meta"].get("renderer", ""), RENDERER,
                              RENDERER in run["meta"].get("renderer", ""), "the RTX 3080 renders this run")
                guard.collect(key, "mesh loaded", f"{run['meta'].get('units')} units, {run['meta'].get('triangles')} triangles",
                              f"{info['units']} units, {info['triangles']} triangles",
                              int(run["meta"].get("units", -1)) == info["units"]
                              and int(run["meta"].get("triangles", -1)) == info["triangles"], "the mesh of the labels")
                counts = {n: sum(1 for r in run["rows"] if r["arm"] == n) for n in names}
                guard.collect(key, "timed rows", str(sorted(set(counts.values()))), n_views * repeats,
                              all(c == n_views * repeats for c in counts.values()), "every arm has its timed rounds")
                unusable = [n for n in names if run["arms"].get(n, {}).get("usable") != "1"]
                guard.collect(key, "models usable", ",".join(unusable) or "all", "all", not unusable,
                              "a model that fell back to the whole mesh is not the idea")
                fb = stats.get(GATED, {}).get("fallback_frames", 0.0)
                guard.collect(key, "gated arm fallback frames", fb, 0, fb == 0,
                              "the held-out views lie inside the trained shells")
                outputs[key] = {"samples": _rel(ctx, Path(f"{prefix}_samples.csv")), "stats": _rel(ctx, Path(f"{prefix}_stats.csv")),
                                "log": _rel(ctx, log), "mesh": m, "seed": seed, "arms": names, "views": n_views,
                                "wall_s": round(wall, 3), "rounds_ms": float(_kv(ms[0])["rounds"]),
                                "stats_ms": float(_kv(ms[0])["stats"])}
        guard.finish(ctx.stage_dir, fc.StepFailed, prefix="ERROR: ")
        return {"runs": outputs, "guard_report": _rel(ctx, ctx.stage_dir / "guard_report.json")}
    return Stage("timing", guarded(fn), "per mesh and seed: every arm in shuffled rounds, GPU timer queries")


def score_stage() -> Stage:
    def fn(ctx: Context):
        B, BS = int(GATE["bootstrap_resamples"]), int(GATE["bootstrap_seed"])
        runs = ctx.out["runs"]
        per: Dict[str, Dict[str, Dict[str, float]]] = {}   # run key -> arm -> view -> frame ns
        stats: Dict[str, Dict[str, Dict[str, float]]] = {}
        for key, info in runs.items():
            per[key] = _per_view_frame(_read_samples(ctx.root / info["samples"])["rows"])
            stats[key] = _read_stats(ctx.root / info["stats"])
        meshes = list(ctx.out["meshes"])

        def ratios(m: str, seed: int, arm: str, base: str) -> List[float]:
            p = per.get(f"{m}_seed{seed}", {})
            if arm not in p or base not in p:
                return []
            return [p[arm][v] / p[base][v] for v in sorted(p[base]) if v in p[arm]]

        def cell(m: str, arm: str, base: str) -> Optional[Dict[str, Any]]:
            per_seed = {int(s): ratios(m, s, arm, base) for s in ctx.p["seeds"]}
            per_seed = {s: v for s, v in per_seed.items() if v}
            if len(per_seed) != len(ctx.p["seeds"]):
                return None  # a missing seed is a missing cell: the mesh then cannot pass
            return F.seed_cells(per_seed, B, BS, f"cell|{m}|{arm}|{base}")

        gate_rows = []
        cells: Dict[str, Any] = {}
        for m in meshes:
            c = cell(m, GATED, BASE)
            cells[m] = c
            if c is not None and m in LARGE:
                gate_rows.append(F.mesh_gate_row(m, c))
        aa = F.aa_check({m: [r for s in ctx.p["seeds"] for r in ratios(m, s, AA_ARM, BASE)] for m in meshes
                         if any(ratios(m, s, AA_ARM, BASE) for s in ctx.p["seeds"])},
                        B, BS, float(GATE["aa_ratio_max"]), float(GATE["aa_half_width_max"]))
        # Every arm per mesh: frame time, ratio against the whole mesh and against the gated arm, what it draws, holes.
        table = []
        for m in meshes:
            tri = float(ctx.out["meshes"][m]["triangles"])
            for arm in CFG["arms"]:
                keys = [f"{m}_seed{s}" for s in ctx.p["seeds"] if arm in per.get(f"{m}_seed{s}", {})]
                if not keys:
                    continue
                frames_ns = [v for k in keys for v in per[k][arm].values()]
                vs_whole = [r for s in ctx.p["seeds"] for r in ratios(m, s, arm, BASE)]
                vs_gated = [r for s in ctx.p["seeds"] for r in ratios(m, s, arm, GATED)]
                st = {k2: sum(stats[k][arm][k2] for k in keys) for k2 in stats[keys[0]][arm]}
                sampled = max(st["sampled_frames"], 1.0)
                table.append({"mesh": m, "set": _mesh_set(m), "arm": arm, "seeds": len(keys),
                              "frame_ns": F.median(frames_ns), "p95_ns": F.percentile(frames_ns, 95),
                              "vs_whole": F.median(vs_whole) if vs_whole else None,
                              "vs_gated": F.median(vs_gated) if vs_gated else None,
                              "triangles_drawn_share": st["triangles_drawn"] / sampled / tri,
                              "wrong_pixel_share": st["wrong_px"] / max(st["covered_px"], 1.0),
                              "rescorings_per_frame": st["rescorings"] / max(st["frames"], 1.0),
                              "fallback_frames": st["fallback_frames"]})
        scores = {"gate_rows": gate_rows, "cells": cells, "aa": aa, "table": table,
                  "bootstrap": {"resamples": B, "seed": BS}, "runs_scored": len(runs)}
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1, sort_keys=True), encoding="utf-8")
        print(f"  runs scored {len(runs)}, gate units {len(gate_rows)} of {len(LARGE)}, A/A meshes {len(aa)}")
        return {"scores": _rel(ctx, ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "ratios per held-out view; the gate's cells; the A/A control; what is drawn; holes")


def _fmt(v: Optional[float], nd: int = 4) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


def _pct(v: Optional[float], nd: int = 1) -> str:
    return "-" if v is None else f"{100.0 * v:.{nd}f} %"


def _row(table: List[Dict[str, Any]], mesh: str, arm: str) -> Optional[Dict[str, Any]]:
    for t in table:
        if t["mesh"] == mesh and t["arm"] == arm:
            return t
    return None


def _summary_lines(ctx: Context, scores: Dict[str, Any], full: bool, result: Any, reasons: List[str]) -> List[str]:
    mode = "FULL RUN" if full else "QUICK RUN (wiring and rates only; never a result)"
    table, aa = scores["table"], scores["aa"]
    meshes = list(ctx.out["meshes"])
    usable = "no: " + "; ".join(reasons) if reasons else "yes (the A/A control holds and every gate unit is present)"
    lines = [f"# Idea 179: curved occlusion field on large meshes, summary ({mode})", "", f"Usable: {usable}", ""]
    if full:
        lines += [f"GATE (option A, confirmed by the owner 2026-11-24): {result.verdict} ({result.detail})", ""]
    else:
        lines += ["GATE: not evaluated in a quick run (two meshes, one seed; the gate needs the 12 large meshes of a full run).", ""]
    lines += ["Plain English; percentages are of the frame. Frame time = every cost inside the timed number (zone test, nearest "
              "anchors, blend, coefficients, upload, scoring pass, draw). Holes (wrongly hidden pixels) are reported only.", ""]
    for note in ctx.out.get("early_stop_notes", []):
        lines += [f"NOTE: {note} (the owner allowed the run to go on as measurement only).", ""]
    lines += ["## Gate: field against the whole-mesh draw, per large mesh (median and 95 % upper end, worst of the seeds)", "",
              "| large mesh | median | upper end | passes |", "|---|---:|---:|---|"]
    by_unit = {r["unit"]: r for r in scores["gate_rows"]}
    for m in LARGE:
        r = by_unit.get(m)
        if r is None:
            lines.append(f"| {m} | - | - | no (not measured) |")
        else:
            lines.append(f"| {m} | {r['med_whole']:.4f} | {r['hi_whole']:.4f} | {'yes' if GATE_SPEC.unit_passes(r) else 'no'} |")
    lines += ["", "## The stated limitation: small meshes (reported only, never gated)", "",
              "| small mesh | field / whole median | upper end |", "|---|---:|---:|"]
    for m in SMALL:
        c = scores["cells"].get(m)
        lines.append(f"| {m} | {_fmt(c['worst_median'] if c else None)} | {_fmt(c['worst_hi'] if c else None)} |")
    lines += ["", "## Field against winner 145's table on the tier meshes (reported, not gated)", ""]
    for m in TIER:
        f_row, t_row = _row(table, m, GATED), _row(table, m, TABLE_ARM)
        if f_row is None or t_row is None:
            continue
        ratio = f_row["frame_ns"] / t_row["frame_ns"]
        lines.append("- " + F.field_vs_table_sentence(m, ratio) + f" The field draws {_pct(f_row['triangles_drawn_share'])} of the "
                     f"triangles with {_pct(f_row['wrong_pixel_share'], 3)} wrong pixels; the table draws "
                     f"{_pct(t_row['triangles_drawn_share'])} with {_pct(t_row['wrong_pixel_share'], 3)}.")
    lines += ["", "## Does the field earn its place? (the plan's three questions)", "",
              "1. Does it skip more work than the table at the same or fewer holes? See the list above (triangles drawn and "
              "wrong pixels, field against table).",
              "2. Does it need less memory or build time than the table? Model sizes and fit times:"]
    for m in meshes:
        rec = ctx.out["models"][m][str(ctx.p["seeds"][0])]
        sizes = ", ".join(f"{n} {rec['metrics'][n]['bytes'] / 1e6:.2f} MB" for n in rec["metrics"] if "bytes" in rec["metrics"][n])
        lines.append(f"   - {m}: {sizes}; atlas fit {rec['seconds'].get('atlas', 0.0):.1f} s on {rec.get('device', '?')}")
    lines += ["3. Does it work where no table exists? The dragons have no table: see their rows in the gate table and the "
              f"{MASK_ARM} rows below.", "",
              "## A/A control (whole_b against whole, per mesh)", "",
              "| mesh | ratio | error from 1 | half-width | pairs | within limits |", "|---|---:|---:|---:|---:|---|"]
    for m, a in aa.items():
        lines.append(f"| {m} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | {a['pairs']} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    lines += ["", "## Every arm per mesh (frame time, what is drawn, rescorings, holes)", "",
              "| mesh | arm | frame us | p95 us | vs whole | triangles drawn | rescorings per frame | wrong pixels | fallback frames |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for t in table:
        lines.append(f"| {t['mesh']} | {t['arm']} | {t['frame_ns'] / 1000:.1f} | {t['p95_ns'] / 1000:.1f} | {_fmt(t['vs_whole'])} | "
                     f"{_pct(t['triangles_drawn_share'])} | {t['rescorings_per_frame']:.3f} | {_pct(t['wrong_pixel_share'], 3)} | "
                     f"{t['fallback_frames']:.0f} |")
    order = [m for m in meshes if _row(table, m, "whole_orig") and _row(table, m, BASE)]
    worse = [m for m in order if _row(table, m, "whole_orig")["frame_ns"] < 0.99 * _row(table, m, BASE)["frame_ns"]]
    lines += ["", "## Baseline check", "",
              "The baseline draws the triangles in unit order (the order every field arm uses). `whole_orig` draws the OBJ's own "
              "order. " + (f"WARNING: the OBJ order is more than 1 % faster on {', '.join(worse)}: read the gate against "
                           "`whole_orig` there too." if worse else "The OBJ order is not more than 1 % faster on any mesh."), "",
              "`whole_mdi` draws the whole mesh through the field's submission path (one indirect command per unit, nothing "
              "skipped): " + (", ".join(f"{m} {_fmt(_row(table, m, 'whole_mdi')['vs_whole'])}" for m in meshes
                                        if _row(table, m, "whole_mdi")) or "not timed")
              + " of `whole` (1 = the path itself costs nothing; the gate's baseline stays the one draw call).", "",
              "## Headroom (no timing; per-view curved fit, planar cut and stored mask at the same hide budget, held-out medians)", "",
              "| mesh | curved skipped | planar skipped | curved minus planar (points) | stored mask skipped | curved at the mask's holes |",
              "|---|---:|---:|---:|---:|---:|"]
    for r in ctx.out.get("headroom_rows", []):
        lines.append(f"| {r['mesh']} | {_pct(r['curved_S'])} | {_pct(r['planar_S'])} | {r['delta_points']:.1f} | {_pct(r['mask_S'])} | "
                     f"{_pct(r['curved_S_at_mask_P'])} |")
    lines += ["", "## Models on the held-out views (first seed; skipped share of the facing units, hidden pixels, blend against exact)", "",
              "| mesh | model | threshold | skipped | hidden pixels (median) | AUC |", "|---|---|---:|---:|---:|---:|"]
    for m in meshes:
        rec = ctx.out["models"][m][str(ctx.p["seeds"][0])]
        for n, met in rec["metrics"].items():
            lines.append(f"| {m} | {n} | {_fmt(met.get('tau'), 3)} | {_pct(met['skipped_share_median'])} | "
                         f"{_pct(met['hidden_pixel_share_median'], 3)} | {_fmt(met.get('auc_median'), 3)} |")
        bv = rec["blend_vs_exact"]
        lines.append(f"| {m} | (exact per-view fits) | - | {_pct(bv['exact_per_view_skipped_share'])} | - | - |")
    if ctx.out.get("density_sparse"):
        lines += ["", "DATA DENSITY: the held-out loss grows with the distance to the nearest anchor at "
                  + ", ".join(ctx.out["density_sparse"]) + ": more anchors (train_views 4096 or 8192) are the next step."]
    if ctx.out.get("probe_rows"):
        lines += ["", "## The cost of one rescoring (probe, smallest D)", "",
                  "| mesh | D | one rescoring us | whole mesh us | zone cache hit rate |", "|---|---:|---:|---:|---:|"]
        for r in ctx.out["probe_rows"]:
            lines.append(f"| {r['mesh']} | {r['D']} | {r['rescoring_ns'] / 1000:.1f} | {r['whole_ns'] / 1000:.1f} | {_pct(r['hit_rate'], 0)} |")
    lines += ["", "## Notes", "",
              f"- Training device: {ctx.out.get('train_device', '?')} ({ctx.out.get('train_device_name', '')}). No CPU training.",
              f"- Scoring device: a GPU pass (FP16 table; configs/field.yaml score_pass: {CFG['score_pass']}; the coefficients "
              "travel as a uniform array); the hyper model's network also runs on the GPU. `field_compute` is the same pass as a "
              "compute dispatch; `field_cpu` is the reported arm that shows the cost of scoring on the CPU.",
              "- Arms marked first-seed in configs/field.yaml are reported only and timed on the first seed; the gate's arms "
              "(whole, whole_b, field) and the two lookups (stored_mask, table145) are timed on every seed.",
              "- Wrong pixels: pixels whose depth differs from the whole mesh's picture, at sampled frames of the stats pass (untimed).",
              f"- Pictures: {PIC.PICS_DIR}/ (every arm, three fixed views per mesh). A result counts only after they are read and confirmed.",
              ""]
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        full = ctx.mode == "full"
        table, aa = scores["table"], scores["aa"]
        meshes = list(ctx.out["meshes"])
        reasons: List[str] = []
        status = F.aa_status(aa, meshes)
        if status is not None:
            reasons.append(f"the A/A control is outside its limits ({status})")
        have = {r["unit"] for r in scores["gate_rows"]}
        absent = [m for m in LARGE if m not in have]
        if full and absent:
            reasons.append(f"no gate cells at {', '.join(absent)}")
        result = GATE_SPEC.evaluate(scores["gate_rows"]) if full else None
        report = ctx.stage_dir / "gate_summary.md"
        lines = _summary_lines(ctx, scores, full, result, reasons)
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:24]))
        if not full:
            # The quick run: the measured rates for the full run's estimate, and early stop 4. Never a result.
            rounds_all = int(CFG["warmup"]) + int(CFG["repeats"])
            points: Dict[str, List[Tuple[float, float]]] = {"core": [], "extra": []}
            fixed, stats_rate = [], []
            for v in ctx.out["runs"].values():
                run = _read_samples(ctx.root / v["samples"])
                reps = float(run["meta"].get("host_decide_reps", 16)) + 1.0   # the timed repeats and the real decisions
                cost: Dict[str, List[float]] = {}
                for r in run["rows"]:
                    cost.setdefault(r["arm"], []).append(max(float(r["gpu_ns"]), float(r["submit_ns"])) + reps * float(r["decide_ns"]))
                wall = F.arm_wall_ns(float(v["rounds_ms"]), int(v["views"]) * rounds_all, int(CFG["frames"]),
                                     {a: F.median(c) for a, c in cost.items()})
                mtri = ctx.out["meshes"][v["mesh"]]["triangles"] / 1.0e6
                for cls in ("core", "extra"):
                    mine = [wall[a] for a in v["arms"] if _first_seed_only(CFG["arms"][a]) == (cls == "extra")]
                    if mine:
                        points[cls].append((mtri, sum(mine) / len(mine)))
                fixed.append(float(v["wall_s"]) - (float(v["rounds_ms"]) + float(v["stats_ms"])) / 1000.0)
                stats_rate.append(float(v["stats_ms"]) / 1000.0 / (int(v["views"]) * len(v["arms"])))
            core_line, extra_line = F.fit_line(points["core"]), F.fit_line(points["extra"] or points["core"])
            rates = {"label_s_per_view_mtri": ctx.out["label_s_per_view_mtri"],
                     **{f"{k}_step_s_{part}": ctx.out["fit_step_lines"].get(k, ctx.out["fit_step_lines"]["atlas"])[i]
                        for k in F.FIT_KINDS for i, part in enumerate(("fixed", "per_view_kunit"))},
                     "core_frame_ns_fixed": core_line[0], "core_frame_ns_per_mtri": core_line[1],
                     "extra_frame_ns_fixed": extra_line[0], "extra_frame_ns_per_mtri": extra_line[1],
                     "stats_s_per_view_arm": F.median(stats_rate), "fixed_s_per_tool_run": max(F.median(fixed), 0.1)}
            quick_ratio = {m: _row(table, m, GATED)["vs_whole"] for m in meshes if _row(table, m, GATED)}
            stop4 = F.stop_quick_slower(quick_ratio, float(STOP["quick_slower_limit"]))
            projection, parts = None, None
            try:
                known = json.loads((IDEA / "configs" / "mesh_sizes.json").read_text(encoding="utf-8-sig"))
                est = F.estimate_minutes(_full_plan(known), rates)
                projection, parts = est["minutes"], {k: round(x, 1) for k, x in est["parts"].items()}
            except (OSError, KeyError, ValueError) as exc:
                print(f"  no full-run projection: {exc}")
            QUICK_RATES.parent.mkdir(parents=True, exist_ok=True)
            QUICK_RATES.write_text(json.dumps({"rates": rates, "tool_sha256": PINS["tool_sha256"], "early_stop": stop4,
                                               "field_vs_whole": quick_ratio, "projected_full_minutes": projection,
                                               "projected_parts_minutes": parts,
                                               "note": "measured in the quick run; never a result"}, indent=1), encoding="utf-8")
            if projection is not None:
                print(f"  full-run projection from this quick run: {projection:.0f} minutes (limit {LIMIT_MIN:.0f}); cooldowns not "
                      f"included; parts in minutes: {parts}")
            if stop4:
                print("  EARLY STOP (stop 4): " + stop4)
            raise Incomplete("quick run: wiring and measured rates only; a quick run is never a result"
                             + (f"; EARLY STOP (stop 4): {stop4}" if stop4 else ""))
        if reasons:
            raise Incomplete("the gate is not usable, so it is not a verdict: " + "; ".join(reasons))
        # Reported arms: every arm against the gated arm, per mesh.
        arms_cfg = CFG["arms"]
        ratio: Dict[str, Dict[str, float]] = {}
        for t in table:
            if t["vs_gated"] is not None:
                ratio.setdefault(t["arm"], {})[t["mesh"]] = float(t["vs_gated"])
        arms_out = F.reported_rows(GATED, list(arms_cfg), ratio, {n: bool(a["real_method"]) for n, a in arms_cfg.items()},
                                   {n: a.get("winner") for n, a in arms_cfg.items()}, {n: a.get("note", "") for n, a in arms_cfg.items()})
        RA.write_reported_arms(ctx.root, gated=GATED, arms=arms_out, written_by="flow",
                               evidence=f"full run: every arm timed on the held-out views of every mesh, ratio against {GATED} "
                                        "(median over views and seeds)")
        # Breakdown of the gated arm on the largest mesh: scoring = what a rescoring adds per frame, draw = the rest.
        big = max(meshes, key=lambda m: ctx.out["meshes"][m]["triangles"])
        f_row, n_row = _row(table, big, GATED), _row(table, big, "field_nocache")
        rps = float(f_row["rescorings_per_frame"])
        probe = {r["mesh"]: r for r in ctx.out.get("probe_rows", [])}
        scoring_us = (max(0.0, n_row["frame_ns"] - f_row["frame_ns"]) / max(1.0 - rps, 1e-9) * rps / 1000.0) if n_row else 0.0
        BD.write_breakdown(ctx.root, {"draw": max(f_row["frame_ns"] / 1000.0 - scoring_us, 0.0), "scoring": scoring_us}, None,
                           {"zone_hit": 1.0 - rps, "rescoring": rps},
                           notes=f"{GATED} on {big}: scoring = the per-frame share of a rescoring (blend, coefficients, upload, "
                                 f"scoring pass), from field_nocache minus field; draw = the rest of the frame. Probe row: "
                                 f"{json.dumps(probe.get(big, {}))}", unit="per_frame")
        ctx.metrics["aa_abs_error_max"] = round(max(a["aa_abs_error"] for a in aa.values()), 6)
        ctx.metrics["aa_halfwidth_max"] = round(max(a["aa_halfwidth"] for a in aa.values()), 6)
        ctx.metrics["gate_units_passed"] = result.passed
        for r in scores["gate_rows"]:
            ctx.metrics[f"field_vs_whole_median_{r['unit']}"] = round(r["med_whole"], 5)
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix())
    return Stage("summary", guarded(fn), "gate_summary.md, reported_arms.json, breakdown.json and the gate's decision")


PARAMS = Params(
    common=dict(config=CFG, gate=GATE),
    full=dict(meshes=LARGE + SMALL, seeds=SEEDS, train_views=int(CFG["train_views"]),
              validation_views=int(CFG["validation_views"]), held_views=int(CFG["held_views"]),
              D_sweep=[int(d) for d in CFG["D_sweep"]]),
    quick=dict(meshes=list(CFG["quick"]["meshes"]), seeds=[int(s) for s in CFG["quick"]["seeds"]],
               train_views=int(CFG["quick"]["train_views"]), validation_views=int(CFG["quick"]["validation_views"]),
               held_views=int(CFG["quick"]["held_views"]), D_sweep=[int(d) for d in CFG["quick"]["D_sweep"]]),
)

STAGES = [source_stage(), tool_stage(), estimate_stage(), labels_stage(), headroom_stage(), train_stage(), check_stage(),
          probe_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["probe", "timing"]

PIPE = Pipeline(IDEA, gate=GATE["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    # The owner's rule: no CPU training, ever. The trainers of this idea raise on any device but CUDA.
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        raise SystemExit("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)")
    PIPE.main()
