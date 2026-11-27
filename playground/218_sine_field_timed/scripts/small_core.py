"""
Idea 218: the smaller-network path (the owner's pick when the quick run projects a loss: train a 2 x 32 network first,
then time that). Pure Python: no GPU, no torch, nothing trained here. The training itself is idea 204's own code,
called by the flow (run_flow.py, stage train_small).

    pick_network_set   which networks a run times: "204" (idea 204's 2 x 64, the default) or "small" (2 x 32, trained
                       here). The switch is the flag --small, or "network_set" in configs/timed.json.
    stage_names        the stage list of a set: the small set adds train_small after labels and gives every stage its
                       own folder name, so the records of the 204 set are not overwritten
    candidates         the w0 x lr candidates of the size (idea 204's list for that size)
    settings_differ    the settings idea 204's training function reads from its own config must equal ours
    mesh_settings, run_key, done_ok   the per-mesh done record, keyed by the training inputs' hashes
    estimate_seconds, plan_seconds    the time estimate (a line through idea 204's two measured statues)
    skip_compare       skipped triangles of the small network against the 2 x 64 one and the atlas (for the summary)
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

NETWORK_SETS = ("204", "small")
SMALL_FLAG = "--small"
SMALL_SUFFIX = "_small"
TRAIN_STAGE = "train_small"
# What idea 204's _train_mesh reads from ITS config (not from the parameters this flow passes): these must be equal.
SHARED_KEYS = ("validation_views", "selection_seed", "kappa", "batch_views", "chunk_views")


def pick_network_set(argv: Sequence[str], config_value: Any) -> Tuple[str, List[str]]:
    """(network set, the arguments without the flag). --small on the command line wins over the config value."""
    rest = [a for a in argv if a != SMALL_FLAG]
    chosen = "small" if len(rest) != len(list(argv)) else str(config_value)
    if chosen not in NETWORK_SETS:
        raise ValueError(f"network_set must be one of {NETWORK_SETS}, not {chosen!r}")
    return chosen, rest


def set_suffix(network_set: str) -> str:
    """The suffix of the stage folders and of the quick projection file of a set ('' for the 204 set)."""
    if network_set not in NETWORK_SETS:
        raise ValueError(f"unknown network set {network_set!r}")
    return SMALL_SUFFIX if network_set == "small" else ""


def stage_names(base: Sequence[str], network_set: str, after: str = "labels") -> List[str]:
    """The stage names of a set, in order. 204: the base list. small: train_small is put after `after`, and every other
    stage gets the suffix, so its folder (NN_name) is its own."""
    names = list(base)
    if network_set == "204":
        return names
    if after not in names:
        raise ValueError(f"no stage {after!r} to train after")
    out: List[str] = []
    for n in names:
        out.append(n + set_suffix(network_set))
        if n == after:
            out.append(TRAIN_STAGE)
    return out


def base_name(stage: str) -> str:
    """The name a stage has in the 204 set (its key in the time limits)."""
    if stage == TRAIN_STAGE:
        return stage
    return stage[:-len(SMALL_SUFFIX)] if stage.endswith(SMALL_SUFFIX) else stage


def _lr_list(lr_by_w0: Mapping[str, Sequence[float]], w0: float) -> List[float]:
    for k, v in lr_by_w0.items():
        if float(k) == float(w0):
            return [float(x) for x in v]
    raise ValueError(f"no learning rate listed for w0 = {w0:g}")


def candidates(cfg: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The candidates of the size, in idea 204's order and with idea 204's keys (size_w0_<w0>_lr_<lr>)."""
    hidden = [int(h) for h in cfg["hidden"]]
    if len(hidden) != 2 or hidden[0] != hidden[1]:
        raise ValueError("the small network has two hidden layers of one width")
    out: List[Dict[str, Any]] = []
    for w0 in cfg["w0"]:
        for lr in _lr_list(cfg["lr_by_w0"], float(w0)):
            out.append({"key": f"{cfg['size']}_w0_{float(w0):g}_lr_{lr:g}", "hidden": hidden, "w0": float(w0), "lr": float(lr)})
    if not out:
        raise ValueError("no candidate")
    return out


def runs_per_mesh(cfg: Mapping[str, Any]) -> int:
    """Trainings per statue: every candidate on the selection seed, then the chosen one on each other seed."""
    return len(candidates(cfg)) + len(cfg["seeds"]) - 1


def settings_differ(cfg: Mapping[str, Any], cfg204: Mapping[str, Any]) -> List[str]:
    """What differs between our small-network settings and idea 204's config, among the values idea 204's training
    function takes from its own config (must be empty: the stage trains through that function)."""
    out: List[str] = []
    for k in SHARED_KEYS:
        if cfg.get(k) != cfg204.get(k):
            out.append(f"{k}: {cfg.get(k)!r} here, {cfg204.get(k)!r} in idea 204")
    for w0 in cfg["w0"]:
        try:
            if _lr_list(cfg["lr_by_w0"], float(w0)) != _lr_list(cfg204["lr_by_w0"], float(w0)):
                out.append(f"lr_by_w0[{float(w0):g}] differs")
        except ValueError as exc:
            out.append(str(exc))
    size = cfg.get("size")
    if [int(h) for h in cfg204.get("sizes", {}).get(size, [])] != [int(h) for h in cfg["hidden"]]:
        out.append(f"size {size!r} is not {list(cfg['hidden'])} in idea 204")
    if int(cfg["selection_seed"]) not in [int(s) for s in cfg["seeds"]]:
        out.append("the selection seed is not among the seeds")
    return out


def mesh_settings(cfg: Mapping[str, Any]) -> Dict[str, Any]:
    """Everything that defines the training of one statue (the settings part of the done key)."""
    return {"size": cfg["size"], "hidden": [int(h) for h in cfg["hidden"]],
            "candidates": [{k: c[k] for k in ("key", "w0", "lr")} for c in candidates(cfg)],
            "seeds": [int(s) for s in cfg["seeds"]], "selection_seed": int(cfg["selection_seed"]),
            "validation_views": int(cfg["validation_views"]), "max_epochs": int(cfg["max_epochs"]),
            "patience": int(cfg["patience"]), "batch_views": int(cfg["batch_views"]),
            "chunk_views": int(cfg["chunk_views"]), "kappa": float(cfg["kappa"])}


def run_key(settings: Mapping[str, Any], input_hashes: Mapping[str, str]) -> str:
    """The done key of one statue: sha256 over its settings and the sha256 of every training input (data and code)."""
    if not input_hashes or not all(str(v).strip() for v in input_hashes.values()):
        raise ValueError("every training input needs its hash")
    blob = json.dumps({"settings": settings, "inputs": dict(sorted(input_hashes.items()))}, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def done_ok(record: Optional[Mapping[str, Any]], key: str, file_hashes: Mapping[str, Optional[str]]) -> bool:
    """A statue is done when its record has this key and every network file it lists is still there with the same
    sha256. file_hashes: path -> sha256 of the file on disk now (None when it is missing)."""
    if not record or record.get("key") != key:
        return False
    listed = record.get("files") or {}
    if not listed:
        return False
    return all(file_hashes.get(path) is not None and file_hashes.get(path) == sha for path, sha in listed.items())


def estimate_seconds(units: float, est: Mapping[str, float]) -> float:
    """Seconds of ONE training of a statue with this many cells: the line through idea 204's two measured statues
    (est: units_a, seconds_a, units_b, seconds_b). Never below a tenth of the smaller one."""
    ua, sa, ub, sb = float(est["units_a"]), float(est["seconds_a"]), float(est["units_b"]), float(est["seconds_b"])
    if not ub > ua:
        raise ValueError("the two measured statues need different sizes")
    sec = sa + (float(units) - ua) * (sb - sa) / (ub - ua)
    return max(sec, 0.1 * min(sa, sb))


def plan_seconds(units_by_mesh: Mapping[str, float], cfg: Mapping[str, Any]) -> Dict[str, Any]:
    """The estimate per statue and in all: one training's seconds times the trainings per statue."""
    runs = runs_per_mesh(cfg)
    per = {m: estimate_seconds(u, cfg["estimate"]) * runs for m, u in units_by_mesh.items()}
    return {"per_mesh_seconds": per, "runs_per_mesh": runs, "total_seconds": float(sum(per.values()))}


def skip_compare(atlas: float, big: float, small: float) -> Dict[str, float]:
    """Skipped-triangle shares (fractions, medians over the same views) as points: the small network against the
    2 x 64 network and against the atlas, and the 2 x 64 network against the atlas."""
    return {"atlas": float(atlas), "net_2x64": float(big), "net_small": float(small),
            "small_minus_2x64_pp": 100.0 * (float(small) - float(big)),
            "small_minus_atlas_pp": 100.0 * (float(small) - float(atlas)),
            "net_2x64_minus_atlas_pp": 100.0 * (float(big) - float(atlas))}
