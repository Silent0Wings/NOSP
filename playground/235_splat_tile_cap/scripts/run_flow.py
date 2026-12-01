"""Idea 235 -- a cap on each tile's sorted list per screen region, per view (ceiling run). A thin entry: the flow is idea 233's scripts/knob_flow.py
(.ignore/implementation/plan_233_235_splat_knobs.md, decision 407), run with this folder's configs/knobs.json.
"""
from __future__ import annotations

import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_flow_dir = IDEA.parent / "233_splat_cell_prefix_lod" / "scripts"
if str(_flow_dir) not in sys.path:
    sys.path.insert(0, str(_flow_dir))

import knob_flow  # noqa: E402

PIPE = knob_flow.build(IDEA)  # module level: the idea cards read the declared gate from it

if __name__ == "__main__":
    raise SystemExit(knob_flow.main(IDEA, sys.argv[1:]))
