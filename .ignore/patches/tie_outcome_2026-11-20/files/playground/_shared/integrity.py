"""
Playground integrity check (plan_playground_integrity_check.md; rule 10).

Tells, per idea, whether a flow actually works and measures something,
independently of the verdict the flow wrote about itself. A flow must not
certify itself: this checker lives outside every idea folder, parses idea code
with `ast`, and runs idea code only (a) through `run_flow.py --describe-gate`
(prints the declared gate, runs no stage) and (b) as STUB flows in a scratch
copy (C3). It is called by every run_all.bat (static set, before the flow) and
by compare_all.py (full set).

  python integrity.py [IDEA ...] [--static] [--json] [--write-verdict] [--quick]

Checks (each OK / BROKEN / REVIEW / N/A, with file:line evidence):
  C1 no-fake-data           rule-9 patterns (shared with the playground_rule9_lint CTest)
                            over the flow's scripts AND the tools/ modules they import
                            (import_scan): a new hit in an imported module is BROKEN, a
                            hit listed in tests/lint/rule9_imported_baseline.txt is REVIEW
  C2 launcher              run_all.bat: no %errorlevel% inside a ( ) block; calls this
                            checker before the flow; returns the flow's exit code
  C3 exit-code-propagates   the launcher, run against stub flows, returns 0/1/3/4 as given
                            and 3 for a missing flow
  C4 verdict-matches-gate   decisions only via GateSpec.evaluate + ctx.decide_gate; the
                            spec quotes the declared gate's quantifier over its own unit
  C5 verdict-is-legitimate  the full verdict carries provenance that matches today's code
                            and binaries, ran no stage from older code, and (when the
                            gate is model-scored) names the predictions it scored.
                            imported_sha256 (the tools/ modules the flow imports): a
                            record that differs from today's is BROKEN; a verdict with
                            NO such record (written before it existed) is REVIEW, not
                            BROKEN. Resumed stages are not re-hashed against imports
                            (only flow/shared code is in the stage code_sha256).
                            Resumed stages (pipeline.py, owner item 70): OK when the
                            stage's code_sha256 is today's flow + all-shared hash; OK
                            ("scoped resume" note) when it is a resume_basis "scoped"
                            stage whose resume_sha256 equals today's flow + imported-
                            shared hash (pipeline.code_hashes); REVIEW naming the reason
                            for a resume_basis "cosmetic" stage (NOSP_COSMETIC_CHANGE,
                            the owner decides); anything else BROKEN.
  C6 verdict-is-not-trivial REVIEW (never BROKEN) when the baseline is undeclared or
                            nested in the model's choices, or the sample is small
  C7 stage-dirs-match-flow  REVIEW (never BROKEN) when _output/<idea>/<mode>/ holds a
                            folder that matches no stage of the current flow (stale output)

Static set (pre-run): C1, C2, C4. Exit 0 when nothing is BROKEN, else 1.
--write-verdict (pre-run use): a BROKEN idea gets verdict.json = ERROR naming the
reason (the previous verdict.json is archived as verdict.superseded-<utc>.json).
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

SHARED = Path(__file__).resolve().parent
sys.path.insert(0, str(SHARED))

import flow_common as fc  # noqa: E402
import gate_spec as gs  # noqa: E402
import import_scan as scan  # noqa: E402
import rule9_patterns as r9  # noqa: E402
from pipeline import code_hashes  # noqa: E402

# Grandfathered rule-9 hits in imported tools/ modules (shared with the rule-9 lint test).
IMPORTED_BASELINE = Path("tests") / "lint" / "rule9_imported_baseline.txt"

PLAYGROUND = SHARED.parent
# Where verdicts are read from; the self-test points this at a scratch tree.
OUTPUT = fc.OUTPUT
CHECKS = ("no-fake-data", "launcher", "exit-code-propagates", "verdict-matches-gate",
          "verdict-is-legitimate", "verdict-is-not-trivial", "stage-dirs-match-flow")
STATIC = ("no-fake-data", "launcher", "verdict-matches-gate")
DECIDED = ("PASS", "FAIL", "NO_DIFFERENCE")


@dataclass(frozen=True)
class CheckResult:
    check: str
    status: str          # OK | BROKEN | REVIEW | N/A
    reason: str = ""
    evidence: str = ""   # file:line

    def text(self) -> str:
        return self.status + (f": {self.reason}" if self.reason else "")


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(fc.REPO).as_posix()
    except ValueError:
        return str(path)


def ideas(root: Path = PLAYGROUND) -> List[Path]:
    return sorted(d for d in root.iterdir() if d.is_dir() and d.name[:2].isdigit())


def _scripts(idea: Path) -> List[Path]:
    return sorted(p for p in (idea / "scripts").rglob("*.py") if "__pycache__" not in p.parts)


# -- C1 ---------------------------------------------------------------------------
def _imported_rule9(files: List[Path]):
    """(new, grandfathered) rule-9 hits in the tools/ modules `files` import. Same
    grandfathering as the rule-9 lint: each baseline row absorbs one matching hit."""
    hits = [v for v in r9.check_files(scan.imported_modules(files, fc.REPO))
            if v.rule not in r9.WARNING_RULES]
    budget = scan.read_baseline(fc.REPO / IMPORTED_BASELINE)
    new, old = [], []
    for v in sorted(hits, key=lambda x: (str(x.path), x.line)):
        key = scan.baseline_key(v, fc.REPO)
        if budget[key] > 0:
            budget[key] -= 1
            old.append(v)
        else:
            new.append(v)
    return new, old


def check_no_fake_data(idea: Path) -> CheckResult:
    files = _scripts(idea)
    if not files:
        return CheckResult("no-fake-data", "N/A", "no scripts yet")
    try:
        found = r9.check_files(files)
        shared = sorted(SHARED.glob("*.py"))
        found += [v for v in r9.decorative_check(files + shared) if v.path in files]
        new, old = _imported_rule9(files)
    except SyntaxError as exc:
        return CheckResult("no-fake-data", "BROKEN", f"cannot verify: {exc.msg}",
                           f"{_rel(Path(exc.filename or ''))}:{exc.lineno}")
    if found:
        v = found[0]
        rules = ", ".join(sorted({x.rule for x in found}))
        return CheckResult("no-fake-data", "BROKEN", f"{rules} ({len(found)} hit(s)): {v.snippet}",
                           f"{_rel(v.path)}:{v.line}")
    if new:
        v = new[0]
        return CheckResult("no-fake-data", "BROKEN",
                           f"{v.rule} in an imported tools module, not in the rule-9 baseline "
                           f"({len(new)} hit(s)): {v.snippet}", f"{_rel(v.path)}:{v.line}")
    if old:
        v = old[0]
        return CheckResult("no-fake-data", "REVIEW",
                           f"{len(old)} grandfathered rule-9 hit(s) in imported tools module(s): "
                           f"{v.snippet}", f"{_rel(v.path)}:{v.line}")
    return CheckResult("no-fake-data", "OK")


# -- C2 ---------------------------------------------------------------------------
_RUN_FLOW = re.compile(r"scripts\\run_flow\.py", re.I)
_CHECKER = re.compile(r"check_integrity\.bat", re.I)


def check_launcher(idea: Path) -> CheckResult:
    bat = idea / "run_all.bat"
    if not bat.is_file():
        return CheckResult("launcher", "BROKEN", "run_all.bat is missing", _rel(idea))
    lines = bat.read_text(encoding="utf-8", errors="replace").splitlines()
    depth = 0
    checker_line = flow_line = None
    for i, raw in enumerate(lines, 1):
        line = raw.strip()
        low = line.lower()
        if low.startswith("rem") or low.startswith("::"):
            continue
        if depth > 0 and "%errorlevel%" in low:
            return CheckResult("launcher", "BROKEN",
                               "%errorlevel% inside a ( ) block expands at parse time "
                               "(returns 0 on FAIL); use the goto :stub form", f"{_rel(bat)}:{i}")
        depth += line.count("(") - line.count(")")
        depth = max(depth, 0)
        if _CHECKER.search(line) and checker_line is None:
            checker_line = i
        if _RUN_FLOW.search(line) and not low.startswith("if ") and flow_line is None:
            flow_line = i
            nxt = next((l.strip().lower() for l in lines[i:] if l.strip()), "")
            if nxt != "exit /b %errorlevel%":
                return CheckResult("launcher", "BROKEN",
                                   "the flow line is not followed by 'exit /b %errorlevel%'",
                                   f"{_rel(bat)}:{i}")
    if checker_line is None:
        return CheckResult("launcher", "BROKEN", "does not call check_integrity.bat", _rel(bat))
    if flow_line is not None and checker_line > flow_line:
        return CheckResult("launcher", "BROKEN", "calls check_integrity.bat after the flow",
                           f"{_rel(bat)}:{checker_line}")
    return CheckResult("launcher", "OK")


# -- C3 ---------------------------------------------------------------------------
_STUB_ENV = ('@echo off\r\nset "NOSP_ROOT=%~dp0.."\r\nset "NOSP_PY={py}"\r\n'
             'set "NOSP_BIN=%~dp0..\\bin"\r\nexit /b 0\r\n')
_STUB_FLOW = "import os, sys\nsys.exit(int(os.environ['NOSP_STUB_EXIT']))\n"
_STUB_VERDICT = "import sys\nsys.exit(3)\n"


def check_exit_code_propagates(idea: Path, scratch_root: Optional[Path] = None) -> CheckResult:
    bat = idea / "run_all.bat"
    if not bat.is_file():
        return CheckResult("exit-code-propagates", "BROKEN", "run_all.bat is missing")
    scratch = (scratch_root or PLAYGROUND / "_cache" / "integrity") / f"c3_{idea.name}"
    shutil.rmtree(scratch, ignore_errors=True)
    try:
        (scratch / "_shared").mkdir(parents=True)
        (scratch / "idea" / "scripts").mkdir(parents=True)
        (scratch / "_shared" / "env.bat").write_text(_STUB_ENV.format(py=sys.executable),
                                                       encoding="utf-8")
        (scratch / "_shared" / "stub_verdict.py").write_text(_STUB_VERDICT, encoding="utf-8")
        (scratch / "check_integrity.bat").write_text("@echo off\r\nexit /b 0\r\n", encoding="utf-8")
        shutil.copyfile(bat, scratch / "idea" / "run_all.bat")
        flow = scratch / "idea" / "scripts" / "run_flow.py"
        flow.write_text(_STUB_FLOW, encoding="utf-8")
        launcher = str(scratch / "idea" / "run_all.bat")
        for want in (0, 1, 3, 4):
            env = {**os.environ, "NOSP_STUB_EXIT": str(want)}
            got = subprocess.run(["cmd", "/c", launcher], env=env, capture_output=True,
                                 timeout=60).returncode
            if got != want:
                return CheckResult("exit-code-propagates", "BROKEN",
                                   f"stub flow exited {want}, run_all.bat returned {got}", _rel(bat))
        flow.unlink()
        got = subprocess.run(["cmd", "/c", launcher], capture_output=True, timeout=60).returncode
        if got != 3:
            return CheckResult("exit-code-propagates", "BROKEN",
                               f"no run_flow.py: expected exit 3 (NOT_IMPLEMENTED), got {got}",
                               _rel(bat))
        return CheckResult("exit-code-propagates", "OK")
    except (OSError, subprocess.SubprocessError) as exc:
        return CheckResult("exit-code-propagates", "BROKEN", f"cannot verify: {exc}", _rel(bat))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


# -- C4 ---------------------------------------------------------------------------
def describe_gate(idea: Path) -> Dict[str, Any]:
    """Run `run_flow.py --describe-gate` (declarations only, no stage runs)."""
    flow = idea / "scripts" / "run_flow.py"
    proc = subprocess.run([sys.executable, str(flow), "--describe-gate"], cwd=str(idea),
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=300)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["no output"]
        raise RuntimeError(f"--describe-gate exited {proc.returncode}: {tail[0][:160]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _decision_calls(files: List[Path]) -> Dict[str, List[str]]:
    """file:line of direct `.decide(` calls and of `decide_gate(` / `m2_summary` uses."""
    out: Dict[str, List[str]] = {"direct": [], "gate": []}
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                if name == "decide":
                    out["direct"].append(f"{_rel(path)}:{node.lineno}")
                elif name in ("decide_gate", "m2_summary"):
                    out["gate"].append(f"{_rel(path)}:{node.lineno}")
    return out


def check_verdict_matches_gate(idea: Path) -> CheckResult:
    files = _scripts(idea)
    if not (idea / "scripts" / "run_flow.py").is_file():
        return CheckResult("verdict-matches-gate", "N/A", "no flow yet")
    try:
        calls = _decision_calls(files + [SHARED / "stages.py", SHARED / "family_root.py"])
    except SyntaxError as exc:
        return CheckResult("verdict-matches-gate", "BROKEN", f"cannot verify: {exc.msg}")
    if calls["direct"]:
        return CheckResult("verdict-matches-gate", "BROKEN",
                           "decides with a direct ctx.decide(...) instead of "
                           "GateSpec.evaluate + ctx.decide_gate", calls["direct"][0])
    own_gate = [c for c in calls["gate"] if not c.startswith("playground/_shared/")]
    # Shared deciders: stages.m2_summary and family_root.summary (via family_root.stages).
    uses_m2 = any(("m2_summary" in t) or ("family_root" in t)
                  for t in (p.read_text(encoding="utf-8") for p in files))
    if not own_gate and not uses_m2:
        return CheckResult("verdict-matches-gate", "N/A", "the flow decides no gate yet")
    try:
        desc = describe_gate(idea)
    except (RuntimeError, subprocess.SubprocessError, ValueError, OSError) as exc:
        return CheckResult("verdict-matches-gate", "BROKEN", f"cannot verify: {exc}",
                           _rel(idea / "scripts" / "run_flow.py"))
    spec = desc.get("gate_spec")
    if not spec:
        return CheckResult("verdict-matches-gate", "BROKEN",
                           "the flow decides a gate but declares no GateSpec",
                           _rel(idea / "scripts" / "run_flow.py"))
    specs = spec.values() if "quantifier" not in spec else [spec]
    for one in specs:
        errs = gs.spec_consistency_errors(one, desc.get("gate", ""))
        if errs:
            return CheckResult("verdict-matches-gate", "BROKEN", errs[0],
                               _rel(idea / "scripts" / "run_flow.py"))
    return CheckResult("verdict-matches-gate", "OK")


# -- C5 / C6 ----------------------------------------------------------------------
def _out(idea: Path, mode: str) -> Path:
    return OUTPUT / Path(idea).name / mode


def _full_verdict(idea: Path):
    out = _out(idea, "full")
    vf = out / "verdict.json"
    if vf.is_file():
        return vf, json.loads(vf.read_text(encoding="utf-8"))
    if list(out.glob("verdict.voided-*.json")):
        return None, "VOID (fake data, rule 9)"
    if (_out(idea, "quick") / "verdict.json").is_file():
        return None, "quick only (rule 5: never a result)"
    return None, "not run"


def check_verdict_is_legitimate(idea: Path) -> CheckResult:
    vf, v = _full_verdict(idea)
    if vf is None:
        return CheckResult("verdict-is-legitimate", "N/A", v)
    ev = _rel(vf)
    if v.get("verdict") not in DECIDED:
        return CheckResult("verdict-is-legitimate", "N/A", f"no gate decision ({v.get('verdict')})", ev)
    if v.get("mode") != "full":
        return CheckResult("verdict-is-legitimate", "BROKEN",
                           f"full/verdict.json records mode {v.get('mode')!r}", ev)
    prov = v.get("provenance")
    if not prov:
        return CheckResult("verdict-is-legitimate", "BROKEN",
                           "cannot verify: no provenance (verdict predates the integrity check); "
                           "re-run the flow", ev)
    now = code_hashes(idea)
    for key in ("flow_sha256", "shared_sha256"):
        if prov.get(key) != now[key]:
            return CheckResult("verdict-is-legitimate", "BROKEN",
                               f"{key} differs from today's code: the verdict came from older code", ev)
    # imported_sha256 (backlog rule9-lint-scan-imported-modules): the tools/ modules the
    # flow imports. A recorded set that differs from today's means the verdict came from
    # other code; a verdict written before the record existed is REVIEW, never BROKEN.
    import_notes: List[str] = []
    rec_imp = prov.get("imported_sha256")
    if rec_imp is None:
        import_notes.append("no imported_sha256 record (verdict predates it): the tools/ "
                            "modules it imported cannot be checked")
    else:
        now_imp = now.get("imported_sha256", {})
        changed = sorted(k for k in set(rec_imp) | set(now_imp) if rec_imp.get(k) != now_imp.get(k))
        if changed:
            return CheckResult("verdict-is-legitimate", "BROKEN",
                               f"imported tools module(s) differ from the verdict's record "
                               f"(changed after the run, or a different import set): {changed}", ev)
    stale, scoped, cosmetic = classify_stages(prov.get("stages", []), now, prov)
    if stale:
        return CheckResult("verdict-is-legitimate", "BROKEN",
                           f"stage(s) {stale} resumed from older code", ev)
    if cosmetic:
        import_notes.append("stage(s) resumed across a code change under NOSP_COSMETIC_CHANGE "
                            "(owner decides whether it may pass): "
                            + "; ".join(f"{n}: {r!r}" for n, r in cosmetic))
    ok_notes = [f"scoped resume: stage(s) {scoped} (only shared modules this flow does not import "
                f"changed since they ran)"] if scoped else []
    unverified: List[str] = []  # datasets whose generator stamp is missing (REVIEW)
    for b in prov.get("binaries", []):
        if b.get("kind") == "dataset":
            problem = _dataset_problem(b)
            if problem:
                return CheckResult("verdict-is-legitimate", "BROKEN", problem, ev)
            if b.get("generator_sha256", "unknown") == "unknown":
                unverified.append(b["path"])
            continue
        path = fc.REPO / b["path"]
        if not path.is_file():
            return CheckResult("verdict-is-legitimate", "BROKEN", f"binary {b['path']} is gone", ev)
        if fc.sha256_file(path) != b["sha256"]:
            return CheckResult("verdict-is-legitimate", "BROKEN",
                               f"binary {b['path']} was rebuilt after the run", ev)
    spec = prov.get("gate_spec") or {}
    specs = list(spec.values()) if spec and "quantifier" not in spec else ([spec] if spec else [])
    if not specs:
        return CheckResult("verdict-is-legitimate", "BROKEN", "no GateSpec recorded", ev)
    # Rule 4: a pre-check (an audit raising GateFailed) may end the flow early with
    # FAIL. That verdict has no gate rows and no model by construction, so the
    # rows / model checks below do not apply to it; everything above still does.
    if v.get("verdict") == "FAIL" and not v.get("total") and str(v.get("detail", "")).startswith("stopped early"):
        return _legit_ok(unverified, ev, "; ".join(["early FAIL from a pre-check (rule 4)"] + ok_notes),
                         import_notes)
    total = v.get("total") or 0
    for one in specs:
        if total < int(one.get("min_units", 1)):
            return CheckResult("verdict-is-legitimate", "BROKEN",
                               f"{total} {one.get('unit')} rows < required {one.get('min_units')}", ev)
        if one.get("model_scored"):
            preds = prov.get("predictions") or []
            if not preds or not all(p.get("model_sha256") for p in preds):
                return CheckResult("verdict-is-legitimate", "BROKEN",
                                   "model-scored gate, but no predictions with a model_sha256 "
                                   "were recorded (was the trained model actually evaluated?)", ev)
    return _legit_ok(unverified, ev, "; ".join(ok_notes), import_notes)


def classify_stages(stages: Sequence[Dict[str, Any]], now: Dict[str, Any],
                    prov: Optional[Dict[str, Any]] = None):
    """(stale, scoped, cosmetic) for a verdict's provenance stages against today's code_hashes `now`.

    A stage is accepted when its code_sha256 is today's flow + every-shared hash (ran with today's code, or
    resumed from identical code). A resume_basis "scoped" stage is accepted ("scoped") when its resume_sha256
    equals today's flow + imported-shared hash (pipeline.code_hashes: the same resolver the resume used).
    A resume_basis "cosmetic" stage (NOSP_COSMETIC_CHANGE) is listed with its reason for REVIEW, never OK.
    Everything else is stale (BROKEN). State written before scoping has neither field: unchanged behaviour."""
    combined = hashlib.sha256((now["flow_sha256"] + now["shared_sha256"]).encode()).hexdigest()
    scoped_now = (hashlib.sha256((now["flow_sha256"] + now["shared_scoped_sha256"]).encode()).hexdigest()
                  if now.get("shared_scoped_sha256") else None)
    override = (prov or {}).get("cosmetic_override") or {}
    stale: List[str] = []
    scoped: List[str] = []
    cosmetic: List[tuple] = []
    for st in stages:
        name = st.get("name")
        basis = st.get("resume_basis")
        if st.get("code_sha256") == combined:
            continue
        if (basis == "scoped" and scoped_now is not None
                and st.get("resume_sha256") is not None and st.get("resume_sha256") == scoped_now):
            scoped.append(name)
        elif basis == "cosmetic":
            cosmetic.append((name, st.get("cosmetic_reason") or override.get("reason") or "no reason recorded"))
        else:
            stale.append(name)
    return stale, scoped, cosmetic


def _dataset_problem(b: Dict[str, Any]) -> Optional[str]:
    """A dataset the verdict used (ledger kind "dataset", written by flow_common) must
    still be the same bytes, and the nosp_datagen it recorded must still be the one in
    build/bin: a dataset generated by an older build no longer matches today's tool."""
    ds = fc.REPO / b["path"]
    if not ds.is_file():
        return f"dataset {b['path']} is gone"
    if fc.sha256_file(ds) != b["sha256"]:
        return f"dataset {b['path']} changed after the run"
    recorded = b.get("generator_sha256", "unknown")
    if recorded == "unknown":
        return None  # no stamp: REVIEW, see _legit_ok
    if not fc.GENERATOR.is_file():
        return f"generator {fc.GENERATOR_REL} is gone (made dataset {b['path']})"
    if fc.sha256_file(fc.GENERATOR) != recorded:
        return (f"dataset {b['path']} was generated by a nosp_datagen that was rebuilt "
                f"after the run ({fc.GENERATOR_REL} changed)")
    return None


def _legit_ok(unverified: List[str], ev: str, reason: str = "",
              notes: Sequence[str] = ()) -> CheckResult:
    msgs: List[str] = []
    if unverified:
        msgs.append(f"dataset(s) {unverified} have no .datagen_sha256 stamp: the "
                    "nosp_datagen that made them cannot be checked")
    msgs += list(notes)
    if msgs:
        return CheckResult("verdict-is-legitimate", "REVIEW", "; ".join(msgs), ev)
    return CheckResult("verdict-is-legitimate", "OK", reason)


def check_verdict_is_not_trivial(idea: Path) -> CheckResult:
    vf, v = _full_verdict(idea)
    if vf is None or v.get("verdict") not in DECIDED:
        return CheckResult("verdict-is-not-trivial", "N/A", "no full gate decision")
    prov = v.get("provenance") or {}
    spec = prov.get("gate_spec") or {}
    specs = list(spec.values()) if spec and "quantifier" not in spec else ([spec] if spec else [])
    if not specs:
        return CheckResult("verdict-is-not-trivial", "REVIEW", "no GateSpec to judge the baseline by")
    units = prov.get("units") or {}
    for one in specs:
        if not one.get("baseline"):
            return CheckResult("verdict-is-not-trivial", "REVIEW", "baseline not declared")
        if one.get("baseline_nested"):
            return CheckResult("verdict-is-not-trivial", "REVIEW",
                               f"baseline '{one['baseline']}' is nested in the model's choices")
        views, seeds = units.get("views"), units.get("seeds")
        if isinstance(views, int) and views < int(one.get("min_views_full", 0)):
            return CheckResult("verdict-is-not-trivial", "REVIEW",
                               f"{views} views < {one.get('min_views_full')}")
        if isinstance(seeds, int) and seeds < int(one.get("min_seeds_full", 0)):
            return CheckResult("verdict-is-not-trivial", "REVIEW",
                               f"{seeds} seed(s) < {one.get('min_seeds_full')}")
    return CheckResult("verdict-is-not-trivial", "OK")


# -- C7 ---------------------------------------------------------------------------
def check_stage_dirs_match_flow(idea: Path) -> CheckResult:
    """REVIEW (never BROKEN): a folder under _output/<idea>/<mode>/ that no stage of the current
    flow would write is stale output of an older flow (e.g. 01_01_labels from when stage names
    carried their own number). Nothing reads it; the owner deletes it."""
    if not (idea / "scripts" / "run_flow.py").is_file():
        return CheckResult("stage-dirs-match-flow", "N/A", "no flow yet")
    stages = describe_gate(idea).get("stages", [])
    expected = {f"{i:02d}_{name}" for i, name in enumerate(stages, start=1)}
    roots = [_out(idea, mode) for mode in ("full", "quick") if _out(idea, mode).is_dir()]
    if not roots:
        return CheckResult("stage-dirs-match-flow", "N/A", "no output yet")
    stale = [d for root in roots for d in sorted(root.iterdir()) if d.is_dir() and d.name not in expected]
    if not stale:
        return CheckResult("stage-dirs-match-flow", "OK")
    names = ", ".join(f"{d.parent.name}/{d.name}" for d in stale)
    return CheckResult("stage-dirs-match-flow", "REVIEW",
                       f"{len(stale)} stage folder(s) match no stage of the current flow ({names}); "
                       "stale output of an older flow, delete by hand", _rel(stale[0]))


# -- driver -----------------------------------------------------------------------
RUNNERS = {
    "no-fake-data": check_no_fake_data,
    "launcher": check_launcher,
    "exit-code-propagates": check_exit_code_propagates,
    "verdict-matches-gate": check_verdict_matches_gate,
    "verdict-is-legitimate": check_verdict_is_legitimate,
    "verdict-is-not-trivial": check_verdict_is_not_trivial,
    "stage-dirs-match-flow": check_stage_dirs_match_flow,
}


def check_idea(idea: Path, *, static_only: bool = False) -> List[CheckResult]:
    names = STATIC if static_only else CHECKS
    out = []
    for name in names:
        try:
            out.append(RUNNERS[name](idea))
        except Exception as exc:  # fail closed: an unverifiable check is BROKEN, never OK
            out.append(CheckResult(name, "BROKEN", f"cannot verify: {type(exc).__name__}: {exc}"))
    return out


def summarize(results: List[CheckResult]) -> str:
    for status in ("BROKEN", "REVIEW"):
        hit = next((r for r in results if r.status == status), None)
        if hit:
            return f"{status}: {hit.check}: {hit.reason}"
    return "OK"


def _write_error_verdict(idea: Path, mode: str, summary: str) -> None:
    out = _out(idea, mode)
    vf = out / "verdict.json"
    if vf.is_file():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        vf.rename(out / f"verdict.superseded-{stamp}.json")
    fc.write_verdict(idea, "ERROR", gate="(not evaluated: integrity check failed)", mode=mode,
                     detail=f"integrity {summary}", reports_dir=out)


def _resolve(arg: str) -> Path:
    p = Path(arg)
    if p.is_dir():
        return p.resolve()
    cand = [d for d in ideas() if d.name == arg or d.name.startswith(arg)]
    if len(cand) != 1:
        raise SystemExit(f"unknown idea {arg!r}")
    return cand[0]


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="playground integrity check (rule 10)")
    ap.add_argument("ideas", nargs="*", help="idea folders or names (default: all)")
    ap.add_argument("--static", action="store_true", help="pre-run set only (C1, C2, C4)")
    ap.add_argument("--json", action="store_true", help="one JSON object per idea on stdout")
    ap.add_argument("--write-verdict", action="store_true",
                    help="BROKEN -> write an ERROR verdict.json (run_all.bat pre-run use)")
    ap.add_argument("--quick", action="store_true", help="with --write-verdict: quick mode dir")
    a, _flow_args = ap.parse_known_args(argv)  # run_all.bat forwards the flow's own flags

    targets = [_resolve(x) for x in a.ideas] if a.ideas else ideas()
    any_broken = False
    report = []
    for idea in targets:
        results = check_idea(idea, static_only=a.static)
        summary = summarize(results)
        broken = summary.startswith("BROKEN")
        any_broken |= broken
        report.append({"idea": idea.name, "summary": summary,
                       "checks": [asdict(r) for r in results]})
        if broken and a.write_verdict:
            _write_error_verdict(idea, "quick" if a.quick else "full", summary)
    if a.json:
        print(json.dumps(report, indent=1))
    else:
        for item in report:
            print(f"{item['idea']}: {item['summary']}")
            for r in item["checks"]:
                ev = f"  [{r['evidence']}]" if r["evidence"] else ""
                print(f"    {r['check']:24s} {r['status']}"
                      + (f": {r['reason']}" if r["reason"] else "") + ev)
    return 1 if any_broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
