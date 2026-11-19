"""
Idea 133 - a bucket of spatial partitioning families on one mesh, chosen per camera view by k-means on (view direction,
log distance), with an onion envelope that decides when to switch structure. On the shared pipeline.
Plan: .ignore/implementation/plan_structure_bucket_onion.md (sections 2 and 3). The gate is PROPOSED [ambigious]
[need revision]; the owner confirms it before any run.

Reuse by path, never copied or edited: idea 72's panel tool (playground/72_baseline_panel/scripts/baseline_panel.py,
panel_costs: the counted cost of the countable members on the same views and rays), and idea 85's finished full run
(its 48 measured meshes, their poses.csv and the manifest). Nothing is built, traced or trained here.

    source     pins of the panel module, the tools, idea 85's manifest and state; the meshes and their sha256
    panel      per mesh: idea 72's panel_costs on idea 85's poses (counted, 7 families), keys per view
    buckets    per mesh, split and seed: k by an inner split, buckets on training views; direction-only buckets;
               the walks of each split
    envelopes  per mesh, split and seed: the onion envelope of each bucket, calibrated on the training walks
    guard      which buckets pick one family (reported; the category then fails the gate)
    score      per mesh, split and seed: views and walk frames replayed; per-direction pooled sums of every arm
    summary    the gate (GateSpec, one row per category), gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import functools
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import structure_bucket_onion_core as Q  # noqa: E402  (this idea's pure core)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "bucket_onion.json").read_text(encoding="utf-8"))
FAMILIES: List[str] = list(CFG["families"])
SEEDS: List[int] = [int(s) for s in CFG["seeds"]]
SPLITS: List[str] = list(CFG["splits"])
GATED: str = CFG["gated_split"]
DIRS: int = int(CFG["directions_per_shell"])
VIEWS: int = DIRS * len(CFG["shells"].split(","))
ITERS: int = int(CFG["kmeans_iters"])
BOUND: float = float(CFG["gate_bound"])
SHA_RE = re.compile(r"^[0-9a-f]{64}$")

GATE = CFG["gate"]
DECLARED = ("Gate in .ignore/implementation/plan_structure_bucket_onion.md, section 2 (PROPOSED [ambigious] [need "
            "revision]); the owner confirms it before any run")
NOT_IMPLEMENTED = ("Not implemented, and not measured: the timed confirmation and the structure memory that the gate "
                   "names are reported items. No timed figure and no memory figure is reported.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="category",
    criteria=(Criterion("worst_family_median_ratio", "<", BOUND),
              Criterion("worst_family_ci_upper", "<", BOUND)),
    quantifier_phrase="for every mesh category of idea 85",  # verbatim from the gate; "at least" would read as a 2nd quantifier
    min_units=len(CFG["categories"]),
    baseline_nested=True,
    baseline="for each single family of the panel taken one at a time: the median over the category's meshes of the "
             "selector's pooled counted cost over that family's, each mesh at its worst of 3 seeds; the worst family "
             "decides the row",
    notes="views and path frames pooled per mesh; the CI resamples whole held-out directions jointly across the "
          "category's meshes; the single global family, the direction-only table and the oracle are reported beside it; "
          "a PASS where a global or direction-only arm is at least as good is recorded unearned",
)


# -- helpers ----------------------------------------------------------------------------------

def guarded(fn: Any) -> Any:
    """A stage body: bad input shapes and values end the run as ERROR (StepFailed) with the reason, not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, OSError, KeyError, TypeError, IndexError, RuntimeError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _is_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA_RE.match(value))


def _seeds(ctx: Context) -> List[int]:
    return [int(s) for s in ctx.p["seeds"]]


def _worst(values: Sequence[float]) -> float:
    """The largest value, or NaN when any value is NaN (no criterion accepts NaN)."""
    vals = [float(v) for v in values]
    if any(not np.isfinite(v) for v in vals):
        return float("nan")
    return max(vals)


def _load_panel() -> ModuleType:
    """Idea 72's baseline_panel module, loaded by path under a private name. Nothing of it is edited."""
    name = "idea72_baseline_panel"
    if name not in sys.modules:
        path = fc.REPO / CFG["panel_module"]
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise Incomplete(f"{CFG['panel_module']} cannot be loaded")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


def _table(ctx: Context) -> List[Dict[str, Any]]:
    return json.loads((ctx.root / ctx.out["meshes_file"]).read_text(encoding="utf-8"))


def _cost_npz(ctx: Context, name: str) -> Dict[str, np.ndarray]:
    with np.load(ctx.root / ctx.out["costs_dir"] / f"costs_{name}.npz") as z:
        return {k: z[k] for k in z.files}


def _json_in(ctx: Context, key: str, fname: str) -> Dict[str, Any]:
    return json.loads((ctx.root / ctx.out[key] / fname).read_text(encoding="utf-8"))


# -- stages -----------------------------------------------------------------------------------

def source_stage() -> Stage:
    @guarded
    def fn(ctx: Context):
        pins = {**CFG["pins"], CFG["panel_tool"]: CFG["tool_sha256"]}
        unpinned = sorted(rel for rel, want in pins.items() if not _is_sha(want))
        if unpinned:
            raise Incomplete("not pinned yet (configs/bucket_onion.json): " + ", ".join(unpinned))
        problems: List[str] = []
        for rel, want in pins.items():
            path = fc.REPO / rel
            if not path.is_file():
                raise Incomplete(f"{rel} is missing")
            got = fc.sha256_file(path)
            if got != want:
                problems.append(f"{rel} is {got}, pinned {want}")
        if problems:
            raise fc.StepFailed("pinned files changed: " + "; ".join(problems))

        run = fc.REPO / CFG["records"]["run"]
        measure = run / CFG["records"]["measure_dir"]
        if not measure.is_dir():
            raise Incomplete(f"idea 85's measured folders are missing: {CFG['records']['run']}")
        manifest_path = fc.REPO / CFG["records"]["manifest"]
        if not manifest_path.is_file():
            raise Incomplete(f"{CFG['records']['manifest']} is missing")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        by_stem = {Path(e["file"]).stem: e for e in manifest}
        group_of = {c: g for g, cats in CFG["categories"].items() for c in cats}

        table: List[Dict[str, Any]] = []
        for folder in sorted(p for p in measure.iterdir() if p.is_dir() and (p / "poses.csv").is_file()):
            entry = by_stem.get(folder.name)
            if entry is None:
                raise fc.StepFailed(f"{folder.name}: no manifest entry with that name")
            if entry["category"] not in group_of:
                raise fc.StepFailed(f"{folder.name}: category {entry['category']} is in no group")
            mesh = fc.REPO / CFG["records"]["mesh_dir"] / entry["file"]
            if not mesh.is_file():
                raise Incomplete(f"mesh file not present: {CFG['records']['mesh_dir']}/{entry['file']}")
            digest = fc.sha256_file(mesh)
            if digest != entry["obj_sha256"]:
                raise fc.StepFailed(f"{entry['file']}: sha256 {digest}, manifest {entry['obj_sha256']}")
            table.append({"name": folder.name, "group": group_of[entry["category"]], "type": entry["category"],
                          "mesh": (CFG["records"]["mesh_dir"] + "/" + entry["file"]),
                          "poses": f"{CFG['records']['run']}/{CFG['records']['measure_dir']}/{folder.name}/poses.csv"})
        table.sort(key=lambda r: r["name"])
        if ctx.mode != "quick" and len(table) != int(CFG["expected_meshes"]):
            raise Incomplete(f"{len(table)} measured meshes in idea 85's run, expected {CFG['expected_meshes']}")
        per = ctx.p["meshes_per_category"]
        if per is not None:
            kept: List[Dict[str, Any]] = []
            for g in CFG["categories"]:
                kept += [r for r in table if r["group"] == g][: int(per)]
            table = kept
        ctx.stage_dir.mkdir(parents=True, exist_ok=True)
        path = ctx.stage_dir / "meshes.json"
        path.write_text(json.dumps(table, indent=1), encoding="utf-8")
        return {"meshes_file": _rel(ctx, path)}
    return Stage("source", fn, "pins of the panel module, the tools, idea 85's manifest and state; the meshes and sha256")


def panel_stage() -> Stage:
    @guarded
    def fn(ctx: Context):
        table = _table(ctx)
        BP = _load_panel()
        out = ctx.stage_dir
        out.mkdir(parents=True, exist_ok=True)
        try:
            BP.require_tool(BP.STRUCTSEL, "nosp_structsel")
            BP.require_tool(BP.LBVH_TOOL, "idea 72 cpp/build_tool.bat")
        except BP.ToolMissing as exc:
            raise Incomplete(str(exc)) from exc
        problems: List[str] = []
        for row in table:
            target = out / f"costs_{row['name']}.npz"
            if target.is_file():  # finished earlier in this run: reuse it, do not count it again
                with np.load(target) as z:
                    if z["costs"].shape[0] == VIEWS:
                        continue
            folder = out / row["name"]
            folder.mkdir(parents=True, exist_ok=True)
            poses_csv = fc.REPO / row["poses"]
            try:
                counted = BP.panel_costs(["--mesh", fc.REPO / row["mesh"]], poses_csv, folder, int(CFG["rays"]),
                                         runner=fc.run, configs={"B": BP.CONFIG_B})
            except BP.ToolMissing as exc:
                raise Incomplete(str(exc)) from exc
            missing = [f for f in FAMILIES if f not in counted]
            if missing:
                problems.append(f"{row['name']}: not counted: {', '.join(missing)}")
                continue
            costs = np.stack([np.asarray(counted[f], dtype=np.float64) for f in FAMILIES], axis=1)
            if costs.shape[0] != VIEWS:
                problems.append(f"{row['name']}: {costs.shape[0]} counted views, expected {VIEWS}")
                continue
            if not np.isfinite(costs).all():
                problems.append(f"{row['name']}: a family is missing on some view (non-finite count)")
                continue
            if not (costs > 0.0).all():
                problems.append(f"{row['name']}: a counted cost is zero or negative")
                continue
            poses = Q.read_pose_rows(poses_csv)
            pk = Q.pose_keys(poses, DIRS)
            if len(pk["keys"]) != VIEWS:
                raise fc.StepFailed(f"{row['name']}: {len(pk['keys'])} poses, expected {VIEWS}")
            shell_r = [float(pk["radius"][pk["shells"] == s].mean()) for s in range(int(pk["shells"].max()) + 1)]
            if any(b <= a for a, b in zip(shell_r, shell_r[1:])):
                raise fc.StepFailed(f"{row['name']}: the views are not in increasing shells of {DIRS} directions")
            np.savez(target, costs=Q.clean_costs(costs), keys=pk["keys"], dirs=pk["dirs"],
                     dir_keys=pk["dir_keys"], shells=pk["shells"])
        if problems:
            raise Incomplete(f"panel incomplete for {len(problems)} mesh(es): " + "; ".join(problems))
        return {"costs_dir": _rel(ctx, out)}
    return Stage("panel", fn, "per mesh: idea 72's panel_costs on idea 85's poses, counted per family, keys per view")


def buckets_stage() -> Stage:
    @guarded
    def fn(ctx: Context):
        table = _table(ctx)
        out = ctx.stage_dir
        out.mkdir(parents=True, exist_ok=True)
        p = ctx.p
        seeds = _seeds(ctx)
        for row in table:
            z = _cost_npz(ctx, row["name"])
            costs, keys, dirs, dkeys = Q.clean_costs(z["costs"]), z["keys"], z["dirs"], z["dir_keys"]
            arrays: Dict[str, np.ndarray] = {}
            splits: Dict[str, Dict[str, np.ndarray]] = {}
            for si, split in enumerate(SPLITS):
                train, held, held_dirs = Q.split_held_rows(
                    dirs, dkeys, split, stride=int(CFG["interleaved_stride"]),
                    cap_threshold=float(CFG["cap_threshold"]))
                pt = Q.split_paths(keys, train, int(p["paths"]), int(p["frames"]), int(CFG["path_seed"]) + si)
                ph = Q.split_paths(keys, held, int(p["paths"]), int(p["frames"]), int(CFG["path_seed"]) + 100 + si)
                splits[split] = {"train": train, "held": held}
                for key, val in (("train", train), ("held", held), ("held_dirs", held_dirs),
                                 ("paths_train", pt), ("paths_held", ph)):
                    arrays[f"{split}_{key}"] = np.asarray(val, dtype=np.int64)
            np.savez(out / f"splits_{row['name']}.npz", **arrays)

            record: Dict[str, Any] = {}
            for split in SPLITS:
                train = splits[split]["train"]
                fit, val = Q.inner_split(train, dirs)
                record[split] = {}
                for seed in seeds:
                    k, tried = Q.choose_k(keys, costs, fit, val, p["candidate_ks"], seed, ITERS)
                    sel = Q.train_view_buckets(keys, costs, train, k, seed, ITERS)
                    kd, tried_d = Q.choose_k(dkeys, costs, fit, val, p["candidate_ks"], seed, ITERS)
                    dirb = Q.train_view_buckets(dkeys, costs, train, kd, seed, ITERS)
                    record[split][str(seed)] = {
                        "k": int(k), "k_inner": {str(a): float(b) for a, b in tried.items()},
                        "centres": sel["centres"].tolist(), "families": sel["families"].tolist(),
                        "empty": int(sel["empty"]), "global_family": int(sel["fallback"]),
                        "dir_k": int(kd), "dir_k_inner": {str(a): float(b) for a, b in tried_d.items()},
                        "dir_centres": dirb["centres"].tolist(), "dir_families": dirb["families"].tolist(),
                    }
            (out / f"buckets_{row['name']}.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
        return {"buckets_dir": _rel(ctx, out)}
    return Stage("buckets", fn, "per mesh, split, seed: k by inner split, buckets on training views, direction-only "
                                 "buckets, the walks of each split")


def envelopes_stage() -> Stage:
    @guarded
    def fn(ctx: Context):
        table = _table(ctx)
        out = ctx.stage_dir
        out.mkdir(parents=True, exist_ok=True)
        seeds = _seeds(ctx)
        for row in table:
            z = _cost_npz(ctx, row["name"])
            costs, keys = Q.clean_costs(z["costs"]), z["keys"]
            with np.load(ctx.root / ctx.out["buckets_dir"] / f"splits_{row['name']}.npz") as sp:
                probes = {s: sp[f"{s}_paths_train"] for s in SPLITS}
            bk = _json_in(ctx, "buckets_dir", f"buckets_{row['name']}.json")
            env: Dict[str, Dict[str, Any]] = {}
            for split in SPLITS:
                env[split] = {}
                for seed in seeds:
                    b = bk[split][str(seed)]
                    e = Q.fit_envelopes(keys, costs, np.asarray(b["centres"]), np.asarray(b["families"]),
                                        probes[split].ravel(), float(CFG["envelope_tol"]))
                    env[split][str(seed)] = e.tolist()
            (out / f"envelopes_{row['name']}.json").write_text(json.dumps(env), encoding="utf-8")
        return {"envelopes_dir": _rel(ctx, out)}
    return Stage("envelopes", fn, "per mesh, split, seed: the onion envelope of each bucket, on the training paths")


def guard_stage() -> Stage:
    @guarded
    def fn(ctx: Context):
        table = _table(ctx)
        seeds = _seeds(ctx)
        report: Dict[str, Any] = {"collapsed": [], "buckets_per_mesh": {}}
        for row in table:
            bk = _json_in(ctx, "buckets_dir", f"buckets_{row['name']}.json")
            per_seed = {}
            for seed in seeds:
                fams = bk[GATED][str(seed)]["families"]
                per_seed[str(seed)] = {"k": bk[GATED][str(seed)]["k"], "distinct_families": len(set(fams))}
                if len(set(fams)) <= 1:
                    report["collapsed"].append({"mesh": row["name"], "seed": seed, "family": FAMILIES[fams[0]]})
            report["buckets_per_mesh"][row["name"]] = per_seed
        out = ctx.stage_dir
        out.mkdir(parents=True, exist_ok=True)
        path = out / "guard_report.json"
        path.write_text(json.dumps(report, indent=1), encoding="utf-8")
        return {"guard_file": _rel(ctx, path)}
    return Stage("guard", fn, "buckets that all pick one family (reported; that category then fails the gate)")


def score_stage() -> Stage:
    @guarded
    def fn(ctx: Context):
        table = _table(ctx)
        out = ctx.stage_dir
        out.mkdir(parents=True, exist_ok=True)
        seeds = _seeds(ctx)
        scores: Dict[str, Any] = {"families": FAMILIES, "meshes": {}}
        for row in table:
            z = _cost_npz(ctx, row["name"])
            costs, keys, dirs, dkeys = Q.clean_costs(z["costs"]), z["keys"], z["dirs"], z["dir_keys"]
            bk = _json_in(ctx, "buckets_dir", f"buckets_{row['name']}.json")
            env = _json_in(ctx, "envelopes_dir", f"envelopes_{row['name']}.json")
            cells: Dict[str, Dict[str, Any]] = {}
            for split in SPLITS:
                with np.load(ctx.root / ctx.out["buckets_dir"] / f"splits_{row['name']}.npz") as sp:
                    held = sp[f"{split}_held"]
                    held_dirs = sp[f"{split}_held_dirs"]
                    paths = sp[f"{split}_paths_held"]
                cells[split] = {}
                for seed in seeds:
                    b = bk[split][str(seed)]
                    centres, fams = np.asarray(b["centres"]), np.asarray(b["families"])
                    dcent, dfams = np.asarray(b["dir_centres"]), np.asarray(b["dir_families"])
                    g = int(b["global_family"])
                    e = np.asarray(env[split][str(seed)])

                    fam_v, _ = Q.lookup(keys[held], centres, fams)
                    sel_v = costs[held, fam_v]
                    dfam_v, _ = Q.lookup(dkeys[held], dcent, dfams)
                    dir_v = costs[held, dfam_v]
                    glob_v = costs[held, g]
                    orc_v = costs[held].min(axis=1)

                    sel_p, dir_p, swaps = [], [], []
                    hits = lookups = frames = 0
                    for t in range(paths.shape[0]):
                        rows = paths[t]
                        on = Q.run_onion(keys[rows], rows, costs, centres, fams, e)
                        sel_p.append(on["cost"])
                        swaps.append(on["swaps"])
                        hits += on["hits"]
                        lookups += on["lookups"]
                        frames += on["frames"]
                        dir_p.append(Q.run_lookup(dkeys[rows], rows, costs, dcent, dfams)["cost"])
                    rows_all = paths.ravel()
                    sel_p = np.concatenate(sel_p)
                    dir_p = np.concatenate(dir_p)
                    glob_p = costs[rows_all, g]
                    orc_p = costs[rows_all].min(axis=1)

                    d_v, d_p = dirs[held], dirs[rows_all]

                    def dsum(vv: np.ndarray, vp: np.ndarray) -> np.ndarray:
                        return (np.bincount(d_v, weights=vv, minlength=DIRS)
                                + np.bincount(d_p, weights=vp, minlength=DIRS))

                    fam_dir = [dsum(costs[held, f], costs[rows_all, f]).tolist() for f in range(len(FAMILIES))]
                    cells[split][str(seed)] = {
                        "held_dirs": held_dirs.tolist(),
                        "sel_dir": dsum(sel_v, sel_p).tolist(),
                        "dir_dir": dsum(dir_v, dir_p).tolist(),
                        "glob_dir": dsum(glob_v, glob_p).tolist(),
                        "orc_dir": dsum(orc_v, orc_p).tolist(),
                        "fam_dir": fam_dir,
                        "views": int(len(held)), "frames": int(len(rows_all)),
                        "k": int(b["k"]), "dir_k": int(b["dir_k"]),
                        "families": fams.tolist(), "distinct_families": int(len(set(fams.tolist()))),
                        "swaps_per_path": swaps, "skip_rate": float(hits / frames) if frames else float("nan"),
                        "lookup_rate": float(lookups / frames) if frames else float("nan"),
                    }
            scores["meshes"][row["name"]] = {"group": row["group"], "type": row["type"], "splits": cells}
        path = out / "scores.json"
        path.write_text(json.dumps(scores), encoding="utf-8")
        return {"scores_file": _rel(ctx, path)}
    return Stage("score", fn, "per mesh, split, seed: views and path frames replayed; per-direction pooled sums")


def summary_stage() -> Stage:
    @guarded
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores_file"]).read_text(encoding="utf-8"))
        guard = json.loads((ctx.root / ctx.out["guard_file"]).read_text(encoding="utf-8"))
        p = ctx.p
        seeds = _seeds(ctx)
        out = ctx.stage_dir
        out.mkdir(parents=True, exist_ok=True)
        rows: List[Dict[str, Any]] = []
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "Gated split: `" + GATED + "` (cap protocol: unit direction y > " + str(CFG["cap_threshold"]) + ", on every "
                 "shell). Per category, each family taken one at a time: the median over the category's meshes of the "
                 "selector's pooled cost over that family's (views and path frames pooled, each mesh at its worst of the "
                 "seeds), and the upper end of the 95 % CI of that median, resampling whole held-out directions jointly "
                 "across the category's meshes.", ""]
        unearned: List[str] = []
        for g in CFG["categories"]:
            names = sorted(n for n in scores["meshes"] if scores["meshes"][n]["group"] == g)
            if len(names) < int(p["min_meshes"]):
                raise Incomplete(f"category {g} has {len(names)} measured meshes, fewer than {p['min_meshes']}")
            first = scores["meshes"][names[0]]["splits"][GATED][str(seeds[0])]
            held_dirs = np.asarray(first["held_dirs"], dtype=np.int64)
            for n in names:
                for s in seeds:
                    cell = scores["meshes"][n]["splits"][GATED][str(s)]
                    if np.asarray(cell["held_dirs"], dtype=np.int64).tolist() != held_dirs.tolist():
                        raise fc.StepFailed(f"{n}: held-out directions differ between meshes of {g}")
            draws = Q.split_bootstrap_draws(len(held_dirs), int(p["resamples"]), int(CFG["bootstrap_seed"]))

            per_family: Dict[str, Dict[str, Any]] = {}
            for f, fname in enumerate(FAMILIES):
                points: List[float] = []
                ratios: List[np.ndarray] = []
                for n in names:
                    cand = []
                    for s in seeds:
                        cell = scores["meshes"][n]["splits"][GATED][str(s)]
                        sel = np.asarray(cell["sel_dir"])[held_dirs].sum()
                        fam = np.asarray(cell["fam_dir"][f])[held_dirs].sum()
                        cand.append((float(sel / fam), s))
                    point, seed = max(cand)
                    cell = scores["meshes"][n]["splits"][GATED][str(seed)]
                    points.append(point)
                    ratios.append(Q.draw_ratios(np.asarray(cell["sel_dir"]), np.asarray(cell["fam_dir"][f]),
                                                held_dirs, draws))
                med, lo, hi = Q.category_median_ci(points, np.stack(ratios), float(CFG["ci_level"]))
                per_family[fname] = {"median": med, "ci_low": lo, "ci_high": hi}

            # Reported arms: the global family and the direction-only table. Each mesh at its worst seed (as the gate),
            # then the median over meshes. The oracle is reported at the first seed.
            def arm_ratio(arm: str) -> float:
                vals = []
                for n in names:
                    rs = []
                    for s in seeds:
                        cell = scores["meshes"][n]["splits"][GATED][str(s)]
                        num = np.asarray(cell["sel_dir"])[held_dirs].sum()
                        den = np.asarray(cell[arm])[held_dirs].sum()
                        rs.append(float(num / den))
                    vals.append(max(rs))
                return float(np.median(vals))

            vs_glob, vs_dir = arm_ratio("glob_dir"), arm_ratio("dir_dir")
            orc_vs_sel = []
            for n in names:
                cell = scores["meshes"][n]["splits"][GATED][str(seeds[0])]
                orc_vs_sel.append(float(np.asarray(cell["orc_dir"])[held_dirs].sum()
                                        / np.asarray(cell["sel_dir"])[held_dirs].sum()))
            if vs_glob >= 1.0:
                unearned.append(f"{g}: the single global family is at least as good (selector / global median {vs_glob:.5f})")
            if vs_dir >= 1.0:
                unearned.append(f"{g}: the direction-only table is at least as good (selector / direction-only median "
                                f"{vs_dir:.5f})")
            worst_med = _worst([v["median"] for v in per_family.values()])
            worst_hi = _worst([v["ci_high"] for v in per_family.values()])
            rows.append({"unit": g, "worst_family_median_ratio": worst_med, "worst_family_ci_upper": worst_hi})
            ctx.metrics[f"{g}_worst_median"] = round(worst_med, 6)
            ctx.metrics[f"{g}_worst_ci_upper"] = round(worst_hi, 6)

            lines += [f"## {g} ({len(names)} meshes)", "",
                      "| family | median ratio (selector / family) | CI low | CI high (gated) | pass |",
                      "|---|---:|---:|---:|---|"]
            for fname, v in per_family.items():
                ok = v["median"] < BOUND and v["ci_high"] < BOUND
                lines.append(f"| `{fname}` | {v['median']:.5f} | {v['ci_low']:.5f} | {v['ci_high']:.5f} | "
                             f"{'pass' if ok else 'fail'} |")
            lines += ["", f"- single global family (no buckets), selector / global, median of worst seeds: {vs_glob:.5f}",
                      f"- direction-only table, selector / direction-only, median of worst seeds: {vs_dir:.5f}",
                      f"- oracle selector / selector, median (gated, seed {seeds[0]}): {float(np.median(orc_vs_sel)):.5f}",
                      ""]

        result = GATE_SPEC.evaluate(rows, expected=len(CFG["categories"]))
        ctx.metrics["unearned_categories"] = len({u.split(":")[0] for u in unearned})

        lines += ["## Per mesh (gated split, every seed)", "",
                  "| mesh | group | seed | k | distinct families | skip rate (onion) | swaps per path (mean) | "
                  "views | frames |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for n in sorted(scores["meshes"]):
            for s in seeds:
                c = scores["meshes"][n]["splits"][GATED][str(s)]
                lines.append(f"| {n} | {scores['meshes'][n]['group']} | {s} | {c['k']} | {c['distinct_families']} | "
                             f"{c['skip_rate']:.4f} | {float(np.mean(c['swaps_per_path'])):.2f} | {c['views']} | "
                             f"{c['frames']} |")
        lines += ["", "## Guard", ""]
        if guard["collapsed"]:
            lines += [f"- collapsed (all buckets one family): {c['mesh']} seed {c['seed']} `{c['family']}`"
                      for c in guard["collapsed"]]
        else:
            lines.append("- no mesh-seed collapsed to one family")
        lines += ["", "## Unearned marks", ""]
        lines += [f"- {u}" for u in unearned] or ["- none"]
        lines += ["", "## What this does not say", "",
                  "- Counted traversal cost, not frame time. " + NOT_IMPLEMENTED,
                  "- Octree, kd-tree, sparse spatial hash and idea 75's root-split BVH are not in the panel (see the "
                  "config). The panel decides the ceiling.",
                  "- The envelope tolerance (2 %), the inner split for k, and the walk paths are this build's choices "
                  "(see the config comments), not the plan's.",
                  "- Paths are nearest-neighbour walks over measured views, not camera orbits.",
                  "- The envelope uses 16 sectors over a half plane of (direction distance, log distance); the conformal "
                  "margin of idea 131 is not applied.", ""]
        report = out / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        note = DECLARED + ". " + NOT_IMPLEMENTED
        if unearned:
            note += " UNEARNED: " + "; ".join(unearned) + "."
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", fn, "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per category)")


_PARAMS_COMMON = dict(config=CFG, gate_status=CFG["gate_status"], seeds=SEEDS, views=VIEWS)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=_PARAMS_COMMON,
        full=dict(meshes_per_category=None, paths=int(CFG["paths"]), frames=int(CFG["frames"]),
                  resamples=int(CFG["bootstrap_resamples"]), candidate_ks=list(CFG["candidate_ks"]),
                  min_meshes=int(CFG["min_meshes_per_category"])),
        # Quick: two meshes per category, short walks, few resamples and k. Wiring only, never a verdict.
        quick=dict(meshes_per_category=int(CFG["quick"]["meshes_per_category"]), paths=int(CFG["quick"]["paths"]),
                   frames=int(CFG["quick"]["frames"]), resamples=int(CFG["quick"]["bootstrap_resamples"]),
                   candidate_ks=list(CFG["quick"]["candidate_ks"]), min_meshes=int(CFG["quick"]["min_meshes_per_category"])),
    ),
    stages=[source_stage(), panel_stage(), buckets_stage(), envelopes_stage(), guard_stage(), score_stage(),
            summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
