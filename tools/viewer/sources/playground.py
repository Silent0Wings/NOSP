"""
Playground ideas (playground/NN_*/): load / quick / full, read back from the
flow's own verdict.json, state.json and stage folders (PLAYGROUND_RULES.md).
A quick verdict is labelled "smoke, not a verdict" (rule 5).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from . import Action, Check, Item, JobSpec, Report, Result, StageRow, Visual

STATUS = {"PASS": "good", "FAIL": "bad", "INCOMPLETE": "incomplete", "NOT_IMPLEMENTED": "incomplete",
          "ERROR": "error"}


class Playground:
    id = "playground"
    label = "Playground ideas"

    def __init__(self, repo: Path):
        self.repo = Path(repo)
        self.root = self.repo / "playground"
        self.output = self.root / "_output"
        self.runs = self.repo / "build" / "viewer_runs" / "playground"

    def _ideas(self) -> List[Path]:
        # compare_all.py's rule: directories whose names start with two digits.
        if not self.root.is_dir():
            return []
        return sorted(p for p in self.root.iterdir() if p.is_dir() and p.name[:2].isdigit())

    def discover(self) -> List[Item]:
        items = []
        for idea in self._ideas():
            title = idea.name
            readme = idea / "README.md"
            if readme.is_file():
                for line in readme.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.startswith("# "):
                        title = line[2:].strip()
                        break
            items.append(Item(key=f"playground:{idea.name}", title=title, group="Playground",
                              summary=f"playground/{idea.name}", order=int(idea.name[:2]),
                              meta={"idea": str(idea)}))
        return items

    def _state(self, idea: str, mode: str) -> Optional[dict]:
        f = self.output / idea / mode / "state.json"
        try:
            return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
        except ValueError:
            return None

    def actions(self, item: Item) -> List[Action]:
        idea = Path(item.meta["idea"]).name
        st = self._state(idea, "full")
        est = None
        if st and st.get("stages"):
            secs = [s.get("seconds") for s in st["stages"].values()]
            est = float(sum(s for s in secs if isinstance(s, (int, float)))) if all(
                isinstance(s, (int, float)) for s in secs) else None
        label = (f"Full run (estimate {est / 60:.0f} min from the last full run)" if est is not None
                 else "Full run (estimate unknown; can be ~1 h)")
        return [Action("load", "Reload result", queued=False), Action("run_quick", "Quick run (smoke)"),
                Action("run_full", label, needs_confirm=True, est_seconds=est)]

    def command(self, item: Item, action: str) -> JobSpec:
        idea = Path(item.meta["idea"])
        if action not in ("run_quick", "run_full"):
            raise KeyError(action)
        quick = action == "run_quick"
        return JobSpec(["cmd", "/c", str(idea / "run_all.bat"), *(["--quick"] if quick else [])], idea,
                       self.runs / idea.name, "quick.log" if quick else "full.log")

    def _verdict(self, idea: str):
        for mode in ("full", "quick"):
            f = self.output / idea / mode / "verdict.json"
            if f.is_file():
                try:
                    return mode, json.loads(f.read_text(encoding="utf-8"))
                except ValueError:
                    return mode, None
        return None, None

    def collect(self, item: Item) -> Result:
        idea = Path(item.meta["idea"]).name
        mode, v = self._verdict(idea)
        res = Result(status="not_run", kind="playground")
        if mode is None:
            return res
        if v is None:
            res.status, res.why = "error", f"_output/{idea}/{mode}/verdict.json is not valid JSON"
            return res
        mdir = self.output / idea / mode
        res.variant = "full" if mode == "full" else "quick (smoke, not a verdict)"
        res.status = STATUS.get(str(v.get("verdict")), "error")
        res.gate, res.why = v.get("gate"), str(v.get("detail") or "")
        res.metrics = dict(v.get("key_metrics") or {})
        res.ran_utc = v.get("finished_utc")
        if v.get("total"):
            ok = v.get("passed") == v.get("total")
            res.checks.append(Check(f"gate: {v.get('passed')}/{v.get('total')}", "pass" if ok else "fail"))
        # bat exit vs verdict exit (compare_all.py's mismatch check), for the viewer's own last run
        exitf = self.runs / idea / f"{mode}.log.exit"
        if exitf.is_file():
            bat = exitf.read_text(encoding="utf-8").strip()
            if bat.isdigit() and v.get("exit_code") is not None and int(bat) != int(v["exit_code"]):
                res.checks.insert(0, Check("exit code", "fail", f"exit code mismatch: bat {bat} != verdict {v['exit_code']}"))
        st = self._state(idea, mode) or {}
        for name, s in (st.get("stages") or {}).items():
            res.timeline.append(StageRow(name, s.get("seconds"), True))
            res.checks.append(Check(f"stage {name}", "pass"))
        stage_dirs = sorted(p for p in mdir.iterdir() if p.is_dir() and p.name[:2].isdigit()) if mdir.is_dir() else []
        for sd in stage_dirs:
            res.visuals += [Visual(p, p.name, sd.name) for p in sorted(sd.rglob("*.png"))]
            res.reports += [Report(p, f"{sd.name}/{p.name}") for p in sorted(sd.glob("*.md"))]
            res.logs += sorted(sd.glob("*.log"))
        if v.get("report"):
            rp = (mdir / v["report"])
            if rp.is_file() and all(r.path != rp for r in res.reports):
                res.reports.insert(0, Report(rp, str(v["report"])))
        return res

    def fingerprint(self, item: Item) -> Optional[str]:
        mode, v = self._verdict(Path(item.meta["idea"]).name)
        if mode is None or v is None:
            return None
        return f"{mode}:{v.get('finished_utc')}:{v.get('exit_code')}"

    def allowed_roots(self) -> List[Path]:
        return [self.output, self.runs] + [p / "README.md" for p in self._ideas()]


def make_source(repo: Path) -> Playground:
    return Playground(repo)
