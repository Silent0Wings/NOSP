"""Idea 227 - pure rules of the keep-better replay on the known-bad draws (standard library only; no file, no tool, no random).

Everything here is a plain function over numbers and dictionaries, so the tests need no GPU and no tool: the 10 replayed arms,
the tree cost of an arm against the growth rule, the worst of the three seed models, the two legs of the gate, the rows of the
gate (gated draws only), the consistency rule against what is on record, the keep counter checks and the stage limit rule.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

KEEP_COLS: Tuple[str, ...] = ("keep_checks", "keep_rejected", "keep_rejected_nodes")
NET_COLS: Tuple[str, ...] = ("net_checks", "net_poor", "net_retries", "net_repaired", "net_gave_up")
KEEP_SUFFIX = ":keep"
FAMILIES: Tuple[str, ...] = ("nonet", "net", "keep")      # table order: plain picker, retry net, keep-better (the gated one last)
GATED_FAMILY = "keep"
FAMILY_LABELS = {"nonet": "plain picker (no suffix)", "net": "retry net", "keep": "keep-better"}
GATE_CRITERIA: Tuple[str, ...] = ("tree_median_within", "tree_mesh_within")
CONSISTENCY_TOLERANCE_PCT = 0.01


# -- the arms ----------------------------------------------------------------------------------------------------------------

def arm_names(seeds: Sequence[str]) -> List[str]:
    """The 10 arms replayed on every mesh, in the order they are given to the tool."""
    s = [str(x) for x in seeds]
    return ["growth", *[f"nonet_s{x}" for x in s], *[f"keep_s{x}" for x in s], *[f"net_s{x}" for x in s]]


def family_of(arm: str) -> str:
    for fam in FAMILIES:
        if arm.startswith(f"{fam}_s"):
            return fam
    return ""


def seed_of(arm: str) -> str:
    return arm.split("_s", 1)[1]


def arms_of(family: str, seeds: Sequence[str]) -> List[str]:
    return [f"{family}_s{s}" for s in seeds]


def has_keep(spec: str) -> bool:
    return spec.endswith(KEEP_SUFFIX)


def spec_problems(specs: Mapping[str, str], net: Tuple[float, int, int]) -> List[str]:
    """Rules for the 10 spec strings: growth is the plain reference; keep_s* end in :keep and carry no net; nonet_s* carry no
    suffix at all; net_s* end in the fixed :net=M,K,R; keep and nonet use the same model file and threshold per seed."""
    out: List[str] = []
    net_suffix = f":net={net[0]:g},{net[1]},{net[2]}"
    for name, spec in specs.items():
        fam = family_of(name)
        if name == "growth":
            if spec != "growth:2.5":
                out.append("growth is not the plain growth:2.5 reference")
            continue
        if fam == "keep":
            if not has_keep(spec) or ":net=" in spec or spec.count(KEEP_SUFFIX) != 1:
                out.append(f"{name}: a keep arm must end in :keep once and carry no net ({spec})")
        elif fam == "nonet":
            if has_keep(spec) or ":net=" in spec:
                out.append(f"{name}: the plain arm must carry no suffix ({spec})")
        elif fam == "net":
            if not spec.endswith(net_suffix) or has_keep(spec) or spec.count(":net=") != 1:
                out.append(f"{name}: the net arm must end in {net_suffix} and carry no :keep ({spec})")
        else:
            out.append(f"{name}: not an arm of this idea")
    for name, spec in specs.items():
        if family_of(name) == "keep":
            plain = specs.get(f"nonet_s{seed_of(name)}")
            if plain is None or spec != plain + KEEP_SUFFIX:
                out.append(f"{name}: not the model of nonet_s{seed_of(name)} plus :keep")
        if family_of(name) == "net":
            plain = specs.get(f"nonet_s{seed_of(name)}")
            if plain is None or spec != plain + net_suffix:
                out.append(f"{name}: not the model of nonet_s{seed_of(name)} plus {net_suffix}")
    return out


def spec_model_file(spec: str) -> str:
    """The model file of a plain model spec `mlp:<file>:<tau>` (the file may hold a drive colon; the tau follows the last colon)."""
    return spec.split(":", 1)[1].rsplit(":", 1)[0]


def mirror_problems(mine: Mapping[str, Any], theirs: Mapping[str, Any], keys: Sequence[str]) -> List[str]:
    """Settings this config repeats from idea 226's config must be equal (a missing key on either side is a problem)."""
    out: List[str] = []
    for k in keys:
        if k not in mine or k not in theirs:
            out.append(f"{k}: missing in {'this' if k not in mine else 'idea 226'} config")
        elif mine[k] != theirs[k]:
            out.append(f"{k}: {mine[k]!r} here, {theirs[k]!r} in idea 226's config")
    return out


# -- the draws -----------------------------------------------------------------------------------------------------------------

def plan_draws(cfg: Mapping[str, Any], full: bool) -> List[Dict[str, Any]]:
    """The draws of a run, in config order. A full run: all six, every mesh. A quick run: the one draw named in cfg['quick'], its
    first `meshes` meshes (wiring only)."""
    out: List[Dict[str, Any]] = []
    for name, d in cfg["draws"].items():
        if not full and name != cfg["quick"]["draw"]:
            continue
        meshes = list(d["meshes"]) if full else list(d["meshes"])[: int(cfg["quick"]["meshes"])]
        out.append({**d, "name": str(name), "meshes": meshes, "ids": list(range(int(d["path_ids"][0]), int(d["path_ids"][1]) + 1))})
    return out


def gated_draw_names(cfg: Mapping[str, Any]) -> List[str]:
    return [str(n) for n, d in cfg["draws"].items() if d["gated"]]


def pin_map(cfg: Mapping[str, Any], draws: Sequence[Mapping[str, Any]]) -> Dict[str, str]:
    """Every pin of a run: the fixed ones (the records are among them), the tool and each replayed mesh's tree file."""
    pins = dict(cfg["pins"])
    pins[cfg["settings"]["tool"]] = cfg["settings"]["tool_sha256"]
    for d in draws:
        for m in d["meshes"]:
            pins[f"{d['root']}/{d['tree_template'].format(m=m)}"] = d["mesh_pins"][m]
    return pins


def record_pin_problems(cfg: Mapping[str, Any]) -> List[str]:
    """Every record file a draw reads must be a key of the pin list."""
    return [f"draw {n}: the record {d['record']['file']} is not pinned" for n, d in cfg["draws"].items()
            if d.get("record") and d["record"]["file"] not in cfg["pins"]]


# -- tree cost -----------------------------------------------------------------------------------------------------------------

def tree_cost_pct(arm_sah: float, growth_sah: float) -> float:
    """Tree cost of an arm against the growth rule, in percent (positive = worse). nan when the reference is not positive."""
    if not (growth_sah > 0.0):
        return float("nan")
    return 100.0 * (float(arm_sah) / float(growth_sah) - 1.0)


def median(values: Sequence[float]) -> float:
    vals = sorted(float(v) for v in values if math.isfinite(float(v)))
    if not vals:
        return float("nan")
    n = len(vals)
    return vals[n // 2] if n % 2 else 0.5 * (vals[n // 2 - 1] + vals[n // 2])


def mesh_pct(arm_by_path: Sequence[float], growth_by_path: Sequence[float]) -> float:
    """The tree cost of one mesh: the SAH sums of all its held paths added up first, then compared."""
    return tree_cost_pct(float(sum(arm_by_path)), float(sum(growth_by_path)))


def worst_path(arm_by_path: Sequence[float], growth_by_path: Sequence[float]) -> Tuple[float, int]:
    """(percent, path index) of the single worst path of one mesh against the growth rule on the same path."""
    best, at = float("-inf"), -1
    for i, (a, g) in enumerate(zip(arm_by_path, growth_by_path)):
        p = tree_cost_pct(a, g)
        if math.isfinite(p) and p > best:
            best, at = p, i
    return (best, at) if at >= 0 else (float("nan"), -1)


def family_stats(per_arm_mesh: Mapping[str, Mapping[str, float]]) -> Dict[str, Any]:
    """Worst of the seed models of one family, each statistic on its own: the largest median over meshes, and the largest worst
    mesh. per_arm_mesh: arm -> mesh -> percent. Returns the two numbers, the seed model that gives each, and the per-arm values."""
    per_arm = {a: {"median": median(list(v.values())), "max_mesh": float(max(v.values())) if v else float("nan")}
               for a, v in per_arm_mesh.items()}
    if not per_arm or any(not math.isfinite(x) for s in per_arm.values() for x in s.values()):
        return {"median": float("nan"), "median_seed": "", "max_mesh": float("nan"), "max_mesh_seed": "", "per_arm": per_arm}
    a_med = max(per_arm, key=lambda a: per_arm[a]["median"])
    a_max = max(per_arm, key=lambda a: per_arm[a]["max_mesh"])
    return {"median": per_arm[a_med]["median"], "median_seed": seed_of(a_med), "max_mesh": per_arm[a_max]["max_mesh"],
            "max_mesh_seed": seed_of(a_max), "per_arm": per_arm}


def worst_per_mesh(per_arm_mesh: Mapping[str, Mapping[str, float]]) -> Dict[str, float]:
    """Per mesh, the largest percent over the seed models."""
    meshes = list(next(iter(per_arm_mesh.values())).keys()) if per_arm_mesh else []
    return {m: float(max(v[m] for v in per_arm_mesh.values())) for m in meshes}


# -- the gate ------------------------------------------------------------------------------------------------------------------

def draw_legs(stats: Mapping[str, float], tol_median_pct: float, tol_mesh_pct: float) -> Dict[str, int]:
    """The two legs of one draw, 1 or 0: the median over the draw's meshes at most tol_median_pct worse, and no mesh more than
    tol_mesh_pct worse (at most counts as holding). A number that is not finite never holds."""
    med, worst = float(stats["median"]), float(stats["max_mesh"])
    return {"tree_median_within": int(math.isfinite(med) and med <= tol_median_pct),
            "tree_mesh_within": int(math.isfinite(worst) and worst <= tol_mesh_pct)}


def gate_rows(keep_stats_by_draw: Mapping[str, Mapping[str, float]], gated: Sequence[str], tol_median_pct: float,
              tol_mesh_pct: float) -> List[Dict[str, Any]]:
    """One row per GATED draw that was measured, in the order of `gated`. Other draws never get a row."""
    rows: List[Dict[str, Any]] = []
    for name in gated:
        if name in keep_stats_by_draw:
            rows.append({"unit": f"draw {name}", **draw_legs(keep_stats_by_draw[name], tol_median_pct, tol_mesh_pct)})
    return rows


# -- the consistency rule ------------------------------------------------------------------------------------------------------

def record_arm(record: Optional[Mapping[str, Any]], family: str, seed: str) -> Optional[str]:
    """The arm name that holds family `family` in the record's file, or None when the record has none for it."""
    if not record:
        return None
    pattern = record["map"].get(family)
    return pattern.format(s=seed) if pattern else None


def consistency(replayed: Mapping[str, float], recorded: Mapping[str, float],
                tol: float = CONSISTENCY_TOLERANCE_PCT) -> Dict[str, Any]:
    """Per-mesh percent replayed against on record. A mesh missing on the record side is a mismatch (infinite difference); a
    difference of exactly tol or less passes. Returns the largest difference and the differing meshes, worst first."""
    rows: List[Dict[str, Any]] = []
    for m, v in replayed.items():
        r = recorded.get(m)
        d = float("inf") if r is None or not math.isfinite(float(v)) or not math.isfinite(float(r)) else abs(float(v) - float(r))
        rows.append({"mesh": m, "replayed": float(v), "recorded": None if r is None else float(r), "diff": d})
    bad = sorted((x for x in rows if x["diff"] > tol + 1e-9), key=lambda x: -x["diff"])
    largest = max((x["diff"] for x in rows), default=float("nan"))
    return {"largest_diff": largest, "meshes": len(rows), "differing": bad, "ok": not bad}


# -- keep counters and limits ----------------------------------------------------------------------------------------------------

def keep_counter_problems(totals: Mapping[str, Mapping[int, Mapping[str, float]]], keep_arms: Sequence[str],
                          plain_arms: Sequence[str]) -> Tuple[List[str], List[str]]:
    """(judged nothing, wrong): a keep arm that judged no rebuild on the mesh was not measured with its rule; an arm without :keep
    that shows a non-zero keep counter is a wiring error. totals: arm -> path -> counters. Both end the run INCOMPLETE."""
    none_judged = [a for a in keep_arms if sum(float(v["keep_checks"]) for v in totals[a].values()) <= 0.0]
    wrong = [a for a in plain_arms if any(float(v[c]) != 0.0 for v in totals[a].values() for c in KEEP_COLS)]
    return none_judged, wrong


def rejected_share(checks: float, rejected: float) -> float:
    return float(rejected) / float(checks) if checks > 0 else float("nan")


def stage_limit_problems(limits: Mapping[str, Mapping[str, float]]) -> List[str]:
    """Every stage's timeout is exactly twice its estimate (estimate in minutes, timeout in seconds)."""
    out: List[str] = []
    for name, v in limits.items():
        if float(v["estimate_min"]) <= 0 or float(v["timeout_s"]) != 2.0 * 60.0 * float(v["estimate_min"]):
            out.append(f"{name}: timeout_s {v['timeout_s']} is not twice the estimate of {v['estimate_min']} min")
    return out
