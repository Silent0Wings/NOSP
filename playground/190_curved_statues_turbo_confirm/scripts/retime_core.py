"""
Idea 190: pure helpers for the Turbo re-time of winner 183's timed flow (stdlib and numpy only; no subprocess, no GPU,
no tool, no powercfg). Tested by tests/test_retime_core.py.

The sample, stats and key-value readers MIRROR, without importing them, idea 179's run_flow.py (_read_samples,
_per_view_frame and _read_stats, lines 230-262; its F.median is the plain median) and idea 183's run_flow.py (_kv and
_lines). Idea 179 and idea 183 are frozen and their flow modules are heavy to import.
"""
from __future__ import annotations

import csv
import hashlib
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

WINNER_PREFIX = "_output/183_curved_occlusion_statues/full/"
_SRC_RE = re.compile(r"\{SRC\}/([^\s]+)")


def load_manifest(path: Path) -> Dict[str, str]:
    """Relative path (forward slashes, relative to winning_ideas/) -> sha256, from a `sha256  path` manifest."""
    out: Dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split(maxsplit=1)
        out[rel.strip()] = digest.strip()
    return out


def sha256_file(path: Path) -> str:
    """sha256 of a file, read in chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expand(args: Sequence[Any], repo: Path, src: Path, out: Optional[Path] = None,
           rows: Optional[Path] = None) -> List[str]:
    """Replace the tokens of a command. {REPO} and {SRC} are replaced inside each argument (also after `field=field:`
    or `stored_mask=mask:` prefixes); an argument equal to {OUT} or {ROWS} becomes the given path. Raises ValueError
    when {OUT} or {ROWS} is needed and not given."""
    res: List[str] = []
    for a in args:
        a = str(a)
        if a == "{OUT}":
            if out is None:
                raise ValueError("{OUT} is needed but no output path was given")
            res.append(str(out))
        elif a == "{ROWS}":
            if rows is None:
                raise ValueError("{ROWS} is needed but no rows path was given")
            res.append(str(rows))
        else:
            res.append(a.replace("{REPO}", str(repo)).replace("{SRC}", str(src)))
    return res


def input_files(args: Sequence[Any]) -> List[str]:
    """The {SRC}/... paths an argument list reads (the part after {SRC}/), from plain arguments and from arm specs.
    Each path once, in order of first use."""
    out: List[str] = []
    for a in args:
        for rel in _SRC_RE.findall(str(a)):
            if rel not in out:
                out.append(rel)
    return out


def arm_names(args: Sequence[Any]) -> List[str]:
    """The arm names of a command: the part before `=` of each value after `--arm`."""
    names: List[str] = []
    for i, a in enumerate(args[:-1]):
        if str(a) == "--arm":
            names.append(str(args[i + 1]).split("=", 1)[0])
    return names


def arg_value(args: Sequence[Any], flag: str) -> Optional[str]:
    """The value after `flag` in an argument list, or None when the flag is absent."""
    for i, a in enumerate(args[:-1]):
        if str(a) == flag:
            return str(args[i + 1])
    return None


def check_inputs(commands_doc: Dict[str, Any], manifest: Dict[str, str], src: Path, repo: Path) -> List[str]:
    """Problems with the frozen inputs (an empty list means fine). Every {SRC} input of every time, profile and shots
    command must exist under src and match its manifest entry (winning_ideas/_output/183.../full/<rel>); each
    distinct file is hashed once. Every mesh after --mesh must exist. The tool must exist, match tool_sha256_now and
    be listed in tool_sha256_in_183_verdict."""
    problems: List[str] = []
    entries: List[Dict[str, Any]] = []
    for section in ("time", "profile", "shots"):
        entries.extend(commands_doc.get(section, []))

    tool_rel = str(commands_doc.get("tool", ""))
    tool_path = Path(repo) / tool_rel
    if not tool_path.is_file():
        problems.append(f"tool missing: {tool_rel}")
    else:
        h = sha256_file(tool_path)
        if h != commands_doc.get("tool_sha256_now"):
            problems.append(f"tool changed: {tool_rel} (sha256 {h[:12]} is not the recorded one)")
        if h not in commands_doc.get("tool_sha256_in_183_verdict", []):
            problems.append(f"tool not in 183's verdict: {tool_rel}")

    seen_meshes: set = set()
    for e in entries:
        args = e.get("args", [])
        for i, a in enumerate(args[:-1]):
            if str(a) == "--mesh":
                mp = Path(str(args[i + 1]).replace("{REPO}", str(repo)))
                if str(mp) not in seen_meshes:
                    seen_meshes.add(str(mp))
                    if not mp.is_file():
                        problems.append(f"mesh missing: {mp}")

    cache: Dict[str, Optional[str]] = {}
    for e in entries:
        for rel in input_files(e.get("args", [])):
            if rel in cache:
                continue
            p = Path(src) / rel
            if not p.is_file():
                problems.append(f"missing: {rel}")
                cache[rel] = None
                continue
            h = sha256_file(p)
            cache[rel] = h
            expected = manifest.get(WINNER_PREFIX + rel)
            if expected is None:
                problems.append(f"not in the winner's manifest: {rel}")
            elif h != expected:
                problems.append(f"changed: {rel} (sha256 {h[:12]} is not the manifest's)")
    return problems


def with_rounds(args: Sequence[Any], warmup: int, repeats: int) -> List[str]:
    """A copy of the arguments with the values after --warmup and --repeats replaced (quick mode)."""
    out = [str(a) for a in args]
    for flag, val in (("--warmup", warmup), ("--repeats", repeats)):
        for i, a in enumerate(out[:-1]):
            if a == flag:
                out[i + 1] = str(int(val))
    return out


def select(entries: Sequence[Dict[str, Any]], meshes: Sequence[str],
           seeds: Optional[Sequence[int]] = None) -> List[Dict[str, Any]]:
    """The command entries of the given meshes (and seeds, when an entry has a seed), in their order."""
    mesh_set = set(meshes)
    seed_set = None if seeds is None else {int(s) for s in seeds}
    out = []
    for e in entries:
        if e.get("mesh") not in mesh_set:
            continue
        if seed_set is not None and "seed" in e and int(e["seed"]) not in seed_set:
            continue
        out.append(e)
    return out


def kv(line: str) -> Dict[str, str]:
    """`PREFIX key=value key=value` -> {key: value} (the first token is the prefix). Mirrors idea 183's _kv."""
    out: Dict[str, str] = {}
    for tok in line.split()[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def lines(text: str, prefix: str) -> List[str]:
    """The lines of a text that start with prefix. Mirrors idea 183's _lines."""
    return [ln for ln in text.splitlines() if ln.startswith(prefix)]


def read_samples(path: Path) -> Dict[str, Any]:
    """The meta lines, the per-arm lines and the timed rows of one tool samples CSV. Mirrors idea 179's _read_samples."""
    meta: Dict[str, str] = {}
    arms: Dict[str, Dict[str, str]] = {}
    body: List[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("# arm "):
            arms[line.split()[2]] = kv(line[2:])
        elif line.startswith("#"):
            if "=" in line:
                k, v = line[1:].split("=", 1)
                meta[k.strip()] = v.strip()
        else:
            body.append(line)
    return {"meta": meta, "arms": arms, "rows": list(csv.DictReader(body))}


def per_view_frame(rows: Sequence[Dict[str, str]]) -> Dict[str, Dict[str, float]]:
    """arm -> view -> the plain median over the timed rounds of the frame time (ns). Mirrors idea 179's _per_view_frame."""
    acc: Dict[str, Dict[str, List[float]]] = {}
    for r in rows:
        acc.setdefault(r["arm"], {}).setdefault(r["view"], []).append(float(r["frame_ns"]))
    return {arm: {v: float(statistics.median(vals)) for v, vals in views.items()} for arm, views in acc.items()}


def read_stats(path: Path) -> Dict[str, Dict[str, float]]:
    """arm -> the sums of the stats pass over the views of a run. Mirrors idea 179's _read_stats."""
    out: Dict[str, Dict[str, float]] = {}
    for row in csv.DictReader(Path(path).read_text(encoding="utf-8").splitlines()):
        a = out.setdefault(row["arm"], {k: 0.0 for k in row if k not in ("view", "arm")})
        for k in a:
            a[k] += float(row[k])
    return out


def _f(x: Any) -> Optional[float]:
    return None if x is None else float(x)


def compare_rows(turbo_cells: Dict[str, Dict[str, Any]], silent_meshes: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One row per mesh: the Turbo cell's worst-seed median and upper end beside 183's Silent value. turbo_cells maps a
    mesh to a gate cell (seed_cell output). silent_meshes maps a mesh to either a dict {worst_median, worst_hi} or a
    plain number (the median); a missing value is None."""
    names = list(turbo_cells) + [m for m in silent_meshes if m not in turbo_cells]
    rows: List[Dict[str, Any]] = []
    for m in names:
        cell = turbo_cells.get(m) or {}
        sv = silent_meshes.get(m)
        if isinstance(sv, dict):
            s_med, s_hi = sv.get("worst_median"), sv.get("worst_hi")
        elif sv is None:
            s_med, s_hi = None, None
        else:
            s_med, s_hi = sv, None
        rows.append({"mesh": m, "turbo_worst_median": _f(cell.get("worst_median")),
                     "turbo_worst_hi": _f(cell.get("worst_hi")),
                     "silent_worst_median": _f(s_med), "silent_worst_hi": _f(s_hi)})
    return rows


def _num(x: Any) -> str:
    return "n/a" if x is None else f"{float(x):.4f}"


def _pct_faster(median: Any) -> str:
    if median is None:
        return "n/a"
    return f"{(1.0 - float(median)) * 100.0:.1f} % faster"


def summary_md(data: Dict[str, Any]) -> str:
    """The gate summary in plain sentences. data keys (all optional): mode, verdict, reason, power_plan, gate_name,
    gate (gate_pass output), meshes (list of {mesh, triangles, cell, pass}), compare (compare_rows output), aa (per mesh
    A/A dict), reported_ratios (mesh -> label -> seed -> median), incomplete (list), screenshots (list of files)."""
    out: List[str] = []
    out.append(f"# Idea 190: winner 183 re-timed in Turbo ({data.get('mode', '?')} run)")
    out.append("")
    out.append(f"Verdict: {data.get('verdict', '?')}. {data.get('reason', '')}".rstrip())
    out.append(f"Power plan read by the flow: {data.get('power_plan') or 'not read'}.")
    out.append(f"Gate: {data.get('gate_name', '')}.")
    gate = data.get("gate")
    if gate:
        out.append(f"Meshes passing: {gate['passed']} of {gate['total']} (the gate needs {gate['at_least']}).")
    out.append("")
    out.append("## Turbo field against the whole-mesh draw, per mesh")
    out.append("")
    out.append("| mesh | triangles | Turbo worst-seed median (field / whole) | Turbo faster by | "
               "95 % upper end | mesh passes | Silent (183) faster by |")
    out.append("|---|---|---|---|---|---|---|")
    compare = {r["mesh"]: r for r in data.get("compare", [])}
    for m in data.get("meshes", []):
        name = m["mesh"]
        cell = m.get("cell") or {}
        c = compare.get(name, {})
        med = cell.get("worst_median")
        passed = m.get("pass")
        pass_txt = "yes" if passed is True else ("no" if passed is False else "-")
        tri = m.get("triangles")
        out.append(f"| {name} | {'?' if tri is None else tri} | {_num(med)} | {_pct_faster(med)} | "
                   f"{_num(cell.get('worst_hi'))} | {pass_txt} | {_pct_faster(c.get('silent_worst_median'))} |")
    out.append("")
    out.append("## A/A control (whole_b against whole)")
    out.append("")
    out.append("| mesh | ratio | error from 1 | half-width | ok |")
    out.append("|---|---|---|---|---|")
    for name, a in (data.get("aa") or {}).items():
        out.append(f"| {name} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | "
                   f"{'yes' if a['ok'] else 'no'} |")
    out.append("")
    out.append("## Reported, never gated: stored masks (median per seed)")
    out.append("")
    for name, labels in (data.get("reported_ratios") or {}).items():
        for label, per_seed in labels.items():
            vals = ", ".join(f"seed {s}: {float(v):.4f}" for s, v in per_seed.items())
            out.append(f"- {name}, {label}: {vals}")
    out.append("")
    out.append("## Incomplete reasons")
    out.append("")
    out.extend([f"- {r}" for r in (data.get("incomplete") or [])] or ["- none"])
    out.append("")
    out.append("## Screenshots (to be read before the result is accepted)")
    out.append("")
    out.extend([f"- {f}" for f in (data.get("screenshots") or [])] or ["- none"])
    out.append("")
    out.append("Holes (wrongly hidden parts) are reported only; they are never a criterion.")
    return "\n".join(out) + "\n"
