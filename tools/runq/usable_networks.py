#!/usr/bin/env python3
"""The usable networks of a run, in one standard file: <run dir>/usable_networks.json (schema 1).

A new idea that PUBLISHES networks (trains them for other ideas to reuse) writes the file. An idea that REUSES networks
calls require() before any timed stage. Old ideas are not touched. Standard library only; no playground code is used.

  python tools/runq/usable_networks.py check <file> [--repo PATH]
        exit 0 valid (and every recorded file present with its sha256), 1 missing, invalid or stale
  python tools/runq/usable_networks.py list <file>
        a table, then the usable / unusable counts per mesh
  python tools/runq/usable_networks.py require <file> --mesh M --seed S [--name N] [--repo PATH]
        exit 0 usable, 4 not usable (the reason is printed), 1 no list (parent predates the rule), 2 invalid

Default rule (default_rule / make_rule): a network is usable when the share of its held-out views that it hides
("hidden") lies strictly between min_pct (1 %) and max_pct (99 %), and its file exists with the recorded sha256.
A network that hides (almost) nothing or (almost) everything decides nothing and is unusable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[2]
FILE_NAME = "usable_networks.json"
SCHEMA = 1
TOP_KEYS = ("schema", "publisher", "rule", "entries")
RULE_KEYS = ("text", "measure", "min_pct", "max_pct")
ENTRY_REQUIRED = ("mesh", "seed", "name", "path", "sha256", "share_pct", "usable", "reason")
ENTRY_KEYS = set(ENTRY_REQUIRED) | {"views", "tau"}
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
DEFAULT_TEXT = ("A network is usable when the share of its held-out views that it hides lies strictly between 1 % and "
                "99 %, and its file exists with the recorded sha256. A network that hides almost nothing or almost "
                "everything decides nothing.")


class NotUsable(ValueError):
    """A network the list marks unusable, is missing from, or whose file changed since the list was written."""


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _text(x: Any) -> bool:
    return isinstance(x, str) and x.strip() != ""


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_rule(text: str = DEFAULT_TEXT, measure: str = "hidden", min_pct: float = 1.0, max_pct: float = 99.0) -> dict:
    """The rule block of the file. The limits are parameters; the defaults are the owner's 1 % and 99 %."""
    return {"text": text, "measure": measure, "min_pct": min_pct, "max_pct": max_pct}


def share_problem(share_pct: float, rule: dict) -> str:
    """'' when the share lies strictly inside the rule's limits, otherwise the plain reason."""
    s = float(share_pct)
    lo, hi = float(rule["min_pct"]), float(rule["max_pct"])
    if lo < s < hi:
        return ""
    measure = rule.get("measure", "hidden")
    if s <= lo:
        why = "the network decides (almost) nothing"
    else:
        why = "the network decides (almost) everything"
    return f"{measure} share {s:.3f} % is not strictly between {lo:g} % and {hi:g} %: {why}"


def default_rule(share_pct: float, rule: Optional[dict] = None) -> Tuple[bool, Optional[str]]:
    """(usable, reason) for a share by the rule. The file check is done by make_entry and by require()."""
    problem = share_problem(share_pct, rule or make_rule())
    return (problem == "", problem or None)


def _rel_path_problem(rel: Any) -> str:
    if not _text(rel):
        return "path must be text"
    p = PurePosixPath(rel)
    if p.is_absolute() or ":" in rel or ".." in p.parts or "\\" in rel:
        return f"path {rel!r} must be relative to the repo, with forward slashes and no '..'"
    return ""


def make_entry(repo: Path, mesh: str, seed: int, name: str, rel_path: str, share_pct: float,
               rule: Optional[dict] = None, views: Optional[int] = None, tau: Optional[float] = None) -> dict:
    """One entry, with the sha256 read from the file now. FileNotFoundError when the file is not there."""
    problem = _rel_path_problem(rel_path)
    if problem:
        raise ValueError(problem)
    full = Path(repo) / rel_path
    if not full.is_file():
        raise FileNotFoundError(f"network file missing: {full}")
    usable, reason = default_rule(share_pct, rule)
    entry: Dict[str, Any] = {"mesh": mesh, "seed": int(seed), "name": name, "path": rel_path,
                             "sha256": sha256_of(full), "share_pct": float(share_pct), "usable": usable,
                             "reason": reason}
    if views is not None:
        entry["views"] = int(views)
    if tau is not None:
        entry["tau"] = float(tau)
    return entry


def validate(obj: Any) -> List[str]:
    """Problems with a parsed usable_networks.json; an empty list means the file is valid."""
    if not isinstance(obj, dict):
        return ["not a JSON object"]
    problems = [f"unknown key {k!r}" for k in sorted(set(obj) - set(TOP_KEYS))]
    problems += [f"missing key {k!r}" for k in TOP_KEYS if k not in obj]
    if "schema" in obj and not (isinstance(obj["schema"], int) and not isinstance(obj["schema"], bool)
                                and obj["schema"] == SCHEMA):
        problems.append(f"schema is {obj['schema']!r}, expected {SCHEMA}")
    if "publisher" in obj and not _text(obj["publisher"]):
        problems.append("publisher must be the publishing idea's folder name (text)")
    rule = obj.get("rule")
    rule_ok = isinstance(rule, dict) and "rule" in obj
    if "rule" in obj and not isinstance(rule, dict):
        problems.append("rule must be an object")
        rule_ok = False
    if rule_ok:
        problems += [f"rule: unknown key {k!r}" for k in sorted(set(rule) - set(RULE_KEYS))]
        problems += [f"rule: missing key {k!r}" for k in RULE_KEYS if k not in rule]
        if "text" in rule and not _text(rule["text"]):
            problems.append("rule: text must be a sentence (text)")
        if "measure" in rule and not _text(rule["measure"]):
            problems.append("rule: measure must be text, e.g. hidden")
        lims = [rule.get("min_pct"), rule.get("max_pct")]
        if all(k in rule for k in ("min_pct", "max_pct")):
            if not all(_num(v) for v in lims):
                problems.append("rule: min_pct and max_pct must be numbers")
            elif not (0 <= lims[0] < lims[1] <= 100):
                problems.append("rule: need 0 <= min_pct < max_pct <= 100")
            else:
                rule_ok = True
        else:
            rule_ok = False
    entries = obj.get("entries")
    if "entries" in obj and not isinstance(entries, list):
        return problems + ["entries must be a list"]
    seen = set()
    for i, e in enumerate(entries or []):
        where = f"entries[{i}]"
        if not isinstance(e, dict):
            problems.append(f"{where} is not an object")
            continue
        problems += [f"{where}: unknown key {k!r}" for k in sorted(set(e) - ENTRY_KEYS)]
        problems += [f"{where}: missing key {k!r}" for k in ENTRY_REQUIRED if k not in e]
        if not all(k in e for k in ("mesh", "seed", "name")):
            continue
        if not (_text(e["mesh"]) and _text(e["name"])):
            problems.append(f"{where}: mesh and name must be text")
        if not (isinstance(e["seed"], int) and not isinstance(e["seed"], bool)):
            problems.append(f"{where}: seed must be an integer")
        key = (e["mesh"], e["seed"], e["name"])
        if key in seen:
            problems.append(f"{where}: duplicate entry for mesh {e['mesh']!r} seed {e['seed']} name {e['name']!r}")
        seen.add(key)
        if "path" in e:
            p = _rel_path_problem(e["path"])
            if p:
                problems.append(f"{where}: {p}")
        if "sha256" in e and not (isinstance(e["sha256"], str) and SHA_RE.match(e["sha256"])):
            problems.append(f"{where}: sha256 must be 64 lower-case hex digits")
        share_ok = "share_pct" in e and _num(e["share_pct"]) and 0 <= e["share_pct"] <= 100
        if "share_pct" in e and not share_ok:
            problems.append(f"{where}: share_pct must be a number from 0 to 100")
        if "usable" in e and not isinstance(e["usable"], bool):
            problems.append(f"{where}: usable must be true or false")
        elif "usable" in e:
            if e["usable"]:
                if e.get("reason") is not None:
                    problems.append(f"{where}: reason must be null when usable is true")
                if share_ok and rule_ok and share_problem(e["share_pct"], rule):
                    problems.append(f"{where}: usable is true but the share {e['share_pct']:g} % is outside the rule")
            elif not _text(e.get("reason")):
                problems.append(f"{where}: an unusable network needs a reason (text)")
        if "views" in e and not (isinstance(e["views"], int) and not isinstance(e["views"], bool) and e["views"] > 0):
            problems.append(f"{where}: views must be a positive integer")
        if "tau" in e and not _num(e["tau"]):
            problems.append(f"{where}: tau must be a number")
    return problems


def write(path: Path, publisher: str, rule: dict, entries: Sequence[dict]) -> Path:
    """Writes the file. ValueError, and nothing written, when the content is invalid."""
    obj = {"schema": SCHEMA, "publisher": publisher, "rule": rule, "entries": list(entries)}
    problems = validate(obj)
    if problems:
        raise ValueError("; ".join(problems))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def read(path: Path) -> dict:
    """The validated object. FileNotFoundError when missing; ValueError when not JSON or invalid."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not JSON: {e}") from e
    problems = validate(obj)
    if problems:
        raise ValueError(f"{path} is invalid: " + "; ".join(problems))
    return obj


def check_files(obj: dict, repo: Path) -> List[str]:
    """Problems with the recorded files: missing, or a sha256 that no longer matches. [] when all match."""
    out = []
    for e in obj["entries"]:
        full = Path(repo) / e["path"]
        tag = f"{e['mesh']} seed {e['seed']} {e['name']}"
        if not full.is_file():
            out.append(f"{tag}: network file missing: {e['path']}")
        elif sha256_of(full) != e["sha256"]:
            out.append(f"{tag}: sha256 changed since the list was written: {e['path']}")
    return out


def summary(path: Path) -> Dict[str, Dict[str, int]]:
    """Per mesh: how many networks are usable and how many are not."""
    out: Dict[str, Dict[str, int]] = {}
    for e in read(path)["entries"]:
        row = out.setdefault(e["mesh"], {"usable": 0, "unusable": 0})
        row["usable" if e["usable"] else "unusable"] += 1
    return out


def require(path: Path, mesh: str, seed: int, name: Optional[str] = None, repo: Path = REPO) -> Optional[dict]:
    """The usable entry for this network. None when there is no list (the parent predates the rule).
    NotUsable (with the reason in the message) when the network is unusable, missing from the list, or its file changed.
    ValueError when the list is invalid or the mesh and seed match several networks and no name is given."""
    path = Path(path)
    if not path.is_file():
        return None
    obj = read(path)
    matches = [e for e in obj["entries"]
               if e["mesh"] == mesh and e["seed"] == int(seed) and (name is None or e["name"] == name)]
    label = f"mesh {mesh} seed {seed}" + (f" name {name}" if name else "")
    if not matches:
        raise NotUsable(f"no entry for {label} in {path.name}: the list does not cover it")
    if len(matches) > 1:
        raise ValueError(f"several networks for {label} in {path.name}: give --name")
    e = matches[0]
    who = f"network {e['name']} ({label})"
    if not e["usable"]:
        raise NotUsable(f"{who} is NOT usable: {e['reason']}")
    full = Path(repo) / e["path"]
    if not full.is_file():
        raise NotUsable(f"{who} is NOT usable: network file missing: {e['path']}")
    if sha256_of(full) != e["sha256"]:
        raise NotUsable(f"{who} is NOT usable: sha256 changed since the list was written: {e['path']}")
    return e


def main(argv: Optional[List[str]] = None, repo: Path = REPO) -> int:
    ap = argparse.ArgumentParser(description="Check, list or require the usable networks of a run "
                                             "(exit 0 ok; check/list 1 bad; require 4 not usable, 1 no list, 2 invalid).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="validate the file and its recorded files")
    c.add_argument("file", type=Path)
    c.add_argument("--repo", type=Path, default=repo)
    ls = sub.add_parser("list", help="a table of the networks and the counts per mesh")
    ls.add_argument("file", type=Path)
    r = sub.add_parser("require", help="exit 0 when the network is usable")
    r.add_argument("file", type=Path)
    r.add_argument("--mesh", required=True)
    r.add_argument("--seed", required=True, type=int)
    r.add_argument("--name", default=None)
    r.add_argument("--repo", type=Path, default=repo)
    a = ap.parse_args(argv)

    if a.cmd == "require":
        try:
            e = require(a.file, a.mesh, a.seed, a.name, a.repo)
        except NotUsable as err:
            print(f"NOT USABLE: {err}")
            return 4
        except ValueError as err:
            print(f"invalid: {err}")
            return 2
        if e is None:
            print(f"no list (parent predates the rule): {a.file}")
            return 1
        print(f"USABLE: {e['name']} (mesh {a.mesh}, seed {a.seed}, hidden share {e['share_pct']:.3f} %)")
        return 0

    try:
        obj = read(a.file)
    except FileNotFoundError:
        print(f"missing: {a.file}")
        return 1
    except ValueError as err:
        print(f"invalid: {err}")
        return 1

    if a.cmd == "check":
        stale = check_files(obj, a.repo)
        if stale:
            print("stale: " + "; ".join(stale))
            return 1
        n_ok = sum(1 for e in obj["entries"] if e["usable"])
        print(f"valid: {len(obj['entries'])} entries, {n_ok} usable, {len(obj['entries']) - n_ok} unusable")
        return 0

    print(f"{'mesh':<12} {'seed':>6}  {'name':<24} {'share %':>9}  {'usable':<7} reason")
    for e in obj["entries"]:
        reason = "" if e["usable"] else e["reason"]
        print(f"{e['mesh']:<12} {e['seed']:>6}  {e['name']:<24} {e['share_pct']:>9.3f}  "
              f"{'yes' if e['usable'] else 'no':<7} {reason}")
    for mesh, row in summary(a.file).items():
        print(f"{mesh}: {row['usable']} usable, {row['unusable']} unusable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
