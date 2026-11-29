"""
Reusable playground pipeline engine (PLAYGROUND_RULES.md).

An idea's whole flow is a declaration:

    PIPE = Pipeline(IDEA, gate="...",
                    params=Params(full={...}, quick={...}),
                    stages=[S.datagen(), S.headroom_audit(), ..., S.m2_summary()])
    if __name__ == "__main__":
        PIPE.main()

The engine owns everything flows used to repeat:
  * stage order, banners, timing; all output under playground/_output/<idea>/<mode>/,
    one numbered folder per stage (NN_<stage>/), verdict.json at <mode>/
  * resume: a stage that finished in an earlier run with the SAME parameters AND
    the SAME code (idea scripts + the _shared/*.py modules the flow imports, by sha256)
    is skipped and its outputs are restored from _output/<idea>/<mode>/state.json.
    Editing any code the flow runs re-runs every stage: resuming outputs that older
    code produced is how replaced fake stages republished their invented numbers
    (2026-10-10). Fingerprint scoping (2026-11-16): an edit to a _shared module the
    flow does NOT import (resolved from the import graph of its scripts, see
    shared_imports) no longer forces a re-run; such a stage is resumed with
    resume_basis "scoped" in provenance (its code_sha256 stays the one it ran with).
    Cosmetic override: NOSP_COSMETIC_CHANGE="<reason>" resumes stages across ANY code
    change, for edits that do not affect results; the reason, the old and new hashes
    and the stages are recorded in state.json ("cosmetic_overrides") and provenance.
    shared_sha256 in provenance still covers every _shared/*.py (integrity C5).
    Time limits (2026-11-29): params "resume_ignore_keys" lists keys left out of the resume key (names or dotted
    paths, time limits only); the values each stage ran with are recorded as resume_ignored in state.json.
  * provenance in verdict.json (code hashes, binaries launched, ran vs resumed
    stages, git state, gate spec) for check_integrity.bat
  * --quick / --from STAGE / --only STAGE / --force / --list / --dataset PATH
  * verdict.json + the exit code (0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR)
  * thermal guard (thermal.py, owner decision 61): off unless NOSP_THERMAL_GUARD=1; when on, the GPU is read
    before every stage that runs and the run pauses while it is hot (paused time is recorded per stage as paused_s,
    never timed). ctx.done_list() is a per-mesh done list in the stage folder: with the guard on, a stage that was
    interrupted resumes and skips the meshes it finished (same fingerprint, same binaries); with the guard off, or
    when a stage is re-run on purpose (--from, --force, --only), the list is cleared first, as before.
  * timed stages (run_measured.py --rerun-timed-only): a flow may declare TIMED_STAGES (or pass timed_stages=);
    by default a stage named draw, time, timing, live, measure, pick or lights is timed. --describe-gate lists them.

A stage is any callable `fn(ctx) -> dict` wrapped in `Stage(name, fn)`. The
dict holds JSON-serializable outputs that later stages read via `ctx.out[key]`.
A stage decides the verdict by returning `ctx.decide(...)` merged into its
outputs, or ends the flow early by raising `GateFailed` / `Incomplete`.
"""
from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import os
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_common as fc  # noqa: E402
import import_scan  # noqa: E402
import thermal  # noqa: E402

# Stage names that time something on the hardware, when a flow declares no TIMED_STAGES (owner decision 61).
DEFAULT_TIMED_NAMES = ("draw", "time", "timing", "live", "measure", "pick", "lights")


def timed_stages(names: List[str], declared: Optional[List[str]] = None) -> List[str]:
    """The timed stages among `names`, in flow order: the flow's declared list when given (names it does not have are
    a ValueError), else every stage whose name is one of DEFAULT_TIMED_NAMES."""
    if declared is not None:
        unknown = [d for d in declared if d not in names]
        if unknown:
            raise ValueError(f"TIMED_STAGES names stages the flow does not have: {unknown}")
        return [n for n in names if n in set(declared)]
    return [n for n in names if n in DEFAULT_TIMED_NAMES]


def first_timed_stage(names: List[str], declared: Optional[List[str]] = None) -> Optional[str]:
    """The stage a timed-only re-run starts from (--from), or None when the flow times nothing."""
    timed = timed_stages(names, declared)
    return timed[0] if timed else None


class GateFailed(Exception):
    """End the flow early with FAIL (e.g. an audit says nothing to learn)."""

    def __init__(self, detail: str, key_metrics: Optional[Dict[str, float]] = None):
        super().__init__(detail)
        self.detail, self.key_metrics = detail, key_metrics or {}


class Incomplete(Exception):
    """End the flow early with INCOMPLETE (a stage is not implemented yet)."""


@dataclass
class Params:
    full: Dict[str, Any]
    quick: Dict[str, Any] = field(default_factory=dict)
    common: Dict[str, Any] = field(default_factory=dict)

    def resolve(self, quick: bool) -> Dict[str, Any]:
        return {**self.common, **self.full, **(self.quick if quick else {})}


SHARED = Path(__file__).resolve().parent


def _hash_files(files: List[Path], base: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(files, key=lambda p: p.relative_to(base).as_posix()):
        h.update(f.relative_to(base).as_posix().encode())
        h.update(b"\0")
        h.update(f.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


# The engine module every flow runs through: always part of a flow's shared set, with what it imports.
ENGINE = "pipeline.py"
# NOSP_COSMETIC_CHANGE="<reason>": resume across a code change the owner declares cosmetic (logged, recorded).
ENV_COSMETIC = "NOSP_COSMETIC_CHANGE"
_NOT_A_REASON = {"1", "0", "true", "false", "yes", "no", "on", "off", "y", "n"}


def _under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


_EDGES: Dict[tuple, Any] = {}


def _edges(path: Path, flow_dir: Optional[Path], shared: Path, repo: Path, extra_roots: List[Path],
           stems: Dict[str, Path]) -> tuple:
    """What one file leads to: (repo files its imports resolve to, shared stems it names, repo .py files it names by
    path). Cached per process by (path, flow dir, shared, mtime, size): integrity hashes every idea in one process
    and the flows share most modules. Empty when the file cannot be read or parsed."""
    try:
        st = path.stat()
    except OSError:
        return (), (), ()
    key = (path, flow_dir, shared, st.st_mtime_ns, st.st_size)
    hit = _EDGES.get(key)
    if hit is not None:
        return hit
    try:
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(path))
    except (SyntaxError, UnicodeDecodeError, OSError, ValueError):
        _EDGES[key] = ((), (), ())
        return _EDGES[key]
    search = ([flow_dir] if flow_dir is not None else []) + [shared] + extra_roots
    targets = tuple(t for t in import_scan._import_targets(path, tree, search)  # noqa: SLF001 -- shared resolver
                    if _under(t, repo) or t.parent == shared)
    dynamic = "import_module" in text or "__import__" in text
    names: set = set()
    paths: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 300:
            lit = node.value.strip().replace("\\", "/")
            if lit.endswith(".py"):
                names.add(lit.rsplit("/", 1)[-1][:-3])
                if "/" in lit:
                    cand = repo / lit
                    if ".venv" not in cand.parts and cand.is_file():
                        paths.add(cand.resolve())
            elif dynamic and lit in stems:
                names.add(lit)
    _EDGES[key] = (targets, tuple(sorted(n for n in names if n in stems)), tuple(sorted(paths)))
    return _EDGES[key]


def shared_imports(flow_files: List[Path], shared: Optional[Path] = None,
                   repo: Optional[Path] = None) -> List[Path]:
    """The playground/_shared/*.py modules a flow can run: the import graph of its scripts, followed through the
    flow's own helpers, the shared modules and the tools/ modules they import (import_scan's resolver, the flow's
    sys.path roots), plus the engine (pipeline.py and its imports). Conservative on purpose (more is safe, less is
    not): a shared module also counts when any reached file names it as a top-level import, as a "<name>.py" string
    (SHARED / "family_root.py", a subprocess script) or, in a file that calls importlib.import_module / __import__,
    as a plain "<name>" string; a "<repo-relative path>.py" string (spec_from_file_location of another idea's core)
    is followed too. A shared module that does not parse counts and its imports cannot be followed.
    Every flow script is a start node, so a module outside the flow's folder resolves its imports without the flow
    folder in front (a flow-folder file it could shadow-import is hashed with the flow already)."""
    shared = Path(shared or SHARED).resolve()
    repo = Path(repo or fc.REPO).resolve()
    stems = {p.stem: p.resolve() for p in shared.glob("*.py")}
    extra_roots = import_scan.roots(repo, repo)[2:]          # tools/training, nosp_train (after flow dir, _shared)
    found: set = set()
    seen: set = set()
    queue: List[tuple] = []

    def push(path: Path, flow_dir: Optional[Path]) -> None:
        path = path.resolve()
        if path in seen:
            return
        seen.add(path)
        if path.parent == shared:
            found.add(path)
        queue.append((path, flow_dir))

    for f in flow_files:
        f = Path(f).resolve()
        push(f, f.parent)
    if ENGINE[:-3] in stems:
        push(stems[ENGINE[:-3]], None)
    while queue:
        cur, flow_dir = queue.pop()
        targets, names, paths = _edges(cur, flow_dir, shared, repo, extra_roots, stems)
        for t in targets:
            push(t, None)
        for n in names:
            push(stems[n], None)
        for q in paths:
            push(q, q.parent)
    return sorted(found, key=lambda p: p.name)


def code_hashes(idea: Path) -> Dict[str, Any]:
    """sha256 of the idea's own Python code and of the shared engine.

    The idea side covers every .py under scripts/ (run_flow.py may import
    helpers); shared_sha256 covers every playground/_shared/*.py (provenance,
    integrity C5); shared_scoped_sha256 covers only the shared modules the flow
    imports (shared_modules, see shared_imports): the resume fingerprint uses it."""
    idea = Path(idea).resolve()
    flow = [p for p in (idea / "scripts").rglob("*.py") if "__pycache__" not in p.parts]
    shared = [p for p in SHARED.glob("*.py")]
    try:
        scoped = shared_imports(flow)
    except Exception as exc:  # noqa: BLE001 -- a resolver bug must cost the scoping, never the run
        print(f"  fingerprint scoping unavailable ({type(exc).__name__}: {exc}); every shared module counts")
        scoped = list(shared)
    # imported_sha256: the tools/ modules the flow imports (backlog rule9-lint-scan-imported-modules).
    # Recorded in verdict provenance; a verdict without it is REVIEW in integrity C5, not BROKEN.
    imported = import_scan.imported_hashes(flow, fc.REPO)
    return {"flow_sha256": _hash_files(flow, idea), "shared_sha256": _hash_files(shared, SHARED),
            "imported_sha256": imported, "shared_scoped_sha256": _hash_files(scoped, SHARED),
            "shared_modules": sorted(p.name for p in scoped)}


def cosmetic_reason(environ=os.environ) -> Optional[str]:
    """The owner's reason in NOSP_COSMETIC_CHANGE, or None (unset, empty, or a bare flag like "1": a reason is
    required, so a forgotten variable is not a silent override)."""
    text = str(environ.get(ENV_COSMETIC, "") or "").strip()
    if not text:
        return None
    if text.lower() in _NOT_A_REASON:
        print(f"  {ENV_COSMETIC}={text!r} ignored: give the reason the change cannot affect results")
        return None
    return text


def _hardware() -> Dict[str, Any]:
    """The machine behind this verdict (option-a-later). A record for reading a verdict
    later: no check reads it and it never gates. Never raises, so a failed PowerShell
    call costs this block and not the verdict."""
    bench = str(fc.REPO / "tools" / "bench")
    if bench not in sys.path:
        sys.path.insert(0, bench)
    try:
        import preflight
        facts = preflight.collect()
        machine = preflight.identify(facts, preflight.load_machines())
        return {"machine_id": machine.get("id") if machine else None,
                **{k: facts.get(k) for k in ("cpu", "cores", "threads", "ram_gb", "os", "gpus",
                                             "power_plan", "battery_status")}}
    except Exception as exc:  # noqa: BLE001 -- a record must not stop the flow
        return {"error": f"{type(exc).__name__}: {exc}"}


def _git_state() -> Dict[str, Any]:
    """Read-only git inspection; None when git is unavailable."""
    def git(*args: str) -> Optional[str]:
        try:
            proc = subprocess.run(["git", *args], cwd=str(fc.REPO), capture_output=True,
                                  text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        return proc.stdout.strip() if proc.returncode == 0 else None

    commit = git("rev-parse", "HEAD")
    status = git("status", "--porcelain", "--", "playground", "src", "include", "tools")
    return {"git_commit": commit, "git_dirty": None if status is None else bool(status)}


@dataclass
class Stage:
    name: str
    fn: Callable[["Context"], Optional[Dict[str, Any]]]
    doc: str = ""


class Context:
    def __init__(self, idea: Path, mode: str, p: Dict[str, Any], dataset_override: Optional[Path]):
        self.idea, self.mode, self.p = idea, mode, p
        self.dataset_override = dataset_override
        # All output lives in playground/_output/<idea folder name>/<mode>/, never in the
        # idea's code folder. quick and full are separate (PLAYGROUND_RULES.md rule 5).
        self.root = fc.output_root(idea, mode)
        self.root.mkdir(parents=True, exist_ok=True)
        self.stage_dir = self.root               # set to <root>/NN_<stage> while a stage runs
        self.fingerprint = ""                    # set by Pipeline.run (params + code), for done lists
        self.out: Dict[str, Any] = {}           # merged outputs of every finished stage
        self.metrics: Dict[str, float] = {}     # key metrics accumulated for verdict.json

    def enter_stage(self, index: int, name: str) -> Path:
        self.stage_dir = self.root / f"{index:02d}_{name}"
        self.stage_dir.mkdir(parents=True, exist_ok=True)
        return self.stage_dir

    def done_list(self) -> "thermal.DoneList":
        """The per-mesh done list of the running stage (thermal.DoneList): skip an item whose outputs it holds, mark an
        item when it is finished. Binaries rebuilt since an item finished drop that item."""
        return thermal.DoneList(self.stage_dir, self.fingerprint, stale=fc.stale_binaries)

    @staticmethod
    def decide(verdict: str, *, passed: Optional[int] = None, total: Optional[int] = None,
               report: Optional[str] = None, detail: str = "") -> Dict[str, Any]:
        """Return as (part of) a stage's outputs to set the flow's verdict."""
        return {"_decision": {"verdict": verdict, "passed": passed, "total": total,
                              "report": report, "detail": detail}}

    @staticmethod
    def decide_gate(result: Any, *, report: Optional[str] = None, note: str = "") -> Dict[str, Any]:
        """Decide from a `gate_spec.GateResult` -- the only decision path flows may
        use (check_integrity.bat C4 rejects direct ctx.decide calls in flows)."""
        detail = result.detail + (f"; {note}" if note else "")
        return Context.decide(result.verdict, passed=result.passed, total=result.total,
                              report=report, detail=detail)


class Pipeline:
    def __init__(self, idea: Path, *, gate: str, params: Params, stages: List[Stage],
                 gate_spec: Any = None, timed_stages: Optional[List[str]] = None):
        names = [s.name for s in stages]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate stage names: {names}")
        self.idea, self.gate, self.params, self.stages = Path(idea), gate, params, stages
        # gate_spec.GateSpec (or a dict of them by name); recorded in provenance and
        # checked against the decision code by check_integrity.bat (C4).
        self.gate_spec = gate_spec
        self.timed_declared = list(timed_stages) if timed_stages is not None else None
        self._stage_log: List[Dict[str, Any]] = []
        self._code: Dict[str, Any] = {}
        self._cosmetic: Optional[Dict[str, Any]] = None

    # -- CLI ---------------------------------------------------------------
    def main(self, argv: Optional[List[str]] = None) -> None:
        names = [s.name for s in self.stages]
        ap = argparse.ArgumentParser(description=f"{self.idea.name} flow ({' -> '.join(names)})")
        ap.add_argument("--quick", action="store_true", help="smoke run (never a result)")
        ap.add_argument("--dataset", type=Path, help="use this .nospds instead of generating one")
        ap.add_argument("--from", dest="from_stage", choices=names, help="re-run from this stage on")
        ap.add_argument("--only", choices=names, help="run just this stage (developer mode; verdict.json untouched)")
        ap.add_argument("--force", action="store_true", help="ignore resume state, re-run everything")
        ap.add_argument("--list", action="store_true", help="list stages and their resume status")
        ap.add_argument("--describe-gate", action="store_true",
                        help="print the declared gate + GateSpec as JSON and exit (check_integrity.bat)")
        a = ap.parse_args(argv)
        if a.describe_gate:
            print(json.dumps(self.describe_gate(), default=str))
            raise SystemExit(0)
        raise SystemExit(self.run(a))

    def describe_gate(self) -> Dict[str, Any]:
        spec = self.gate_spec
        if spec is not None and hasattr(spec, "to_dict"):
            spec = spec.to_dict()
        elif isinstance(spec, dict):
            spec = {k: (v.to_dict() if hasattr(v, "to_dict") else v) for k, v in spec.items()}
        names = [s.name for s in self.stages]
        declared = self.timed_declared
        if declared is None:
            main = sys.modules.get("__main__")
            if main is not None and isinstance(getattr(main, "TIMED_STAGES", None), (list, tuple)):
                declared = list(main.TIMED_STAGES)
        return {"idea": self.idea.name, "gate": self.gate, "gate_spec": spec,
                "stages": names, "timed_stages": timed_stages(names, declared),
                "first_timed_stage": first_timed_stage(names, declared)}

    # -- engine ------------------------------------------------------------
    def run(self, a: argparse.Namespace) -> int:
        mode = "quick" if a.quick else "full"
        p = self.params.resolve(a.quick)
        ctx = Context(self.idea, mode, p, a.dataset.resolve() if a.dataset else None)
        state_file = ctx.root / "state.json"
        self._code = code_hashes(self.idea)
        # code_sha256: every flow file + every _shared module (as recorded in provenance, integrity C5);
        # resume_sha256: every flow file + the _shared modules the flow imports (the resume key).
        code_sha = hashlib.sha256((self._code["flow_sha256"] + self._code["shared_sha256"])
                                  .encode()).hexdigest()
        resume_sha = hashlib.sha256((self._code["flow_sha256"] + self._code["shared_scoped_sha256"])
                                    .encode()).hexdigest()
        config, resume_ignored = resume_config(p, str(ctx.dataset_override), [s.name for s in self.stages])

        def fp(code: Optional[str]) -> str:
            return hashlib.sha256(json.dumps({**config, "code": code}, sort_keys=True, default=str)
                                  .encode()).hexdigest()[:16]

        fingerprint = fp(code_sha)                 # the pre-scoping formula, kept for old readers of state.json
        config_fp = hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()[:16]
        state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
        if a.force or not _same_config(state, config_fp, fp, code_sha):
            state = {"fingerprint": fingerprint, "config_fingerprint": config_fp, "stages": {}}
        state["fingerprint"], state["config_fingerprint"] = fingerprint, config_fp
        # Per-mesh done lists follow the scoped code: an unrelated shared edit keeps them.
        ctx.fingerprint = fp(resume_sha)
        names = [s.name for s in self.stages]
        cosmetic = cosmetic_reason()
        self._cosmetic = None

        if a.list:
            for s in self.stages:
                basis = _resume_basis(state["stages"].get(s.name), code_sha, resume_sha, cosmetic)
                done = "pending" if basis is None else ("done" if basis == "same code" else f"done ({basis})")
                print(f"  {s.name:24s} {done:16s} {s.doc}")
            return 0

        start = names.index(a.from_stage) if a.from_stage else 0
        decision: Optional[Dict[str, Any]] = None
        self._stage_log = []
        fc.BINARY_LEDGER.clear()
        try:
            for i, s in enumerate(self.stages):
                rec = state["stages"].get(s.name)
                # A record from other code is never resumable. "Other code" is the flow's
                # scripts and the shared modules it imports (resume_sha256); an edit to a
                # shared module it does not import keeps the record ("scoped"). The owner's
                # NOSP_COSMETIC_CHANGE override keeps it across any code change ("cosmetic").
                basis = _resume_basis(rec, code_sha, resume_sha, cosmetic)
                if rec is not None and basis is None:
                    rec = None
                    state["stages"].pop(s.name, None)
                # Nor is a record whose C++ tools were rebuilt since it ran: its
                # outputs came from different binaries (heuristic-cache-validity-audit).
                if rec is not None:
                    stale = fc.stale_binaries(rec.get("binaries"))
                    if stale:
                        print(f"  {s.name}: not resumable, binary changed since it ran: "
                              + ", ".join(stale))
                        rec = None
                        state["stages"].pop(s.name, None)
                if a.only:
                    run_it = s.name == a.only
                else:
                    run_it = rec is None or (a.from_stage is not None and i >= start)
                if not run_it:
                    if rec:  # restore outputs so later stages can read them
                        if basis == "cosmetic":
                            self._accept_cosmetic(state, state_file, s.name, rec, code_sha, resume_sha, cosmetic)
                        if not a.only:
                            how = "" if basis == "same code" else (
                                ", scoped: the changed shared modules are not imported by this flow"
                                if basis == "scoped" else f", cosmetic override: {cosmetic}")
                            print(f"\n==== [{i + 1}/{len(names)}] {s.name}: skipped (done, resumed{how}) ====")
                        ctx.out.update(rec["outputs"])
                        ctx.metrics.update(rec.get("metrics", {}))
                        decision = rec["outputs"].get("_decision", decision)
                        entry = {"name": s.name, "status": "resumed", "code_sha256": rec["code_sha256"],
                                 "finished_utc": rec.get("finished_utc"), "binaries": rec.get("binaries", [])}
                        if basis != "same code":
                            entry.update(resume_basis=basis, resume_sha256=rec.get("resume_sha256"))
                            if basis == "cosmetic":
                                entry["cosmetic_reason"] = cosmetic or next(
                                    (x.get("reason") for x in rec.get("cosmetic_accepted", [])
                                     if x.get("code_sha256") == code_sha), None)
                        self._stage_log.append(entry)
                    continue
                # Thermal guard (off by default: no reading, no pause): wait here, between stages, while the GPU is hot.
                tguard = thermal.guard(default_log=ctx.root / "thermal_pauses.jsonl")
                paused0 = tguard.paused_s if tguard is not None else 0.0
                thermal.between(f"before stage {s.name}", default_log=ctx.root / "thermal_pauses.jsonl")
                fc.banner(f"[{i + 1}/{len(names)}] {s.name}")
                ctx.enter_stage(i + 1, s.name)
                # Per-mesh resume inside a stage only with the guard on, and never for a deliberate re-run.
                deliberate = a.force or a.only == s.name or (a.from_stage is not None and i >= start) or rec is not None
                if tguard is None or deliberate:
                    thermal.DoneList.clear(ctx.stage_dir)
                fc.CURRENT_STAGE = s.name
                ledger_mark = len(fc.BINARY_LEDGER)
                t0 = time.time()
                before = dict(ctx.metrics)
                try:
                    outputs = s.fn(ctx) or {}
                finally:
                    fc.CURRENT_STAGE = None
                    self._stage_log.append({
                        "name": s.name, "status": "ran", "code_sha256": code_sha, "resume_sha256": resume_sha,
                        "finished_utc": _utc_now(), "binaries": fc.BINARY_LEDGER[ledger_mark:]})
                ctx.out.update(outputs)
                decision = outputs.get("_decision", decision)
                state["stages"][s.name] = {
                    "outputs": outputs, "seconds": round(time.time() - t0, 1),
                    "metrics": {k: v for k, v in ctx.metrics.items() if before.get(k) != v},
                    "code_sha256": code_sha, "resume_sha256": resume_sha, "resume_ignored": resume_ignored,
                    "finished_utc": self._stage_log[-1]["finished_utc"],
                    "binaries": fc.BINARY_LEDGER[ledger_mark:]}
                if tguard is not None:
                    # Wall time of the pauses before and inside this stage (seconds above includes the ones inside).
                    state["stages"][s.name]["paused_s"] = round(tguard.paused_s - paused0, 1)
                # later stages depend on this one: drop their stale records
                for later in names[i + 1:]:
                    state["stages"].pop(later, None)
                state_file.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
        except GateFailed as exc:
            return self._verdict(ctx, a, "FAIL", detail=f"stopped early: {exc.detail}",
                                 extra_metrics=exc.key_metrics)
        except Incomplete as exc:
            return self._verdict(ctx, a, "INCOMPLETE", detail=str(exc))
        except fc.StepFailed as exc:
            print(f"\nFLOW FAILED: {exc}", file=sys.stderr)
            return self._verdict(ctx, a, "ERROR", detail=str(exc))

        if a.only:
            print(f"\n--only {a.only}: done (developer mode, verdict.json untouched)")
            return 0
        if decision is None:
            return self._verdict(ctx, a, "ERROR", detail="no stage decided a verdict")
        return self._verdict(ctx, a, decision["verdict"], passed=decision["passed"],
                             total=decision["total"], report=decision["report"],
                             detail=decision["detail"])

    def _accept_cosmetic(self, state: Dict[str, Any], state_file: Path, stage: str, rec: Dict[str, Any],
                         code_sha: str, resume_sha: str, reason: Optional[str]) -> None:
        """Record one stage resumed under NOSP_COSMETIC_CHANGE: the record keeps the code_sha256 it ran with and
        lists today's hashes as accepted (later runs of this code resume it without the variable); state.json
        gets one cosmetic_overrides entry per run (reason, hashes, stages); written at once. A stage accepted by
        an earlier run (no variable now) is only noted in provenance."""
        accepted = rec.setdefault("cosmetic_accepted", [])
        prior = next((x for x in accepted if x.get("code_sha256") == code_sha), None)
        if reason is None and prior is not None:
            reason = prior.get("reason")
        stamp = _utc_now()
        if prior is None:
            accepted.append({"code_sha256": code_sha, "resume_sha256": resume_sha, "reason": reason, "utc": stamp})
        if self._cosmetic is None:
            self._cosmetic = {"reason": reason, "utc": stamp, "env": ENV_COSMETIC, "code_sha256": code_sha,
                              "resume_sha256": resume_sha, "stages": [], "from_code_sha256": {}}
            if prior is None:
                state.setdefault("cosmetic_overrides", []).append(self._cosmetic)
        if stage not in self._cosmetic["stages"]:
            self._cosmetic["stages"].append(stage)
            self._cosmetic["from_code_sha256"][stage] = rec.get("code_sha256")
        print(f"  {stage}: resumed across a code change under {ENV_COSMETIC} ({reason!r}); recorded in state.json")
        state_file.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")

    def _verdict(self, ctx: Context, a, verdict: str, *, passed=None, total=None, report=None,
                 detail: str = "", extra_metrics=None) -> int:
        if a.only:
            print(f"\n--only {a.only}: {verdict} ({detail}); verdict.json untouched")
            return fc.EXIT_ERROR if verdict == "ERROR" else 0
        return fc.write_verdict(ctx.idea, verdict, gate=self.gate, passed=passed, total=total,
                                key_metrics={**ctx.metrics, **(extra_metrics or {})}, mode=ctx.mode,
                                dataset=ctx.out.get("dataset"), report=report, detail=detail,
                                reports_dir=ctx.root, provenance=self._provenance(ctx))

    def _provenance(self, ctx: Context) -> Dict[str, Any]:
        """Evidence check_integrity.bat verifies (plan_playground_integrity_check.md
        Stage 1 Item 2): which code and which binaries produced this verdict, and
        which stages actually ran in this invocation versus were resumed."""
        binaries: List[Dict[str, str]] = []
        for st in self._stage_log:
            for b in st.get("binaries", []):
                if b not in binaries:
                    binaries.append(b)
        spec = self.describe_gate()["gate_spec"]
        seeds = ctx.p.get("seeds")
        tguard = thermal.guard()
        extra = {"thermal": tguard.describe()} if tguard is not None else {}
        if self._cosmetic is not None:
            extra["cosmetic_override"] = self._cosmetic
        return {**extra,
            **self._code, **_git_state(),
            "hardware": _hardware(),
            "binaries": binaries,
            "stages": [{k: v for k, v in st.items() if k != "binaries"} for st in self._stage_log],
            "gate_spec": spec,
            "units": {"views": ctx.p.get("views"),
                      "seeds": len(seeds) if isinstance(seeds, (list, tuple)) else None},
            "predictions": ctx.out.get("prediction_provenance", []),
        }


def _ignore_slot(params: Dict[str, Any], path: str) -> Optional[Tuple[Dict[str, Any], str]]:
    """(parent dict, leaf key) that a dotted path names inside params, or None when the path is not there."""
    *heads, leaf = path.split(".")
    node: Any = params
    for head in heads:
        node = node.get(head) if isinstance(node, dict) else None
    if isinstance(node, dict) and leaf in node:
        return node, leaf
    return None


def resume_config(p: Dict[str, Any], dataset: str, stage_names: List[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The config the resume key is computed from, and the values of the keys it leaves out.

    An idea lists keys it does not want in the key under params "resume_ignore_keys": top-level names or dotted
    paths such as "config.stage_limits". Those keys are removed from a copy of p before the key is computed, so a
    raised time limit keeps the finished stages. With no list (the default) the config is p as it is, so every
    existing key stays the same. Only time limits belong in the list: a key that changes what a stage computes must
    never be left out, and the idea's author is responsible for that. Returns (config, ignored): ignored maps each
    listed path that p holds to the value this run has. The stages record it as resume_ignored in state.json.
    """
    ignore = p.get("resume_ignore_keys") or []
    if not isinstance(ignore, list) or not all(isinstance(k, str) and k for k in ignore):
        raise ValueError(f"resume_ignore_keys must be a list of key names or dotted paths, not {ignore!r}")
    # Guard (2026-11-29): only a time limit may be left out of the key. A listed name whose last part does not look
    # like one is refused, so a key that changes what a stage computes cannot be ignored by mistake.
    for path in ignore:
        leaf = path.split(".")[-1].lower()
        if not any(word in leaf for word in ("limit", "timeout", "seconds", "max_fill", "fit_passes")):
            raise ValueError(f"resume_ignore_keys: {path!r} does not name a time limit "
                             "(its last part must contain limit, timeout, seconds, max_fill or fit_passes)")
    params, ignored = p, {}
    if "resume_ignore_keys" in p:
        # The list itself never enters the key, so adding it (even empty) to a config does not invalidate a stage.
        params = copy.deepcopy(p)
        params.pop("resume_ignore_keys")
        for path in ignore:
            slot = (params, path) if path in params else _ignore_slot(params, path)
            if slot is not None:
                ignored[path] = slot[0].pop(slot[1])
    config = {"params": params, "dataset": dataset, "stages": list(stage_names)}
    return config, ignored


def _same_config(state: Dict[str, Any], config_fp: str, fp: Callable[[Optional[str]], str], code_sha: str) -> bool:
    """Whether a loaded state.json comes from the same parameters, dataset and stage list. A state written since
    2026-11-16 carries config_fingerprint; an older one carries only the code-inclusive fingerprint, which is
    recomputed from the code hash its own stage records name (or today's), so old files stay readable."""
    if not isinstance(state, dict) or not isinstance(state.get("stages"), dict):
        return False
    if "config_fingerprint" in state:
        return state["config_fingerprint"] == config_fp
    codes = {rec.get("code_sha256") for rec in state["stages"].values() if isinstance(rec, dict)} | {code_sha}
    return any(fp(c) == state.get("fingerprint") for c in codes)


def _resume_basis(rec: Optional[Dict[str, Any]], code_sha: str, resume_sha: str,
                  cosmetic: Optional[str]) -> Optional[str]:
    """Why a stage record may be resumed with today's code ("same code", "scoped", "cosmetic"), or None."""
    if not isinstance(rec, dict):
        return None
    if rec.get("code_sha256") == code_sha:
        return "same code"
    if rec.get("resume_sha256") is not None and rec.get("resume_sha256") == resume_sha:
        return "scoped"
    if any(isinstance(x, dict) and x.get("code_sha256") == code_sha for x in rec.get("cosmetic_accepted", [])):
        return "cosmetic"
    if cosmetic:
        return "cosmetic"
    return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
