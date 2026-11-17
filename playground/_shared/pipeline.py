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
    the SAME code (idea scripts + _shared/*.py, by sha256) is skipped and its
    outputs are restored from _output/<idea>/<mode>/state.json. Editing any
    flow code re-runs every stage: resuming outputs that older code produced is
    how replaced fake stages republished their invented numbers (2026-10-10).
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
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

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


def code_hashes(idea: Path) -> Dict[str, str]:
    """sha256 of the idea's own Python code and of the shared engine.

    The idea side covers every .py under scripts/ (run_flow.py may import
    helpers); the shared side covers playground/_shared/*.py."""
    idea = Path(idea).resolve()
    flow = [p for p in (idea / "scripts").rglob("*.py") if "__pycache__" not in p.parts]
    shared = [p for p in SHARED.glob("*.py")]
    # imported_sha256: the tools/ modules the flow imports (backlog rule9-lint-scan-imported-modules).
    # Recorded in verdict provenance; a verdict without it is REVIEW in integrity C5, not BROKEN.
    imported = import_scan.imported_hashes(flow, fc.REPO)
    return {"flow_sha256": _hash_files(flow, idea), "shared_sha256": _hash_files(shared, SHARED),
            "imported_sha256": imported}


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
        self._code: Dict[str, str] = {}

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
        code_sha = hashlib.sha256((self._code["flow_sha256"] + self._code["shared_sha256"])
                                  .encode()).hexdigest()
        fingerprint = hashlib.sha256(json.dumps(
            {"params": p, "dataset": str(ctx.dataset_override), "stages": [s.name for s in self.stages],
             "code": code_sha},
            sort_keys=True, default=str).encode()).hexdigest()[:16]
        state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
        if state.get("fingerprint") != fingerprint or a.force:
            state = {"fingerprint": fingerprint, "stages": {}}
        ctx.fingerprint = fingerprint
        names = [s.name for s in self.stages]

        if a.list:
            for s in self.stages:
                done = "done" if s.name in state["stages"] else "pending"
                print(f"  {s.name:24s} {done:8s} {s.doc}")
            return 0

        start = names.index(a.from_stage) if a.from_stage else 0
        decision: Optional[Dict[str, Any]] = None
        self._stage_log = []
        fc.BINARY_LEDGER.clear()
        try:
            for i, s in enumerate(self.stages):
                rec = state["stages"].get(s.name)
                # A record from other code is never resumable (belt and braces: the
                # fingerprint above already includes the code hash).
                if rec is not None and rec.get("code_sha256") != code_sha:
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
                        if not a.only:
                            print(f"\n==== [{i + 1}/{len(names)}] {s.name}: skipped (done, resumed) ====")
                        ctx.out.update(rec["outputs"])
                        ctx.metrics.update(rec.get("metrics", {}))
                        decision = rec["outputs"].get("_decision", decision)
                        self._stage_log.append({
                            "name": s.name, "status": "resumed", "code_sha256": rec["code_sha256"],
                            "finished_utc": rec.get("finished_utc"), "binaries": rec.get("binaries", [])})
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
                        "name": s.name, "status": "ran", "code_sha256": code_sha,
                        "finished_utc": _utc_now(), "binaries": fc.BINARY_LEDGER[ledger_mark:]})
                ctx.out.update(outputs)
                decision = outputs.get("_decision", decision)
                state["stages"][s.name] = {
                    "outputs": outputs, "seconds": round(time.time() - t0, 1),
                    "metrics": {k: v for k, v in ctx.metrics.items() if before.get(k) != v},
                    "code_sha256": code_sha, "finished_utc": self._stage_log[-1]["finished_utc"],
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


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
