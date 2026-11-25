"""
Idea 188: room check on idea 75's stored scores (CPU, reads only). It reports; it decides nothing.
A mesh is queued only when the kNN-to-oracle gap on cap_holdout is at least the threshold (plan section 3).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


def room_rows(scores: Dict[str, Any], threshold_pct: float) -> List[Dict[str, Any]]:
    rows = []
    for mesh, s in scores.items():
        ratio = s["arms"]["ratio_vs_sah"]
        knn = float(ratio["gated-knn"])
        oracle = float(ratio["oracle-joined"])
        gap_points = 100.0 * (knn - oracle)
        rows.append({"mesh": mesh, "knn75_ratio_vs_sah": knn, "oracle_ratio_vs_sah": oracle,
                     "gap_points": gap_points, "queued": bool(gap_points >= threshold_pct)})
    return rows


def run_precheck(scores_path: Path, threshold_pct: float) -> Dict[str, Any]:
    scores = json.loads(scores_path.read_text(encoding="utf-8"))
    rows = room_rows(scores, threshold_pct)
    return {"threshold_pct": threshold_pct, "rows": rows,
            "queued_meshes": [r["mesh"] for r in rows if r["queued"]]}
