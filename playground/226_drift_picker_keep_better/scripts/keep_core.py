"""Idea 226 - pure rules of the keep-better picker (standard library only; no file, no tool, no random).

Idea 225's confirm_core (and through it idea 224's guard_core and idea 221's cautious_core) is loaded by path under a private
module name, so there is one copy of the four legs of gate C, the worst-of-three-seed-models rule, the draw plan, and the seed,
path-id and limit checks. This file adds what is new here: the 14-arm list, the arm spec rules for the :keep suffix, the keep
counter checks and the shares of the profile parts.
"""
from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

_REPO = Path(__file__).resolve().parents[3]


def _load_225_core() -> Any:
    name = "idea225_confirm_core_for_226"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, _REPO / "playground/225_drift_picker_confirm/scripts/confirm_core.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


C225 = _load_225_core()
GC224 = C225.GC224
GATE_CRITERIA = C225.GATE_CRITERIA
STAT_KEYS = C225.STAT_KEYS
gate_legs = C225.gate_legs
stage_limit_problems = C225.stage_limit_problems
mirror_problems = C225.mirror_problems
pin_problems = C225.pin_problems
fixed_setting_problems = C225.fixed_setting_problems
draw_plan = C225.draw_plan
seed_problems = C225.seed_problems
path_problems = C225.path_problems
worst_stats = C225.worst_stats
draw_legs = C225.draw_legs
draw_rows = C225.draw_rows
count_over = C225.count_over

KEEP_COLS: Tuple[str, ...] = ("keep_checks", "keep_rejected", "keep_rejected_nodes")
NET_COLS: Tuple[str, ...] = ("net_checks", "net_poor", "net_retries", "net_repaired", "net_gave_up")
KEEP_SUFFIX = ":keep"
FAMILIES: Tuple[str, ...] = ("keep", "nonet", "net")   # the gated family first, then the two reported ones


# -- the arms -----------------------------------------------------------------------------------------------------------------

def arm_names(seeds: Sequence[str]) -> List[str]:
    """The 14 timed arms of one draw, in the order they are given to the tool (the `perfect` arm last)."""
    s = [str(x) for x in seeds]
    return ["baseline", "baseline_twin", "growth", *[f"keep_s{x}" for x in s], *[f"nonet_s{x}" for x in s],
            *[f"net_s{x}" for x in s], "growth_keep", "perfect"]


def family_of(arm: str) -> str:
    """keep, nonet, net for the seed-model arms; growth_keep and the plain arms are no family."""
    for fam in FAMILIES:
        if arm.startswith(f"{fam}_s"):
            return fam
    return ""


def has_keep(spec: str) -> bool:
    return spec.endswith(KEEP_SUFFIX)


def spec_problems(specs: Mapping[str, str]) -> List[str]:
    """Rules for the arm spec strings: :keep only on the keep_s* arms and growth_keep, always last, never with :net=; :net= only on
    the net_s* arms; growth is the reference growth:2.5 with nothing on it."""
    out: List[str] = []
    for name, spec in specs.items():
        keep_ok = name.startswith("keep_s") or name == "growth_keep"
        if has_keep(spec) != keep_ok:
            out.append(f"{name}: the :keep suffix is {'missing' if keep_ok else 'not allowed'} ({spec})")
        if has_keep(spec) and ":net=" in spec:
            out.append(f"{name}: :keep cannot be combined with :net= ({spec})")
        if (":net=" in spec) != name.startswith("net_s"):
            out.append(f"{name}: the :net= suffix is {'missing' if name.startswith('net_s') else 'not allowed'} ({spec})")
        if spec.count(KEEP_SUFFIX) > 1:
            out.append(f"{name}: the :keep suffix appears twice ({spec})")
    if specs.get("growth") != "growth:2.5":
        out.append("growth is not the plain growth:2.5 reference")
    if specs.get("growth_keep") != "growth:2.5:keep":
        out.append("growth_keep is not growth:2.5:keep")
    return out


# -- counters ----------------------------------------------------------------------------------------------------------------

def keep_counter_problems(totals: Mapping[str, Mapping[int, Mapping[str, float]]], keep_arms: Sequence[str],
                          plain_arms: Sequence[str]) -> Tuple[List[str], List[str]]:
    """(incomplete, failed): a keep arm that judged no rebuild on the mesh is INCOMPLETE (not measured with its rule); an arm
    without :keep that shows a non-zero keep counter is a wiring error (also INCOMPLETE by the spec of this idea). Both come
    back as separate lists so the flow can word them. totals: arm -> path -> counters."""
    incomplete: List[str] = []
    wrong: List[str] = []
    for a in keep_arms:
        if sum(float(v["keep_checks"]) for v in totals[a].values()) <= 0.0:
            incomplete.append(a)
    for a in plain_arms:
        if any(float(v[c]) != 0.0 for v in totals[a].values() for c in KEEP_COLS):
            wrong.append(a)
    return incomplete, wrong


# -- the profile parts -------------------------------------------------------------------------------------------------------

def part_shares(sums: Mapping[str, float], total: float) -> Dict[str, float]:
    """Share of each part of an arm's frame (nanosecond sums over the profile pass) plus the rest of the frame; the parts must
    not add up to more than 5 % above the total (the timers sit inside the timed block)."""
    if not (total > 0.0) or not math.isfinite(total):
        raise ValueError("the profile total is not positive")
    used = float(sum(sums.values()))
    if used > 1.05 * total:
        raise ValueError(f"the parts add up to {used:.0f} ns, more than the total {total:.0f} ns")
    out = {p: float(v) / total for p, v in sums.items()}
    out["rest"] = max(total - used, 0.0) / total
    return out


def rejected_share(checks: float, rejected: float) -> float:
    return float(rejected) / float(checks) if checks > 0 else float("nan")
