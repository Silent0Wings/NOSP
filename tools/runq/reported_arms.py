#!/usr/bin/env python3
"""The reported arms of a finished full run, in one standard file: <run dir>/reported_arms.json (schema 1).

An idea's own flow writes it, or the main session does for a run it audited by hand. graduate_if_clean.py reads it
for its "arms" check. No playground/_shared code is used here.

  python tools/runq/reported_arms.py --check <run dir> [--repo PATH]

Exit 0 clean, 4 not clean (the reason is printed), 1 file missing, 2 invalid file.

Rule (PLAYGROUND_RULES.md section 17): an arm with real_method true that has ratio_vs_gated below 1 in any tier blocks,
unless its winner names a graduated idea (a folder winning_ideas/<winner> under the repo): then it is a sibling NOTE.
Arms with real_method false (oracle, best case, label source) never block.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[2]
FILE_NAME = "reported_arms.json"
SCHEMA = 1
WRITERS = ("flow", "main-session audit")
TOP_KEYS = ("schema", "gated", "written_by", "evidence", "arms")
ARM_REQUIRED = ("name", "ratio_vs_gated", "real_method", "winner")
ARM_KEYS = set(ARM_REQUIRED) | {"note"}
WINNER_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


def _positive_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def _nonempty_str(x: Any) -> bool:
    return isinstance(x, str) and x.strip() != ""


def _ratio_problems(where: str, ratio: Any) -> List[str]:
    if _positive_number(ratio):
        return []
    if isinstance(ratio, dict):
        if not ratio:
            return [f"{where}: ratio_vs_gated map is empty"]
        out = []
        for tier, val in ratio.items():
            if not _nonempty_str(tier):
                out.append(f"{where}: tier name {tier!r} is not text")
            elif not _positive_number(val):
                out.append(f"{where}: tier {tier!r} ratio is not a positive number")
        return out
    return [f"{where}: ratio_vs_gated is neither a positive number nor a tier map"]


def validate(obj: Any) -> List[str]:
    """Problems with a parsed reported_arms.json; an empty list means the file is valid."""
    if not isinstance(obj, dict):
        return ["not a JSON object"]
    problems = [f"unknown key {k!r}" for k in sorted(set(obj) - set(TOP_KEYS))]
    problems += [f"missing key {k!r}" for k in TOP_KEYS if k not in obj]
    if "schema" in obj and not (isinstance(obj["schema"], int) and not isinstance(obj["schema"], bool)
                                and obj["schema"] == SCHEMA):
        problems.append(f"schema is {obj['schema']!r}, expected {SCHEMA}")
    if "gated" in obj and not _nonempty_str(obj["gated"]):
        problems.append("gated must be the name of the gated arm (text)")
    if "written_by" in obj and obj["written_by"] not in WRITERS:
        problems.append(f"written_by must be one of {list(WRITERS)}")
    if "evidence" in obj and not _nonempty_str(obj["evidence"]):
        problems.append("evidence must be a path or a sentence (text)")
    arms = obj.get("arms")
    if "arms" in obj and not isinstance(arms, list):
        return problems + ["arms must be a list"]
    seen = set()
    for i, arm in enumerate(arms or []):
        where = f"arms[{i}]"
        if not isinstance(arm, dict):
            problems.append(f"{where} is not an object")
            continue
        problems += [f"{where}: unknown key {k!r}" for k in sorted(set(arm) - ARM_KEYS)]
        problems += [f"{where}: missing key {k!r}" for k in ARM_REQUIRED if k not in arm]
        name = arm.get("name")
        if "name" in arm:
            if not _nonempty_str(name):
                problems.append(f"{where}: name must be text")
            elif name in seen:
                problems.append(f"{where}: duplicate arm name {name!r}")
            seen.add(name)
        if "ratio_vs_gated" in arm:
            problems += _ratio_problems(where, arm["ratio_vs_gated"])
        if "real_method" in arm and not isinstance(arm["real_method"], bool):
            problems.append(f"{where}: real_method must be true or false")
        if "winner" in arm and arm["winner"] is not None and not (
                isinstance(arm["winner"], str) and WINNER_RE.match(arm["winner"])):
            problems.append(f"{where}: winner must be null or a folder name such as 125_occlusion_live_cache_rebuilt")
        if "note" in arm and not isinstance(arm["note"], str):
            problems.append(f"{where}: note must be text")
    return problems


def read_reported_arms(run_dir: Path) -> Optional[dict]:
    """The parsed file, or None when it is missing. ValueError when it is not JSON."""
    path = Path(run_dir) / FILE_NAME
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not JSON: {e}") from e


def write_reported_arms(run_dir: Path, gated: str, arms: List[dict], written_by: str, evidence: str) -> Path:
    """Writes <run_dir>/reported_arms.json (schema 1). ValueError, and nothing written, when the content is invalid."""
    obj = {"schema": SCHEMA, "gated": gated, "written_by": written_by, "evidence": evidence, "arms": arms}
    problems = validate(obj)
    if problems:
        raise ValueError("; ".join(problems))
    path = Path(run_dir) / FILE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _below_one(arm: dict) -> str:
    """'T100k 0.812, T250k 0.950' for the tiers below 1 ('' when none is)."""
    r = arm["ratio_vs_gated"]
    tiers = r if isinstance(r, dict) else {"pooled": r}
    return ", ".join(f"{t} {v:.3f}" for t, v in tiers.items() if v < 1)


def classify(obj: dict, repo: Path) -> Tuple[List[str], List[str]]:
    """(blocking reasons, sibling notes) for a valid object. Only real arms faster than the gated one appear."""
    blocking: List[str] = []
    siblings: List[str] = []
    gated = obj["gated"]
    for arm in obj["arms"]:
        if not arm["real_method"]:
            continue
        below = _below_one(arm)
        if not below:
            continue
        winner = arm["winner"]
        if winner is None:
            blocking.append(f"{arm['name']} is faster than {gated} ({below})")
        elif (Path(repo) / "winning_ideas" / winner).is_dir():
            siblings.append(f"{arm['name']} is faster ({below}); its winner {winner} is graduated, so it does not block")
        else:
            blocking.append(f"{arm['name']} is faster than {gated} ({below}); its winner {winner} is not graduated "
                            f"(no winning_ideas/{winner})")
    return blocking, siblings


def sibling_notes(obj: dict, repo: Path) -> List[str]:
    """The faster sibling winners that do not block (empty when there are none or the object is invalid)."""
    if validate(obj):
        return []
    return classify(obj, repo)[1]


def decide(obj: dict, repo: Path) -> Tuple[bool, str]:
    """(clean, reason) by the rule in the module docstring."""
    problems = validate(obj)
    if problems:
        return False, "invalid reported_arms.json: " + "; ".join(problems)
    blocking, siblings = classify(obj, repo)
    if blocking:
        return False, "; ".join(blocking)
    if siblings:
        return True, "no real arm blocks; " + "; ".join(siblings)
    return True, "no real arm reported faster than the gated one"


def main(argv: Optional[List[str]] = None, repo: Path = REPO) -> int:
    ap = argparse.ArgumentParser(description="Check a run folder's reported_arms.json (exit 0 clean, 4 not clean, "
                                             "1 missing, 2 invalid).")
    ap.add_argument("--check", required=True, type=Path, metavar="RUN_DIR", help="the run folder, e.g. .../full")
    ap.add_argument("--repo", type=Path, default=repo)
    a = ap.parse_args(argv)
    try:
        obj = read_reported_arms(a.check)
    except ValueError as e:
        print(f"invalid: {e}")
        return 2
    if obj is None:
        print(f"missing: {Path(a.check) / FILE_NAME}")
        return 1
    problems = validate(obj)
    if problems:
        print("invalid: " + "; ".join(problems))
        return 2
    clean, reason = decide(obj, a.repo)
    print(("CLEAN: " if clean else "NOT CLEAN: ") + reason)
    return 0 if clean else 4


if __name__ == "__main__":
    sys.exit(main())
