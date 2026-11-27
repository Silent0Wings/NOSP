"""
Idea 218: the arms of a timed run, read from configs/timed.json ("arms"), never written in the flow. Pure Python.

An arm entry: {"name", "kind" (the tool's arm kind), "file" (null, or the key of the file it reads: "atlas", "sine",
"exact_mask", "wide_mask"), "seeds" ("all" or "first"), "optional" (true: the arm is left out when its file does not
exist for a statue and seed), "role" (words for the report)}.

    check_arms(arms, pairs, gated)   the config is consistent (names unique, kinds known, the A/A twins and the gated
                                     arms present on every seed)
    arm_specs(arms, files, first)    the (name, "NAME=KIND[:FILE]") pairs of one tool call
    shot_arms(arms, names)           the arms of the screenshot call
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

FILE_KEYS = ("atlas", "sine", "exact_mask", "wide_mask")
# The tool's arm kinds this flow may name (cpp/src/nosp_x218_sine_field.cpp, ParseArm) and whether they read a file.
KINDS = {"whole": False, "whole_orig": False, "whole_mdi": False, "field": True, "field_nocache": True,
         "field_vs": True, "field_compute": True, "field_lru": True, "field_wide": True, "field_cpu": True,
         "mask": True, "sine": True, "sine_nocache": True}
KIND_FILES = {"field": "atlas", "field_nocache": "atlas", "field_vs": "atlas", "field_compute": "atlas",
              "field_lru": "atlas", "field_wide": "atlas", "field_cpu": "atlas", "sine": "sine", "sine_nocache": "sine"}


def check_arms(arms: Sequence[Dict[str, Any]], aa_pairs: Sequence[Dict[str, Any]], gated: Sequence[str]) -> None:
    """Raises ValueError when the arm list cannot give the gate its numbers."""
    names = [str(a.get("name", "")) for a in arms]
    if len(set(names)) != len(names) or "" in names:
        raise ValueError(f"arm names must be unique and not empty: {names}")
    by = {a["name"]: a for a in arms}
    for a in arms:
        kind = a.get("kind")
        if kind not in KINDS:
            raise ValueError(f"arm {a['name']}: unknown kind {kind!r}")
        file_key = a.get("file")
        if KINDS[kind] != (file_key is not None):
            raise ValueError(f"arm {a['name']}: kind {kind} {'needs' if KINDS[kind] else 'takes no'} file")
        if file_key is not None and file_key not in FILE_KEYS:
            raise ValueError(f"arm {a['name']}: unknown file key {file_key!r}")
        if kind in KIND_FILES and file_key != KIND_FILES[kind]:
            raise ValueError(f"arm {a['name']}: kind {kind} reads the {KIND_FILES[kind]} file, not {file_key}")
        if kind == "mask" and file_key not in ("exact_mask", "wide_mask"):
            raise ValueError(f"arm {a['name']}: a mask arm reads exact_mask or wide_mask")
        if a.get("seeds", "all") not in ("all", "first"):
            raise ValueError(f"arm {a['name']}: seeds is 'all' or 'first'")
    needed = list(gated) + [p[k] for p in aa_pairs for k in ("twin", "base")]
    for n in needed:
        if n not in by:
            raise ValueError(f"the arm list lacks {n}")
        if by[n].get("seeds", "all") != "all" or by[n].get("optional"):
            raise ValueError(f"arm {n} decides or controls the gate: it runs on every seed and is never optional")
    for p in aa_pairs:
        t, b = by[p["twin"]], by[p["base"]]
        if (t["kind"], t.get("file")) != (b["kind"], b.get("file")):
            raise ValueError(f"A/A pair {p['twin']} / {p['base']}: the twin is not the same arm")
    if "whole" not in by or by["whole"]["kind"] != "whole":
        raise ValueError("the baseline arm `whole` is missing")


def arm_specs(arms: Sequence[Dict[str, Any]], files: Dict[str, Optional[str]], first_seed: bool) -> List[Tuple[str, str]]:
    """The arms of one tool call as (name, spec). files: file key -> path, or None when that file does not exist for
    this statue and seed. An arm marked seeds 'first' is left out on the other seeds; an optional arm is left out when
    its file is None; a missing file of any other arm is an error."""
    out: List[Tuple[str, str]] = []
    for a in arms:
        if a.get("seeds", "all") == "first" and not first_seed:
            continue
        key = a.get("file")
        if key is None:
            out.append((a["name"], f"{a['name']}={a['kind']}"))
            continue
        path = files.get(key)
        if path is None:
            if a.get("optional"):
                continue
            raise ValueError(f"arm {a['name']}: no {key} file")
        out.append((a["name"], f"{a['name']}={a['kind']}:{path}"))
    return out


def shot_arms(arms: Sequence[Dict[str, Any]], names: Sequence[str]) -> List[Dict[str, Any]]:
    """The arm entries of the screenshot call, in the order of `names` (every name must be an arm)."""
    by = {a["name"]: a for a in arms}
    missing = [n for n in names if n not in by]
    if missing:
        raise ValueError(f"screenshot arms not in the arm list: {missing}")
    return [dict(by[n], seeds="all") for n in names]


def spec_args(specs: Sequence[Tuple[str, str]]) -> List[str]:
    """--arm SPEC pairs for the tool's command line."""
    out: List[str] = []
    for _, s in specs:
        out += ["--arm", s]
    return out
