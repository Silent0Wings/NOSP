"""
Idea 141: the decision-timing contract. Pure Python; it builds no tree, traces no ray and times nothing itself.

Ideas 142, 143 and 144 load this file by path. It holds what the C++ tool `nosp_x141_decision_timing` and the flows
must agree on:

    grid table      one answer per (cube-map direction cell x log-radius band): the O(1) per-view lookup
    files           the float32 pose file, the kNN files and the table file the tool reads
    command         the tool's command line
    summary         the tool's median ns per view per arm, read back
    counted ratio   (walk time + decision time) / (baseline walk time + baseline decision time)

Table file (little-endian): int32 per_side, int32 bands, int32 count (= 6 * per_side^2 * bands), then bands - 1
float32 log-radius edges (ascending), then count int32 entries. An entry is an answer (>= 0) or -1 (no answer: the
view takes the fallback). Key of a view: cell * bands + band, where cell is idea 65's `cell_index` and band is the
number of edges that are <= the view's log radius.

The tool reads the float32 pose file and widens each value to double before it computes the key. `poses_from_f32`
gives the same doubles, so `lookup` on them equals the tool's answers bit for bit (the parity check of the flows).
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
REPO = _PLAYGROUND.parent
TOOL_REL = "build-variants/x141/bin/nosp_x141_decision_timing.exe"
FACES = 6
NO_ANSWER = -1
ARM_KINDS: Tuple[str, ...] = ("net", "netbatch", "knn", "table", "single")
SUMMARY_COLUMNS: Tuple[str, ...] = ("arm", "kind", "threads", "rows", "rounds", "median_ns_per_view",
                                    "p10_ns_per_view", "p90_ns_per_view")
PHASE_COLUMNS: Tuple[str, ...] = ("arm", "kind", "threads", "rows", "features_ns", "lookup_ns", "infer_ns", "decide_ns")


def load_by_path(name: str, path: Path) -> Any:
    """Import one file of another idea under a private module name, so two ideas' `table_core.py` never collide.
    The module is registered under that name before it runs (dataclasses look their module up), and loaded once."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


_T65 = load_by_path("x141_idea65_table_core", _PLAYGROUND / "65_structure_bucket_table" / "scripts" / "table_core.py")
cell_index = _T65.cell_index      # idea 65's cube-map cell of a unit direction: the keying every table here uses
cell_centers = _T65.cell_centers


# -- the grid table -------------------------------------------------------------------------

@dataclass(frozen=True)
class GridTable:
    per_side: int
    edges: np.ndarray    # (bands - 1,) float32 log-radius edges, ascending
    entries: np.ndarray  # (6 * per_side^2 * bands,) int32: an answer, or NO_ANSWER

    @property
    def bands(self) -> int:
        return int(len(self.edges)) + 1

    @property
    def cells(self) -> int:
        return FACES * self.per_side * self.per_side


def check_table(table: GridTable) -> None:
    if table.per_side < 1:
        raise ValueError("per_side must be at least 1")
    edges = np.asarray(table.edges)
    if edges.ndim != 1 or not np.all(np.isfinite(edges)) or np.any(np.diff(edges) <= 0.0):
        raise ValueError("band edges must be finite and strictly ascending")
    entries = np.asarray(table.entries)
    if entries.shape != (table.cells * table.bands,):
        raise ValueError(f"{entries.shape[0] if entries.ndim == 1 else entries.shape} entries, expected "
                         f"{table.cells} cells x {table.bands} bands")
    if np.any(entries < NO_ANSWER):
        raise ValueError("an entry is below -1")


def band_edges(shell_log_radii: Sequence[float], bands: int) -> np.ndarray:
    """(bands - 1,) float32 edges that cut the sorted distinct shell log radii into `bands` groups of near-equal
    count; an edge is the midpoint of the two shells it separates. bands = 1 gives no edge."""
    shells = np.unique(np.asarray(shell_log_radii, np.float64))
    if bands < 1 or bands > len(shells):
        raise ValueError(f"cannot cut {len(shells)} shells into {bands} bands")
    cuts = [int(round(i * len(shells) / bands)) for i in range(1, bands)]
    return np.array([0.5 * (shells[c - 1] + shells[c]) for c in cuts], np.float32)


def band_index(log_radii: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """(N,) band of each log radius: the number of edges that are <= it."""
    return np.searchsorted(np.asarray(edges, np.float64), np.asarray(log_radii, np.float64), side="right").astype(np.int64)


def grid_keys(directions: np.ndarray, log_radii: np.ndarray, per_side: int, edges: np.ndarray) -> np.ndarray:
    """(N,) key of each view: cell * bands + band."""
    bands = len(edges) + 1
    return cell_index(np.asarray(directions, np.float64), per_side) * bands + band_index(log_radii, edges)


def key_centres(per_side: int, edges: np.ndarray, shell_log_radii: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
    """(directions (K, 3), log radii (K,)) of every key's centre, in key order. A band's centre is the mean log radius
    of the shells inside it (the band's own middle when it holds none)."""
    edges = np.asarray(edges, np.float64)
    shells = np.unique(np.asarray(shell_log_radii, np.float64))
    of_shell = band_index(shells, edges)
    centres = np.zeros(len(edges) + 1, np.float64)
    for band in range(len(edges) + 1):
        inside = shells[of_shell == band]
        if inside.size:
            centres[band] = inside.mean()
        else:
            low = edges[band - 1] if band > 0 else shells.min()
            high = edges[band] if band < len(edges) else shells.max()
            centres[band] = 0.5 * (low + high)
    cells = cell_centers(per_side)
    return np.repeat(cells, len(centres), axis=0), np.tile(centres, len(cells))


def lookup(table: GridTable, directions: np.ndarray, log_radii: np.ndarray, fallback: int) -> Tuple[np.ndarray, np.ndarray]:
    """(answer of each view, True where the table held one). A view whose entry is NO_ANSWER takes `fallback`."""
    entries = np.asarray(table.entries, np.int64)[grid_keys(directions, log_radii, table.per_side, table.edges)]
    hit = entries >= 0
    return np.where(hit, entries, int(fallback)).astype(np.int64), hit


def write_grid_table(path: Path, table: GridTable) -> None:
    check_table(table)
    head = np.array([table.per_side, table.bands, table.cells * table.bands], "<i4")
    with open(path, "wb") as f:
        f.write(head.tobytes())
        f.write(np.asarray(table.edges, "<f4").tobytes())
        f.write(np.asarray(table.entries, "<i4").tobytes())


def read_grid_table(path: Path) -> GridTable:
    raw = Path(path).read_bytes()
    if len(raw) < 12:
        raise ValueError(f"{path}: too short for a table header")
    per_side, bands, count = (int(v) for v in np.frombuffer(raw, "<i4", 3))
    if per_side < 1 or bands < 1 or count != FACES * per_side * per_side * bands:
        raise ValueError(f"{path}: header {per_side}, {bands}, {count} is not a table")
    if len(raw) != 12 + 4 * (bands - 1) + 4 * count:
        raise ValueError(f"{path}: {len(raw)} bytes, expected {12 + 4 * (bands - 1) + 4 * count}")
    edges = np.frombuffer(raw, "<f4", bands - 1, 12).copy()
    entries = np.frombuffer(raw, "<i4", count, 12 + 4 * (bands - 1)).copy()
    table = GridTable(per_side, edges, entries)
    check_table(table)
    return table


# -- the tool's input files -----------------------------------------------------------------

def encode_f32(directions: np.ndarray, log_radii: np.ndarray) -> np.ndarray:
    """(N, 4) float32 rows: dx, dy, dz, log radius. The layout of idea 46's `encode_poses`."""
    directions = np.asarray(directions, np.float64)
    log_radii = np.asarray(log_radii, np.float64)
    if directions.ndim != 2 or directions.shape[1] != 3 or len(directions) != len(log_radii):
        raise ValueError("directions must be (N, 3) and pair with N log radii")
    return np.concatenate([directions, log_radii[:, None]], axis=1).astype("<f4")


def write_poses_f32(path: Path, directions: np.ndarray, log_radii: np.ndarray) -> int:
    rows = encode_f32(directions, log_radii)
    Path(path).write_bytes(rows.tobytes())
    return int(len(rows))


def poses_from_f32(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(directions (N, 3), log radii (N,)) as float64, exactly the doubles the tool computes its keys from."""
    raw = np.frombuffer(Path(path).read_bytes(), "<f4")
    if raw.size % 4:
        raise ValueError(f"{path}: {raw.size} floats is not rows x 4")
    rows = raw.reshape(-1, 4).astype(np.float64)
    return rows[:, :3], rows[:, 3]


def write_knn_files(prefix: Path, keys: np.ndarray, labels: np.ndarray) -> Tuple[Path, Path, int]:
    """<prefix>_keys.f32 (M x 4 float32) and <prefix>_labels.i32 (M int32) for a knn arm. Returns both and M."""
    keys = np.asarray(keys, "<f4")
    labels = np.asarray(labels, "<i4")
    if keys.ndim != 2 or keys.shape[1] != 4 or len(keys) != len(labels) or not len(keys):
        raise ValueError("kNN keys must be (M, 4) and pair with M labels")
    if np.any(labels < 0):
        raise ValueError("a kNN label is negative")
    keys_path, labels_path = Path(f"{prefix}_keys.f32"), Path(f"{prefix}_labels.i32")
    keys_path.write_bytes(keys.tobytes())
    labels_path.write_bytes(labels.tobytes())
    return keys_path, labels_path, int(len(keys))


def knn_vote(keys: np.ndarray, labels: np.ndarray, queries: np.ndarray, k: int) -> np.ndarray:
    """(Q,) the tool's knn arm in numpy, on the float32 values widened to double: squared distance over the 4 key
    values, the k nearest (equal distances keep the lower row), a majority vote, a tie to the label whose first voter
    is nearest. One vectorised call, no Python loop over the queries' distances."""
    keys = np.asarray(keys, "<f4").astype(np.float64)
    queries = np.asarray(queries, "<f4").astype(np.float64)
    labels = np.asarray(labels, np.int64)
    k = int(k)
    if k < 1 or k > len(keys):
        raise ValueError(f"k = {k} with {len(keys)} keys")
    d2 = ((queries[:, None, :] - keys[None, :, :]) ** 2).sum(axis=2)
    order = np.argsort(d2, axis=1, kind="stable")[:, :k]
    votes = labels[order]
    out = np.zeros(len(queries), np.int64)
    for i, row in enumerate(votes):  # k values per query: the vote, not the distances
        best, best_count = int(row[0]), 0
        for label in row:  # first-voter order, so the first maximum is the nearest label on a tie
            count = int((row == label).sum())
            if count > best_count:
                best, best_count = int(label), count
        out[i] = best
    return out


# -- the tool -------------------------------------------------------------------------------

def tool_path(repo: Path = REPO) -> Path:
    return Path(repo) / TOOL_REL


def arm_spec(kind: str, value: Optional[int] = None) -> str:
    """`net:<threads>`, `netbatch:<threads>`, `knn:<k>`, `table` or `single`."""
    if kind not in ARM_KINDS:
        raise ValueError(f"unknown arm kind {kind!r}; expected one of {ARM_KINDS}")
    if kind in ("net", "netbatch", "knn"):
        if value is None or int(value) < 1:
            raise ValueError(f"a {kind} arm needs a positive value (threads, or k)")
        return f"{kind}:{int(value)}"
    if value is not None:
        raise ValueError(f"a {kind} arm takes no value")
    return kind


def timing_command(exe: Path, *, poses: Path, rows: int, arms: Sequence[Tuple[str, str]], out_prefix: Path,
                   onnx: Optional[Path] = None, out_dim: Optional[int] = None, in_name: str = "pose",
                   out_name: str = "entrant_logits", temperature: Optional[float] = None,
                   knn: Optional[Tuple[Path, Path, int]] = None, table: Optional[Path] = None,
                   fallback: Optional[int] = None, warmup: int = 5, repeats: int = 20, inner: int = 64,
                   order_seed: int = 1, dump_answers: bool = True) -> List[str]:
    """The tool's command line. Refuses an arm whose inputs are not given, and duplicate arm names."""
    names = [name for name, _ in arms]
    if not arms or len(set(names)) != len(names):
        raise ValueError("arms must be non-empty with distinct names")
    kinds = {spec.split(":")[0] for _, spec in arms}
    if kinds - set(ARM_KINDS):
        raise ValueError(f"unknown arm kinds {sorted(kinds - set(ARM_KINDS))}")
    if kinds & {"net", "netbatch"} and (onnx is None or out_dim is None):
        raise ValueError("a net arm needs onnx and out_dim")
    if "knn" in kinds and knn is None:
        raise ValueError("a knn arm needs the kNN key and label files")
    if kinds & {"table", "single"} and fallback is None:
        raise ValueError("a table or single arm needs the fallback answer")
    if "table" in kinds and table is None:
        raise ValueError("a table arm needs the table file")
    cmd: List[str] = [str(exe), "--poses", str(poses), "--rows", str(int(rows))]
    for name, spec in arms:
        cmd += ["--arm", f"{name}={spec}"]
    if onnx is not None:
        cmd += ["--onnx", str(onnx), "--in-name", in_name, "--out-name", out_name, "--out-dim", str(int(out_dim or 0))]
        if temperature is not None:
            cmd += ["--temperature", repr(float(temperature))]
    if knn is not None:
        cmd += ["--knn-keys", str(knn[0]), "--knn-labels", str(knn[1]), "--knn-rows", str(int(knn[2]))]
    if table is not None:
        cmd += ["--table", str(table)]
    if fallback is not None:
        cmd += ["--fallback", str(int(fallback))]
    cmd += ["--warmup", str(int(warmup)), "--repeats", str(int(repeats)), "--inner", str(int(inner)),
            "--order-seed", str(int(order_seed)), "--out", str(out_prefix)]
    if dump_answers:
        cmd.append("--dump-answers")
    return cmd


def _read_csv(path: Path, columns: Sequence[str], numeric: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != tuple(columns):
            raise ValueError(f"{path}: columns {reader.fieldnames}, expected {list(columns)}")
        out: Dict[str, Dict[str, Any]] = {}
        for row in reader:
            if row["arm"] in out:
                raise ValueError(f"{path}: arm {row['arm']!r} appears twice")
            entry: Dict[str, Any] = dict(row)
            for key in numeric:
                entry[key] = float(row[key])
                if not math.isfinite(entry[key]) or entry[key] < 0.0:
                    raise ValueError(f"{path}: {key} of arm {row['arm']!r} is {row[key]!r}")
            out[row["arm"]] = entry
    if not out:
        raise ValueError(f"{path} holds no arm")
    return out


def read_summary(path: Path) -> Dict[str, Dict[str, Any]]:
    """<prefix>_summary.csv: one row per arm, the median ns per view over the timed rounds."""
    return _read_csv(path, SUMMARY_COLUMNS, SUMMARY_COLUMNS[2:])


def read_phases(path: Path) -> Dict[str, Dict[str, Any]]:
    """<prefix>_phases.csv: one row per arm, the ns of each phase summed over one untimed pass of all rows."""
    return _read_csv(path, PHASE_COLUMNS, PHASE_COLUMNS[2:])


def phase_shares(row: Mapping[str, Any]) -> Dict[str, float]:
    """Each phase's share of the arm's phase sum (0 for every phase when the sum is 0)."""
    names = ("features_ns", "lookup_ns", "infer_ns", "decide_ns")
    total = sum(float(row[n]) for n in names)
    return {n[:-3]: (float(row[n]) / total if total > 0.0 else 0.0) for n in names}


def read_answers(prefix: Path, arm: str, rows: int) -> np.ndarray:
    """<prefix>_answers_<arm>.i32: the arm's answer of every row, written by --dump-answers."""
    raw = np.frombuffer(Path(f"{prefix}_answers_{arm}.i32").read_bytes(), "<i4")
    if raw.size != rows:
        raise ValueError(f"arm {arm!r}: {raw.size} answers for {rows} rows")
    return raw.astype(np.int64)


def fastest_arm(summary: Mapping[str, Mapping[str, Any]], arms: Sequence[str]) -> str:
    """The arm with the lowest measured median among `arms` (the thread count is picked by measurement, never by a
    guess). A tie keeps the earlier arm."""
    missing = [a for a in arms if a not in summary]
    if missing or not arms:
        raise ValueError(f"arms missing from the timing summary: {missing or 'none given'}")
    return min(arms, key=lambda a: (float(summary[a]["median_ns_per_view"]), list(arms).index(a)))


# -- the counted ratio ----------------------------------------------------------------------

def unit_prices(verdict_json: Path, names: Sequence[str], key_format: str = "ms_per_composite_unit_{entrant}",
                alias: Optional[Mapping[str, str]] = None) -> Optional[np.ndarray]:
    """(len(names),) recorded ms per composite unit of each structure, from idea 55's verdict (measured on the bunny).
    `alias` maps a name without its own record to the structure it is priced as. None when any is not recorded."""
    path = Path(verdict_json)
    if not path.is_file():
        return None
    try:
        metrics = json.loads(path.read_text(encoding="utf-8")).get("key_metrics", {})
    except (OSError, ValueError):
        return None
    out = []
    for name in names:
        value = metrics.get(key_format.format(entrant=(alias or {}).get(name, name)))
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) <= 0.0:
            return None
        out.append(float(value))
    return np.array(out, np.float64)


def counted_ratio(policy_cost: np.ndarray, policy_picks: np.ndarray, baseline_cost: np.ndarray, baseline_pick: int,
                  price_ms_per_unit: np.ndarray, decision_ns_per_view: float,
                  baseline_decision_ns_per_view: float = 0.0) -> Dict[str, float]:
    """"Learned + decision vs baseline", in time. Each view's counted cost is priced at its structure's recorded time
    per unit (the walk), and the measured decision time is added per view:

        walk_ratio     sum(policy walk) / sum(baseline walk)
        counted_ratio  (sum(policy walk) + N * decision) / (sum(baseline walk) + N * baseline decision)
        decision_share N * decision / (sum(policy walk) + N * decision)

    Every input is measured: the costs by nosp_structsel, the prices by idea 55, the decision time by the tool."""
    policy_cost = np.asarray(policy_cost, np.float64)
    baseline_cost = np.asarray(baseline_cost, np.float64)
    picks = np.asarray(policy_picks, np.int64)
    price = np.asarray(price_ms_per_unit, np.float64)
    if not len(policy_cost) == len(baseline_cost) == len(picks) or not len(picks):
        raise ValueError("policy costs, picks and baseline costs must pair, and not be empty")
    if not (np.isfinite(policy_cost).all() and np.isfinite(baseline_cost).all()):
        raise ValueError("a cost is not finite: nothing is priced from an unmeasured view")
    if price.ndim != 1 or not (np.isfinite(price).all() and np.all(price > 0.0)):
        raise ValueError("time per unit must be finite and positive for every structure")
    if min(decision_ns_per_view, baseline_decision_ns_per_view) < 0.0:
        raise ValueError("a decision time is negative")
    n = float(len(picks))
    walk_ns = float((policy_cost * price[picks]).sum()) * 1e6
    base_ns = float(baseline_cost.sum()) * float(price[int(baseline_pick)]) * 1e6
    decide_ns = n * float(decision_ns_per_view)
    base_total = base_ns + n * float(baseline_decision_ns_per_view)
    if base_total <= 0.0:
        raise ValueError("the baseline's time is not positive")
    return {"walk_ratio": walk_ns / base_ns if base_ns > 0.0 else float("nan"),
            "counted_ratio": (walk_ns + decide_ns) / base_total,
            "decision_share": decide_ns / (walk_ns + decide_ns) if walk_ns + decide_ns > 0.0 else float("nan"),
            "walk_us_per_view": walk_ns / n / 1e3, "baseline_walk_us_per_view": base_ns / n / 1e3,
            "decision_us_per_view": float(decision_ns_per_view) / 1e3}


def path_shares(sources: Sequence[str], order: Sequence[str]) -> Dict[str, float]:
    """The share of the views served by each path of a fallback chain, in `order`. Refuses a source not in it."""
    sources = list(sources)
    unknown = sorted(set(sources) - set(order))
    if unknown:
        raise ValueError(f"unknown path {unknown}; expected one of {list(order)}")
    n = len(sources)
    return {name: (sources.count(name) / n if n else 0.0) for name in order}
