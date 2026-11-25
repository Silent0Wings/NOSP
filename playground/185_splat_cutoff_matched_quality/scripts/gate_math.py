"""Gate A for idea 185 (owner's choice 2026-11-25), pure functions.

Gate A: at least one network arm (model_scalar or model_grid) must
  * keep at least 99 % of the test views at 40 dB or more, none below 35 dB (rendered PSNR),
  * remove at least 15 % of the tile keys against no cutoff (b0_frustum),
  * use at least 5 % fewer tile keys than each of base_const, base_teleport and base_table.
Eta is reported, not gated. The thresholds are read from configs/gate.json and are fixed before a run.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Sequence

_PLAYGROUND = Path(__file__).resolve().parents[2]
if str(_PLAYGROUND / "_shared") not in sys.path:
    sys.path.insert(0, str(_PLAYGROUND / "_shared"))
from gate_spec import Criterion, GateSpec  # noqa: E402

CONFIG: Dict[str, object] = json.loads(
    (Path(__file__).resolve().parents[1] / "configs" / "gate.json").read_text(encoding="utf-8"))
QUALITY_DB = float(CONFIG["quality_psnr_db"])
QUALITY_FRAC = float(CONFIG["quality_min_view_fraction"])
QUALITY_FLOOR = float(CONFIG["quality_min_psnr_floor_db"])
MIN_REDUCTION = float(CONFIG["min_key_reduction_vs_b0"])
FEWER_MARGIN = float(CONFIG["min_fewer_keys_than_matched_baselines"])

GATE_SPEC = GateSpec(
    quantifier="any", unit="network arm",
    criteria=(Criterion("frac_views_at_40db", ">=", QUALITY_FRAC),
              Criterion("min_psnr_db", ">=", QUALITY_FLOOR),
              Criterion("key_reduction_vs_b0", ">=", MIN_REDUCTION),
              Criterion("beats_base_const", ">=", 1),
              Criterion("beats_base_teleport", ">=", 1),
              Criterion("beats_base_table", ">=", 1)),
    quantifier_phrase="at least one network arm", min_units=2,
    baseline="b0_frustum (no cutoff) for the reduction; base_const, base_teleport and base_table "
             "(same margin procedure) for the matched comparison",
    model_scored=True)


def beats(arm_keys: float, base_keys: float) -> int:
    """1 when the arm uses at least FEWER_MARGIN fewer tile keys than the baseline."""
    return 1 if arm_keys <= (1.0 - FEWER_MARGIN) * base_keys else 0


def frac_at(psnr: Sequence[float], floor_db: float = QUALITY_DB) -> float:
    vals = [float(x) if math.isfinite(float(x)) else -math.inf for x in psnr]
    return sum(1 for v in vals if v >= floor_db) / len(vals) if vals else float("nan")


def eta_mean(b0_keys: Sequence[float], oracle_keys: Sequence[float], arm_keys: Sequence[float]) -> float:
    """Mean over views of (b0 - arm) / (b0 - oracle), skipping views where the oracle removes nothing."""
    etas: List[float] = []
    for b0, orc, arm in zip(b0_keys, oracle_keys, arm_keys):
        removed = float(b0) - float(orc)
        if removed > 0:
            etas.append((float(b0) - float(arm)) / removed)
    return sum(etas) / len(etas) if etas else float("nan")


def arm_row(name: str, psnr: Sequence[float], keys_arm: float, keys_b0: float, keys_const: float,
            keys_teleport: float, keys_table: float, eta: float) -> Dict[str, object]:
    """One row for GateSpec.evaluate. Keys are sums over the test views."""
    return {
        "unit": name,
        "frac_views_at_40db": frac_at(psnr),
        "min_psnr_db": min(float(x) if math.isfinite(float(x)) else -math.inf for x in psnr),
        "key_reduction_vs_b0": 1.0 - keys_arm / keys_b0 if keys_b0 > 0 else float("nan"),
        "beats_base_const": beats(keys_arm, keys_const),
        "beats_base_teleport": beats(keys_arm, keys_teleport),
        "beats_base_table": beats(keys_arm, keys_table),
        "tile_keys_sum": keys_arm,
        "mean_eta": eta,
    }


def evaluate_gate(gated_rows: Sequence[Dict[str, object]]):
    """The only decision path: GateSpec.evaluate over the two network arms."""
    return GATE_SPEC.evaluate(list(gated_rows), expected=2)
