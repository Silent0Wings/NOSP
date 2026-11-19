#!/usr/bin/env python3
"""Analyze nosp_view_depth_ab CSV output (view-depth-headless-ab-benchmark).

Python 3, STDLIB ONLY -- no numpy/scipy/pandas (plan requirement).

Method (Golden Rules of plan_view_depth_headless_ab_benchmark.md):
  1. Same seeded poses for both modes  -- guaranteed by the harness.
  2. Warm-up first                     -- guaranteed by the harness.
  3. Alternate A/B/A/B across repeats  -- guaranteed by the harness.
  4. Compare medians                   -- the unit of comparison here is the
     PER-REPEAT MEDIAN over poses (SetView and Query analyzed separately).
  5. Threshold decided BEFORE results  -- max(0.05 ms, 5% of the view-depth-OFF
     median), a module-level constant; it never adapts to the data beyond the
     pre-declared 5% relative rule.

Statistics per (scene size, metric):
  * Mann-Whitney U on the two samples of per-repeat medians (manual
    implementation: average ranks with tie correction, normal approximation
    with continuity correction, two-sided p via erfc).
  * Bootstrap 95% CI on delta = median(on) - median(off), 10,000 resamples,
    percentile method (linear-interpolated 2.5/97.5 percentiles).
  * Verdict: "real loss" if CI low > +threshold, "real gain" if CI high <
    -threshold, otherwise "indistinguishable at the threshold". Whether the CI
    excludes 0 at all is reported separately as statistical significance.
  * A4 is answered by SetView+Query only; the SetView and Query rows are
    descriptive, so they are not extra tests of the question.
  * Rows marked after_toggle=1 (the first timed call after a mode toggle) stay
    out of the per-repeat medians and are reported separately. A CSV without
    that column predates it, and all its rows count.

Usage:
    python tools/bench/view_depth_ab_analyze.py <run.csv> [--out PATH]
                                                [--resamples N] [--seed N]
"""

import argparse
import csv
import io
import math
import random
import sys
from pathlib import Path

# --- pre-declared practical threshold (golden rule 5) ------------------------
THRESHOLD_ABS_MS = 0.05   # ms, whichever is larger of this...
THRESHOLD_REL = 0.05      # ...and 5% of the view-depth-OFF median
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED = 20261007

REQUIRED_COLUMNS = {
    "repeat", "pose", "instances", "view_depth", "setview_ms", "query_ms",
    "visible_count",
}
METRICS = ("setview_ms", "query_ms", "total_ms")
METRIC_LABELS = {
    "setview_ms": "SetView",
    "query_ms": "Query",
    "total_ms": "SetView+Query",
}


# --- small statistics toolkit (manual, stdlib only) --------------------------

def median(values):
    """Median of a non-empty list (odd/even handled; no numpy)."""
    if not values:
        raise ValueError("median of empty sample")
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return float(ordered[mid])
    return (float(ordered[mid - 1]) + float(ordered[mid])) / 2.0


def percentile_of_sorted(ordered, q):
    """Linear-interpolated percentile (q in [0, 1]) of an already sorted list."""
    if not ordered:
        raise ValueError("percentile of empty sample")
    if len(ordered) == 1:
        return float(ordered[0])
    pos = (len(ordered) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(ordered[int(pos)])
    return float(ordered[lo]) * (hi - pos) + float(ordered[hi]) * (pos - lo)


def mann_whitney_u(x, y):
    """Two-sided Mann-Whitney U with average ranks, tie correction, and a
    continuity-corrected normal approximation. Returns (u_x, u_y, z, p)."""
    n1, n2 = len(x), len(y)
    if n1 == 0 or n2 == 0:
        raise ValueError("Mann-Whitney needs two non-empty samples")
    tagged = [(v, 0) for v in x] + [(v, 1) for v in y]
    tagged.sort(key=lambda t: t[0])

    ranks = [0.0] * len(tagged)
    tie_sizes = []
    i = 0
    while i < len(tagged):
        j = i
        while j + 1 < len(tagged) and tagged[j + 1][0] == tagged[i][0]:
            j += 1
        avg_rank = ((i + 1) + (j + 1)) / 2.0  # 1-based average of tied ranks
        for k in range(i, j + 1):
            ranks[k] = avg_rank
        t = j - i + 1
        if t > 1:
            tie_sizes.append(t)
        i = j + 1

    r1 = sum(ranks[k] for k in range(len(tagged)) if tagged[k][1] == 0)
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u2 = n1 * n2 - u1
    mu = n1 * n2 / 2.0

    n = n1 + n2
    tie_term = sum(t ** 3 - t for t in tie_sizes)
    sigma_sq = (n1 * n2 / 12.0) * ((n + 1) - tie_term / (n * (n - 1)))
    if sigma_sq <= 0.0:
        return u1, u2, 0.0, 1.0
    dev = u1 - mu
    if dev > 0:
        dev -= 0.5
    elif dev < 0:
        dev += 0.5
    z = dev / math.sqrt(sigma_sq)
    p = math.erfc(abs(z) / math.sqrt(2.0))  # two-sided normal tail
    return u1, u2, z, min(p, 1.0)


def bootstrap_ci(off_sample, on_sample, resamples, seed):
    """Percentile bootstrap 95% CI on median(on) - median(off)."""
    n1, n2 = len(off_sample), len(on_sample)
    if n1 == 0 or n2 == 0:
        raise ValueError("bootstrap needs two non-empty samples")
    rng = random.Random(seed)
    deltas = []
    for _ in range(resamples):
        resampled_off = [off_sample[rng.randrange(n1)] for _ in range(n1)]
        resampled_on = [on_sample[rng.randrange(n2)] for _ in range(n2)]
        deltas.append(median(resampled_on) - median(resampled_off))
    deltas.sort()
    return (percentile_of_sorted(deltas, 0.025),
            percentile_of_sorted(deltas, 0.975))


def stable_seed(base, tag):
    """Deterministic per-analysis seed derived from a text tag (hash() is
    salted per process, so sum code points instead)."""
    return base + sum(ord(c) for c in tag)


# --- CSV loading -------------------------------------------------------------

def load_csv(path):
    """Returns (meta, rows). '#' lines are '# key=value' comments; everything
    else must parse as a data row with the required columns."""
    meta = {}
    data_lines = []
    with open(path, "r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                body = line[1:].strip()
                if "=" in body:
                    key, value = body.split("=", 1)
                    meta[key.strip()] = value.strip()
                continue
            data_lines.append(raw.rstrip("\n"))
    if not data_lines:
        raise SystemExit(f"error: {path} has no data rows")
    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    fieldnames = set(reader.fieldnames or [])
    missing = REQUIRED_COLUMNS - fieldnames
    if missing:
        raise SystemExit(f"error: {path} is missing columns: {sorted(missing)}")
    rows = []
    for row in reader:
        rows.append({
            "repeat": int(row["repeat"]),
            "pose": int(row["pose"]),
            "instances": int(row["instances"]),
            "view_depth": row["view_depth"].strip(),
            "setview_ms": float(row["setview_ms"]),
            "query_ms": float(row["query_ms"]),
            "visible_count": int(row["visible_count"]),
            "after_toggle": int(row.get("after_toggle") or 0),
        })
    for row in rows:
        if row["view_depth"] not in ("on", "off"):
            raise SystemExit(f"error: bad view_depth value {row['view_depth']!r}")
        row["total_ms"] = row["setview_ms"] + row["query_ms"]
    return meta, rows


# --- analysis ----------------------------------------------------------------

def per_repeat_medians(rows, instances):
    """Groups rows of one scene size into per-repeat medians per mode.

    Returns (off_samples, on_samples, repeat_table) where each sample is a
    dict metric -> list of per-repeat medians, and repeat_table lists every
    repeat with its mode and medians.
    """
    buckets = {}
    for row in rows:
        if row["instances"] != instances or row["after_toggle"]:
            continue
        bucket = buckets.setdefault(row["repeat"], {
            "mode": row["view_depth"], "values": {m: [] for m in METRICS},
        })
        if bucket["mode"] != row["view_depth"]:
            raise SystemExit(f"error: repeat {row['repeat']} mixes modes")
        for metric in METRICS:
            bucket["values"][metric].append(row[metric])

    if not buckets:
        raise SystemExit(f"error: no rows for instances={instances}")

    samples = {"off": {m: [] for m in METRICS}, "on": {m: [] for m in METRICS}}
    table = []
    for repeat in sorted(buckets):
        bucket = buckets[repeat]
        med = {m: median(bucket["values"][m]) for m in METRICS}
        target = samples[bucket["mode"]]
        for metric in METRICS:
            target[metric].append(med[metric])
        table.append((repeat, bucket["mode"], med))

    for mode in ("off", "on"):
        if not samples[mode]["setview_ms"]:
            raise SystemExit(
                f"error: instances={instances} has no '{mode}' repeats "
                "(need alternating repeats >= 2)")
    return samples, table


def after_toggle_medians(rows, instances):
    """Median over repeats of the first timed call after each toggle, per mode.
    Returns mode -> (call count, metric -> median); empty when no row is marked."""
    values = {}
    for row in rows:
        if row["instances"] == instances and row["after_toggle"]:
            target = values.setdefault(row["view_depth"], {m: [] for m in METRICS})
            for metric in METRICS:
                target[metric].append(row[metric])
    return {mode: (len(found[METRICS[0]]), {m: median(found[m]) for m in METRICS})
            for mode, found in values.items()}


def visible_consistency(rows, instances):
    """Cross-check: the visible count must be identical for a given pose
    regardless of mode/repeat (view-depth changes order, never membership).
    Returns (pose_count, mismatch_count)."""
    seen = {}
    mismatch = 0
    for row in rows:
        if row["instances"] != instances:
            continue
        previous = seen.setdefault(row["pose"], row["visible_count"])
        if previous != row["visible_count"]:
            mismatch += 1
    return len(seen), mismatch


def analyze_metric(off_sample, on_sample, resamples, seed):
    """One scene size + one metric -> full statistics dict."""
    med_off = median(off_sample)
    med_on = median(on_sample)
    delta = med_on - med_off
    threshold = max(THRESHOLD_ABS_MS, THRESHOLD_REL * med_off)
    u_off, u_on, z, p = mann_whitney_u(off_sample, on_sample)
    ci_low, ci_high = bootstrap_ci(off_sample, on_sample, resamples, seed)

    if ci_low > threshold:
        verdict = "real loss"
    elif ci_high < -threshold:
        verdict = "real gain"
    else:
        verdict = "indistinguishable at the threshold"
    significant = (ci_low > 0.0) or (ci_high < 0.0)

    return {
        "n_off": len(off_sample), "n_on": len(on_sample),
        "median_off": med_off, "median_on": med_on,
        "delta": delta, "threshold": threshold,
        "u_off": u_off, "u_on": u_on, "z": z, "p": p,
        "ci_low": ci_low, "ci_high": ci_high,
        "significant": significant, "verdict": verdict,
    }


def fmt_ms(value):
    return f"{value:.4f}"


def build_report(meta, rows, resamples, seed, csv_path):
    instances_list = sorted({row["instances"] for row in rows})
    lines = []
    out = lines.append

    out("# View-Depth Headless A/B Benchmark (`nosp_view_depth_ab`)")
    out("")
    out(f"> Generated by `tools/bench/view_depth_ab_analyze.py` from `{csv_path}`.")
    out("> Question (todo A4): with set-exact oracle parity in both modes, is")
    out("> view-depth mode a net cost? Threshold decided BEFORE results:")
    out(f"> **max({THRESHOLD_ABS_MS} ms, {THRESHOLD_REL:.0%} of the view-depth-OFF median)**,")
    out("> whichever is larger (plan golden rule 5).")
    out("")

    out("## Run configuration & machine")
    out("")
    out("| Field | Value |")
    out("|---|---|")
    for key in ("generated", "config.instances", "config.poses", "config.repeats",
                "config.warmup_passes_per_mode", "config.seed",
                "config.scene_distribution", "config.alternation",
                "machine.os", "machine.cpu", "machine.cpu_logical",
                "machine.compiler", "thread.affinity", "thread.processor_number",
                "thread.core_type", "config.toggle_isolation", "power.plan",
                "check.parity", "check.determinism"):
        out(f"| `{key}` | {meta.get(key, 'n/a')} |")
    out("")

    verdicts = {}
    for instances in instances_list:
        samples, table = per_repeat_medians(rows, instances)
        pose_count, visible_mismatch = visible_consistency(rows, instances)

        out(f"## Scene: {instances} instances")
        out("")
        out(f"Poses per repeat: {meta.get('config.poses', 'n/a')}; "
            f"repeats per mode: {len(samples['off'][METRICS[0]])} off / {len(samples['on'][METRICS[0]])} on "
            f"(alternating). Visible-count consistency across modes/repeats: "
            + (f"OK ({pose_count} poses, 0 mismatches)"
               if visible_mismatch == 0 else
               f"**MISMATCH ({visible_mismatch} rows differ)**") + ".")
        out("")

        stats = {}
        out("### Statistics (per-repeat medians, ms)")
        out("")
        out("| Metric | median OFF | median ON | delta (on-off) | bootstrap 95% CI | "
            "threshold | MWU U(off) | p (2-sided) | verdict |")
        out("|---|---|---|---|---|---|---|---|---|")
        for metric in METRICS:
            tag = f"{instances}:{metric}"
            result = analyze_metric(samples["off"][metric], samples["on"][metric],
                                    resamples, stable_seed(seed, tag))
            stats[metric] = result
            ci = f"[{fmt_ms(result['ci_low'])}, {fmt_ms(result['ci_high'])}]"
            out(f"| {METRIC_LABELS[metric]} | {fmt_ms(result['median_off'])} | "
                f"{fmt_ms(result['median_on'])} | {fmt_ms(result['delta'])} | "
                f"{ci} | {fmt_ms(result['threshold'])} | "
                f"{result['u_off']:.1f} | {result['p']:.4g} | "
                f"**{result['verdict']}** |")
        out("")
        out("CI excludes 0: "
            + ", ".join(
                f"{METRIC_LABELS[m]}: "
                + ("yes" if stats[m]["significant"] else "no")
                for m in METRICS) + ".")
        out("")
        out("Only the SetView+Query row answers A4; the SetView and Query rows are descriptive.")
        out("")

        out("### First timed call after each toggle (excluded above, descriptive)")
        out("")
        toggled = after_toggle_medians(rows, instances)
        if toggled:
            out("| mode | calls | SetView ms | Query ms | total ms |")
            out("|---|---|---|---|---|")
            for mode in sorted(toggled):
                count, med = toggled[mode]
                out(f"| {mode} | {count} | {fmt_ms(med['setview_ms'])} | "
                    f"{fmt_ms(med['query_ms'])} | {fmt_ms(med['total_ms'])} |")
        else:
            out("This CSV has no after_toggle rows: every call is in the statistics above.")
        out("")

        out("### Per-repeat medians (raw evidence)")
        out("")
        out("| repeat | mode | SetView ms | Query ms | total ms |")
        out("|---|---|---|---|---|")
        for repeat, mode, med in table:
            out(f"| {repeat} | {mode} | {fmt_ms(med['setview_ms'])} | "
                f"{fmt_ms(med['query_ms'])} | {fmt_ms(med['total_ms'])} |")
        out("")

        total = stats["total_ms"]
        verdicts[instances] = total
        out(f"### Verdict @ {instances}: **{total['verdict']}**")
        out("")
        out(f"- Total (SetView+Query): delta = {fmt_ms(total['delta'])} ms, "
            f"95% CI [{fmt_ms(total['ci_low'])}, {fmt_ms(total['ci_high'])}], "
            f"threshold {fmt_ms(total['threshold'])} ms, "
            f"MWU p = {total['p']:.4g} "
            f"({'significant' if total['significant'] else 'not significant'} vs 0).")
        sv = stats["setview_ms"]
        qy = stats["query_ms"]
        out(f"- Split: SetView delta {fmt_ms(sv['delta'])} ms "
            f"(CI [{fmt_ms(sv['ci_low'])}, {fmt_ms(sv['ci_high'])}], {sv['verdict']}); "
            f"Query delta {fmt_ms(qy['delta'])} ms "
            f"(CI [{fmt_ms(qy['ci_low'])}, {fmt_ms(qy['ci_high'])}], {qy['verdict']}).")
        out("")

    out("## Acceptance summary (A4)")
    out("")
    for instances in instances_list:
        total = verdicts[instances]
        out(f"- **{instances} instances: {total['verdict']}** "
            f"(delta {fmt_ms(total['delta'])} ms, CI "
            f"[{fmt_ms(total['ci_low'])}, {fmt_ms(total['ci_high'])}], "
            f"threshold {fmt_ms(total['threshold'])} ms, p={total['p']:.4g}).")
    out("")
    parity = meta.get("check.parity", "n/a")
    determinism = meta.get("check.determinism", "n/a")
    out(f"HTP checks: parity = {parity}; determinism = {determinism}.")
    out("")
    return "\n".join(lines) + "\n", verdicts


def main(argv=None):
    default_out = Path(__file__).resolve().parents[2] / ".ignore" / "benchmark_results" / \
        "view_depth_ab.md"
    parser = argparse.ArgumentParser(
        description="Analyze nosp_view_depth_ab CSV output (stdlib only).")
    parser.add_argument("csv", help="CSV written by nosp_view_depth_ab")
    parser.add_argument("--out", default=str(default_out),
                        help=f"Markdown output (default: {default_out})")
    parser.add_argument("--resamples", type=int, default=BOOTSTRAP_RESAMPLES,
                        help=f"bootstrap resamples (default {BOOTSTRAP_RESAMPLES})")
    parser.add_argument("--seed", type=int, default=BOOTSTRAP_SEED,
                        help=f"bootstrap RNG seed (default {BOOTSTRAP_SEED})")
    args = parser.parse_args(argv)

    meta, rows = load_csv(args.csv)
    report, verdicts = build_report(meta, rows, args.resamples, args.seed, args.csv)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")

    print(f"wrote {out_path}")
    for instances in sorted(verdicts):
        total = verdicts[instances]
        print(f"  {instances:>7} instances: {total['verdict']} "
              f"(delta {total['delta']:+.4f} ms, CI [{total['ci_low']:+.4f}, "
              f"{total['ci_high']:+.4f}], threshold {total['threshold']:.4f} ms)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
