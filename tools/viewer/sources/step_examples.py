"""
Step-player examples (build/examples/examples_manifest.json): verify, snapshot,
smoke and open-live, read back from the example's own verify log and snapshot.
The executable is always <build>/<row.rel_path>, never probed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from . import Action, Check, Item, JobSpec, Result, SourceUnavailable, Visual

_HEADER = re.compile(r"^verify (\S+): level (\d+) '(.*)', (\d+) steps x (\d+) invariants$")
_ROW = re.compile(r"^\s+(\d+) (.+?)\s+(ok|RED|n/a)(?:\s+(.*))?$")
_FAIL = re.compile(r"^FAIL invariant '(.*)' at level (\d+) step (\d+): (.*)$")
_NEVER = re.compile(r"^FAIL invariant '(.*)' never applicable in (\d+) steps over (\d+) levels$")
_OK = re.compile(r"^VERIFY OK \((\d+) steps, (\d+) checks: (\d+) pass, (\d+) red, (\d+) n/a, (\d+) level\(s\)\)$")
_FAILED = re.compile(r"^VERIFY FAILED: (\d+) red invariant\(s\) in (\d+) checks over (\d+) steps$")


def parse_verify_log(text: str) -> Dict:
    """Checks aggregated per (invariant, level), the final verdict line and the
    level-0 step count. Pure function (unit-tested on fixture logs)."""
    checks: Dict[tuple, Check] = {}
    level = 0
    step_count0: Optional[int] = None
    final = None
    metrics: Dict[str, float] = {}
    fail_lines: List[str] = []
    for line in text.splitlines():
        line = line.rstrip()
        m = _HEADER.match(line)
        if m:
            level = int(m.group(2))
            if level == 0 and step_count0 is None:
                step_count0 = int(m.group(4))
            continue
        m = _ROW.match(line)
        if m and not line.lstrip().startswith("step invariant"):
            step, name, tag, detail = int(m.group(1)), m.group(2).strip(), m.group(3), (m.group(4) or "")
            key = (name, level)
            c = checks.get(key)
            if c is None:
                c = checks[key] = Check(name=f"{name} (level {level})", status="n/a")
            if tag == "RED" and c.status != "fail":
                c.status, c.detail, c.where = "fail", detail, f"level {level} step {step}"
            elif tag == "ok" and c.status == "n/a":
                c.status = "pass"
            continue
        if _FAIL.match(line) or _NEVER.match(line):
            fail_lines.append(line)
            continue
        m = _OK.match(line)
        if m:
            final = "ok"
            for k, v in zip(("steps", "checks", "pass", "red", "n/a", "levels"), m.groups()):
                metrics[k] = int(v)
            continue
        m = _FAILED.match(line)
        if m:
            final = "failed"
            metrics.update({"red": int(m.group(1)), "checks": int(m.group(2)), "steps": int(m.group(3))})
    rows = sorted(checks.values(), key=lambda c: (c.status != "fail", c.name))
    return {"checks": rows, "final": final, "metrics": metrics, "step_count0": step_count0,
            "fail_lines": fail_lines}


class StepExamples:
    id = "step"
    label = "Step-player examples"

    def __init__(self, repo: Path):
        self.repo = Path(repo)
        self.build = self.repo / "build"
        self.manifest = self.build / "examples" / "examples_manifest.json"
        self.runs = self.build / "viewer_runs"

    # -- discovery -----------------------------------------------------------------
    def _rows(self) -> List[dict]:
        if not self.manifest.is_file():
            raise SourceUnavailable(f"{self.manifest} not found; configure the build first "
                                    f"(cmake --preset release)")
        try:
            data = json.loads(self.manifest.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise SourceUnavailable(f"{self.manifest} is not valid JSON: {exc}")
        if data.get("schema") != "nosp.examples.manifest":
            raise SourceUnavailable(f"{self.manifest}: unexpected schema {data.get('schema')!r}")
        return list(data.get("examples", []))

    def discover(self) -> List[Item]:
        return [Item(key=f"step:{r['target']}", title=r.get("title") or r["target"], group=r.get("category", ""),
                     summary=r.get("summary", ""), order=int(r.get("order", 0)), meta=r) for r in self._rows()]

    def actions(self, item: Item) -> List[Action]:
        r = item.meta
        out = []
        if r.get("verify"):
            out += [Action("verify", "Verify (all levels)"), Action("snapshot", "Snapshot")]
        elif r.get("smoke"):
            out.append(Action("smoke", "Smoke"))
        out.append(Action("open_live", "Open live", queued=False))
        return out

    def _dir(self, item: Item) -> Path:
        return self.runs / item.meta["target"]

    def _exe(self, item: Item) -> Path:
        return self.build / item.meta["rel_path"]

    def command(self, item: Item, action: str) -> JobSpec:
        exe, d = str(self._exe(item)), self._dir(item)
        if action == "verify":
            return JobSpec([exe, "--verify-all-levels"], self.repo, d, "verify.log")
        if action == "snapshot":
            steps = None
            log = d / "verify.log"
            if log.is_file():
                steps = parse_verify_log(log.read_text(encoding="utf-8", errors="replace"))["step_count0"]
            return JobSpec([exe, "--smoke", str(steps or 120), "--snapshot-dir", str(d)], self.repo, d, "snapshot.log")
        if action == "smoke":
            return JobSpec([exe, "--smoke", "30"], self.repo, d, "smoke.log")
        if action == "open_live":
            return JobSpec([exe], self.repo, d, "live.log")
        raise KeyError(action)

    # -- results -----------------------------------------------------------------
    @staticmethod
    def _exit(log: Path) -> Optional[str]:
        f = Path(str(log) + ".exit")
        return f.read_text(encoding="utf-8").strip() if f.is_file() else None

    def collect(self, item: Item) -> Result:
        d = self._dir(item)
        res = Result(status="not_run", kind="step")
        pngs = sorted(d.glob("*_step*.png"), key=lambda p: p.stat().st_mtime) if d.is_dir() else []
        if pngs:
            res.visuals = [Visual(pngs[-1], pngs[-1].name, "snapshot")]
            js = pngs[-1].with_suffix(".json")
            if js.is_file():
                try:
                    snap = json.loads(js.read_text(encoding="utf-8"))
                    res.narration = [n if isinstance(n, str) else str(n.get("text", n)) for n in snap.get("narration", [])]
                except ValueError:
                    pass
        if item.meta.get("verify"):
            log = d / "verify.log"
            if not log.is_file():
                return res
            res.logs = [log]
            parsed = parse_verify_log(log.read_text(encoding="utf-8", errors="replace"))
            res.checks, res.metrics = parsed["checks"], parsed["metrics"]
            code = self._exit(log)
            res.ran_utc = _mtime_utc(log)
            if parsed["final"] == "ok" and code == "0":
                res.status = "good"
            elif parsed["final"] == "failed" and code == "1":
                res.status = "bad"
                first = next((c for c in res.checks if c.status == "fail"), None)
                res.why = (f"'{first.name}' red at {first.where}: {first.detail}" if first
                           else (parsed["fail_lines"][0] if parsed["fail_lines"] else "verify failed"))
            else:
                res.status = "error"
                res.why = (f"exit {code}" if code not in (None, "0", "1") else
                           "the verify log has no final VERIFY line" if parsed["final"] is None else
                           f"verdict line '{parsed['final']}' disagrees with exit {code}")
            return res
        log = d / "smoke.log"
        if not log.is_file():
            return res
        res.logs, res.ran_utc = [log], _mtime_utc(log)
        code = self._exit(log)
        ok = "SMOKE OK" in log.read_text(encoding="utf-8", errors="replace")
        if code == "0" and ok:
            res.status, res.variant = "good", "unverified: no invariants, judge visually"
        else:
            res.status, res.why = "error", ("exit 0 but no SMOKE OK line" if code == "0" else f"exit {code}")
        return res

    def fingerprint(self, item: Item) -> Optional[str]:
        exe = self._exe(item)
        if not exe.is_file():
            return None
        st = exe.stat()
        log = self._dir(item) / ("verify.log" if item.meta.get("verify") else "smoke.log")
        return f"exe:{st.st_mtime_ns}:{st.st_size}|run:{log.stat().st_mtime_ns if log.is_file() else 0}"

    def allowed_roots(self) -> List[Path]:
        return [self.runs]


def _mtime_utc(p: Path) -> str:
    import datetime as _dt
    return _dt.datetime.fromtimestamp(p.stat().st_mtime, _dt.timezone.utc).isoformat(timespec="seconds")


def make_source(repo: Path) -> StepExamples:
    return StepExamples(repo)
