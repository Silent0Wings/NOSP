"""
Idea 183: the minutes of the PROPOSED timed full run, from idea 179's measured quick-run rates and idea 179's own
estimate rule (flow_math.estimate_minutes, called unchanged). An estimate for the owner's decision; nothing is run.

The plan it counts (configs/gate.yaml, `full_run`): the gate's meshes, 3 seeds, 2048 training views, 108 held-out views,
64 frames, 5 warm-up and 20 timed rounds, and five arms on every seed (whole, whole_b, field, stored_mask and the
widened stored mask). No first-seed-only arm, no one_set, no hyper, no D sweep.

Idea 179's rates were measured on two small meshes (48 and 93 thousand triangles); the meshes here are 4 to 26 times
larger, so read the result as plus or minus a third. Cooldowns are not in the number.

    python scripts/estimate.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

import yaml

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SPEC: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "statues.yaml").read_text(encoding="utf-8"))
GATE: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
OUT = REPO / "playground" / "_output" / IDEA.name / "skip_share"
sys.path.insert(0, str(REPO / SPEC["idea179"] / "scripts"))


def plan_of(meshes: Dict[str, Dict[str, int]], run: Dict[str, Any]) -> Dict[str, Any]:
    """Idea 179's estimate plan for this run (pure: tests)."""
    return {"meshes": {m: {"triangles": int(v["triangles"]), "units": int(v["units"]), "tier": False, "large": True}
                       for m, v in meshes.items()},
            "seeds": len(run["seeds"]), "train_views": int(run["train_views"]), "held_views": int(run["held_views"]),
            "frames": int(run["frames"]), "rounds": int(run["warmup"]) + int(run["repeats"]),
            "arms": {"core": len(run["arms"]), "core_tier": 0, "extra": 0, "extra_tier": 0},
            "fits": {"sweep": 0, "one_set": 0, "hyper": 0},
            "steps": {"atlas": 300, "one_set": 300, "hyper": 600}}


def main() -> int:
    import flow_math as F   # idea 179's

    rates = json.loads((REPO / "playground" / "_output" / Path(SPEC["idea179"]).name / "quick" / "quick_rates.json")
                       .read_text(encoding="utf-8"))["rates"]
    run = GATE["full_run"]
    meshes = {}
    for m in run["meshes"]:
        rel = SPEC.get("reference", {}).get(m)
        path = REPO / rel if rel else OUT / m / "skip_share.json"
        rec = json.loads(path.read_text(encoding="utf-8"))
        meshes[m] = {"triangles": rec["triangles"], "units": rec["units"]}
    est = F.estimate_minutes(plan_of(meshes, run), rates)
    out = {"minutes": round(est["minutes"], 1), "per_mesh_minutes": {k: round(v, 1) for k, v in est["per_mesh"].items()},
           "parts_minutes": {k: round(v, 1) for k, v in est["parts"].items()},
           "basis": "idea 179's quick-run rates and estimate rule; a line through two small meshes drawn out to these "
                    "sizes: plus or minus a third; cooldowns not included"}
    (OUT / "full_run_estimate.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
