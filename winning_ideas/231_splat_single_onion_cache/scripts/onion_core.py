"""Idea 231 -- pure helpers for one multi-dimensional onion cache (numpy and the standard library only; no tool, no
GPU). Files are read and written only by write_onion and read_onion here, and by CC.write_policy through idea 230's
cells_core (imported by path, read only).

  make_zkey, zone_parts, in_domain, domain_of
                                      the five-part zone key of plan 2.B and its stored domain
  build_layer0, build_layer1, build_layer2, merge_layers
                                      the three layers, built from train views only (plan 2.B)
  slot_of, table_from, table_find, table_store
                                      the open-addressing table of plan 3.4 (numpy twin of the C++ table)
  reference_route                     the route choice of OnionDecide (plan 3.4), for the parity checks
  rung_in_force                       the level rung of each calib view's zone, for the contrib_eps renders
  ladder_policy                       a policy file with an empty cache, for the oracle renders (plan 3.7)
  pick_contrib_eps                    the contrib_eps rule of decision 396 (plan 2.B)
  pick_const_best                     the best constant rung of a scene, the gated baseline (decision 397)
  hidden_contrib                      the cells hidden that had a contribution (plan 3.9)
  gate_row_two                        the gate row against const_best (decision 397; plan 1 and 3.7)
  pick_net_tau, pick_zone_margin      the network and level calibration rules (plan 2.B)
  memory_mb                           the memory of the files and of the table (plan 3.7)
  write_onion, read_onion             the onion file of plan 3.4
  pack_mask, unpack_mask              the 64-word mask words (idea 230's, re-exported; both accept 2-D input)

Zone key of this idea (plan 2.B), one 32-bit number:
  az | el << 8 | di << 16 | ly << 24 | lp << 28
with az the azimuth bin (0..23 in use), el the elevation bin (stored as 0..255), di the stored distance bin (the signed
log bin plus 128), ly and lp the two look bins (0..15; the centre bin is 8). This differs from idea 230's key, which
has one 8-bit direction field at bit 24; the look bins are the five-part key of this idea.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_SCRIPTS_230 = Path(__file__).resolve().parents[2] / "230_splat_cells_view_stop" / "scripts"
if str(_SCRIPTS_230) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_230))

import cells_core as CC  # noqa: E402  (idea 230's helpers, read only; it imports idea 220's stop_core by path)

pack_mask = CC.pack_mask
unpack_mask = CC.unpack_mask
MASK_WORDS = CC.MASK_WORDS
MASK_BITS = CC.MASK_BITS
MAX_LADDER = CC.MAX_LADDER

ONION_MAGIC = 2311
ONION_VERSION = 1
CAPACITY = 1024
STORE_LIMIT = 512
MAX_PROBES = 18
LOOK_BINS = 16
LOOK_CENTRE = 8
KEY_EMPTY = 0xFFFFFFFF
HEAD_WORDS = 16                                   # int32 words of the file head (plan 3.4)
PAR_WORDS = 8                                     # float32 words of the parameter block (plan 3.4)
ENTRY_BYTES = 4 + 4 + 4 + 8 * MASK_WORDS          # key, tag, rung, 64 mask words: 524 bytes
HEADER_BYTES = 16 * 4 + 8 * 4 + 8 * 4 + 4 * 4 + 4 * 4 + 8 * MASK_WORDS   # 672 bytes before the entries
TAG_L0 = 0
TAG_L1 = 1
TAG_WRITTEN = 3
ROUTES = {"none": -1, "l0": 0, "l1": 1, "l2": 2, "written": 3, "model": 4, "outside": 5}
ONION_KINDS = ("onion", "onion_cold", "onion_net", "no_layers")
_BYTES_PER_MB = 1.0e6


# -- zone keys (plan 2.B) ----------------------------------------------------------------------------------------------

def make_zkey(az: int, el: int, di: int, ly: int, lp: int) -> int:
    """The 32-bit zone key of the five parts, in the packing of this module. Raises on a part outside its field."""
    parts = (int(az), int(el), int(di), int(ly), int(lp))
    names = ("az", "el", "di", "ly", "lp")
    limits = (255, 255, 255, LOOK_BINS - 1, LOOK_BINS - 1)
    for name, v, hi in zip(names, parts, limits):
        if not 0 <= v <= hi:
            raise ValueError(f"the {name} bin {v} is outside 0..{hi}")
    return parts[0] | (parts[1] << 8) | (parts[2] << 16) | (parts[3] << 24) | (parts[4] << 28)


def zone_parts(zkey: int) -> Tuple[int, int, int, int, int]:
    """(az, el, di, ly, lp) of a zone key. The distance bin is the stored value (signed bin plus 128)."""
    k = int(zkey)
    if not 0 <= k < 2 ** 32:
        raise ValueError(f"a zone key is a 32-bit unsigned number: {zkey!r}")
    return k & 0xFF, (k >> 8) & 0xFF, (k >> 16) & 0xFF, (k >> 24) & 0xF, (k >> 28) & 0xF


def _check_dom(dom: Sequence[int]) -> List[int]:
    """The domain as four ints [el_lo, el_hi, di_lo, di_hi]; raises when it is not that shape or is empty."""
    d = [int(v) for v in dom]
    if len(d) != 4 or d[0] > d[1] or d[2] > d[3]:
        raise ValueError(f"a domain is [el_lo, el_hi, di_lo, di_hi] with lo <= hi: {dom!r}")
    return d


def in_domain(zkey: int, dom: Sequence[int]) -> bool:
    """True when the key's elevation and distance bins are inside the domain and its look bins are the centre ones
    (plan 2.B: outside the domain nothing is stored or predicted)."""
    _, el, di, ly, lp = zone_parts(zkey)
    d = _check_dom(dom)
    return ly == LOOK_CENTRE and lp == LOOK_CENTRE and d[0] <= el <= d[1] and d[2] <= di <= d[3]


def domain_of(zkeys: Any) -> List[int]:
    """The domain [el_lo, el_hi, di_lo, di_hi] covered by the train keys (their elevation and distance bins, all keys)."""
    ks = np.asarray(zkeys, dtype=np.int64).reshape(-1)
    if ks.size == 0:
        raise ValueError("no train keys: the domain is empty")
    parts = [zone_parts(int(k)) for k in ks]
    els = [p[1] for p in parts]
    dis = [p[2] for p in parts]
    return [min(els), max(els), min(dis), max(dis)]


def _is_centre(ks: np.ndarray) -> np.ndarray:
    """Bool per key: both look bins are the centre bin."""
    return (((ks >> 24) & 0xF) == LOOK_CENTRE) & (((ks >> 28) & 0xF) == LOOK_CENTRE)


def _nine_zones(zkey: int, az_bins: int) -> List[int]:
    """The 9 zones of a key: azimuth and elevation bin each plus or minus 1, same distance and look bins. The azimuth
    wraps modulo az_bins, the elevation does not (bins below 0 or above 255 are dropped). Sorted."""
    az, el, di, ly, lp = zone_parts(zkey)
    out = set()
    for da in (-1, 0, 1):
        for de in (-1, 0, 1):
            e = el + de
            if 0 <= e <= 255:
                out.add(make_zkey((az + da) % int(az_bins), e, di, ly, lp))
    return sorted(out)


def _as_keys(zkeys: Any) -> np.ndarray:
    """The keys as one int64 vector."""
    return np.asarray(zkeys, dtype=np.int64).reshape(-1)


def _check_views(ks: np.ndarray, nd: np.ndarray, rg: np.ndarray) -> None:
    """keys (views,), need (views, cells) and rungs (views,) must describe the same views."""
    if nd.ndim != 2 or nd.shape[0] != ks.size or rg.size != ks.size:
        raise ValueError("keys, need and rungs must describe the same views")


def _pack_layer(rows: List[Tuple[int, int, int, np.ndarray, int, int]]) -> Dict[str, Any]:
    """A layer dict from rows (key, tag, rung, packed mask (64,), own views, zone views), sorted by key."""
    rows = sorted(rows, key=lambda r: r[0])
    keys = np.asarray([r[0] for r in rows], dtype=np.uint32)
    tags = np.asarray([r[1] for r in rows], dtype=np.int32)
    rungs = np.asarray([r[2] for r in rows], dtype=np.int32)
    masks = np.stack([r[3] for r in rows]).astype(np.uint64) if rows else np.zeros((0, MASK_WORDS), dtype=np.uint64)
    return {"keys": keys, "tags": tags, "rungs": rungs, "masks": masks,
            "own": [int(r[4]) for r in rows], "zone": [int(r[5]) for r in rows]}


# -- the three layers (plan 2.B) ---------------------------------------------------------------------------------------

def build_layer0(zkeys: Any, need: Any, rungs: Any, *, cell_ring: int, nbr_start: Any, nbr: Any, min_own: int,
                 extra: int) -> Dict[str, Any]:
    """Layer 0, own zone: for each centre-look key with at least min_own train views of exactly that key, the OR of
    their needed cells grown by cell_ring rings; rung = the smallest L* of those views minus extra, at 0 or more.
    Keys with a look bin that is not the centre one are not built (they are never looked up)."""
    ks = _as_keys(zkeys)
    nd = np.asarray(need, dtype=bool)
    rg = np.asarray(rungs, dtype=np.int64).reshape(-1)
    _check_views(ks, nd, rg)
    centre = _is_centre(ks)
    rows = []
    for k in sorted(set(int(v) for v in ks[centre])):
        sel = ks == k
        n_own = int(np.count_nonzero(sel))
        if n_own < int(min_own):
            continue
        mask = dilate_cells(nd[sel].any(axis=0), nbr_start, nbr, cell_ring)
        rows.append((k, TAG_L0, max(0, int(rg[sel].min()) - int(extra)), CC.pack_mask(mask), n_own, n_own))
    return _pack_layer(rows)


def build_layer1(zkeys: Any, need: Any, rungs: Any, *, cell_ring: int, nbr_start: Any, nbr: Any, az_bins: int,
                 min_zone: int, dom: Sequence[int], extra: int) -> Dict[str, Any]:
    """Layer 1, ring merged: for every centre-look zone inside dom whose 9 zones (see _nine_zones) hold at least
    min_zone train views, the OR of the needed cells of those views, grown by cell_ring rings; rung = their smallest
    L* minus extra, at 0 or more. The candidate zones are enumerated from dom, so zones with no train view of their
    own can still get an entry. Own and zone counts are reported per entry."""
    ks = _as_keys(zkeys)
    nd = np.asarray(need, dtype=bool)
    rg = np.asarray(rungs, dtype=np.int64).reshape(-1)
    _check_views(ks, nd, rg)
    d = _check_dom(dom)
    centre = _is_centre(ks)
    ks_c = ks[centre]
    nd_c = nd[centre]
    rg_c = rg[centre]
    rows = []
    for el in range(d[0], d[1] + 1):
        for di in range(d[2], d[3] + 1):
            for az in range(int(az_bins)):
                cand = make_zkey(az, el, di, LOOK_CENTRE, LOOK_CENTRE)
                nine = np.asarray(_nine_zones(cand, az_bins), dtype=np.int64)
                sel = np.isin(ks_c, nine)
                n_zone = int(np.count_nonzero(sel))
                if n_zone < int(min_zone):
                    continue
                n_own = int(np.count_nonzero(ks_c == cand))
                mask = dilate_cells(nd_c[sel].any(axis=0), nbr_start, nbr, cell_ring)
                rung = max(0, int(rg_c[sel].min()) - int(extra))
                rows.append((cand, TAG_L1, rung, CC.pack_mask(mask), n_own, n_zone))
    return _pack_layer(rows)


def build_layer2(need: Any, *, cell_ring: int, nbr_start: Any, nbr: Any) -> np.ndarray:
    """Layer 2, whole scene: the OR of the needed cells of all train views, grown by cell_ring rings. Bool (cells,)."""
    nd = np.asarray(need, dtype=bool)
    if nd.ndim != 2 or nd.shape[0] == 0:
        raise ValueError("need must be a non-empty (views, cells) bool table")
    return dilate_cells(nd.any(axis=0), nbr_start, nbr, cell_ring)


def dilate_cells(mask: Any, nbr_start: Any, nbr: Any, rings: int) -> np.ndarray:
    """Idea 230's dilate: the mask grown by rings rings of neighbour cells (CSR neighbour lists)."""
    return CC.dilate(mask, nbr_start, nbr, int(rings))


def merge_layers(l0: Dict[str, Any], l1: Dict[str, Any]) -> Dict[str, Any]:
    """One entry per zone key: the layer 0 entry when the zone has one, else its layer 1 entry. Sorted by key."""
    rows = []
    seen = set()
    for i, k in enumerate(l0["keys"]):
        seen.add(int(k))
        rows.append((int(k), int(l0["tags"][i]), int(l0["rungs"][i]), l0["masks"][i], l0["own"][i], l0["zone"][i]))
    for i, k in enumerate(l1["keys"]):
        if int(k) not in seen:
            rows.append((int(k), int(l1["tags"][i]), int(l1["rungs"][i]), l1["masks"][i], l1["own"][i],
                         l1["zone"][i]))
    return _pack_layer(rows)


# -- the table (plan 3.4) ----------------------------------------------------------------------------------------------

def slot_of(zkey: int, capacity: int = CAPACITY) -> int:
    """The first slot of a key: (key * 2654435761) mod 2**32, shifted down to log2(capacity) bits (plan 2.B)."""
    cap = int(capacity)
    if cap < 1 or cap & (cap - 1):
        raise ValueError("the table capacity must be a power of two")
    shift = 32 - (cap.bit_length() - 1)
    return ((int(zkey) * 2654435761) & 0xFFFFFFFF) >> shift


def _free_slot(table: Dict[str, Any], zkey: int) -> int:
    """The first empty slot on the probe sequence of a key (linear steps)."""
    cap = int(table["capacity"])
    slot = slot_of(zkey, cap)
    for _ in range(cap):
        if int(table["key"][slot]) == KEY_EMPTY:
            return slot
        slot = (slot + 1) % cap
    raise RuntimeError("the table has no empty slot")


def table_from(onion: Dict[str, Any], drop_layer1: bool = False) -> Dict[str, Any]:
    """The numpy twin of OnionTable after Load: the file's entries inserted in file order. With drop_layer1 the tag 1
    entries are not inserted (arm no_layers). Keys: capacity, key (uint32), tag (int32, -1 when empty), rung (int32),
    mask (uint64 (capacity, 64)), used (int)."""
    cap = int(onion["capacity"])
    table = {"capacity": cap,
             "key": np.full(cap, KEY_EMPTY, dtype=np.uint32),
             "tag": np.full(cap, -1, dtype=np.int32),
             "rung": np.zeros(cap, dtype=np.int32),
             "mask": np.zeros((cap, MASK_WORDS), dtype=np.uint64),
             "used": 0}
    keys = _flat(onion["key"], "<u4")
    tags = _flat(onion["tag"], "<i4")
    rungs = _flat(onion["rung"], "<i4")
    masks = _flat(onion["mask"], "<u8", MASK_WORDS)
    for i in range(keys.size):
        if drop_layer1 and int(tags[i]) == TAG_L1:
            continue
        slot = _free_slot(table, int(keys[i]))
        table["key"][slot] = keys[i]
        table["tag"][slot] = tags[i]
        table["rung"][slot] = rungs[i]
        table["mask"][slot] = masks[i]
        table["used"] += 1
    return table


def table_find(table: Dict[str, Any], zkey: int) -> int:
    """The slot of a key, or -1 when the probe sequence meets an empty slot first."""
    if int(zkey) == KEY_EMPTY:
        raise ValueError("the empty marker is not a zone key")
    cap = int(table["capacity"])
    slot = slot_of(zkey, cap)
    for _ in range(cap):
        k = int(table["key"][slot])
        if k == int(zkey):
            return slot
        if k == KEY_EMPTY:
            return -1
        slot = (slot + 1) % cap
    return -1


def table_store(table: Dict[str, Any], zkey: int, rung: int, mask: Any) -> bool:
    """Write-back of a model answer (tag 3). Refused, with no change, when the table already holds 512 entries or
    the key is already stored (plan 2.B, 3.4). Returns True when a slot was written."""
    if int(zkey) == KEY_EMPTY:
        raise ValueError("the empty marker is not a zone key")
    if int(rung) < 0:
        raise ValueError("a stored rung is 0 or more")
    if int(table["used"]) >= STORE_LIMIT:
        return False
    if table_find(table, zkey) >= 0:
        return False
    slot = _free_slot(table, zkey)
    table["key"][slot] = np.uint32(int(zkey))
    table["tag"][slot] = TAG_WRITTEN
    table["rung"][slot] = int(rung)
    table["mask"][slot] = np.asarray(mask, dtype=np.uint64).reshape(MASK_WORDS)
    table["used"] = int(table["used"]) + 1
    return True


def _usable(kind: str, onion: Dict[str, Any], have_model: bool, have_net: bool) -> bool:
    """True when the answer of the kind's miss path exists: the network for onion_net, the trees otherwise."""
    if kind == "onion_net":
        return bool(int(onion["net_ok"])) and bool(have_net)
    return bool(int(onion["model_ok"])) and bool(have_model)


def _miss_route(kind: str, onion: Dict[str, Any], have_model: bool, have_net: bool) -> str:
    """The route of a miss through the models (step 3) or, when they cannot answer, layer 2 or the baseline (step 4)."""
    if _usable(kind, onion, have_model, have_net):
        return "model"
    return "outside" if kind == "no_layers" else "l2"


def reference_route(onion: Dict[str, Any], table: Dict[str, Any], zkey: int, kind: str, force: int = -1, *,
                    have_model: bool = True, have_net: bool = True) -> str:
    """The route OnionDecide takes (plan 3.4), as a name from ROUTES. It does not write: a 'model' route is written
    back by the caller with table_store. force: -1 none, 0 layer 0 only, 1 layer 1 only, 2 layer 2 (skip the lookup
    and the models), 4 the models (skip the lookup, no write-back is implied). have_model and have_net say whether the
    tree and network objects exist in the run."""
    if kind not in ONION_KINDS:
        raise ValueError(f"unknown onion arm kind: {kind!r}")
    if not in_domain(zkey, onion["dom"]):
        return "outside"
    if force in (0, 1):
        slot = table_find(table, zkey)
        want = TAG_L0 if force == 0 else TAG_L1
        if slot >= 0 and int(table["tag"][slot]) == want:
            return "l0" if force == 0 else "l1"
        return "outside"
    if force == 2:
        return "outside" if kind == "no_layers" else "l2"
    if force == 4:
        return _miss_route(kind, onion, have_model, have_net)
    slot = table_find(table, zkey)
    if slot >= 0:
        tag = int(table["tag"][slot])
        if tag == TAG_L0:
            return "l0"
        if tag == TAG_L1:
            return "l1"
        if tag == TAG_WRITTEN:
            return "written"
        raise ValueError(f"a table slot holds tag {tag}")
    return _miss_route(kind, onion, have_model, have_net)


# -- calibration rules (plan 2.B and decision 396) ---------------------------------------------------------------------

def rung_in_force(zkeys: Any, layer1: Dict[str, Any]) -> np.ndarray:
    """Per view, the rung of its zone in a layer 1 dict built with extra 0; 0 when the zone has no layer 1 entry.
    Returns int64 (views,)."""
    ks = _as_keys(zkeys)
    lk = np.asarray(layer1["keys"], dtype=np.int64).reshape(-1)
    lr = np.asarray(layer1["rungs"], dtype=np.int64).reshape(-1)
    table = {int(k): int(r) for k, r in zip(lk, lr)}
    return np.asarray([table.get(int(k), 0) for k in ks], dtype=np.int64)


def ladder_policy(cells: int, ladder: Any, key: Dict[str, Any]) -> Dict[str, Any]:
    """A policy dict for CC.write_policy with an empty cache and one single-leaf tree per family. The level leaf is
    log10(ladder[0]), so the policy alone gives rung 0; the oracle renders take the rung from their oracle file. The
    key dict holds idea 230's policy values: az_step_deg, el_step_deg, dist_log_step, off_axis_deg."""
    cells = int(cells)
    lad = np.asarray(ladder, dtype=np.float64).reshape(-1)
    if lad.size < 1 or lad.size > MAX_LADDER:
        raise ValueError(f"the ladder holds 1..{MAX_LADDER} rungs")
    leaf_rf = {"roots": np.array([0], dtype=np.int32), "feature": np.array([-1], dtype=np.int32),
               "thr": np.zeros(1, dtype=np.float32), "left": np.array([-1], dtype=np.int32),
               "right": np.array([-1], dtype=np.int32), "leaf_row": np.array([0], dtype=np.int32),
               "leaf_mask": np.zeros((1, MASK_WORDS), dtype=np.uint64)}
    leaf_gbt = {"roots": np.array([0], dtype=np.int32), "feature": np.array([-1], dtype=np.int32),
                "thr": np.zeros(1, dtype=np.float32), "left": np.array([-1], dtype=np.int32),
                "right": np.array([-1], dtype=np.int32), "value": np.zeros(1, dtype=np.float32),
                "prior": np.zeros(cells, dtype=np.float32)}
    leaf_lvl = {"roots": np.array([0], dtype=np.int32), "feature": np.array([-1], dtype=np.int32),
                "thr": np.zeros(1, dtype=np.float32), "left": np.array([-1], dtype=np.int32),
                "right": np.array([-1], dtype=np.int32),
                "value": np.array([np.log10(lad[0])], dtype=np.float32)}
    return {"cells": cells, "ladder": lad,
            "az_step_deg": float(key["az_step_deg"]), "el_step_deg": float(key["el_step_deg"]),
            "dist_log_step": float(key["dist_log_step"]), "off_axis_deg": float(key["off_axis_deg"]),
            "level_margin": 0.0, "gbt_tau": 0.0, "mask_model": 0, "both_extra_rungs": 0, "lvl_mode": 0,
            "cache_key": np.zeros(0, dtype=np.uint32), "cache_rung": np.zeros(0, dtype=np.int32),
            "cache_mask": np.zeros((0, MASK_WORDS), dtype=np.uint64),
            "rf": leaf_rf, "gbt": leaf_gbt, "lvl": leaf_lvl}


def pick_contrib_eps(tried: Dict[Any, Any], calib_db: float) -> float:
    """contrib_eps (decision 396): tried maps eps to the PSNR of every calib view. Returns the largest eps whose views
    all reach calib_db (a NaN is under the bar). 0 always remains: when no tried value passes, the result is 0."""
    items = sorted(((float(e), np.asarray(p, dtype=np.float64).reshape(-1)) for e, p in tried.items()),
                   key=lambda t: -t[0])
    for eps, psnr in items:
        if psnr.size > 0 and bool(np.all(psnr >= float(calib_db))):
            return eps
    return 0.0


def pick_const_best(psnr_table: Any, calib_db: float) -> int:
    """The best constant rung of a scene (decision 397): the largest rung at which every calib view holds calib_db or
    more. psnr_table is (calib views, rungs), read from the truth file of the calib views; a NaN counts as failing.
    Rung 0 must hold: otherwise ValueError (the run then stops INCOMPLETE)."""
    tab = np.asarray(psnr_table, dtype=np.float64)
    if tab.ndim != 2 or tab.shape[0] == 0 or tab.shape[1] == 0:
        raise ValueError("psnr_table must be a non-empty (calib views, rungs) table")
    ok = np.all(tab >= float(calib_db), axis=0)
    if not bool(ok[0]):
        raise ValueError("rung 0 is under the calibration bar on a calib view")
    return int(max(r for r in range(tab.shape[1]) if bool(ok[r])))


def hidden_contrib(keep: Any, cellmax: Any) -> Tuple[np.ndarray, np.ndarray]:
    """Per view: (the count of skipped cells whose cellmax is above 0, the largest such cellmax; 0 when none).
    keep and cellmax are (views, cells)."""
    kp = np.asarray(keep, dtype=bool)
    cm = np.asarray(cellmax, dtype=np.float64)
    if kp.shape != cm.shape or kp.ndim != 2:
        raise ValueError("keep and cellmax must have the same (views, cells) shape")
    hidden = (~kp) & (cm > 0.0)
    count = np.count_nonzero(hidden, axis=1).astype(np.int64)
    if cm.shape[1] == 0:
        return count, np.zeros(cm.shape[0], dtype=np.float64)
    largest = np.where(hidden, cm, 0.0).max(axis=1)
    return count, largest


def _at_most(x: Any, limit: float) -> bool:
    """True when x is a finite number at or below limit (a missing or NaN value is not a pass)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return False
    return v == v and v not in (float("inf"), float("-inf")) and v <= float(limit)


def gate_row_two(unit: str, vs_base: Dict[str, Any], vs_const: Dict[str, Any], psnrs: Any, const_psnrs: Any,
                 level_db: float, max_ratio: float) -> Dict[str, Any]:
    """One scene's gate row (decision 397). vs_const holds 'median_ratio' and 'ci_hi' of the judged arm against the
    gated baseline const_best; vs_base holds the same against winner 220's arm (base_t03), reported with no criterion.
    pass is 1 when three legs hold: the median ratio and the upper end of its 95 % range against const_best are at or
    below max_ratio, and every judged view is at level_db or more. const_fair is 0 when a const_best view is under
    level_db: that is a validity note for the owner, not a leg."""
    cvals = [float(v) for v in np.asarray(const_psnrs, dtype=np.float64).reshape(-1)]
    const_views = len(cvals)
    const_at = sum(1 for v in cvals if v == v and v >= float(level_db))
    const_fair = const_views > 0 and all(v == v and v >= float(level_db) for v in cvals)
    row: Dict[str, Any] = {"unit": unit}
    row["median_ratio"] = float(vs_base["median_ratio"])
    row["ci_hi"] = float(vs_base["ci_hi"])
    row["median_ratio_vs_const"] = float(vs_const["median_ratio"])
    row["ci_hi_vs_const"] = float(vs_const["ci_hi"])
    row["median_ratio_vs_const_at_most_limit"] = 1.0 if _at_most(vs_const["median_ratio"], max_ratio) else 0.0
    row["ci_upper_vs_const_at_most_limit"] = 1.0 if _at_most(vs_const["ci_hi"], max_ratio) else 0.0
    row["all_views_at_level"] = 1.0 if CC.STOP.all_at_level(psnrs, level_db) else 0.0
    row["max_ratio"] = float(max_ratio)
    row["const_views_at_level"] = const_at
    row["const_views"] = const_views
    row["const_fair"] = 1.0 if const_fair else 0.0
    legs = ("median_ratio_vs_const_at_most_limit", "ci_upper_vs_const_at_most_limit", "all_views_at_level")
    row["pass"] = 1.0 if all(row[leg] == 1.0 for leg in legs) else 0.0
    return row


def pick_net_tau(zone_logit: Any, need: Any, grid: Sequence[float], back_off: float) -> Tuple[float, bool]:
    """net_tau (plan 2.B): the largest grid value at which no calib view misses a needed cell, minus back_off. The
    zone logits are the largest logit over the probes, (views, cells). A cell is kept at logit >= value. None clean:
    (the smallest grid value minus back_off, False)."""
    z = np.asarray(zone_logit, dtype=np.float64)
    nd = np.asarray(need, dtype=bool)
    if z.shape != nd.shape or z.ndim != 2:
        raise ValueError("zone_logit and need must have the same (views, cells) shape")
    values = sorted((float(g) for g in grid), reverse=True)
    if not values:
        raise ValueError("an empty grid")
    for g in values:
        missed = np.count_nonzero(nd & ~(z >= g), axis=1)
        if not np.any(missed):
            return g - float(back_off), True
    return values[-1] - float(back_off), False


def pick_zone_margin(lvl_min: Any, true_rung: Any, ladder: Any, grid: Sequence[float], extra: float) -> float:
    """The level margin of a zone answer (plan 2.B): idea 230's rule (CC.pick_level_margin) on the zone level. extra is
    added to the margin as in that rule; the plan's plus 0.02 is passed by the caller from the config."""
    return CC.pick_level_margin(lvl_min, true_rung, ladder, grid, float(extra))


def memory_mb(files: Dict[str, Any], capacity: int = CAPACITY) -> Dict[str, Any]:
    """Memory in MB (1 MB = 1e6 bytes, rounded to 3 decimals). files maps cells_file, onion_file, model_file,
    net_file and policy230_file to their sizes in bytes; onion_table is capacity x 524 bytes (the loaded table).
    total is the sum of the six values, unrounded before the one rounding."""
    names = ("cells_file", "onion_file", "model_file", "net_file", "policy230_file")
    raw = {}
    for name in names:
        if name not in files:
            raise KeyError(f"no size for {name}")
        raw[name] = float(files[name])
    raw["onion_table"] = float(int(capacity) * ENTRY_BYTES)
    out = {name: round(raw[name] / _BYTES_PER_MB, 3) for name in ("cells_file", "onion_file", "onion_table",
                                                                  "model_file", "net_file", "policy230_file")}
    out["total"] = round(sum(raw.values()) / _BYTES_PER_MB, 3)
    return out


# -- the onion file (plan 3.4) -----------------------------------------------------------------------------------------

def _flat(x: Any, dtype: str, cols: int = 0) -> np.ndarray:
    """An array of one dtype, flat, or (rows, cols) when cols is given (2-D input is accepted as is)."""
    a = np.asarray(x, dtype=dtype)
    return a.reshape(-1, cols) if cols else a.reshape(-1)


def _flag(o: Dict[str, Any], name: str) -> int:
    """A 0 or 1 flag of the onion dict."""
    v = int(o[name])
    if v not in (0, 1):
        raise ValueError(f"{name} is a 0 or 1 flag: {v}")
    return v


def _take(buf: bytes, pos: int, dtype: str, count: int) -> Tuple[np.ndarray, int]:
    """The next count items of a dtype from buf at pos, and the new position."""
    dt = np.dtype(dtype)
    count = int(count)
    if count < 0:
        raise ValueError("a negative count in the file")
    nbytes = dt.itemsize * count
    if pos + nbytes > len(buf):
        raise ValueError("the file is shorter than its head says")
    if count == 0:
        return np.zeros(0, dtype=dt), pos
    return np.frombuffer(buf, dtype=dt, count=count, offset=pos).copy(), pos + nbytes


def _onion_bytes(o: Dict[str, Any]) -> bytes:
    """The onion file's bytes (plan 3.4), little endian, in the order of the layout. Validates every field first."""
    cells = int(o["cells"])
    if not 1 <= cells <= MASK_BITS:
        raise ValueError(f"cells must be 1..{MASK_BITS}: {cells}")
    cap = int(o["capacity"])
    if cap != CAPACITY:
        raise ValueError(f"the onion table capacity is {CAPACITY}: {cap}")
    lad = _flat(o["ladder"], "<f8")
    n_lad = lad.size
    if not 1 <= n_lad <= MAX_LADDER:
        raise ValueError(f"the ladder holds 1..{MAX_LADDER} rungs: {n_lad}")
    if np.any(lad <= 0.0) or (n_lad > 1 and np.any(np.diff(lad) <= 0.0)):
        raise ValueError("the ladder must be positive and ascending")
    key = _flat(o["key"], "<u4")
    n = key.size
    if n > STORE_LIMIT:
        raise ValueError(f"an onion file holds at most {STORE_LIMIT} entries: {n}")
    tag = _flat(o["tag"], "<i4")
    rung = _flat(o["rung"], "<i4")
    mask = _flat(o["mask"], "<u8", MASK_WORDS)
    if tag.size != n or rung.size != n or mask.shape[0] != n:
        raise ValueError("key, tag, rung and mask must have one entry each")
    if n > 1 and np.any(np.diff(key.astype(np.int64)) <= 0):
        raise ValueError("entry keys must be strictly ascending")
    if n and np.any((tag != TAG_L0) & (tag != TAG_L1)):
        raise ValueError("a file entry has tag 0 or 1")
    if n and (np.any(rung < 0) or np.any(rung >= n_lad)):
        raise ValueError("an entry rung is outside the ladder")
    probes = [int(v) for v in o["probes"]]
    if len(probes) != 3 or any(p < 1 for p in probes) or probes[0] * probes[1] * probes[2] > MAX_PROBES:
        raise ValueError(f"probes are three counts with a product of at most {MAX_PROBES}: {probes}")
    dom = _check_dom(o["dom"])
    extra = [int(v) for v in o["extra"]]
    if len(extra) != 4:
        raise ValueError("extra holds four rung counts: l0, l1, model, net")
    l2 = _flat(o["l2_mask"], "<u8", MASK_WORDS).reshape(-1)
    if l2.size != MASK_WORDS:
        raise ValueError("l2_mask holds 64 words")
    head = np.array([ONION_MAGIC, ONION_VERSION, cells, MASK_WORDS, n_lad, n, cap,
                     _flag(o, "model_ok"), _flag(o, "net_ok"), _flag(o, "l1_ok"), _flag(o, "l2_all"),
                     probes[0], probes[1], probes[2], 0, 0], dtype="<i4")
    par = np.array([float(o["az_step_deg"]), float(o["el_step_deg"]), float(o["dist_log_step"]),
                    float(o["look_step_deg"]), float(o["net_tau"]), float(o["net_level_margin"]), 0.0, 0.0],
                   dtype="<f4")
    lad_pad = np.zeros(MAX_LADDER, dtype="<f4")
    lad_pad[:n_lad] = lad
    parts = [head, par, lad_pad, np.asarray(dom, dtype="<i4"), np.asarray(extra, dtype="<i4"),
             l2.astype("<u8"), key.astype("<u4"), tag.astype("<i4"), rung.astype("<i4"), mask.astype("<u8")]
    return b"".join(np.ascontiguousarray(p).tobytes() for p in parts)


def write_onion(path: Any, onion: Dict[str, Any]) -> str:
    """Write the onion file (plan 3.4) and return its sha256 (hex)."""
    data = _onion_bytes(onion)
    Path(path).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def read_onion(path: Any) -> Dict[str, Any]:
    """Read an onion file written by write_onion. Checks the magic, the version, the sizes, the key order, the tags
    and the rungs, the way the C++ Load does (plan 3.4)."""
    buf = Path(path).read_bytes()
    if len(buf) < HEADER_BYTES:
        raise ValueError("the file is shorter than its header")
    head, _ = _take(buf, 0, "<i4", HEAD_WORDS)
    if int(head[0]) != ONION_MAGIC or int(head[1]) != ONION_VERSION or int(head[3]) != MASK_WORDS:
        raise ValueError("not an onion file of this version")
    cells, n_lad, n, cap = int(head[2]), int(head[4]), int(head[5]), int(head[6])
    if not 1 <= cells <= MASK_BITS or not 1 <= n_lad <= MAX_LADDER or not 0 <= n <= STORE_LIMIT:
        raise ValueError("the onion head holds a size out of range")
    if cap != CAPACITY:
        raise ValueError(f"the onion table capacity is {CAPACITY}: {cap}")
    probes = [int(head[11]), int(head[12]), int(head[13])]
    if any(p < 1 for p in probes) or probes[0] * probes[1] * probes[2] > MAX_PROBES:
        raise ValueError("the probe counts are out of range")
    if len(buf) != HEADER_BYTES + n * ENTRY_BYTES:
        raise ValueError("the file size does not match its head")
    pos = 16 * 4
    par, pos = _take(buf, pos, "<f4", PAR_WORDS)
    lad_pad, pos = _take(buf, pos, "<f4", MAX_LADDER)
    dom, pos = _take(buf, pos, "<i4", 4)
    extra, pos = _take(buf, pos, "<i4", 4)
    l2, pos = _take(buf, pos, "<u8", MASK_WORDS)
    key, pos = _take(buf, pos, "<u4", n)
    tag, pos = _take(buf, pos, "<i4", n)
    rung, pos = _take(buf, pos, "<i4", n)
    mask, pos = _take(buf, pos, "<u8", n * MASK_WORDS)
    lad = lad_pad[:n_lad].copy()
    if n_lad > 1 and np.any(np.diff(lad.astype(np.float64)) <= 0.0):
        raise ValueError("the ladder must be ascending")
    if n > 1 and np.any(np.diff(key.astype(np.int64)) <= 0):
        raise ValueError("entry keys must be strictly ascending")
    if n and np.any((tag != TAG_L0) & (tag != TAG_L1)):
        raise ValueError("a file entry has tag 0 or 1")
    if n and (np.any(rung < 0) or np.any(rung >= n_lad)):
        raise ValueError("an entry rung is outside the ladder")
    return {"cells": cells, "ladder": lad, "capacity": cap,
            "model_ok": int(head[7]), "net_ok": int(head[8]), "l1_ok": int(head[9]), "l2_all": int(head[10]),
            "probes": probes,
            "az_step_deg": float(par[0]), "el_step_deg": float(par[1]), "dist_log_step": float(par[2]),
            "look_step_deg": float(par[3]), "net_tau": float(par[4]), "net_level_margin": float(par[5]),
            "dom": [int(v) for v in dom], "extra": [int(v) for v in extra], "l2_mask": l2,
            "key": key, "tag": tag, "rung": rung, "mask": mask.reshape(n, MASK_WORDS)}
