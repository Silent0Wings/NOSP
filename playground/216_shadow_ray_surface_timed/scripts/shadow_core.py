"""Idea 216, step 1 (the timed build): the pure rules. No GPU, no tool, no field file is read here.

Plan: .ignore/implementation/plan_216_shadow_ray_surface_timed.md.

What lives here (numpy and the standard library only; run_flow.py reads the files and calls these):
  * the shadow ray rule: a point facing away from the light is dark with no walk; a cell the learned surface hides from
    the light is declared in shadow with no walk; every other facing point is answered by the plain any-hit walk, so
    its answer is the exact one. Wrong shadows (false) and missed shadows are counted against the exact answer;
  * the mask packing the GPU reads (one bit per cell, 32 cells per word, bit i & 31 of word i >> 5);
  * the light sets (on_range, between, outside) and fresh camera and light positions (seeded, split_* functions);
  * the gate maths: the time ratio per frame (the 3 lights of one set of one view), the median, the 95 % bootstrap
    range over whole views, the largest median and upper end over the model seeds, what a statue needs to be judged,
    the statue rule, the A/A control, the time breakdown shares, the break-even and the time against the ray count;
  * the checks: fresh seeds against the seeds earlier ideas have read, idea 197's own lights, the mask against the CPU
    reference, the truth pass against the verify pass, the quality rows from the tool's read-back answers;
  * a PNG writer for the screenshots (zlib and struct only).

Random numbers: only inside functions whose names start with split (the repository rule). Everything else is exact.
"""
from __future__ import annotations

import re
import struct
import zlib
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

ARM_ANY_HIT = "any_hit"
ARM_ANY_HIT_B = "any_hit_b"
ARM_SURFACE = "surface"
ARM_STATIC = "surface_static"
ARM_BEST = "best_possible"
ARM_STORED = "stored_mask"
ARM_MAP_PREFIX = "shadow_map_"
SET_ON_RANGE = "on_range"
SET_BETWEEN = "between"
SET_OUTSIDE = "outside"
WORD_BITS = 32


# -- the shadow ray rule ----------------------------------------------------------------------------------------------

def unit(v: np.ndarray) -> np.ndarray:
    """Row-wise unit vectors. A zero-length row is an error (a camera or a normal must have a direction)."""
    a = np.asarray(v, np.float64)
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    if np.any(n <= 0.0):
        raise ValueError("zero-length vector")
    return a / n


def camera_facing_normal(normal: np.ndarray, eye: np.ndarray, point: np.ndarray) -> np.ndarray:
    """The normal turned toward the camera (dot(n, eye - point) >= 0). Rows of (N, 3)."""
    n = unit(normal)
    to_eye = np.asarray(eye, np.float64)[None, :] - np.asarray(point, np.float64)
    flip = np.sum(n * to_eye, axis=1) < 0.0
    n = n.copy()
    n[flip] *= -1.0
    return n


def facing_light(normal_cam: np.ndarray, to_light: np.ndarray) -> np.ndarray:
    """True where the camera-facing normal points at the light (dot > 0). Back-facing points are dark by this test alone
    and are not walked in any arm (the same in every arm, so the comparison is fair)."""
    return np.sum(np.asarray(normal_cam, np.float64) * np.asarray(to_light, np.float64)[None, :], axis=1) > 0.0


def shadow_origin(point: np.ndarray, normal_cam: np.ndarray, half_diag: float, eps_rel: float) -> np.ndarray:
    """The shadow ray origin: the hit point pushed off the surface along its camera-facing normal."""
    return np.asarray(point, np.float64) + np.asarray(normal_cam, np.float64) * (eps_rel * half_diag)


def surface_answer(cell: np.ndarray, kept_from_light: np.ndarray, exact_in_shadow: np.ndarray,
                   facing: np.ndarray) -> Dict[str, np.ndarray]:
    """The answer of the surface arm for facing points, and its wrong answers against the exact one.

    cell: (N,) cell id of each point (the triangle's cluster); kept_from_light: (U,) bool, True = kept from the light's
    eye; exact_in_shadow: (N,) bool from the plain any-hit walk. A point in a hidden cell is declared in shadow with no
    walk; any other point keeps the exact answer. Returns boolean arrays: declared (no walk), answer (in shadow), false
    (answered shadow, exactly lit), missed (answered lit, exactly shadowed: zero by construction)."""
    c = np.asarray(cell, np.int64)
    exact = np.asarray(exact_in_shadow, bool)
    fac = np.asarray(facing, bool)
    declared = fac & ~np.asarray(kept_from_light, bool)[c]
    answer = np.where(declared, True, exact)
    false = answer & ~exact
    missed = ~answer & exact
    return {"declared": declared, "answer": answer, "false": false, "missed": missed}


def pack_mask_bits(kept: np.ndarray) -> np.ndarray:
    """Packs a bool (U,) mask into uint32 words: cell i is bit (i & 31) of word (i >> 5). The GPU reads the same layout."""
    k = np.asarray(kept, bool).ravel()
    words = np.zeros((k.size + WORD_BITS - 1) // WORD_BITS, np.uint64)
    idx = np.flatnonzero(k)
    np.bitwise_or.at(words, idx // WORD_BITS, np.left_shift(np.uint64(1), (idx % WORD_BITS).astype(np.uint64)))
    return words.astype(np.uint32)


def unpack_mask_bits(words: np.ndarray, cells: int) -> np.ndarray:
    """The inverse of pack_mask_bits: a bool (cells,) mask."""
    w = np.asarray(words, np.uint64).ravel()
    i = np.arange(cells, dtype=np.int64)
    return ((w[i // WORD_BITS] >> (i % WORD_BITS).astype(np.uint64)) & np.uint64(1)).astype(bool)


def wrong_shares(lit: int, declared: int, false: int) -> Dict[str, Optional[float]]:
    """False shadows as a share of the lit points and of the declared points (both in percent; None when the base is 0).
    Reported beside every saving. A saving that comes with false shadows is not free."""
    return {"false_of_lit_pct": 100.0 * false / lit if lit > 0 else None,
            "false_of_declared_pct": 100.0 * false / declared if declared > 0 else None}


def saved_walk_share(declared: int, facing: int) -> Optional[float]:
    """Share (percent) of the facing points that skipped the walk because their cell was hidden from the light."""
    return 100.0 * declared / facing if facing > 0 else None


# -- light sets and fresh positions ----------------------------------------------------------------------------------

def range_class(distance_radii: float, trained_lo: float, trained_hi: float, on_range: Sequence[float],
                tol: float = 1.0e-6) -> str:
    """The light set a light belongs to, from its distance in bounding radii: on_range when it sits on a trained
    distance, between when it lies inside the trained range but not on one, outside otherwise (the field keeps every
    cell there, so the surface arm falls back to the walk)."""
    d = float(distance_radii)
    if any(abs(d - x) <= tol for x in on_range):
        return SET_ON_RANGE
    if trained_lo < d < trained_hi:
        return SET_BETWEEN
    return SET_OUTSIDE


def split_fresh_directions(n: int, seed: int) -> np.ndarray:
    """n uniform random unit directions (N, 3) from a seed no earlier idea has read."""
    rng = np.random.default_rng(int(seed))
    v = rng.normal(size=(int(n), 3))
    return unit(v)


def min_angle_deg(dirs: np.ndarray, refs: np.ndarray) -> np.ndarray:
    """For each direction, the smallest angle (degrees) to any reference direction."""
    d = unit(dirs)
    r = unit(refs)
    cos = np.clip(d @ r.T, -1.0, 1.0)
    return np.degrees(np.arccos(np.max(cos, axis=1)))


def split_fresh_views(n: int, seed: int, held_dirs: np.ndarray, min_deg: float, max_rounds: int = 50) -> np.ndarray:
    """n camera directions at least min_deg from every held direction (rejection sampling with the seed). Raises when
    the seed cannot fill n (a bad seed or too many held views)."""
    out: List[np.ndarray] = []
    rng = np.random.default_rng(int(seed))
    for _ in range(max_rounds):
        cand = unit(rng.normal(size=(max(n, 8), 3)))
        ok = min_angle_deg(cand, held_dirs) >= float(min_deg) if len(held_dirs) else np.ones(len(cand), bool)
        for c in cand[ok]:
            out.append(c)
            if len(out) == n:
                return np.stack(out)
    raise ValueError(f"could not draw {n} fresh views {min_deg} deg from the held views in {max_rounds} rounds")


def light_positions(centre: Sequence[float], radius: float, distances_radii: Sequence[float],
                    dirs: np.ndarray) -> np.ndarray:
    """Light positions with an INDEPENDENT direction for every light: `dirs` holds one direction per light, views x
    distances of them, in camera order (camera 0's lights first). Light k stands at distance
    distances_radii[k mod len(distances)] x radius from the field's centre, along dirs[k]. So the three lights of a
    frame are three points of the sphere of directions, not three distances on one ray."""
    c = np.asarray(centre, np.float64)
    d = np.asarray(dirs, np.float64)
    nd = len(distances_radii)
    if nd == 0 or d.ndim != 2 or d.shape[1] != 3 or len(d) % nd != 0:
        raise ValueError("one direction per light is needed: views x distances rows of 3")
    dist = np.tile(np.asarray([float(x) for x in distances_radii], np.float64), len(d) // nd)
    return c[None, :] + float(radius) * dist[:, None] * unit(d)


def fitted_fovy_deg(camera_distance_radii: float, fill: float) -> float:
    """The vertical field of view that fits the statue's bounding sphere to the frame: a camera at d radii sees the
    sphere under the half angle asin(1 / d); with fill 1 the sphere touches the top and bottom of the frame, with a
    larger fill the camera is zoomed in by that factor (the sphere is `fill` frame heights tall)."""
    d, f = float(camera_distance_radii), float(fill)
    if not d > 1.0 or not f > 0.0:
        raise ValueError("the camera must be outside the bounding sphere and the fill positive")
    half = np.arctan(np.tan(np.arcsin(1.0 / d)) / f)
    return float(np.degrees(2.0 * half))


def shell_angles(lights: np.ndarray, eyes: np.ndarray, centre: Sequence[float], radius: float,
                 relative_tolerance: float = 0.05) -> np.ndarray:
    """Per light: the smallest angle (degrees, seen from the centre) to an eye position on the SAME distance shell,
    that is an eye whose distance in radii is within relative_tolerance of the light's. NaN when no eye is on the
    light's shell."""
    c = np.asarray(centre, np.float64)
    lv = np.atleast_2d(np.asarray(lights, np.float64)) - c[None, :]
    ev = np.atleast_2d(np.asarray(eyes, np.float64)) - c[None, :]
    ld = np.linalg.norm(lv, axis=1) / float(radius)
    ed = np.linalg.norm(ev, axis=1) / float(radius)
    out = np.full(len(lv), np.nan)
    for i in range(len(lv)):
        same = np.abs(ed - ld[i]) <= float(relative_tolerance) * ld[i]
        if np.any(same):
            out[i] = float(min_angle_deg(lv[i:i + 1], ev[same])[0])
    return out


def view_csv_text(eyes: np.ndarray, targets: np.ndarray, up: Sequence[float], fovy_deg: float) -> str:
    """The views file the tool reads: header, then index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy (the idea 183 / 197 format)."""
    lines = ["index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy"]
    for i, (e, t) in enumerate(zip(eyes, targets)):
        lines.append(",".join(f"{x:.9g}" for x in (i, *e, *t, *up, fovy_deg)))
    return "\n".join(lines) + "\n"


# -- gate maths --------------------------------------------------------------------------------------------------------

def pair_ratios(time_arm: np.ndarray, time_base: np.ndarray) -> np.ndarray:
    """Per camera-light pair: time(arm) / time(base), NaN where the base is zero or not finite."""
    a = np.asarray(time_arm, np.float64)
    b = np.asarray(time_base, np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = a / b
    return np.where((b > 0) & np.isfinite(r), r, np.nan)


def finite_median(values: np.ndarray) -> float:
    v = np.asarray(values, np.float64)
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size else float("nan")


def frame_medians(rows: Sequence[Dict[str, Any]]) -> Dict[Tuple[str, str, str], Dict[str, float]]:
    """Per (set, view, arm), that is per FRAME (the lights of one set of one view) and arm: the median over the timed
    rounds of the frame's time, in microseconds, two ways: `total` = host step + the passes that prepare the answer +
    the passes that answer the rays (the gated number), and `wall` = the finish-to-finish wall time of the step. Also
    the frame's facing `rays`. Rows are those of the tool's time.csv."""
    acc: Dict[Tuple[str, str, str], Dict[str, List[float]]] = {}
    for r in rows:
        a = acc.setdefault((str(r["set"]), str(r["view"]), str(r["arm"])), {"total": [], "wall": [], "rays": []})
        a["total"].append(float(r["cpu_us"]) + float(r["gpu_score_us"]) + float(r["gpu_shadow_us"]))
        a["wall"].append(float(r["wall_us"]))
        a["rays"].append(float(r["rays"]))
    return {k: {"total": finite_median(np.asarray(v["total"])), "wall": finite_median(np.asarray(v["wall"])),
                "rays": finite_median(np.asarray(v["rays"])), "rounds": float(len(v["total"]))} for k, v in acc.items()}


def frame_ratios(medians: Dict[Tuple[str, str, str], Dict[str, float]], set_name: str, arm: str, base: str,
                 column: str = "total") -> Dict[str, Any]:
    """Per frame of one light set, in a fixed view order: time(arm) / time(base) on one column (`total` or `wall`).
    Returns the ratios, the view of each ratio, and `missing`: the frames that have one arm and not the other, or a
    ratio that is not finite. Nothing is dropped without being counted: the caller decides what a missing frame means."""
    views = sorted({k[1] for k in medians if k[0] == set_name and k[2] in (arm, base)}, key=lambda v: (len(v), v))
    ratios: List[float] = []
    kept: List[str] = []
    missing = 0
    for v in views:
        a, b = medians.get((set_name, v, arm)), medians.get((set_name, v, base))
        if a is None or b is None or not b[column] > 0 or not np.isfinite(a[column] / b[column]):
            missing += 1
            continue
        ratios.append(a[column] / b[column])
        kept.append(v)
    return {"ratios": np.asarray(ratios, np.float64), "views": kept, "missing": missing}


def split_bootstrap_range_by_view(values: np.ndarray, views: Sequence[Any], resamples: int, seed: int) -> Tuple[float, float]:
    """The 2.5 and 97.5 percentiles of the median when whole VIEWS (cameras) are resampled with their values: a view
    drawn twice brings all its values twice. The lights of one camera share its picture, so the camera is the unit
    that was drawn, not the camera-light pair. Seeded; NaN values are dropped first."""
    v = np.asarray(values, np.float64)
    ids = np.asarray([str(x) for x in views])
    if v.shape[0] != ids.shape[0]:
        raise ValueError("one view id per value is needed")
    ok = np.isfinite(v)
    v, ids = v[ok], ids[ok]
    if v.size == 0:
        return float("nan"), float("nan")
    names, inverse = np.unique(ids, return_inverse=True)
    groups = [v[inverse == g] for g in range(len(names))]
    rng = np.random.default_rng(int(seed))
    draws = rng.integers(0, len(groups), size=(int(resamples), len(groups)))
    meds = np.empty(int(resamples), np.float64)
    same_size = len({len(g) for g in groups}) == 1
    if same_size:
        table = np.stack(groups)                       # views x values per view
        meds = np.median(table[draws].reshape(int(resamples), -1), axis=1)
    else:
        for i in range(int(resamples)):
            meds[i] = np.median(np.concatenate([groups[g] for g in draws[i]]))
    return float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))


def split_bootstrap_range(values: np.ndarray, resamples: int, seed: int) -> Tuple[float, float]:
    """The 2.5 and 97.5 percentiles of the median over bootstrap resamples of the pairs (seeded). NaN pair values are
    dropped first. The draw is the resampling itself, so the seed decides the range."""
    v = np.asarray(values, np.float64)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return float("nan"), float("nan")
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, v.size, size=(int(resamples), v.size))
    meds = np.median(v[idx], axis=1)
    return float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))


def worst_seed(per_seed: Dict[str, Dict[str, float]], require_all: bool = True) -> Dict[str, Any]:
    """What a statue is judged at over its model seeds: the LARGEST median ratio and the LARGEST upper end, each taken
    on its own (they may come from two seeds), so every seed must clear both limits. per_seed: {seed: {"median": m,
    "upper": u}}. With require_all (the gate's path) a seed whose median or upper end is not finite is an error, never
    left out; without it (a table for a run that is already INCOMPLETE) such seeds are skipped."""
    bad = [s for s, r in per_seed.items() if not (np.isfinite(r["median"]) and np.isfinite(r["upper"]))]
    if bad and require_all:
        raise ValueError(f"seed(s) without a finite ratio: {sorted(bad)}")
    finite = {s: r for s, r in per_seed.items() if s not in bad}
    if not finite:
        raise ValueError("no seed has a finite ratio")
    med_seed = max(finite, key=lambda s: (finite[s]["median"], s))
    up_seed = max(finite, key=lambda s: (finite[s]["upper"], s))
    return {"median": finite[med_seed]["median"], "median_seed": med_seed,
            "upper": finite[up_seed]["upper"], "upper_seed": up_seed, "seeds": len(finite)}


def completeness_problems(per_seed: Dict[str, Dict[str, Any]], seeds_expected: Sequence[Any], frames_expected: int) -> List[str]:
    """What is missing for a statue to be judged, as sentences (empty when nothing is): an expected model seed that
    was not timed, a seed whose median or upper end is not finite, a seed with another count of gated frames than
    expected, or frames left out of its ratio. per_seed: {seed: {"median", "upper", "frames", "missing"}}."""
    out: List[str] = []
    for s in [str(x) for x in seeds_expected]:
        r = per_seed.get(s)
        if r is None:
            out.append(f"seed {s} was not timed")
            continue
        if not (np.isfinite(r["median"]) and np.isfinite(r["upper"])):
            out.append(f"seed {s} has no finite ratio")
        if int(r["frames"]) != int(frames_expected):
            out.append(f"seed {s} has {int(r['frames'])} gated frames, expected {int(frames_expected)}")
        if int(r.get("missing", 0)) != 0:
            out.append(f"seed {s} lacks {int(r['missing'])} frame(s) in its ratio")
    return out


def time_against_rays(rays: Sequence[float], times_us: Sequence[float]) -> Dict[str, Optional[float]]:
    """How a frame's time follows its ray count, over the frames of one statue and arm: the straight line
    time = fixed + slope x rays (least squares). `fixed_share_pct` is the fixed part as a share of the median frame
    time: near 100 the pass is flat (its time does not follow the rays), near 0 it is all per-ray work. Fields are
    None with fewer than 3 frames or when every frame has the same ray count."""
    x = np.asarray(rays, np.float64)
    y = np.asarray(times_us, np.float64)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    none: Dict[str, Optional[float]] = {"frames": float(x.size), "us_per_1000_rays": None, "fixed_us": None,
                                        "fixed_share_pct": None, "r2": None}
    if x.size < 3 or float(np.ptp(x)) == 0.0:
        return none
    slope, fixed = np.polyfit(x, y, 1)
    resid = y - (fixed + slope * x)
    total = float(np.sum((y - y.mean()) ** 2))
    med = float(np.median(y))
    return {"frames": float(x.size), "us_per_1000_rays": float(slope * 1000.0), "fixed_us": float(fixed),
            "fixed_share_pct": float(100.0 * fixed / med) if med > 0 else None,
            "r2": float(1.0 - float(np.sum(resid ** 2)) / total) if total > 0 else None}


def statue_passes(median: float, upper: float, median_max: float = 1.0, upper_max: float = 1.0) -> bool:
    """The gate's per-statue rule: the median and the upper end of the bootstrap range are both below the limit."""
    return bool(np.isfinite(median) and np.isfinite(upper) and median < median_max and upper < upper_max)


def gate_rows(worst: Dict[str, Dict[str, float]]) -> List[Dict[str, Any]]:
    """One row per statue for GateSpec: unit, and the two criteria the gate reads (worst seed)."""
    rows = []
    for name, r in worst.items():
        rows.append({"unit": name, "surface_median_ratio_worst_seed": r["median"],
                     "surface_upper_ratio_worst_seed": r["upper"]})
    return rows


def aa_check(ratio: float, half_width: float, ratio_max: float, half_max: float) -> Dict[str, Any]:
    """The A/A twin: |ratio - 1| within ratio_max and the half-width of its bootstrap range within half_max."""
    ok = bool(np.isfinite(ratio) and np.isfinite(half_width) and abs(ratio - 1.0) <= ratio_max and half_width <= half_max)
    return {"ratio": ratio, "half_width": half_width, "ok": ok}


def time_shares(parts: Dict[str, float]) -> Dict[str, Optional[float]]:
    """Each part as a share (percent) of the total of the parts of one arm and one frame."""
    total = sum(float(v) for v in parts.values())
    return {k: (100.0 * float(v) / total if total > 0 else None) for k, v in parts.items()}


def break_even(score_us: float, saved_us: float) -> Optional[float]:
    """Scoring cost against the time the skipped walks saved, in the same unit: below 1, the scoring pays for itself.
    None when nothing was saved."""
    return float(score_us) / float(saved_us) if saved_us > 0 else None


# -- fresh seeds against the seeds earlier ideas have read -------------------------------------------------------------

_SEED_WORD = re.compile(r"seed", re.IGNORECASE)
_WHOLE_NUMBER = re.compile(r"(?<![\w.])\d+(?![\w.])")


def seeds_in_text(text: str) -> Set[int]:
    """Every whole number that stands after the word seed on a line of a config text (JSON or YAML). A line such as
    `"seeds": [1337, 2024, 7]` gives {1337, 2024, 7}; `view_seed: 20261791` gives {20261791}. A number that is part of
    a word or of a decimal is not taken. The result may hold a few numbers that are not seeds (anything else on such a
    line): that only makes the check stricter."""
    found: Set[int] = set()
    for line in str(text).splitlines():
        m = _SEED_WORD.search(line)
        if m is None:
            continue
        for num in _WHOLE_NUMBER.findall(line[m.end():]):
            found.add(int(num))
    return found


def fresh_seed_table(view_seed: int, light_seed: int, meshes: int, sets: int) -> Dict[str, int]:
    """The seeds this flow draws from, by name: mesh number m draws its cameras from view_seed + m, and the lights of
    its set number s from light_seed + 100 s + m (the same rule the views stage uses)."""
    table: Dict[str, int] = {}
    for mi in range(int(meshes)):
        table[f"views[mesh {mi}]"] = int(view_seed) + mi
        for si in range(int(sets)):
            table[f"lights[set {si}][mesh {mi}]"] = int(light_seed) + 100 * si + mi
    return table


def run_seed_table(view_seed: int, light_seed: int, meshes: int, sets: int, quick_offset: int) -> Dict[str, int]:
    """Every seed the flow can draw from: the gated (full run) seeds, and the quick run's own seeds, which are the
    gated ones moved by quick_offset. A quick run therefore never draws a gated view or light."""
    if int(quick_offset) == 0:
        raise ValueError("the quick run needs its own seeds: the offset must not be 0")
    table = dict(fresh_seed_table(view_seed, light_seed, meshes, sets))
    quick = fresh_seed_table(int(view_seed) + int(quick_offset), int(light_seed) + int(quick_offset), meshes, sets)
    table.update({f"quick {name}": seed for name, seed in quick.items()})
    return table


def fresh_seed_problems(ours: Dict[str, int], used: Iterable[int]) -> List[str]:
    """What is wrong with the fresh seeds, as sentences (empty when nothing is): one used twice in this flow, or one an
    earlier idea has read."""
    problems: List[str] = []
    seen: Dict[int, str] = {}
    used_set = {int(u) for u in used}
    for name, seed in ours.items():
        if seed in seen:
            problems.append(f"{name} and {seen[seed]} share the seed {seed}")
        else:
            seen[seed] = name
        if seed in used_set:
            problems.append(f"{name} uses the seed {seed}, which an earlier idea has read")
    return problems


# -- idea 197's own lights (check 2) -----------------------------------------------------------------------------------

def at_eye_light_lines(view_lines: Sequence[str], offsets: Sequence[int], views: Optional[int] = None) -> List[str]:
    """The lights of idea 197's point-light count, as lines of this flow's lights file (no header): light p of view v
    stands at the eye of view (v + offsets[p]) mod V. `view_lines` are the data lines of a views file
    (index,px,py,pz,...); the position fields are copied as text, so the tool reads the same numbers idea 197's tool
    read. `views` limits V to the first views. An offset that is a multiple of V would put a light at its own view's
    eye and is refused (as idea 197's tool refuses it)."""
    rows = [ln.split(",") for ln in view_lines if ln.strip()]
    v_count = len(rows) if views is None else int(views)
    if v_count < 1 or v_count > len(rows):
        raise ValueError("the view count does not fit the views file")
    out: List[str] = []
    for v in range(v_count):
        for p, off in enumerate(offsets):
            if int(off) % v_count == 0:
                raise ValueError("an offset that is a multiple of the view count puts the light at the view's own eye")
            f = rows[(v + int(off)) % v_count]
            if len(f) < 4:
                raise ValueError("a view line has no position")
            out.append(f"{v},at_eye,{p},{f[1].strip()},{f[2].strip()},{f[3].strip()},0,at_eye")
    return out


def share_difference(ours_pct: float, record_pct: float, tolerance_points: float) -> Dict[str, Any]:
    """This run's skipped-test share against idea 197's record, in points, and whether it is within the tolerance. A
    value that is not finite is never within it."""
    ok = bool(np.isfinite(ours_pct) and np.isfinite(record_pct) and abs(ours_pct - record_pct) <= float(tolerance_points))
    diff = float(ours_pct - record_pct) if np.isfinite(ours_pct) and np.isfinite(record_pct) else float("nan")
    return {"ours_pct": float(ours_pct), "record_pct": float(record_pct), "difference_points": diff, "within": ok}


# -- the checks on the tool's read-back answers ------------------------------------------------------------------------

def mask_reference_check(scores: np.ndarray, tau: float, gpu_kept: np.ndarray, outside: np.ndarray,
                         tolerance: float) -> Dict[str, int]:
    """Check 3 for a batch of lights. scores (L, U): the CPU reference scores; gpu_kept (L, U) bool: the tool's masks;
    outside (L,) bool: lights outside the trained shells (every cell kept there). A bit may differ from the reference
    only where the score is within `tolerance` of the threshold (the GPU reads a half-float table): such bits are
    `differ`; any other difference is `hard`, and so is any hidden cell of an outside light."""
    f = np.asarray(scores, np.float64)
    out = np.asarray(outside, bool)
    ref = f >= float(tau)
    ref[out] = True
    diff = ref != np.asarray(gpu_kept, bool)
    near = np.abs(f - float(tau)) <= float(tolerance)
    near[out] = False
    return {"differ": int(np.count_nonzero(diff)), "hard": int(np.count_nonzero(diff & ~near)),
            "in_band": int(np.count_nonzero(near))}


def mask_offenders(scores: np.ndarray, tau: float, gpu_kept: np.ndarray, outside: np.ndarray, tolerance: float,
                   limit: int = 8) -> List[Dict[str, Any]]:
    """The cells mask_reference_check counts as `hard`, named: the light (row of the batch), the cell, the reference
    score, its distance to the threshold and the bit the tool wrote. At most `limit` of them, the farthest from the
    threshold first. For the message of a failed check, so one run names the cause."""
    f = np.asarray(scores, np.float64)
    out = np.asarray(outside, bool)
    ref = f >= float(tau)
    ref[out] = True
    kept = np.asarray(gpu_kept, bool)
    near = np.abs(f - float(tau)) <= float(tolerance)
    near[out] = False
    lights, cells = np.nonzero((ref != kept) & ~near)
    order = np.argsort(-np.abs(f[lights, cells] - float(tau)), kind="stable")[: int(limit)]
    return [{"light": int(lights[i]), "cell": int(cells[i]), "score": float(f[lights[i], cells[i]]),
             "score_minus_threshold": float(f[lights[i], cells[i]] - float(tau)),
             "tool_kept": bool(kept[lights[i], cells[i]]), "outside_shells": bool(out[lights[i]])} for i in order]


def half_table(cos_a: np.ndarray, sin_a: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """The cosines and sines as the run time reads them: rounded to float32, then to IEEE half (the two steps of idea
    179's BuildHalfTable), and widened again. The scoring pass and its CPU mirror read this table, never the exact
    values, so a reference that is compared with them bit for bit must read it too."""
    c = np.asarray(cos_a, np.float32).astype(np.float16).astype(np.float64)
    s = np.asarray(sin_a, np.float32).astype(np.float16).astype(np.float64)
    return c, s


def fitted_fill(pilot_median_rays: float, pilot_fill: float, target_rays: float, min_fill: float, max_fill: float) -> float:
    """The zoom of the gated load for one statue, from a pilot count: with the same eyes, the picture grows with the
    fill, so the rays of a light grow with its square (until the statue leaves the frame). The fill that brings the
    pilot's median rays per gated light to the target, kept inside [min_fill, max_fill]."""
    r, f0 = float(pilot_median_rays), float(pilot_fill)
    if not (r > 0.0 and f0 > 0.0 and float(target_rays) > 0.0 and 0.0 < float(min_fill) <= float(max_fill)):
        raise ValueError("the pilot count, the fills and the target must be positive, and min_fill <= max_fill")
    fill = f0 * float(np.sqrt(float(target_rays) / r))
    return float(min(max(fill, float(min_fill)), float(max_fill)))


def crop_share_pct(pilot_hit_pixels: float, pilot_fill: float, hit_pixels: float, fill: float) -> Optional[float]:
    """How much of the statue's picture the zoom cut off, in percent: the pilot's hit pixels scaled by the square of
    the zoom ratio are what an uncropped picture would hold; the share of them that is not in the zoomed picture is
    the crop. 0 when nothing is cut (small negative values are pixel rounding). None without pilot pixels."""
    want = float(pilot_hit_pixels) * (float(fill) / float(pilot_fill)) ** 2
    return float(100.0 * (1.0 - float(hit_pixels) / want)) if want > 0 else None


def truth_disagreements(truth_rows: Sequence[Dict[str, Any]], verify_rows: Sequence[Dict[str, Any]],
                        arm: str = ARM_ANY_HIT) -> List[str]:
    """The lights whose facing rays or exact shadow counts differ between the truth pass and the verify pass (two runs
    of the same CPU walk must agree), as sentences. Rows are matched by (view, light)."""
    want = {(int(r["view"]), int(r["light"])): (int(r["rays"]), int(r["in_shadow"])) for r in truth_rows}
    out: List[str] = []
    seen = 0
    for r in verify_rows:
        if r["arm"] != arm:
            continue
        key = (int(r["view"]), int(r["light"]))
        got = (int(r["rays"]), int(r["exact_shadow"]))
        seen += 1
        if key not in want:
            out.append(f"view {key[0]} light {key[1]} is not in the truth pass")
        elif want[key] != got:
            out.append(f"view {key[0]} light {key[1]}: truth {want[key]}, verify {got}")
    if seen == 0:
        out.append("the verify pass has no rows of the baseline arm")
    return out


def quality_from_verify(rows: Sequence[Dict[str, Any]], set_name: str, arm: str) -> Dict[str, Any]:
    """The quality row of one arm on one light set, from the tool's read-back answers against the exact walk. Pooled
    over the camera-light pairs: lit points wrongly shadowed as a share of the lit points and of the declared points,
    shadowed points wrongly lit as a share of the shadowed points, and the share of facing points that skipped the
    walk. Per pair: the median and the worst wrong-shadow share of the lit points. Shares are in percent; None when
    the base is zero."""
    rays = shadow = declared = wrong_shadow = wrong_lit = mismatch = pairs = 0
    per_pair: List[float] = []
    for r in rows:
        if r["set"] != set_name or r["arm"] != arm:
            continue
        n, s = int(r["rays"]), int(r["exact_shadow"])
        ws, wl = int(r["wrong_shadow"]), int(r["wrong_lit"])
        rays += n
        shadow += s
        declared += int(r["declared"])
        wrong_shadow += ws
        wrong_lit += wl
        mismatch += int(r["mismatch"])
        pairs += 1
        if n - s > 0:
            per_pair.append(100.0 * ws / (n - s))
    lit = rays - shadow
    shares = wrong_shares(lit, declared, wrong_shadow)
    return {"pairs": pairs, "facing": rays, "lit": lit, "shadowed": shadow, "declared": declared,
            "wrong_shadow": wrong_shadow, "wrong_lit": wrong_lit, "mismatch": mismatch,
            "wrong_shadow_of_lit_pct": shares["false_of_lit_pct"],
            "wrong_shadow_of_declared_pct": shares["false_of_declared_pct"],
            "wrong_lit_of_shadowed_pct": 100.0 * wrong_lit / shadow if shadow > 0 else None,
            "saved_walk_pct": saved_walk_share(declared, rays),
            "pair_median_wrong_shadow_of_lit_pct": float(np.median(per_pair)) if per_pair else None,
            "pair_worst_wrong_shadow_of_lit_pct": float(np.max(per_pair)) if per_pair else None}


def renderer_of(log_text: str) -> Optional[str]:
    """The renderer name the tool printed (`renderer: NAME (GL x.y)`), or None."""
    m = re.search(r"^renderer:\s*(.+?)\s*$", str(log_text), re.MULTILINE)
    return m.group(1) if m else None


# -- time by part ------------------------------------------------------------------------------------------------------

TIME_PARTS = ("cpu_us", "gpu_score_us", "gpu_shadow_us")


def part_medians(rows: Sequence[Dict[str, Any]], set_name: str) -> Dict[str, Dict[str, float]]:
    """Per arm, on one light set: the median over every timed step of each part (host step, the pass that prepares the
    answer, the pass that answers the rays), in microseconds, and their sum under `total_us`."""
    acc: Dict[str, Dict[str, List[float]]] = {}
    for r in rows:
        if r["set"] != set_name:
            continue
        a = acc.setdefault(r["arm"], {k: [] for k in TIME_PARTS})
        for k in TIME_PARTS:
            a[k].append(float(r[k]))
    out: Dict[str, Dict[str, float]] = {}
    for arm, parts in acc.items():
        med = {k: finite_median(np.asarray(v)) for k, v in parts.items()}
        med["total_us"] = float(sum(med[k] for k in TIME_PARTS))
        out[arm] = med
    return out


def losing_part(arm: Dict[str, float], base: Dict[str, float]) -> Dict[str, Any]:
    """Which part of an arm costs the most against the baseline: per part, arm minus base in microseconds, and the
    name of the largest positive difference (None when no part costs more)."""
    extra = {k: float(arm[k]) - float(base[k]) for k in TIME_PARTS}
    worst = max(extra, key=lambda k: extra[k])
    return {"extra_us": extra, "part": worst if extra[worst] > 0 else None}


# -- screenshots -------------------------------------------------------------------------------------------------------

def write_png(path: str, rgb: np.ndarray) -> None:
    """A PNG of an (H, W, 3) uint8 array, with the standard library only (zlib and struct)."""
    a = np.asarray(rgb, np.uint8)
    if a.ndim != 3 or a.shape[2] != 3:
        raise ValueError("write_png expects an (H, W, 3) uint8 array")
    h, w, _ = a.shape
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
