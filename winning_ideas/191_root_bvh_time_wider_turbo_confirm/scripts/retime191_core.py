"""
Idea 191: pure helpers for the Turbo re-time of winner 81's timing sweep. Standard library only: no numpy, no tool, no
subprocess, no powercfg. Tested by tests/test_retime_core.py.

The manifest, hash and command-expansion helpers follow idea 190's retime_core, which mirrors idea 183's. The header
comparison and the exact counted-column comparison are new here.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

WINNER_PREFIX = "_output/81_root_bvh_time_wider/full/"
CODE_PREFIX = "81_root_bvh_time_wider/"
CODE_FILES = ("scripts/sweep_core.py", "scripts/run_flow.py", "configs/sweep.json")
HEADER_FLAGS = (("rays", "--rays"), ("warmup", "--warmup"), ("repeats", "--repeats"), ("bucket", "--bucket"),
                ("bins", "--bins"), ("ct", "--ct"), ("ci", "--ci"), ("order_seed", "--order-seed"))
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
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def token_path(token: str, repo: Path) -> Path:
    """A command or config path written with {REPO}, as a path on this machine."""
    return Path(str(token).replace("{REPO}", str(repo)))


def expand(args: Sequence[Any], repo: Path, src: Path, out: Optional[Path] = None) -> List[str]:
    """Replace the tokens of a command: {REPO} and {SRC} inside each argument; an argument equal to {OUT} becomes the
    given output path. Raises ValueError when {OUT} is needed and no path was given."""
    res: List[str] = []
    for a in args:
        a = str(a)
        if a == "{OUT}":
            if out is None:
                raise ValueError("{OUT} is needed but no output path was given")
            res.append(str(out))
        else:
            res.append(a.replace("{REPO}", str(repo)).replace("{SRC}", str(src)))
    return res


def with_repeats(args: Sequence[Any], repeats: int) -> List[str]:
    """A copy of the arguments with only the value after --repeats replaced (quick mode). Warm-up is not changed."""
    out = [str(a) for a in args]
    for i, a in enumerate(out[:-1]):
        if a == "--repeats":
            out[i + 1] = str(int(repeats))
    return out


def arg_value(args: Sequence[Any], flag: str) -> Optional[str]:
    for i, a in enumerate(args[:-1]):
        if str(a) == flag:
            return str(args[i + 1])
    return None


def input_files(args: Sequence[Any]) -> List[str]:
    """The {SRC}/... paths a command reads (the part after {SRC}/), each once, in order of first use."""
    out: List[str] = []
    for a in args:
        for rel in _SRC_RE.findall(str(a)):
            if rel not in out:
                out.append(rel)
    return out


def _pinned(label: str, path: Path, want: str) -> List[str]:
    if not path.is_file():
        return [f"{label} missing: {path.name}"]
    h = sha256_file(path)
    if h != want:
        return [f"{label} changed: {path.name} (sha256 {h[:12]} is not the pinned one)"]
    return []


def _in_verdict_provenance(src: Path, tool_rel: str, digest: str) -> bool:
    """True when 81's verdict.json (in the frozen folder) lists the tool's path and sha256 in its provenance binaries.
    Not a substring search: the path and the digest must be the same entry."""
    vf = Path(src) / "verdict.json"
    if not vf.is_file():
        return False
    verdict = json.loads(vf.read_text(encoding="utf-8"))
    bins = list((verdict.get("provenance") or {}).get("binaries", [])) + list(verdict.get("binaries", []))
    return any(b.get("path") == tool_rel and b.get("sha256") == digest for b in bins)


def check_inputs(doc: Mapping[str, Any], manifest: Mapping[str, str], src: Path, repo: Path,
                 quick: bool = False) -> List[str]:
    """Problems with the frozen inputs (an empty list means fine): the tool against its sha and 81's verdict; every
    mesh and every poses file against its pin; every frozen file of the run against the winner's manifest; every
    {SRC} input of every command listed as frozen; each command's arguments against its frozen header (repeats are
    not compared in quick mode)."""
    problems: List[str] = []
    src, repo = Path(src), Path(repo)
    tool = repo / str(doc["tool"])
    if not tool.is_file():
        problems.append(f"tool missing: {doc['tool']}")
    else:
        h = sha256_file(tool)
        if h != doc["tool_sha256_now"]:
            problems.append(f"tool changed: sha256 {h[:12]} is not the recorded one")
        if not _in_verdict_provenance(src, str(doc["tool"]), h):
            problems.append("tool sha256 is not in 81's verdict provenance (verdict.json is hash-checked below)")
    for mesh, info in doc["meshes"].items():
        problems += _pinned(f"mesh {mesh}", token_path(info["path"], repo), info["sha256"])
    for mesh, info in doc["poses"].items():
        problems += _pinned(f"poses {mesh}", token_path(info["path"], repo), info["sha256"])
    listed = list(doc["frozen_src_files"])
    for rel in listed:
        p = src / rel
        if not p.is_file():
            problems.append(f"missing: {rel}")
            continue
        h = sha256_file(p)
        want = manifest.get(WINNER_PREFIX + rel)
        if want is None:
            problems.append(f"not in the winner's manifest: {rel}")
        elif h != want:
            problems.append(f"changed: {rel} (sha256 {h[:12]} is not the manifest's)")
    for e in doc["time"]:
        for rel in input_files(e["args"]):
            if rel not in listed:
                problems.append(f"{e['key']}: input not listed as frozen: {rel}")
        for p in command_header_problems(e["args"], e["frozen_header"], skip=("repeats",) if quick else ()):
            problems.append(f"{e['key']}: {p}")
    return problems


def check_code(manifest: Mapping[str, str], playground_81: Path) -> List[str]:
    """The playground copies of 81's sweep_core.py, run_flow.py and configs/sweep.json against the winner's manifest.
    The flow imports these copies by path, so they must be the recorded files."""
    problems: List[str] = []
    for rel in CODE_FILES:
        p = Path(playground_81) / rel
        want = manifest.get(CODE_PREFIX + rel)
        if not p.is_file():
            problems.append(f"81's {rel} missing")
        elif want is None:
            problems.append(f"81's {rel} not in the winner's manifest")
        elif sha256_file(p) != want:
            problems.append(f"81's {rel} differs from the manifest")
    return problems


def parse_header(lines: Sequence[str]) -> Dict[str, str]:
    """The `key=value` tokens of the `# ` header lines of a tool output (first value wins)."""
    out: Dict[str, str] = {}
    for ln in lines:
        if ln.startswith("# "):
            for tok in ln[2:].split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    out.setdefault(k, v)
    return out


def command_header_problems(args: Sequence[Any], frozen_header: Sequence[str], skip: Sequence[str] = ()) -> List[str]:
    """Each flag of the command against the value in the frozen header (ct and ci compared as numbers)."""
    kv = parse_header(frozen_header)
    problems: List[str] = []
    for key, flag in HEADER_FLAGS:
        if key in skip:
            continue
        if key not in kv:
            problems.append(f"frozen header has no {key}")
            continue
        want = arg_value(args, flag)
        if want is None:
            problems.append(f"{flag} is missing")
        elif key in ("ct", "ci"):
            if float(want) != float(kv[key]):
                problems.append(f"{flag} {want} differs from the frozen {key}={kv[key]}")
        elif want != kv[key]:
            problems.append(f"{flag} {want} differs from the frozen {key}={kv[key]}")
    return problems


def counted_table(path: Path) -> Dict[Tuple[str, str], Tuple[str, str]]:
    """(view, arm) -> (composite, rejected) as the raw text of a timing.csv, after its `#` header lines."""
    body = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    out: Dict[Tuple[str, str], Tuple[str, str]] = {}
    for row in csv.DictReader(body):
        out[(row["view"], row["arm"])] = (row["composite"], row["rejected"])
    return out


def compare_counted(new_path: Path, frozen_path: Path) -> List[str]:
    """The counted columns (composite and rejected) of a new timing.csv against the frozen one, exact text equality,
    per view and arm. An empty list means they match."""
    new, frozen = counted_table(new_path), counted_table(frozen_path)
    problems: List[str] = []
    if set(new) != set(frozen):
        problems.append(f"rows differ: {len(new)} new, {len(frozen)} frozen")
    for key in sorted(frozen):
        if key in new and new[key] != frozen[key]:
            problems.append(f"view {key[0]} arm {key[1]}: {new[key]} differs from frozen {frozen[key]}")
    return problems


def projection(frozen_seconds: Mapping[str, float], quick_seconds: Mapping[str, float], quick_units: Sequence[str],
               warmup: int, quick_repeats: int, full_repeats: int, low: float = 0.8, high: float = 1.5) -> Dict[str, Any]:
    """The full run's minutes, projected from the quick run. Wall time per command is taken as proportional to
    warm-up plus repeats. The quick units' frozen seconds are scaled to the quick run's rounds; the ratio of the
    measured quick seconds to that prediction (the Turbo rate against the record) scales the whole frozen sweep."""
    units = list(quick_units)
    predicted_quick = sum(float(frozen_seconds[u]) for u in units) * (warmup + quick_repeats) / (warmup + full_repeats)
    measured_quick = sum(float(quick_seconds[u]) for u in units)
    if predicted_quick <= 0:
        raise ValueError("no frozen seconds for the quick units")
    ratio = measured_quick / predicted_quick
    full_seconds = sum(float(v) for v in frozen_seconds.values()) * ratio
    minutes = full_seconds / 60.0
    return {"minutes": minutes, "low": minutes * low, "high": minutes * high, "rate_ratio_turbo_to_record": ratio,
            "quick_units": units, "measured_quick_seconds": measured_quick, "predicted_quick_seconds": predicted_quick,
            "basis": ("81's frozen seconds per command, scaled by the Turbo rate of this quick run against the record "
                      "(wall time taken as proportional to warm-up plus repeats)")}


def refusal(proj: Mapping[str, Any], tool_sha_now: str, limit_minutes: float) -> Optional[str]:
    """Why the full run may not start on this projection, or None when it may."""
    if proj.get("tool_sha256") != tool_sha_now:
        return "the quick projection was made with another tool binary"
    if float(proj["minutes"]) > float(limit_minutes):
        return (f"the projected full run ({float(proj['minutes']):.0f} minutes) is above the limit of "
                f"{float(limit_minutes):.0f} minutes")
    return None


def _num(x: Any) -> str:
    return "n/a" if x is None else f"{float(x):.4f}"


def _faster(ratio: Any) -> str:
    return "n/a" if ratio is None else f"{(1.0 - float(ratio)) * 100.0:.1f} % faster"


def summary_md(data: Mapping[str, Any]) -> str:
    """The gate summary in plain sentences. data keys: mode, verdict, reason, power_plan, record_power_plan, gate_name,
    passed, total, rows (one per unit: unit, triangles, turbo_ratio, turbo_hi, turbo_pass, record_ratio, record_hi,
    fit_ms), aa (unit -> ratio, aa_abs_error, aa_halfwidth, ok), incomplete (list)."""
    out: List[str] = []
    out.append(f"# Idea 191: winner 81 re-timed in Turbo ({data.get('mode', '?')} run)")
    out.append("")
    out.append(f"Verdict: {data.get('verdict', '?')}. {data.get('reason', '')}".rstrip())
    out.append(f"Power plan read by the flow: {data.get('power_plan') or 'not read'}. "
               f"81's record was read in {data.get('record_power_plan', 'Performance')}.")
    out.append(f"Gate: {data.get('gate_name', '')}")
    if data.get("total") is not None:
        out.append(f"Units passing: {data.get('passed')} of {data.get('total')}.")
    out.append("")
    out.append("## Turbo against 81's record, per mesh")
    out.append("")
    out.append("| mesh | triangles | Turbo pick / SAH | Turbo faster by | Turbo 95 % upper end | mesh passes | "
               "record pick / SAH (Performance) | record 95 % upper end | kNN fit and predict per view, ms "
               "(81's record, Performance; reported, never gated) |")
    out.append("|---|---:|---:|---:|---:|---|---:|---:|---:|")
    for r in data.get("rows", []):
        passed = r.get("turbo_pass")
        pass_txt = "yes" if passed is True else ("no" if passed is False else "-")
        fit = r.get("fit_ms")
        out.append(f"| {r['unit']} | {r.get('triangles', '?')} | {_num(r.get('turbo_ratio'))} | "
                   f"{_faster(r.get('turbo_ratio'))} | {_num(r.get('turbo_hi'))} | {pass_txt} | "
                   f"{_num(r.get('record_ratio'))} | {_num(r.get('record_hi'))} | "
                   f"{'n/a' if fit is None else f'{float(fit):.4f}'} |")
    out.append("")
    out.append("## A/A control (sah_b against sah)")
    out.append("")
    out.append("| mesh | ratio | error from 1 | half-width | ok |")
    out.append("|---|---:|---:|---:|---|")
    for name, a in (data.get("aa") or {}).items():
        out.append(f"| {name} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | "
                   f"{'yes' if a['ok'] else 'no'} |")
    out.append("")
    out.append("## Incomplete reasons")
    out.append("")
    out.extend([f"- {r}" for r in (data.get("incomplete") or [])] or ["- none"])
    out.append("")
    out.append("Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.")
    return "\n".join(out) + "\n"
