"""
Idea 57 - the bucket-table lead against SAH on meshes it never saw, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_bucket_table_vs_sah.md

The lead (.ignore/benchmark_results/buckets_table_2026-11-05/) cached 10 axis-plane trees on the bunny and
switched between them by camera direction, with no inference: 0.987-0.998 x SAH on the six replay paths.
One mesh, one seed, no gate, no CI. This flow runs the same recipe, untuned, on three meshes the lead never
saw, and gates them. The bunny is run and reported only, because the lead was found on its paths.

Per mesh, everything measured by the repository's tools:

    dataset      nosp_datagen with the lead's config, only the mesh changed (bunny: the lead's own file)
    select       nosp_bucket_select with the lead's settings: the bucket table (.nospbkt)
    single_tree  the one candidate with the lowest pooled dataset cost over the selection poses,
                 written as a one-entry table (same .nospbkt format, its plane checked bit for bit)
    replay       nosp_runtime_replay --predictor buckets on both tables: six paths, the same rays,
                 cost_tree against cost_sah each frame
    summary      pooled ratios, 30-frame block bootstrap within each path, paired across the arms

The owner declared the gate on 2026-11-06 (owner_decisions.md, 'Goal 2 decisions') before any code or run.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import bucket_core as B  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import nosp_schema as N  # type: ignore # noqa: E402  (tools/training, on the path via flow_common)
import stages as S  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "bucket_table.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
GATED: tuple = tuple(CFG["gated_meshes"])
REPORTED: tuple = tuple(CFG["reported_meshes"])
MESHES: tuple = (*REPORTED, *GATED)
PATHS: tuple = tuple(CFG["replay"]["paths"])
LEAD = {k: fc.REPO / v for k, v in CFG["lead"].items() if k != "replay_prefix"}

GATE = ("for every mesh the lead never saw (dragon_res4, dragon_res3, suzane_lvl_1): over the six "
        "nosp_runtime_replay paths, pooled bucket cost / pooled SAH cost < 1, and the upper bound of its 95 % "
        "block-bootstrap CI < 1, and the upper bound of the same CI on pooled bucket cost / pooled "
        "best-single-tree cost < 1")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", CFG["gate_max_ratio"]),
              Criterion("ratio_vs_sah_ci_upper", "<", CFG["gate_max_ci_upper"]),
              Criterion("ratio_vs_single_ci_upper", "<", CFG["gate_max_vs_single_ci_upper"])),
    quantifier_phrase="for every mesh the lead never saw",
    min_units=3,
    baseline="SAH (cost_sah) traced by nosp_runtime_replay on the same frames and rays; the best single "
             "candidate tree, replayed as a one-entry table, as the second baseline",
    notes="pooled cost_tree / cost_sah over 6 paths x 300 frames per mesh; 30-frame blocks resampled within "
          "each path, paired across arms; bunny run and reported, not gated; declared by the owner 2026-11-06 "
          "before any code or run")

DECLARED = "Gate declared by the owner on 2026-11-06 (owner_decisions.md, 'Goal 2 decisions'), before any code or run"
SELECT_EXE = fc.REPO / "build" / "tests" / "nosp_bucket_select.exe"  # CMake declares it after the tests output dir


# -- helpers ----------------------------------------------------------------------------

def require_select() -> Path:
    if not SELECT_EXE.is_file():
        raise Incomplete(f"{SELECT_EXE.relative_to(fc.REPO).as_posix()} is not built (owner: cached-partition-buckets); "
                         "the bucket table cannot be selected without it")
    return SELECT_EXE


def dataset_tag(mesh: str, p: Mapping[str, Any]) -> str:
    """S.datagen's tag for the bunny, the same pattern with the mesh name for the others."""
    return f"{mesh}_v{p['views']}_r{p['rays']}_seed{p['datagen_seed']}_shells{p['shells'].replace(',', '-')}"


def lead_config() -> Dict[str, str]:
    """The lead dataset's replayable flags (the "_" keys are metadata nosp_datagen ignores)."""
    raw = json.loads(LEAD["dataset_config"].read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def config_problems(mesh: str, recorded: Mapping[str, Any], p: Mapping[str, Any]) -> List[str]:
    """Differences between a dataset's PATH.config.json and the lead's with only the mesh changed. Views and
    rays are this run's (the lead's own in a full run). The mesh entry must be there for every mesh but the
    bunny (the lead's dataset names none); its file is checked by sha256 in the provenance, not by path."""
    want = {**lead_config(), "views": str(p["views"]), "rays": str(p["rays"])}
    got = {k: v for k, v in recorded.items() if not k.startswith("_") and k != "mesh"}
    problems = [f"{k}: {got.get(k)!r}, the lead's is {want.get(k)!r}" for k in sorted(set(want) | set(got)) if got.get(k) != want.get(k)]
    if ("mesh" in recorded) != (mesh != "bunny"):
        problems.append(f"mesh entry {recorded.get('mesh')!r}")
    return problems


def _prov(dataset: Path) -> Dict[str, Any]:
    return json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))


def bounds(prov: Mapping[str, Any]):
    return [prov[f"aabb_min_{a}"] for a in "xyz"], [prov[f"aabb_max_{a}"] for a in "xyz"]


def check_suggestion(sug: Mapping[str, Any], records: int) -> List[str]:
    """Problems between a suggestion.json and the lead's selector settings."""
    want = CFG["select"]
    problems = []
    if abs(float(sug["retention_threshold"]) - want["retention"]) > 1e-6:
        problems.append(f"retention {sug['retention_threshold']}")
    if abs(float(sug["epsilon_flat"]) - want["epsilon_flat"]) > 1e-6:
        problems.append(f"epsilon_flat {sug['epsilon_flat']}")
    for key, value in (("heldout_every", want["heldout_every"]), ("max_buckets", want["max_buckets"]),
                       ("chosen_source", want["chosen_source"]), ("candidates", want["candidates"]),
                       ("records", records)):
        if sug[key] != value:
            problems.append(f"{key} {sug[key]!r}, expected {value!r}")
    if sug["chosen_n"] != len(sug["buckets"]):
        problems.append(f"chosen_n {sug['chosen_n']} but {len(sug['buckets'])} buckets")
    return problems


def same_except_dataset(ours: Mapping[str, Any], lead: Mapping[str, Any]) -> bool:
    """The lead's suggestion.json and ours, ignoring only the dataset path string."""
    return {k: v for k, v in ours.items() if k != "dataset"} == {k: v for k, v in lead.items() if k != "dataset"}


def cross_check_mismatches(bucket: Mapping[str, Any], single: Mapping[str, Any], slot: int) -> tuple:
    """(frames checked, mismatches): where the bucket table's live tree is the single tree's plane, both
    replays ran the same tree on the same rays, so cost_tree must be identical."""
    active = np.asarray(bucket["active"])
    same = active == slot
    diff = np.asarray(bucket["cost"])[same] != np.asarray(single["cost"])[same]
    return int(same.sum()), int(diff.sum())


# -- stages -----------------------------------------------------------------------------

def meshes() -> Stage:
    def fn(ctx: Context):
        paths, shas = {}, {}
        for mesh in MESHES:
            spec = CFG["meshes"][mesh]
            path = fc.REPO / spec["path"]
            if not path.is_file():
                raise Incomplete(f"mesh {spec['path']} is missing (it is git-ignored); nothing to collect on")
            sha = fc.sha256_file(path)
            if sha != spec["sha256"]:
                raise fc.StepFailed(f"{spec['path']} has sha256 {sha}, the pinned one is {spec['sha256']}")
            paths[mesh], shas[mesh] = path.as_posix(), sha
        return {"mesh_paths": paths, "mesh_sha256": shas}
    return Stage("meshes", fn, "the four meshes, each checked against its pinned sha256")


def datasets() -> Stage:
    """Per mesh, the lead's datagen config with the mesh changed, cached in playground/_cache/datasets/."""
    def fn(ctx: Context):
        if ctx.dataset_override is not None:
            raise fc.StepFailed("--dataset is not supported: this flow collects one dataset per mesh")
        p = ctx.p
        lead = lead_config()
        if ctx.mode == "full":
            mine = {"views": str(p["views"]), "rays": str(p["rays"]), "seed": str(p["datagen_seed"]), "radius-scales": p["shells"]}
            if mine != lead:
                raise fc.StepFailed(f"the full run's datagen settings {mine} are not the lead's {lead}")
        out: Dict[str, str] = {}
        for mesh in MESHES:
            mesh_path = ctx.out["mesh_paths"][mesh]
            target = S.CACHE / f"{dataset_tag(mesh, p)}.nospds"
            extra: List[str] = []
            if mesh != "bunny":
                copied = ctx.stage_dir / f"{mesh}_datagen.config.json"
                copied.write_text(json.dumps({**lead, "mesh": mesh_path, "_copied_from": CFG["lead"]["dataset_config"]},
                                             indent=2), encoding="utf-8")
                extra = ["--config", str(copied)]
            print(f"  {mesh}: {target.name}", flush=True)
            ds = fc.ensure_dataset(target, views=p["views"], radius_scales=p["shells"], rays=p["rays"],
                                   seed=p["datagen_seed"], log_dir=ctx.stage_dir / mesh, extra_args=extra)
            if ctx.mode == "full" and mesh == "bunny" and ds.resolve() != LEAD["dataset"].resolve():
                raise fc.StepFailed(f"the bunny dataset is {ds}, not the lead's {LEAD['dataset']}")
            prov = _prov(ds)
            problems = []
            if not prov.get("complete") or prov["mesh_sha256"] != ctx.out["mesh_sha256"][mesh]:
                problems.append(f"mesh {prov.get('mesh_sha256')} / complete {prov.get('complete')}")
            if int(prov["record_count"]) != int(p["views"]) * len(p["shells"].split(",")) or int(prov["orbit_view_count"]) != int(p["views"]):
                problems.append(f"{prov['record_count']} records over {prov['orbit_view_count']} directions")
            if abs(prov["ct"] - CFG["expected_ct"]) > 1e-6 or abs(prov["ci"] - CFG["expected_ci"]) > 1e-6:
                problems.append(f"Ct {prov['ct']}, Ci {prov['ci']}")
            recorded = json.loads(Path(str(ds) + ".config.json").read_text(encoding="utf-8"))
            problems += [f"config {x}" for x in config_problems(mesh, recorded, p)]
            if problems:
                raise fc.StepFailed(f"{ds.name}: " + "; ".join(problems))
            out[mesh] = str(ds)
            ctx.metrics[f"triangles_{mesh}"] = float(prov["triangle_count"])
        return {"datasets": out}
    return Stage("datasets", fn, "nosp_datagen per mesh with the lead's config, mesh changed (shared cache)")


def select() -> Stage:
    def fn(ctx: Context):
        exe = require_select()
        sel = CFG["select"]
        got: Dict[str, Dict] = {}
        for mesh in MESHES:
            out_dir = ctx.stage_dir / mesh
            table = out_dir / "buckets.nospbkt"
            fc.run([exe, "--dataset", ctx.out["datasets"][mesh], "--out", out_dir, "--retention", str(sel["retention"]),
                    "--heldout-every", str(sel["heldout_every"]), "--max-buckets", str(sel["max_buckets"]),
                    "--write-buckets", table, "--mesh", ctx.out["mesh_paths"][mesh]], log=out_dir / "select.log")
            sug = json.loads((out_dir / "suggestion.json").read_text(encoding="utf-8"))
            records = int(_prov(Path(ctx.out["datasets"][mesh]))["record_count"])
            problems = check_suggestion(sug, records)
            if problems:
                raise fc.StepFailed(f"{mesh}: the selector did not run with the lead's settings: {problems}")
            if ctx.mode == "full" and mesh == "bunny":
                lead = json.loads(LEAD["suggestion"].read_text(encoding="utf-8"))
                if not same_except_dataset(sug, lead) or table.read_bytes() != LEAD["bucket_file"].read_bytes():
                    raise fc.StepFailed("the bunny selection does not reproduce the lead's suggestion.json and bunny.nospbkt")
                ctx.metrics["lead_selection_reproduced"] = 1.0
            got[mesh] = {"dir": str(out_dir), "table": str(table), "buckets": sug["buckets"], "heldout_poses": sug["heldout_poses"]}
            ctx.metrics[f"buckets_{mesh}"] = float(sug["chosen_n"])
            ctx.metrics[f"selection_coverage_{mesh}"] = float(sug["selection"]["coverage"])
            if sug.get("heldout"):
                ctx.metrics[f"heldout_coverage_{mesh}"] = float(sug["heldout"]["coverage"])
        return {"selections": got}
    return Stage("select", fn, "nosp_bucket_select with the lead's settings: the bucket table per mesh")


def single_tree() -> Stage:
    """The best single tree, from the dataset's measured cost vectors over the selection poses only, written
    as a one-entry .nospbkt. Its plane is computed as AxisCandidatePlane does; the stage refuses to go on
    unless that reconstruction reproduces every plane and the look centre the selector wrote for the mesh."""
    def fn(ctx: Context):
        got: Dict[str, Dict] = {}
        for mesh in MESHES:
            info = ctx.out["selections"][mesh]
            ds = Path(ctx.out["datasets"][mesh])
            header, records = N.load_nosp_dataset(ds)
            if abs(header.ct - CFG["expected_ct"]) > 1e-6 or abs(header.ci - CFG["expected_ci"]) > 1e-6:
                raise fc.StepFailed(f"{ds.name}: Ct {header.ct}, Ci {header.ci}")
            rows = B.selection_rows(Path(info["dir"]) / "assignment.csv")
            if len(records) - len(rows) != int(info["heldout_poses"]) or (len(rows) and rows.max() >= len(records)):
                raise fc.StepFailed(f"{mesh}: {len(rows)} selection rows do not fit {len(records)} records "
                                    f"with {info['heldout_poses']} held out")
            costs = np.asarray(records["costVector"], np.float64)
            candidate = B.best_single_candidate(costs, rows)
            low, high = bounds(_prov(ds))
            table = B.read_nospbkt(Path(info["table"]))
            for slot, (c, plane) in enumerate(zip(info["buckets"], table.planes)):
                if B.plane_bytes(B.axis_candidate_plane(c, low, high)) != B.plane_bytes(plane):
                    raise fc.StepFailed(f"{mesh}: candidate {c} (slot {slot}) rebuilds to another plane than the "
                                        "selector wrote; the single tree would not be the candidate it names")
            if B.look_centre(low, high) != table.center:
                raise fc.StepFailed(f"{mesh}: the dataset bounds do not give the selector's look centre")
            path = ctx.stage_dir / f"{mesh}_single.nospbkt"
            path.write_bytes(B.single_tree_bytes(table, B.axis_candidate_plane(candidate, low, high)))
            slot = info["buckets"].index(candidate) if candidate in info["buckets"] else -1
            axis, step, _ = B.axis_candidate(candidate)
            pooled = B.pooled_candidate_costs(costs, rows)
            sah = float(np.asarray(records["sahCost"], np.float64)[rows].sum())
            got[mesh] = {"candidate": candidate, "axis": axis, "step": step, "table": str(path), "slot_in_buckets": slot,
                         "selection_vs_sah": float(pooled[candidate] / sah)}
            ctx.metrics[f"single_candidate_{mesh}"] = float(candidate)
            ctx.metrics[f"single_slot_in_buckets_{mesh}"] = float(slot)
            ctx.metrics[f"single_vs_sah_selection_poses_{mesh}"] = round(float(pooled[candidate] / sah), 6)
        return {"single": got}
    return Stage("single_tree", fn, "lowest pooled cost candidate over selection poses, as a one-entry .nospbkt")


def _replay(ctx: Context, exe: Path, mesh: str, arm: str, table: str, expect_buckets: int) -> Dict[str, Dict]:
    prefix = ctx.stage_dir / mesh / arm
    prefix.parent.mkdir(parents=True, exist_ok=True)  # the tool writes PREFIX_<path>.csv but makes no folder
    proc = fc.run([exe, "--predictor", "buckets", "--buckets", table, "--mesh", ctx.out["mesh_paths"][mesh], "--path", "all",
                   "--frames", str(ctx.p["frames"]), "--rays", str(ctx.p["replay_rays"]), "--out", prefix],
                  log=ctx.stage_dir / mesh / f"{arm}.log")
    line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("buckets: ")), "")
    if not line.startswith(f"buckets: {expect_buckets} buckets") or CFG["replay"]["hysteresis"] not in line:
        raise fc.StepFailed(f"{mesh} {arm}: the replay reports {line!r}, expected {expect_buckets} buckets and "
                            f"{CFG['replay']['hysteresis']!r}")
    rows: Dict[str, Dict] = {}
    for path in PATHS:
        cost = B.read_replay_csv(Path(f"{prefix}_{path}.csv"))
        extra = B.read_bucket_csv(Path(f"{prefix}_{path}_buckets.csv"))
        if len(cost["cost"]) != int(ctx.p["frames"]) or len(extra["active"]) != len(cost["cost"]):
            raise fc.StepFailed(f"{mesh} {arm} {path}: {len(cost['cost'])} frames, expected {ctx.p['frames']}")
        rows[path] = {"cost": cost["cost"].tolist(), "sah": cost["sah"].tolist(), "active": extra["active"].tolist(),
                      "flips": int(extra["flipped"].sum()), "used": int(len(np.unique(extra["active"])))}
    return rows


def replay() -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary("nosp_runtime_replay.exe", "runtime-inference-replay-runner")
        arms: Dict[str, Dict] = {}
        for mesh in MESHES:
            info, single = ctx.out["selections"][mesh], ctx.out["single"][mesh]
            bucket_rows = _replay(ctx, exe, mesh, "bucket", info["table"], len(info["buckets"]))
            single_rows = _replay(ctx, exe, mesh, "single", single["table"], 1)
            checked = 0
            for path in PATHS:
                b, s = bucket_rows[path], single_rows[path]
                if b["sah"] != s["sah"]:
                    raise fc.StepFailed(f"{mesh} {path}: the two tables did not trace the same SAH rows")
                if s["flips"] or any(s["active"]):
                    raise fc.StepFailed(f"{mesh} {path}: the one-entry table flipped")
                if single["slot_in_buckets"] >= 0:
                    frames, bad = cross_check_mismatches(b, s, single["slot_in_buckets"])
                    if bad:
                        raise fc.StepFailed(f"{mesh} {path}: on {bad} of {frames} frames the bucket table ran the single "
                                            "tree's plane and costs differ: the one-entry table is not that tree")
                    checked += frames
            ctx.metrics[f"single_tree_cross_checked_frames_{mesh}"] = float(checked)
            if ctx.mode == "full" and mesh == "bunny":
                for path in PATHS:
                    for suffix in ("", "_buckets"):
                        ours = ctx.stage_dir / mesh / f"bucket_{path}{suffix}.csv"
                        theirs = LEAD["replay_dir"] / f"{CFG['lead']['replay_prefix']}_{path}{suffix}.csv"
                        if ours.read_bytes() != theirs.read_bytes():
                            raise fc.StepFailed(f"the bunny replay {ours.name} does not reproduce the lead's {theirs.name}")
                ctx.metrics["lead_replay_reproduced"] = 1.0
            arms[mesh] = {"bucket": bucket_rows, "single": single_rows}
        path = ctx.stage_dir / "arms.json"
        path.write_text(json.dumps(arms), encoding="utf-8")
        return {"arms": str(path)}
    return Stage("replay", fn, "nosp_runtime_replay --predictor buckets: bucket table and single tree, six paths")


def _ci_text(ci: Sequence[float]) -> str:
    return f"{ci[0]:.5f} [{ci[1]:.5f}, {ci[2]:.5f}]"


def _mesh_section(mesh: str, m: Mapping[str, Any], ctx: Context, gated: bool) -> List[str]:
    single, sel = ctx.out["single"][mesh], ctx.out["selections"][mesh]
    where = f"slot {single['slot_in_buckets']} of the table" if single["slot_in_buckets"] >= 0 else "not in the table"
    lines = [f"### {mesh} ({'gated' if gated else 'reported, not gated'})", "",
             f"{int(ctx.metrics.get(f'triangles_{mesh}', 0))} triangles. {len(sel['buckets'])} buckets {sel['buckets']}. "
             f"Best single tree: candidate {single['candidate']} (axis {single['axis']}, step {single['step']}, {where}); "
             f"on the selection poses it costs {single['selection_vs_sah']:.5f} x SAH.", "",
             f"Pooled over {len(m['paths'])} paths x {m['frames']} frames: bucket / SAH {_ci_text(m['bucket_vs_sah'])}, "
             f"bucket / single tree {_ci_text(m['bucket_vs_single'])}, single tree / SAH {_ci_text(m['single_vs_sah'])}. "
             f"Mean of per-frame bucket / SAH (the lead's statistic): {m['bucket_mean_frame_ratio']:.5f}.", "",
             "| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for path, share in zip(m["paths"], m["sah_share_per_path"]):
        r = m["per_path"][path]
        lines.append(f"| {path} | {share:.3f} | {r['bucket_vs_sah']:.5f} | {r['single_vs_sah']:.5f} | {r['bucket_vs_single']:.5f} | "
                     f"{r['bucket_mean_frame_ratio']:.5f} | {r['flips']} | {r['buckets_used']} |")
    return lines + [""]


def limits(rays: int) -> List[str]:
    return ["## What this does not show", "",
            f"- **The cost is the proxy** Ct * boxes + Ci * triangles on a {rays} x {rays} ray grid per frame, not wall time.",
            *LIMITS]


LIMITS = ["- **Swap time is not counted.** A flip is charged nothing, and the lookup's time is not compared.",
          "- **One seed per mesh.** The direction lattice is the lead's (nosp_datagen's scatter ignores --seed), so the "
          "CI covers which replay blocks were drawn, not which dataset or bucket table was.",
          "- **The replay paths are deterministic and scripted**, and they are the lead's six. A CI over their blocks says "
          "nothing about other camera motion. Static and jitter hold one pose, so their blocks barely vary.",
          "- **Bunny is the lead's own mesh and paths**, so it is reported, not gated.", ""]


def summary() -> Stage:
    def fn(ctx: Context):
        arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
        block, frames = int(CFG["block_frames"]), int(ctx.p["frames"])
        draws = B.split_block_draws(len(PATHS), frames // block, int(ctx.p["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
        measured = {}
        for mesh in MESHES:
            one = {arm: {p: {k: np.asarray(v) if k in ("cost", "sah") else v for k, v in rows.items()}
                         for p, rows in arms[mesh][arm].items()} for arm in ("bucket", "single")}
            measured[mesh] = B.measure_mesh(one, PATHS, block=block, draws=draws, level=float(CFG["ci_level"]))
        result = GATE_SPEC.evaluate(B.gate_rows(measured, GATED))
        notes = []
        for mesh, m in measured.items():
            ctx.metrics[f"bucket_vs_sah_{mesh}"] = round(m["bucket_vs_sah"][0], 5)
            ctx.metrics[f"bucket_vs_sah_ci_upper_{mesh}"] = round(m["bucket_vs_sah"][2], 5)
            ctx.metrics[f"bucket_vs_single_{mesh}"] = round(m["bucket_vs_single"][0], 5)
            ctx.metrics[f"bucket_vs_single_ci_upper_{mesh}"] = round(m["bucket_vs_single"][2], 5)
            ctx.metrics[f"single_vs_sah_{mesh}"] = round(m["single_vs_sah"][0], 5)
            ctx.metrics[f"bucket_mean_frame_ratio_{mesh}"] = round(m["bucket_mean_frame_ratio"], 5)
            notes.append(f"{mesh} {m['bucket_vs_sah'][0]:.4f}")
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"frames per path: {frames}, replay rays: {ctx.p['replay_rays']} x {ctx.p['replay_rays']}, "
                 f"datagen: {ctx.p['views']} directions x {ctx.p['shells']} shells at {ctx.p['rays']} rays, "
                 f"blocks of {block} frames, {ctx.p['bootstrap_resamples']} resamples  ",
                 f"gate: {GATE}  ", f"{DECLARED}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} meshes pass**", "",
                 "| mesh | role | bucket / SAH [95 % CI] | bucket / single tree [95 % CI] | mean per-frame bucket / SAH | passes |",
                 "|---|---|---:|---:|---:|---|"]
        for mesh in MESHES:
            m = measured[mesh]
            ok = "yes" if mesh in GATED and mesh not in result.failing_units else ("no" if mesh in GATED else "-")
            lines.append(f"| {mesh} | {'gated' if mesh in GATED else 'reported'} | {_ci_text(m['bucket_vs_sah'])} | "
                         f"{_ci_text(m['bucket_vs_single'])} | {m['bucket_mean_frame_ratio']:.5f} | {ok} |")
        lines += ["", "## Per mesh", ""]
        for mesh in MESHES:
            lines += _mesh_section(mesh, measured[mesh], ctx, mesh in GATED)
        lines += limits(int(ctx.p["replay_rays"]))
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                               note=f"bucket / SAH: {'; '.join(notes)}. {DECLARED}")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, config=json.loads(CONFIG.read_text(encoding="utf-8"))),
        # The lead's settings: 1000 directions x 6 shells at 64 rays; replay defaults 300 frames, 32 rays.
        full=dict(views=1000, rays=64, frames=300, replay_rays=32, bootstrap_resamples=10000),
        quick=dict(views=8, rays=16, frames=60, replay_rays=16, bootstrap_resamples=200),
    ),
    stages=[meshes(), datasets(), select(), single_tree(), replay(), summary()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
