"""
Idea 192 (timed retry of loser 113, step 1): the pure helpers. numpy only; no file access; no other idea imported.
Plan: .ignore/implementation/plan_192_mip_residency_timed_retry.md, sections 2, 3, 5 and 9.

    fine_path                  each segment of a coarse path split into `sub` sub-views (slerp of the direction from the
                               rig, log-lerp of the distance); each sub-view inherits the direction id of its end view
    split_direction_draws      bootstrap draws over the direction ids (fixed seed). Random draws only here.
    charged_parts              the two parts of the upload bytes per scored view, with call counts:
                                 prefetch_v = plan_v & ~(plan_{v-1} | need_{v-1})
                                 stall_v    = need_v & ~plan_v          (113's stall: the misses)
    charged_bytes_per_view     prefetch bytes + stall bytes per scored view
    arm_sums                   one arm's totals over the scored views: missed (stall) bytes, charged bytes (all, the first
                               scored view on its own, and the views after it), needed bytes, peak stall, per-direction sums
    pair_record                the room of a learned arm against feedback, its per-direction difference, and the charge
                               ratio from the view after the first scored one (the cold fill of the first view is reported
                               on its own, next to the ratio that includes it)
    worst_of                   the worst of several pair records (the lowest room; a NaN room is the worst)
    room_percent               room = (missed feedback - missed arm) / need, percent of the needed bytes
    tier_room                  tier median over meshes of the chosen records, with a percentile CI from joint direction draws
    cap_holds                  every charge ratio finite and at most the cap
    shares                     each part as a share of the sum of the parts
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

FINE_SUB_VIEWS = 8  # each coarse step is split into 8 (about 1.7 degrees per view)


# -- fine path (no random draws) -------------------------------------------------------------------------------------

def fine_path(pos: np.ndarray, fwd: np.ndarray, direction_index: np.ndarray, rig_centre: Sequence[float],
              sub: int = FINE_SUB_VIEWS) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Split every segment of a coarse path into `sub` sub-views. Sub-view k (k = 0..sub-1) of the segment from view i to
    view i+1 sits at fraction (k+1)/sub of the segment: its direction from the rig is the slerp of the two end directions,
    its distance from the rig the log-lerp of the two end distances. Its direction id is the id of its end view, i+1.
    The first output row is view 0 itself. Returns (pos, fwd, direction_index), with 1 + sub * (views - 1) rows; fwd points
    at the rig, as in 113's data. `fwd` of the input is not used: the forwards are rebuilt from the rig."""
    p = np.asarray(pos, np.float64)
    rig = np.asarray(rig_centre, np.float64)
    ids = np.asarray(direction_index, np.int64)
    rel = p - rig[None, :]
    dist = np.maximum(np.linalg.norm(rel, axis=1), 1e-12)
    dirs = rel / dist[:, None]
    ts = (np.arange(int(sub), dtype=np.float64) + 1.0) / float(sub)
    chunks: List[np.ndarray] = [p[:1]]
    dir_out: List[np.ndarray] = [ids[:1]]
    for i in range(p.shape[0] - 1):
        a, b = dirs[i], dirs[i + 1]
        omega = float(np.arccos(np.clip(float(np.dot(a, b)), -1.0, 1.0)))
        if omega < 1e-9:
            d = np.repeat(a[None, :], int(sub), axis=0)
        else:
            d = ((np.sin((1.0 - ts) * omega)[:, None] * a[None, :] + np.sin(ts * omega)[:, None] * b[None, :])
                 / math.sin(omega))
            d = d / np.linalg.norm(d, axis=1, keepdims=True)
        r = np.exp((1.0 - ts) * math.log(dist[i]) + ts * math.log(dist[i + 1]))
        chunks.append(rig[None, :] + r[:, None] * d)
        dir_out.append(np.full(int(sub), ids[i + 1], np.int64))
    fine_pos = np.vstack(chunks)
    rel_f = rig[None, :] - fine_pos
    fine_fwd = rel_f / np.maximum(np.linalg.norm(rel_f, axis=1, keepdims=True), 1e-12)
    return fine_pos, fine_fwd, np.concatenate(dir_out)


# -- bootstrap (random draws only in split_* functions) -----------------------------------------------------------------

def split_direction_draws(n_ids: int, resamples: int, seed: int) -> np.ndarray:
    """Bootstrap draws over the direction ids: (resamples, n_ids) float counts, each row summing to n_ids. Fixed seed; the
    same draws are used for every mesh of a tier (a joint resample)."""
    rng = np.random.default_rng(int(seed))
    picks = rng.integers(0, int(n_ids), size=(int(resamples), int(n_ids)))
    counts = np.zeros((int(resamples), int(n_ids)), np.float64)
    for b in range(int(resamples)):
        counts[b] = np.bincount(picks[b], minlength=int(n_ids))
    return counts


# -- accounting ----------------------------------------------------------------------------------------------------------

def _bytes_per_view(mask: np.ndarray, bytes_per_mip: np.ndarray) -> np.ndarray:
    """(views,) bytes of the True entries of a (views, textures, mips) mask."""
    return (np.asarray(mask, bool) * bytes_per_mip[None, None, :]).sum(axis=(1, 2))


def charged_parts(plans: np.ndarray, need: np.ndarray, bytes_per_mip: Sequence[float], first: int) -> Dict[str, np.ndarray]:
    """The two disjoint parts of the upload bytes of each scored view (from `first` on), with their call counts:
      prefetch_v = plan_v & ~(plan_{v-1} | need_{v-1})   (planned, and not present after the previous view)
      stall_v    = need_v & ~plan_v                       (needed and not planned: a synchronous miss, as 113 counts it)
    The resident set before view v is plan_v by definition, so a mip needed at v-1 and at v but never planned is a stall at
    both views. Needs first >= 1."""
    b = np.asarray(bytes_per_mip, np.float64)
    p = np.asarray(plans, bool)
    n = np.asarray(need, bool)
    prev = p[first - 1:-1] | n[first - 1:-1]
    pref = p[first:] & ~prev
    stall = n[first:] & ~p[first:]
    return {"prefetch_bytes": _bytes_per_view(pref, b), "stall_bytes": _bytes_per_view(stall, b),
            "prefetch_calls": pref.sum(axis=(1, 2)).astype(np.float64),
            "stall_calls": stall.sum(axis=(1, 2)).astype(np.float64)}


def charged_bytes_per_view(plans: np.ndarray, need: np.ndarray, bytes_per_mip: Sequence[float], first: int) -> np.ndarray:
    """Charged upload bytes per scored view: prefetch bytes plus stall bytes (the two parts are disjoint)."""
    parts = charged_parts(plans, need, bytes_per_mip, first)
    return parts["prefetch_bytes"] + parts["stall_bytes"]


def shares(parts: Dict[str, float]) -> Dict[str, float]:
    """Each part as a share of the sum of all parts (0.0 for every part when the sum is 0)."""
    total = float(sum(float(v) for v in parts.values()))
    return {k: (float(v) / total if total > 0.0 else 0.0) for k, v in parts.items()}


def room_percent(missed_feedback: float, missed_arm: float, needed: float) -> float:
    """room = (missed feedback - missed arm) / needed, in percent. NaN when nothing is needed."""
    if not float(needed) > 0.0:
        return float("nan")
    return 100.0 * (float(missed_feedback) - float(missed_arm)) / float(needed)


def arm_sums(need: np.ndarray, plan: np.ndarray, bytes_per_mip: Sequence[float], direction_index: np.ndarray,
             n_ids: int, first: int) -> Dict[str, object]:
    """One arm's totals over the scored views (from `first` on). 'missed' is the stall (synchronous) bytes. 'charged' is
    prefetch plus stall; 'charged_first' is the first scored view on its own (the cold fill); 'charged_after' is the views
    after it. 'stall_peak' is the largest stall of one view (the peak resident bytes are budget + stall_peak)."""
    b = np.asarray(bytes_per_mip, np.float64)
    n = np.asarray(need, bool)
    p = np.asarray(plan, bool)
    dirs = np.asarray(direction_index, np.int64)[first:]
    need_v = _bytes_per_view(n[first:], b)
    parts = charged_parts(p, n, b, first)
    charged_v = parts["prefetch_bytes"] + parts["stall_bytes"]
    missed_v = parts["stall_bytes"]

    def by_dir(v: np.ndarray) -> List[float]:
        return np.bincount(dirs, weights=v, minlength=int(n_ids)).astype(np.float64).tolist()

    return {"missed": float(missed_v.sum()), "charged": float(charged_v.sum()),
            "charged_first": float(charged_v[0]), "charged_after": float(charged_v[1:].sum()),
            "need": float(need_v.sum()), "prefetch": float(parts["prefetch_bytes"].sum()),
            "stall_charged": float(parts["stall_bytes"].sum()),
            "prefetch_calls": float(parts["prefetch_calls"].sum()), "stall_calls": float(parts["stall_calls"].sum()),
            "missed_calls": float(parts["stall_calls"].sum()), "views": int(dirs.shape[0]),
            "stall_peak": float(missed_v.max()) if missed_v.size else 0.0,
            "missed_dir": by_dir(missed_v), "need_dir": by_dir(need_v)}


def pair_record(feedback: Dict[str, object], arm: Dict[str, object]) -> Dict[str, object]:
    """The room of `arm` against `feedback` (both from arm_sums on the same need). The charge ratio is taken from the views
    after the first scored view (no cold fill); the ratio that includes the cold fill is reported as well."""
    fb_missed = float(feedback["missed"])
    arm_missed = float(arm["missed"])
    needed = float(feedback["need"])
    diff = np.asarray(feedback["missed_dir"], np.float64) - np.asarray(arm["missed_dir"], np.float64)
    fb_after = float(feedback["charged_after"])
    fb_all = float(feedback["charged"])
    ratio = float(arm["charged_after"]) / fb_after if fb_after > 0.0 else float("nan")
    ratio_cold = float(arm["charged"]) / fb_all if fb_all > 0.0 else float("nan")
    return {"room": room_percent(fb_missed, arm_missed, needed), "diff_dir": diff.tolist(),
            "need_dir": list(feedback["need_dir"]), "need": needed, "missed_feedback": fb_missed,
            "missed_arm": arm_missed, "charge_ratio": ratio, "charge_ratio_cold": ratio_cold,
            "charged_first_arm": float(arm["charged_first"]), "charged_first_feedback": float(feedback["charged_first"])}


def worst_of(records: Sequence[Dict[str, object]]) -> Dict[str, object]:
    """The worst record: the lowest room. A NaN room counts as the worst."""
    if not records:
        raise ValueError("no records to choose from")

    def key(r: Dict[str, object]) -> float:
        v = float(r["room"])
        return v if np.isfinite(v) else -math.inf

    return min(records, key=key)


def cap_holds(ratios: Sequence[float], cap: float) -> bool:
    """True when there is at least one ratio and every ratio is finite and at most the cap."""
    vals = [float(x) for x in ratios]
    return bool(vals) and all(np.isfinite(x) and x <= float(cap) for x in vals)


def tier_room(records: Sequence[Dict[str, object]], counts: np.ndarray, level: float = 0.95) -> Dict[str, object]:
    """One tier: the median over its meshes of each chosen record's room, with a percentile CI from the joint direction
    draws (each draw re-weights the direction ids once for every mesh of the tier, then takes the median over the meshes)."""
    point = [float(r["room"]) for r in records]
    draws = []
    for r in records:
        diff = np.asarray(r["diff_dir"], np.float64)
        need = np.asarray(r["need_dir"], np.float64)
        num = counts @ diff
        den = counts @ need
        with np.errstate(divide="ignore", invalid="ignore"):
            draws.append(np.where(den > 0.0, 100.0 * num / den, np.nan))
    joint = np.median(np.vstack(draws), axis=0)
    alpha = (1.0 - float(level)) / 2.0
    lo, hi = np.nanpercentile(joint, [100.0 * alpha, 100.0 * (1.0 - alpha)])
    return {"median": float(np.median(point)), "ci_lower": float(lo), "ci_upper": float(hi),
            "per_mesh": point, "resamples": int(counts.shape[0])}


# -- step 2: weights, uploads, parity, the timed ratio (no random draws; the draws come from split_direction_draws) ---------

WEIGHT_HEAD_BYTES = 12  # three little-endian int32: inputs, hidden, outputs; then float32 arrays


def write_weights(path: Path, state: Mapping[str, Any]) -> Dict[str, int]:
    """One model in the flat layout the C++ tool reads: W0 (hidden x inputs), b0, W1 (outputs x hidden), b1, float32,
    row-major, little-endian, after the three int32 sizes. Sizes are checked against the arrays."""
    w0 = np.asarray(state["0.weight"], np.float32)
    b0 = np.asarray(state["0.bias"], np.float32)
    w1 = np.asarray(state["2.weight"], np.float32)
    b1 = np.asarray(state["2.bias"], np.float32)
    hid, inp = w0.shape
    out = int(w1.shape[0])
    if w1.shape[1] != hid or b0.shape != (hid,) or b1.shape != (out,):
        raise ValueError("the model's layers do not fit one hidden layer")
    with open(path, "wb") as f:
        f.write(np.array([inp, hid, out], "<i4").tobytes())
        for arr in (w0, b0, w1, b1):
            f.write(np.ascontiguousarray(arr, dtype="<f4").tobytes())
    return {"inputs": int(inp), "hidden": int(hid), "outputs": out}


def read_weights(path: Path) -> Dict[str, np.ndarray]:
    """The inverse of write_weights: float32 values in float64 arrays keyed like the torch state dict."""
    raw = Path(path).read_bytes()
    inp, hid, out = (int(v) for v in np.frombuffer(raw[:WEIGHT_HEAD_BYTES], "<i4"))
    body = np.frombuffer(raw[WEIGHT_HEAD_BYTES:], "<f4").astype(np.float64)
    n0 = hid * inp
    if body.size != n0 + hid + out * hid + out:
        raise ValueError(f"{Path(path).name}: the size does not match its header")
    return {"0.weight": body[:n0].reshape(hid, inp), "0.bias": body[n0:n0 + hid],
            "2.weight": body[n0 + hid:n0 + hid + out * hid].reshape(out, hid), "2.bias": body[-out:]}


def hidden_forward(weights: Mapping[str, np.ndarray], feats: np.ndarray, dtype: Any = np.float32) -> np.ndarray:
    """Sigmoid outputs (views, outputs) of the one-hidden-layer model in the tool's summation order: for each hidden unit the
    bias, then the inputs in index order; for each output the bias, then the hidden units in order. Elementwise over the
    views (no BLAS), in float32 by default, the tool's arithmetic. A float64 call is the reference for rounding sensitivity."""
    dt = np.dtype(dtype)
    x = np.asarray(feats, dt)
    w0 = np.asarray(weights["0.weight"], dt)
    b0 = np.asarray(weights["0.bias"], dt)
    w1 = np.asarray(weights["2.weight"], dt)
    b1 = np.asarray(weights["2.bias"], dt)
    inp, hid = w0.shape[1], w0.shape[0]
    s = np.broadcast_to(b0, (x.shape[0], hid)).astype(dt)
    for i in range(inp):
        s = s + x[:, i:i + 1] * w0[:, i][None, :]
    h = np.maximum(s, dt.type(0))
    z = np.broadcast_to(b1, (x.shape[0], w1.shape[0])).astype(dt)
    for j in range(hid):
        z = z + h[:, j:j + 1] * w1[:, j][None, :]
    one = dt.type(1)
    return one / (one + np.exp(-z))


def upload_masks(plans: np.ndarray, need: np.ndarray, first: int) -> Tuple[np.ndarray, np.ndarray]:
    """Per scored view (from `first` on): the stall mask (needed and not planned) and the prefetch mask (planned and not
    present after the previous view). The same two parts as charged_parts, as masks."""
    p = np.asarray(plans, bool)
    n = np.asarray(need, bool)
    stall = n[first:] & ~p[first:]
    prefetch = p[first:] & ~(p[first - 1:-1] | n[first - 1:-1])
    return stall, prefetch


def upload_rows(plans: np.ndarray, need: np.ndarray, first: int, view_ids: Sequence[int],
                sides: Sequence[int]) -> List[Tuple[int, int, int, int, str]]:
    """The uploads CSV rows of one arm: (view, tex, mip, side, kind), stall first then prefetch within each view."""
    stall, prefetch = upload_masks(plans, need, first)
    rows: List[Tuple[int, int, int, int, str]] = []
    for i, view in enumerate(view_ids):
        for kind, mask in (("stall", stall[i]), ("prefetch", prefetch[i])):
            for t, m in zip(*np.nonzero(mask)):
                rows.append((int(view), int(t), int(m), int(sides[int(m)]), kind))
    return rows


def write_upload_csv(path: Path, rows: Sequence[Tuple[int, int, int, int, str]]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("view,tex,mip,side,kind\n")
        for r in rows:
            f.write(f"{r[0]},{r[1]},{r[2]},{r[3]},{r[4]}\n")


def plan_from_rows(rows: Sequence[Sequence[Any]], view_ids: Sequence[int], textures: int, mips: int) -> np.ndarray:
    """(views, textures * mips) bool from one arm's plan rows (view, tex, mip); views in view_ids order."""
    index = {int(v): i for i, v in enumerate(view_ids)}
    out = np.zeros((len(view_ids), int(textures) * int(mips)), bool)
    for row in rows:
        out[index[int(row[0])], int(row[1]) * int(mips) + int(row[2])] = True
    return out


def dir_sums(values: Sequence[float], dirs: Sequence[int], n_ids: int) -> np.ndarray:
    """Per direction id, the sum of the values of the views that carry that id."""
    return np.bincount(np.asarray(dirs, np.int64), weights=np.asarray(values, np.float64),
                       minlength=int(n_ids)).astype(np.float64)


def pooled_ratio(num_dir: np.ndarray, den_dir: np.ndarray) -> float:
    """Pooled time ratio: total of the numerator over total of the denominator (NaN when the denominator is zero)."""
    den = float(np.sum(den_dir))
    return float(np.sum(num_dir)) / den if den > 0.0 else float("nan")


def ratio_draws(num_dir: np.ndarray, den_dir: np.ndarray, counts: np.ndarray) -> np.ndarray:
    """The pooled ratio of each bootstrap draw (counts: resamples x direction ids)."""
    num = counts @ np.asarray(num_dir, np.float64)
    den = counts @ np.asarray(den_dir, np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0.0, num / den, np.nan)


def ci_bounds(draws: np.ndarray, level: float = 0.95) -> Tuple[float, float]:
    alpha = (1.0 - float(level)) / 2.0
    lo, hi = np.nanpercentile(np.asarray(draws, np.float64), [100.0 * alpha, 100.0 * (1.0 - alpha)])
    return float(lo), float(hi)


def worst_draws(draw_list: Sequence[np.ndarray]) -> np.ndarray:
    """Per draw, the worst (largest) ratio of several arms: the worst-of-arms rule of the gate."""
    return np.nanmax(np.vstack([np.asarray(d, np.float64) for d in draw_list]), axis=0)


def median_draws(draw_list: Sequence[np.ndarray]) -> np.ndarray:
    """Per draw, the median over meshes (the tier statistic)."""
    return np.nanmedian(np.vstack([np.asarray(d, np.float64) for d in draw_list]), axis=0)


def aa_pass(median_ratio: float, half_width: float, ratio_limit: float = 0.015, half_limit: float = 0.015) -> bool:
    """The A/A control: the ratio within 1.5 % of 1 and the CI half-width at most 1.5 % (the owner's limits of 2026-11-26; the first limits were 0.25 % and 0.5 %)."""
    return bool(math.isfinite(median_ratio) and abs(median_ratio - 1.0) <= ratio_limit
                and math.isfinite(half_width) and half_width <= half_limit)


def timing_estimate_ns(replay_bytes: float, decide_ns: float, rounds: int, inner: int, rate_bytes_per_ns: float,
                      decisions: int, decide_inner: int) -> float:
    """Estimated timed nanoseconds of one run, for one arm: each view replays its upload bytes `inner` times per round at the
    measured per-replay rate, and decides `decide_inner` times per round at the decision time of this combination (decide_ns,
    already per decision)."""
    if rate_bytes_per_ns <= 0.0:
        return float("inf")
    return float(rounds) * (float(replay_bytes) * float(inner) / float(rate_bytes_per_ns)
                            + float(decisions) * float(decide_inner) * float(decide_ns))


def part_shares(parts_us: Mapping[str, float]) -> Dict[str, float]:
    """Each part of a per-view time as a share of the sum of the parts (0.0 for all when the sum is 0)."""
    return shares(dict(parts_us))
