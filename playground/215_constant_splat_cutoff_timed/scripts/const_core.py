"""Idea 215 - pure helpers for the timed constant cutoff (standard library only; no numpy, no files, no tool).

Everything the flow decides from numbers lives here, so the tests can check it on toy tables:
  cut_value          the normalized cutoff of one arm on one view (shell median minus D, clipped to [0, 1])
  arm_args           the tool's --arm arguments, with the argument rules checked before any run
  share_at_db        the share of views at or above a dB level (a NaN view counts as below)
  view_medians       per view and arm: the median frame time over the repeats kept (the first repeat is warm-up)
  ratio_table        per view: frame time of an arm over frame time of the full sort
  split_bootstrap_ci       a percentile range over views (resampled with the standard library generator, seeded)
  removal_pct        keys removed against the full sort, in percent
  anchor_problems    the old views' key sums against idea 202's record
  angle_deg          the angle between two view directions
  png_bytes          an 8-bit PNG of a float RGB image (for the screenshots; zlib and struct only)
  count_at_db        the count behind a share (views at the level, views in all)
  wilson_interval    a 95 % range for a share (Wilson score; views taken as independent)
  render_problems    quality rows whose ok column is not 1 (a failed render)
  timing_problems    timed frames that failed, an arm missing in a (view, repeat), or sort keys that differ from the
                     parity-checked quality cell of the same view and arm
  count_problems     view counts of the gate arm and the twin, quality rows per arm, a finite range
  median_problems    the recomputed shell medians against the config's (idea 185's function, 1e-9)
  anchor_quality_problems   the old views' share at the level and worst view against idea 202's record
  angle_floor_ok     the smallest angle to idea 33's directions against the floor (None when not read)
  validity_broken, validity_text   which validity lines are broken, and their words (yes / NO / not run (quick))
  part_savings       time saved per part against a base arm, with each part's share of the saving
  shells_missing     the shells whose figure misses a level (a FAIL names them)
  gate_sentence      the gate sentence of the summary ("not judged" in quick or with a broken validity line)
"""
from __future__ import annotations

import math
import random
import struct
import zlib
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# The cut amounts (idea 202's, unchanged). The arm names are the config's; the table is checked by a test.
CUT_AMOUNTS: Dict[str, float] = {"const_m00": 0.0, "const_d05": 0.05, "const_d10": 0.10, "const_d15": 0.15}
CLIP_LO, CLIP_HI = 0.0, 1.0
REMOVAL_TOLERANCE_PCT = 0.005  # the record's removal figures have two decimals; half of the last digit
SPEC_KINDS = ("none", "lean", "inf", "cut")
PARTS = ("frustum_ns", "emit_ns", "sort_ns", "blend_ns")
PART_NAMES = {"frustum_ns": "frustum test (with clearing the buffers)", "emit_ns": "cutoff, projection and key emit",
              "sort_ns": "sort and tile ranges", "blend_ns": "blend"}
WILSON_Z_95 = 1.959963984540054
NOT_RUN_QUICK = "not run (quick)"


def clip_unit(value: float) -> float:
    """Clip a normalized cutoff to [0, 1]."""
    return min(CLIP_HI, max(CLIP_LO, float(value)))


def cut_value(shell_median: float, depth_down: float) -> float:
    """The normalized cutoff of one arm for a view in a shell: the shell median lowered by D, clipped to [0, 1]."""
    d = float(depth_down)
    if not math.isfinite(d) or d < 0.0:
        raise ValueError(f"a cut amount must be a finite number >= 0, got {depth_down}")
    return clip_unit(float(shell_median) - d)


def arm_args(arms: Sequence[Tuple[str, str]], shell_medians: Sequence[float] = ()) -> List[str]:
    """The tool's --arm arguments for (name, spec) pairs, checked before any run.

    spec is "none" (the baseline), "lean" (no cutoff and no per-splat near-depth call), "inf" (the cutoff path with
    nothing removed) or "cut:D". Rules: at least one arm; the first arm is "none"; names unique and not "none"; only
    "cut" takes a value; a cut arm needs the shell medians (one per shell). Raises ValueError on any broken rule."""
    if not arms:
        raise ValueError("at least one arm is required")
    names = [n for n, _ in arms]
    if len(set(names)) != len(names):
        raise ValueError(f"arm names must be unique: {names}")
    if "none" in names:
        raise ValueError("'none' is reserved and cannot name an arm")
    args: List[str] = []
    for i, (name, spec) in enumerate(arms):
        kind, _, rest = str(spec).partition(":")
        if kind not in SPEC_KINDS:
            raise ValueError(f"arm {name}: unknown spec {spec!r}")
        if kind != "cut" and (rest or ":" in str(spec)):
            raise ValueError(f"arm {name}: '{kind}' takes no value")
        if kind == "cut":
            d = float(rest) if rest else float("nan")
            if not math.isfinite(d) or d < 0.0:
                raise ValueError(f"arm {name}: cut needs a number >= 0, got {rest!r}")
            if not shell_medians:
                raise ValueError(f"arm {name}: cut arms need the shell medians")
        if i == 0 and kind != "none":
            raise ValueError("the first arm must be the baseline (none)")
        args += ["--arm", f"{name}={spec}"]
    return args


def share_at_db(psnrs: Iterable[float], db: float) -> float:
    """The share of views whose PSNR is at least db. A NaN view is below every level."""
    vals = list(psnrs)
    if not vals:
        return float("nan")
    hit = sum(1 for v in vals if not math.isnan(v) and v >= float(db))
    return hit / len(vals)


def median(values: Sequence[float]) -> float:
    vals = sorted(float(v) for v in values)
    if not vals:
        return float("nan")
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else 0.5 * (vals[mid - 1] + vals[mid])


def view_medians(rows: Iterable[Dict[str, str]], warm_repeats: int = 1) -> Dict[Tuple[int, str], float]:
    """Per (view, arm): the median total frame time (ns) over the repeats after the first `warm_repeats`.

    rows: the timing CSV as dicts (view_id, repeat, arm, total_ns)."""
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
    range. Standard library only (no numpy random call in this module)."""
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


def removal_pct(arm_keys: float, full_keys: float) -> float:
    """Sort keys removed against the full sort, in percent."""
    if full_keys <= 0:
        return float("nan")
    return 100.0 * (1.0 - float(arm_keys) / float(full_keys))


def anchor_problems(sums: Dict[str, float], record: Dict[str, object]) -> List[str]:
    """The old test views' key sums against idea 202's record. sums: arm -> keys over the views (must hold 'full').
    record: {"full_keys": int, "removal_pct": {arm: pct}}. Returns the problems (empty when every line holds)."""
    problems: List[str] = []
    full = sums.get("full")
    if full is None:
        return ["no full-sort sum for the old views"]
    if round(full) != int(record["full_keys"]):
        problems.append(f"full sort keys {round(full)}, 202 recorded {record['full_keys']}")
    for arm, pct in dict(record.get("removal_pct", {})).items():
        if arm not in sums:
            problems.append(f"{arm}: no sum for the old views")
            continue
        got = removal_pct(sums[arm], full)
        if not math.isfinite(got) or abs(got - float(pct)) > REMOVAL_TOLERANCE_PCT:
            problems.append(f"{arm}: removal {got:.2f} %, 202 recorded {float(pct):.2f} %")
    return problems


def angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    """The angle in degrees between two 3-vectors (not required to be unit length)."""
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    na = math.sqrt(sum(float(x) ** 2 for x in a))
    nb = math.sqrt(sum(float(y) ** 2 for y in b))
    if na == 0.0 or nb == 0.0:
        return float("nan")
    c = max(-1.0, min(1.0, dot / (na * nb)))
    return math.degrees(math.acos(c))


def nearest_angles(fresh: Sequence[Sequence[float]], old: Sequence[Sequence[float]]) -> Tuple[float, float]:
    """(smallest, median) over the fresh directions of the angle to the nearest old direction."""
    nearest = []
    for f in fresh:
        best = min(angle_deg(f, o) for o in old)
        nearest.append(best)
    nearest = [x for x in nearest if math.isfinite(x)]
    if not nearest:
        return (float("nan"), float("nan"))
    return (min(nearest), median(nearest))


def count_at_db(psnrs: Iterable[float], db: float) -> Tuple[int, int]:
    """(views at or above db, views in all). A NaN view is below every level (as share_at_db)."""
    vals = list(psnrs)
    hit = sum(1 for v in vals if not math.isnan(v) and v >= float(db))
    return hit, len(vals)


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


def render_problems(quality_rows: Iterable[Dict[str, str]]) -> List[str]:
    """Quality rows whose ok column is not 1 (the render of the arm or of the view's baseline failed). A row with no
    ok column is a problem too: the tool is older than the flow."""
    bad = [r for r in quality_rows if str(r.get("ok", "")).strip() != "1"]
    if not bad:
        return []
    first = bad[0]
    return [f"{len(bad)} quality rows have ok != 1, for example view {first.get('view_id')} arm {first.get('arm')}"]


def timing_problems(timing_rows: Sequence[Dict[str, str]], quality_rows: Sequence[Dict[str, str]],
                    arm_names: Sequence[str]) -> List[str]:
    """What breaks the link between the timed frames and the parity-checked work. Empty when every line holds:
    every timed frame has ok == 1; every (view, repeat) holds each arm exactly once; the tile keys of every timed
    frame equal the quality row of the same (view, arm); every quality cell was timed."""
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


def count_problems(fresh_count: int, ratio_views: Dict[str, int], quality_rows_per_arm: Dict[str, int],
                   arm_names: Sequence[str], needed_arms: Sequence[str],
                   gate_range: Tuple[float, float]) -> List[str]:
    """Counts that must equal the fresh-view count before any verdict: the ratio list of each needed arm (the gate
    arm and the twin), and the quality rows of every arm. The gate arm's range must be finite. An empty or short
    list is a validity failure (ERROR), never a FAIL of the idea."""
    problems: List[str] = []
    n = int(fresh_count)
    if n <= 0:
        problems.append("no fresh views")
    for arm in needed_arms:
        got = int(ratio_views.get(arm, 0))
        if got != n:
            problems.append(f"{arm}: {got} views with a time ratio, expected {n}")
    for arm in arm_names:
        got = int(quality_rows_per_arm.get(arm, 0))
        if got != n:
            problems.append(f"{arm}: {got} quality rows, expected {n}")
    lo, hi = gate_range
    if not (isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and math.isfinite(lo) and math.isfinite(hi)):
        problems.append("the gate arm's 95 % range is not finite")
    return problems


def median_problems(recomputed: Dict[int, float], config: Sequence[float], tol: float = 1e-9) -> List[str]:
    """The shell medians recomputed from the pinned arrays (shell code -> median, idea 185's function) against the
    config's list (in shell order). Empty when every shell agrees to tol."""
    problems: List[str] = []
    codes = sorted(int(k) for k in recomputed)
    if codes != list(range(len(config))):
        return [f"shell codes {codes} do not match the {len(config)} config medians"]
    for code in codes:
        got = float(recomputed[code])
        want = float(config[code])
        if not math.isfinite(got) or abs(got - want) > float(tol):
            problems.append(f"shell {code}: recomputed {got:.12g}, config {want:.12g}")
    return problems


def anchor_quality_problems(psnrs: Sequence[float], record: Dict[str, object]) -> List[str]:
    """The old views' quality of one arm against idea 202's record. record: {"arm", "psnr_db", "share", "worst_db",
    "share_tolerance", "worst_db_tolerance"}. Empty when the share at the level and the worst view both agree."""
    arm = str(record.get("arm", "arm"))
    vals = [float(v) for v in psnrs]
    if not vals:
        return [f"{arm}: no old view to compare with 202's record"]
    problems: List[str] = []
    share = share_at_db(vals, float(record["psnr_db"]))
    if abs(share - float(record["share"])) > float(record["share_tolerance"]):
        problems.append(f"{arm}: share at {float(record['psnr_db']):g} dB is {share:.4f}, 202 recorded "
                        f"{float(record['share']):.4f}")
    finite = [v for v in vals if not math.isnan(v)]
    worst = min(finite) if len(finite) == len(vals) else float("nan")
    if not math.isfinite(worst) or abs(worst - float(record["worst_db"])) > float(record["worst_db_tolerance"]):
        problems.append(f"{arm}: worst view {worst:.2f} dB, 202 recorded {float(record['worst_db']):.2f} dB")
    return problems


def angle_floor_ok(smallest_deg: Optional[float], floor_deg: float) -> Optional[bool]:
    """True when the smallest angle from a fresh direction to the nearest old one is at least the floor. None when
    the angle was not read (quick mode without the dataset). A NaN angle is a failure."""
    if smallest_deg is None:
        return None
    v = float(smallest_deg)
    return math.isfinite(v) and v >= float(floor_deg)


def validity_broken(validity: Dict[str, Optional[bool]], mode: str) -> List[str]:
    """The broken validity lines. False is broken in every mode. None (not run) is allowed in quick only: a full
    run with a line that was not run is broken."""
    return [k for k, v in validity.items() if v is False or (v is None and mode != "quick")]


def validity_text(validity: Dict[str, Optional[bool]]) -> str:
    """The validity lines as words: yes, NO, or "not run (quick)" for a line that was not run. None is never yes."""
    words = {True: "yes", False: "NO", None: NOT_RUN_QUICK}
    return ", ".join(f"{k} {words[None if v is None else bool(v)]}" for k, v in validity.items())


def part_savings(base_parts: Dict[str, float], arm_parts: Dict[str, float]) -> Dict[str, object]:
    """Time saved per part (base minus arm, ns; the median per part) and each part's share of the saving in percent.

    The shares are over the sum of the four part savings, so they add up to 100. "main_part" is the part with the
    largest saving; None when the sum of the savings is not above zero (no saving to explain)."""
    saved = {k: float(base_parts[k]) - float(arm_parts[k]) for k in PARTS}
    total = sum(saved.values())
    if not math.isfinite(total) or total <= 0.0:
        return {"saved_ns": saved, "total_saved_ns": total, "share_pct": {k: float("nan") for k in PARTS},
                "main_part": None}
    share = {k: 100.0 * saved[k] / total for k in PARTS}
    return {"saved_ns": saved, "total_saved_ns": total, "share_pct": share,
            "main_part": max(PARTS, key=lambda k: saved[k])}


def shells_missing(per_shell: Dict[str, float], level: float, *, need: str) -> List[str]:
    """The shells whose figure misses the level, in shell order. need is "below" (a time ratio must be below the
    level) or "at_least" (a quality share must be at least the level). A NaN figure misses."""
    if need not in ("below", "at_least"):
        raise ValueError(f"need must be 'below' or 'at_least', got {need!r}")
    out: List[str] = []
    for shell in sorted(per_shell, key=lambda s: int(s)):
        v = float(per_shell[shell])
        ok = math.isfinite(v) and (v < float(level) if need == "below" else v >= float(level))
        if not ok:
            out.append(str(shell))
    return out


def gate_sentence(mode: str, broken: Sequence[str], *, verdict: str, faster: bool, holds: bool, detail: str) -> str:
    """The gate sentence of the summary. No result is stated when there is none: a quick run or a broken validity
    line gives "not judged" (with the reason); the numbers follow as a description only. verdict is the gate
    spec's own word (PASS or FAIL); this function never decides."""
    if mode == "quick":
        return f"**Gate (B): not judged** (quick run: wiring only). Numbers, as a description only: {detail}"
    if broken:
        return (f"**Gate (B): not judged** (validity line(s) broken: {', '.join(broken)}). Numbers, as a description "
                f"only: {detail}")
    return (f"**Gate (B), deciding: {verdict}.** Faster than the full sort with the 95 % range below 1: "
            f"{'yes' if faster else 'no'}; quality level holds on the fresh views: {'yes' if holds else 'no'}. {detail}")


def png_bytes(rgb: Sequence[float], width: int, height: int) -> bytes:
    """An 8-bit RGB PNG of a float image (row-major, height x width x 3, values clamped to [0, 1])."""
    if width <= 0 or height <= 0 or len(rgb) != width * height * 3:
        raise ValueError("image size does not match its values")
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type: none
        base = y * width * 3
        for x in range(width * 3):
            v = min(1.0, max(0.0, float(rgb[base + x])))
            raw.append(int(round(v * 255.0)))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))
