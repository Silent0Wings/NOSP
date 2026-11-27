"""Idea 213: the timed cache rule (arm `shared`, and `per_copy` with the same rule), as a numpy replay for the parity check.
Copied from idea 209's scripts/timed_core.py with FIX B (idea 213): the shared arm's owner is the copy's MESH (one table per
mesh, as the tool keeps one per mesh), not one table for the whole scene. Before the fix, copies of different meshes
collided on one key in a mixed scene. Single-mesh scenes are unchanged (every copy has mesh 0).
No GPU, nothing trained, no network. Random draws are not used here.

The rule (the tool's SharedFrame in cpp/src/x213_shared.hpp is the same code):
  * lookups see the cache as it stood at the START of the frame;
  * a kept copy is a HIT when (a) its HELD entry (the entry it last used) has its eye inside that entry's ball, or
    (b) the table entry of its key (owner: the copy's mesh for `shared`, the copy for `per_copy`) has its eye inside the ball.
    Otherwise it is a MISS. The keys and zones are idea 200's (lod_core.lod_keys, distance-aware zone);
  * the distinct missing (owner, key) pairs are ranked by their best asker's screen size ((1 / distance in units)^2,
    largest first, ties by the smaller copy index); the first `budget` (16) are answered;
  * an answer is a NEW pool entry (no entry is overwritten in place). It becomes the table entry of its key and the held
    entry of every copy that uses it this frame (the copies whose eye lies in its ball);
  * a miss not covered by an answer this frame is drawn WHOLE; its held entry is left as it was.
  * capacity is unbounded (the pool keeps every entry until a reset).

The parity check feeds this function the kept copies' object-frame eyes exactly as the tool wrote them (%.9g), so the
replay and the tool start from the same float32 values.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

IDEA200_SCRIPTS = Path(__file__).resolve().parents[2] / "200_many_copies_shared_onion" / "scripts"
if str(IDEA200_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(IDEA200_SCRIPTS))
import lod_core as L200  # noqa: E402  (idea 200, pinned in configs/many_copies_timed.json)

Z0 = 2.0          # degrees at the nearest shell
D0 = 2.0          # units
P_AWARE = 1.0     # doubling per octave of distance
ZMAX = 32.0       # ceiling in degrees
SPO = 2.0         # shells per octave
SCALE = 1.0       # leave scale
BUDGET = 16       # answers per frame

BYTES_PER_ENTRY = 3 * 8 + 8 + 8 + 8   # host record of one entry: eye (3 float64), zone, answerer, key (for the report)


def zone_table(shells: List[int], z0: float = Z0, d0: float = D0, p: float = P_AWARE, zmax: float = ZMAX,
               spo: float = SPO) -> Dict[int, float]:
    """The zone (degrees) of each distance shell, the value the key and the validity ball use."""
    zones = L200.zone_of_shell(np.asarray(shells, np.int64), z0, d0, p, zmax, spo)
    return {int(s): float(z) for s, z in zip(shells, zones)}


def screen_of(dist_units: float) -> float:
    """Projected size of a copy, proportional to (unit radius / distance) ** 2; distance in units of the unit radius."""
    return 1.0 / (float(dist_units) ** 2)


def _inside(e: np.ndarray, s: np.ndarray, rig: np.ndarray, zone: float, spo: float, scale: float) -> bool:
    return bool(L200.inside_z(e.reshape(1, 3), s.reshape(1, 3), rig.reshape(1, 3), np.array([zone]), spo, scale)[0])


def timed_replay(eo: np.ndarray, kept: np.ndarray, mesh_of: np.ndarray, rig: np.ndarray, unit: np.ndarray, *,
                 per_copy: bool = False, z0: float = Z0, d0: float = D0, p: float = P_AWARE, zmax: float = ZMAX,
                 spo: float = SPO, scale: float = SCALE, budget: Optional[int] = BUDGET,
                 record: bool = False) -> Dict[str, Any]:
    """Replays one camera path through the timed rule.

    eo (F, C, 3) object-frame eyes; kept (F, C) bool; mesh_of (C,) mesh index of each copy; rig (C, 3) object-frame rig
    centre; unit (C,) unit radius. per_copy=True: owner is the copy (one table per object), else the copy's mesh (one table
    per mesh, fix B). budget None = unbounded.
    Returns the per-frame counts and totals; record=True adds the answer events.
    """
    eo = np.asarray(eo, np.float64)
    kept = np.asarray(kept, bool)
    mesh_of = np.asarray(mesh_of, np.int64)
    rig = np.asarray(rig, np.float64)
    unit = np.asarray(unit, np.float64)
    F, C, _ = eo.shape
    pool: List[Dict[str, Any]] = []                 # every entry: eye, zone, owner, key
    table: Dict[Tuple[int, int], int] = {}         # (owner, key) -> pool index (the table entry of the key)
    held: List[Optional[int]] = [None] * C         # per copy: the pool index it last used
    frames: List[Dict[str, int]] = []
    events: List[Tuple[int, int, int, int, int]] = []
    for f in range(F):
        key, _shell, zone, du = L200.lod_keys(eo[f], rig, unit, z0, d0, p, zmax, spo)
        hits = held_hits = 0
        miss_copies: List[int] = []
        use: Dict[int, int] = {}                    # copy -> pool index it uses this frame (hit or answer)
        for c in np.flatnonzero(kept[f]):
            c = int(c)
            owner = c if per_copy else int(mesh_of[c])
            hidx = held[c]
            if hidx is not None and pool[hidx]["owner"] == owner and _inside(eo[f, c], pool[hidx]["eye"], rig[c],
                                                                              pool[hidx]["zone"], spo, scale):
                hits += 1
                held_hits += 1
                use[c] = hidx
                continue
            tidx = table.get((owner, int(key[c])))
            if tidx is not None and _inside(eo[f, c], pool[tidx]["eye"], rig[c], pool[tidx]["zone"], spo, scale):
                hits += 1
                use[c] = tidx
                continue
            miss_copies.append(c)
        # The distinct missing pairs, ranked by their best asker's screen (largest first, ties by copy index).
        best: Dict[Tuple[int, int], Tuple[float, int]] = {}
        for c in miss_copies:
            owner = c if per_copy else int(mesh_of[c])
            k = (owner, int(key[c]))
            s = screen_of(du[c])
            if k not in best or (s, -c) > (best[k][0], -best[k][1]):
                best[k] = (s, c)
        ordered = sorted(best.keys(), key=lambda kk: (-best[kk][0], best[kk][1]))
        answer_keys = ordered if budget is None else ordered[:int(budget)]
        fresh: Dict[Tuple[int, int], int] = {}
        for k in answer_keys:
            c = best[k][1]
            pool.append({"eye": eo[f, c].copy(), "zone": float(zone[c]), "owner": k[0], "key": k[1], "answerer": c})
            fresh[k] = len(pool) - 1
            events.append((f, k[0], int(mesh_of[c]), k[1], c))
        whole = 0
        for c in miss_copies:
            owner = c if per_copy else int(mesh_of[c])
            fidx = fresh.get((owner, int(key[c])))
            if fidx is not None and _inside(eo[f, c], pool[fidx]["eye"], rig[c], pool[fidx]["zone"], spo, scale):
                use[c] = fidx          # answered this frame: uses the answered entry
            else:
                whole += 1
        # End of frame: the copies hold what they used; each answer is its key's table entry.
        for c, idx in use.items():
            held[c] = idx
        for k, idx in fresh.items():
            table[k] = idx
        frames.append({"kept": int(kept[f].sum()), "hits": hits, "held_hits": held_hits, "misses": len(miss_copies),
                       "answered": len(miss_copies) - whole, "whole": whole, "calls": len(answer_keys),
                       "entries": len(pool)})
    total = {k: int(sum(fr[k] for fr in frames)) for k in ("kept", "hits", "held_hits", "misses", "answered", "whole", "calls")}
    total["batches"] = int(sum(1 for fr in frames if fr["calls"] > 0))
    total["entries_end"] = len(pool)
    total["bytes_end"] = len(pool) * BYTES_PER_ENTRY
    out: Dict[str, Any] = {"frames": frames, "total": total}
    if record:
        out["events"] = events
    return out


def hit_rate(hits: int, lookups: int) -> float:
    """Hits per kept lookup (0 when nothing was kept)."""
    return float(hits) / float(lookups) if lookups else 0.0


def share_whole(whole: int, kept: int) -> float:
    """Share of kept copies that were drawn whole."""
    return float(whole) / float(kept) if kept else 0.0
