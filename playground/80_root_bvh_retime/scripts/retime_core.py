"""
Idea 80 (time idea 75's root split again, with a clean A/A control): the rules that differ from idea 77's. Everything
else is imported from idea 77's timing_core.py, pinned in configs/timing.json. No binaries, no data.
"""
from __future__ import annotations

import math
from typing import List, Mapping, Optional

ORDER_RULE = ("shuffle: one mt19937 stream, redrawn each round until no two arms of one tree are adjacent, across rounds "
              "too")


def header_problems(header: Mapping[str, str], order_seed: int) -> List[str]:
    """What is wrong with the tool's header: not on AC at either end, an order rule or seed other than the declared, or
    any pass that followed the same tree."""
    problems: List[str] = []
    for key in ("power_start", "power_end"):
        if header.get(key) != "1" and header.get("allow_battery") != "1":
            problems.append(f"{key}={header.get(key)!r}, expected 1 (AC power)")
    if header.get("order") != ORDER_RULE:
        problems.append(f"order rule {header.get('order')!r}, expected {ORDER_RULE!r}")
    if header.get("order_seed") != str(order_seed):
        problems.append(f"order_seed {header.get('order_seed')!r}, expected {order_seed}")
    if header.get("adjacent_same_tree") != "0":
        problems.append(f"adjacent_same_tree {header.get('adjacent_same_tree')!r}, expected 0")
    return problems


def aa_ratio_problem(mesh: str, ratio: float, limit: float) -> Optional[str]:
    """None when the A/A ratio is finite and within `limit` of 1; else the reason, naming the mesh."""
    if not math.isfinite(ratio):
        return f"{mesh}: the A/A control has no ratio; BLOCKED"
    if abs(ratio - 1.0) > limit:
        return (f"{mesh}: the A/A control's ratio is {ratio:.6f}, more than {100.0 * limit:.3f} % from 1; the timing "
                "favours one copy of the tree, BLOCKED")
    return None
