"""
Per-phase timing contract (plan_failure_breakdown_standard.md section 2.1).

Every timed tool writes one row per mesh, seed, arm and event class (hit, miss,
all) to phases.csv. The profile pass that fills the phase columns runs AFTER the
gated rounds, on the same inputs, so the gate's loop and timers are untouched.
This module only holds the schema, the reader and writer, the 5 % consistency
check and the Markdown builders. It times nothing by itself beyond the optional
PhaseTimer, which the caller drives with monotonic stamps.

    timer = PhaseTimer()
    with timer.phase("infer"):
        scores = session.run(...)
    row = make_row(mesh="T100k_1", seed=1337, arm="idea", event="miss", n_events=12,
                   phase_ns=timer.totals_ns(), cpu_total_ns=gated_cpu_ns)
    write_csv(out / "phases.csv", [row], phases_na=("traverse", "features"))

CPU phases (lookup, traverse, features, infer, decide, upload, sync) make up the
CPU phase sum that is checked against the gated pass's cpu_total_ns. GPU phases
(gpu_draw, gpu_compute) overlap the CPU and are reported in ns only, never added
to that sum. A phase the tool does not have is 0 and named in the `phases_na:`
first line of the file.
"""
from __future__ import annotations

import csv
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

CPU_PHASES: Tuple[str, ...] = ("lookup", "traverse", "features", "infer", "decide", "upload", "sync")
GPU_PHASES: Tuple[str, ...] = ("gpu_draw", "gpu_compute")
PHASES: Tuple[str, ...] = CPU_PHASES + GPU_PHASES
EVENTS: Tuple[str, ...] = ("hit", "miss", "all")
TOLERANCE = 0.05  # the phase sum must be within 5 % of the gated pass's CPU total

COUNT_COLUMNS: Tuple[str, ...] = ("n_events", "n_infer_calls", "n_draw_calls", "bytes_uploaded",
                                  "alloc_count")
NS_COLUMNS: Tuple[str, ...] = tuple(f"{p}_ns" for p in PHASES) + ("cpu_total_ns", "gpu_total_ns")
# Column order is the contract (plan section 2.1); do not reorder.
CSV_COLUMNS: Tuple[str, ...] = (("mesh", "seed", "arm", "event", "n_events")
                                + tuple(f"{p}_ns" for p in PHASES)
                                + ("cpu_total_ns", "gpu_total_ns", "n_infer_calls", "n_draw_calls",
                                   "bytes_uploaded", "alloc_count"))
INT_COLUMNS: Tuple[str, ...] = ("seed",) + COUNT_COLUMNS + NS_COLUMNS
NA_PREFIX = "phases_na:"


class PhaseTimer:
    """Accumulates phase nanoseconds for one profile pass (one arm, one event class).

    `clock_ns` defaults to time.monotonic_ns; tests inject a fake clock. Unknown
    phase names raise before any time is recorded.
    """

    def __init__(self, clock_ns: Callable[[], int] = time.monotonic_ns) -> None:
        self._clock = clock_ns
        self._ns: Dict[str, int] = {p: 0 for p in PHASES}

    @staticmethod
    def _known(phase: str) -> None:
        if phase not in PHASES:
            raise ValueError(f"unknown phase {phase!r}; expected one of {PHASES}")

    def add(self, phase: str, ns: int) -> None:
        self._known(phase)
        ns = _nonneg(ns, f"{phase} ns")
        self._ns[phase] += ns

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        self._known(name)
        t0 = self._clock()
        try:
            yield
        finally:
            self.add(name, self._clock() - t0)

    def totals_ns(self) -> Dict[str, int]:
        return dict(self._ns)

    def reset(self) -> None:
        for p in PHASES:
            self._ns[p] = 0


def _nonneg(value, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer count, got bool")
    v = int(value)
    if v != value or v < 0:
        raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
    return v


def make_row(*, mesh: str, seed: int, arm: str, event: str, n_events: int,
             phase_ns: Optional[Mapping[str, int]] = None, cpu_total_ns: int = 0,
             gpu_total_ns: int = 0, n_infer_calls: int = 0, n_draw_calls: int = 0,
             bytes_uploaded: int = 0, alloc_count: int = 0) -> Dict[str, object]:
    """One phases.csv row. Phases not given are 0. Returns a dict keyed by CSV_COLUMNS."""
    if event not in EVENTS:
        raise ValueError(f"event must be one of {EVENTS}, got {event!r}")
    if not str(mesh).strip() or not str(arm).strip():
        raise ValueError("mesh and arm must be non-empty")
    phase_ns = dict(phase_ns or {})
    unknown = sorted(set(phase_ns) - set(PHASES))
    if unknown:
        raise ValueError(f"unknown phase(s) {unknown}; expected a subset of {PHASES}")
    row: Dict[str, object] = {"mesh": str(mesh), "seed": _nonneg(seed, "seed"),
                              "arm": str(arm), "event": event}
    row["n_events"] = _nonneg(n_events, "n_events")
    for p in PHASES:
        row[f"{p}_ns"] = _nonneg(phase_ns.get(p, 0), f"{p}_ns")
    row["cpu_total_ns"] = _nonneg(cpu_total_ns, "cpu_total_ns")
    row["gpu_total_ns"] = _nonneg(gpu_total_ns, "gpu_total_ns")
    row["n_infer_calls"] = _nonneg(n_infer_calls, "n_infer_calls")
    row["n_draw_calls"] = _nonneg(n_draw_calls, "n_draw_calls")
    row["bytes_uploaded"] = _nonneg(bytes_uploaded, "bytes_uploaded")
    row["alloc_count"] = _nonneg(alloc_count, "alloc_count")
    return row


def write_csv(path: Path, rows: Sequence[Mapping[str, object]], phases_na: Sequence[str] = ()) -> Path:
    """Write phases.csv: a `phases_na:` line, the contract header, one line per row.

    A phase named in phases_na must be 0 in every row (the tool does not have it)."""
    na = tuple(phases_na)
    bad = [p for p in na if p not in PHASES]
    if bad:
        raise ValueError(f"phases_na names unknown phase(s) {bad}")
    for row in rows:
        absent = [c for c in CSV_COLUMNS if c not in row]
        if absent:
            raise ValueError(f"row is missing column(s) {absent}; build rows with make_row")
        for p in na:
            if int(row[f"{p}_ns"]) != 0:
                raise ValueError(f"phase {p} is named in phases_na but {row['mesh']} "
                                 f"{row['arm']} reports {row[f'{p}_ns']} ns for it")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        f.write(NA_PREFIX + ",".join(na) + "\n")
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for row in rows:
            writer.writerow([row[c] for c in CSV_COLUMNS])
    return path


def read_csv(path: Path) -> Tuple[Tuple[str, ...], List[Dict[str, object]]]:
    """Read phases.csv back: (phases_na, rows). Integer columns come back as int."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith(NA_PREFIX):
        raise ValueError(f"{path}: first line must start with {NA_PREFIX!r}")
    na = tuple(x.strip() for x in lines[0][len(NA_PREFIX):].split(",") if x.strip())
    reader = csv.DictReader(lines[1:])
    if tuple(reader.fieldnames or ()) != CSV_COLUMNS:
        raise ValueError(f"{path}: header differs from the phases.csv contract")
    rows: List[Dict[str, object]] = []
    for raw in reader:
        row = {c: (int(raw[c]) if c in INT_COLUMNS else raw[c]) for c in CSV_COLUMNS}
        for p in na:
            if row[f"{p}_ns"] != 0:
                raise ValueError(f"{path}: phase {p} is named in phases_na but is non-zero")
        rows.append(row)
    return na, rows


# -- consistency and shares ------------------------------------------------------------
def cpu_phase_sum_ns(row: Mapping[str, object]) -> int:
    return sum(int(row[f"{p}_ns"]) for p in CPU_PHASES)


def consistency(row: Mapping[str, object], gated_cpu_total_ns: int,
                tolerance: float = TOLERANCE) -> Dict[str, object]:
    """Is the CPU phase sum within `tolerance` of the gated pass's CPU total?

    Reported only, never a gate criterion. A zero gated total cannot be checked
    and is not ok."""
    s = cpu_phase_sum_ns(row)
    g = int(gated_cpu_total_ns)
    if g <= 0:
        return {"ok": False, "sum_ns": s, "gated_cpu_total_ns": g, "rel_err": None,
                "reason": "gated CPU total is 0, nothing to check against"}
    rel = abs(s - g) / g
    ok = rel <= tolerance
    return {"ok": ok, "sum_ns": s, "gated_cpu_total_ns": g, "rel_err": rel,
            "reason": "" if ok else f"phase sum is {rel * 100:.2f} % from the gated CPU total "
                                    f"(limit {tolerance * 100:g} %)"}


def phase_shares(row: Mapping[str, object]) -> Dict[str, float]:
    """Each CPU phase as a percentage of the CPU phase sum (all 0 when the sum is 0)."""
    s = cpu_phase_sum_ns(row)
    if s == 0:
        return {p: 0.0 for p in CPU_PHASES}
    return {p: 100.0 * int(row[f"{p}_ns"]) / s for p in CPU_PHASES}


def dominant_phase(row: Mapping[str, object]) -> Optional[str]:
    """The CPU phase with the most ns (first in CPU_PHASES order on a tie); None if the sum is 0."""
    if cpu_phase_sum_ns(row) == 0:
        return None
    return max(CPU_PHASES, key=lambda p: (int(row[f"{p}_ns"]), -CPU_PHASES.index(p)))


# -- Markdown -------------------------------------------------------------------------
def split_formula(row: Mapping[str, object], gated_cpu_total_ns: int,
                  tolerance: float = TOLERANCE) -> str:
    """One line: the worked formula, the CPU phase sum and the consistency verdict."""
    c = consistency(row, gated_cpu_total_ns, tolerance)
    terms = " + ".join(f"{p}_ns" for p in CPU_PHASES)
    head = (f"share(phase) = phase_ns / CPU phase sum x 100 %, CPU phase sum = {c['sum_ns']} ns "
            f"({terms}).")
    if c["ok"]:
        tail = (f" Consistency OK: {c['rel_err'] * 100:.2f} % from the gated CPU total "
                f"{c['gated_cpu_total_ns']} ns (limit {tolerance * 100:g} %).")
    else:
        tail = f" INVALID: {c['reason']}."
    return head + tail


def dominant_phase_sentence(row: Mapping[str, object]) -> str:
    p = dominant_phase(row)
    if p is None:
        return "No CPU phase time was recorded, so no phase dominates."
    return (f"{p} dominates: {phase_shares(row)[p]:.1f} % of the CPU phase sum "
            f"({int(row[f'{p}_ns'])} ns).")


def phase_split_table(row: Mapping[str, object]) -> str:
    """Markdown table of the CPU phases (ns and %) plus the GPU phases (ns, not in the sum)."""
    shares = phase_shares(row)
    lines = ["| Phase | ns | % of CPU sum |", "|---|---:|---:|"]
    for p in CPU_PHASES:
        lines.append(f"| {p} | {int(row[f'{p}_ns'])} | {shares[p]:.1f} % |")
    lines.append("")
    lines.append(f"GPU (overlaps the CPU, not in the sum): gpu_draw {int(row['gpu_draw_ns'])} ns, "
                 f"gpu_compute {int(row['gpu_compute_ns'])} ns, of gpu_total "
                 f"{int(row['gpu_total_ns'])} ns.")
    return "\n".join(lines)


def phase_split_markdown(row: Mapping[str, object], gated_cpu_total_ns: int,
                         tolerance: float = TOLERANCE) -> str:
    return split_formula(row, gated_cpu_total_ns, tolerance) + "\n\n" + phase_split_table(row)
