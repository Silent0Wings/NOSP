"""
Reads idea 26's recorded Gate 1 for idea 53's pre-check. Nothing here measures or computes a gain:
every number is the value nosp_swap_scheduler gate1 wrote. A record that is missing, unreadable, from
a quick run, stale, or that disagrees with itself is not evidence either way, so it raises Incomplete
and never reads as a FAIL.

Use `passing_lambdas`, not the top-level "verdict" of gate1.json: that field is PASS when any lambda
passes, and the recorded PASS comes from lambda 0 alone, where a swap costs nothing.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping

from pipeline import Incomplete  # type: ignore


@dataclass(frozen=True)
class Gate1Record:
    verdict_path: Path
    gate1_path: Path
    verdict: Dict[str, Any]
    gate1: Dict[str, Any]
    legitimacy: str  # the integrity check's status for the source verdict: OK or REVIEW


def _read_json(path: Path, what: str) -> Dict[str, Any]:
    if not path.is_file():
        raise Incomplete(f"pre-check cannot read {what}: {path} does not exist; "
                         f"idea 26's full run must exist first (path-segment-swap-scheduler-run)")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Incomplete(f"pre-check cannot read {what}: {path}: {exc}") from exc
    if not isinstance(doc, dict):
        raise Incomplete(f"pre-check cannot read {what}: {path} does not hold a JSON object")
    return doc


def gate1_metrics(doc: Mapping[str, Any], regimes: Mapping[str, str]) -> Dict[str, float]:
    """The recorded gains per regime and lambda, in percent. Same key parts and rounding as idea 26's
    own key metrics, so the two records can be compared key by key."""
    out: Dict[str, float] = {}
    try:
        for cell in doc["cells"]:
            short = regimes[cell["regime"]]
            stem = f"{short}_lam{float(cell['lambda_multiplier']):g}"
            for field in ("gain_vs_best_single", "gain_vs_whole_path"):
                value = float(cell[field])
                if not math.isfinite(value):
                    raise ValueError(f"{field} is {value} in {stem}")
                out[f"{stem}_{field}_pct"] = round(100.0 * value, 4)
    except (KeyError, TypeError, ValueError) as exc:
        raise Incomplete(f"pre-check: gate1.json has a malformed cell: {exc!r}") from exc
    return out


def _check_agrees_with_verdict(doc: Mapping[str, Any], verdict: Mapping[str, Any], path: str,
                               regimes: Mapping[str, str], where: Path) -> None:
    """gate1.json must be the file behind this verdict, not a leftover of another run: idea 26's
    verdict carries every gain as a key metric."""
    prefix = f"gate1_{path}_"
    recorded = {key[len(prefix):]: value for key, value in (verdict.get("key_metrics") or {}).items()
                if key.startswith(prefix) and "_lam" in key and key.endswith("_pct")}
    if recorded != gate1_metrics(doc, regimes):
        raise Incomplete(f"pre-check: {where} does not match the gains in idea 26's verdict.json; "
                         f"they are not from the same run, so the record is stale")


def _check_cells_agree(doc: Mapping[str, Any]) -> None:
    """The tool lists a lambda as passing when its cell passes in some regime."""
    try:
        from_cells = {float(c["lambda_multiplier"]) for c in doc["cells"] if c["pass"] is True}
        listed = {float(m) for m in doc["passing_lambdas"]}
        float(doc["threshold"])
    except (KeyError, TypeError, ValueError) as exc:
        raise Incomplete(f"pre-check: gate1.json has no usable pass record: {exc!r}") from exc
    if from_cells != listed:
        raise Incomplete(f"pre-check: gate1.json contradicts itself: passing_lambdas {sorted(listed)} "
                         f"but passing cells at {sorted(from_cells)}")


def load_record(out_root: Path, path: str, regimes: Mapping[str, str],
                legitimacy: Callable[[], Any]) -> Gate1Record:
    """Idea 26's recorded verdict and gate1.json for `path`. `legitimacy` is the integrity check of
    that verdict (the one checker for stale code, stale binaries and resumed stages, rule 10)."""
    verdict_path = out_root / "verdict.json"
    verdict = _read_json(verdict_path, "idea 26's verdict")
    if verdict.get("mode") != "full":
        raise Incomplete(f"pre-check: {verdict_path} records mode {verdict.get('mode')!r}; only a full "
                         f"run is a result (rule 5)")
    check = legitimacy()
    if check.status not in ("OK", "REVIEW"):
        raise Incomplete(f"pre-check: idea 26's recorded verdict cannot be used, the integrity check says "
                         f"{check.status}: {check.reason}; re-run idea 26 first")
    stage = f"gate1_{path}"
    stages = [s.get("name") for s in (verdict.get("provenance") or {}).get("stages", [])]
    if stage not in stages:
        raise Incomplete(f"pre-check: idea 26's verdict never reached stage {stage!r} (stages: {stages})")
    # Numbered stage folder, so the exact number stays idea 26's. Two matches mean leftovers of
    # another stage order, and there is no telling which one is current.
    found: List[Path] = sorted(out_root.glob(f"*_{stage}/{path}/gate1.json"))
    if len(found) != 1:
        raise Incomplete(f"pre-check: expected one gate1.json for {path} under {out_root}, found {len(found)}")
    doc = _read_json(found[0], "idea 26's gate1.json")
    _check_cells_agree(doc)
    _check_agrees_with_verdict(doc, verdict, path, regimes, found[0])
    return Gate1Record(verdict_path, found[0], verdict, doc, check.status)


def headline_cells(record: Gate1Record, lam: float, regimes: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """The recorded cell of each regime at this lambda. A regime with no cell has no answer at all,
    which must not read as "did not pass"."""
    cells = {regimes[c["regime"]]: c for c in record.gate1["cells"]
             if float(c["lambda_multiplier"]) == float(lam)}
    missing = sorted(set(regimes.values()) - set(cells))
    if missing:
        raise Incomplete(f"pre-check: {record.gate1_path} has no cell at lambda x{lam:g} for {missing}")
    return cells


def passes_at(record: Gate1Record, lam: float) -> bool:
    return any(float(m) == float(lam) for m in record.gate1["passing_lambdas"])
