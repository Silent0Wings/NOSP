"""
Idea 72 - a baseline panel on varied meshes, on the shared pipeline engine.
Plan: .ignore/implementation/plan_baseline_panel.md

Most ideas ran on the bunny against one SAH. This flow counts a panel of partitioners (default SAH, flatbvh-sah,
tinybvh, bvh-index, uniform-grid, rtree, pca-oriented and a new LBVH) on a varied mesh set, on the same views and
rays, so a later gate can compare against more than one SAH. It makes no claim that any member is faster.

    build    cpp/build_tool.bat -> build-variants/x72/bin/nosp_x72_lbvh.exe (standalone, never in build/bin)
    measure  per mesh, cheapest first: disk check, time projection, dataset (shared cache), poses, the panel
    score    the gate's row criteria and the panel ratios per mesh; panel_costs.csv and panel_table.md
    summary  the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import baseline_panel as BP  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "panel.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
TABLE_MEMBERS: Tuple[str, ...] = tuple(CFG["table_members"])
NOT_MEASURED: Tuple[str, ...] = tuple(CFG["not_measured_members"])
MIN_FREE_GB = float(CFG["min_free_gb"])
MAX_PROJECTED_SECONDS = float(CFG["max_projected_seconds"])

GATE = ("for every mesh measured, at least 8 meshes: every countable panel member has a counted cost on every view, "
        "on the same poses and rays; the default SAH tree counted here reproduces the dataset's sahCost (pooled ratio "
        "within 0.001 of 1, worst view within 0.01 of 1); and the LBVH tool's own flatbvh-sah column equals "
        "nosp_structsel's within 1e-6 of the pooled cost.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("members_missing_views", "==", 0),
              Criterion("default_sah_pooled_error", "<=", 0.001),
              Criterion("default_sah_worst_view_error", "<=", 0.01),
              Criterion("flatbvh_tool_pooled_error", "<=", 1e-6)),
    quantifier_phrase="for every mesh measured",
    min_units=int(CFG["min_meshes"]),
    model_scored=False,
    baseline="none: a measurement check. The default SAH tree is the reference the panel ratios are taken against",
    min_views_full=int(CFG["directions"]), min_seeds_full=1,
    notes="counted composite (node tests x 1.0 + triangle tests x 1.2); each error is the absolute difference from 1 "
          "of a ratio; which member is best per mesh is reported, never gated; octree and kdtree are not measured "
          "(nosp_structsel records them as Uncounted)")

DECLARED = "Gate declared before any code or run (plan_baseline_panel.md section 2; owner_decisions.md round 13)"


# -- pure rules (tested without binaries) -----------------------------------------------------

def mesh_args(mesh: str) -> List[Any]:
    """The bunny is the tools' own SHA-checked default. Any other mesh is checked here, and passed by path."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def ordered_meshes(names: Sequence[str]) -> List[str]:
    """Cheapest first, by the config's approximate triangle counts (stable for ties)."""
    return sorted(names, key=lambda m: CFG["triangles"][m])


def check_free_space(free_bytes: float, min_free_gb: float, mesh: str) -> None:
    """INCOMPLETE, naming the free GB, when the disk is below `min_free_gb` before `mesh`."""
    free_gb = free_bytes / float(1024 ** 3)
    if free_gb < min_free_gb:
        raise Incomplete(f"disk: {free_gb:.2f} GB free before {mesh}, below min_free_gb {min_free_gb:g}; stopped")


def _scaled(basis: Mapping[str, Any], key: str, triangles: float) -> float:
    return float(basis[key]) * float(triangles) / float(basis["triangles"])


def project_seconds(previous: Optional[Mapping[str, Any]], generated: Optional[Mapping[str, Any]],
                    triangles: float) -> Optional[Dict[str, Any]]:
    """Projection for a mesh as the sum of two linear-in-triangles scalings:
      panel    from `previous` (the previous measured mesh: mesh, triangles, panel_seconds)
      datagen  from `generated` (the most recent mesh whose dataset was actually generated, not cached:
               mesh, triangles, datagen_seconds); 0 when no mesh has generated one yet, and the evidence says so.
    None without a previous measured mesh."""
    if previous is None or not previous.get("triangles") or previous["triangles"] <= 0:
        return None
    panel = _scaled(previous, "panel_seconds", triangles)
    if generated is not None and generated.get("triangles") and generated["triangles"] > 0:
        datagen = _scaled(generated, "datagen_seconds", triangles)
        basis = {"datagen_basis_mesh": generated["mesh"], "datagen_basis_triangles": generated["triangles"],
                 "datagen_basis_seconds": round(float(generated["datagen_seconds"]), 1)}
    else:
        datagen = 0.0
        basis = {"datagen_basis_mesh": None, "datagen_basis_triangles": None, "datagen_basis_seconds": None,
                 "datagen_note": "no mesh has generated a dataset yet (all cached), so datagen is projected as 0 s"}
    return {"panel_seconds": panel, "datagen_seconds": datagen, "total": panel + datagen,
            "previous_mesh": previous["mesh"], "previous_triangles": previous["triangles"],
            "previous_panel_seconds": round(float(previous["panel_seconds"]), 1), **basis}


def skip_record(mesh: str, triangles: float, projection: Mapping[str, Any], max_seconds: float) -> Dict[str, Any]:
    """A skipped mesh (projected over the limit) and all the evidence for it."""
    p = projection
    datagen_text = (f"datagen {p['datagen_seconds']:.0f} s from {p['datagen_basis_mesh']} "
                    f"({p['datagen_basis_seconds']} s for {p['datagen_basis_triangles']} triangles)"
                    if p["datagen_basis_mesh"] else "datagen 0 s (no mesh has generated a dataset yet)")
    return {"mesh": mesh, "triangles": triangles, **{k: (round(v, 1) if isinstance(v, float) else v) for k, v in p.items()},
            "projected_seconds": round(float(p["total"]), 1), "max_projected_seconds": max_seconds,
            "reason": f"projected {p['total']:.0f} s exceeds {max_seconds:g} s: panel {p['panel_seconds']:.0f} s from "
                      f"{p['previous_mesh']} ({p['previous_panel_seconds']} s for {p['previous_triangles']} triangles) + "
                      + datagen_text}


def missing_file_record(mesh: str, path: str) -> Dict[str, Any]:
    """A mesh whose optional download is not on disk: skipped, never an ERROR."""
    return {"mesh": mesh, "triangles": CFG["triangles"][mesh], "missing_path": path,
            "reason": f"mesh file not present: {path}"}


def mesh_missing_path(mesh: str) -> Optional[str]:
    """The config path of `mesh` when its file does not exist (the bunny is the tools' own and never missing here)."""
    entry = CFG["meshes"][mesh]
    if entry is None or (fc.REPO / entry["path"]).is_file():
        return None
    return str(entry["path"])


def dataset_tag(mesh: str, views: int, rays: int, seed: int, shells: str) -> str:
    """Shared-cache tag. The bunny's is the one S.datagen() writes; any other mesh adds 8 hex digits of its sha256,
    so a changed mesh file cannot reuse an old dataset."""
    entry = CFG["meshes"][mesh]
    name = mesh if entry is None else f"{mesh}_{entry['sha256'][:8]}"
    return f"{name}_v{views}_r{rays}_seed{seed}_shells" + shells.replace(",", "-")


def make_dataset(out: Path, **kw: Any) -> Tuple[Path, bool]:
    """fc.ensure_dataset, and whether it was served from the cache (it did no generation). Read from the dataset
    entry it records in the binary ledger."""
    mark = len(fc.BINARY_LEDGER)
    path = fc.ensure_dataset(out, **kw)
    entries = [e for e in fc.BINARY_LEDGER[mark:] if e.get("kind") == "dataset"]
    return Path(path), not (entries and entries[-1].get("source") == "generated")


def gate_row(mesh: str, score: Mapping[str, Any]) -> Dict[str, Any]:
    return {"unit": mesh, **{c.metric: score[c.metric] for c in GATE_SPEC.criteria}}


MEMBER_CONFIG = {"default-sah": "B", "flatbvh-sah": "A", **{m: "B" for m in ("tinybvh", "bvh-index", "uniform-grid",
                                                                              "rtree", "pca-oriented", "lbvh")}}


def member_config(member: str) -> str:
    return "A" if member.startswith("A/") else MEMBER_CONFIG[member]


def _fmt(v: float) -> str:
    return f"{v:.6f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"


def member_note(member: str, config: str, entrants: Optional[Mapping[str, Mapping[str, Any]]]) -> str:
    """The entrant's own config string from nosp_structsel's entrants.csv at the member's config, so a member that
    ignores PartitionConfig (tinybvh, bvh-index, rtree) says so. The LBVH is not a structsel entrant."""
    if member.endswith("lbvh"):
        return "nosp_x72_lbvh: bucket and depth are honoured"
    name = "flatbvh-sah" if member == "default-sah" else member[2:] if member.startswith("A/") else member
    return str(((entrants or {}).get(config) or {}).get(name, {}).get("config", ""))


def panel_csv_rows(mesh: str, score: Mapping[str, Any],
                   entrants: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[List[str]]:
    """mesh, member, config, pooled composite, ratio to default SAH, note. Every measured column, A and B, then the
    members that are not measured. `entrants` is {config: {name: {"config": ...}}} as saved by the measure stage."""
    rows: List[List[str]] = []
    for member, value in score["pooled"].items():
        cfg = member_config(member)
        rows.append([mesh, member, cfg, repr(float(value)), repr(float(score["ratios"][member])),
                     member_note(member, cfg, entrants)])
    for member in NOT_MEASURED:
        rows.append([mesh, member, "B", "not measured", "not measured", member_note(member, "B", entrants)])
    return rows


def panel_table_md(scores: Mapping[str, Mapping[str, Any]], reasons: Mapping[str, str],
                   skipped: Sequence[Mapping[str, Any]], title: str = "") -> str:
    """Mesh rows, member columns, ratio to the default SAH (pooled). The best member of each row is in bold and
    named in the last column. octree and kdtree read `not measured`. Skipped meshes are listed with their evidence."""
    cols = list(TABLE_MEMBERS) + list(NOT_MEASURED)
    lines = [f"# {title}panel table: pooled counted cost, ratio to the default SAH", "",
             "A ratio below 1 is a cheaper counted cost than the default SAH tree on the same views and rays "
             "(config B for the default SAH, tinybvh, bvh-index, uniform-grid, rtree, pca-oriented and lbvh; "
             "config A for flatbvh-sah). Counted cost only: no timing. The best member is reported, never gated. "
             "`uniform-grid` is counted by a DDA, so its node tests are cell steps and not box tests.", "",
             "| mesh | " + " | ".join(cols) + " | best |", "|---|" + "---:|" * len(cols) + "---|"]
    for mesh, score in scores.items():
        best = BP.best_member(score["ratios"])
        cells = []
        for m in TABLE_MEMBERS:
            v = score["ratios"].get(m, math.nan)
            missing = score["missing_by_member"].get(m, 0)
            text = _fmt(v) if math.isfinite(v) else f"n/a ({missing} views missing)"
            cells.append(f"**{text}**" if m == best else text)
        cells += ["not measured"] * len(NOT_MEASURED)
        lines.append(f"| {mesh} | " + " | ".join(cells) + f" | {best or 'none'} |")
    lines += ["", "## Not measured", ""]
    for member in NOT_MEASURED:
        lines.append(f"- `{member}`: not measured. nosp_structsel's reason: {reasons.get(member, 'not recorded')}")
    lines += ["", "## Skipped meshes", ""]
    lines += ([f"- {s['mesh']}: {s['reason']}" for s in skipped] or ["- none"])
    lines.append("")
    return "\n".join(lines)


# -- stages -----------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        S.require_binary("nosp_datagen.exe", "nosp_datagen (dataset and pose generator)")
        S.require_binary("nosp_structsel.exe", "nosp_structsel (plan_per_view_structure_selection.md)")
        proc = fc.run([IDEA / "cpp" / "build_tool.bat"], log=ctx.stage_dir / "build_tool.log", ok_codes=(0, 2))
        if proc.returncode == 2:  # the bat's own code for a missing toolchain piece (vcvars64, cmake or ninja)
            tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not BP.LBVH_TOOL.is_file():
            raise Incomplete(f"{BP.LBVH_TOOL.name} was not produced by cpp/build_tool.bat; the panel cannot be measured without it")
        return {"lbvh_tool": BP.LBVH_TOOL.relative_to(fc.REPO).as_posix()}
    return Stage("build", fn, "cpp/build_tool.bat -> build-variants/x72/bin/nosp_x72_lbvh.exe")


def _npz_key(member: str) -> str:
    return member.replace("/", ".")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        gen = S.require_binary("nosp_datagen.exe", "nosp_datagen (dataset and pose generator)")
        views, rays, shells, seed = int(ctx.p["views"]), int(ctx.p["rays"]), ctx.p["shells"], int(ctx.p["datagen_seed"])
        want = views * len(shells.split(","))
        measured: Dict[str, Any] = {}
        skipped: List[Dict[str, Any]] = []
        previous: Optional[Dict[str, Any]] = None    # previous measured mesh: its panel seconds
        generated: Optional[Dict[str, Any]] = None   # most recent mesh whose dataset was generated, not cached
        for mesh in ordered_meshes(ctx.p["mesh_names"]):
            check_free_space(shutil.disk_usage(ctx.stage_dir).free, MIN_FREE_GB, mesh)
            absent = mesh_missing_path(mesh)  # before mesh_args: a missing optional download is a skip, not an ERROR
            if absent is not None:
                skipped.append(missing_file_record(mesh, absent))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            triangles = CFG["triangles"][mesh]
            projection = project_seconds(previous, generated, triangles)
            if projection is not None and projection["total"] > MAX_PROJECTED_SECONDS:
                skipped.append(skip_record(mesh, triangles, projection, MAX_PROJECTED_SECONDS))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            args = mesh_args(mesh)  # a sha256 mismatch stays a hard StepFailed
            t0 = time.time()
            # The shared dataset cache. The bunny's tag is the one S.datagen() writes, so it is shared with other ideas.
            tag = dataset_tag(mesh, views, rays, seed, shells)
            dataset, cached = make_dataset(S.CACHE / f"{tag}.nospds", views=views, radius_scales=shells, rays=rays,
                                           seed=seed, existing=None, log_dir=folder,
                                           extra_args=[str(a) for a in args])
            t1 = time.time()
            poses = folder / "poses.csv"
            fc.run([gen, "--dump-poses", poses, *args, "--views", str(views), "--radius-scales", shells,
                    "--seed", str(seed)], log=folder / "dump_poses.log")
            if not poses.is_file():
                raise fc.StepFailed(f"nosp_datagen wrote no pose list at {poses}")
            pose_count = BP.read_pose_count(poses)
            if pose_count != want:
                raise fc.StepFailed(f"{mesh}: pose list has {pose_count} poses, expected {want}")
            sah = BP.dataset_sah_costs(dataset)
            if len(sah) != pose_count:
                raise fc.StepFailed(f"{mesh}: the dataset has {len(sah)} views but the pose list has {pose_count}")
            t2 = time.time()
            try:
                run = BP.panel_run(args, poses, folder / "panel", rays, runner=fc.run)
            except BP.ToolMissing as exc:
                raise Incomplete(str(exc)) from exc
            t3 = time.time()
            arrays = {_npz_key(k): v for k, v in run.costs.items()}
            arrays.update({f"tool.{c}": v for c, v in run.tool_flatbvh.items()})
            arrays["dataset_sah"] = sah
            np.savez(folder / "costs.npz", **arrays)
            (folder / "entrants.json").write_text(json.dumps(run.entrants, indent=1), encoding="utf-8")
            datagen_s, poses_s, panel_s = t1 - t0, t2 - t1, t3 - t2
            measured[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "triangles": triangles,
                              "datagen_seconds": round(datagen_s, 1), "datagen_cached": bool(cached),
                              "poses_seconds": round(poses_s, 1), "panel_seconds": round(panel_s, 1),
                              "seconds": round(t3 - t0, 1), "views": pose_count, "dataset": Path(dataset).as_posix()}
            previous = {"mesh": mesh, "triangles": triangles, "panel_seconds": panel_s}
            if not cached:
                generated = {"mesh": mesh, "triangles": triangles, "datagen_seconds": datagen_s}
        ctx.metrics["meshes_measured"] = len(measured)
        ctx.metrics["meshes_skipped"] = len(skipped)
        (ctx.stage_dir / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
        return {"measured": measured, "skipped": skipped}
    return Stage("measure", fn, "per mesh, cheapest first: disk check, time projection, dataset, poses, the panel")


def score_stage() -> Stage:
    def fn(ctx: Context):
        scores: Dict[str, Any] = {}
        reasons: Dict[str, str] = {}
        csv_rows: List[List[str]] = []
        for mesh, info in ctx.out["measured"].items():
            folder = ctx.root / info["dir"]
            data = np.load(folder / "costs.npz")
            costs = {(("A/" + k[2:]) if k.startswith("A.") else k): data[k]
                     for k in data.files if not k.startswith("tool.") and k != "dataset_sah"}
            tool = {k[len("tool."):]: data[k] for k in data.files if k.startswith("tool.")}
            score = BP.score_mesh(costs, tool, data["dataset_sah"])
            score["views"] = info["views"]
            scores[mesh] = score
            all_entrants = json.loads((folder / "entrants.json").read_text(encoding="utf-8"))
            for member in NOT_MEASURED:
                reasons.setdefault(member, all_entrants["B"][member]["reason"] or "no reason recorded")
            csv_rows += panel_csv_rows(mesh, score, all_entrants)
            for member in TABLE_MEMBERS:
                if member != "default-sah":
                    ctx.metrics[f"panel_ratio_{member.replace('-', '_')}_{mesh}"] = _rounded(score["ratios"][member])
            for c in GATE_SPEC.criteria:
                ctx.metrics[f"{c.metric}_{mesh}"] = _rounded(score[c.metric])
        import csv
        with open(ctx.stage_dir / "panel_costs.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["mesh", "member", "config", "pooled_composite", "ratio_to_default_sah", "note"])
            w.writerows(csv_rows)
        table = panel_table_md({m: s for m, s in scores.items()}, reasons, ctx.out["skipped"],
                               title=f"{IDEA.name} ({ctx.mode} run) ")
        (ctx.stage_dir / "panel_table.md").write_text(table, encoding="utf-8")
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        return {"scores": str(path), "panel_table": str(ctx.stage_dir / "panel_table.md"),
                "panel_costs": str(ctx.stage_dir / "panel_costs.csv")}
    return Stage("score", fn, "gate row criteria and panel ratios per mesh; panel_costs.csv, panel_table.md")


def _rounded(v: float) -> float:
    return round(float(v), 9) if math.isfinite(v) else float("nan")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = [gate_row(mesh, score) for mesh, score in scores.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "| mesh | triangles | missing views | default SAH pooled error | default SAH worst-view error | "
                 "tool vs structsel flatbvh-sah | gate | best member (reported) |",
                 "|---|---:|---:|---:|---:|---:|---|---|"]
        for mesh, score in scores.items():
            ok = "pass" if GATE_SPEC.unit_passes(gate_row(mesh, score)) else "fail"
            lines.append(f"| {mesh} | {ctx.out['measured'][mesh]['triangles']} | {score['members_missing_views']} | "
                         f"{_fmt(score['default_sah_pooled_error'])} | {_fmt(score['default_sah_worst_view_error'])} | "
                         f"{score['flatbvh_tool_pooled_error']:.3e} | {ok} | {BP.best_member(score['ratios']) or 'none'} |")
        lines += ["", "Panel ratios to the default SAH are in `panel_table.md` and `panel_costs.csv` (stage 03_score).", "",
                  "## Skipped meshes", ""]
        lines += ([f"- {s['mesh']}: {s['reason']}" for s in ctx.out["skipped"]] or ["- none"])
        lines += ["", "## What this does not say", "",
                  "- Counted cost only. No member is timed: spp_build_timer has no mesh option.",
                  "- octree and kdtree are not measured: nosp_structsel records them as Uncounted.",
                  "- Panel ratios are counted cost against the default SAH. They are not speed.",
                  "- Quick runs measure a few small meshes and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(shells=CFG["shells"], datagen_seed=CFG["datagen_seed"], config=CFG),
        full=dict(views=int(CFG["directions"]), rays=int(CFG["rays"]), mesh_names=list(MESHES),
                  expected_units=int(CFG["min_meshes"])),
        # Quick: far fewer views and the cheapest meshes only. It proves the wiring and is never a verdict.
        quick=dict(views=10, rays=16, mesh_names=ordered_meshes(MESHES)[:int(CFG["quick_meshes"])],
                   expected_units=int(CFG["quick_meshes"])),
    ),
    stages=[build_stage(), measure_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
