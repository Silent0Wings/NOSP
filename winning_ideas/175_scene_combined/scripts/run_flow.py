"""
Idea 175 (scene combined): the scene winners in one frame. Idea 166's scene (10, 40, 160 objects of nine meshes), each
frame = the sun's shadow pass (depth only, 4096 map) and then the shaded camera pass (1024) that samples the sun map.
Camera side: 171's per-object caches (onion4, network on a miss) or 168's stored tables (t145), or per-object frustum
culling. Sun side: 169's sun caster tables (t_sun) or all casters. Arms of the tool's frame mode: plain, plain_b (A/A
twin), all_all, comb_a (171 + 169), comb_b (168 + 169), only_171, only_168, only_169.

The gate: each combined arm is its own verdict unit (owner decisions 159 (o), 184 (9), 199). Holes (wrongly hidden parts,
pixels, dropped casters) are reported only. The sun is fixed per seed (idea 169's seeded rule).

Stages (the pipeline engine of playground/_shared):

    source     the pins; the scene sizes; the scene and path text files; the 171 and 168 mesh tables per seed (the 168
               tables are exported again by scripts/table_export.py and checked against the pins); the 169 sun mesh
               table; the seeded suns (asserted equal to the config)
    tool       the native tool at its pin: every self-check of the plan (failures are ERRORs), the teeth (injected
               differences must show), the frame checks (FRAME_MIXED, FRAME_CHECK for plain/plain_b/all_all must be 0,
               INDEPENDENCE_CHECK, SHADING_CHECK) and the reported lines (FRAME_CHECK of the other arms, bias, tab pixels)
    estimate   the plan of every run; the full-run minutes from the quick run's measured rates; ESTIMATE_MIN <n>
    timing     per run (size, path set, path, seed): the tool's frame mode, eight arms in shuffled rounds (GPU timers)
    score      frame ratios per run, the gate cells (95 % bootstrap over paths, worst seed), the A/A control, the best-part
               comparisons, the conditional table, the table of every arm, percentiles
    summary    gate_summary.md; reported_arms.json; breakdown.json; the GateSpec decision (full run only)

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
  python scripts/run_flow.py --help

A quick run (S10, the walk-through and slow sets, one seed) checks the wiring, the A/A control and the measured rates for
the estimate; it is never a result and ends INCOMPLETE. A full run needs the quick run first (its measured rates).
Plan: .ignore/implementation/plan_scene_combined.md.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

# The GPU tools need the discrete GPU (PLAYGROUND_RULES.md: the flow checks the renderer is the RTX 3080).
os.environ.setdefault("NvOptimusEnablement", "1")
os.environ.setdefault("AmdPowerXpressRequestHighPerformance", "1")

import time  # noqa: E402

import flow_common as fc  # type: ignore # noqa: E402
import flow_math as F  # noqa: E402
import scene_layout as L  # noqa: E402
import scene_text as T  # noqa: E402
import table_export as TE  # noqa: E402
import reported_arms as RA  # type: ignore # noqa: E402
import breakdown as BD  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from guard_report import GuardReport  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import refuse_cpu_training_env  # noqa: E402

CONFIG_NAME = "scene_combined.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
SCENE_DIR = fc.REPO / CFG["scene_dir"]
ARMS: List[str] = list(CFG["arms"])
COMB: List[str] = list(CFG["combined_arms"])
SINGLE: List[str] = list(CFG["single_arms"])
BASES: List[str] = list(CFG["baselines"])  # plain, all_all
PLAIN, ALL_ALL = BASES[0], BASES[1]
SIZES: List[str] = list(CFG["sizes"])
RENDERER = CFG["renderer_required"]
QUICK_RATES = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "quick_rates.json"
SUN_TABLE_DIR = fc.REPO / "playground" / "_output" / "169_scene_shadow_tables" / "tables"
SUN_169: Dict[str, str] = json.loads(
    (fc.REPO / "winning_ideas" / "169_scene_shadow_tables" / "configs" / "scene_shadow_tables.json").read_text(
        encoding="utf-8"))["sun_seed_dirs"]
LIMIT_MIN = float(CFG["estimate_limit_minutes"])
TARGET_MIN = float(CFG["estimate_target_minutes"])
WEIGHTS = "playground/_output/149_gpu_resident_visibility/full/05_export/{mesh}/seed{seed}_all.x149net"
DECLARED = ("DECLARED by the owner's answers (owner_decisions items 159 (o), 184 (9), 199): each combined arm is its own "
            "verdict unit; an arm passes when, at S10, S40 and S160, its whole frame time is below plain AND below all_all "
            "on the walk-through mix with a fixed sun, worst of the 3 seeds. Holes are reported only.")
GATE_SPEC = GateSpec(
    quantifier="any", unit="combined arm",
    criteria=(Criterion("med_plain", "<", 1.0), Criterion("hi_plain", "<", 1.0),
              Criterion("med_all_all", "<", 1.0), Criterion("hi_all_all", "<", 1.0)),
    quantifier_phrase=CFG["gate_quantifier_phrase"],
    min_units=len(COMB),
    model_scored=False,
    baseline="plain (per-object frustum culling in the camera pass, all casters in the sun pass) and all_all (everything "
             "in both passes): same tool, same frame loop, same device path, every cost of the combined frame inside",
    min_views_full=9, min_seeds_full=3,
    notes="an arm passes when at every size, on the walk-through mix with a fixed sun, the median over paths is below 1 and "
          "the 95 % bootstrap upper end is below 1 against each baseline, worst of the 3 seeds. The A/A control gates the whole "
          "run (INCOMPLETE), not an arm. Holes are reported, never a criterion. Slow, fast and in-place paths are conditional "
          "results only.")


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


def _sets(mode: str) -> Dict[str, List[str]]:
    return dict(CFG["quick"]["sets"]) if mode == "quick" else dict(CFG["sets"])


def _sizes(mode: str) -> List[str]:
    return list(CFG["quick"]["sizes"]) if mode == "quick" else SIZES


def _seeds(mode: str) -> List[int]:
    return [int(s) for s in (CFG["quick"]["seeds"] if mode == "quick" else CFG["seeds"])]


def _plan(mode: str, triangles: Dict[str, int], frames_per: Dict[str, int], fixed_s: float) -> Dict[str, Any]:
    """Every run of this mode: size, path set, path, seed. The arms, the rounds (warm-up + timed), the fixed cost per run."""
    sizes = _sizes(mode)
    runs = [[s, name, path, seed] for s in sizes for name, paths in _sets(mode).items() for path in paths
            for seed in _seeds(mode)]
    return {"sizes": {s: {"frames": int(frames_per[s]), "triangles": int(triangles[s])} for s in sizes},
            "runs": runs, "arms": ARMS, "rounds": int(CFG["rounds_total"]), "warmup": int(CFG["warmup"]),
            "fixed_s": float(fixed_s)}


def _rates_by_size(rates_s10: Dict[str, float], triangles: Dict[str, int]) -> Dict[str, Dict[str, float]]:
    """Each arm's quick frame time scaled by the scene's triangle total (a projection; the full run measures)."""
    base = float(triangles["S10"])
    return {arm: {s: rates_s10[arm] * float(triangles[s]) / base for s in triangles} for arm in rates_s10}


def _read_csv_run(path: Path) -> Dict[str, Any]:
    """The meta lines and the rows of one tool CSV."""
    meta: Dict[str, str] = {}
    body = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "=" in line:
                k, v = line[1:].split("=", 1)
                meta[k.strip()] = v.strip()
        else:
            body.append(line)
    return {"meta": meta, "rows": list(csv.DictReader(body))}


def _read_stats(path: Path) -> Dict[str, Dict[str, float]]:
    """The stats file: one row per arm (per-frame averages; -1 where not applicable)."""
    body = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    out: Dict[str, Dict[str, float]] = {}
    for row in csv.DictReader(body):
        out[row["arm"]] = {k: float(v) for k, v in row.items() if k != "arm"}
    return out


def _run_key(size: str, name: str, path: str, seed: int) -> str:
    return f"{size}_{name}_{path}_seed{seed}"


def _mesh_rows(text: str) -> List[List[str]]:
    return [ln.split() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]


# -- stages -------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        sizes: Dict[str, Dict[str, Any]] = {}
        scene_files: Dict[str, Dict[str, Any]] = {}
        speed: Dict[str, Dict[str, float]] = {}
        for s in ctx.p["sizes"]:
            lay = L.read_layout(SCENE_DIR / f"{s}.json")
            sizes[s] = {"objects": int(lay["objects_n"]), "triangles": int(lay["triangles_total"]),
                        "layout_sha256": lay["sha256"]}
            scene = T.write_scene_text(s, build=SCENE_DIR, out=ctx.stage_dir)
            paths = T.write_path_texts(s, build=SCENE_DIR, out=ctx.stage_dir)
            names = {p.name.split(".")[1]: p for p in paths}
            scene_files[s] = {"scene": _rel(ctx, scene), "paths": {n: _rel(ctx, p) for n, p in names.items()}}
            speed[s] = {}
            for n, p in names.items():
                frames = [line.split() for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
                speed[s][n] = round(F.mean_turn_deg([[float(v) for v in f] for f in frames]), 4)
        man = json.loads((SCENE_DIR / "scene_manifest.json").read_text(encoding="utf-8"))
        lay0 = L.read_layout(SCENE_DIR / f"{ctx.p['sizes'][0]}.json")
        # The suns: idea 169's seeded rule, asserted equal to the config values.
        # The suns are idea 169's seeded values (the rule itself is recomputed in tests/test_seeded_suns.py).
        suns: Dict[str, str] = {}
        for seed in _seeds(ctx.mode):
            want = CFG["sun_seed_dirs"][str(seed)]
            if SUN_169[str(seed)] != want:
                raise fc.StepFailed(f"the sun of seed {seed} differs from idea 169's value")
            suns[str(seed)] = want
        # The 169 sun mesh table: the same text as 169's configs file (its last column is the sun table).
        sun_table_text = (fc.REPO / CFG["meshes_sun_table_file"]).read_text(encoding="utf-8")
        mesh169 = ctx.stage_dir / "meshes_sun_tables.txt"
        mesh169.write_text(sun_table_text, encoding="utf-8")
        # Per seed: the 171 mesh table (networks), the 168 mesh table (its tables exported again and checked).
        mesh171: Dict[str, str] = {}
        mesh168: Dict[str, str] = {}
        exported: Dict[str, str] = {}
        for seed in _seeds(ctx.mode):
            l171 = [f"# idea 171 mesh table, seed {seed}: index path max_group rig_x rig_y rig_z unit network"]
            l168 = [f"# idea 168 mesh table, seed {seed}: index path max_group rig_x rig_y rig_z unit table"]
            for k, name in enumerate(CFG["meshes_pool"]):
                pool = man["pool"][name]
                rig = " ".join(f"{float(v):.9g}" for v in pool["rig_centre"])
                weights = WEIGHTS.format(mesh=name, seed=seed)
                if weights not in CFG["pins"]:
                    raise fc.StepFailed(f"the network {weights} is not pinned")
                l171.append(f"{k} {lay0['pool'][name]['path']} {int(CFG['max_group'])} {rig} "
                            f"{float(pool['unit_radius']):.9g} {weights}")
                tbl, csv_path = TE.export(name, seed, ctx.stage_dir / "tables")
                for f in (tbl, csv_path):
                    want = CFG["table168_pins"].get(f.name)
                    if want is None or fc.sha256_file(f) != want:
                        raise fc.StepFailed(f"exported {f.name} does not match its pin (idea 168 table)")
                    exported[f.name] = fc.sha256_file(f)
                l168.append(f"{k} {lay0['pool'][name]['path']} {int(CFG['max_group'])} {rig} "
                            f"{float(pool['unit_radius']):.9g} {Path(tbl).resolve().as_posix()}")
            p171 = ctx.stage_dir / f"meshes_seed{seed}.txt"
            p171.write_text("\n".join(l171) + "\n", encoding="utf-8")
            p168 = ctx.stage_dir / f"meshes168_seed{seed}.txt"
            p168.write_text("\n".join(l168) + "\n", encoding="utf-8")
            mesh171[str(seed)] = _rel(ctx, p171)
            mesh168[str(seed)] = _rel(ctx, p168)
        print("  scene sizes: " + ", ".join(f"{s} {v['objects']} objects {v['triangles']} triangles"
                                           for s, v in sizes.items()))
        print(f"  suns: " + ", ".join(f"seed {k} -> {v}" for k, v in suns.items()))
        return {"sizes": sizes, "scene_files": scene_files, "path_speed_deg": speed, "meshes171": mesh171,
                "meshes168": mesh168, "meshes169": _rel(ctx, mesh169), "suns": suns, "exported_tables": len(exported),
                "pins_checked": len(CFG["pins"])}
    return Stage("source", guarded(fn), "the pins; scene sizes; scene, path and mesh tables; the 27 exported 168 tables; suns")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        src = ctx.out
        seed = int(_seeds(ctx.mode)[0])
        c = CFG["check"]
        suns = src["suns"]
        sun = suns[str(seed)]
        s10 = src["scene_files"][c["size"]]
        scene = ctx.root / s10["scene"]
        path = ctx.root / s10["paths"][c["path"]]
        m171 = ctx.root / src["meshes171"][str(seed)]
        m168 = ctx.root / src["meshes168"][str(seed)]
        m169 = ctx.root / src["meshes169"]
        out: Dict[str, Any] = {}
        errors: List[str] = []

        def run(name: str, args: List[Any], ok=(0,)) -> str:
            log = ctx.stage_dir / "checks" / f"{name}.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            proc = fc.run([TOOL, "--mode", *args], cwd=fc.REPO, log=log, ok_codes=ok)
            return proc.stdout + proc.stderr

        def need(text: str, tag: str) -> str:
            found = [ln for ln in text.splitlines() if tag in ln]
            if not found:
                raise fc.StepFailed(f"expected a {tag} line from the tool, found none")
            return found[-1]

        # The GL layer and the renderer.
        text = run("selfcheck", ["selfcheck"])
        if RENDERER not in text:
            raise fc.StepFailed(f"selfcheck: the renderer is not the {RENDERER}")
        out["selfcheck"] = "ok" if "self-check ok" in text else "FAILED"
        if out["selfcheck"] != "ok":
            errors.append("selfcheck failed")
        text = run("scene_selfcheck", ["scene_selfcheck"])
        out["scene_selfcheck"] = "ok" if "scene self-check ok" in text else "FAILED"
        if out["scene_selfcheck"] != "ok":
            errors.append("scene_selfcheck failed")
        # Sun path (169): the order check, the shadow map pixels, the mixed-scene check (with its tooth).
        order = {}
        for sname in ctx.p["sizes"]:
            sc = ctx.root / src["scene_files"][sname]["scene"]
            text = run(f"sun_shadow_{sname}", ["sun_shadow_selfcheck", "--scene", sc, "--meshes", m169, "--sun", sun])
            line = need(text, "SHADOW_ORDER_CHECK")
            order[sname] = line
            if "differing_texels=0" not in line.split():
                errors.append(f"SHADOW_ORDER_CHECK {sname}: {line}")
        out["shadow_order"] = order
        pix = {}
        for sname in ctx.p["sizes"]:
            sc = ctx.root / src["scene_files"][sname]["scene"]
            text = run(f"sun_pixels_{sname}", ["sun_shadow_pixels_selfcheck", "--scene", sc, "--meshes", m169,
                                               "--suns", CFG["shadow_check_suns"]])
            lines = [ln for ln in text.splitlines() if "SHADOW_CHECK arm=" in ln]
            if len(lines) != 9:
                raise fc.StepFailed(f"{sname}: expected 9 SHADOW_CHECK lines, found {len(lines)}")
            for ln in lines:
                if ("arm=shadow_all " in ln or "arm=grp_frustum_tuned " in ln) and "differing_texels_pct=0.0000" not in ln:
                    errors.append(f"SHADOW_CHECK {sname}: {ln}")
            pix[sname] = lines
        out["shadow_pixels"] = {k: len(v) for k, v in pix.items()}
        text = run("sun_selfcheck", ["sun_selfcheck"])
        out["sun_selfcheck"] = "ok" if "self-check ok" in text else "FAILED"
        if out["sun_selfcheck"] != "ok":
            errors.append("sun_selfcheck failed")
        text = run("sun_mixed_check", ["sun_mixed_selfcheck", "--scene", scene, "--path", path, "--meshes", m169,
                                       "--sun", sun, "--frames", str(c["frames"])])
        mixed = need(text, "MIXED_CHECK differing=")
        if int(F.kv_line(mixed, "MIXED_CHECK")["differing"]) != 0:
            errors.append(f"sun mixed check: {mixed}")
        out["sun_mixed"] = mixed
        text = run("sun_mixed_tooth", ["sun_mixed_selfcheck", "--scene", scene, "--path", path, "--meshes", m169,
                                       "--sun", sun, "--frames", str(c["frames"]), "--inject-other-mesh", "1"], ok=(0, 1))
        tooth = need(text, "MIXED_CHECK differing=")
        if int(F.kv_line(tooth, "MIXED_CHECK")["differing"]) == 0:
            errors.append("sun mixed tooth: the injected draws did not differ")
        out["sun_mixed_tooth"] = tooth
        # Table path (168): the table self-check on the first table, the rows, the bins, the part check, the mixed check.
        text = run("tab_selfcheck", ["tab_selfcheck"])
        out["tab_selfcheck"] = "ok" if "self-check ok" in text else "FAILED"
        if out["tab_selfcheck"] != "ok":
            errors.append("tab_selfcheck failed")
        m168_rows = _mesh_rows((ctx.root / src["meshes168"][str(seed)]).read_text(encoding="utf-8"))
        first = m168_rows[0]
        tbl0 = Path(first[7])
        views0 = tbl0.with_name(tbl0.name.replace(".tbl", "_views.csv"))
        prefix = ctx.stage_dir / "checks" / "tab_table_check"
        text = run("tab_table", ["tab_table_selfcheck", "--table", tbl0, "--views", views0, "--out", prefix])
        line = need(text, "table self-check")
        out["tab_table"] = line
        if "failures 0" not in line:
            errors.append(f"tab_table_selfcheck: {line}")
        text = run("tab_rows", ["tab_rows_selfcheck", "--scene", scene, "--meshes", m168])
        line = need(text, "table rows self-check")
        out["tab_rows"] = line
        if "differing rows 0" not in line or "failures 0" not in line:
            errors.append(f"tab_rows_selfcheck: {line}")
        text = run("tab_bins", ["tab_bins_selfcheck", "--meshes", m168])
        line = need(text, "table bins self-check")
        out["tab_bins"] = line
        if "failures 0" not in line:
            errors.append(f"tab_bins_selfcheck: {line}")
        rig = first[3:6]
        unit = first[6]
        text = run("tab_part", ["tab_part_selfcheck", "--kind", "t145", "--table", tbl0, "--rig", ",".join(rig),
                                "--unit", unit, "--seed", str(seed)])
        line = need(text, "scene part self-check")
        out["tab_part"] = line
        if "FAILED" in text:
            errors.append(f"tab_part_selfcheck: {line}")
        text = run("tab_mixed", ["tab_mixed_selfcheck", "--scene", scene, "--path", path, "--meshes", m168,
                                 "--frames", str(c["frames"])])
        mixed = need(text, "MIXED_CHECK differing=")
        if int(F.kv_line(mixed, "MIXED_CHECK")["differing"]) != 0:
            errors.append(f"table mixed check: {mixed}")
        out["tab_mixed"] = mixed
        text = run("tab_mixed_tooth", ["tab_mixed_selfcheck", "--scene", scene, "--path", path, "--meshes", m168,
                                       "--frames", str(c["frames"]), "--inject-other-mesh", "1"], ok=(0, 1))
        tooth = need(text, "MIXED_CHECK differing=")
        if int(F.kv_line(tooth, "MIXED_CHECK")["differing"]) == 0:
            errors.append("table mixed tooth: the injected draws did not differ")
        out["tab_mixed_tooth"] = tooth
        text = run("tab_pixels", ["tab_drawn_pixels_selfcheck", "--scene", scene, "--path", path, "--meshes", m168,
                                  "--frames", str(c["frames"])])
        out["tab_pixels_reported"] = [ln for ln in text.splitlines() if "PIXEL_CHECK arm=" in ln]
        # The 171 cache family: the scene mixed-scene check with the three cache arms (failure = ERROR).
        text = run("scene_mixed_171", ["scene_mixed_selfcheck", "--scene", scene, "--path", path, "--meshes", m171,
                                       "--frames", str(c["scene_mixed_frames"]), "--arms", "v3,v2,onion4",
                                       "--min-frames", "32", "--zone-deg", str(CFG["zone_deg"]),
                                       "--slots", str(CFG["slots"])])
        mixed = need(text, "MIXED_CHECK differing=")
        if int(F.kv_line(mixed, "MIXED_CHECK")["differing"]) != 0:
            errors.append(f"171 mixed check: {mixed}")
        out["scene_mixed_171"] = mixed
        # The combined frame: the mixed check per arm (teeth first), the frame pixels, the independence, the shading.
        fargs = ["--scene", scene, "--path", path, "--meshes", m171, "--tables168", m168, "--tables169", m169,
                 "--sun", sun, "--res", str(CFG["res"]), "--zone-deg", str(CFG["zone_deg"]), "--slots", str(CFG["slots"])]
        text = run("frame_mixed", ["frame_mixed_selfcheck", *fargs, "--frames", str(c["frames"])])
        mixed_arms = F.parse_frame_mixed(text, ARMS)
        out["frame_mixed"] = mixed_arms
        for arm, r in mixed_arms.items():
            if r["camera_differing"] != 0 or r["casters_differing"] != 0:
                errors.append(f"FRAME_MIXED {arm}: camera {r['camera_differing']}, casters {r['casters_differing']}")
        text = run("frame_mixed_tooth_cam", ["frame_mixed_selfcheck", *fargs, "--frames", str(c["frames"]),
                                             "--inject-cam", "1", "--arms", "comb_a"], ok=(0, 1))
        line = F.parse_frame_mixed(text, ["comb_a"])["comb_a"]
        if line["camera_differing"] == 0:
            errors.append("FRAME_MIXED camera tooth: no difference for the injected camera list")
        out["frame_mixed_tooth_cam"] = line
        text = run("frame_mixed_tooth_sun", ["frame_mixed_selfcheck", *fargs, "--frames", str(c["frames"]),
                                             "--inject-sun", "1", "--arms", "comb_a,only_169"], ok=(0, 1))
        res = F.parse_frame_mixed(text, ["comb_a", "only_169"])
        out["frame_mixed_tooth_sun"] = res
        if res["comb_a"]["casters_differing"] == 0 or res["only_169"]["casters_differing"] == 0:
            errors.append("FRAME_MIXED sun tooth: no difference for the injected caster draws")
        text = run("frame_pixels", ["frame_pixels_selfcheck", *fargs, "--frames", str(c["frames"])])
        checks = F.parse_frame_checks(text, ARMS)
        out["frame_pixels"] = checks
        if "FRAME_CHECK_ERROR" in text:
            errors.append("FRAME_CHECK_ERROR: a must-be-zero arm (plain, plain_b, all_all) differs")
        for arm in (PLAIN, "plain_b", ALL_ALL):
            r = checks[arm]
            if r["sun_texels_differing_pct"] != 0 or r["image_differing_pct"] != 0 or \
                    r["hidden_parts_pct"] != 0 or r["hidden_pixels_pct"] != 0:
                errors.append(f"FRAME_CHECK {arm} must be all 0: {r}")
        out["frame_pixels_unmapped"] = [ln for ln in text.splitlines() if "FRAME_CHECK_UNMAPPED" in ln]
        text = run("independence", ["independence_selfcheck", *fargs, "--frames", str(c["frames"])])
        ind = F.parse_independence(text)
        out["independence"] = ind
        if ind["differing"] != 0 or ind["offscreen_casters_missing"] != 0 or ind["sun_map_differing_texels"] != 0:
            errors.append(f"INDEPENDENCE_CHECK: {ind}")
        text = run("shading", ["shading_selfcheck", "--scene", scene, "--path", path, "--meshes", m169, "--sun", sun,
                               "--frames", str(c["shading_frames"]), "--res", str(CFG["res"])])
        shade = F.parse_shading(text)
        out["shading"] = shade
        if shade["frustum_vs_all_differing_pixels"] != 0 or shade["sunmap_differing_texels"] != 0:
            errors.append(f"SHADING_CHECK: {shade}")
        text = run("bias", ["bias_selfcheck", *fargs, "--frames", str(c["shading_frames"])])
        out["bias_reported"] = F.parse_bias(text)
        (ctx.stage_dir / "checks" / "bias.txt").write_text(text, encoding="utf-8")
        out["check_errors"] = errors
        if errors:
            raise fc.StepFailed("ERROR: the tool's self-checks failed: " + "; ".join(errors[:6]))
        out.update({"tool": CFG["tool"], "tool_sha256": CFG["tool_sha256"], "renderer": RENDERER})
        (ctx.stage_dir / "check_lines.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
        return {"checks": _rel(ctx, ctx.stage_dir / "check_lines.json"), "errors": errors,
                "frame_pixels": checks, "independence": ind, "shading": shade, "bias": out["bias_reported"],
                "frame_mixed": mixed_arms, "check_seed": seed, "check_sun": sun}
    return Stage("tool", guarded(fn), "every untimed self-check of the tool (teeth included); failures are ERRORs")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        triangles = {s: v["triangles"] for s, v in ctx.out["sizes"].items()}
        frames_per = CFG["frames_per_sample"]
        if ctx.mode != "full":
            plan = _plan("quick", triangles, frames_per, 0.0)
            (ctx.stage_dir / "estimate.json").write_text(json.dumps({"plan_runs": len(plan["runs"]), "note":
                "quick run: the full-run estimate is written at the quick run's summary"}, indent=1), encoding="utf-8")
            print("ESTIMATE_MIN n/a (quick run: wiring and control only; the full-run estimate is written at its summary)")
            return {"plan": plan, "estimate": _rel(ctx, ctx.stage_dir / "estimate.json"), "estimate_minutes": None}
        if not QUICK_RATES.is_file():
            raise fc.StepFailed("no measured rate: run the quick run first (its summary writes quick_rates.json)")
        stored = json.loads(QUICK_RATES.read_text(encoding="utf-8"))
        if stored.get("tool_sha256") != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{QUICK_RATES.name} was made by another tool; run the quick run again")
        rates = _rates_by_size({k: float(v) for k, v in stored["frame_ns"].items()}, triangles)
        plan = _plan("full", triangles, frames_per, float(stored["fixed_s_per_run"]))
        est = F.estimate_minutes(plan, rates)
        notes: List[str] = []
        print(f"  full-run estimate before shrinking: {est['minutes']:.1f} minutes over {len(plan['runs'])} runs")
        if est["minutes"] > TARGET_MIN:
            plan, notes = F.shrink(plan, rates, TARGET_MIN)
            est = F.estimate_minutes(plan, rates)
            for n in notes:
                print("  shrink: " + n)
        payload = {"minutes": round(est["minutes"], 1), "per_size_minutes": {k: round(v, 1) for k, v in est["per_size"].items()},
                   "runs": len(plan["runs"]), "rounds": plan["rounds"], "limit_minutes": LIMIT_MIN,
                   "target_minutes": TARGET_MIN, "shrink_notes": notes,
                   "fixed_s_per_run": stored["fixed_s_per_run"], "quick_rates_frame_ns": stored["frame_ns"],
                   "basis": "the quick run's measured rates at S10, scaled by each size's triangle total; the fixed cost per "
                            "run measured in the quick run (process, scene load, stats pass)"}
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
        print(f"ESTIMATE_MIN {est['minutes']:.1f}")
        status = F.limit_status(est["minutes"], TARGET_MIN, LIMIT_MIN)
        if status == "refuse":
            raise Incomplete(f"estimate {est['minutes']:.0f} minutes is over the {LIMIT_MIN:.0f} minute limit even after the "
                             "shrink order; the run waits for the owner")
        if status == "warn":
            print(f"  WARNING: estimate {est['minutes']:.1f} is over the {TARGET_MIN:.0f} minute target")
        return {"plan": plan, "estimate": _rel(ctx, ctx.stage_dir / "estimate.json"),
                "estimate_minutes": est["minutes"], "shrink_notes": notes}
    return Stage("estimate", guarded(fn), "the plan of every run and the full-run minutes from the quick run's rates")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        plan = ctx.out["plan"]
        src = ctx.out
        guard = GuardReport()
        outputs: Dict[str, Dict[str, Any]] = {}
        log_dir = ctx.stage_dir / "logs"
        run_dir = ctx.stage_dir / "runs"
        log_dir.mkdir(parents=True, exist_ok=True)
        run_dir.mkdir(parents=True, exist_ok=True)
        repeats = int(plan["rounds"]) - int(plan["warmup"])
        for size, name, path, seed in plan["runs"]:
            frames = int(plan["sizes"][size]["frames"])
            key = _run_key(size, name, path, seed)
            out = run_dir / f"{key}.csv"
            stats = run_dir / f"{key}.stats.csv"
            scene = ctx.root / src["scene_files"][size]["scene"]
            ptxt = ctx.root / src["scene_files"][size]["paths"][path]
            m171 = ctx.root / src["meshes171"][str(seed)]
            m168 = ctx.root / src["meshes168"][str(seed)]
            m169 = ctx.root / src["meshes169"]
            sun = src["suns"][str(seed)]
            t0 = time.time()
            fc.run([TOOL, "--mode", "frame", "--scene", scene, "--path", ptxt, "--meshes", m171, "--tables168", m168,
                    "--tables169", m169, "--sun", sun, "--res", str(CFG["res"]), "--sun-res", str(CFG["sun_res"]),
                    "--arms", ",".join(plan["arms"]), "--frames", str(frames), "--warmup", str(plan["warmup"]),
                    "--repeats", str(repeats), "--order-seed", str(seed), "--zone-deg", str(CFG["zone_deg"]),
                    "--slots", str(CFG["slots"]), "--out", out, "--stats-out", stats],
                   cwd=fc.REPO, log=log_dir / f"{key}.log")
            wall = time.time() - t0
            log_text = (log_dir / f"{key}.log").read_text(encoding="utf-8")
            try:
                ms = F.parse_frame_ms(log_text)
            except ValueError as exc:
                raise fc.StepFailed(f"{key}: {exc}") from exc
            run = _read_csv_run(out)
            stats_rows = _read_stats(stats)
            exp = src["sizes"][size]
            guard.collect(key, "renderer", run["meta"].get("renderer", ""), RENDERER,
                          RENDERER in run["meta"].get("renderer", ""), "the RTX 3080 renders this run")
            guard.collect(key, "scene loaded", f"{run['meta'].get('objects')} objects", f"{exp['objects']} objects",
                          int(run["meta"].get("objects", -1)) == exp["objects"], "every object of the layout")
            tri_plain = stats_rows[PLAIN]["shadow_triangles_per_frame"]
            guard.collect(key, "triangles in the sun pass (plain)", f"{tri_plain:.1f}", f"{exp['triangles']}",
                          abs(tri_plain - exp["triangles"]) < 0.5, "the plain sun pass draws every caster of the layout")
            timed_ok = all(sum(1 for r in run["rows"] if r["arm"] == a and r["phase"] == "timed") == repeats for a in plan["arms"])
            guard.collect(key, "timed rows", "all arms", f"{repeats} per arm", timed_ok, "every arm has its timed rounds")
            guard.collect(key, "stats rows", ",".join(sorted(stats_rows)), ",".join(sorted(plan["arms"])),
                          set(stats_rows) == set(plan["arms"]), "the stats pass has every arm")
            outputs[key] = {"csv": _rel(ctx, out), "stats": _rel(ctx, stats), "log": _rel(ctx, log_dir / f"{key}.log"),
                            "size": size, "set": name, "path": path, "seed": seed, "frame_ms": ms, "wall_s": round(wall, 3)}
        guard.finish(ctx.stage_dir, fc.StepFailed, prefix="ERROR: ")
        return {"runs": outputs, "guard_report": _rel(ctx, ctx.stage_dir / "guard_report.json")}
    return Stage("timing", guarded(fn), "per run: the tool's frame mode (eight arms, shuffled rounds, GPU timer queries)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        plan = ctx.out["plan"]
        runs = ctx.out["runs"]
        B, BS = int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"])
        repeats = int(plan["rounds"]) - int(plan["warmup"])
        per: Dict[str, Dict[str, Dict[str, float]]] = {}
        stats: Dict[str, Dict[str, Dict[str, float]]] = {}
        missing: List[str] = []
        seed_of: Dict[str, int] = {}
        for key, info in runs.items():
            rows = _read_csv_run(ctx.root / info["csv"])["rows"]
            seed_of[key] = int(info["seed"])
            per[key] = {}
            for arm in plan["arms"]:
                timed = [r for r in rows if r["arm"] == arm and r["phase"] == "timed"]
                if len(timed) != repeats:
                    missing.append(f"{key} {arm} has {len(timed)} timed rows, expected {repeats}")
                    continue
                fr = [float(r["frame_ns"]) for r in timed]
                per[key][arm] = {
                    "frame_ns": F.median(fr), "p50_ns": F.percentile(fr, 50), "p95_ns": F.percentile(fr, 95),
                    "p99_ns": F.percentile(fr, 99), "gpu_ns": F.median([float(r["gpu_ns_per_frame"]) for r in timed]),
                    "submit_ns": F.median([float(r["submit_ns_per_frame"]) for r in timed]),
                    "decide_ns": F.median([float(r["decide_ns_per_frame"]) for r in timed]),
                    "camera_objects": sum(float(r["camera_objects_per_frame"]) for r in timed) / len(timed)}
            stats[key] = _read_stats(ctx.root / info["stats"])
        walk = CFG["walk_set"]
        sizes = list(plan["sizes"])
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {a: {} for a in COMB}
        pooled: Dict[Tuple[str, str, str], Dict[str, List[float]]] = {}
        ratio_rows: List[Dict[str, Any]] = []
        for s in sizes:
            for arm in ARMS:
                if arm in (PLAIN, "plain_b", ALL_ALL):
                    continue
                for base in BASES:
                    for name, plist in _sets(ctx.mode).items():
                        pool = pooled.setdefault((s, name, arm), {PLAIN: [], ALL_ALL: []})
                        per_seed: Dict[int, List[float]] = {}
                        for path in plist:
                            for seed in _seeds(ctx.mode):
                                key = _run_key(s, name, path, seed)
                                if key not in per or arm not in per[key] or base not in per[key]:
                                    continue
                                ratio = per[key][arm]["frame_ns"] / per[key][base]["frame_ns"]
                                pool[base].append(ratio)
                                if name == walk:
                                    per_seed.setdefault(seed, []).append(ratio)
                                ratio_rows.append({"size": s, "set": name, "path": path, "seed": seed, "arm": arm,
                                                   "base": base, "ratio": ratio})
                        if name == walk and arm in COMB and per_seed:
                            cells[arm].setdefault(s, {})[base] = F.seed_cells(per_seed, B, BS, f"gate|{s}|{arm}|{base}")
        rows = [F.arm_row(arm, cells[arm], BASES) for arm in COMB if cells[arm]]
        aa_pairs: Dict[str, List[float]] = {s: [] for s in sizes}
        for key, info in runs.items():
            if CFG["aa_arm"] in per[key] and CFG["aa_base"] in per[key]:
                aa_pairs[info["size"]].append(per[key][CFG["aa_arm"]]["frame_ns"] / per[key][CFG["aa_base"]]["frame_ns"])
        aa = F.aa_check({s: v for s, v in aa_pairs.items() if v}, B, BS, float(CFG["aa_ratio_max"]),
                        float(CFG["aa_half_width_max"]))
        # Best part: each combined arm against each single winner, walk-through mix, per size.
        walk_keys = [k for k in per if runs[k]["set"] == walk]
        size_of = {k: v["size"] for k, v in runs.items()}
        best = []
        for comb in COMB:
            for single in SINGLE:
                for row in F.best_part_rows(per, walk_keys, comb, single, sizes, size_of, seed_of, (B, BS)):
                    best.append(row)
        # Conditional: every non-baseline arm against both baselines per size and set (decides nothing).
        cond = F.conditional_rows({k: v for k, v in pooled.items() if k[2] in COMB + SINGLE})
        speed = ctx.out["path_speed_deg"]
        for c in cond:
            paths = _sets(ctx.mode)[c["set"]]
            c["camera_turn_deg_per_frame"] = round(F.median([speed[c["size"]][p] for p in paths]), 3)
        table: List[Dict[str, Any]] = []
        for s in sizes:
            for name, plist in _sets(ctx.mode).items():
                for arm in ARMS:
                    keys = [_run_key(s, name, p, sd) for p in plist for sd in _seeds(ctx.mode)]
                    vals = [stats[k][arm] for k in keys if k in stats and arm in stats[k]]
                    fr = [per[k][arm]["frame_ns"] for k in keys if k in per and arm in per[k]]
                    if not vals or not fr:
                        continue
                    t = {"size": s, "set": name, "arm": arm, "runs": len(vals), "frame_ns": F.median(fr),
                         "shadow_triangles": F.median([v["shadow_triangles_per_frame"] for v in vals]),
                         "camera_triangles": F.median([v["camera_triangles_per_frame"] for v in vals]),
                         "camera_objects": F.median([v["camera_objects_per_frame"] for v in vals]),
                         "network_runs": F.median([v["network_runs_per_frame"] for v in vals]) if arm in ("comb_a", "only_171") else None,
                         "hit_rate": F.median([v["cache_hit_rate"] for v in vals]) if arm in ("comb_a", "only_171") else None,
                         "rows_beyond_band": F.median([v["table_rows_beyond_last_band_per_frame"] for v in vals])
                         if arm in ("comb_b", "only_168") else None,
                         "p50_ns": F.median([per[k][arm]["p50_ns"] for k in keys if k in per and arm in per[k]]),
                         "p95_ns": F.median([per[k][arm]["p95_ns"] for k in keys if k in per and arm in per[k]]),
                         "p99_ns": F.median([per[k][arm]["p99_ns"] for k in keys if k in per and arm in per[k]]),
                         "decide_ns": F.median([per[k][arm]["decide_ns"] for k in keys if k in per and arm in per[k]])}
                    table.append(t)
        scores = {"rows": rows, "cells": cells, "aa": aa, "best_part": best, "conditional": cond,
                  "ratios": ratio_rows, "table": table, "missing": missing,
                  "bootstrap": {"resamples": B, "seed": BS}, "runs_scored": len(runs), "per_run": per,
                  "seed_of": seed_of, "pct_note": "p50/p95/p99 are over the timed rounds of a run (per frame, not per decision)"}
        (ctx.stage_dir / "scores.json").write_text(json.dumps(scores, indent=1, sort_keys=True), encoding="utf-8")
        print(f"  runs scored {len(runs)}, gate rows {len(rows)}, A/A sizes {len(aa)}, missing rows {len(missing)}")
        return {"scores": _rel(ctx, ctx.stage_dir / "scores.json")}
    return Stage("score", guarded(fn), "per-arm gate cells, the A/A control, best-part, conditional medians, tables")


def _gate_text_table(rows: List[Dict[str, Any]]) -> List[str]:
    lines = ["| combined arm | median vs plain (worst size) | upper vs plain | median vs all_all (worst size) | "
             "upper vs all_all | per-arm verdict |", "|---|---:|---:|---:|---:|---|"]
    for r in rows:
        ok = all(c.holds(r) for c in GATE_SPEC.criteria)
        lines.append(f"| {r['unit']} | {r['med_plain']:.4f} | {r['hi_plain']:.4f} | {r['med_all_all']:.4f} | "
                     f"{r['hi_all_all']:.4f} | {'PASS' if ok else 'FAIL'} |")
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        plan = ctx.out["plan"]
        full = ctx.mode == "full"
        aa = scores["aa"]
        sizes = list(plan["sizes"])
        rows = scores["rows"]
        result = None
        if full:
            status = F.aa_status(aa, sizes)
            if status is not None:
                raise Incomplete(f"the A/A control is outside its limits, so the timing is not usable: {status}")
            if scores["missing"]:
                raise Incomplete(f"rows missing: {len(scores['missing'])} (first: {scores['missing'][0]})")
            result = GATE_SPEC.evaluate(rows, expected=len(COMB))
        lines = _summary_lines(ctx, scores, rows, aa, full)
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:14]))
        if ctx.mode != "full":
            frame_ns: Dict[str, float] = {}
            for arm in ARMS:
                vals = [scores["per_run"][k][arm]["frame_ns"] for k in scores["per_run"] if arm in scores["per_run"][k]]
                if vals:
                    frame_ns[arm] = F.median(vals)
            fixed = [float(v["wall_s"]) - float(v["frame_ms"]["rounds_ms"]) / 1000.0 for v in ctx.out["runs"].values()]
            fixed_s = F.median(fixed)
            QUICK_RATES.parent.mkdir(parents=True, exist_ok=True)
            QUICK_RATES.write_text(json.dumps({"frame_ns": frame_ns, "fixed_s_per_run": fixed_s,
                                               "tool_sha256": CFG["tool_sha256"], "source": ctx.root.as_posix(),
                                               "sizes": ctx.p["sizes"], "note": "measured in the quick run at S10"},
                                              indent=1), encoding="utf-8")
            triangles = {k: int(v) for k, v in CFG["projection_triangles"].items()}
            triangles.update({s: v["triangles"] for s, v in ctx.out["sizes"].items()})
            full_plan = _plan("full", triangles, CFG["frames_per_sample"], fixed_s)
            est = F.estimate_minutes(full_plan, _rates_by_size(frame_ns, triangles))
            proj = {"tool_sha256": CFG["tool_sha256"], "minutes_unshrunk": round(est["minutes"], 1),
                    "per_size_minutes": {k: round(v, 1) for k, v in est["per_size"].items()},
                    "runs": len(full_plan["runs"]), "rounds": full_plan["rounds"], "fixed_s_per_run": round(fixed_s, 3),
                    "from": "this quick run's rates at S10 and its measured fixed cost per run, scaled by triangles (rough)"}
            (ctx.stage_dir / "estimate_projection.json").write_text(json.dumps(proj, indent=1), encoding="utf-8")
            print(f"  full-run projection from this quick run: {proj['minutes_unshrunk']} minutes over {proj['runs']} runs "
                  f"(before the shrink order)")
            raise Incomplete("quick run: wiring, the A/A control and the measured rates only; a quick run is never a result")
        passes = lambda r: all(c.holds(r) for c in GATE_SPEC.criteria)  # noqa: E731
        gated = F.pick_gated(rows, passes, CFG["gated_default"]) if rows else CFG["gated_default"]
        walk = CFG["walk_set"]
        set_of = {k: v["set"] for k, v in ctx.out["runs"].items()}
        walk_keys = [k for k in scores["per_run"] if set_of.get(k) == walk]
        size_of = {k: v["size"] for k, v in ctx.out["runs"].items()}
        winners: Dict[str, Optional[str]] = {a: None for a in ARMS}
        winners.update(CFG["sibling_winners"])
        arms_out = F.reported_arm_list(scores["per_run"], walk_keys, ARMS, gated, sizes, size_of, winners,
                                       CFG["aa_arm"], BASES)
        RA.write_reported_arms(ctx.root, gated=gated, arms=arms_out, written_by="flow",
                               evidence=f"full run: every arm timed on the gate's walk-through mix, ratio against {gated}")
        big = sizes[-1]
        tb = [scores["per_run"][k][PLAIN] for k in scores["per_run"]
              if k.startswith(f"{big}_{walk}_") and PLAIN in scores["per_run"][k]]
        draw_us = F.median([max(t["gpu_ns"], t["submit_ns"]) for t in tb]) / 1000.0
        dec_us = F.median([t["decide_ns"] for t in tb]) / 1000.0
        shares = {name: len(paths) / sum(len(p) for p in _sets("full").values()) for name, paths in _sets("full").items()}
        BD.write_breakdown(ctx.root, {"draw": draw_us, "traversal": dec_us}, None, shares,
                           notes=f"{PLAIN} at {big}, walk-through mix: draw = max(GPU, submit) per frame, traversal = the "
                                 "host's per-object frustum test and the sun pass's row lookups; medians over runs; path "
                                 "shares by path count", unit="per_frame")
        if result is not None:
            ctx.metrics["aa_abs_error_max"] = round(max(a["aa_abs_error"] for a in aa.values()), 6)
            ctx.metrics["aa_halfwidth_max"] = round(max(a["aa_halfwidth"] for a in aa.values()), 6)
            for r in rows:
                ctx.metrics[f"{r['unit']}_med_plain"] = round(r["med_plain"], 5)
                ctx.metrics[f"{r['unit']}_med_all_all"] = round(r["med_all_all"], 5)
            return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
        raise Incomplete("no gate result")
    return Stage("summary", guarded(fn), "gate_summary.md, reported_arms.json, breakdown.json and the GateSpec decision")


def _fmt(v: Optional[float], nd: int = 4) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


def _pct(v: Optional[float], nd: int = 1) -> str:
    return "-" if v is None else f"{100.0 * v:.{nd}f} %"


def _summary_lines(ctx: Context, scores: Dict[str, Any], rows: List[Dict[str, Any]], aa: Dict[str, Any], full: bool) -> List[str]:
    mode = "FULL RUN" if full else "QUICK RUN (wiring and control only; never a result)"
    lines = [f"# Idea 175: scene combined, summary ({mode})", "",
             "Plain English; percentages are of the frame. Frame time = the shadow pass plus the shaded camera pass, every "
             "cost inside, per frame (max(GPU, submit) + decide). Holes are reported only.", ""]
    lines += ["## Gate: one verdict per combined arm", ""]
    lines += _gate_text_table(rows) if rows else ["- no gate rows"]
    lines += ["", "## A/A control (plain_b against plain, per size)", "",
              "| size | ratio | error from 1 | half-width | pairs | within limits |", "|---|---:|---:|---:|---:|---|"]
    for s, a in aa.items():
        lines.append(f"| {s} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | {a['pairs']} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    pix = ctx.out.get("frame_pixels", {}) if not full else ctx.out.get("frame_pixels", {})
    lines += ["", "## Tool checks (untimed)", ""]
    lines += [f"- FRAME_MIXED (every arm, camera list and sun casters against their own references): "
              + ", ".join(f"{a} {r['camera_differing']}/{r['casters_differing']}" for a, r in ctx.out.get("frame_mixed", {}).items())
              + " (differing camera / caster object-frames; must be 0)."]
    lines += [f"- FRAME_CHECK of plain, plain_b and all_all: sun texels, image, hidden parts, hidden pixels: all 0 (checked by the tool stage)."]
    lines += [f"- INDEPENDENCE_CHECK: {ctx.out.get('independence', {})}"]
    lines += [f"- SHADING_CHECK: {ctx.out.get('shading', {})}"]
    lines += ["", "## Wrongly hidden parts and pixels (reported only, never a criterion)", "",
              "| arm | hidden parts (share of visible parts) | hidden pixels (share of visible pixels) | image differs from all_all |",
              "|---|---:|---:|---:|"]
    for arm in ARMS:
        if arm in pix:
            p = pix[arm]
            lines.append(f"| {arm} | {p['hidden_parts_pct']:.3f} % | {p['hidden_pixels_pct']:.3f} % | "
                         f"{p['image_differing_pct']:.3f} % |")
    lines += ["", "## Tables per path set and scene size, every arm", ""]
    for name in _sets(ctx.mode):
        lines += [f"### {name} (paths: {', '.join(_sets(ctx.mode)[name])})", "",
                  "| size | arm | frame us | vs plain | vs all_all | shadow triangles | camera triangles | camera objects "
                  "| network runs | hit rate | rows beyond band | p50 us | p95 us | p99 us | decide us |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for t in scores["table"]:
            if t["set"] != name:
                continue
            vp = _cell_ratio(scores["ratios"], t["size"], name, t["arm"], PLAIN)
            va = _cell_ratio(scores["ratios"], t["size"], name, t["arm"], ALL_ALL)
            lines.append(f"| {t['size']} | {t['arm']} | {t['frame_ns'] / 1000:.1f} | {_fmt(vp)} | {_fmt(va)} | "
                         f"{t['shadow_triangles']:.0f} | {t['camera_triangles']:.0f} | {t['camera_objects']:.2f} | "
                         f"{_fmt(t['network_runs'], 2)} | {_pct(t['hit_rate'])} | {_fmt(t['rows_beyond_band'], 2)} | "
                         f"{t['p50_ns'] / 1000:.1f} | {t['p95_ns'] / 1000:.1f} | {t['p99_ns'] / 1000:.1f} | "
                         f"{t['decide_ns'] / 1000:.2f} |")
        lines.append("")
    lines += ["## Is the whole more than its best part?", "",
              "Each combined arm against each single winner, walk-through mix, fixed sun; median and 95 % upper end of the "
              "ratio (worst seed). Reported only.", ""]
    lines += ["| combined arm | single winner | size | median | upper end | pairs |", "|---|---|---|---:|---:|---:|"]
    for b in scores["best_part"]:
        lines.append(f"| {b['comb']} | {b['single']} | {b['size']} | {b['median']:.4f} | {b['upper']:.4f} | {b['pairs']} |")
    lines += [""]
    for comb in COMB:
        for s in sorted({b["size"] for b in scores["best_part"]}, key=lambda z: SIZES.index(z) if z in SIZES else 9):
            for single in SINGLE:
                hit = [b for b in scores["best_part"] if b["comb"] == comb and b["single"] == single and b["size"] == s]
                if hit:
                    b = hit[0]
                    lines.append(f"- {F.best_part_sentence(comb, single, s, b['median'], b['upper'])}")
    lines += ["", "## Conditional results (slow, fast and in-place sets; decide nothing; each claim carries its condition)", ""]
    lines += ["| size | path set (camera turn) | arm | vs plain | vs all_all | beats both baselines |",
              "|---|---|---|---:|---:|---|"]
    for c in scores["conditional"]:
        if c["set"] == CFG["walk_set"]:
            continue
        lines.append(f"| {c['size']} | {c['set']} ({c['camera_turn_deg_per_frame']} deg per frame) | {c['arm']} | "
                     f"{c['median_vs_plain']:.4f} | {c['median_vs_all_all']:.4f} | {'yes' if c['beats_both'] else 'no'} |")
    lines += [""]
    for item in F.conditional_summary([c for c in scores["conditional"] if c["set"] != CFG["walk_set"]], ARMS):
        lines.append(f"- {item['arm']}: {item['text']}.")
    lines += ["", "## Rows missing", ""] + [f"- {m}" for m in scores["missing"]] + ([] if scores["missing"] else ["- none"])
    lines += ["", "## Limits", "",
              "- (a) The shadow bias is a constant 0.0010 in depth-buffer units and untuned. In the tool's own check about a "
              "quarter of sun-facing pixels show self-shadowing (acne) and nearly half of the shadow pixels are affected by "
              "bias loss (peter-panning). This is picture quality, identical for every arm; it does not change which arm is "
              "faster. The shaded picture is not a finished renderer's.",
              "- (b) The sun is fixed (one sun per seed). Moving suns are not in this gate.",
              "- (c) comb_b (winner 168's tables) wrongly hides visible pixels; comb_a (winner 171's caches) hides far fewer. "
              "The measured figures are in the table above.",
              "- The percentiles are over the timed rounds of each run (per frame), not per decision.",
              "- Not measured: GPU memory, the per-pass GPU time (only the whole frame is timed).", ""]
    return lines


def _cell_ratio(ratios: List[Dict[str, Any]], size: str, name: str, arm: str, base: str) -> Optional[float]:
    vals = [r["ratio"] for r in ratios if r["size"] == size and r["set"] == name and r["arm"] == arm and r["base"] == base]
    return F.median(vals) if vals else None


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(sizes=SIZES, sets=CFG["sets"], seeds=CFG["seeds"]),
    quick=dict(sizes=CFG["quick"]["sizes"], sets=CFG["quick"]["sets"], seeds=CFG["quick"]["seeds"]),
)

STAGES = [source_stage(), tool_stage(), estimate_stage(), timing_stage(), score_stage(), summary_stage()]
TIMED_STAGES = ["timing"]

PIPE = Pipeline(IDEA, gate=CFG["gate"], params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
