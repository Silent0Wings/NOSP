"""Idea 165: the configurable onion cache rule (host side, pure Python, no GPU).

The rule mirrors idea 149's V2 zone test (visibility_core.inside_ball, same float64 arithmetic) and extends it to
K stored anchors, two layers (an outer zone with a refresh age), linear or bucketed search and two protocols.
The GPU tool of this idea must make the same decisions; the tests check this rule against the pre-check's simulation
and the bucketed search against the linear search.

Buckets: a direction cell (cube-map face x quadrant, 24 cells) and a distance shell (floor(log2(dist/unit) * shells)).
A query searches its own cell and the cells one adjacency hop away, in its shell and the shells on either side.
Anchors are compared in slot order in both searches, so the first valid anchor is the same in both.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

K_MIN, K_MAX = 1, 256
SEARCHES = ("linear", "bucketed")
PROTOCOLS = ("per_view", "tour")
STORES = ("ring", "lru")
CELLS = 24  # 6 cube faces x 4 quadrants


@dataclass(frozen=True)
class OnionConfig:
    """One setting of the cache. The defaults are idea 149's V2 (one anchor, zone 2, linear, per-view reset)."""

    K: int = 1
    zone_deg: float = 2.0
    shells_per_octave: float = 2.0
    search: str = "linear"
    protocol: str = "per_view"
    store: str = "ring"
    outer_zone_deg: Optional[float] = None  # None: one layer only
    outer_refresh: Optional[int] = None  # frames a list may serve in the outer layer (needs outer_zone_deg)

    def __post_init__(self) -> None:
        if not (K_MIN <= self.K <= K_MAX) or int(self.K) != self.K:
            raise ValueError(f"K must be an integer in {K_MIN}..{K_MAX}, got {self.K}")
        if not (self.zone_deg > 0.0) or self.zone_deg > 8.0:
            raise ValueError("zone_deg must be > 0 and at most 8")
        if not (self.shells_per_octave > 0.0):
            raise ValueError("shells_per_octave must be > 0")
        if self.search not in SEARCHES:
            raise ValueError(f"search must be one of {SEARCHES}")
        if self.protocol not in PROTOCOLS:
            raise ValueError(f"protocol must be one of {PROTOCOLS}")
        if self.store not in STORES:
            raise ValueError(f"store must be one of {STORES}")
        if self.outer_zone_deg is None:
            if self.outer_refresh is not None:
                raise ValueError("outer_refresh needs outer_zone_deg")
        else:
            if not (self.outer_zone_deg > self.zone_deg) or self.outer_zone_deg > 8.0:
                raise ValueError("outer_zone_deg must be larger than zone_deg and at most 8")
            if self.outer_refresh is None or self.outer_refresh < 1:
                raise ValueError("a two-layer setting needs outer_refresh >= 1 frame")
        # the neighbour shells cover one shell either side: a ball spans at most half a shell per side only when
        # shells_per_octave >= 0.5 (the bucketed search is exact in this range, tested against the linear search)
        if self.search == "bucketed" and self.shells_per_octave < 0.5:
            raise ValueError("bucketed search needs shells_per_octave >= 0.5")

    @property
    def layered(self) -> bool:
        return self.outer_zone_deg is not None

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "OnionConfig":
        allowed = set(OnionConfig.__dataclass_fields__)
        extra = set(d) - allowed
        if extra:
            raise ValueError(f"unknown onion keys: {sorted(extra)}")
        return OnionConfig(**d)


def settings_sha256(obj: dict) -> str:
    """Canonical sha256 of a settings object (sorted keys, no spaces)."""
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def inside_ball(eye, stored, rig, zone_deg: float, shells_per_octave: float, arithmetic: str = "float64") -> bool:
    """Idea 149's V2 validity ball: within zone_deg / 2 of the stored direction, within half a distance shell.

    arithmetic "float64": double precision. "float32": the same operations as the tool's InsideBall (149's code, float),
    which the tool uses; the two differ at the exact 1 degree edge (a frame at 1.0000016 deg in double is inside in float).
    """
    if arithmetic == "float32":
        f = np.float32
        a = np.asarray(eye, f) - np.asarray(rig, f)
        b = np.asarray(stored, f) - np.asarray(rig, f)
        la = max(f(np.sqrt(np.dot(a, a))), f(1e-12))
        lb = max(f(np.sqrt(np.dot(b, b))), f(1e-12))
        cosang = min(max(f(np.dot(a, b) / (la * lb)), f(-1.0)), f(1.0))
        ang = f(np.arccos(cosang)) * f(180.0) / f(3.14159265358979)
        return bool(ang <= f(0.5) * f(zone_deg) and abs(np.log2(la / lb)) <= f(0.5) / f(shells_per_octave))
    a = np.asarray(eye, np.float64) - np.asarray(rig, np.float64)
    b = np.asarray(stored, np.float64) - np.asarray(rig, np.float64)
    la, lb = max(np.linalg.norm(a), 1e-12), max(np.linalg.norm(b), 1e-12)
    ang = np.degrees(np.arccos(np.clip(a @ b / (la * lb), -1.0, 1.0)))
    return bool(ang <= 0.5 * zone_deg and abs(np.log2(la / lb)) <= 0.5 / shells_per_octave)


def cell_of(rel) -> int:
    """Cube-map cell 0..23 of a direction: dominant axis and its sign (face), then the signs of the other two axes."""
    r = np.asarray(rel, np.float64)
    ax = int(np.argmax(np.abs(r)))
    others = [i for i in range(3) if i != ax]
    quad = (1 if r[others[0]] > 0 else 0) * 2 + (1 if r[others[1]] > 0 else 0)
    face = ax * 2 + (1 if r[ax] > 0 else 0)
    return face * 4 + quad


def shell_of(dist: float, unit: float, shells_per_octave: float) -> int:
    return int(math.floor(math.log2(max(dist, 1e-12) / unit) * shells_per_octave))


@lru_cache(maxsize=None)
def cell_adjacency() -> Tuple[frozenset, ...]:
    """For each cell, the cells one hop away, found on a 0.5 degree lat-long grid (a cell touches its neighbour
    where two grid points of different cells are next to each other). Deterministic; no sampling noise."""
    lat = np.radians(np.arange(-89.75, 90.0, 0.5))
    lon = np.radians(np.arange(-179.75, 180.0, 0.5))
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    d = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1)
    flat = d.reshape(-1, 3)
    cells = np.array([cell_of(v) for v in flat]).reshape(d.shape[:2])
    adj = [set() for _ in range(CELLS)]
    # neighbours along longitude, including the wrap at +-180 degrees, and along latitude
    pairs = ((cells[:, :-1], cells[:, 1:]), (cells[:, -1:], cells[:, :1]), (cells[:-1, :], cells[1:, :]))
    for a, b in pairs:
        diff = a != b
        for x, y in zip(a[diff].tolist(), b[diff].tolist()):
            adj[x].add(y)
            adj[y].add(x)
    return tuple(frozenset(s) for s in adj)


def bucket_neighbours(cell: int, shell: int) -> List[Tuple[int, int]]:
    """Buckets a query searches: its cell and the cells one hop away, in its shell and the shells on either side."""
    cells = [cell] + sorted(cell_adjacency()[cell])
    return [(c, s) for c in cells for s in (shell - 1, shell, shell + 1)]


class OnionCache:
    """K stored lists (anchors). A stored anchor is its eye position, its frame and its bucket. The list itself lives
    on the GPU in the tool; here only the decision is made."""

    def __init__(self, cfg: OnionConfig, rig, unit: float, arithmetic: str = "float64") -> None:
        self.cfg = cfg
        self.rig = np.asarray(rig, np.float64)
        self.unit = float(unit)
        self.arithmetic = arithmetic  # the zone test: "float64", or "float32" to match the tool
        self.reset()

    def _inside(self, eye, stored, zone_deg: float) -> bool:
        return inside_ball(eye, stored, self.rig, zone_deg, self.cfg.shells_per_octave, self.arithmetic)

    def reset(self) -> None:
        K = self.cfg.K
        self.eye: List[Optional[np.ndarray]] = [None] * K
        self.frame = [-1] * K
        self.used = [-1] * K  # last use (LRU)
        self.bucket: List[Optional[Tuple[int, int]]] = [None] * K
        self.index: Dict[Tuple[int, int], List[int]] = {}
        self.ring_next = 0
        self.clock = 0

    # ---- the store --------------------------------------------------------------------------------------------
    def _slot_for_store(self) -> int:
        for s in range(self.cfg.K):
            if self.eye[s] is None:
                return s
        if self.cfg.store == "ring":
            s = self.ring_next
            self.ring_next = (self.ring_next + 1) % self.cfg.K
            return s
        return int(np.argmin(np.asarray(self.used)))  # lru: the least recently used slot

    def _put(self, slot: int, eye, frame: int) -> None:
        if self.eye[slot] is not None and self.bucket[slot] is not None:
            self.index[self.bucket[slot]].remove(slot)
        e = np.asarray(eye, np.float64)
        rel = e - self.rig
        dist = float(np.linalg.norm(rel))
        b = (cell_of(rel), shell_of(dist, self.unit, self.cfg.shells_per_octave))
        self.eye[slot], self.frame[slot], self.bucket[slot] = e, frame, b
        self.clock += 1
        self.used[slot] = self.clock
        self.index.setdefault(b, []).append(slot)
        self.index[b].sort()

    def store(self, eye, frame: int) -> int:
        slot = self._slot_for_store()
        self._put(slot, eye, frame)
        return slot

    # ---- the lookup -------------------------------------------------------------------------------------------
    def _candidates(self, eye) -> List[int]:
        """Slot order. Linear: every stored slot. Bucketed: the slots in the query's neighbour buckets."""
        if self.cfg.search == "linear":
            return [s for s in range(self.cfg.K) if self.eye[s] is not None]
        rel = np.asarray(eye, np.float64) - self.rig
        b = (cell_of(rel), shell_of(float(np.linalg.norm(rel)), self.unit, self.cfg.shells_per_octave))
        out: List[int] = []
        for nb in bucket_neighbours(*b):
            out.extend(self.index.get(nb, []))
        return sorted(out)

    def lookup(self, eye, frame: int) -> Tuple[Optional[int], Optional[str], int]:
        """Returns (slot, layer, comparisons). layer: 'inner', 'outer' or None (miss). comparisons: candidates tested."""
        cands = self._candidates(eye)
        comparisons = 0
        for s in cands:
            comparisons += 1
            if self._inside(eye, self.eye[s], self.cfg.zone_deg):
                return s, "inner", comparisons
        if self.cfg.layered:
            for s in cands:
                if frame - self.frame[s] >= self.cfg.outer_refresh:
                    continue
                comparisons += 1
                if self._inside(eye, self.eye[s], self.cfg.outer_zone_deg):
                    return s, "outer", comparisons
        return None, None, comparisons

    def step(self, eye, frame: int) -> dict:
        """One camera frame: lookup, and a network run plus a store on a miss. Returns what the frame cost."""
        slot, layer, comparisons = self.lookup(eye, frame)
        runs = 0
        if slot is None:
            slot = self.store(eye, frame)
            runs = 1
        else:
            self.clock += 1
            self.used[slot] = self.clock
        return dict(hit=layer is not None, layer=layer, runs=runs, slot=slot, comparisons=comparisons)


def split_tour_order(view_ids: Sequence[int], seed: int) -> List[int]:
    """Seeded visiting order of the views for the tour protocol (a permutation; the same seed gives the same order)."""
    rng = np.random.default_rng(seed)
    return [int(view_ids[i]) for i in rng.permutation(len(view_ids))]


def slerp_path(eye_a, eye_b, rig, frames: int) -> np.ndarray:
    """A short connecting path between two camera positions: the direction turns along the great circle, the distance
    changes log-linearly. frames points, the first at eye_a, the last at eye_b."""
    rig = np.asarray(rig, np.float64)
    a = np.asarray(eye_a, np.float64) - rig
    b = np.asarray(eye_b, np.float64) - rig
    ra, rb = np.linalg.norm(a), np.linalg.norm(b)
    da, db = a / ra, b / rb
    om = math.acos(float(np.clip(da @ db, -1.0, 1.0)))
    out = []
    for k in range(frames):
        t = k / max(frames - 1, 1)
        if om < 1e-12:
            d = da
        else:
            d = (math.sin((1 - t) * om) * da + math.sin(t * om) * db) / math.sin(om)
        r = math.exp((1 - t) * math.log(ra) + t * math.log(rb))
        out.append(rig + d / np.linalg.norm(d) * r)
    return np.asarray(out)


def split_tuning_directions(held_dirs, n: int, seed: int, min_sep_deg: float = 5.0) -> np.ndarray:
    """Tuning views are drawn as uniform random unit directions from the rig (normal samples, normalised), each one at
    least min_sep_deg from every held-out direction and from the tuning directions already drawn. Seeded."""
    held = np.asarray(held_dirs, np.float64)
    held = held / np.linalg.norm(held, axis=1, keepdims=True)
    cos_min = math.cos(math.radians(min_sep_deg))
    rng = np.random.default_rng(seed)
    out: List[np.ndarray] = []
    tries = 0
    while len(out) < n:
        tries += 1
        if tries > 100000 * n:
            raise RuntimeError("could not draw tuning directions with this separation")
        v = rng.normal(size=3)
        v /= np.linalg.norm(v)
        if np.any(held @ v >= cos_min):
            continue
        if out and np.any(np.asarray(out) @ v >= cos_min):
            continue
        out.append(v)
    return np.asarray(out)


class HeldOutGuard:
    """The tuning step reads views through this guard. A held-out view id raises; the tuning code never sees one."""

    def __init__(self, held_ids) -> None:
        self.held = frozenset(int(v) for v in held_ids)

    def tuning_view(self, view_id: int) -> int:
        if int(view_id) in self.held:
            raise PermissionError(f"view {view_id} is held out and may not be read by tuning")
        return int(view_id)


def freeze_settings(path, chosen: dict, grid_meta: dict) -> str:
    """Writes the one chosen setting per protocol with its sha256, before any held-out timing. Returns the sha256."""
    body = {"chosen": chosen, "grid": grid_meta}
    digest = settings_sha256(body)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"settings": body, "sha256": digest}, f, indent=1, sort_keys=True)
    return digest


def verify_frozen(path) -> str:
    """Recomputes the sha256 of a frozen settings file. Raises if it was changed after freezing."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    digest = settings_sha256(doc["settings"])
    if digest != doc["sha256"]:
        raise ValueError(f"frozen settings changed: {digest} != {doc['sha256']}")
    return digest


def grid(protocols=PROTOCOLS, ks=(1, 4, 16, 64), zones=(1.0, 2.0, 4.0), searches=SEARCHES) -> List[OnionConfig]:
    """The tuning grid: K x zone x search, for each protocol (24 points per protocol at the defaults)."""
    out = []
    for p in protocols:
        for k in ks:
            for z in zones:
                for s in searches:
                    out.append(OnionConfig(K=k, zone_deg=z, search=s, protocol=p))
    return out
