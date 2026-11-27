"""
Idea 218: the sine field of idea 204, timed inside winner 183's frame (idea 179's native tool, with the new `sine` arm).

The question: is idea 204's sine field faster or equal to winner 183's atlas in a timed frame, while skipping more
triangles, once the wrong-pixel match is set on new views (plan .ignore/implementation/plan_218_sine_field_timed.md)?
Gate: configs/gate.json (option A of the owner's picks, decision 345). Winner 183 and ideas 179, 190 and 204 are read,
never edited.

Two network sets, one gate (the set is a run parameter; "network_set" in configs/timed.json, or the flag --small):
    204    idea 204's 15 networks (2 x 64), read by sha256 pin. Nothing is trained. The default.
    small  2 x 32 networks trained by stage train_small (after labels) through idea 204's own training function, on
           CUDA. The owner's step when the quick run of the 204 set projects a loss on most statues. Every stage of
           this set has its own folder (NN_name_small) and its own quick projection file, so the 204 set's records stay.
           The table A half of reproduce is skipped (there is no table A for these networks).

Stages, in order:
    source     pins (an empty pin is INCOMPLETE), the tool's pin, the input files, the arm list, the seed check against
               ideas 179, 183, 190 and 204; a full run also needs a quick run that did not project a loss
    views      the match (M), quality (Q) and timed (T) view sets per statue; no collision with 183's views
    labels     the tool's exact labels for M, Q and T (tool --mode labels, idea 179's mode, unchanged)
    reproduce  183's atlas arm reproduces 183's equal-quality record; 204's networks reproduce idea 204's table A
    match      the sine threshold on M only (median AND 95th percentile against the atlas's), written to disk
    fresh      Q and T read once: wrong pixels and skipped shares of both arms; the fresh-view check (reported)
    export     the sine model files and the exact-mask files for the tool; the tool's sine scores against numpy
    timing     tool --mode time, the arms of configs/timed.json, shuffled rounds, GPU frame times; Turbo required
    profile    tool --mode profile on the atlas (cost by difference, reported)
    shots      tool --mode shots (screenshots, read before the result is accepted)
    side       the PyTorch side table, atlas and sine, GPU and CPU (reported only)
    gate       the per-statue rows; quick run: INCOMPLETE with the projection; full run: GateSpec and ctx.decide_gate

    python scripts/run_flow.py --quick     two statues, one seed, short runs: wiring and rates only, ends INCOMPLETE
    python scripts/run_flow.py             the full run (CUDA, the tool built and pinned, Turbo, five statues, three seeds)
    python scripts/run_flow.py --quick --small     the quick run of the small set (trains its two statues first)
    python scripts/run_flow.py --small             the full run of the small set (needs its own quick run on record)
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAY = IDEA.parent
REPO = PLAY.parent
SCRIPTS = Path(__file__).resolve().parent
for _p in (PLAY / "_shared", PLAY / "179_curved_occlusion_large_meshes" / "scripts", PLAY / "204_sine_field_curved_occlusion" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))           # read only: 179's modules, 204's sine_core and count_core, the shared engine
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import field_core as FC  # noqa: E402  (idea 179, unchanged)
import field_train_gpu as TG  # noqa: E402  (idea 179, unchanged: resolve_cuda is CUDA or an error)
import flow_math as F179  # noqa: E402  (idea 179, unchanged: aa_check, the A/A statistic winner 183 used)
import count_core as CC  # noqa: E402  (idea 204, read only: view_numbers)
import sine_core as SC  # noqa: E402  (idea 204, read only: score_cuda, forward_np)
import power_guard as PG  # noqa: E402  (playground/_shared, read only)
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402
import flow_common as fc  # noqa: E402
import match_core as MC  # noqa: E402
import gate_math as GM  # noqa: E402
import export_sine as ES  # noqa: E402
import steady_timing as ST  # noqa: E402
import arms_core as AC  # noqa: E402
import small_core as SM  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "timed.json").read_text(encoding="utf-8"))
GATE: Dict[str, Any] = json.loads((IDEA / "configs" / "gate.json").read_text(encoding="utf-8"))
PINS: Dict[str, str] = {k: v for k, v in json.loads((IDEA / "configs" / "source_pins.json").read_text(encoding="utf-8")).items()
                        if not k.startswith("_")}
# The network set of this run: idea 204's 2 x 64 networks (the default), or the 2 x 32 networks of stage train_small
# (flag --small, or "network_set" in configs/timed.json). The gate is the same; only the networks change.
NETWORK_SET, ARGV = SM.pick_network_set(sys.argv[1:], CFG.get("network_set", "204"))
SMALL: Dict[str, Any] = CFG["small_network"]
SUFFIX = SM.set_suffix(NETWORK_SET)
PINS_SMALL: Dict[str, str] = {k: v for k, v in json.loads((IDEA / SMALL["pins"]).read_text(encoding="utf-8")).items()
                              if not k.startswith("_")}
SMALL_ROOT = REPO / SMALL["networks_root"]
REF183 = REPO / CFG["parent_183"]
REF204 = REPO / CFG["parent_204"]
SUMMARY204 = REPO / CFG["summary_204"]
TOOL = REPO / CFG["tool"]
ARMS: List[Dict[str, Any]] = list(CFG["arms"])
AA_PAIRS: List[Dict[str, Any]] = list(CFG["aa_pairs"])
GATED_ARMS: List[str] = list(CFG["gated_arms"])
CRIT = {c["metric"]: c for c in GATE["criteria"]}
UPPER = float(CRIT["ratio_median"]["threshold"])
GATE_TEXT: str = GATE["gate"]
GATE_SPEC = GateSpec(
    quantifier=GATE["quantifier"], at_least=int(GATE["at_least"]), unit=GATE["unit"],
    criteria=tuple(Criterion(c["metric"], c["op"], float(c["threshold"])) for c in GATE["criteria"]),
    quantifier_phrase=GATE["gate_phrase"], min_units=int(GATE["of"]),
    baseline="winner 183's atlas field, timed in its frame, against idea 204's sine field matched on new views",
    model_scored=True, min_views_full=int(GATE["min_views_full"]), min_seeds_full=int(GATE["min_seeds_full"]),
    notes="option A (owner's pick, decision 345): a statue passes when its sine / field frame-time ratio and the upper end are "
          "at most 1.015, its sine / whole ratio and upper end are below 1, and it skips more triangles than the atlas on the "
          "fresh views (worst seed); the match is reported only.")
RENDERER = CFG["renderer_required"]
TIMEOUTS: Dict[str, float] = {k: float(v["timeout_minutes"]) * 60.0 for k, v in CFG["stages"].items()}
TIMEOUTS[SM.TRAIN_STAGE] = float(SMALL["stage_timeout_minutes"]) * 60.0
STAGE_SECONDS: Dict[str, float] = {}
STOP = threading.Event()      # set when a stage passes its limit: a running tool command is ended
VIEW_KINDS = MC.VIEW_KINDS


def _p(rel: str) -> Path:
    return REPO / rel


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _log(msg: str) -> None:
    print(msg, flush=True)


def _quick(ctx: Context) -> bool:
    return ctx.mode == "quick"


def _device() -> Dict[str, Any]:
    """CUDA or the stage ends INCOMPLETE. The networks are scored on the GPU, where the frame uses them."""
    try:
        return TG.resolve_cuda()
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: CUDA is needed for the network stages: {exc}") from exc


def _walk(d: Any, keys: Sequence[Any]) -> Any:
    for k in keys:
        if not isinstance(d, dict) or str(k) not in d:
            raise KeyError(".".join(str(x) for x in keys))
        d = d[str(k)]
    return d


def _json_dump(path: Path, obj: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float, sort_keys=True), encoding="utf-8")
    return path


def _key(mesh: str, seed: Any) -> str:
    return f"{mesh}_seed{int(seed)}"


def _per_seed_ids(ctx: Context) -> List[Tuple[str, int]]:
    return [(m, int(s)) for m in ctx.p["meshes"] for s in ctx.p["seeds"]]


# -- the files of winner 183 and idea 204 (read only) -----------------------------------------------------------------

def _ref_views(mesh: str, which: str) -> Path:
    return REF183 / f"03_tool/views/{mesh}_{which}.csv"


def _ref_labels(mesh: str) -> Path:
    return REF183 / f"04_labels/{mesh}/held"


def _atlas(mesh: str, seed: int) -> Path:
    return REF183 / f"06_train/{mesh}/seed{seed}/atlas.x179f.bin"


def _wide_mask(mesh: str, seed: int) -> Optional[Path]:
    """Winner 183's widened stored mask of this statue and seed (its k is in the file name), or None."""
    found = sorted((REF183 / f"06_train/{mesh}/seed{seed}").glob("mask_wide_k*.x183m.bin"))
    if len(found) > 1:
        raise fc.StepFailed(f"{mesh} seed {seed}: more than one widened mask in winner 183's record")
    return found[0] if found else None


def _equal(mesh: str, seed: int) -> Path:
    return REF183 / f"09_equal/{mesh}_seed{seed}/equal_quality.json"


def _net_dir(mesh: str, seed: int, which: Optional[str] = None) -> Path:
    """The folder of one network (sine.npz and meta.json, idea 204's layout): idea 204's record for the set "204",
    this idea's small_networks folder for the set "small". which: a set, or None for the set of this run."""
    which = NETWORK_SET if which is None else which
    if which == "small":
        return SMALL_ROOT / mesh / f"seed{int(seed)}"
    return REF204 / f"02_train/{mesh}/seed{int(seed)}"


def _sine_npz(mesh: str, seed: int, which: Optional[str] = None) -> Path:
    return _net_dir(mesh, seed, which) / "sine.npz"


def _sine_meta(mesh: str, seed: int, which: Optional[str] = None) -> Dict[str, Any]:
    meta = json.loads((_net_dir(mesh, seed, which) / "meta.json").read_text(encoding="utf-8"))
    if "w0" not in meta or "hidden" not in meta:
        raise fc.StepFailed(f"{mesh} seed {seed}: the network's meta.json has no w0 or no hidden sizes")
    hidden = [int(h) for h in meta["hidden"]]
    if len(hidden) != 2 or hidden[0] != hidden[1] or hidden[0] not in ES.WIDTHS:
        raise Incomplete(f"INCOMPLETE: {mesh} seed {seed}: the network is {meta['hidden']}; the tool's sine arm is built "
                         f"for two hidden layers of one width, {' or '.join(str(w) for w in ES.WIDTHS)}")
    want = [int(h) for h in SMALL["hidden"]] if (NETWORK_SET if which is None else which) == "small" else [ES.HIDDEN, ES.HIDDEN]
    if hidden != want:
        raise fc.StepFailed(f"{mesh} seed {seed}: the network is {hidden}, the network set asks for {want}")
    return meta


def _net(mesh: str, seed: int, which: Optional[str] = None) -> Tuple[Any, Tuple[float, float], float]:
    """(layers, planar pair, w0) of one network of a set."""
    layers, planar = ES.read_npz(_sine_npz(mesh, seed, which))
    return layers, planar, float(_sine_meta(mesh, seed, which)["w0"])


# -- the tool: every command has a timeout and a stall watch ----------------------------------------------------------

def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_tool(mode: str, args: Sequence[Any], log: Path) -> str:
    """One call of the tool: output to `log`, a timeout (configs/timed.json, command_timeouts_minutes), a stall watch
    (no new output for stall_seconds) and the stage's stop flag. Returns the output text. Exit 3 (not on AC power) and
    exit 5 (OpenGL below 4.3) are INCOMPLETE; any other non-zero exit is a failed step."""
    cmd = [str(TOOL), "--mode", mode, *[str(a) for a in args]]
    timeout_s = float(CFG["command_timeouts_minutes"][mode]) * 60.0
    stall_s = float(CFG["stall_seconds"])
    fc._record_binary(cmd[0])
    _log("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(log, "wb") as fh:
        try:
            proc = subprocess.Popen(cmd, cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT)
        except OSError as exc:
            raise fc.StepFailed(f"cannot launch {cmd[0]}: {exc}") from exc
        last, moved = -1, time.time()
        while proc.poll() is None:
            time.sleep(1.0)
            now = time.time()
            size = log.stat().st_size
            if size != last:
                last, moved = size, now
            why = None
            if STOP.is_set():
                why = "the stage passed its time limit"
            elif now - t0 > timeout_s:
                why = f"timeout after {timeout_s / 60.0:.0f} minutes"
            elif now - moved > stall_s:
                why = f"stall: no new output for {stall_s:.0f} s"
            if why is not None:
                _kill(proc)
                raise fc.StepFailed(f"{why}: tool --mode {mode} ({log.name})")
    text = log.read_bytes().decode("utf-8", errors="replace")
    tail = "\n".join(text.strip().splitlines()[-8:])
    if tail:
        _log(tail)
    _log(f"  -> exit {proc.returncode} ({time.time() - t0:.1f}s)")
    if proc.returncode == 3:
        raise Incomplete("INCOMPLETE: the tool refused to time on battery power (plug in)")
    if proc.returncode == 5:
        raise Incomplete("INCOMPLETE: BLOCKED: the tool needs OpenGL 4.3")
    if proc.returncode != 0:
        raise fc.StepFailed(f"tool --mode {mode} failed with exit {proc.returncode} (log {_rel(log)})")
    return text


def _tool_json(text: str) -> Dict[str, Any]:
    lines = [ln for ln in text.splitlines() if ln.strip().startswith("{")]
    if not lines:
        raise fc.StepFailed("the tool printed no JSON line")
    return json.loads(lines[-1])


def _kv(line: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for tok in line.split()[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def _lines(text: str, prefix: str) -> List[str]:
    return [ln for ln in text.splitlines() if ln.startswith(prefix)]


def _tool_mesh_args(mesh: str) -> List[str]:
    """The mesh and frame arguments of winner 183's commands (idea 179's _tool_mesh_args)."""
    t = CFG["tool_args"]
    return ["--mesh", str(REPO / CFG["mesh_files"][mesh]), "--cluster", str(int(t["cluster"])), "--width", str(int(t["width"])),
            "--height", str(int(t["height"])), "--zone-deg", str(t["zone_deg"]), "--shells-per-octave", str(t["shells_per_octave"]),
            "--score-pass", str(t["score_pass"])]


def _time_args(warmup: int, repeats: int, order_seed: int) -> List[str]:
    t = CFG["tool_args"]
    return ["--frames", str(int(t["frames"])), "--path-amp", str(t["path_amp_deg"]), "--warmup", str(int(warmup)),
            "--repeats", str(int(repeats)), "--order-seed", str(int(order_seed)), "--stats-stride", str(int(t["stats_stride"]))]


def _require_turbo(ctx: Context) -> Dict[str, Any]:
    try:
        return PG.require_turbo("quick" if _quick(ctx) else "full")
    except PG.PowerPlanError as exc:
        raise Incomplete(f"INCOMPLETE: the power plan is not Turbo: {exc}") from exc


# -- stage wrappers: a time limit per stage; a pure-rule ValueError is a failed step ----------------------------------

def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    box: Dict[str, Any] = {}
    STOP.clear()

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # re-raised in the caller's thread
            box["exc"] = exc

    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        STOP.set()                    # a running tool command sees the flag and is ended
        th.join(30.0)
        raise fc.StepFailed(f"timeout: stage {name} passed its {timeout_s:.0f} s limit")
    if "exc" in box:
        raise box["exc"]
    return box["out"]


def guarded(fn: Callable[[Context], Dict[str, Any]], name: str):
    def run(ctx: Context) -> Dict[str, Any]:
        t0 = time.perf_counter()

        def body() -> Dict[str, Any]:
            try:
                return fn(ctx)
            except ValueError as exc:
                raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
        out = with_timeout(name, body, TIMEOUTS[name])
        STAGE_SECONDS[name] = time.perf_counter() - t0
        return out
    return run


# -- source -----------------------------------------------------------------------------------------------------------

def _load_config(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    import yaml  # the yaml configs of ideas 179, 183 and 190 (those flows read them with the same library)

    return yaml.safe_load(text)


def _seed_check() -> Dict[str, Any]:
    """Idea 218's seeds against its own config and against every seed of ideas 179, 183, 190 and 204."""
    v = CFG["views"]
    if dict(v["seed_base"]) != dict(MC.SEED_BASE) or int(v["round_order_seed_base"]) != MC.ROUND_ORDER_SEED_BASE \
            or int(v["bootstrap_seed"]) != MC.BOOTSTRAP_SEED:
        raise fc.StepFailed("the seeds of configs/timed.json are not the seeds of scripts/match_core.py")
    used = MC.used_view_seeds(len(CFG["meshes"]), len(v["shells_units"]), len(CFG["seeds"]))
    own = MC.own_seed_overlaps(used)
    if own:
        raise fc.StepFailed(f"idea 218 uses a seed twice: {own[:3]}")
    bases: List[int] = []
    offsets: List[int] = []
    read = []
    for src in CFG["earlier_seed_sources"]:
        path = _p(src["file"])
        if not path.is_file():
            raise Incomplete(f"INCOMPLETE: a seed source of an earlier idea is missing: {src['file']}")
        cfg = _load_config(path)
        vals = MC.collect_seed_values(cfg)
        bases += vals
        if isinstance(cfg, dict) and isinstance(cfg.get("view_seed_offset"), int):
            offsets.append(int(cfg["view_seed_offset"]))
        read.append({"idea": src["idea"], "file": src["file"], "seed_values": len(vals)})
    old = MC.earlier_seeds(bases, offsets=offsets or (0,), model_seeds=[int(s) for s in CFG["seeds"]])
    new = sorted({s for vals in used.values() for s in vals})
    clash = MC.seed_clashes(new, old)
    if clash:
        raise fc.StepFailed(f"a seed of idea 218 was used by an earlier idea: {clash[:5]}")
    return {"used": used, "earlier_sources": read, "earlier_numbers": len(old), "clashes": 0}


def _quick_record(ctx: Context) -> Dict[str, Any]:
    """A full run needs a quick run made with this tool binary whose projection did not say 'loses on most statues'
    (the owner's stop rule, decision 345)."""
    path = fc.output_root(IDEA, "quick") / _projection_name()
    how = "run_all.bat --quick" + (" --small" if NETWORK_SET == "small" else "")
    if not path.is_file():
        raise Incomplete(f"INCOMPLETE: no quick run of the {_set_words()} on record: run `{how}` first (it writes "
                         f"{_projection_name()})")
    proj = json.loads(path.read_text(encoding="utf-8"))
    if proj.get("network_set", "204") != NETWORK_SET:    # a record written before the sets existed is the 204 set's
        raise Incomplete(f"INCOMPLETE: the quick projection on record is not of the {_set_words()}: run `{how}` again")
    if proj.get("tool_sha256") != fc.sha256_file(TOOL):
        raise Incomplete(f"INCOMPLETE: the quick projection was made with another tool binary: run `{how}` again")
    if proj.get("loses_on_most"):
        raise Incomplete(_loss_text(proj.get("losers", [])) + " No frame of the full run was timed.")
    return {"file": _rel(path), "losers": proj.get("losers", []), "loses_on_most": False}


def _projection_name() -> str:
    """The quick projection file of this run's network set (the two sets keep their own records)."""
    return f"quick_projection{SUFFIX}.json"


def _set_words() -> str:
    if NETWORK_SET == "small":
        return f"small network set ({SMALL['size'].replace('x', ' x ')}, trained in this folder)"
    return "network set of idea 204 (2 x 64)"


def _loss_text(losers: Sequence[str]) -> str:
    """The stop message of the owner's rule (decision 345), per network set."""
    head = (f"INCOMPLETE: the quick run of the {_set_words()} projects a loss for the sine pass on most statues ("
            + ", ".join(losers) + f"; limit {UPPER}).")
    if NETWORK_SET == "small":
        return head + (" The smaller network was the owner's step for this case and it projects a loss too. There is no "
                       "further automatic step: the idea stops here until the owner decides. Nothing is claimed.")
    return head + (" Owner's rule (decision 345): stop and train a smaller network first, then time that: run "
                   "`run_all.bat --quick --small` (stage train_small, 2 x 32, on the GPU). Nothing is claimed.")


def _train_label_files(mesh: str) -> List[Path]:
    """Winner 183's training labels of one statue (what idea 204 trained on)."""
    return [REF183 / f"04_labels/{mesh}/train_{part}.bin" for part in ("pixels", "flags", "units")]


def _check_small_inputs(ctx: Context) -> int:
    """The small set's own inputs: its candidates and width, its pins (the training labels), the code files. Its
    settings are compared with idea 204's in stage train_small, where idea 204's flow is loaded."""
    SM.candidates(SMALL)                                  # a ValueError here is a failed step (two layers, one width)
    if int(SMALL["hidden"][0]) not in ES.WIDTHS:
        raise fc.StepFailed(f"the small network's width {SMALL['hidden']} has no shader build in the tool ({ES.WIDTHS})")
    if sorted(int(s) for s in SMALL["seeds"]) != sorted(int(s) for s in CFG["seeds"]):
        raise fc.StepFailed("the small network's seeds are not the flow's seeds")
    for rel in list(SMALL["code_files"]) + [SMALL["flow_204"]]:
        if not _p(rel).is_file():
            raise Incomplete(f"INCOMPLETE: a file the training needs is missing: {rel}")
    empty = [k for k, v in PINS_SMALL.items() if not str(v).strip()]
    if empty:
        raise Incomplete(f"INCOMPLETE: the small set is not set up: {len(empty)} pin(s) empty in {SMALL['pins']}, for "
                         "example " + "; ".join(empty[:2]))
    for m in ctx.p["meshes"]:
        for path in _train_label_files(m):
            rel = _rel(path)
            if rel not in PINS_SMALL:
                raise fc.StepFailed(f"a training input is read but not pinned: {rel}")
            if not path.is_file():
                raise Incomplete(f"INCOMPLETE: a training input is missing: {rel}")
            if fc.sha256_file(path) != PINS_SMALL[rel]:
                raise fc.StepFailed(f"pinned training input changed: {rel}")
    return len(PINS_SMALL)


def source_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        if GATE["gate_phrase"] not in GATE_TEXT:
            raise fc.StepFailed("configs/gate.json: the gate phrase is not in the gate text")
        AC.check_arms(ARMS, AA_PAIRS, GATED_ARMS)
        AC.shot_arms(ARMS, CFG["shot_arms"])
        seeds = _seed_check()
        empty = [k for k, v in PINS.items() if not str(v).strip()]
        if empty:
            raise Incomplete(f"INCOMPLETE: the run is not set up: {len(empty)} pin(s) empty, for example " + "; ".join(empty[:3]))
        for rel, want in PINS.items():
            if not _p(rel).is_file():
                raise fc.StepFailed(f"pinned input is missing: {rel}")
            if fc.sha256_file(_p(rel)) != want:
                raise fc.StepFailed(f"pinned input changed: {rel}")
        if not str(CFG["tool_sha256"]).strip():
            raise Incomplete("INCOMPLETE: the tool's sha256 pin is empty (configs/timed.json, a TODO for the main session)")
        if not TOOL.is_file():
            raise Incomplete(f"INCOMPLETE: the tool is not built: {CFG['tool']} (cpp/build_tool.bat)")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed("the tool's sha256 differs from its pin")
        if not SUMMARY204.is_file():
            raise Incomplete(f"INCOMPLETE: idea 204's summary is missing: {CFG['summary_204']}")
        unpinned: List[str] = []
        for m in ctx.p["meshes"]:
            if not (REPO / CFG["mesh_files"][m]).is_file():
                raise Incomplete(f"INCOMPLETE: the mesh file is missing: {CFG['mesh_files'][m]} (idea 183's scripts re-create it)")
            needed = [_ref_views(m, "train"), _ref_views(m, "held")]
            needed += [Path(f"{_ref_labels(m)}_{part}") for part in ("pixels.bin", "flags.bin", "units.bin", "meta.json")]
            for seed in ctx.p["seeds"]:
                needed += [_atlas(m, int(seed)), _equal(m, int(seed)), _sine_npz(m, int(seed), "204"),
                           REF204 / f"02_train/{m}/seed{int(seed)}/meta.json"]
                wide = _wide_mask(m, int(seed))
                if wide is not None:
                    needed.append(wide)
            for path in needed:
                if not path.is_file():
                    raise Incomplete(f"INCOMPLETE: an input is missing: {_rel(path)}")
                if _rel(path) not in PINS:
                    unpinned.append(_rel(path))
        if _rel(SUMMARY204) not in PINS:
            unpinned.append(_rel(SUMMARY204))
        if unpinned:
            raise fc.StepFailed(f"{len(unpinned)} input(s) are read but not pinned, for example {unpinned[:3]}")
        small_pins = 0
        if NETWORK_SET == "small":
            small_pins = _check_small_inputs(ctx)
        quick_rec = None if _quick(ctx) else _quick_record(ctx)
        return {"source": {"pins_checked": len(PINS) + small_pins, "meshes": list(ctx.p["meshes"]), "seeds": list(ctx.p["seeds"]),
                           "tool": CFG["tool"], "tool_sha256": CFG["tool_sha256"], "no_training": NETWORK_SET != "small",
                           "network_set": NETWORK_SET,
                           "arms": [a["name"] for a in ARMS], "seed_check": seeds, "quick_record": quick_rec}}
    return Stage("source", guarded(fn, "source"),
                 "the pins (sha256) of winner 183's record and idea 204's networks; the tool's pin; the arm list; the seed check")


# -- views ------------------------------------------------------------------------------------------------------------

def _view_counts(ctx: Context) -> Dict[str, int]:
    src = CFG["quick"] if _quick(ctx) else CFG["views"]
    return {k: int(src[f"{k}_views"]) for k in VIEW_KINDS}


def views_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        sizes = _view_counts(ctx)
        v = CFG["views"]
        out: Dict[str, Any] = {}
        for m in ctx.p["meshes"]:
            info = _tool_json(_run_tool("info", ["--mesh", str(REPO / CFG["mesh_files"][m]), "--cluster",
                                                 str(int(CFG["tool_args"]["cluster"]))], ctx.stage_dir / "logs" / f"info_{m}.log"))
            rig = np.asarray(info["rig"], np.float64)       # the field's frame: the mesh bounds, as winner 183's runs
            unit = float(info["unit"])
            tol = 1.0e-5 * max(1.0, unit)
            for seed in ctx.p["seeds"]:
                model = FC.read_field(_atlas(m, int(seed)))
                if model.kind != FC.KIND_ATLAS or int(model.units) != int(info["units"]):
                    raise fc.StepFailed(f"{m} seed {seed}: the atlas is not an atlas of this mesh's {info['units']} cells")
                if np.abs(np.asarray(model.centre) - rig).max() > tol or abs(float(model.radius) - unit) > tol:
                    raise fc.StepFailed(f"{m} seed {seed}: the atlas's frame is not the tool's frame of this mesh")
            old = np.concatenate([FC.read_views_csv(_ref_views(m, "train")), FC.read_views_csv(_ref_views(m, "held"))], axis=0)
            old_rel = old - rig[None, :]
            k = list(CFG["meshes"]).index(m)
            shells = [float(s) * unit for s in v["shells_units"]]      # as idea 179's tool stage: distances, unit 1
            out[m] = {"rig": rig.tolist(), "unit": unit, "triangles": int(info["triangles"]), "units": int(info["units"]),
                      "renderer": str(info.get("renderer", "")), "sets": {}}
            new_rel: List[np.ndarray] = []
            for kind in VIEW_KINDS:
                seed = MC.view_seed(kind, k)
                eyes = FC.split_shell_views(sizes[kind], shells, rig, 1.0, seed)
                if not MC.fresh_view_ok(eyes.shape[0], sizes[kind]):
                    raise fc.StepFailed(f"{m} {kind}: {eyes.shape[0]} views made, {sizes[kind]} planned")
                path = FC.write_views_csv(ctx.stage_dir / "views" / f"{m}_{kind}.csv", eyes, rig, float(v["fovy"]))
                eyes = FC.read_views_csv(path)                          # the eyes the tool reads (9 digits)
                rel = eyes - rig[None, :]
                others = np.concatenate([old_rel] + new_rel, axis=0)
                hits = MC.collisions(rel, others, float(v["collision_deg"]), float(v["collision_log_distance"]))
                if not MC.within_collision_limit(hits):
                    raise fc.StepFailed(f"{m} {kind}: {len(hits)} new view(s) lie on a view of winner 183 or of another new "
                                        f"set (first pairs {hits[:3]}); the seeds must change before any label is read")
                near = MC.nearest_angle_deg(rel, others, float(v["collision_log_distance"]))
                new_rel.append(rel)
                out[m]["sets"][kind] = {"csv": _rel(path), "views": int(eyes.shape[0]), "collisions": 0, "seed": seed,
                                        "nearest_other_view_deg": near}
        return {"views": out}
    return Stage("views", guarded(fn, "views"),
                 "the match, quality and timed view sets per statue (new seeds); no view collides with winner 183's views")


# -- labels -----------------------------------------------------------------------------------------------------------

def labels_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for m in ctx.p["meshes"]:
            out[m] = {}
            for kind, rec in ctx.out["views"][m]["sets"].items():
                prefix = ctx.stage_dir / "labels" / m / kind
                prefix.parent.mkdir(parents=True, exist_ok=True)
                j = _tool_json(_run_tool("labels", [*_tool_mesh_args(m), "--poses", str(_p(rec["csv"])), "--out", str(prefix)],
                                         ctx.stage_dir / "logs" / f"labels_{m}_{kind}.log"))
                if int(j["views"]) != int(rec["views"]):
                    raise fc.StepFailed(f"{m} {kind}: the labels have {j['views']} views, planned {rec['views']}")
                if int(j["units"]) != int(ctx.out["views"][m]["units"]):
                    raise fc.StepFailed(f"{m} {kind}: the labels have {j['units']} cells, the mesh {ctx.out['views'][m]['units']}")
                if RENDERER not in str(j.get("renderer", "")) and not _quick(ctx):
                    raise Incomplete(f"INCOMPLETE: the renderer is not the {RENDERER}: {j.get('renderer')}")
                out[m][kind] = {"prefix": _rel(prefix), "units": int(j["units"]), "renderer": str(j.get("renderer", ""))}
        return {"labels": out}
    return Stage("labels", guarded(fn, "labels"),
                 "the tool's exact labels of the match, quality and timed view sets (tool --mode labels)")


# -- train_small (the small network set only) -------------------------------------------------------------------------

def _load_204_flow() -> Any:
    """Idea 204's run_flow.py, loaded by path under a name of its own (as idea 183 loads idea 179's flow). Its
    _train_mesh is the training this stage runs: the same data, split, labels, objective, schedule and selection rule
    as idea 204's networks. Nothing of idea 204 is copied or edited."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("x204_run_flow", _p(SMALL["flow_204"]))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["x204_run_flow"] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _train_inputs(mesh: str, seeds: Sequence[int]) -> Dict[str, str]:
    """sha256 of every input of one statue's training: the pinned data (views, labels, atlas files) and the code files."""
    out: Dict[str, str] = {}
    for path in [_ref_views(mesh, "train")] + [_atlas(mesh, int(s)) for s in seeds]:
        out[_rel(path)] = PINS[_rel(path)]
    for path in _train_label_files(mesh):
        out[_rel(path)] = PINS_SMALL[_rel(path)]
    for rel in SMALL["code_files"]:
        out[rel] = fc.sha256_file(_p(rel))
    return out


def _small_files(mesh: str, seeds: Sequence[int]) -> Dict[str, Optional[str]]:
    """The network files of one statue with their sha256 now (None when a file is missing)."""
    out: Dict[str, Optional[str]] = {}
    for s in seeds:
        for name in ("sine.npz", "meta.json"):
            path = _net_dir(mesh, int(s), "small") / name
            out[_rel(path)] = fc.sha256_file(path) if path.is_file() else None
    return out


def _fit_small_mesh(F204: Any, ctx: Context, mesh: str, seeds: Sequence[int], dev: Dict[str, Any], limit_s: float) -> Dict[str, Any]:
    """One statue through idea 204's _train_mesh, restricted to the small size. Idea 204's log line (every 10 epochs
    and after every training) goes through a hook that also ends the training when the statue passes its time limit or
    the stage is stopped: the progress check and the timeout of this stage."""
    import types

    t0 = time.time()

    def hook(msg: str) -> None:
        _log(msg)
        if STOP.is_set():
            raise fc.StepFailed(f"the stage passed its time limit while training {mesh}")
        if time.time() - t0 > limit_s:
            raise fc.StepFailed(f"timeout: the training of {mesh} passed {limit_s:.0f} s, {SMALL['timeout_factor']} times "
                                "its estimate")

    fake = types.SimpleNamespace(
        p={"seeds": [int(s) for s in seeds], "sizes": {SMALL["size"]: [int(h) for h in SMALL["hidden"]]},
           "w0": [float(w) for w in SMALL["w0"]], "max_epochs": int(SMALL["max_epochs"]), "patience": int(SMALL["patience"])},
        stage_dir=SMALL_ROOT, mode=ctx.mode)
    keep = F204._log
    F204._log = hook                      # this process's copy of the module only; idea 204's file is untouched
    try:
        return F204._train_mesh(fake, mesh, dev)
    finally:
        F204._log = keep


def train_small_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        dev = _device()                   # CUDA or INCOMPLETE: never a CPU training
        F204 = _load_204_flow()
        diff = SM.settings_differ(SMALL, F204.CFG)
        if diff:
            raise fc.StepFailed("the small network's settings are not idea 204's, and the stage trains through idea 204's "
                                "function: " + "; ".join(diff))
        if (REPO / F204.REF).resolve() != REF183.resolve():
            raise fc.StepFailed("idea 204's flow reads another record of winner 183 than this flow")
        seeds = [int(s) for s in SMALL["seeds"]]         # all three, also in a quick run: the full run finds them done
        settings = SM.mesh_settings(SMALL)
        plan = SM.plan_seconds({m: float(ctx.out["views"][m]["units"]) for m in ctx.p["meshes"]}, SMALL)
        _log(f"[train_small] estimate: {plan['total_seconds'] / 60.0:.0f} minutes for {len(ctx.p['meshes'])} statue(s), "
             f"{plan['runs_per_mesh']} trainings each (a statue with a valid done record is skipped)")
        models: Dict[str, Any] = {}
        selection: Dict[str, Any] = {}
        resumed: List[str] = []
        not_flat: List[str] = []
        fit_seconds = 0.0
        for m in ctx.p["meshes"]:
            inputs = _train_inputs(m, seeds)
            key = SM.run_key(settings, inputs)
            done_path = SMALL_ROOT / m / "done.json"
            record = json.loads(done_path.read_text(encoding="utf-8")) if done_path.is_file() else None
            if SM.done_ok(record, key, _small_files(m, seeds)):
                resumed.append(m)
                _log(f"[train_small] {m}: done before with the same inputs and settings, not trained again")
            else:
                if done_path.is_file():
                    done_path.unlink()
                limit_s = float(SMALL["timeout_factor"]) * float(plan["per_mesh_seconds"][m])
                _log(f"[train_small] {m}: start; estimate {plan['per_mesh_seconds'][m] / 60.0:.1f} minutes, limit "
                     f"{limit_s / 60.0:.1f} minutes")
                rec = _fit_small_mesh(F204, ctx, m, seeds, dev, limit_s)
                files = _small_files(m, seeds)
                if any(v is None for v in files.values()):
                    raise fc.StepFailed(f"{m}: the training wrote no network file for a seed")
                record = {"key": key, "mesh": m, "settings": settings, "inputs": inputs, "files": files,
                          "models": rec["models"], "selection": rec["selection"], "fit_seconds": float(rec["fit_seconds"])}
                _json_dump(done_path, record)
                fit_seconds += float(rec["fit_seconds"])
                _log(f"[train_small] {m}: done, {rec['fit_seconds']:.1f} s; chosen {rec['selection'].get('winner')}")
            selection[m] = record["selection"]
            for s in seeds:
                info = record["models"][str(s)]
                npz = _sine_npz(m, s, "small")
                hist = json.loads((_net_dir(m, s, "small") / "meta.json").read_text(encoding="utf-8"))["history"]
                # idea 204's measured guard: the validation loss may fall by at most the limit over the last epochs
                ok, end_fall = CC.flat_at_end([h["val"] for h in hist], int(SMALL["patience"]), float(SMALL["convergence_limit"]))
                _log(f"[train_small] {m} seed {s}: validation loss fell {100.0 * end_fall:.3f} % over the last "
                     f"{SMALL['patience']} epochs (limit {100.0 * float(SMALL['convergence_limit']):.1f} %), best epoch "
                     f"{info['best_epoch']} of {info['max_epochs']}")
                if not ok:
                    not_flat.append(f"{m} seed {s} ({100.0 * end_fall:.3f} %)")
                models[_key(m, s)] = {"path": _rel(npz), "sha256": record["files"][_rel(npz)], "size": info["size"],
                                      "hidden": info["hidden"], "w0": info["w0"], "lr": info["lr"], "params": info["params"],
                                      "best_val_loss": info["best_val_loss"], "best_epoch": info["best_epoch"],
                                      "epochs_run": info["epochs_run"], "stopped_by": info["stopped_by"],
                                      "flat_at_end": bool(ok), "end_fall": float(end_fall)}
        if not_flat:
            raise Incomplete("INCOMPLETE: not converged: the validation loss was still falling at the end for "
                             + "; ".join(not_flat) + f" (limit {100.0 * float(SMALL['convergence_limit']):.1f} % over the last "
                             f"{SMALL['patience']} epochs). Raise max_epochs; no network of this set is timed.")
        return {"train_small": {"models": models, "selection": selection, "fit_seconds": fit_seconds, "resumed": resumed,
                                "estimate": plan, "device": dev.get("device"), "networks_root": SMALL["networks_root"]}}
    return Stage(SM.TRAIN_STAGE, guarded(fn, SM.TRAIN_STAGE),
                 "the small network set only: 2 x 32 networks through idea 204's training function, CUDA, per-statue done record")


def _small_checked(ctx: Context, mesh: str, seed: int) -> None:
    """With the small set: the network file a stage is about to read is the one stage train_small recorded."""
    if NETWORK_SET != "small":
        return
    rec = ctx.out["train_small"]["models"][_key(mesh, seed)]
    if fc.sha256_file(_p(rec["path"])) != rec["sha256"]:
        raise fc.StepFailed(f"{_key(mesh, seed)}: the small network file changed since stage train_small wrote it")


# -- the reading of the labels and of the models ----------------------------------------------------------------------

def _labels_of(ctx: Context, m: str, kind: str) -> FC.Labels:
    eyes = FC.read_views_csv(_p(ctx.out["views"][m]["sets"][kind]["csv"]))
    return FC.read_labels(_p(ctx.out["labels"][m][kind]["prefix"]), eyes)


def _check_units(model: Any, lab: FC.Labels, what: str) -> None:
    if int(model.units_crc) != int(FC.units_hash(lab.points)):
        raise fc.StepFailed(f"{what}: the cells of the labels are not the cells the atlas was made for")


def _atlas_f(model: Any, lab: FC.Labels) -> Tuple[np.ndarray, np.ndarray]:
    """The atlas arm's f (V, U) on the labels' views, and the cell centres in the atlas's frame (idea 204's reading)."""
    xn = FC.normalized_points(lab.points, model.centre, model.radius)
    cos_a, sin_a = FC.unit_table(xn, model.rff)
    om, rh = FC.view_terms(lab.eyes, model.centre, model.radius)
    f = FC.scores(xn, cos_a, sin_a, model.weights_for(lab.eyes), om, FC.phase(model.rff, om, rh))
    return f, xn


def _sine_f(layers: Any, planar: Any, w0: float, xn: np.ndarray, lab: FC.Labels, model: Any, dev: Dict[str, Any]) -> np.ndarray:
    om, rh = FC.view_terms(lab.eyes, model.centre, model.radius)
    return SC.score_cuda(layers, planar, xn, om, rh, w0, dev).astype(np.float64)


def _arm_numbers(f: np.ndarray, tau: float, lab: FC.Labels) -> Dict[str, List[float]]:
    """Per view of one arm at its threshold: idea 204's view_numbers (skipped triangles, wrong pixels, cells, facing)."""
    tri = lab.units["tri_count"].astype(np.float64)
    vis = lab.pixels > 0
    facing = (lab.flags & 1) != 0
    out: Dict[str, List[float]] = {}
    for v in range(lab.pixels.shape[0]):
        num = CC.view_numbers(f[v] >= float(tau), lab.pixels[v].astype(np.float64), tri, vis[v], facing[v])
        for k, x in num.items():
            out.setdefault(k, []).append(float(x))
    return out


def _fold(nums: Dict[str, List[float]]) -> Dict[str, Any]:
    return {"wrong_px": MC.share_stats(nums["wrong_px"]), "skipped_median": float(np.median(nums["skipped_tri_share"])),
            "facing_skipped_median": float(np.median(nums["facing_skipped_share"])),
            "cells_wrongly_hidden_median": float(np.median(nums["cells_wrongly_hidden"])),
            "cells_wrongly_kept_median": float(np.median(nums["cells_wrongly_kept"])), "views": len(nums["wrong_px"])}


# -- reproduce --------------------------------------------------------------------------------------------------------

def reproduce_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        dev = _device()
        rp = CFG["reproduction"]
        tol, tol_pp = float(rp["tolerance"]), float(rp["gain_tolerance_pp"])
        ref_keys = rp["sine_reference"]
        summary = json.loads(SUMMARY204.read_text(encoding="utf-8"))
        rows: Dict[str, Any] = {}
        for m, seed in _per_seed_ids(ctx):
            key = _key(m, seed)
            held = FC.read_labels(_ref_labels(m), FC.read_views_csv(_ref_views(m, "held")))
            model = FC.read_field(_atlas(m, seed))
            _check_units(model, held, key)
            f_atlas, xn = _atlas_f(model, held)
            a = _fold(_arm_numbers(f_atlas, float(model.tau), held))
            eq = json.loads(_equal(m, seed).read_text(encoding="utf-8"))
            ref_tri = float(_walk(eq, ("field_held", "tri_share", "median")))
            ref_px = float(_walk(eq, ("field_held", "hidden_px", "median")))
            if abs(a["skipped_median"] - ref_tri) > tol or abs(a["wrong_px"]["median"] - ref_px) > tol:
                raise fc.StepFailed(f"{key}: the atlas arm does not reproduce winner 183's record (skipped "
                                    f"{a['skipped_median']:.6f} vs {ref_tri:.6f}; wrong px {a['wrong_px']['median']:.6f} vs "
                                    f"{ref_px:.6f}; tolerance {tol})")
            if NETWORK_SET == "small":
                # No table A exists for the small networks (idea 204 kept only its chosen 2 x 64 size), so there is
                # nothing to reproduce for them. The atlas half above still ran; the tool's model-file check and the
                # parity check of the export stage apply to the small networks as to any other.
                rows[key] = {"atlas_skipped": a["skipped_median"], "atlas_skipped_ref": ref_tri,
                             "atlas_wrong": a["wrong_px"]["median"], "atlas_wrong_ref": ref_px, "reproduced": True,
                             "table_a": "skipped: the small networks were trained in this folder and have no table A in "
                                        "idea 204's record"}
                continue
            # idea 204's table A: its recorded threshold (matched on its validation views), read again on 183's held views
            try:
                rec = _walk(summary, ("scores", m, seed))
                want = {k: float(_walk(rec, path)) for k, path in ref_keys.items() if not k.startswith("_")}
            except KeyError as exc:
                raise Incomplete(f"INCOMPLETE: idea 204's summary lacks the key {exc} for {key}") from exc
            meta = _sine_meta(m, seed, "204")
            if abs(float(rec.get("w0", meta["w0"])) - float(meta["w0"])) > 0.0:
                raise fc.StepFailed(f"{key}: w0 of the network's meta.json is not the w0 of idea 204's summary")
            if int(want["views"]) != int(held.pixels.shape[0]):
                raise fc.StepFailed(f"{key}: idea 204 read {int(want['views'])} held views, the record has {held.pixels.shape[0]}")
            layers, planar = ES.read_npz(_sine_npz(m, seed, "204"))
            s = _fold(_arm_numbers(_sine_f(layers, planar, float(meta["w0"]), xn, held, model, dev), want["tau"], held))
            got = {"sine_skipped_median": s["skipped_median"], "sine_wrong_px_median": s["wrong_px"]["median"],
                   "sine_wrong_px_p95": s["wrong_px"]["p95"], "atlas_skipped_median": a["skipped_median"]}
            got_pp = 100.0 * (s["skipped_median"] - a["skipped_median"])
            bad = [k for k, x in got.items() if abs(x - want[k]) > tol]
            if abs(got_pp - want["gain_pp"]) > tol_pp:
                bad.append("gain_pp")
            if bad:
                raise fc.StepFailed(f"{key}: idea 204's network does not reproduce its table A ({', '.join(bad)}: got "
                                    f"{ {k: round(got.get(k, got_pp), 6) for k in bad} }, recorded "
                                    f"{ {k: round(want[k], 6) for k in bad} }). The plan: stop; a retraining is the owner's call.")
            rows[key] = {"atlas_skipped": a["skipped_median"], "atlas_skipped_ref": ref_tri,
                         "atlas_wrong": a["wrong_px"]["median"], "atlas_wrong_ref": ref_px, "sine": got,
                         "sine_ref": {k: want[k] for k in got}, "sine_tau_204": want["tau"], "gain_pp": got_pp,
                         "gain_pp_ref": want["gain_pp"], "gain_held_matched_pp_204": want["gain_held_matched_pp"],
                         "reproduced": True}
        return {"reproduce": rows}
    return Stage("reproduce", guarded(fn, "reproduce"),
                 "winner 183's atlas arm reproduces its equal-quality record; idea 204's networks reproduce its table A")


# -- match ------------------------------------------------------------------------------------------------------------

def match_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        dev = _device()
        out: Dict[str, Any] = {}
        for m, seed in _per_seed_ids(ctx):
            key = _key(m, seed)
            model = FC.read_field(_atlas(m, seed))
            lab = _labels_of(ctx, m, "match")           # the match views only: no other set is opened in this stage
            _check_units(model, lab, key)
            f_atlas, xn = _atlas_f(model, lab)
            px = lab.pixels.astype(np.float64)
            atlas_wrong = MC.wrong_px_per_view(f_atlas, px, float(model.tau))
            _small_checked(ctx, m, seed)
            layers, planar, w0 = _net(m, seed)
            f_sine = _sine_f(layers, planar, w0, xn, lab, model, dev)
            mt = MC.match_threshold(f_sine, px, atlas_wrong, int(CFG["match"]["candidates"]))
            rec = {"mesh": m, "seed": seed, "atlas_tau": float(model.tau), "sine_tau": mt["tau"], "rule": CFG["match"]["rule"],
                   "match": mt, "atlas_match_stats": MC.share_stats(atlas_wrong), "views": int(lab.pixels.shape[0]),
                   "view_seed": int(ctx.out["views"][m]["sets"]["match"]["seed"]), "network_set": NETWORK_SET}
            if NETWORK_SET == "small":
                # For the summary only: idea 204's 2 x 64 network, its threshold set by the same rule on the same views,
                # so the fresh stage can say how many triangles the small network skips against it. Never gated.
                big_layers, big_planar, big_w0 = _net(m, seed, "204")
                big = MC.match_threshold(_sine_f(big_layers, big_planar, big_w0, xn, lab, model, dev), px, atlas_wrong,
                                         int(CFG["match"]["candidates"]))
                rec["reference_2x64"] = {"sine_tau": big["tau"], "match": big}
            path = _json_dump(ctx.stage_dir / f"{key}_match.json", rec)
            out[key] = {**rec, "file": _rel(path), "file_sha256": fc.sha256_file(path)}
            if mt["hides_nothing"]:
                _log(f"[match] {key}: only the threshold that hides nothing meets the rule (reported; the gate's "
                     "skipped-triangle criterion will then fail for this statue)")
        return {"match": out}
    return Stage("match", guarded(fn, "match"),
                 "the sine threshold on the match views only: the largest with the median and the 95th percentile at most the atlas's")


# -- fresh ------------------------------------------------------------------------------------------------------------

def _read_once(ctx: Context, shas: Dict[str, str]) -> None:
    """A full run reads the quality and timed views once per threshold. The stage records the sha256 of each match
    file before it opens a label; a later read with another threshold is refused."""
    marker = ctx.stage_dir / "read_once.json"
    if marker.is_file():
        before = json.loads(marker.read_text(encoding="utf-8"))
        changed = sorted(k for k, sha in shas.items() if k in before and before[k] != sha)
        if changed:
            raise fc.StepFailed("the fresh views were already read with another threshold for " + ", ".join(changed[:3])
                                + ". A second read is not allowed: the fresh views would no longer be fresh. Only the "
                                  "owner can lift this (new view seeds, or the folder of this stage removed on the record).")
        shas = {**before, **shas}
    _json_dump(marker, shas)


def fresh_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        dev = _device()
        taus: Dict[str, float] = {}
        shas: Dict[str, str] = {}
        for m, seed in _per_seed_ids(ctx):                      # the thresholds come from the files on disk
            key = _key(m, seed)
            path = _p(ctx.out["match"][key]["file"])
            if not path.is_file() or fc.sha256_file(path) != ctx.out["match"][key]["file_sha256"]:
                raise fc.StepFailed(f"{key}: the match file is missing or changed since the match stage wrote it")
            taus[key] = float(json.loads(path.read_text(encoding="utf-8"))["sine_tau"])
            shas[key] = ctx.out["match"][key]["file_sha256"]
        if not _quick(ctx):
            _read_once(ctx, shas)
        mc = CFG["match"]
        out: Dict[str, Any] = {}
        for m, seed in _per_seed_ids(ctx):
            key = _key(m, seed)
            model = FC.read_field(_atlas(m, seed))
            _small_checked(ctx, m, seed)
            layers, planar, w0 = _net(m, seed)
            big_ref = ctx.out["match"][key].get("reference_2x64") if NETWORK_SET == "small" else None
            big_net = _net(m, seed, "204") if big_ref else None
            per: Dict[str, Any] = {}
            pooled: Dict[str, Dict[str, List[float]]] = {"atlas": {}, "sine": {}, "net_2x64": {}}
            for kind in ("quality", "timed"):
                lab = _labels_of(ctx, m, kind)
                _check_units(model, lab, key)
                f_atlas, xn = _atlas_f(model, lab)
                arms = {"atlas": _arm_numbers(f_atlas, float(model.tau), lab),
                        "sine": _arm_numbers(_sine_f(layers, planar, w0, xn, lab, model, dev), taus[key], lab)}
                if big_net is not None:
                    # the small set's summary: idea 204's 2 x 64 network at its own matched threshold (reported only)
                    arms["net_2x64"] = _arm_numbers(_sine_f(big_net[0], big_net[1], big_net[2], xn, lab, model, dev),
                                                    float(big_ref["sine_tau"]), lab)
                for arm, nums in arms.items():
                    for k, vals in nums.items():
                        pooled[arm].setdefault(k, []).extend(vals)
                a, s = _fold(arms["atlas"]), _fold(arms["sine"])
                per[kind] = {"atlas": a, "sine": s, "holds": MC.holds_on_fresh(s["wrong_px"], a["wrong_px"],
                                                                                 mc["holds_median_tol_pts"], mc["holds_p95_tol_pts"]),
                             "extra_skip_pp": 100.0 * (s["skipped_median"] - a["skipped_median"])}
                if big_net is not None:
                    b = _fold(arms["net_2x64"])
                    per[kind]["net_2x64"] = b
                    per[kind]["skip_compare"] = SM.skip_compare(a["skipped_median"], b["skipped_median"], s["skipped_median"])
            a, s = _fold(pooled["atlas"]), _fold(pooled["sine"])
            per["fresh"] = {"atlas": a, "sine": s, "holds": MC.holds_on_fresh(s["wrong_px"], a["wrong_px"],
                                                                                mc["holds_median_tol_pts"], mc["holds_p95_tol_pts"]),
                            "extra_skip_pp": 100.0 * (s["skipped_median"] - a["skipped_median"]),
                            "sine_tau": taus[key], "atlas_tau": float(model.tau), "network_set": NETWORK_SET}
            if big_net is not None:
                b = _fold(pooled["net_2x64"])
                per["fresh"]["net_2x64"] = b
                per["fresh"]["skip_compare"] = SM.skip_compare(a["skipped_median"], b["skipped_median"], s["skipped_median"])
            out[key] = per
            _json_dump(ctx.stage_dir / f"{key}_fresh.json", per)
        return {"fresh": out}
    return Stage("fresh", guarded(fn, "fresh"),
                 "the quality and timed views read once after the threshold is on disk: wrong pixels, skipped shares, the check")


# -- export, the exact masks and the parity of the tool's sine arm ----------------------------------------------------

def _inputs64(xn: np.ndarray, om: np.ndarray, rh: np.ndarray) -> np.ndarray:
    """Idea 204's network inputs (sine_core.build_inputs) kept in float64 for the export's reference."""
    X = np.empty((om.shape[0], xn.shape[0], SC.N_IN), np.float64)
    X[:, :, 0:3] = xn[None, :, :]
    X[:, :, 3:6] = om[:, None, :]
    X[:, :, 6] = (rh - SC.RHO_CENTRE)[:, None]
    return X


def export_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        pc = CFG["parity"]
        n_par = int(CFG["quick"]["parity_views"]) if _quick(ctx) else int(pc["views"])
        tol, share = float(pc["max_abs_score"]), float(pc["max_differing_cells_share"])
        models: Dict[str, Any] = {}
        masks: Dict[str, Any] = {}
        predictions: List[Dict[str, Any]] = []
        for m in ctx.p["meshes"]:
            timed = _labels_of(ctx, m, "timed")
            match = _labels_of(ctx, m, "match")
            n_views = int(match.pixels.shape[0])
            pick = sorted(set(np.linspace(0, n_views - 1, min(n_par, n_views)).round().astype(int).tolist()))
            rows = ctx.stage_dir / "parity" / f"{m}_rows.txt"
            rows.parent.mkdir(parents=True, exist_ok=True)
            rows.write_text("".join(f"{int(i)}\n" for i in pick), encoding="utf-8")
            first = FC.read_field(_atlas(m, int(ctx.p["seeds"][0])))
            _check_units(first, timed, m)
            # The exact arm: a stored mask whose rows are the timed views themselves (drawn = the cell has a pixel there).
            exact = FC.write_mask(ctx.stage_dir / "masks" / f"{m}_exact.x218m.bin", timed.eyes.astype(np.float32),
                                  timed.visible(), first.centre, first.radius, float(first.rho_weight))
            masks[m] = {"exact": _rel(exact), "rows": int(timed.pixels.shape[0]), "bytes": int(exact.stat().st_size)}
            for seed in ctx.p["seeds"]:
                seed = int(seed)
                key = _key(m, seed)
                model = FC.read_field(_atlas(m, seed))
                _check_units(model, match, key)
                _small_checked(ctx, m, seed)
                layers, planar, w0 = _net(m, seed)
                tau = float(ctx.out["match"][key]["sine_tau"])
                # The trained distance range and the frame are the atlas's own (the same anchors trained both).
                path = ES.write_model(ctx.stage_dir / "models" / f"{key}.sine.x218", layers, planar, w0, tau,
                                      float(model.rho_min), float(model.rho_max), [float(c) for c in model.centre],
                                      float(model.radius), int(model.units), int(model.units_crc))
                mdl = ES.unpack_model(path.read_bytes())
                xn = FC.normalized_points(match.points, mdl["centre"], mdl["radius"])
                om, rh = FC.view_terms(match.eyes[pick], mdl["centre"], mdl["radius"])
                ref = ES.forward(mdl, xn, om, rh)
                # (1) the file against idea 204's own forward pass (numpy, float64): the export keeps the network
                f204 = SC.field_f(SC.forward_np(layers, _inputs64(xn, om, rh), w0, np.float64), SC.planar_eta(xn, om),
                                  planar[0], planar[1])
                file_diff = float(np.max(np.abs(ref - f204)))
                if not file_diff <= 1.0e-6:
                    raise fc.StepFailed(f"{key}: the exported model differs from idea 204's network by {file_diff}")
                # (2) the tool's GPU scores (FP32, sine_score.comp) against the numpy forward pass of the file
                prefix = ctx.stage_dir / "parity" / key
                j = _tool_json(_run_tool("sine_scores", [*_tool_mesh_args(m), "--poses",
                                                         str(_p(ctx.out["views"][m]["sets"]["match"]["csv"])),
                                                         "--rows", str(rows), "--model", str(path), "--out", str(prefix)],
                                         ctx.stage_dir / "logs" / f"sine_scores_{key}.log"))
                if not j.get("ok") or int(j.get("fallback_views", 1)) != 0 or int(j.get("views", 0)) != len(pick):
                    raise fc.StepFailed(f"{key}: the tool's own check of the sine arm did not hold: {json.dumps(j)}")
                got, drawn = ES.read_scores(prefix, len(pick), int(xn.shape[0]))
                par = ES.parity(ref, got, float(mdl["tau"]), tol, drawn)     # the file's threshold (float32), as the tool reads it
                if not ES.parity_ok(par, tol, share):
                    raise fc.StepFailed(f"{key}: setup fault: the tool's sine scores differ from the numpy forward pass of the "
                                        f"exported model (largest difference {par['max_abs']:.3g}, limit {tol}; cells with "
                                        f"another answer {100.0 * par['differing_share']:.4f} %, limit {100.0 * share:.2f} %). "
                                        "Nothing is timed.")
                if int(j.get("hidden", mdl["hidden"])) != int(mdl["hidden"]):
                    raise fc.StepFailed(f"{key}: the tool read a network of width {j.get('hidden')}, the file holds {mdl['hidden']}")
                predictions.append({"model": _rel(path), "model_sha256": fc.sha256_file(path), "network_set": NETWORK_SET,
                                    "source_network": _rel(_sine_npz(m, seed)),
                                    "source_network_sha256": fc.sha256_file(_sine_npz(m, seed))})
                models[key] = {"model": _rel(path), "bytes": int(path.stat().st_size), "tau": tau, "w0": w0,
                               "hidden": int(mdl["hidden"]), "network_set": NETWORK_SET,
                               "rho_min": float(model.rho_min), "rho_max": float(model.rho_max),
                               "file_against_204_max_abs": file_diff, "parity": par, "parity_views": pick,
                               "tool_gpu_against_cpu_max_abs": float(j["max_abs_err_gpu_vs_cpu"]),
                               "atlas_bytes": int(_atlas(m, seed).stat().st_size)}
        # prediction_provenance: the model files whose scores the frame uses (the shared pipeline records them with the
        # verdict; the integrity check asks a model-scored gate for them)
        return {"export": {"models": models, "masks": masks}, "prediction_provenance": predictions}
    return Stage("export", guarded(fn, "export"),
                 "the sine model files and the exact masks; the tool's sine scores against the numpy forward pass (setup fault on mismatch)")


# -- timing -----------------------------------------------------------------------------------------------------------

def _read_samples(path: Path) -> Dict[str, Any]:
    """The meta lines, the arm lines and the timed rows of one samples CSV (idea 179's _read_samples)."""
    meta: Dict[str, str] = {}
    arms: Dict[str, Dict[str, str]] = {}
    body: List[str] = []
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


def _read_stats(path: Path, triangles: int) -> Dict[str, Dict[str, Any]]:
    """Per arm from the untimed stats pass: sums over the views, the skipped share per view and over all sampled
    frames, the rescorings per frame, the fallback frames and the wrong pixels (reported)."""
    out: Dict[str, Dict[str, Any]] = {}
    for r in csv.DictReader(path.read_text(encoding="utf-8").splitlines()):
        a = out.setdefault(r["arm"], {"frames": 0.0, "rescorings": 0.0, "fallback_frames": 0.0, "sampled_frames": 0.0,
                                      "triangles_drawn": 0.0, "covered_px": 0.0, "wrong_px": 0.0, "skip_per_view": {}})
        for k in ("frames", "rescorings", "fallback_frames", "sampled_frames", "triangles_drawn", "covered_px", "wrong_px"):
            a[k] += float(r[k])
        sampled = max(float(r["sampled_frames"]), 1.0)
        a["skip_per_view"][str(r["view"])] = GM.skipped_share(float(r["triangles_drawn"]) / sampled, float(triangles))
    for a in out.values():
        a["skipped_share"] = GM.skipped_share(a["triangles_drawn"] / max(a["sampled_frames"], 1.0), float(triangles))
        a["skipped_median"] = float(np.median(list(a["skip_per_view"].values())))
        a["rescoring_rate"] = a["rescorings"] / max(a["frames"], 1.0)
        a["wrong_px_share"] = a["wrong_px"] / a["covered_px"] if a["covered_px"] > 0 else 0.0
        del a["skip_per_view"]
    return out


def _arm_files(ctx: Context, m: str, seed: int) -> Dict[str, Optional[str]]:
    wide = _wide_mask(m, seed)
    return {"atlas": str(_atlas(m, seed)), "sine": str(_p(ctx.out["export"]["models"][_key(m, seed)]["model"])),
            "exact_mask": str(_p(ctx.out["export"]["masks"][m]["exact"])), "wide_mask": str(wide) if wide else None}


def timing_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        guard = _require_turbo(ctx)
        tt = CFG["tool_args"]
        warm, reps = (int(CFG["quick"]["warmup"]), int(CFG["quick"]["repeats"])) if _quick(ctx) else (int(tt["warmup"]), int(tt["repeats"]))
        out: Dict[str, Any] = {}
        for m in ctx.p["meshes"]:
            n_views = int(ctx.out["views"][m]["sets"]["timed"]["views"])
            tris = int(ctx.out["views"][m]["triangles"])
            for si, seed in enumerate(ctx.p["seeds"]):
                seed = int(seed)
                key = _key(m, seed)
                specs = AC.arm_specs(ARMS, _arm_files(ctx, m, seed), si == 0)
                names = [n for n, _ in specs]
                prefix = ctx.stage_dir / "timing" / key
                prefix.parent.mkdir(parents=True, exist_ok=True)
                text = _run_tool("time", [*_tool_mesh_args(m), "--poses", str(_p(ctx.out["views"][m]["sets"]["timed"]["csv"])),
                                          *AC.spec_args(specs), *_time_args(warm, reps, MC.round_order_seed(si)),
                                          "--out", str(prefix)], ctx.stage_dir / "logs" / f"time_{key}.log")
                ms = _lines(text, "TIME_MS")
                if len(ms) != 1:
                    raise fc.StepFailed(f"{key}: expected one TIME_MS line, found {len(ms)}")
                run = _read_samples(Path(f"{prefix}_samples.csv"))
                stats = _read_stats(Path(f"{prefix}_stats.csv"), tris)
                if RENDERER not in run["meta"].get("renderer", "") and not _quick(ctx):
                    raise Incomplete(f"INCOMPLETE: {key}: rendered on {run['meta'].get('renderer', '?')}, not the {RENDERER}")
                if int(float(run["meta"].get("triangles", -1))) != tris:
                    raise fc.StepFailed(f"{key}: the timed mesh has {run['meta'].get('triangles')} triangles, the views stage read {tris}")
                short = GM.rounds_complete(run["rows"], names, n_views, reps)
                if short:
                    raise fc.StepFailed(f"{key}: the timed rows do not match the views and rounds for {', '.join(short)}")
                unusable = [n for n in names if run["arms"].get(n, {}).get("usable") != "1"]
                if unusable:
                    raise Incomplete(f"INCOMPLETE: {key}: a model was not usable and its arm drew the whole statue "
                                     f"({', '.join(unusable)}); see {_rel(Path(f'{prefix}_samples.csv'))}")
                fallen = [n for n in GATED_ARMS if stats.get(n, {}).get("fallback_frames", 0.0) > 0]
                if fallen:
                    raise Incomplete(f"INCOMPLETE: {key}: fallback frames in a gated arm ({', '.join(fallen)})")
                frames = GM.rows_to_frames(run["rows"])
                per_view = {part: GM.per_view_median(frames[part]) for part in frames}
                out[key] = {"arms": names, "per_view_frame_ns": per_view["frame"],
                            "parts": {n: GM.time_parts(per_view, n) for n in names},
                            "stats": {n: stats[n] for n in names if n in stats}, "triangles": tris,
                            "units": int(ctx.out["views"][m]["units"]), "views": n_views, "repeats": reps, "warmup": warm,
                            "rounds_ms": float(_kv(ms[0])["rounds"]), "order_seed": MC.round_order_seed(si),
                            "renderer": run["meta"].get("renderer", ""), "power": run["meta"].get("power", ""),
                            "score_pass": run["meta"].get("score_pass", ""),
                            "samples": _rel(Path(f"{prefix}_samples.csv")), "stats_file": _rel(Path(f"{prefix}_stats.csv"))}
        return {"timing": out, "power_plan": guard}
    return Stage("timing", guarded(fn, "timing"),
                 "the tool's frame times of the arms in configs/timed.json, shuffled rounds, GPU timer; the A/A twins are read in gate")


# -- profile (reported) -----------------------------------------------------------------------------------------------

def profile_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        _require_turbo(ctx)
        pf = CFG["profile"]
        views = int(CFG["quick"]["profile_views"]) if _quick(ctx) else int(pf["views"])
        repeats = int(CFG["quick"]["profile_repeats"]) if _quick(ctx) else int(pf["repeats"])
        out: Dict[str, Any] = {}
        for m in ctx.p["meshes"]:
            seed = int(ctx.p["seeds"][0])
            text = _run_tool("profile", [*_tool_mesh_args(m), "--poses", str(_p(ctx.out["views"][m]["sets"]["timed"]["csv"])),
                                         "--model", str(_atlas(m, seed)), "--max-views", str(views), "--frames", str(int(pf["frames"])),
                                         "--path-amp", str(pf["path_amp_deg"]), "--warmup", str(int(pf["warmup"])),
                                         "--repeats", str(repeats)], ctx.stage_dir / "logs" / f"profile_{m}.log")
            rows = GM.parse_profile(text.splitlines())
            if not rows:
                raise fc.StepFailed(f"{m}: the tool's profile printed no PROFILE line")
            meta = _lines(text, "PROFILE_META")
            out[m] = {"rows": rows, "meta": _kv(meta[0]) if meta else {}, "model": "atlas (the tool's profile takes no sine model)"}
        return {"profile": out}
    return Stage("profile", guarded(fn, "profile"), "the tool's cost by difference for the atlas (tool --mode profile, reported)")


# -- shots ------------------------------------------------------------------------------------------------------------

def shots_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        # Every rendering run gets screenshots (the rule): per statue, first seed; read before a result is accepted.
        n = int(CFG["quick"]["shots_views"]) if _quick(ctx) else int(CFG["shots_views"])
        arms = AC.shot_arms(ARMS, CFG["shot_arms"])
        out: Dict[str, Any] = {}
        for m in ctx.p["meshes"]:
            seed = int(ctx.p["seeds"][0])
            key = _key(m, seed)
            n_views = int(ctx.out["views"][m]["sets"]["timed"]["views"])
            pick = sorted(set(np.linspace(0, n_views - 1, min(n, n_views)).round().astype(int).tolist()))
            rows = ctx.stage_dir / "shots" / f"{key}_rows.txt"
            rows.parent.mkdir(parents=True, exist_ok=True)
            rows.write_text("".join(f"{int(i)}\n" for i in pick), encoding="utf-8")
            prefix = ctx.stage_dir / "shots" / key
            specs = AC.arm_specs(arms, _arm_files(ctx, m, seed), True)
            text = _run_tool("shots", [*_tool_mesh_args(m), "--poses", str(_p(ctx.out["views"][m]["sets"]["timed"]["csv"])),
                                       "--rows", str(rows), *AC.spec_args(specs), "--out", str(prefix)],
                             ctx.stage_dir / "logs" / f"shots_{key}.log")
            shots = [_kv(ln) for ln in _lines(text, "SHOT")]
            if not shots:
                raise fc.StepFailed(f"{key}: the tool wrote no picture")
            out[key] = {"shots": [{"arm": s.get("arm"), "view": s.get("view"), "covered_px": int(s.get("covered_px", 0)),
                                   "differing_px": int(s.get("differing_px", 0)), "fallback": s.get("fallback"),
                                   "file": _rel(Path(s.get("file", "")))} for s in shots],
                        "views": pick, "read_before_accepting": True}
        return {"shots": out}
    return Stage("shots", guarded(fn, "shots"), "the tool's screenshots of the arms named in configs/timed.json at a few timed views")


# -- side table (reported) --------------------------------------------------------------------------------------------

def side_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        _require_turbo(ctx)
        _device()
        cfg = dict(CFG["side_table"])
        if _quick(ctx):
            cfg.update(CFG["quick"]["side_table"])
        out: Dict[str, Any] = {}
        t_dev = {"cuda": 0.0, "cpu": 0.0}
        for m in ctx.p["meshes"]:
            seed = int(ctx.p["seeds"][0])
            model = FC.read_field(_atlas(m, seed))
            lab = _labels_of(ctx, m, "timed")
            xn = FC.normalized_points(lab.points, model.centre, model.radius)
            # The cameras of a call are the first views of the quality set (a quick run has fewer than 16 timed views).
            eyes = FC.read_views_csv(_p(ctx.out["views"][m]["sets"]["quality"]["csv"]))
            layers, planar, w0 = _net(m, seed)
            rows: List[Dict[str, Any]] = []
            for device in ("cuda", "cpu"):
                t0 = time.perf_counter()
                rows += ST.side_rows(model, layers, planar, w0, eyes, xn, FC, SC, cfg, device)
                t_dev[device] += time.perf_counter() - t0
            out[m] = rows
        return {"side": {"rows": out, "settings": cfg, "seconds": t_dev,
                         "note": "PyTorch and numpy passes, reported only; the gated number is the tool's frame time"}}
    return Stage("side", guarded(fn, "side"), "the PyTorch side table, atlas and sine, GPU and CPU, mirrored blocks (reported only)")


# -- gate and summary -------------------------------------------------------------------------------------------------

def _us(ns: Optional[float]) -> str:
    return "n/a" if ns is None else f"{float(ns) / 1000.0:.1f}"


def _pct(x: float, nd: int = 2) -> str:
    return f"{100.0 * float(x):.{nd}f} %"


def _statue_cells(ctx: Context, m: str, quick: bool) -> Dict[str, Any]:
    B = int(CFG["statistics"]["bootstrap_resamples"])
    per_field: Dict[str, List[float]] = {}
    per_whole: Dict[str, List[float]] = {}
    pooled: Dict[str, List[float]] = {p["twin"]: [] for p in AA_PAIRS}
    skip_s: Dict[str, float] = {}
    skip_a: Dict[str, float] = {}
    for seed in ctx.p["seeds"]:
        s = str(int(seed))
        pv = ctx.out["timing"][_key(m, seed)]["per_view_frame_ns"]
        per_field[s] = GM.ratios(pv["sine"], pv["field"])
        per_whole[s] = GM.ratios(pv["sine"], pv["whole"])
        for p in AA_PAIRS:
            pooled[p["twin"]] += GM.ratios(pv[p["twin"]], pv[p["base"]])
        fr = ctx.out["fresh"][_key(m, seed)]["fresh"]
        skip_s[s], skip_a[s] = float(fr["sine"]["skipped_median"]), float(fr["atlas"]["skipped_median"])
    expect = None if quick else int(GATE["min_seeds_full"])
    cell_f = GM.seed_cell(per_field, B, MC.BOOTSTRAP_SEED, f"sine_over_field|{m}", expect)
    cell_w = GM.seed_cell(per_whole, B, MC.BOOTSTRAP_SEED, f"sine_over_whole|{m}", expect)
    ext = GM.extra_skip_pp(skip_s, skip_a)
    aa: Dict[str, Any] = {}
    for p in AA_PAIRS:
        half = 1.0e9 if p.get("max_halfwidth") is None else float(p["max_halfwidth"])
        aa[p["twin"]] = F179.aa_check({m: pooled[p["twin"]]}, B, MC.BOOTSTRAP_SEED, float(p["max_error"]), half)[m]
    return {"row": GM.statue_row(m, cell_f, cell_w, ext), "sine_over_field": cell_f, "sine_over_whole": cell_w,
            "extra_skip": ext, "aa": aa}


def _projection(ctx: Context, cells: Dict[str, Any]) -> Dict[str, Any]:
    """The quick run's projection for all five statues (gate_math.project_quick)."""
    seed = int(ctx.p["seeds"][0])
    measured: Dict[str, Dict[str, float]] = {}
    for m in ctx.p["meshes"]:
        t = ctx.out["timing"][_key(m, seed)]
        parts, stats = t["parts"], t["stats"]
        rate_s, rate_f = stats["sine"]["rescoring_rate"], stats["field"]["rescoring_rate"]
        sp = GM.pass_ns(parts["sine_nocache"]["gpu_ns"], parts["sine"]["gpu_ns"], rate_s) if "sine_nocache" in parts else None
        fp = GM.pass_ns(parts["field_nocache"]["gpu_ns"], parts["field"]["gpu_ns"], rate_f) if "field_nocache" in parts else None
        measured[m] = {"ratio": float(cells[m]["row"]["ratio_median"]), "field_ns": parts["field"]["frame_ns"],
                       "whole_ns": parts["whole"]["frame_ns"], "units": float(t["units"]), "triangles": float(t["triangles"]),
                       "rescoring_rate": float(rate_s), "sine_pass_ns": sp, "field_pass_ns": fp,
                       "field_skip": float(stats["field"]["skipped_share"])}
    others: Dict[str, Dict[str, float]] = {}
    rest = [m for m in CFG["meshes"] if m not in ctx.p["meshes"]]
    if rest:
        summary = json.loads(SUMMARY204.read_text(encoding="utf-8"))
        for m in rest:
            meta = json.loads(Path(f"{_ref_labels(m)}_meta.json").read_text(encoding="utf-8"))
            pps = [float(_walk(summary, ("scores", m, int(s), "delta_pp_held_reported"))) for s in CFG["seeds"]]
            others[m] = {"units": float(meta["units"]), "triangles": float(meta["triangles"]), "extra_skip": min(pps) / 100.0}
    proj = GM.project_quick(measured, others, UPPER)
    proj["tool_sha256"] = fc.sha256_file(TOOL)
    proj["network_set"] = NETWORK_SET
    proj["inputs"] = {"measured": measured, "others": others,
                      "others_extra_skip_from": "idea 204's record of its 2 x 64 networks, matched on 183's held views, worst "
                                                "seed (a stand-in: the new match on fresh views is not known for a statue the "
                                                "quick run did not read"
                                                + ("; for the small set it is likely too kind, a smaller network skips fewer "
                                                   "triangles)" if NETWORK_SET == "small" else ")")}
    return proj


def _small_lines(ctx: Context) -> List[str]:
    """The small set's own part of the summary, placed beside the result: the triangles the small network skips against
    the 2 x 64 network and against the atlas on the fresh QUALITY views (each network at its own threshold, set by the
    same rule on the match views), and what was trained. Empty for the 204 set."""
    if NETWORK_SET != "small":
        return []
    size = SMALL["size"].replace("x", " x ")
    L = [f"## The small network ({size}) against the 2 x 64 network and the atlas: skipped triangles on the fresh quality views", "",
         "Median over the quality views, each arm at its own threshold. Reported beside the result; the gate reads the "
         "quality and timed views together (section 4).", "",
         f"| statue | seed | atlas skipped | 2 x 64 skipped | {size} skipped | {size} minus 2 x 64 (points) | {size} minus atlas (points) | "
         f"2 x 64 wrong px median / p95 | {size} wrong px median / p95 |", "|---|---:|---:|---:|---:|---:|---:|---|---|"]
    worst: Dict[str, List[float]] = {}
    for m, seed in _per_seed_ids(ctx):
        q = ctx.out["fresh"][_key(m, seed)]["quality"]
        c = q.get("skip_compare")
        if not c:
            continue
        bw, sw = q["net_2x64"]["wrong_px"], q["sine"]["wrong_px"]
        L.append(f"| {m} | {seed} | {_pct(c['atlas'], 1)} | {_pct(c['net_2x64'], 1)} | {_pct(c['net_small'], 1)} | "
                 f"{c['small_minus_2x64_pp']:+.2f} | {c['small_minus_atlas_pp']:+.2f} | {_pct(bw['median'])} / {_pct(bw['p95'])} | "
                 f"{_pct(sw['median'])} / {_pct(sw['p95'])} |")
        worst.setdefault(m, []).append(float(c["small_minus_2x64_pp"]))
    if worst:
        L += ["", "Worst seed per statue, small minus 2 x 64: "
              + "; ".join(f"{m} {min(v):+.2f} points" for m, v in worst.items()) + "."]
    tr = ctx.out.get("train_small", {})
    if tr:
        L += ["", "Training (stage train_small, CUDA, idea 204's function): "
              + "; ".join(f"{m}: chosen {sel.get('winner')}" for m, sel in tr.get("selection", {}).items())
              + f". Trained in this run: {tr.get('fit_seconds', 0.0):.0f} s; statues found done: "
              + (", ".join(tr.get("resumed", [])) or "none") + "."]
    return L + [""]


def _summary_lines(ctx: Context, cells: Dict[str, Any], rows: List[Dict[str, Any]], quick: bool) -> List[str]:
    seed0 = int(ctx.p["seeds"][0])
    L: List[str] = ["# Idea 218: the sine field of idea 204, timed inside winner 183's frame", "",
                    f"Network set timed: **{_set_words()}**.", "",
                    f"Gate: {GATE_TEXT}", "", "The deciding numbers come first; every other table is reported only.", ""]
    L += _small_lines(ctx)
    L += ["## 1. The gate rows (worst seed per statue)", "",
          "| statue | sine / field (worst seed) | upper end | sine / whole | upper end | more triangles skipped (points, fresh views) | option A |",
          "|---|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        L.append(f"| {r['unit']} | {r['ratio_median']:.4f} | {r['ratio_upper']:.4f} | {r['whole_ratio_median']:.4f} | "
                 f"{r['whole_ratio_upper']:.4f} | {r['extra_skip_pp']:+.2f} | {'pass' if GM.passes_option_a(r) else 'fail'} |")
    L += ["", "A statue passes when sine / field and its upper end are at most 1.015 (faster, or equal within the stopwatch "
              "tolerance), sine / whole and its upper end are below 1, and the sine arm skips more triangles than the atlas.", "",
          "## 2. Controls (A/A twins: the mean ratio over views and seeds, idea 179's statistic)", "",
          "| statue | twin | mean ratio | error | half-width | holds |", "|---|---|---:|---:|---:|---|"]
    for m in ctx.p["meshes"]:
        for p in AA_PAIRS:
            a = cells[m]["aa"][p["twin"]]
            L.append(f"| {m} | {p['twin']} / {p['base']} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    L += ["", "## 3. The match (set on the match views; checked on the fresh views, reported, not deciding)", "",
          "| statue | seed | atlas wrong px median / p95 (match views) | sine wrong px median / p95 (match views) | fresh: atlas median / p95 | "
          "fresh: sine median / p95 | difference (points) median / p95 | holds |", "|---|---:|---|---|---|---|---|---|"]
    for m, seed in _per_seed_ids(ctx):
        mt = ctx.out["match"][_key(m, seed)]["match"]
        fr = ctx.out["fresh"][_key(m, seed)]["fresh"]
        aw, sw, h = fr["atlas"]["wrong_px"], fr["sine"]["wrong_px"], fr["holds"]
        L.append(f"| {m} | {seed} | {_pct(mt['atlas_median'])} / {_pct(mt['atlas_p95'])} | {_pct(mt['sine_median'])} / "
                 f"{_pct(mt['sine_p95'])} | {_pct(aw['median'])} / {_pct(aw['p95'])} | {_pct(sw['median'])} / {_pct(sw['p95'])} | "
                 f"{h['delta_median_pts']:+.3f} / {h['delta_p95_pts']:+.3f} | {'yes' if h['holds'] else 'NO'} |")
    L += ["", "## 4. Skipped triangles and wrongly hidden parts on the fresh views (quality and timed sets together)", "",
          "| statue | seed | atlas skipped | sine skipped | difference (points) | atlas facing skipped | sine facing skipped | "
          "atlas wrongly hidden cells (median) | sine wrongly hidden cells (median) |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for m, seed in _per_seed_ids(ctx):
        fr = ctx.out["fresh"][_key(m, seed)]["fresh"]
        a, s = fr["atlas"], fr["sine"]
        L.append(f"| {m} | {seed} | {_pct(a['skipped_median'], 1)} | {_pct(s['skipped_median'], 1)} | {fr['extra_skip_pp']:+.2f} | "
                 f"{_pct(a['facing_skipped_median'], 1)} | {_pct(s['facing_skipped_median'], 1)} | "
                 f"{a['cells_wrongly_hidden_median']:.0f} | {s['cells_wrongly_hidden_median']:.0f} |")
    L += ["", f"## 5. Time by part, seed {seed0} (microseconds per frame, median over the timed views)", "",
          "Frame = the larger of (GPU, submit) + host decision. The scoring pass is inside the GPU time on the frames that "
          "rescore; 'one pass' is read by difference from the arm that rescores every frame.", "",
          "| statue | arm | frame | GPU | submit | host decision | bound by | decision share | rescorings per 64 frames | "
          "fallback frames | skipped in the timed frames | wrong px in the timed frames |", "|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|"]
    for m in ctx.p["meshes"]:
        t = ctx.out["timing"][_key(m, seed0)]
        for n in t["arms"]:
            p, st = t["parts"][n], t["stats"].get(n, {})
            L.append(f"| {m} | {n} | {_us(p['frame_ns'])} | {_us(p['gpu_ns'])} | {_us(p['submit_ns'])} | {_us(p['decide_ns'])} | "
                     f"{p['bound_by']} | {_pct(p['share_decide'], 1)} | {64.0 * st.get('rescoring_rate', 0.0):.1f} | "
                     f"{st.get('fallback_frames', 0.0):.0f} | {_pct(st.get('skipped_share', 0.0), 1)} | "
                     f"{_pct(st.get('wrong_px_share', 0.0), 3)} |")
    L += ["", "### Which part decided sine against field", "",
          "| statue | frame difference (sine - field) | of which host decision | of which GPU or submit | one sine pass | one atlas pass | "
          "pass difference per frame (at the measured rescoring rate) | read |", "|---|---:|---:|---:|---:|---:|---:|---|"]
    for m in ctx.p["meshes"]:
        t = ctx.out["timing"][_key(m, seed0)]
        ps, pf, st = t["parts"]["sine"], t["parts"]["field"], t["stats"]
        sp = GM.pass_ns(t["parts"]["sine_nocache"]["gpu_ns"], ps["gpu_ns"], st["sine"]["rescoring_rate"]) if "sine_nocache" in t["parts"] else None
        fp = GM.pass_ns(t["parts"]["field_nocache"]["gpu_ns"], pf["gpu_ns"], st["field"]["rescoring_rate"]) if "field_nocache" in t["parts"] else None
        d_frame, d_dec = ps["frame_ns"] - pf["frame_ns"], ps["decide_ns"] - pf["decide_ns"]
        d_bound = d_frame - d_dec
        per_frame = None if sp is None or fp is None else st["sine"]["rescoring_rate"] * sp - st["field"]["rescoring_rate"] * fp
        if per_frame is None:
            read = "pass times not measured on this seed"
        elif d_frame <= 0:
            read = "sine faster: the triangles it skips outweigh its pass" if per_frame > 0 else "sine faster: pass and draw both lower"
        else:
            read = "sine slower: its pass costs more than the skipped triangles give back" if per_frame > 0 else "sine slower although its pass is not dearer: the draw lost it"
        L.append(f"| {m} | {_us(d_frame)} | {_us(d_dec)} | {_us(d_bound)} | {_us(sp)} | {_us(fp)} | {_us(per_frame)} | {read} |")
    L += ["", f"## 6. Reported arms, seed {seed0} (median over the timed views of the frame-time ratio)", "",
          "| statue | field / whole | sine / whole | exact / whole | stored_mask_wide / whole | sine / exact | sine / stored_mask_wide |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for m in ctx.p["meshes"]:
        pv = ctx.out["timing"][_key(m, seed0)]["per_view_frame_ns"]

        def med(a: str, b: str) -> str:
            return f"{float(np.median(GM.ratios(pv[a], pv[b]))):.4f}" if a in pv and b in pv else "n/a"
        L.append(f"| {m} | {med('field', 'whole')} | {med('sine', 'whole')} | {med('exact', 'whole')} | "
                 f"{med('stored_mask_wide', 'whole')} | {med('sine', 'exact')} | {med('sine', 'stored_mask_wide')} |")
    L += ["", "The exact arm is exact at each path's centre view only; along the path its list is up to 4 degrees stale. "
              "The widened stored mask is winner 183's own file (its record has it ahead of the field).", "",
          "## 7. Model files and the tool's sine arm against numpy (before any timing)", "",
          "| statue | seed | sine file (bytes) | atlas file (bytes) | largest score difference (GPU FP32 against numpy) | "
          "cells with another answer | tool: GPU against its CPU mirror |", "|---|---:|---:|---:|---:|---:|---:|"]
    for m, seed in _per_seed_ids(ctx):
        e = ctx.out["export"]["models"][_key(m, seed)]
        L.append(f"| {m} | {seed} | {e['bytes']} | {e['atlas_bytes']} | {e['parity']['max_abs']:.2e} | "
                 f"{e['parity']['differing_cells']} of {e['parity']['cells']} | {e['tool_gpu_against_cpu_max_abs']:.2e} |")
    if "profile" in ctx.out:
        L += ["", "## 8. The tool's profile of the atlas (cost by difference, microseconds per frame with a rescoring on every frame)", "",
              "| statue | variant | GPU | GPU minus the draw |", "|---|---|---:|---:|"]
        for m in ctx.p["meshes"]:
            for r in ctx.out["profile"].get(m, {}).get("rows", []):
                L.append(f"| {m} | {r['name']} | {r.get('gpu_us', float('nan')):.1f} | {r.get('gpu_minus_draw_us', float('nan')):.1f} |")
    if "side" in ctx.out:
        L += ["", "## 9. PyTorch side table (reported only; not frame times). Inference timed on the GPU and on the CPU", "",
              "| statue | device | cameras | arm | microseconds per pass | per camera | spread of the block medians | steady |",
              "|---|---|---:|---|---:|---:|---:|---|"]
        for m in ctx.p["meshes"]:
            for r in ctx.out["side"]["rows"].get(m, []):
                if r["arm"] == "sine_over_atlas":
                    L.append(f"| {m} | {r['device']} | {r['cameras_per_call']} | sine / atlas | {r['sine_over_atlas']:.3f} (a ratio) | | | "
                             f"{'yes' if r['steady'] else 'unsteady'} |")
                else:
                    L.append(f"| {m} | {r['device']} | {r['cameras_per_call']} | {r['arm']} | {r['us_per_pass']:.1f} | "
                             f"{r['us_per_camera']:.1f} | {r['spread']:.3f} | {'yes' if r['steady'] else 'unsteady'} |")
    total = sum(STAGE_SECONDS.values()) or 1.0
    L += ["", "## 10. Run time by stage (stages run in this process)", ""]
    L += [f"- {k}: {v:.1f} s ({100.0 * v / total:.1f} %)" for k, v in STAGE_SECONDS.items()]
    L += ["", "## Cautions", "",
          ("- The small networks were trained in this folder through idea 204's training function, on idea 204's data, "
           "split and labels, with its measured convergence guard. The fresh views were also used by any run of the other "
           "network set; each set fixed its threshold on the match views before reading them."
           if NETWORK_SET == "small" else
           "- Idea 204's networks are reused, not retrained. Idea 204's convergence guard was replaced after its training "
           "(decision 343); that mark stays on this record."),
          "- Wrongly hidden cells and pixels are reported only; they never decide.",
          "- The screenshots of the shots stage must be read before this result is accepted.",
          "- Lucy and the Thai statue are the copies of about 2.5 million triangles; meshes with little self-hiding are not run."]
    if quick:
        L += ["", "QUICK RUN: wiring and rates only, never a result."]
    return L


def gate_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        quick = _quick(ctx)
        cells = {m: _statue_cells(ctx, m, quick) for m in ctx.p["meshes"]}
        rows = [cells[m]["row"] for m in ctx.p["meshes"]]
        md = ctx.stage_dir / "summary.md"
        md.write_text("\n".join(_summary_lines(ctx, cells, rows, quick)) + "\n", encoding="utf-8")
        _json_dump(ctx.stage_dir / "summary.json", {"rows": rows, "cells": cells, "gate": GATE, "mode": ctx.mode,
                                                    "stage_seconds": STAGE_SECONDS, "match": ctx.out["match"],
                                                    "fresh": ctx.out["fresh"], "export": ctx.out["export"],
                                                    "timing": {k: {x: v[x] for x in v if x != "per_view_frame_ns"}
                                                               for k, v in ctx.out["timing"].items()},
                                                    "profile": ctx.out.get("profile"), "side": ctx.out.get("side"),
                                                    "shots": ctx.out.get("shots")})
        aa_bad = [f"{m} {tw} (error {a['aa_abs_error']:.5f}, half-width {a['aa_halfwidth']:.5f})"
                  for m in ctx.p["meshes"] for tw, a in cells[m]["aa"].items() if not a["ok"]]
        if quick:
            proj = _projection(ctx, cells)
            _json_dump(ctx.stage_dir / "projection.json", proj)
            _json_dump(ctx.root / _projection_name(), proj)      # one record per network set: neither overwrites the other
            text = "; ".join(f"{k} {v['ratio']:.3f} ({v['basis']})" for k, v in proj["statues"].items())
            if proj["loses_on_most"]:
                # the owner's stop rule (decision 345); for the small set there is no further automatic step
                raise Incomplete(_loss_text(proj["losers"]) + " Projected sine / field: " + text)
            raise Incomplete(f"INCOMPLETE: quick run of the {_set_words()} (wiring and rates only, never a result); "
                             "projected sine / field: " + text
                             + ("; A/A twins outside their limits in this short run: " + "; ".join(aa_bad) if aa_bad else ""))
        if aa_bad:
            raise Incomplete("INCOMPLETE: an A/A control is outside its limits: " + "; ".join(aa_bad) + "; nothing is claimed")
        res = GATE_SPEC.evaluate(rows, expected=int(GATE["of"]))
        second = sum(1 for r in rows if GM.passes_option_a(r))
        if second != res.passed:
            raise fc.StepFailed(f"the gate's two readings differ ({res.passed} against {second} statues): a fault in the gate code")
        holds = {m: {str(int(s)): bool(ctx.out["fresh"][_key(m, s)]["fresh"]["holds"]["holds"]) for s in ctx.p["seeds"]}
                 for m in ctx.p["meshes"]}
        slipped = [f"{m} seed {s}" for m, d in holds.items() for s, ok in d.items() if not ok]
        note = ("reported, not deciding: the wrong-pixel match holds on the fresh views for every statue and seed" if not slipped
                else "reported, not deciding: the wrong-pixel match slipped on the fresh views for " + ", ".join(slipped)
                     + " (the sine arm hides somewhat more pixels there; sizes in the summary, section 3)")
        return ctx.decide_gate(res, report=_rel(md), note=f"network set timed: {_set_words()}; " + note)
    return Stage("gate", guarded(fn, "gate"), "the summary; quick: the projection, INCOMPLETE; full: option A through GateSpec and ctx.decide_gate")


# -- the pipeline -----------------------------------------------------------------------------------------------------

def _params() -> Params:
    # network_set is a parameter: the pipeline's fingerprint, and so its resume state, differs between the two sets.
    # views: the timed views per statue (recorded with the verdict).
    common = {"network_set": NETWORK_SET}
    if NETWORK_SET == "small":
        common["small_network"] = SM.mesh_settings(SMALL)
    full = {"meshes": list(CFG["meshes"]), "seeds": [int(s) for s in CFG["seeds"]], "quick": False,
            "views": int(CFG["views"]["timed_views"])}
    quick = {"meshes": list(CFG["quick"]["meshes"]), "seeds": [int(s) for s in CFG["quick"]["seeds"]], "quick": True,
             "views": int(CFG["quick"]["timed_views"])}
    return Params(full=full, quick=quick, common=common)


def _for_set(stages: List[Stage], timed: List[str]) -> Tuple[List[Stage], List[str]]:
    """The stage list of this run's network set. 204: as written. small: stage train_small after labels, and every
    other stage under its own name (NAME_small), so its folder is its own and no record of the 204 set is overwritten.
    The time limits and the stage functions are the same."""
    if NETWORK_SET == "204":
        return stages, timed
    by = {s.name: s for s in stages}
    out: List[Stage] = []
    for name in SM.stage_names([s.name for s in stages], NETWORK_SET):
        base = SM.base_name(name)
        out.append(train_small_stage() if base == SM.TRAIN_STAGE else Stage(name, by[base].fn, by[base].doc))
    return out, [n + SUFFIX for n in timed]


STAGES = [source_stage(), views_stage(), labels_stage(), reproduce_stage(), match_stage(), fresh_stage(), export_stage(),
          timing_stage(), profile_stage(), shots_stage(), side_stage(), gate_stage()]
TIMED_STAGES = ["timing", "profile", "side"]
RUN_STAGES, RUN_TIMED = _for_set(STAGES, TIMED_STAGES)
PIPE = Pipeline(IDEA, gate=GATE_TEXT, params=_params(), stages=RUN_STAGES, gate_spec=GATE_SPEC, timed_stages=RUN_TIMED)


if __name__ == "__main__":
    SC.refuse_cpu_training_env()  # the owner's rule of idea 204, kept: the CPU-training switch ends the start
    PIPE.main(ARGV)               # the arguments without --small (the shared pipeline does not know that flag)
