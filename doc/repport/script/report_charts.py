"""Chart generator for the two idea reports (lane W2).

Reads only the report document dict (contract 3.1). Writes PDF charts into
``out_root/<group>/`` where group is ``failed`` or ``winning``.

Rules followed here:
- one style function (``_style``) for every chart;
- titles and axis labels in simple English, titles under 70 characters;
- readable in black and white: hatches and markers, not colour alone;
- direct labels instead of legends;
- idea numbers (``num``) as labels;
- every chart at most 8.3 inches tall and 7.0 inches wide, so it fits one page;
- no chart is ever empty: a chart with no data says ``not comparable`` and why;
- nulls are skipped and the number skipped is stated in an axis label;
- every value comes from the dict; nothing is invented.
"""

from __future__ import annotations

import math
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["pdf.fonttype"] = 42
matplotlib.rcParams["ps.fonttype"] = 42
import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)


GROUPS = ("failed", "winning")
COMPARE_NUMS = ("09", "47", "56")
HATCHES = ["", "//", "..", "xx", "\\\\", "--", "++", "oo"]
KIND_LABELS = {
    "fail": "Failed its gate",
    "lost_confirmation": "Passed its own run, failed its confirmation",
    "no_result": "No result",
}
BASELINE_ORDER = [
    ("sah", "SAH"),
    ("oracle", "Per-view oracle"),
    ("heuristic", "Hand-written heuristic"),
    ("best_single", "Best single structure"),
    ("constant", "Best constant"),
    ("prior_idea", "Earlier idea or model"),
    ("other", "Other"),
    ("none", "No baseline"),
]
BASELINE_LABEL = dict(BASELINE_ORDER)

MAX_HEIGHT = 8.3   # inches: one page
MAX_WIDTH = 7.0    # inches
LINTHRESH = 0.01   # linear band around 0 for symmetric log axes
TITLE_MAX = 69     # titles stay under 70 characters


# ---------------------------------------------------------------- helpers


def _safe(text: Any) -> str:
    """Escape the dollar sign so Matplotlib does not parse it as maths."""
    return str(text).replace("$", r"\$")


def _fit(text: Any) -> str:
    """Keep a title readable: long titles wrap onto lines of about 60 characters, never cut."""
    text = str(text)
    if len(text) <= TITLE_MAX:
        return text
    return textwrap.fill(text, 60)


def _short(text: Any, width: int) -> str:
    return textwrap.shorten(str(text), width=width, placeholder="...")


def _finite(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def _num(idea: Dict[str, Any]) -> str:
    return str(idea.get("num"))


def _hatch(index: int) -> str:
    return HATCHES[index % len(HATCHES)]


def _ysize(nrows: int) -> int:
    """Tick label size that keeps many rows readable."""
    if nrows <= 20:
        return 8
    if nrows <= 40:
        return 7
    if nrows <= 80:
        return 6
    return 5


def _style(ax, title: str, xlabel: str, ylabel: str, grid_axis: str = "x", nrows: int = 0) -> None:
    """The one shared style for every chart."""
    ax.set_title(_safe(_fit(title)), loc="left", fontsize=10, fontweight="bold")
    ax.set_xlabel(_safe(xlabel), fontsize=9)
    ax.set_ylabel(_safe(ylabel), fontsize=9)
    ax.tick_params(labelsize=8)
    if nrows:
        ax.tick_params(axis="y", labelsize=_ysize(nrows))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, color="0.85", linewidth=0.6)
    ax.set_axisbelow(True)


def _figure(nrows: int, width: float = 7.0, row_height: float = 0.28, min_height: float = 2.8):
    """Size a figure by its row count, capped at one page."""
    n = max(nrows, 1)
    height = min(MAX_HEIGHT, max(min_height, 1.4 + row_height * n))
    return plt.subplots(figsize=(min(width, MAX_WIDTH), height))


def _save(fig, path: Path, suptitle: bool = False) -> Path:
    """Fit the layout inside the figure, then save so nothing spills off the page."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fig.tight_layout(rect=(0, 0, 1, 0.95) if suptitle else None)
    except Exception:  # layout is best effort; savefig still runs
        pass
    fig.savefig(str(path), format="pdf", bbox_inches="tight")
    plt.close(fig)
    return path


def _not_comparable(path: Path, title: str, reason: str) -> Path:
    """A chart with no data: centred 'not comparable' text plus the reason."""
    fig, ax = plt.subplots(figsize=(MAX_WIDTH, 2.6))
    ax.set_axis_off()
    ax.set_title(_safe(_fit(title)), loc="left", fontsize=10, fontweight="bold")
    body = "not comparable\n" + textwrap.fill(reason, 70)
    ax.text(0.5, 0.5, _safe(body), ha="center", va="center", fontsize=11,
            transform=ax.transAxes)
    return _save(fig, path)


def _families_in(doc: Dict[str, Any], ideas: Sequence[Dict[str, Any]]) -> List[Tuple[str, str]]:
    """Families with at least one idea in the group, in catalogue order."""
    present: Dict[str, str] = {}
    for idea in ideas:
        fid = idea.get("family")
        if fid and fid not in present:
            present[fid] = idea.get("family_title") or fid
    order = [f.get("id") for f in doc.get("families") or []]
    ids = [f for f in order if f in present] + [f for f in present if f not in order]
    return [(f, present[f]) for f in ids]


def _symlog_axis(ax, vals: Sequence[float]) -> None:
    """Symmetric log x axis around 0, with bars and labels kept on the page."""
    ax.set_xscale("symlog", linthresh=LINTHRESH)
    lo = min(0.0, min(vals))
    hi = max(0.0, max(vals))
    # The negative limit is 30 times the most negative value and the positive limit is
    # 4 times the most positive one, so bar-end labels stay inside the axes.
    left = lo * 30.0 if lo < 0 else -LINTHRESH * 4.0
    right = hi * 4.0 if hi > 0 else LINTHRESH * 4.0
    ax.set_xlim(left, right)


def _spans_1000(vals: Sequence[float]) -> bool:
    """True when the non-zero magnitudes differ by more than a factor of 1000."""
    mags = [abs(v) for v in vals if abs(v) > 0]
    return bool(mags) and max(mags) / min(mags) > 1000


# ---------------------------------------------------------------- charts


def _verdict_counts(ideas, g: str, out: Path) -> Path:
    path = out / "verdict_counts.pdf"
    title = "Failed ideas by kind" if g == "failed" else "Winning ideas by verdict"
    if not ideas:
        return _not_comparable(path, title, "There are no ideas in this group.")
    counts: Dict[str, int] = {}
    for idea in ideas:
        if g == "failed":
            key = idea.get("failed_kind") or idea.get("verdict") or "unknown"
        else:
            key = idea.get("verdict") or "unknown"
        counts[key] = counts.get(key, 0) + 1
    keys = list(counts)
    fig, ax = plt.subplots(figsize=(MAX_WIDTH, 3.2))
    xs = list(range(len(keys)))
    vals = [counts[k] for k in keys]
    bars = ax.bar(xs, vals, color="0.85", edgecolor="black", linewidth=0.8)
    for k, bar in enumerate(bars):
        bar.set_hatch(_hatch(k))
    for x, v in zip(xs, vals):
        ax.annotate(str(v), (x, v), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=9)
    ax.set_xticks(xs)
    ax.set_xticklabels([textwrap.fill(KIND_LABELS.get(k, k), 22) for k in keys])
    ax.set_ylim(0, max(vals) * 1.15 + 0.5)
    _style(ax, f"{title} ({len(ideas)} ideas)", "Kind or verdict (from verdict.json)",
           "Number of ideas", grid_axis="y")
    return _save(fig, path)


def _ideas_per_family(doc, ideas, out: Path) -> Path:
    path = out / "ideas_per_family.pdf"
    title = "Ideas per family"
    if not ideas:
        return _not_comparable(path, title, "There are no ideas in this group.")
    fams = _families_in(doc, ideas)
    counts = [sum(1 for i in ideas if i.get("family") == fid) for fid, _ in fams]
    fig, ax = _figure(len(fams), row_height=0.4, min_height=2.4)
    ys = list(range(len(fams)))
    for y, c in zip(ys, counts):
        ax.barh(y, c, color="0.85", edgecolor="black", linewidth=0.8, hatch=_hatch(y))
        ax.annotate(str(c), (c, y), xytext=(3, 0), textcoords="offset points", va="center", fontsize=8)
    ax.set_yticks(ys)
    ax.set_yticklabels([textwrap.fill(str(t), 34) for _, t in fams])
    ax.invert_yaxis()
    ax.set_xlim(0, max(counts) * 1.15 + 0.5)
    _style(ax, f"{title} ({len(ideas)} ideas)", "Number of ideas", "Family", nrows=len(fams))
    return _save(fig, path)


def _margins(ideas, out: Path) -> Path:
    path = out / "margins.pdf"
    title = "Gate margin per idea"
    if not ideas:
        return _not_comparable(path, title, "There are no ideas in this group.")
    rows = [i for i in ideas if i.get("comparable") and _finite(i.get("worst_margin"))]
    skipped = len(ideas) - len(rows)
    if not rows:
        return _not_comparable(path, title, "No idea in this group has a comparable gate value, "
                                            "so there are no margins to show.")
    vals = [float(i["worst_margin"]) for i in rows]
    fig, ax = _figure(len(rows), row_height=0.26)
    ys = list(range(len(rows)))
    any_partial = any(bool(i.get("partial")) for i in rows)
    for y, v, idea in zip(ys, vals, rows):
        if v >= 0:
            ax.barh(y, v, color="0.75", edgecolor="black", linewidth=0.6)
        else:
            ax.barh(y, v, color="white", edgecolor="black", hatch="//", linewidth=0.6)
        star = " *" if idea.get("partial") else ""
        ax.annotate(f"{v:+.4g}{star}", (v, y), xytext=(4 if v >= 0 else -4, 0),
                    textcoords="offset points", va="center",
                    ha="left" if v >= 0 else "right", fontsize=7)
    ax.axvline(0, color="black", linestyle="--", linewidth=1)
    _symlog_axis(ax, vals)
    ax.set_yticks(ys)
    ax.set_yticklabels([_num(i) for i in rows])
    ax.tick_params(axis="y", pad=8)  # keep idea numbers clear of the bar-end labels
    ax.invert_yaxis()
    _style(ax, f"{title}: {len(rows)} shown, {skipped} not comparable",
           "Margin, log scale (above 0: gate met; dashed line: gate)"
           + ("\n* only some gate conditions have a recorded number" if any_partial else ""),
           "Idea number", nrows=len(rows))
    return _save(fig, path)


def _baseline_matrix(ideas, out: Path) -> Path:
    path = out / "baseline_matrix.pdf"
    title = "Baseline class per idea"
    if not ideas:
        return _not_comparable(path, title, "There are no ideas in this group.")
    classes = [c for c, _ in BASELINE_ORDER]
    fig, ax = _figure(len(ideas), width=6.5, row_height=0.22, min_height=2.8)
    for y, idea in enumerate(ideas):
        used = idea.get("baseline_classes") or []
        for x, c in enumerate(classes):
            if c in used:
                ax.scatter(x, y, marker="x" if c == "none" else "o", s=36,
                           color="black", zorder=3)
    ax.set_xticks(range(len(classes)))
    ax.set_xticklabels([textwrap.fill(BASELINE_LABEL[c], 14) for c in classes],
                       rotation=30, ha="right")
    ax.set_yticks(range(len(ideas)))
    ax.set_yticklabels([_num(i) for i in ideas])
    ax.set_xlim(-0.5, len(classes) - 0.5)
    ax.set_ylim(len(ideas) - 0.5, -0.5)
    _style(ax, f"{title} ({len(ideas)} ideas); a dot marks a class used",
           "Baseline class", "Idea number", grid_axis="both", nrows=len(ideas))
    return _save(fig, path)


def _gain_vs_baseline(ideas, out: Path) -> Path:
    path = out / "gain_vs_baseline.pdf"
    title = "Gain over baseline"
    if not ideas:
        return _not_comparable(path, title, "There are no ideas in this group.")
    entries: List[Tuple[str, str, str, float]] = []
    for idea in ideas:
        first = (idea.get("baseline_classes") or ["none"])[0]
        for row in idea.get("rows") or []:
            criterion = str(row.get("criterion") or "")
            if "ratio" in criterion and _finite(row.get("value")):
                gain = (1.0 - float(row["value"])) * 100.0
                entries.append((first, _num(idea), criterion, gain))
    if entries:
        order = {c: k for k, (c, _) in enumerate(BASELINE_ORDER)}
        entries.sort(key=lambda e: order.get(e[0], len(order)))
        gains = [e[3] for e in entries]
        log_axis = _spans_1000(gains)
        fig, ax = _figure(len(entries), row_height=0.24)
        ys = list(range(len(entries)))
        for y, (cls, num, crit, gain) in zip(ys, entries):
            face = "black" if gain >= 0 else "white"
            ax.scatter(gain, y, marker="o", s=34, facecolor=face, edgecolor="black", zorder=3)
            ax.annotate(f"{gain:+.1f}%", (gain, y), xytext=(6, 0),
                        textcoords="offset points", va="center", fontsize=7)
        ax.axvline(0, color="black", linestyle="--", linewidth=1)
        if log_axis:
            _symlog_axis(ax, gains)
        else:
            pad = max(abs(g) for g in gains) * 0.3 or 1.0
            ax.set_xlim(min(0.0, min(gains)) - pad, max(0.0, max(gains)) + pad)
        ax.set_yticks(ys)
        ax.set_yticklabels([f"{num}  {crit}  ({BASELINE_LABEL.get(cls, cls)})"
                            for cls, num, crit, _ in entries])
        ax.invert_yaxis()
        scale = "log scale. " if log_axis else ""
        _style(ax, f"{title}: {len(entries)} ratio rows by baseline class",
               f"Gain = (1 - ratio) x 100 %, {scale}Filled dot: beat baseline; open dot: did not",
               "Idea, criterion (baseline class)", nrows=len(entries))
        return _save(fig, path)

    # Fallback: no ratio rows in this group, so show pass fractions.
    fracs = []
    for idea in ideas:
        p, t = idea.get("passed"), idea.get("total")
        if _finite(p) and _finite(t) and t > 0:
            fracs.append((_num(idea), float(p) / float(t), p, t))
    skipped = len(ideas) - len(fracs)
    if not fracs:
        return _not_comparable(path, title, "This group has no ratio rows and no pass counts.")
    fig, ax = _figure(len(fracs), row_height=0.26)
    ys = list(range(len(fracs)))
    for y, (num, frac, p, t) in zip(ys, fracs):
        ax.barh(y, frac, color="0.75", edgecolor="black", linewidth=0.6)
        ax.annotate(f"{int(p)} of {int(t)}", (frac, y), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=7)
    ax.set_yticks(ys)
    ax.set_yticklabels([num for num, _, _, _ in fracs])
    ax.invert_yaxis()
    ax.set_xlim(0, 1.25)
    _style(ax, f"Pass fraction per idea ({skipped} ideas with no count not shown)",
           "Fraction of checks passed (no ratio rows in this group)", "Idea number", nrows=len(fracs))
    return _save(fig, path)


def _family_chart(ideas, fid: str, ftitle: str, out: Path) -> Path:
    path = out / f"family_{fid}.pdf"
    fam = [i for i in ideas if i.get("family") == fid]
    if not fam:
        return _not_comparable(path, ftitle, "There are no ideas in this family in this group.")
    no_count = [i for i in fam if not (_finite(i.get("passed")) and _finite(i.get("total")))]
    fig, ax = _figure(len(fam), row_height=0.3, min_height=2.4)
    ys = list(range(len(fam)))
    xmax = 1.0
    for y, idea in zip(ys, fam):
        p, t = idea.get("passed"), idea.get("total")
        if _finite(p) and _finite(t):
            ax.barh(y, t, color="white", edgecolor="black", hatch="//", linewidth=0.8)
            ax.barh(y, p, color="0.55", edgecolor="black", linewidth=0.8)
            ax.annotate(f"{int(p)} of {int(t)}", (t, y), xytext=(4, 0),
                        textcoords="offset points", va="center", fontsize=7)
            xmax = max(xmax, float(t))
        else:
            ax.annotate("no count", (0, y), xytext=(4, 0), textcoords="offset points",
                        va="center", fontsize=7, style="italic")
    ax.set_yticks(ys)
    ax.set_yticklabels([_num(i) for i in fam])
    ax.invert_yaxis()
    ax.set_xlim(0, xmax * 1.25)
    _style(ax, f"{ftitle}: passed per idea ({len(fam)} ideas, {len(no_count)} no count)",
           "Checks passed (solid) out of checks run (hatched outline)", "Idea number", nrows=len(fam))
    return _save(fig, path)


def _seeds_chart(idea: Dict[str, Any], out: Path) -> Path:
    num = _num(idea)
    path = out / f"seeds_{num}.pdf"
    seed_rows = idea.get("seed_rows") or []
    labels: List[str] = []
    for r in seed_rows:
        if r.get("label") not in labels:
            labels.append(str(r.get("label")))
    usable = [r for r in seed_rows if _finite(r.get("value"))]
    skipped = len(seed_rows) - len(usable)
    if not usable:
        return _not_comparable(path, f"Seeds for idea {num}",
                               "No seed row of this idea has a recorded value.")
    height = min(MAX_HEIGHT, 1.8 + 1.1 * len(labels) + 0.3 * len(usable))
    fig, axes = plt.subplots(len(labels), 1, figsize=(MAX_WIDTH, height), squeeze=False)
    skip_note = f" ({skipped} seed rows with no value not shown)" if skipped else ""
    for ax, label in zip(axes[:, 0], labels):
        items = [r for r in usable if str(r.get("label")) == label]
        if not items:
            ax.set_axis_off()
            ax.set_title(_safe(_fit(label + ": not comparable (no value)")), loc="left", fontsize=9)
            continue
        ys = list(range(len(items)))
        for y, r in zip(ys, items):
            value = float(r["value"])
            lo, hi = r.get("ci_low"), r.get("ci_high")
            if _finite(lo) and _finite(hi):
                ax.errorbar(value, y, xerr=[[max(0.0, value - float(lo))], [max(0.0, float(hi) - value)]],
                            fmt="none", ecolor="black", capsize=4, linewidth=1)
            ax.scatter(value, y, marker="o", s=40, color="black", zorder=3)
            ax.annotate(f"{value:.4f}", (value, y), xytext=(0, 6), ha="center",
                        textcoords="offset points", va="bottom", fontsize=7)
        if " / " in label:
            ax.axvline(1.0, color="black", linestyle="--", linewidth=1)
            xlabel = "Value (dashed line at 1.0 = same as the baseline)"
        else:
            xlabel = "Value"
        ax.set_yticks(ys)
        ax.set_yticklabels(["seed %s" % r["seed"] if r.get("seed") is not None else "no seed"
                            for r in items])
        ax.invert_yaxis()
        ax.margins(x=0.2)
        _style(ax, label, xlabel + skip_note, "Seed", nrows=len(items))
    fig.suptitle(_safe(_fit(f"Idea {num}: value per seed")),
                 x=0.01, ha="left", fontsize=10, fontweight="bold")
    return _save(fig, path, suptitle=True)


def _compare_chart(doc: Dict[str, Any], idea: Optional[Dict[str, Any]], num: str, out: Path) -> Path:
    path = out / f"compare_{num}.pdf"
    title = f"Idea {num} against its confirmation"
    if idea is None:
        return _not_comparable(path, title, "The idea is not in the report document.")
    partner_id = idea.get("partner")
    # The partner is a full folder id such as "59_recursive_node_wise_confirm".
    partner = None
    for other in doc.get("ideas") or []:
        if partner_id and other.get("id") == partner_id:
            partner = other
            break
    if partner is None:
        return _not_comparable(path, title, "No confirmation idea is recorded for this idea.")
    pnum = str(partner.get("num"))
    own_rows = [r for r in idea.get("seed_rows") or [] if _finite(r.get("value"))]
    other_rows = partner.get("seed_rows") or []
    labels: List[str] = []
    for r in own_rows:
        if r.get("label") not in labels:
            labels.append(str(r.get("label")))
    pairs: List[Tuple[str, Any, float, float]] = []
    for label in labels:
        for r in own_rows:
            if str(r.get("label")) != label:
                continue
            match = None
            for q in other_rows:
                if (str(q.get("label")) == label and q.get("seed") == r.get("seed")
                        and _finite(q.get("value"))):
                    match = q
                    break
            if match is not None:
                pairs.append((label, r.get("seed"), float(r["value"]), float(match["value"])))
    unmatched = len(own_rows) - len(pairs)
    if not pairs:
        return _not_comparable(path, title,
                               "No seed value is recorded for both this idea and its confirmation "
                               "with the same label.")
    plabels = []
    for label, _, _, _ in pairs:
        if label not in plabels:
            plabels.append(label)
    height = min(MAX_HEIGHT, 1.8 + 1.1 * len(plabels) + 0.35 * len(pairs))
    fig, axes = plt.subplots(len(plabels), 1, figsize=(MAX_WIDTH, height), squeeze=False)
    skip_note = f"; {unmatched} original seed rows with no match not shown" if unmatched else ""
    for ax, label in zip(axes[:, 0], plabels):
        items = [p for p in pairs if p[0] == label]
        ys: List[float] = []
        names: List[str] = []
        for k, (_, seed, own_v, other_v) in enumerate(items):
            seed_txt = "seed %s" % seed if seed is not None else "no seed"
            y_own = 2 * k
            y_other = 2 * k + 1
            ax.scatter(own_v, y_own, marker="o", s=40, color="black", zorder=3)
            ax.annotate(f"{own_v:.4f}", (own_v, y_own), xytext=(0, 6), ha="center",
                        textcoords="offset points", va="bottom", fontsize=7)
            ax.scatter(other_v, y_other, marker="D", s=30, facecolor="white",
                       edgecolor="black", zorder=3)
            ax.annotate(f"{other_v:.4f}", (other_v, y_other), xytext=(0, 6), ha="center",
                        textcoords="offset points", va="bottom", fontsize=7)
            ys += [y_own, y_other]
            names += ["%s, idea %s" % (seed_txt, num), "%s, idea %s" % (seed_txt, pnum)]
        if " / " in label:
            ax.axvline(1.0, color="black", linestyle="--", linewidth=1)
        ax.set_yticks(ys)
        ax.set_yticklabels(names)
        ax.set_ylim(max(ys) + 0.6, min(ys) - 0.6)
        ax.margins(x=0.2)
        _style(ax, label, "Value (circle: original; open diamond: confirmation)" + skip_note,
               "Seed and idea", nrows=len(names))
    fig.suptitle(_safe(_fit(f"{title}: per seed")),
                 x=0.01, ha="left", fontsize=10, fontweight="bold")
    return _save(fig, path, suptitle=True)


# ---------------------------------------------------------------- entry point


def build_charts(doc: dict, out_root: Path) -> list[Path]:
    """Write every chart of contract 3.7 under ``out_root/<group>/``."""
    out_root = Path(out_root)
    written: List[Path] = []
    all_ideas = list(doc.get("ideas") or [])
    for g in GROUPS:
        out = out_root / g
        out.mkdir(parents=True, exist_ok=True)
        ideas = [i for i in all_ideas if i.get("group") == g]
        written.append(_verdict_counts(ideas, g, out))
        written.append(_ideas_per_family(doc, ideas, out))
        written.append(_margins(ideas, out))
        written.append(_baseline_matrix(ideas, out))
        written.append(_gain_vs_baseline(ideas, out))
        for fid, ftitle in _families_in(doc, ideas):
            written.append(_family_chart(ideas, fid, str(ftitle), out))
        if g == "winning":
            for idea in ideas:
                if idea.get("seed_rows"):
                    written.append(_seeds_chart(idea, out))
            for num in COMPARE_NUMS:
                found = None
                for idea in ideas:
                    if _num(idea) == num:
                        found = idea
                        break
                written.append(_compare_chart(doc, found, num, out))
    return written
