"""
Idea 205 - the growth rule on small meshes with a 5 % quality limit (no network). A variant of idea 194 (its run 1 failed at
a 2 % limit: 68 % faster, tree 4.9 % worse). The growth rule against the engine rule on fresh small merged meshes (new
groupings of idea 89's closed meshes, drawn by idea 95's rule with new seeds), on a 96-path generator: calibration of tau on
path ids 0 to 31 of fresh calibration meshes (seeds 20261921 to 20261923; an addition of this idea), the test on path ids 64
to 95 of fresh test meshes (seeds 20261911 to 20261914), timed by idea 184's CPU tool. Idea 184, idea 95 and idea 79 are
imported by path and not edited; idea 194's code is not imported (only its kept member lists are read, from its state file).

Stages: source, meshes, prepare, tree, motion, calibrate, timing, score, summary.
Quick (--quick): the same meshes, 3 timed rounds; wiring only, never a verdict.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
    python -B scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import growth_core as G  # noqa: E402  (this idea's pure helpers)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "growth_rule.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--describe-gate still
    works); the source stage ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F95 = _load("idea95_flow", CFG["idea95_flow"])  # merge rule (draw_groups, merge_obj), members of idea 89, idea 79's tool path
F184 = _load("idea184_flow", CFG["idea184_flow"])  # read_group_table, write_tool_tree, motion file writer, tool CSV reader
Q118, F100, R, K, BAR, P = F184.Q118, F184.F100, F184.R, F184.K, F184.BAR, F184.P

GATE = G.GATE
DECLARED = G.DECLARED
GATE_SPEC = G.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
MAX_DEPTH = int(CFG["max_root_depth"])
INTERVAL = int(CFG["interval_frames"])
FRAMES = int(CFG["frames"])
GRID = [float(v) for v in CFG["growth_grid"]]
ARMS_T = ["baseline", "baseline_b", "growth", "always_refit", f"interval_{INTERVAL}"]
REPORTED_ARMS = ("always_refit", f"interval_{INTERVAL}")
FIELDS = ("rebuilt_roots", "rebuilt_nodes", "sah_sum")
PHASES = ("refit", "sah_terms", "features", "inference", "roots", "rebuild", "second_refit")
PHASE_LABELS = {"refit": "the refit", "sah_terms": "the SAH sum", "features": "the feature build",
                "inference": "the network inference", "roots": "the root choice", "rebuild": "the subtree rebuilds",
                "second_refit": "the second refit", "rest": "the rest of the frame"}
DEADLINE: Dict[str, float] = {"t": float("inf")}  # the current stage's deadline (set by _stage)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Path) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def split_ids_205() -> Dict[str, List[int]]:
    """Path ids by role of the 96-path generator: the calibration paths (0 to 31, all of idea 184's paths; an addition of this
    idea, used on the calibration meshes only) and the test paths (64 to 95, used on the test meshes only). Ids 32 to 63 were
    read by idea 194 and are not used here."""
    s = CFG["split"]
    return {"calib": list(range(int(s["calib_first"]), int(s["calib_last"]) + 1)),
            "test": list(range(int(s["test_first"]), int(s["test_last"]) + 1))}


def split_bootstrap_205(n_paths: int) -> np.ndarray:
    """The bootstrap draws over whole motion paths (idea 184's split_bootstrap_draws, with the config's resamples and seed)."""
    return K.split_bootstrap_draws(int(n_paths), BAR.CI_RESAMPLES, BAR.CI_SEED)


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/growth_rule.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout (as idea 184 does)."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:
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
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        DEADLINE["t"] = time.time() + limit
        return run_timed(name, lambda: body(ctx), limit)
    return Stage(name, fn, doc)


def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_tool(args: List[str], log: Path) -> Any:
    """The tool with the stage deadline: past it the process tree is killed and the step fails. Exit 3 is the battery
    refusal (INCOMPLETE); any other code other than 0 fails the step. The binary goes into the ledger."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/184_refit_or_rebuild_reset/cpp/build_tool.bat")
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(TOOL), *args], cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT)
        while proc.poll() is None:
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
            if time.time() > DEADLINE["t"]:
                _kill(proc)
                raise fc.StepFailed(f"timeout: {TOOL.name} passed the stage deadline; its process tree was killed")
    if proc.returncode == 3:
        raise Incomplete("the tool reports the laptop on battery; plug in and re-run")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log.name}")
    return proc


def _power_check(ctx: Context) -> Dict[str, Any]:
    """The power plan must read Turbo before any timed stage (as idea 184 does)."""
    g = power_guard.check(ctx.mode)
    if not g["ok"] or g.get("override"):
        raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
    return g


def _reading(g: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": bool(g["ok"]), "override": bool(g.get("override")), "message": str(g.get("message", "")),
            "plan": str(g.get("plan", ""))}


def _header_problems(header: Dict[str, str], order_seed: int, warmup: int, repeats: int) -> List[str]:
    out: List[str] = []
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("max_root_depth", MAX_DEPTH),
                      ("interval", INTERVAL), ("block_min_ns", int(CFG["block_min_ns"]))):
        if header.get(key) != str(want):
            out.append(f"{key} {header.get(key)!r}, expected {want}")
    if header.get("ac_power") == "0" and not CFG["allow_battery"]:
        out.append("the laptop was on battery")
    return out


def _groups_path(ctx: Context, m: str) -> Path:
    """The groups.csv of one mesh: idea 95's pinned file for idea 184's meshes; for a fresh mesh, the file written by the
    prepare mode of idea 79's tool (its directory is read from the prepare stage's output)."""
    if m in CFG["groups_95"]:
        return fc.REPO / CFG["groups_95"][m]["groups"]
    d = str(ctx.out["prepared"][m]["dir"])
    for base in (ctx.root, fc.REPO):
        path = Path(base) / d / "groups.csv"
        if path.is_file():
            return path
    raise fc.StepFailed(f"{m}: no groups.csv under {d} (the prepare stage's output)")


# -- stages ---------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    pins = dict(CFG["pins"])
    for v in CFG["groups_95"].values():
        pins[v["groups"]] = v["sha256"]
    _pin_check(pins)
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/184_refit_or_rebuild_reset/cpp/build_tool.bat")
    digest = fc.sha256_file(TOOL)
    if not CFG["tool_sha256"]:
        raise Incomplete(f"configs/growth_rule.json tool_sha256 is empty; pin {CFG['tool']} ({digest})")
    if digest != CFG["tool_sha256"]:
        raise fc.StepFailed(f"{CFG['tool']} is {digest}, pinned {CFG['tool_sha256']}")
    log = ctx.stage_dir / "self_check.log"
    _run_tool(["--self-check"], log)
    manifest = json.loads((fc.REPO / CFG["manifest_184"]).read_text(encoding="utf-8"))
    members184 = {m: [str(x) for x in manifest["merged"][m]["members"]] for m in CFG["members184_names"]}
    prior_path = fc.REPO / CFG["prior_194_state"]
    if not prior_path.is_file():
        raise Incomplete(f"idea 194's state is not on disk ({CFG['prior_194_state']}); its kept test member lists cannot be read")
    prior = json.loads(prior_path.read_text(encoding="utf-8"))["stages"]["meshes"]["outputs"]["merged"]
    members194 = [[str(x) for x in entry["members"]] for entry in prior.values()]
    return {"tool": CFG["tool"], "tool_self_check": _rel(ctx, log), "members184": members184, "members194": members194}


def _draw_meshes(ctx: Context, src: Dict[str, Any], seeds: List[Any], prefix: str, banned: List[List[str]]) -> Any:
    """Merged meshes of the three T100k groups of each seed (idea 95's draw_groups and merge_obj, member files sha256-checked).
    A mesh is kept only when G.fresh_mesh_problems is empty against `banned`. Returns (kept, dropped, merged, members)."""
    kept: List[str] = []
    dropped: Dict[str, List[str]] = {}
    merged: Dict[str, Any] = {}
    members_of: Dict[str, List[str]] = {}
    digests: Dict[str, str] = {}
    for i, seed in enumerate(seeds, start=1):
        try:
            groups = F95.Z.draw_groups(src["counts"], seed=int(seed))
        except ValueError as exc:
            raise fc.StepFailed(f"seed {seed}: the member draw failed: {exc}") from exc
        for k in (1, 2, 3):
            src_name = f"T100k_{k}"
            name = f"{prefix}{i}_T100k_{k}"
            members = [str(x) for x in groups[src_name]["members"]]
            paths = []
            for member in members:
                entry = src["files"][member]
                path = fc.REPO / entry["path"]
                if not path.is_file():
                    raise Incomplete(f"{name}: the member file {path} is missing")
                if member not in digests:
                    digests[member] = fc.sha256_file(path)
                if digests[member] != entry["sha256"]:
                    raise fc.StepFailed(f"{member}: sha256 {digests[member]}, idea 89 pinned {entry['sha256']}")
                paths.append(path)
            out = ctx.stage_dir / f"{name}.obj"
            made = F95.MM.merge_obj(paths, out, gap=float(CFG["merge_gap"]))
            counted = [int(src["counts"][m][0]) for m in members]
            if made["member_triangles"] != counted:
                raise fc.StepFailed(f"{name}: the merger reads {made['member_triangles']} triangles per member, idea 89's "
                                    f"tool {counted}")
            members_of[name] = members
            problems = G.fresh_mesh_problems(made["triangles"], members, banned)
            if problems:
                dropped[name] = problems
                print(f"  {name}: dropped ({'; '.join(problems)})")
                continue
            kept.append(name)
            closed = int(groups[src_name]["closed_triangles"])
            merged[name] = {"path": _repo_rel(out), "sha256": made["sha256"], "tier": CFG["fresh_tier"],
                            "triangles": int(made["triangles"]), "vertices": int(made["vertices"]), "members": members,
                            "closed_triangles": closed, "closed_share": closed / float(made["triangles"])}
            print(f"  {name}: {len(members)} members, {made['triangles']} triangles, kept")
    return kept, dropped, merged, members_of


def body_meshes(ctx: Context) -> Dict[str, Any]:
    """Calibration meshes first (seeds 20261921 to 20261923), banned: idea 184's and idea 194's lists. Then the test meshes
    (seeds 20261911 to 20261914), banned: the same plus every calibration member list, so a test mesh identical to a
    calibration mesh is dropped. Fewer than min_calibration_meshes or min_test_meshes kept is INCOMPLETE."""
    src = F95.members_of_idea89()
    base = list(ctx.out["members184"].values()) + list(ctx.out["members194"])
    cal_kept, cal_dropped, cal_merged, cal_members = _draw_meshes(ctx, src, list(CFG["calibration_merge_seeds"]), "C", base)
    if len(cal_kept) < int(CFG["min_calibration_meshes"]):
        raise Incomplete(f"INCOMPLETE: {len(cal_kept)} calibration meshes kept; at least {CFG['min_calibration_meshes']} are "
                         f"needed. Dropped: {json.dumps(cal_dropped, sort_keys=True)}")
    cal_lists = [cal_members[m] for m in cal_kept]
    test_kept, test_dropped, test_merged, test_members = _draw_meshes(ctx, src, list(CFG["fresh_merge_seeds"]), "F",
                                                                      base + cal_lists)
    if len(test_kept) < int(CFG["min_test_meshes"]):
        raise Incomplete(f"INCOMPLETE: {len(test_kept)} fresh test meshes kept; at least {CFG['min_test_meshes']} are needed. "
                         f"Dropped: {json.dumps(test_dropped, sort_keys=True)}")
    return {"calibration_kept": cal_kept, "kept": test_kept,
            "dropped": {**cal_dropped, **test_dropped}, "calibration_dropped": cal_dropped,
            "merged": {**cal_merged, **test_merged}, "fresh_members": {**cal_members, **test_members}}


def _prepare_one(ctx: Context, name: str, obj: Path) -> Path:
    """Idea 79's prepare mode on one .obj, called as idea 79's flow calls it: its tool, --mode prepare, the out folder, the mesh,
    and its geometry arguments (idea 79's geometry_args, with the rig centre and shell distances of G.prepare_info). The
    group table does not depend on the two inputs. Returns the folder that holds groups.csv."""
    folder = ctx.stage_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    info = G.prepare_info(obj)
    fc.run([F95.M79.TOOL, "--mode", "prepare", "--out-dir", folder, "--mesh", str(obj),
            *F95.M79.geometry_args(info, int(CFG["directions"]))], log=folder / "prepare.log")
    if not (folder / "groups.csv").is_file():
        raise fc.StepFailed(f"{name}: idea 79's tool wrote no groups.csv")
    return folder


def body_prepare(ctx: Context) -> Dict[str, Any]:
    """Idea 79's prepare mode (its tool at its pin) on each kept calibration and test mesh, and first on idea 95's T100k_1 as a
    self-check: the groups.csv of that run must equal the file idea 184 pinned (idea 95's 07_prepare/T100k_1), or the run stops."""
    tool = F95.M79.TOOL
    if not tool.is_file():
        raise Incomplete(f"{CFG['prepare_tool']} is not built")
    if not CFG["prepare_tool_sha256"]:
        raise Incomplete(f"configs/growth_rule.json prepare_tool_sha256 is empty; pin {CFG['prepare_tool']} "
                         f"({fc.sha256_file(tool)})")
    digest_tool = fc.sha256_file(tool)
    if digest_tool != CFG["prepare_tool_sha256"]:
        raise fc.StepFailed(f"{CFG['prepare_tool']} is {digest_tool}, pinned {CFG['prepare_tool_sha256']}")
    sc = CFG["selfcheck"]
    folder = _prepare_one(ctx, "selfcheck", fc.REPO / sc["obj"])
    digest = fc.sha256_file(folder / "groups.csv")
    if digest != sc["groups_sha256"]:
        raise fc.StepFailed(f"self-check: the groups.csv of idea 95's T100k_1 prepared here is {digest}; idea 184 pinned "
                            f"{sc['groups_sha256']} for {sc['groups_184_path']}")
    result: Dict[str, Any] = {}
    for m in list(ctx.out["calibration_kept"]) + list(ctx.out["kept"]):
        folder = _prepare_one(ctx, m, fc.REPO / ctx.out["merged"][m]["path"])
        result[m] = {"dir": _rel(ctx, folder), "groups_sha256": fc.sha256_file(folder / "groups.csv")}
        print(f"  {m}: groups.csv {result[m]['groups_sha256'][:12]}")
    return {"prepared": result, "selfcheck_groups_sha256": digest}


def body_tree(ctx: Context) -> Dict[str, Any]:
    order = list(ctx.out["calibration_kept"]) + list(ctx.out["kept"]) + list(CFG["reported_meshes"])
    trees: Dict[str, Any] = {}
    groups_of: Dict[str, str] = {}
    for m in order:
        path = _groups_path(ctx, m)
        removable, centre, area, triangles = F184.read_group_table(path)
        boxes = Q118.group_boxes_from_table(centre, area)
        tree = Q118.build_tree(centre, triangles)
        bmin, bmax = Q118.refit_boxes(tree, boxes[:, :3], boxes[:, 3:])
        (ctx.stage_dir / m).mkdir(parents=True, exist_ok=True)
        npz = ctx.stage_dir / m / "tree.npz"
        F100.save_tree(npz, tree, removable)
        bin_path = F184.write_tool_tree(ctx.stage_dir / m / "tree.bin", tree, bmin, bmax, triangles)
        groups_of[m] = _repo_rel(path)
        trees[m] = {"bin": _rel(ctx, bin_path), "groups": int(centre.shape[0]), "nodes": int(tree.left.shape[0])}
        print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
    return {"order": order, "trees": trees, "groups_of": groups_of}


def body_motion(ctx: Context) -> Dict[str, Any]:
    """96 seeded paths per mesh, written in chunks: chunk c uses seed motion_seed + its first path id, so path p is seeded
    motion_seed + p (idea 118's split_motion_paths), the same as one call with 96 paths. Paths 0 to 31 equal idea 184's;
    32 to 63 were read by idea 194; 64 to 95 are new."""
    s = CFG["motion"]
    total = int(CFG["split"]["paths"])
    chunk = int(CFG["motion_chunk"])
    motions: Dict[str, Any] = {}
    for m in ctx.out["order"]:
        _, centre, area, _ = F184.read_group_table(fc.REPO / ctx.out["groups_of"][m])
        boxes0 = Q118.group_boxes_from_table(centre, area)
        path = ctx.stage_dir / m / "motion.bin"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            np.array((total, FRAMES, int(boxes0.shape[0])), "<i4").tofile(f)
            for start in range(0, total, chunk):
                block = Q118.split_motion_paths(boxes0, min(chunk, total - start), FRAMES,
                                                int(CFG["motion_seed"]) + start, slab_share=float(s["slab_share"]),
                                                turn=float(s["turn"]), shift=float(s["shift"]))
                block.astype("<f4").reshape(-1).tofile(f)
        motions[m] = {"file": _rel(ctx, path), "paths": total, "frames": FRAMES}
        print(f"  {m}: {total} paths of {FRAMES} frames")
    return {"motions": motions}


def body_calibrate(ctx: Context) -> Dict[str, Any]:
    """One tau for all test meshes. The growth grid is replayed on path ids 0 to 31 of each FRESH calibration mesh (the tool's
    replay, timed and untimed SAH). Per mesh: the pooled time and SAH ratios of each tau. G.choose_tau_205 then takes, over the
    calibration meshes, the median of each ratio per tau, and chooses the lowest median time ratio among the taus whose median
    SAH ratio is at most the quality limit less the calibration margin (1.04; the margin is an addition of the main session).
    The full table is written out. Frozen here, before the timing."""
    _power_check(ctx)
    idl = ",".join(str(i) for i in split_ids_205()["calib"])
    cal = list(ctx.out["calibration_kept"])
    names = [f"cal_growth_{i}" for i in range(len(GRID))]
    time_sum: Dict[str, Dict[str, float]] = {}
    sah_sum: Dict[str, Dict[str, float]] = {}
    for m in cal:
        folder = ctx.stage_dir / m
        folder.mkdir(parents=True, exist_ok=True)
        arms = ["--arm", "baseline=baseline"]
        for name, tau in zip(names, GRID):
            arms += ["--arm", f"{name}=growth:{tau:.9g}"]
        prefix = folder / "calibrate"
        _run_tool(["--tau-replay", "--tree", str(ctx.root / ctx.out["trees"][m]["bin"]),
                   "--motion", str(ctx.root / ctx.out["motions"][m]["file"]), *arms, "--path-ids", idl,
                   "--warmup", str(int(CFG["calib_warmup"])), "--repeats", str(int(CFG["calib_repeats"])),
                   "--order-seed", str(int(CFG["order_seed"])), "--max-root-depth", str(MAX_DEPTH), "--out", str(prefix)],
                  log=folder / "calibrate.log")
        _, trows = F184.read_tool_csv(Path(f"{prefix}_timing.csv"))
        _, urows = F184.read_tool_csv(Path(f"{prefix}_update.csv"))
        t: Dict[str, float] = {}
        s: Dict[str, float] = {}
        for r in trows:
            t[r["arm"]] = t.get(r["arm"], 0.0) + float(r["block_ns_median"])
        for r in urows:
            s[r["arm"]] = s.get(r["arm"], 0.0) + float(r["sah_sum"])
        time_sum[m] = t
        sah_sum[m] = s
    time_by_mesh = [[time_sum[m][n] / time_sum[m]["baseline"] for m in cal] for n in names]
    sah_by_mesh = [[sah_sum[m][n] / sah_sum[m]["baseline"] for m in cal] for n in names]
    idx, rows, cap = G.choose_tau_205(GRID, time_by_mesh, sah_by_mesh, float(CFG["quality_limit"]),
                                      float(CFG["calibration_margin"]))
    for i, r in enumerate(rows):
        r["per_mesh_time_ratio"] = {m: time_by_mesh[i][j] for j, m in enumerate(cal)}
        r["per_mesh_sah_ratio"] = {m: sah_by_mesh[i][j] for j, m in enumerate(cal)}
    if idx is None:
        raise Incomplete(f"INCOMPLETE: no threshold meets the quality limit on the calibration meshes (median SAH ratio at most "
                         f"{cap:g} = {float(CFG['quality_limit']):g} less the margin {float(CFG['calibration_margin']):g}): "
                         + json.dumps([{k: r[k] for k in ('tau', 'median_time_ratio', 'median_sah_ratio')} for r in rows]))
    edge = "lowest" if idx == 0 else ("highest" if idx == len(GRID) - 1 else "interior")
    print(f"  tau {GRID[idx]:g} ({edge} value of the grid): median calibration time ratio "
          f"{_f(rows[idx]['median_time_ratio'])}, median calibration SAH ratio {_f(rows[idx]['median_sah_ratio'])}")
    return {"tau": GRID[idx], "tau_table": rows, "tau_edge": edge, "tau_cal_sah": rows[idx]["median_sah_ratio"],
            "tau_cal_cap": cap, "calibration_per_mesh_sah_at_tau": rows[idx]["per_mesh_sah_ratio"]}


def body_timing(ctx: Context) -> Dict[str, Any]:
    """Five arms on the 32 test paths (ids 64 to 95), in the same rounds, with the profile pass: the kept fresh test meshes,
    then the reported meshes of idea 184. The power plan is read before the first mesh and after the last."""
    before = _power_check(ctx)
    idl = ",".join(str(i) for i in split_ids_205()["test"])
    tau = float(ctx.out["tau"])
    timed: Dict[str, Any] = {}
    n_paths = len(split_ids_205()["test"])
    for m in list(ctx.out["kept"]) + list(CFG["reported_meshes"]):
        folder = ctx.stage_dir / m
        folder.mkdir(parents=True, exist_ok=True)
        arms = ["--arm", "baseline=baseline", "--arm", "baseline_b=baseline", "--arm", f"growth=growth:{tau:.9g}",
                "--arm", "always_refit=always_refit", "--arm", f"interval_{INTERVAL}=interval:{INTERVAL}"]
        prefix = folder / "run"
        _run_tool(["--tree", str(ctx.root / ctx.out["trees"][m]["bin"]), "--motion", str(ctx.root / ctx.out["motions"][m]["file"]),
                   *arms, "--path-ids", idl, "--warmup", str(int(CFG["warmup"])), "--repeats", str(ctx.p["repeats"]),
                   "--order-seed", str(int(CFG["order_seed"])), "--max-root-depth", str(MAX_DEPTH), "--profile",
                   "--out", str(prefix)], log=folder / "tool.log")
        n_arms = len(ARMS_T)
        checks = {"timing": (Path(f"{prefix}_timing.csv"), n_paths * n_arms),
                  "update": (Path(f"{prefix}_update.csv"), n_paths * FRAMES * n_arms),
                  "profile": (Path(f"{prefix}_profile.csv"), n_paths * n_arms)}
        for key, (path, want) in checks.items():
            if not path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {path.name}")
            header, rows = F184.read_tool_csv(path)
            problems = _header_problems(header, int(CFG["order_seed"]), int(CFG["warmup"]), ctx.p["repeats"])
            if problems:
                raise fc.StepFailed(f"{m}: {path.name} header: " + "; ".join(problems))
            if len(rows) != want:
                raise fc.StepFailed(f"{m}: {path.name} has {len(rows)} rows, expected {want}")
        timed[m] = {"timing": _rel(ctx, checks["timing"][0]), "update": _rel(ctx, checks["update"][0]),
                    "profile": _rel(ctx, checks["profile"][0])}
        print(f"  {m}: {n_arms} arms on {n_paths} paths")
    after = power_guard.check(ctx.mode)
    if (bool(after["ok"]), bool(after.get("override")), str(after.get("plan", ""))) != \
            (bool(before["ok"]), bool(before.get("override")), str(before.get("plan", ""))):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timed": timed, "power": {"before": _reading(before), "after": _reading(after)}}


def _read_mesh(ctx: Context, m: str, ids: List[int]) -> Any:
    """Timed blocks (path x arm), update rows (path x frame x arm) and profile rows of one mesh, in the test path order."""
    t = ctx.out["timed"][m]
    pos = {p: i for i, p in enumerate(ids)}
    n = len(ids)
    _, trows = F184.read_tool_csv(ctx.root / t["timing"])
    _, urows = F184.read_tool_csv(ctx.root / t["update"])
    _, prows = F184.read_tool_csv(ctx.root / t["profile"])
    block = {a: np.zeros(n) for a in ARMS_T}
    for r in trows:
        p = int(r["path"])
        if p in pos and r["arm"] in block:
            block[r["arm"]][pos[p]] = float(r["block_ns_median"])
    upd = {a: {k: np.zeros((n, FRAMES)) for k in FIELDS} for a in ARMS_T}
    for r in urows:
        p = int(r["path"])
        f = int(r["frame"])
        if p in pos and r["arm"] in upd:
            for k in FIELDS:
                upd[r["arm"]][k][pos[p], f] = float(r[k])
    return block, upd, prows


def _phase_table(prows_list: List[Any], arm: str) -> Dict[str, Any]:
    """Per-frame time of each phase of one arm (summed over meshes and paths) and the phase shares."""
    sums = {p: 0.0 for p in PHASES}
    total = 0.0
    denom = 0.0
    for prows in prows_list:
        for r in prows:
            if r["arm"] != arm:
                continue
            denom += float(r["k_repeats"]) * FRAMES
            total += float(r["total_ns"])
            for p in PHASES:
                sums[p] += float(r[f"{p}_ns"])
    if denom <= 0:
        raise fc.StepFailed(f"no profile rows for {arm}")
    try:
        shares = R.phase_shares(sums, total)
    except ValueError as exc:
        raise fc.StepFailed(f"{arm}: the phase timers do not add up: {exc}") from exc
    per_frame = {p: sums[p] / denom / 1e3 for p in PHASES}
    per_frame["rest"] = max(total - sum(sums.values()), 0.0) / denom / 1e3
    return {"per_frame_us": per_frame, "total_per_frame_us": total / denom / 1e3, "share": shares}


def _decider(growth: Dict[str, Any], engine: Dict[str, Any]) -> str:
    diffs = {p: growth["per_frame_us"][p] - engine["per_frame_us"][p] for p in (*PHASES, "rest")}
    top = max(diffs, key=lambda p: abs(diffs[p]))
    gap = 100.0 * diffs[top] / engine["total_per_frame_us"] if engine["total_per_frame_us"] > 0 else float("nan")
    verb = "slower" if growth["total_per_frame_us"] > engine["total_per_frame_us"] else "faster"
    return (f"The growth rule is {verb} than the engine rule ({growth['total_per_frame_us']:.2f} against "
            f"{engine['total_per_frame_us']:.2f} us per frame). The part that decides is {PHASE_LABELS[top]}: "
            f"{growth['per_frame_us'][top]:.2f} against {engine['per_frame_us'][top]:.2f} us, {gap:+.0f} % of the engine "
            f"rule's frame.")


def body_score(ctx: Context) -> Dict[str, Any]:
    """Guards first, then the gate row of the test set (pooled over the test paths, bootstrap over whole paths, joint across
    the test meshes), the per-mesh A/A controls and ratios, the reported tiers and arms (never gated), the rebuilds per frame
    and the time breakdown of the growth and engine rules."""
    test = list(ctx.out["kept"])
    rep = list(CFG["reported_meshes"])
    ids = split_ids_205()["test"]
    n = len(ids)
    draws = split_bootstrap_205(n)
    level = BAR.CI_LEVEL
    ratio_max, half_max = float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"])
    block_min = float(CFG["block_min_ns"])
    problems: List[str] = []
    notes: List[str] = []
    degenerate: List[str] = []
    data: Dict[str, Any] = {}
    for m in test + rep:
        block, upd, prows = _read_mesh(ctx, m, ids)
        data[m] = (block, upd, prows)
        for a in ARMS_T:
            short = int(np.sum(block[a] < block_min))
            if short:
                # The block floor is a timing-precision guard of mine, not a rule of the gate text. A gated block under
                # half the floor still blocks the verdict; one between half the floor and the floor is a note.
                very_short = int(np.sum(block[a] < 0.5 * block_min))
                msg = (f"{m} {a}: {short} timed blocks under {block_min:.0f} ns (shortest "
                       f"{float(np.min(block[a])):.0f} ns)")
                # Owner's decision of 2026-11-26 (multiple choice, item 305): the block floor is the main session's own precision
                # guard, not part of the gate; on his word a short block is a note for every arm (three meshes had gated
                # blocks of 2.1 to 2.4 ms, under half the floor). The control check and the gate are unchanged.
                notes.append(msg)
    for m in test:
        _, upd, _ = data[m]
        degenerate += [f"{m}: {x}" for x in R.reference_guard(upd["baseline"]["rebuilt_roots"], "the engine rule")]
        degenerate += [f"{m}: {x}" for x in R.reference_guard(upd["growth"]["rebuilt_roots"], "the growth rule")]
    if degenerate:
        (ctx.stage_dir / "scores.json").write_text(json.dumps({"degenerate": degenerate}, indent=1), encoding="utf-8")
        raise Incomplete("INCOMPLETE: degenerate " + "; ".join(degenerate))

    per_mesh: Dict[str, Any] = {}
    for m in test + rep:
        block, upd, _ = data[m]
        own = P.pooled_median_ci({m: [block["growth"]]}, {m: block["baseline"]}, draws, level)
        ref = P.pooled_median_ci({m: [block["always_refit"]]}, {m: block["baseline"]}, draws, level)
        itv = P.pooled_median_ci({m: [block[f"interval_{INTERVAL}"]]}, {m: block["baseline"]}, draws, level)
        ctrl = P.pooled_control({m: block["baseline_b"]}, {m: block["baseline"]}, draws, level, ratio_max, half_max)
        sah = {a: float(upd[a]["sah_sum"].sum()) for a in ARMS_T}
        per_mesh[m] = {
            "tier": "test" if m in test else m.rsplit("_", 1)[0],
            "triangles": int(ctx.out["merged"][m]["triangles"]) if m in test else None,
            "time_growth_vs_engine": float(own["median"]), "ci_upper_growth_vs_engine": float(own["ci_upper"]),
            "time_always_refit_vs_engine": float(ref["median"]), "time_interval_vs_engine": float(itv["median"]),
            "sah_vs_engine": {a: sah[a] / max(sah["baseline"], 1e-12) for a in ARMS_T},
            "rebuilt_roots_per_frame": {a: float(upd[a]["rebuilt_roots"].mean()) for a in ARMS_T},
            "rebuilt_nodes_per_frame": {a: float(upd[a]["rebuilt_nodes"].mean()) for a in ARMS_T},
            "control_median": float(ctrl["median"]), "control_half_width": float(ctrl["half_width"]),
        }
        for msg in G.control_problems(f"{m} A/A (engine rule timed twice)", ctrl, ratio_max, half_max):
            (problems if m in test else notes).append(msg)

    test_blocks = {m: [data[m][0]["growth"]] for m in test}
    test_engine = {m: data[m][0]["baseline"] for m in test}
    pooled = P.pooled_median_ci(test_blocks, test_engine, draws, level)
    if not (np.isfinite(float(pooled["median"])) and np.isfinite(float(pooled["ci_upper"]))):
        raise fc.StepFailed(f"the pooled test-set median or CI is not finite ({pooled['median']}, {pooled['ci_upper']})")
    row = G.gate_row(pooled["median"], pooled["ci_upper"], [per_mesh[m]["sah_vs_engine"]["growth"] for m in test])

    tiers: Dict[str, Any] = {}
    for tier in ("T250k", "T500k"):
        ms = [m for m in rep if m.startswith(tier + "_")]
        if not ms:
            continue
        r = P.pooled_median_ci({m: [data[m][0]["growth"]] for m in ms}, {m: data[m][0]["baseline"] for m in ms}, draws, level)
        tiers[tier] = {"meshes": ms, "time_growth_vs_engine": float(r["median"]), "ci_upper": float(r["ci_upper"]),
                       "sah_growth_vs_engine_median": float(np.median([per_mesh[m]["sah_vs_engine"]["growth"] for m in ms]))}

    reported_arms: Dict[str, Any] = {}
    for a in (*REPORTED_ARMS, "growth"):
        v = P.pooled_median_ci({m: [data[m][0][a]] for m in test}, test_engine, draws, level)
        reported_arms[a] = {"time_vs_engine": float(v["median"]), "ci_upper": float(v["ci_upper"]),
                            "sah_vs_engine_median": float(np.median([per_mesh[m]["sah_vs_engine"][a] for m in test]))}

    rebuilds = {a: float(np.median([per_mesh[m]["rebuilt_roots_per_frame"][a] for m in test])) for a in ARMS_T}
    breakdown = {arm: _phase_table([data[m][2] for m in test], arm) for arm in ("baseline", "growth")}
    sentence = _decider(breakdown["growth"], breakdown["baseline"])

    out = {"test": test, "reported": rep, "calibration": list(ctx.out["calibration_kept"]), "gate_row": row,
           "pooled_test": {"median": float(pooled["median"]), "ci_upper": float(pooled["ci_upper"])},
           "per_mesh": per_mesh, "reported_tiers": tiers, "reported_arms": reported_arms,
           "rebuilt_roots_per_frame_median": rebuilds, "breakdown": breakdown, "sentence": sentence,
           "problems": problems, "notes": notes,
           "tau": float(ctx.out["tau"]), "tau_edge": ctx.out["tau_edge"],
           "calibration_sah_at_tau": float(ctx.out["tau_cal_sah"]),
           "test_sah_median_at_tau": float(row["median_sah_ratio"]),
           "test_sah_per_mesh": {m: per_mesh[m]["sah_vs_engine"]["growth"] for m in test}}
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    if problems:
        raise Incomplete("INCOMPLETE: " + "; ".join(problems))
    return {"scores": _rel(ctx, path), "gate_row": row}


def body_summary(ctx: Context) -> Dict[str, Any]:
    scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    row = ctx.out["gate_row"]
    result = GATE_SPEC.evaluate([row], expected=1)
    test = list(ctx.out["kept"])
    cal = list(ctx.out["calibration_kept"])
    lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
             f"Decision: {result.verdict} ({result.detail}).", "", G.FRESH_SENTENCE, "", G.SCOPE, "", G.CALIBRATION_SENTENCE, "",
             f"Test set: median pooled time ratio growth / engine {_f(row['median_time_ratio'])} (CI upper "
             f"{_f(row['ci_upper_time_ratio'])}); median pooled SAH ratio growth / engine {_f(row['median_sah_ratio'])} "
             f"(limit {G.QUALITY_LIMIT:.2f}).", "",
             "| test mesh | triangles | time growth / engine (own CI upper) | SAH growth / engine | A/A ratio | A/A half-width |",
             "|---|---:|---:|---:|---:|---:|"]
    for m in test:
        s = scores["per_mesh"][m]
        lines.append(f"| {m} | {s['triangles']} | {_f(s['time_growth_vs_engine'])} ({_f(s['ci_upper_growth_vs_engine'])}) | "
                     f"{_f(s['sah_vs_engine']['growth'])} | {_f(s['control_median'])} | {_f(s['control_half_width'])} |")
    lines += ["", "Fresh test meshes and their member lists (idea 89's member names):", ""]
    for m in test:
        lines.append(f"- {m}: " + ", ".join(ctx.out["fresh_members"][m]))
    lines += ["", "Fresh calibration meshes (kept) and their member lists:", ""]
    for m in cal:
        lines.append(f"- {m}: " + ", ".join(ctx.out["fresh_members"][m]))
    if ctx.out["dropped"]:
        lines += ["", "Dropped fresh meshes: " + json.dumps(ctx.out["dropped"], sort_keys=True), ""]
    edge = scores["tau_edge"]
    where = ("the edge of the grid (the choice is limited by the grid, not by the limit)" if edge != "interior"
             else "inside the grid")
    lines += ["", f"Calibration (an addition of this idea; fresh meshes, path ids 0 to 31; the median over the "
              f"{len(cal)} calibration meshes of each ratio; the chosen tau is the lowest median time ratio among the taus "
              f"whose median SAH ratio is at most {ctx.out['tau_cal_cap']:g}, i.e. the quality limit {G.QUALITY_LIMIT:.2f} less "
              f"the margin {float(CFG['calibration_margin']):g} added by the main session): tau {ctx.out['tau']:g}. The choice "
              f"lands at the {edge} value of the grid, {where}.", "",
              "| tau | median calibration time ratio | median calibration SAH ratio | min SAH | max SAH |",
              "|---:|---:|---:|---:|---:|"]
    for t in ctx.out["tau_table"]:
        lines.append(f"| {t['tau']:g} | {_f(t['median_time_ratio'])} | {_f(t['median_sah_ratio'])} | "
                     f"{_f(t['min_sah_ratio'])} | {_f(t['max_sah_ratio'])} |")
    lines += ["", "Per calibration mesh at the chosen tau (SAH ratio growth / engine):", ""]
    for m, v in ctx.out["calibration_per_mesh_sah_at_tau"].items():
        lines.append(f"- {m}: {_f(v)}")
    lines += ["", f"Calibration said median SAH {_f(scores['calibration_sah_at_tau'])} at this tau; the test reads median "
              f"{_f(scores['test_sah_median_at_tau'])} over the test meshes (limit {G.QUALITY_LIMIT:.2f}).", ""]
    lines += ["## Reported, never gated", "", "| tier | time growth / engine (pooled) | CI upper | SAH growth / engine |",
              "|---|---:|---:|---:|"]
    for tier, v in scores["reported_tiers"].items():
        lines.append(f"| {tier} (idea 184's meshes) | {_f(v['time_growth_vs_engine'])} | {_f(v['ci_upper'])} | "
                     f"{_f(v['sah_growth_vs_engine_median'])} |")
    lines += ["", "| arm (test set, against the engine rule) | time (pooled) | CI upper | SAH (median) |", "|---|---:|---:|---:|"]
    for a, v in scores["reported_arms"].items():
        lines.append(f"| {a} | {_f(v['time_vs_engine'])} | {_f(v['ci_upper'])} | {_f(v['sah_vs_engine_median'])} |")
    lines += ["", "Rebuilt subtrees per frame (median over the test meshes): " +
              ", ".join(f"{a} {v:.2f}" for a, v in scores["rebuilt_roots_per_frame_median"].items()), ""]
    lines += ["## Time by part per frame (profile pass, test meshes; microseconds and share of the frame)", "",
              "| arm | " + " | ".join(PHASE_LABELS[p] for p in (*PHASES, "rest")) + " | total |",
              "|---|" + "---:|" * (len(PHASES) + 2)]
    for arm, bd in scores["breakdown"].items():
        cells = [f"{bd['per_frame_us'][p]:.2f} us ({100.0 * bd['share'][p]:.0f} %)" for p in (*PHASES, "rest")]
        lines.append(f"| {arm} | " + " | ".join(cells) + f" | {bd['total_per_frame_us']:.2f} us |")
    lines += ["", scores["sentence"], "",
              "No network is used in this idea, so no inference is timed; the only inference is the tool's own tree work.", "",
              "## What this does not say", "",
              "- The test and calibration meshes are new groupings of idea 89's closed meshes, not new source models.",
              "- The denominator is the engine rule (refit each frame, rebuild the whole tree past 1.2 times the SAH sum).",
              "- Group boxes are cubes of side sqrt(area) around idea 79's centroid; the motion is synthetic (idea 118's).",
              f"- Quick runs use the same meshes and {CFG['quick_repeats']} timed rounds; never a verdict.", ""]
    report = ctx.stage_dir / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:8]))
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only, never a verdict")
    return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED + ".")


STAGES = [
    _stage("source", body_source, "the pins, the tool at its pin and its --self-check, idea 184's member lists, idea 194's kept lists"),
    _stage("meshes", body_meshes, "fresh merged meshes: calibration (seeds 20261921 to 20261923) and test (seeds 20261911 to 20261914)"),
    _stage("prepare", body_prepare, "idea 79's prepare mode (its tool at its pin) on the kept calibration and test meshes: groups.csv"),
    _stage("tree", body_tree, "per mesh: groups.csv, idea 118's build and refit, idea 100's save_tree, the tool's tree file"),
    _stage("motion", body_motion, "per mesh: 96 seeded moving-object paths (ids 0 to 31 equal idea 184's; 64 to 95 new)"),
    _stage("calibrate", body_calibrate, "the growth grid replayed on paths 0 to 31 of the fresh calibration meshes; median rule; one tau"),
    _stage("timing", body_timing, "test and reported meshes: five arms on paths 64 to 95, profile pass"),
    _stage("score", body_score, "gate row, A/A controls, degenerate guards, reported tiers and arms, breakdown"),
    _stage("summary", body_summary, "gate_summary.md and the PASS/FAIL decision (GateSpec, one row)"),
]

PARAMS = Params(common=dict(config=CFG,
                            pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in CFG["pins"]}),
                full=dict(repeats=int(CFG["repeats"])),
                quick=dict(repeats=int(CFG["quick_repeats"])))

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=["calibrate", "timing"])

if __name__ == "__main__":
    PIPE.main()
