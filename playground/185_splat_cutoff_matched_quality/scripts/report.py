"""Markdown summary for idea 185. Written by the summary stage only."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Sequence


def _f(x: object, nd: int = 4) -> str:
    try:
        v = float(x)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{v:.{nd}f}"


def _yn(x: object) -> str:
    return "-" if x is None else ("yes" if int(x) == 1 else "no")  # type: ignore[arg-type]


def render(mode: str, verdict_line: str, gated: Sequence[Dict[str, object]],
           reported: Sequence[Dict[str, object]], notes: List[str]) -> str:
    lines: List[str] = [
        f"# Idea 185 summary ({mode} run): splat cutoff at matched quality", "",
        "**Scope.** Bunny-derived splats at 256^2, fov 45 deg, one mesh. No claim about real captures. "
        "Counted tile keys only; no wall-clock claim from the renders.", "",
        f"**Verdict (gate A, deciding): {verdict_line}**", "",
        "## Network arms (gated)", "",
        "| arm | views at 40 dB | min PSNR (dB) | key reduction vs b0 | fewer keys than base_const "
        "(5 %) | fewer keys than base_teleport (5 %) | fewer keys than base_table (5 %) | mean eta (reported) |",
        "|---|---:|---:|---:|---|---|---|---:|",
    ]
    for r in gated:
        lines.append(f"| {r['unit']} | {_f(r['frac_views_at_40db'])} | {_f(r['min_psnr_db'], 3)} | "
                     f"{_f(r['key_reduction_vs_b0'])} | {_yn(r['beats_base_const'])} | "
                     f"{_yn(r['beats_base_teleport'])} | {_yn(r['beats_base_table'])} | {_f(r['mean_eta'])} |")
    lines += ["", "## Baselines (same margin procedure, not gated)", "",
              "| arm | views at 40 dB | min PSNR (dB) | key reduction vs b0 | mean eta |",
              "|---|---:|---:|---:|---:|"]
    for r in reported:
        lines.append(f"| {r['unit']} | {_f(r['frac_views_at_40db'])} | {_f(r['min_psnr_db'], 3)} | "
                     f"{_f(r['key_reduction_vs_b0'])} | {_f(r['mean_eta'])} |")
    if notes:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in notes]
    return "\n".join(lines) + "\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
