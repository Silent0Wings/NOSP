#!/usr/bin/env python3
"""Draft and write the six bookkeeping entries for one finished idea run.

  python tools/runq/record_verdict.py <idea_folder> [--dry-run] [--mode full|quick] [--no-docs]

Reads (numbers come from these files only; a missing value is written "unknown"):
  playground/_output/<idea>/<mode>/verdict.json
  playground/_output/<idea>/<mode>/hardware_run.md      (VALID / INVALID header, the load samples)
  the summary named by verdict.json "report" (else <mode>/*/gate_summary.md)

Writes, in the styles already used there:
  1. .ignore/owner_decisions.md          the next numbered item ("Result, idea N (date): ...")
  2. doc/ideas/catalog.json              the idea's gate_note (result appended)
  3. .ignore/todo/todo.md                the idea's `run-...` entry ticked with a RESULT line
  4. the idea's plan (catalog "plans", else the README), section "Execution log": one line
  5. 02_VERDICTS.md                      one table row        } in both handoff copies
  6. 11_STATE_AT_STOP.md                 one note at the end  }
then runs tools/docs/build_idea_lineage.py and tools/docs/build_ideas_docs.py (both under --no-docs's switch) and
prints the commit title. It never runs git. The todo entry is the one line that is the entry itself (the backlog id
in bold or in code at the start of a checkbox line); when that cannot be told apart it stops and writes nothing.

Idempotent: each target is checked for an entry of the same idea, verdict and date (also the hand-written
ones), and nothing is added when one is there. --dry-run prints every entry and writes nothing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[2]
HOME_HANDOFF = Path(r"C:\Users\Gica\.claude\nosp_handoff_2026-11-15")
UNKNOWN = "unknown"


# ----------------------------------------------------------------------------------------------------------------
# small helpers

def fmt(v) -> str:
    """A number as written in the records: 4 decimals between 0.001 and 10 (0.9691, 1.0003), else 4 significant
    digits; integers as they are."""
    if v is None:
        return UNKNOWN
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return f"{v:.4f}" if 0.001 <= abs(v) < 10 else f"{v:.4g}"
    return str(v)


def parse_utc(s: Optional[str]) -> Optional[dt.datetime]:
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def local_date(utc: Optional[str], tz: Optional[dt.tzinfo] = None) -> str:
    """The run's date as the records write it: the local date of the finish time."""
    t = parse_utc(utc)
    if t is None:
        return UNKNOWN
    return t.astimezone(tz).date().isoformat() if tz is not None else t.astimezone().date().isoformat()


def ranges(nums: List[int]) -> str:
    """[7, 8, 9, 10, 15] -> '7-10, 15'."""
    out, nums = [], sorted(set(nums))
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ", ".join(out)


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def pct(v) -> str:
    """A load percentage as hardware_run.md writes it (27.9, 8)."""
    return UNKNOWN if v is None else f"{v:g}"


def span(vals: List[float], f=fmt) -> str:
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return UNKNOWN
    lo, hi = min(vals), max(vals)
    return f(lo) if f(lo) == f(hi) else f"{f(lo)}-{f(hi)}"


class TextFile:
    """A text file read and written with its own line endings (the records are CRLF)."""

    def __init__(self, path: Path):
        self.path = path
        self.exists = path.is_file()
        raw = ""
        if self.exists:
            with open(path, encoding="utf-8", newline="") as fh:
                raw = fh.read()
        self.eol = "\r\n" if raw.count("\r\n") >= max(1, raw.count("\n") - raw.count("\r\n")) else "\n"
        self.lines = raw.splitlines()
        self.trailing_eol = raw.endswith(("\n", "\r"))

    def text(self) -> str:
        s = self.eol.join(self.lines)
        return s + self.eol if (self.trailing_eol or self.lines) else s

    def write(self) -> None:
        with open(self.path, "w", encoding="utf-8", newline="") as fh:
            fh.write(self.text())


# ----------------------------------------------------------------------------------------------------------------
# reading the run

@dataclass
class Hardware:
    found: bool = False
    header: str = UNKNOWN          # text after "# Measured run: "
    valid: Optional[bool] = None
    limit: Optional[float] = None
    worst_sample: Optional[str] = None
    worst_value: Optional[float] = None
    worst_utc: Optional[str] = None
    worst_top: Optional[str] = None
    started: Optional[str] = None
    over: List[Tuple[str, float, str]] = field(default_factory=list)   # (sample, value, utc)


def parse_hardware(text: Optional[str]) -> Hardware:
    hw = Hardware()
    if not text:
        return hw
    hw.found = True
    m = re.search(r"^# Measured run: (.+)$", text, re.M)
    if m:
        hw.header = m.group(1).strip()
        hw.valid = hw.header.startswith("VALID")
    m = re.search(r"^- started (\S+?),", text, re.M)
    if m:
        hw.started = m.group(1)
    row = re.search(r"^\| P4 load \(during\) \|[^|]*\|(.*)\|\s*$", text, re.M)
    if row:
        lm = re.search(r"\(limit ([\d.]+) %", row.group(1))
        if lm:
            hw.limit = float(lm.group(1))
        wm = re.search(r"worst at ([^:]+): (.+?)\s*$", row.group(1))
        if wm:
            hw.worst_sample, hw.worst_top = wm.group(1).strip(), wm.group(2).strip()
    samples = re.findall(r"^\| ((?:during #\d+)|end|start|before) \| (\S+) \| ([\d.]+) % \|", text, re.M)
    for name, utc, val in samples:
        v = float(val)
        if hw.worst_sample and name == hw.worst_sample:
            hw.worst_value, hw.worst_utc = v, utc
        if hw.limit is not None and v > hw.limit:
            hw.over.append((name, v, utc))
    if hw.worst_value is None and samples and hw.worst_sample is None:
        name, utc, val = max(samples, key=lambda s: float(s[2]))
        hw.worst_sample, hw.worst_value, hw.worst_utc = name, float(val), utc
    return hw


def stage_at(utc: str, stages: List[dict], started: Optional[str]) -> Optional[str]:
    """The flow stage that was running at a load sample: the first stage that finished after it (stages that
    finished before the run started were resumed, not run, and are left out)."""
    t, t0 = parse_utc(utc), parse_utc(started)
    if t is None:
        return None
    for st in stages:
        f = parse_utc(st.get("finished_utc"))
        if f is None or (t0 is not None and f < t0):
            continue
        if f >= t:
            return st.get("name")
    return None


@dataclass
class Run:
    idea: str
    num: str
    mode: str
    verdict: dict
    hw: Hardware
    summary_rel: Optional[str]
    decision: Optional[str]
    date: str

    @property
    def word(self) -> str:
        return str(self.verdict.get("verdict") or UNKNOWN)

    @property
    def label(self) -> str:
        p, t = self.verdict.get("passed"), self.verdict.get("total")
        lab = self.word
        if p is not None and t is not None:
            lab += f" {p}/{t}"
        detail = str(self.verdict.get("detail") or "")
        if self.word == "INCOMPLETE" and detail.startswith("BLOCKED"):
            lab += ", BLOCKED"
        return lab


def load_run(repo: Path, idea: str, mode: str = "full", tz: Optional[dt.tzinfo] = None) -> Run:
    out = repo / "playground" / "_output" / idea / mode
    vpath = out / "verdict.json"
    if not vpath.is_file():
        raise FileNotFoundError(f"no verdict.json at {vpath}")
    verdict = json.loads(vpath.read_text(encoding="utf-8"))
    hpath = out / "hardware_run.md"
    hw = parse_hardware(hpath.read_text(encoding="utf-8") if hpath.is_file() else None)
    summary = None
    rep = verdict.get("report")
    if rep and (out / rep).is_file():
        summary = out / rep
    else:
        cands = sorted(out.glob("*/gate_summary.md")) or sorted(out.glob("*summary*/*.md"))
        summary = cands[0] if cands else None
    decision = None
    if summary is not None:
        m = re.search(r"^Decision: (.+)$", summary.read_text(encoding="utf-8"), re.M)
        decision = m.group(1).strip() if m else None
    num = idea.split("_", 1)[0]
    return Run(idea, num, mode, verdict, hw,
               summary.relative_to(repo).as_posix() if summary is not None else None,
               decision, local_date(verdict.get("finished_utc"), tz))


# ----------------------------------------------------------------------------------------------------------------
# the plain sentences, from the files only

def criteria(verdict: dict) -> List[str]:
    """Criterion names from the detail ('every tier must satisfy a < 1 and b < 1: 3/3 pass')."""
    m = re.search(r"must satisfy (.+?):\s*\d+/\d+", str(verdict.get("detail") or ""))
    if not m:
        return []
    names = []
    for part in m.group(1).split(" and "):
        nm = re.match(r"\s*([A-Za-z0-9_]+)\s*[<>=!]", part)
        if nm:
            names.append(nm.group(1))
    return names


def metric_bases(verdict: dict, limit: int = 2) -> List[str]:
    """The gate's criterion names; when the detail does not name them (INCOMPLETE), the longest shared prefixes of
    the key metric names (e.g. median_ratio_vs_baseline from median_ratio_vs_baseline_T100k ..._T500k)."""
    crit = criteria(verdict)
    if crit:
        return crit
    km = verdict.get("key_metrics") or {}
    bases: List[str] = []
    covered = set()
    for k in km:
        if k in covered or k.startswith("aa_"):
            continue
        cut = [i for i, ch in enumerate(k) if ch == "_"]
        for i in reversed(cut):
            base = k[:i]
            group = [x for x in km if x.startswith(base + "_")]
            if len(group) >= 2:
                bases.append(base)
                covered.update(group)
                break
        if len(bases) >= limit:
            break
    return bases


def number_forms(run: Run, loose: bool = False) -> List[str]:
    """How a key metric of this run may be written in a record (4 decimals, 4 significant digits, 3 decimals;
    tables also use 2 decimals)."""
    out = []
    for v in list((run.verdict.get("key_metrics") or {}).values())[:4]:
        if isinstance(v, float):
            out += [f"{v:.4f}", f"{v:.4g}"] + ([f"{v:.2f}"] if loose and abs(v) >= 0.01 else [])
    return sorted(set(f for f in out if len(f.strip("-0.")) >= 2))


def same_run(text: str, run: Run, loose: bool = False) -> bool:
    """True when a record line carries this run's numbers (or the run has none to compare); a number counts
    only as a whole number, so 0.0007 does not match inside 0.0007107."""
    forms = number_forms(run, loose)
    return not forms or any(re.search(rf"(?<![\d.]){re.escape(f)}(?![\d])", text) for f in forms)


def result_text(run: Run) -> str:
    if run.word in ("PASS", "FAIL"):
        return run.label
    d = detail_head(run)
    if "BLOCKED" in run.label and d.startswith("BLOCKED: "):
        d = d[len("BLOCKED: "):]
    return f"{run.label} ({d})"


def units_of(km: Dict[str, object], name: str) -> List[Tuple[str, object]]:
    return [(k[len(name) + 1:], v) for k, v in km.items() if k.startswith(name + "_")]


def metrics_text(run: Run, short: bool = False) -> str:
    km = run.verdict.get("key_metrics") or {}
    if not km:
        return "numbers " + UNKNOWN
    crit = metric_bases(run.verdict)
    parts = []
    shown = set()
    for i, c in enumerate(crit):
        us = units_of(km, c)
        if not us:
            continue
        shown.update(f"{c}_{u}" for u, _ in us)
        if short:
            if i == 0:
                parts.append(" / ".join(fmt(v) for _, v in us) + f" ({c}, " + " / ".join(u for u, _ in us) + ")")
            continue
        parts.append(f"{c} " + ", ".join(f"{fmt(v)} at {u}" for u, v in us))
    aa_r = [v for k, v in km.items() if k.startswith("aa_pooled_ratio_")]
    aa_h = [v for k, v in km.items() if k.startswith("aa_pooled_half_width_")]
    if aa_r and not short:
        parts.append(f"pooled A/A ratio {span(aa_r)}" + (f", half-width {span(aa_h)}" if aa_h else ""))
    if not parts:
        rest = [(k, v) for k, v in km.items() if k not in shown][:6]
        parts.append(", ".join(f"{k} {fmt(v)}" for k, v in rest))
    return "; ".join(parts)


def hardware_text(run: Run, short: bool = False) -> str:
    hw = run.hw
    if not hw.found:
        return "hardware record " + UNKNOWN
    if hw.valid:
        return "hardware record VALID"
    head = hw.header if not short else ("INVALID" if hw.header.startswith("INVALID") else hw.header)
    bits = []
    stages = (run.verdict.get("provenance") or {}).get("stages") or []
    if hw.over:
        nums = [int(n.split("#")[1]) for n, _, _ in hw.over if "#" in n]
        others = [n for n, _, _ in hw.over if "#" not in n]
        where = sorted({s for s in (stage_at(u, stages, hw.started) for _, _, u in hw.over) if s},
                       key=lambda s: [x.get("name") for x in stages].index(s))
        names = ", ".join(([f"#{ranges(nums)}"] if nums else []) + others)
        bits.append(f"load samples {names} over the {pct(hw.limit)} % limit ({span([v for _, v, _ in hw.over], pct)} %"
                    + (f", during stage {', '.join(where)}" if where else "") + ")")
    if hw.worst_sample and not short:
        bits.append(f"worst sample {hw.worst_sample} {pct(hw.worst_value)} %"
                    + (f" at {hw.worst_utc}" if hw.worst_utc else "") + (f": {hw.worst_top}" if hw.worst_top else ""))
    return f"hardware record {head}" + (" (" + "; ".join(bits) + ")" if bits else "")


def detail_head(run: Run) -> str:
    d = str(run.verdict.get("detail") or "").split(";")[0].strip()
    return d or UNKNOWN


def short_name(idea: str) -> str:
    rest = idea.split("_", 1)[1] if "_" in idea else idea
    return f"{idea.split('_', 1)[0]} {rest.replace('_', ' ')}"


# ----------------------------------------------------------------------------------------------------------------
# the six targets; each returns (status, entry) and edits its TextFile / catalog in memory

ITEM_RE = re.compile(r"^(\d+)\. ")


class AmbiguousEntry(RuntimeError):
    """The todo entry of an idea cannot be told apart from lines that only mention its id; nothing is written."""


def owner_item(run: Run, f: TextFile) -> Tuple[str, str, int]:
    """Returns (status, entry, item number)."""
    pat = re.compile(rf"^(\d+)\. \*\*Result, idea {re.escape(run.num)}\b[^(]*\({re.escape(run.date)}\)")
    for ln in f.lines:
        m = pat.match(ln)
        if m and run.word in ln and same_run(ln, run):
            return "present", ln, int(m.group(1))
    nums = [(int(m.group(1)), i) for i, ln in enumerate(f.lines) for m in [ITEM_RE.match(ln)] if m]
    n = max(nums)[0] + 1 if nums else 1
    entry = (f"{n}. **Result, idea {run.num} ({run.date}): {run.label}.** {run.word} {run.date} ({run.mode} run): "
             f"{run.decision or detail_head(run)}. {metrics_text(run)}. {cap(hardware_text(run))}. "
             f"Files: `playground/_output/{run.idea}/{run.mode}/verdict.json`, `hardware_run.md`"
             + (f", `{run.summary_rel}`" if run.summary_rel else "") + ". Drafted by tools/runq/record_verdict.py "
             "from the files; the reading is the main session's.")
    if nums:
        _, at = max(nums)
        end = at
        while end + 1 < len(f.lines) and f.lines[end + 1].strip():
            end += 1
        f.lines[end + 1:end + 1] = ["", entry]
    else:
        f.lines += ["", entry]
    return "added", entry, n


JSON_STR = r'"(?:[^"\\]|\\.)*"'


def catalog_note(run: Run, f: TextFile, item: int) -> Tuple[str, str]:
    idx = next((i for i, ln in enumerate(f.lines) if re.match(rf'\s*\{{"id": "{re.escape(run.idea)}"', ln)), None)
    if idx is None:
        return "missing", f"no catalog entry for {run.idea}"
    line = f.lines[idx]
    m = re.search(rf'"gate_note": ({JSON_STR})', line)
    old = json.loads(m.group(1)) if m else ""
    if f"{run.word} {run.date}" in old and same_run(old, run):
        return "present", old
    add = (f"{run.word} {run.date} ({run.mode} run, {hardware_text(run, short=True)})"
           + (f", {run.verdict.get('passed')}/{run.verdict.get('total')}" if run.verdict.get("total") is not None else "")
           + f": {metrics_text(run)} (owner_decisions item {item})")
    new = f"{old.rstrip('. ')}; {add}." if old else f"{add}."
    ascii_only = "\\u" in line and not re.search(r"[^\x00-\x7f]", line)
    enc = json.dumps(new, ensure_ascii=ascii_only)
    if m:
        line = line[:m.start(1)] + enc + line[m.end(1):]
    else:
        k = line.rstrip().rstrip(",").rfind("}")
        line = line[:k] + f', "gate_note": {enc}' + line[k:]
    f.lines[idx] = line
    return "added", new


def catalog_entry(f: TextFile, idea: str) -> dict:
    for ln in f.lines:
        if re.match(rf'\s*\{{"id": "{re.escape(idea)}"', ln):
            try:
                return json.loads(ln.strip().rstrip(","))
            except ValueError:
                return {}
    return {}


TODO_RUN_RE = re.compile(r"^(\s*)- \[([ x])\] (.*?)`(run-[^`]+)`:?\s*(.*)$")
TODO_BOX_RE = re.compile(r"^(\s*)- \[([ x])\] ")


def own_entries(lines: List[str], backlog: List[str]) -> List[int]:
    """Checkbox lines that ARE the entry: the backlog id in bold or in code right at the start (after the box and an
    optional emoji). More than one such line is ambiguous and stops the run (AmbiguousEntry)."""
    found = sorted({i for i, ln in enumerate(lines) if TODO_BOX_RE.match(ln)
                    and any(re.match(rf"^\s*- \[[ x]\] (?:[^\w\s*`\[\]]+\s+)?(?:\*\*{re.escape(bid)}\*\*|`{re.escape(bid)}`)", ln)
                            for bid in backlog)})
    if len(found) > 1:
        raise AmbiguousEntry(f"{len(found)} entry lines start with the backlog id {', '.join(backlog)} (lines "
                             f"{', '.join(str(i + 1) for i in found)}); nothing written. Keep one entry line with the "
                             "id at its start and run again.")
    return found


def todo_tick(run: Run, f: TextFile, backlog: List[str], item: int) -> Tuple[str, str]:
    """Ticks the idea's `run-...` entry (under its backlog entry) with a RESULT line; when the backlog entry has
    no `run-...` child, the RESULT goes at the end of the backlog entry itself. The backlog entry is the line that
    starts with the id (own_entries); only when no line starts with it, a line that mentions it is used, and when
    several do, AmbiguousEntry stops the run."""
    parents = own_entries(f.lines, backlog)
    if not parents:
        mentions = [i for i, ln in enumerate(f.lines) if TODO_BOX_RE.match(ln)
                    and any(f"**{bid}**" in ln or f"`{bid}`" in ln for bid in backlog)]
        if len(mentions) > 1:
            raise AmbiguousEntry(f"the backlog id {', '.join(backlog)} is on {len(mentions)} checkbox lines (lines "
                                 f"{', '.join(str(i + 1) for i in mentions)}) and none of them starts with it; "
                                 "nothing written. Make one line the entry (the id at its start) and run again.")
        parents = mentions
    runs: List[int] = []
    for i in parents:
        ln = f.lines[i]
        if TODO_RUN_RE.match(ln):
            runs.append(i)
        ind = len(ln) - len(ln.lstrip())
        j = i + 1
        while j < len(f.lines) and (not f.lines[j].strip() or len(f.lines[j]) - len(f.lines[j].lstrip()) > ind):
            if TODO_RUN_RE.match(f.lines[j]):
                runs.append(j)
            j += 1
    if not runs and not parents:
        runs = [i for i, ln in enumerate(f.lines) if TODO_RUN_RE.match(ln) and f"playground/{run.idea}/" in ln]
    cands = runs or parents
    if not cands:
        return "missing", f"no todo entry found for {run.idea} (backlog {backlog})"
    for i in cands:
        ln = f.lines[i]
        if (f"RESULT {run.date}" in ln and run.word in ln and same_run(ln, run)) or (
                TODO_BOX_RE.match(ln).group(2) == "x" and "RESULT" in ln and run.word in ln
                and number_forms(run) and same_run(ln, run)):
            return "present", ln
    result = (f"RESULT {run.date}: **{result_text(run)}** ({hardware_text(run, short=True)}): "
              f"{metrics_text(run)}; owner_decisions item {item}.")
    if runs:
        i = next((c for c in runs if TODO_RUN_RE.match(f.lines[c]).group(2) == " "), runs[0])
        ind, _, pre, rid, rest = TODO_RUN_RE.match(f.lines[i]).groups()
        entry = f"{ind}- [x] {pre}`{rid}`: {result}" + (f" Was: {rest}" if rest else "")
    else:
        i = parents[0]
        entry = TODO_BOX_RE.sub(lambda m: f"{m.group(1)}- [x] ", f.lines[i], count=1).rstrip() + " " + result
    f.lines[i] = entry
    return "added", entry


def plan_path(repo: Path, run: Run, cat: dict) -> Optional[Path]:
    for p in cat.get("plans") or []:
        q = repo / ".ignore" / "implementation" / p
        if q.is_file():
            return q
    readme = repo / "playground" / run.idea / "README.md"
    if readme.is_file():
        m = re.search(r"\.ignore/implementation/(plan_[\w.-]+\.md)", readme.read_text(encoding="utf-8"))
        if m and (repo / ".ignore" / "implementation" / m.group(1)).is_file():
            return repo / ".ignore" / "implementation" / m.group(1)
    return None


def plan_log(run: Run, f: TextFile, item: int) -> Tuple[str, str]:
    hi = next((i for i, ln in enumerate(f.lines) if re.match(r"^#+ .*Execution log", ln, re.I)), None)
    if hi is None:
        start, end = len(f.lines), len(f.lines)
    else:
        level = len(f.lines[hi]) - len(f.lines[hi].lstrip("#"))
        end = hi + 1
        while end < len(f.lines) and not re.match(rf"^#{{1,{level}}} ", f.lines[end]):
            end += 1
        start = hi + 1
    seen = re.compile(rf"{re.escape(run.mode)} run:? \**{re.escape(run.word)}", re.I)
    for ln in f.lines[start:end]:
        if run.date in ln and seen.search(ln) and same_run(ln, run):
            return "present", ln
    entry = (f"- {run.date} (tools/runq/record_verdict.py): {run.mode} run {result_text(run)}: {metrics_text(run)}. "
             f"{cap(hardware_text(run))}. owner_decisions item {item}.")
    if hi is None:
        f.lines += ["", "## Execution log", "", entry]
    else:
        k = end
        while k > start and not f.lines[k - 1].strip():
            k -= 1
        f.lines[k:k] = [entry] if k > start else ["", entry]
    return "added", entry


def verdict_row(run: Run, f: TextFile, item: int) -> Tuple[str, str]:
    rows = [(i, ln) for i, ln in enumerate(f.lines) if ln.startswith("|")]
    for _, ln in rows:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 2 and re.match(rf"{re.escape(run.num)}\b", cells[0]):
            p, t = run.verdict.get("passed"), run.verdict.get("total")
            if (cells[1].startswith(run.word) and (t is None or f"{p}/{t}" in cells[1])
                    and same_run(ln, run, loose=True)):
                return "present", ln
    if not rows:
        return "missing", "no table in the file"
    first = rows[0][0]
    table_end = first
    while table_end + 1 < len(f.lines) and f.lines[table_end + 1].startswith("|"):
        table_end += 1
    best = None
    for i in range(first, table_end + 1):
        m = re.match(r"^\| (\d+)\b", f.lines[i])
        if m and int(m.group(1)) < int(run.num) and (best is None or int(m.group(1)) >= best[0]):
            best = (int(m.group(1)), i)
    at = best[1] if best else table_end
    km = run.verdict.get("key_metrics") or {}
    crit = metric_bases(run.verdict)
    us = units_of(km, crit[0]) if crit else []
    numbers = " / ".join(fmt(v) for _, v in us) if us else metrics_text(run, short=True)
    note = (f"{crit[0]} at " + " / ".join(u for u, _ in us)) if us else ""
    if run.word not in ("PASS", "FAIL"):
        note = f"{detail_head(run)}" + (f"; {note}" if note else "")
    row = (f"| {short_name(run.idea)} | {run.label} | {numbers} | {hardware_text(run, short=True)[len('hardware record '):]}"
           f" | {note} | {item} |")
    f.lines.insert(at + 1, row)
    return "added", row


def state_note(run: Run, f: TextFile, item: int) -> Tuple[str, str]:
    key = f"Idea {run.num}'s {run.mode} run ({run.date})"
    for ln in f.lines:
        if ln.startswith(key) and same_run(ln, run):
            return "present", ln
    entry = (f"{key}: {result_text(run)}; {metrics_text(run)}; {hardware_text(run, short=True)} "
             f"(owner_decisions item {item}).")
    while f.lines and not f.lines[-1].strip():
        f.lines.pop()
    f.lines += ["", entry]
    return "added", entry


# ----------------------------------------------------------------------------------------------------------------

def record(repo: Path, idea: str, mode: str = "full", handoffs: Optional[List[Path]] = None, dry_run: bool = False,
           tz: Optional[dt.tzinfo] = None) -> Tuple[List[Tuple[str, str, str]], Run, int]:
    """Builds every entry; writes the files unless dry_run. Returns ([(target, status, entry)], run, item)."""
    run = load_run(repo, idea, mode, tz)
    if handoffs is None:
        handoffs = [repo / ".ignore" / "context" / "handoff_2026-11-15", HOME_HANDOFF]
    results: List[Tuple[str, str, str]] = []
    dirty: List[TextFile] = []

    od = TextFile(repo / ".ignore" / "owner_decisions.md")
    st, entry, item = owner_item(run, od)
    results.append((str(od.path), st, entry))
    if st == "added":
        dirty.append(od)

    cat = TextFile(repo / "doc" / "ideas" / "catalog.json")
    st, entry = catalog_note(run, cat, item)
    results.append((str(cat.path), st, entry))
    if st == "added":
        dirty.append(cat)
    centry = catalog_entry(cat, idea)

    todo = TextFile(repo / ".ignore" / "todo" / "todo.md")
    st, entry = todo_tick(run, todo, list(centry.get("backlog") or []), item)
    results.append((str(todo.path), st, entry))
    if st == "added":
        dirty.append(todo)

    pp = plan_path(repo, run, centry)
    if pp is None:
        results.append(("plan", "missing", f"no plan file found for {idea}"))
    else:
        pf = TextFile(pp)
        st, entry = plan_log(run, pf, item)
        results.append((str(pp), st, entry))
        if st == "added":
            dirty.append(pf)

    for h in handoffs:
        for name, fn in (("02_VERDICTS.md", verdict_row), ("11_STATE_AT_STOP.md", state_note)):
            hf = TextFile(h / name)
            if not hf.exists:
                results.append((str(hf.path), "missing", "file not found"))
                continue
            st, entry = fn(run, hf, item)
            results.append((str(hf.path), st, entry))
            if st == "added":
                dirty.append(hf)

    if not dry_run:
        for tf in dirty:
            tf.write()
    return results, run, item


def commit_title(run: Run, item: int) -> str:
    return f"idea {run.num}: {run.mode} run {run.label} recorded (owner item {item})"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("idea", help="idea folder name, e.g. 136_occlusion_node_pruning_cap_usable")
    ap.add_argument("--dry-run", action="store_true", help="print the entries, write nothing")
    ap.add_argument("--mode", default="full", choices=["full", "quick"])
    ap.add_argument("--no-docs", action="store_true", help="do not run tools/docs/build_ideas_docs.py")
    ap.add_argument("--no-pictures-reason", metavar="WHY",
                    help="main session only: record despite unchecked or missing run pictures; written into pictures.json")
    ap.add_argument("--repo", type=Path, default=REPO)
    ap.add_argument("--handoff", type=Path, action="append", help="handoff folder (repeatable; default: both copies)")
    a = ap.parse_args(argv)
    idea = Path(a.idea).name
    if not a.dry_run:
        # owner rule 2026-11-21: a result whose pictures were not checked is not accepted (pictures.py)
        import pictures
        g = pictures.gate(a.repo, idea, a.mode, a.no_pictures_reason)
        print(g.text)
        if not g.ok:
            return 4
        if g.override_used:
            pictures.record_override(a.repo, idea, a.mode, a.no_pictures_reason)
    try:
        results, run, item = record(a.repo, idea, a.mode, a.handoff, a.dry_run)
    except FileNotFoundError as e:
        print(f"record_verdict: {e}")
        return 2
    except AmbiguousEntry as e:
        print(f"record_verdict: {e}")
        return 2
    added = 0
    for target, st, entry in results:
        verb = {"added": "would add" if a.dry_run else "added"}.get(st, st)
        print(f"[{verb}] {target}\n    {entry}\n")
        added += st == "added"
    if added and not a.dry_run and not a.no_docs:
        py = a.repo / "tools" / "training" / ".venv" / "Scripts" / "python.exe"
        for script in ("build_idea_lineage.py", "build_ideas_docs.py"):
            r = subprocess.run([str(py if py.is_file() else sys.executable), "-B",
                                str(a.repo / "tools" / "docs" / script)], cwd=a.repo)
            print(f"{script} exit {r.returncode}")
    print(f"{added} entr{'y' if added == 1 else 'ies'} {'to add' if a.dry_run else 'added'}; "
          f"{sum(s == 'missing' for _, s, _ in results)} target(s) missing")
    print(f"commit title: {commit_title(run, item)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
