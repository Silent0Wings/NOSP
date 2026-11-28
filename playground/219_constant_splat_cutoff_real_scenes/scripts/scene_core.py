"""Idea 219 - pure helpers for the constant cutoff on real scenes (standard library only; no numpy, no files, no tool).

Everything the flow decides from numbers lives here, so the tests can check it on toy tables. The time and range
helpers are copied from idea 215's const_core.py (that file is not edited).

  cut_depth, t_of_depth      the constant t and the view depth: depth = (d - R) + t x 2R
  oracle_cut                 the oracle depth at a dB level from the recorded stations (far to near)
  percentile_constant        the t that a share of the tuning views allow
  scene_constants            the four percentile constants of one scene
  floor_constant             the fifth, most cautious constant (decision 352): tuned at the 25 dB floor
  holds_level                the quality level: a share of views at a dB level AND no view under the floor
  pick_gate_arm              the deepest finite constant that holds the level on the tuning views, or none
  faster_than, no_gate_row   the time leg of the gate; the row of a scene where no constant holds
  near_share_of_closest_band the near distance as a share of the closest camera band's distance
  resolve_arms, arm_args     the tool's --arm arguments for one scene, with the argument rules
  band_counts                how many views of a set go to each distance band
  largest_region             the largest 4-connected group of bad pixels (the "largest lost region")
  share_at_db, count_at_db, wilson_interval, median, view_medians, ratio_table, split_bootstrap_ci, removal_pct,
  part_savings               as idea 215
  render_problems, parity_problems, equal_full_problems, stop_guard_problems, timing_problems, count_problems
                             the validity checks on the tool's rows
  sanity_problems            the value checks on a scene's decode report
  res_choice                 512 or the fallback size, from the pilot's seconds per frame
  key_reserve                the tile key reserve from the tuning views' largest count
  scene_gate_row             one scene's row for the gate spec
  validity_broken, validity_text, gate_sentence
  png_bytes_raw, png_bytes   an 8-bit PNG (zlib and struct only)
"""
from __future__ import annotations

import math
import random
import struct
import zlib
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

INF = float("inf")
SPEC_KINDS = ("none", "lean", "inf", "const", "stop")
PARTS = ("frustum_ns", "emit_ns", "sort_ns", "blend_ns")
PART_NAMES = {"frustum_ns": "frustum test (with clearing the buffers)", "emit_ns": "cutoff, projection and key emit",
              "sort_ns": "sort and tile ranges", "blend_ns": "blend"}
WILSON_Z_95 = 1.959963984540054
NOT_RUN_QUICK = "not run (quick)"


# -- the cut value ---------------------------------------------------------------------------------------------------

def cut_depth(cam_distance: float, robust_radius: float, t: float) -> float:
    """The view depth of the constant t: (d - R) + t x 2R. t = inf removes nothing."""
    if math.isinf(t):
        return INF
    return (float(cam_distance) - float(robust_radius)) + float(t) * 2.0 * float(robust_radius)


def t_of_depth(z: float, cut_lo: float, cut_span: float) -> float:
    """The constant t of a view depth z: (z - (d - R)) / 2R. An infinite depth (no cut possible) stays infinite."""
    if math.isinf(z):
        return INF
    if not (float(cut_span) > 0.0):
        raise ValueError("the depth span (2R) must be above 0")
    return (float(z) - float(cut_lo)) / float(cut_span)


def oracle_cut(stations: Sequence[Tuple[float, float]], level_db: float) -> float:
    """The oracle depth at a level: the nearest station such that it and every farther one are at the level or
    above. stations: (z, psnr) in the order visited, far to near. inf when even the farthest station is under the
    level (no cut possible). A NaN PSNR is under every level."""
    best = INF
    for z, psnr in stations:
        if math.isnan(psnr) or psnr < float(level_db):
            break
        best = float(z)
    return best


def percentile_constant(ts: Sequence[float], share: float) -> float:
    """The smallest t among the views' oracle values that at least `share` of the views allow (a view allows t when
    its own oracle t is not above it). A view with no cut possible counts as inf, so the result can be inf."""
    vals = sorted(float(v) for v in ts)
    if not vals:
        raise ValueError("no tuning view")
    if not (0.0 < float(share) <= 1.0):
        raise ValueError("share must be in (0, 1]")
    k = max(1, int(math.ceil(float(share) * len(vals) - 1e-12)))
    return vals[k - 1]


def scene_constants(ts: Sequence[float], percentiles: Dict[str, float], pad: float = 0.0) -> Dict[str, float]:
    """The tuned constants of one scene: arm name -> t (the percentile, raised by a small pad so that float rounding
    never cuts one splat deeper than the oracle did)."""
    return {name: (percentile_constant(ts, q) + float(pad)) for name, q in percentiles.items()}


def floor_constant(t_floor: Sequence[float], t_share: Sequence[float], share: float, pad: float = 0.0) -> float:
    """The most cautious tuned constant (decision 352): the deepest t at which every tuning view stays at the floor
    level (25 dB) and at least `share` of them stay at the share level (30 dB).

    t_floor: per tuning view, the oracle t at the floor level. t_share: per tuning view, the oracle t at the share
    level. The constant is the larger of (a) the largest finite t_floor and (b) the t that `share` of the views allow
    at the share level (when that is infinite, the largest finite t_share). A view where the sweep found no cut at
    all is left out of (a): the largest FINITE oracle t is used. inf when no view has a finite oracle t (no cut
    possible on these views)."""
    finite_floor = [float(v) for v in t_floor if math.isfinite(v)]
    finite_share = [float(v) for v in t_share if math.isfinite(v)]
    parts: List[float] = []
    if finite_floor:
        parts.append(max(finite_floor))
    if t_share:
        p = percentile_constant(t_share, share)
        if math.isfinite(p):
            parts.append(p)
        elif finite_share:
            parts.append(max(finite_share))
    if not parts:
        return INF
    return max(parts) + float(pad)


def near_share_of_closest_band(near_frac: float, bands: Sequence[float]) -> float:
    """The near distance (near_frac x the demo camera distance) as a share of the closest camera band's distance
    to the look-at point (the smallest band x the demo distance)."""
    closest = min(float(b) for b in bands)
    if not (closest > 0.0):
        raise ValueError("a camera band must be above 0")
    return float(near_frac) / closest


def t_text(t: float) -> str:
    """The constant as the tool reads it (nine significant digits, or "inf")."""
    return "inf" if math.isinf(t) else f"{float(t):.9g}"


# -- the quality level and the gate arm ---------------------------------------------------------------------------

def share_at_db(psnrs: Iterable[float], db: float) -> float:
    """The share of views whose PSNR is at least db. A NaN view is below every level."""
    vals = list(psnrs)
    if not vals:
        return float("nan")
    return sum(1 for v in vals if not math.isnan(v) and v >= float(db)) / len(vals)


def count_at_db(psnrs: Iterable[float], db: float) -> Tuple[int, int]:
    """(views at or above db, views in all). A NaN view is below every level."""
    vals = list(psnrs)
    return sum(1 for v in vals if not math.isnan(v) and v >= float(db)), len(vals)


def worst_db(psnrs: Iterable[float]) -> float:
    """The lowest PSNR; NaN when a view has none (so a missing view can never pass a floor)."""
    vals = list(psnrs)
    if not vals or any(math.isnan(v) for v in vals):
        return float("nan")
    return min(vals)


def holds_level(psnrs: Sequence[float], level: Dict[str, Any]) -> Tuple[bool, bool]:
    """(share holds, floor holds) for the level {"psnr_db", "share", "floor_db"}: at least `share` of the views at
    psnr_db or more; no view under floor_db. An empty list holds nothing."""
    hits, n = count_at_db(psnrs, float(level["psnr_db"]))
    share_ok = n > 0 and hits / n >= float(level["share"])
    w = worst_db(psnrs)
    floor_ok = n > 0 and math.isfinite(w) and w >= float(level["floor_db"])
    return share_ok, floor_ok


GATE_HOLDS = "holds"
GATE_NO_CONSTANT = "no_constant_holds"
GATE_NO_CUT = "no_cut_possible"
GATE_REASON_WORDS = {GATE_HOLDS: "a constant holds the level on the tuning views",
                     GATE_NO_CONSTANT: "no constant holds here",
                     GATE_NO_CUT: "no cut possible on this scene's tuning views"}


def pick_gate_arm(constants: Dict[str, float], tuning_psnr: Dict[str, Sequence[float]],
                  level: Dict[str, Any]) -> Tuple[Optional[str], str]:
    """The gated arm of one scene: the deepest candidate (smallest finite t) that holds the quality level on the
    tuning views. Returns (arm, reason).

    No fallback (decision 352): when no finite candidate holds, the arm is None and nothing is gated for the scene,
    which then counts as a FAIL of the idea in that scene. An infinite constant removes nothing, so it is never a
    gated arm: reason is GATE_NO_CUT when the most cautious candidate is infinite (the sweep found no cut on these
    views), else GATE_NO_CONSTANT."""
    if not constants:
        raise ValueError("no candidate constant")
    finite = [a for a in constants if math.isfinite(constants[a])]
    for name in sorted(finite, key=lambda a: (constants[a], a)):
        share_ok, floor_ok = holds_level(list(tuning_psnr.get(name, [])), level)
        if share_ok and floor_ok:
            return name, GATE_HOLDS
    if math.isinf(max(constants.values())):  # the most cautious candidate removes nothing
        return None, GATE_NO_CUT
    return None, GATE_NO_CONSTANT


# -- arms ------------------------------------------------------------------------------------------------------------

def resolve_arms(arms: Sequence[Dict[str, str]], constants: Dict[str, float]) -> List[Tuple[str, str]]:
    """(name, tool spec) per arm for one scene: a "const" arm becomes cut:T with that scene's constant."""
    out: List[Tuple[str, str]] = []
    for arm in arms:
        name, spec = arm["name"], str(arm["spec"])
        if spec == "const":
            if name not in constants:
                raise ValueError(f"arm {name}: no tuned constant for it")
            spec = "cut:" + t_text(constants[name])
        out.append((name, spec))
    return out


def arm_args(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    """The tool's --arm arguments for (name, spec) pairs, checked before any run. spec is none, lean, inf, cut:T
    (T a number or inf) or stop:S (0 < S < 1). Rules: at least one arm; the first is none; names unique and not
    "none". Raises ValueError on any broken rule."""
    if not pairs:
        raise ValueError("at least one arm is required")
    names = [n for n, _ in pairs]
    if len(set(names)) != len(names):
        raise ValueError(f"arm names must be unique: {names}")
    if "none" in names:
        raise ValueError("'none' is reserved and cannot name an arm")
    args: List[str] = []
    for i, (name, spec) in enumerate(pairs):
        kind, _, rest = str(spec).partition(":")
        if kind in ("none", "lean", "inf"):
            if rest or ":" in str(spec):
                raise ValueError(f"arm {name}: '{kind}' takes no value")
        elif kind == "cut":
            if rest != "inf":
                try:
                    ok = math.isfinite(float(rest))
                except ValueError:
                    ok = False
                if not ok:
                    raise ValueError(f"arm {name}: cut needs a number or inf, got {rest!r}")
        elif kind == "stop":
            try:
                s = float(rest)
            except ValueError:
                s = float("nan")
            if not (0.0 < s < 1.0):
                raise ValueError(f"arm {name}: stop needs a number between 0 and 1, got {rest!r}")
        else:
            raise ValueError(f"arm {name}: unknown spec {spec!r}")
        if i == 0 and kind != "none":
            raise ValueError("the first arm must be the baseline (none)")
        args += ["--arm", f"{name}={spec}"]
    return args


def band_counts(count: int, bands: int) -> List[int]:
    """How many views of a set of `count` go to each of `bands` distance bands (the first bands get the extra)."""
    if count < 0 or bands <= 0:
        raise ValueError("count must be >= 0 and bands > 0")
    return [count // bands + (1 if b < count % bands else 0) for b in range(bands)]


# -- pictures --------------------------------------------------------------------------------------------------------

def largest_region(mask: Sequence[Any], width: int, height: int) -> Tuple[int, List[int]]:
    """The largest 4-connected group of true cells in a row-major mask: (size, member indices). (0, []) when no cell
    is true. The share of the picture is size / (width x height)."""
    if width <= 0 or height <= 0 or len(mask) != width * height:
        raise ValueError("mask size does not match width x height")
    seen = bytearray(width * height)
    best: List[int] = []
    for start in range(width * height):
        if not mask[start] or seen[start]:
            continue
        seen[start] = 1
        stack = [start]
        members: List[int] = []
        while stack:
            cur = stack.pop()
            members.append(cur)
            x, y = cur % width, cur // width
            if x > 0 and mask[cur - 1] and not seen[cur - 1]:
                seen[cur - 1] = 1
                stack.append(cur - 1)
            if x + 1 < width and mask[cur + 1] and not seen[cur + 1]:
                seen[cur + 1] = 1
                stack.append(cur + 1)
            if y > 0 and mask[cur - width] and not seen[cur - width]:
                seen[cur - width] = 1
                stack.append(cur - width)
            if y + 1 < height and mask[cur + width] and not seen[cur + width]:
                seen[cur + width] = 1
                stack.append(cur + width)
        if len(members) > len(best):
            best = members
    return len(best), best


def region_outline(members: Sequence[int], width: int, height: int) -> List[int]:
    """The cells of a region that touch a cell outside it (or the picture edge): its outline."""
    inside = set(int(m) for m in members)
    edge: List[int] = []
    for cur in inside:
        x, y = cur % width, cur // width
        if (x == 0 or x + 1 == width or y == 0 or y + 1 == height or (cur - 1) not in inside
                or (cur + 1) not in inside or (cur - width) not in inside or (cur + width) not in inside):
            edge.append(cur)
    return sorted(edge)


def png_bytes_raw(raw_rgb8: bytes, width: int, height: int) -> bytes:
    """An 8-bit RGB PNG from row-major bytes (height x width x 3)."""
    if width <= 0 or height <= 0 or len(raw_rgb8) != width * height * 3:
        raise ValueError("image size does not match its bytes")
    stride = width * 3
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # filter type: none
        rows += raw_rgb8[y * stride:(y + 1) * stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(rows), 6))
            + chunk(b"IEND", b""))


def png_bytes(rgb: Sequence[float], width: int, height: int) -> bytes:
    """An 8-bit RGB PNG of a float image (row-major, values clamped to [0, 1])."""
    if width <= 0 or height <= 0 or len(rgb) != width * height * 3:
        raise ValueError("image size does not match its values")
    raw = bytes(int(round(min(1.0, max(0.0, float(v))) * 255.0)) for v in rgb)
    return png_bytes_raw(raw, width, height)


# -- time (as idea 215) ------------------------------------------------------------------------------------------

def median(values: Sequence[float]) -> float:
    vals = sorted(float(v) for v in values)
    if not vals:
        return float("nan")
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else 0.5 * (vals[mid - 1] + vals[mid])


def view_medians(rows: Iterable[Dict[str, str]], warm_repeats: int = 1) -> Dict[Tuple[int, str], float]:
    """Per (view, arm): the median total frame time (ns) over the repeats after the first `warm_repeats`."""
    kept: Dict[Tuple[int, str], List[float]] = {}
    for r in rows:
        if int(r["repeat"]) < int(warm_repeats):
            continue
        kept.setdefault((int(r["view_id"]), r["arm"]), []).append(float(r["total_ns"]))
    return {key: median(vals) for key, vals in kept.items()}


def ratio_table(per_view: Dict[Tuple[int, str], float], base_arm: str) -> Dict[str, List[float]]:
    """Per arm: the list of (arm time / base time) over the views where both exist, in view order."""
    views = sorted({v for v, _ in per_view})
    arms = sorted({a for _, a in per_view})
    out: Dict[str, List[float]] = {a: [] for a in arms if a != base_arm}
    for v in views:
        base = per_view.get((v, base_arm))
        if base is None or base <= 0.0:
            continue
        for a in out:
            t = per_view.get((v, a))
            if t is not None:
                out[a].append(t / base)
    return out


def split_bootstrap_ci(values: Sequence[float], *, resamples: int, seed: int, alpha: float = 0.05,
                       stat=median) -> Tuple[float, float]:
    """A percentile range of stat over resamples of the views (with replacement). Seeded, so a rerun gives the same
    range. Standard library only."""
    vals = [float(v) for v in values]
    if not vals:
        return (float("nan"), float("nan"))
    rng = random.Random(int(seed))
    n = len(vals)
    stats = []
    for _ in range(int(resamples)):
        sample = [vals[rng.randrange(n)] for _ in range(n)]
        stats.append(stat(sample))
    stats.sort()
    lo_i = max(0, int(math.floor((alpha / 2.0) * len(stats))))
    hi_i = min(len(stats) - 1, int(math.ceil((1.0 - alpha / 2.0) * len(stats))) - 1)
    return (stats[lo_i], stats[hi_i])


def wilson_interval(hits: int, n: int, z: float = WILSON_Z_95) -> Tuple[float, float]:
    """A 95 % range for a share hits / n (Wilson score). Views are taken as independent. (nan, nan) when n is 0."""
    n = int(n)
    if n <= 0:
        return (float("nan"), float("nan"))
    p = float(hits) / n
    z2 = z * z
    centre = (p + z2 / (2.0 * n)) / (1.0 + z2 / n)
    half = (z / (1.0 + z2 / n)) * math.sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n))
    return (max(0.0, centre - half), min(1.0, centre + half))


def removal_pct(arm_amount: float, full_amount: float) -> float:
    """Work removed against the full sort, in percent (keys, splats or blends)."""
    if full_amount <= 0:
        return float("nan")
    return 100.0 * (1.0 - float(arm_amount) / float(full_amount))


def part_savings(base_parts: Dict[str, float], arm_parts: Dict[str, float]) -> Dict[str, object]:
    """Time saved per part (base minus arm, ns; the median per part) and each part's share of the saving in percent.
    The shares are over the sum of the four part savings. "main_part" is the part with the largest saving; None
    when the sum of the savings is not above zero (no saving to explain)."""
    saved = {k: float(base_parts[k]) - float(arm_parts[k]) for k in PARTS}
    total = sum(saved.values())
    if not math.isfinite(total) or total <= 0.0:
        return {"saved_ns": saved, "total_saved_ns": total, "share_pct": {k: float("nan") for k in PARTS},
                "main_part": None}
    share = {k: 100.0 * saved[k] / total for k in PARTS}
    return {"saved_ns": saved, "total_saved_ns": total, "share_pct": share,
            "main_part": max(PARTS, key=lambda k: saved[k])}


# -- validity checks on the tool's rows --------------------------------------------------------------------------

def render_problems(rows: Iterable[Dict[str, str]], what: str = "quality") -> List[str]:
    """Rows whose ok column is not 1 (a render failed, for example a tile key overflow). A row with no ok column is
    a problem too: the tool is older than the flow."""
    bad = [r for r in rows if str(r.get("ok", "")).strip() != "1"]
    if not bad:
        return []
    first = bad[0]
    return [f"{len(bad)} {what} rows have ok != 1, for example view {first.get('view_id')} arm {first.get('arm', '-')}"]


def parity_problems(rows: Iterable[Dict[str, str]], no_twin_arms: Sequence[str]) -> List[str]:
    """Quality rows that differ from the engine's own render. An arm the engine cannot draw (the stop arm) must
    carry parity -1; every other arm must carry 1."""
    problems: List[str] = []
    bad = []
    for r in rows:
        want = "-1" if r["arm"] in no_twin_arms else "1"
        if str(r.get("parity", "")).strip() != want:
            bad.append(r)
    if bad:
        f = bad[0]
        problems.append(f"{len(bad)} rows do not carry the expected engine parity, for example view "
                        f"{f.get('view_id')} arm {f.get('arm')} (parity {f.get('parity')})")
    return problems


def equal_full_problems(rows: Iterable[Dict[str, str]], arms: Sequence[str]) -> List[str]:
    """The control arms (nothing removed) must give the full picture exactly."""
    bad = [r for r in rows if r["arm"] in arms and str(r.get("equal_full", "")).strip() != "1"]
    if not bad:
        return []
    f = bad[0]
    return [f"{len(bad)} control pictures differ from the full sort, for example view {f.get('view_id')} arm "
            f"{f.get('arm')}"]


def stop_guard_floor_db(stop_t: float) -> float:
    """The PSNR a pixel stop level guarantees: every pixel error is at most the level, so PSNR >= -20 log10(level)."""
    return -20.0 * math.log10(float(stop_t))


def stop_guard_problems(rows: Iterable[Dict[str, str]], stop_arm: str, floor_db: float) -> List[str]:
    """The stop arm's guarantee: every view at the floor or above. A miss means the code is wrong."""
    bad = []
    for r in rows:
        if r["arm"] != stop_arm:
            continue
        p = float(r["psnr_vs_full"])
        if math.isnan(p) or p < float(floor_db):
            bad.append(r)
    if not bad:
        return []
    f = bad[0]
    return [f"{len(bad)} views of {stop_arm} are under its guaranteed {float(floor_db):g} dB, for example view "
            f"{f.get('view_id')} at {f.get('psnr_vs_full')} dB"]


def timing_problems(timing_rows: Sequence[Dict[str, str]], quality_rows: Sequence[Dict[str, str]],
                    arm_names: Sequence[str]) -> List[str]:
    """What breaks the link between the timed frames and the parity-checked work. Empty when every line holds:
    every timed frame has ok == 1; every (view, repeat) holds each arm exactly once; the tile keys of every timed
    frame equal the quality row of the same (view, arm); every quality cell given here was timed. quality_rows:
    the quality rows of the TIMED views only."""
    problems: List[str] = []
    bad = [r for r in timing_rows if str(r.get("ok", "")).strip() != "1"]
    if bad:
        f = bad[0]
        problems.append(f"{len(bad)} timed frames have ok != 1, for example view {f.get('view_id')} arm "
                        f"{f.get('arm')} repeat {f.get('repeat')}")
    want: Dict[Tuple[int, str], int] = {(int(r["view_id"]), r["arm"]): int(r["tile_keys"]) for r in quality_rows}
    seen = set()
    differ: List[str] = []
    unknown: List[str] = []
    groups: Dict[Tuple[int, int], List[str]] = {}
    for r in timing_rows:
        key = (int(r["view_id"]), r["arm"])
        groups.setdefault((key[0], int(r["repeat"])), []).append(r["arm"])
        seen.add(key)
        if key not in want:
            unknown.append(f"view {key[0]} arm {key[1]}")
        elif int(r["tile_keys"]) != want[key]:
            differ.append(f"view {key[0]} arm {key[1]}: timed {int(r['tile_keys'])} keys, quality {want[key]}")
    if unknown:
        problems.append(f"{len(unknown)} timed frames have no quality cell, for example {unknown[0]}")
    if differ:
        problems.append(f"{len(differ)} timed frames differ in tile keys from the quality pass, for example {differ[0]}")
    untimed = sorted(k for k in want if k not in seen)
    if untimed:
        problems.append(f"{len(untimed)} quality cells were never timed, for example view {untimed[0][0]} arm "
                        f"{untimed[0][1]}")
    expected = sorted(arm_names)
    wrong = sorted(k for k, arms in groups.items() if sorted(arms) != expected)
    if wrong:
        problems.append(f"{len(wrong)} (view, repeat) groups do not hold every arm exactly once, for example view "
                        f"{wrong[0][0]} repeat {wrong[0][1]}")
    return problems


def count_problems(scene: str, timed_views: int, judged_views: int, ratio_views: Dict[str, int],
                   quality_rows_per_arm: Dict[str, int], arm_names: Sequence[str], needed_arms: Sequence[str],
                   gate_range: Optional[Tuple[float, float]]) -> List[str]:
    """Counts that must be complete before any verdict, per scene: the ratio list of each needed arm (the gate arm
    and the twin) equals the timed-view count; the quality rows of every arm equal the judged-view count; the gate
    arm's range is finite. A short list is a validity failure, never a FAIL of the idea. gate_range is None for a
    scene with no gated arm (no constant holds there): there is no range to check."""
    problems: List[str] = []
    if int(timed_views) <= 0 or int(judged_views) <= 0:
        problems.append(f"{scene}: no timed or no judged views")
    for arm in needed_arms:
        got = int(ratio_views.get(arm, 0))
        if got != int(timed_views):
            problems.append(f"{scene} {arm}: {got} views with a time ratio, expected {int(timed_views)}")
    for arm in arm_names:
        got = int(quality_rows_per_arm.get(arm, 0))
        if got != int(judged_views):
            problems.append(f"{scene} {arm}: {got} quality rows, expected {int(judged_views)}")
    if gate_range is not None:
        lo, hi = gate_range
        if not (isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and math.isfinite(lo)
                and math.isfinite(hi)):
            problems.append(f"{scene}: the gate arm's 95 % range is not finite")
    return problems


def angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    """The angle in degrees between two 3-vectors (not required to be unit length)."""
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    na = math.sqrt(sum(float(x) ** 2 for x in a))
    nb = math.sqrt(sum(float(y) ** 2 for y in b))
    if na == 0.0 or nb == 0.0:
        return float("nan")
    return math.degrees(math.acos(max(-1.0, min(1.0, dot / (na * nb)))))


def smallest_angle(judged: Sequence[Sequence[float]], tuning: Sequence[Sequence[float]]) -> float:
    """The smallest angle from a judged view direction to any tuning view direction (NaN counts as 0: a failure)."""
    best = INF
    for j in judged:
        for t in tuning:
            a = angle_deg(j, t)
            best = min(best, 0.0 if math.isnan(a) else a)
    return best


def sanity_problems(report: Dict[str, Any], limits: Dict[str, Any]) -> List[str]:
    """The value checks on one scene's decode report (plan section 3.3, item 2). Empty when all hold."""
    problems: List[str] = []
    if int(report.get("decoded_splats", 0)) != int(report.get("splat_count", -1)):
        problems.append("decoded splat count differs from the header's")
    if int(report.get("file_bytes", 0)) != int(report.get("expected_file_bytes", -1)):
        problems.append("section sizes do not add up to the file size")
    if int(report.get("non_finite_values", 1)) != 0:
        problems.append(f"{report.get('non_finite_values')} values are not finite")
    share = report.get("rot_length_in_range_share")
    if not isinstance(share, (int, float)) or share < float(limits["min_rot_length_in_range_share"]):
        problems.append(f"only {share} of the rotations have a length between 0.9 and 1.1 before normalising")
    # Main session, 2026-11-27: a scale of exactly 0 is real data (a flat splat whose thin axis rounds to 0 in the
    # file's half floats; the truck has 530 of 1.2 million). A negative scale, or more than 0.5 % of zeros, is a decode
    # fault. The count is kept in the report.
    nps = int(report.get("non_positive_scales", 1))
    if float(report.get("scale_min", 0.0)) < 0.0:
        problems.append("a splat has a negative scale")
    elif nps > 0.005 * max(1, int(report.get("splats", report.get("splat_count", 0)) or 0)):
        problems.append(f"{nps} splats have a scale that is not positive (more than 0.5 % of the scene)")
    radius = report.get("robust_radius")
    med = report.get("scale_median_of_largest_axis")
    if not isinstance(radius, (int, float)) or not (radius > 0.0):
        problems.append("the robust radius is not a positive number")
    elif not isinstance(med, (int, float)) or med > float(limits["max_median_scale_frac_of_radius"]) * radius:
        problems.append(f"the median splat scale {med} is not far below the scene radius {radius}")
    return problems


def res_choice(pilot_frame_s: Optional[float], threshold_s: float, res: int, fallback_res: int) -> Optional[int]:
    """The image size the pilot's seconds per full frame asks for: the planned size, or the fallback above the
    threshold. None when the pilot figure is missing."""
    if pilot_frame_s is None:
        return None
    v = float(pilot_frame_s)
    if not math.isfinite(v) or v <= 0.0:
        return None
    return int(fallback_res) if v > float(threshold_s) else int(res)


def key_reserve(largest_keys: int, factor: float, floor_keys: int = 0) -> int:
    """The tile key reserve for the judged and timed views: `factor` times the largest count of the tuning views,
    and never under `floor_keys`."""
    if largest_keys <= 0:
        raise ValueError("the largest key count must be above 0")
    if not (float(factor) >= 1.0):
        raise ValueError("the reserve factor must be at least 1")
    return max(int(floor_keys), int(math.ceil(float(largest_keys) * float(factor))))


# -- the gate --------------------------------------------------------------------------------------------------------

def faster_than(ratio_median: Any, ci_hi: Any) -> bool:
    """The time leg: the median per-view time ratio AND the upper end of its 95 % range are below 1. Anything that
    is not a finite number is not faster."""
    return (isinstance(ratio_median, (int, float)) and isinstance(ci_hi, (int, float))
            and math.isfinite(ratio_median) and math.isfinite(ci_hi) and ratio_median < 1.0 and ci_hi < 1.0)


def no_gate_row(scene: str) -> Dict[str, Any]:
    """The gate row of a scene where no constant holds the level on the tuning views (decision 352): nothing is
    gated there, and the scene counts as a FAIL of the idea in that scene. Every leg is 0."""
    return {"unit": scene, "faster_ci_upper_below_1": 0.0, "quality_level_holds": 0.0, "no_view_under_floor": 0.0}


def scene_gate_row(scene: str, ratio_median: float, ci_hi: float, psnrs: Sequence[float],
                   level: Dict[str, Any]) -> Dict[str, Any]:
    """One scene's row for the gate spec: faster (median ratio and the upper end of its range below 1), the share
    at the level, no view under the floor."""
    faster = faster_than(ratio_median, ci_hi)
    share_ok, floor_ok = holds_level(psnrs, level)
    return {"unit": scene, "faster_ci_upper_below_1": 1.0 if faster else 0.0,
            "quality_level_holds": 1.0 if share_ok else 0.0, "no_view_under_floor": 1.0 if floor_ok else 0.0}


def validity_broken(validity: Dict[str, Optional[bool]], mode: str) -> List[str]:
    """The broken validity lines. False is broken in every mode. None (not run) is allowed in quick only."""
    return [k for k, v in validity.items() if v is False or (v is None and mode != "quick")]


def validity_text(validity: Dict[str, Optional[bool]]) -> str:
    """The validity lines as words: yes, NO, or "not run (quick)". None is never yes."""
    words = {True: "yes", False: "NO", None: NOT_RUN_QUICK}
    return ", ".join(f"{k} {words[None if v is None else bool(v)]}" for k, v in validity.items())


def gate_sentence(mode: str, broken: Sequence[str], *, verdict: str, passed: int, total: int, detail: str) -> str:
    """The gate sentence of the summary. No result is stated when there is none: a quick run or a broken validity
    line gives "not judged" (with the reason); the numbers follow as a description only. verdict is the gate
    spec's own word (PASS or FAIL); this function never decides."""
    if mode == "quick":
        return f"**Gate: not judged** (quick run: wiring only). Numbers, as a description only: {detail}"
    if broken:
        return (f"**Gate: not judged** (validity line(s) broken: {', '.join(broken)}). Numbers, as a description "
                f"only: {detail}")
    return (f"**Gate, deciding: {verdict}** ({passed} of {total} scenes hold all three legs: faster, the share at "
            f"the level, no view under the floor). {detail}")
