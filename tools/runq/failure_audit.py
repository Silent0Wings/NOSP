"""Automatic first-pass audit of one finished idea run (owner request 2026-11-17, item 76).

Reads only the run's own records (verdict.json, state.json) and writes `failure_audit.md` and `failure_audit.json` next
to them. It answers, from numbers already recorded: where the run's time went (stage seconds by category), which
recorded signals look wrong (a path never or always used, a zero threshold, seeds that change nothing, a win that
disappears once the decision cost is counted, little headroom, a degenerate network), and a FIRST GUESS of the failure
cause. The cause and the drop / reiterate decision belong to the read-only agent audit that follows (lanes.py pauses
for it when `needs_agent_audit` is true); this script never decides them.

If the run folder holds a breakdown.json (tools/runq/breakdown.py), its table is printed first and gives the first
guess; without it the report says so in one line.

Usage: python failure_audit.py <idea> [--mode full] [--repo PATH] [--print] [--out DIR]
Exit 0 always when the run's records are readable (the flags are data, not errors); 2 when they are not.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import breakdown as BD  # tools/runq/breakdown.py: the per-run breakdown.json (same folder as this file)

REPO = Path(__file__).resolve().parents[2]

# The cause vocabulary of the audit (the agent audit picks from these; "other" with a sentence when none fits).
CAUSES = ("inference", "search", "traversal", "complexity", "training_data", "gate_baseline", "harness_bug",
          "no_headroom", "external", "other")

# Stage name -> time category (first matching pattern wins). Unknown names go to "other".
STAGE_CATEGORIES: Tuple[Tuple[str, str], ...] = (
    (r"train|fit|calibrat", "training"),
    (r"label|data|pose|input|source|scene|mesh|target|pins?$", "data / inputs"),
    (r"draw|timing|time|measure|walk|trace|render", "timed work (draw / traversal / decision)"),
    (r"select|build|tool|tree|struct|bake|table|density|cluster|kmeans|index", "build / structure / search"),
    (r"infer|probs|mask|predict", "inference (untimed)"),
    (r"score|gate|verdict|summary|report|headroom|precheck|record", "scoring / report"),
)

SEED_TAG = re.compile(r"(_seed\d+|_s\d+)(?=_|$|\W)")

# "no headroom": a recorded best-possible gain under this many % (PLAYGROUND_RULES.md section 14: under about 2 %,
# the idea is not queued). One named constant; the flag and its text both read it.
NO_HEADROOM_PCT = 2.0


def stage_category(name: str) -> str:
    low = name.lower()
    for pattern, cat in STAGE_CATEGORIES:
        if re.search(pattern, low):
            return cat
    return "other"


def _num(v: Any) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def time_split(state: Dict[str, Any]) -> Tuple[List[Tuple[str, float, str]], Dict[str, float], float]:
    stages = state.get("stages", {}) or {}
    rows = []
    for name, st in stages.items():
        s = _num((st or {}).get("seconds")) or 0.0
        rows.append((name, s, stage_category(name)))
    total = sum(r[1] for r in rows)
    by_cat: Dict[str, float] = {}
    for _, s, cat in rows:
        by_cat[cat] = by_cat.get(cat, 0.0) + s
    return rows, by_cat, total


def metric_flags(km: Dict[str, Any], detail: str) -> List[Dict[str, str]]:
    """Signals worth a human look, from the recorded key metrics. Each flag: {kind, key, text, cause}."""
    flags: List[Dict[str, str]] = []
    nums = {k: _num(v) for k, v in km.items()}
    nums = {k: v for k, v in nums.items() if v is not None}

    # 1. a decision path never or always taken
    #    (a fallback at 0 % is normal; the LEARNED path at 0 %, or any one path at 100 %, is not)
    for k, v in nums.items():
        learned = re.search(r"network|net_|model|learned|classifier|selector", k)
        if k.startswith("share_") and ((v == 0.0 and learned) or v == 1.0):
            what = "never used (0 %)" if v == 0.0 else "used for every view (100 %)"
            flags.append({"kind": "path_share", "key": k, "cause": "harness_bug",
                          "text": f"`{SEED_TAG.sub('', k)}` = {v:g}: this path was {what}; check the rule that "
                                  "routes views to it"})
    # 2. a threshold / limit / angle of exactly zero
    for k, v in nums.items():
        if re.search(r"threshold|_deg$|angle|margin|radius", k) and v == 0.0:
            flags.append({"kind": "zero_threshold", "key": k, "cause": "harness_bug",
                          "text": f"`{k}` = 0: a zero threshold usually means a degenerate input (idea 142's bug)"})
    # 3. seeds that change nothing (same metric, several seeds, identical values)
    groups: Dict[str, List[float]] = {}
    for k, v in nums.items():
        if SEED_TAG.search(k):
            groups.setdefault(SEED_TAG.sub("", k), []).append(v)
    same = sorted(g for g, vals in groups.items() if len(vals) >= 2 and max(vals) == min(vals)
                  and not g.startswith(("decision_", "share_")))
    if same:
        flags.append({"kind": "seeds_identical", "key": ", ".join(same[:4]), "cause": "harness_bug",
                      "text": f"{len(same)} metric(s) are identical across every seed (e.g. `{same[0]}`): the seed may "
                              "not reach the method (or the method has no randomness; then it is fine)"})
    # 4. a win before the decision cost that is gone after it. When even a near-free path (a baked table) loses,
    #    the decision cost is not the reason: the walk itself is slower in its TIME READING, which in the selection
    #    ideas is counted cost x idea 55's per-structure price (not a measured walk), so the count-based gate and the
    #    time reading disagree (gate / baseline question, not inference; audits of 141 / 144, 2026-11-17).
    table_loses = any(k.startswith("counted_ratio_") and re.search(r"table|baked", k) and v > 1.0
                      for k, v in nums.items())
    if table_loses:
        flags.append({"kind": "count_vs_time", "key": "counted_ratio_*table*", "cause": "gate_baseline",
                      "text": "even the near-free table path is slower than the baseline in the time reading (in the "
                              "selection ideas: counted cost x a per-structure price, not a measured walk): the walk "
                              "itself loses, so the count-based gate and the time reading disagree"})
    for k, v in nums.items():
        if k.startswith("counted_ratio_") and v > 1.0 and not table_loses:
            base = k.replace("counted_ratio_", "")
            walk = next((nums[w] for w in (f"walk_ratio_{base}",) if w in nums), None)
            flags.append({"kind": "counted_loss", "key": k, "cause": "inference",
                          "text": f"`{k}` = {v:.4f} (> 1: slower than the baseline once the decision / inference "
                                  "cost is counted" + (f"; before it {walk:.4f}" if walk is not None else "") + ")"})
    # 5. decision / inference share of the per-view budget
    for k, v in nums.items():
        if k.startswith("decision_share") and v > 0.05:
            flags.append({"kind": "decision_heavy", "key": k, "cause": "inference",
                          "text": f"`{k}` = {v:.3f}: the decision costs over 5 % of the work it saves"})
    # 6. headroom (the best possible gain) small
    for k, v in nums.items():
        if re.search(r"oracle_gain_pct|headroom_pct|ceiling_gain_pct", k) and v < NO_HEADROOM_PCT:
            flags.append({"kind": "low_headroom", "key": k, "cause": "no_headroom",
                          "text": f"`{k}` = {v:.2f} %: under the {NO_HEADROOM_PCT:g} % room rule (section 14): even a "
                                  "perfect choice gains little; check it exceeds the gate"})
    # 7. degenerate network / blocked before timing
    if re.search(r"degenerate|same removal on every view|keeps every group|does not depend on the view", detail, re.I):
        flags.append({"kind": "degenerate", "key": "detail", "cause": "training_data",
                      "text": "the network's output does not depend on the view (degenerate): training or labels"})
    if re.search(r"pinned|pins are empty|not pinned", detail, re.I):
        flags.append({"kind": "pins", "key": "detail", "cause": "harness_bug",
                      "text": "the run stopped on pins: a provenance problem, not a result"})
    return _merge(flags)


def _merge(flags: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """One flag per (kind, text without the seed): the same signal on several seeds is one finding."""
    out: Dict[Tuple[str, str], Dict[str, str]] = {}
    for f in flags:
        key = (f["kind"], SEED_TAG.sub("", f["text"]))
        if key in out:
            out[key]["count"] = str(int(out[key]["count"]) + 1)
        else:
            out[key] = {**f, "text": SEED_TAG.sub("", f["text"]), "count": "1"}
    return list(out.values())


def first_guess(verdict: str, flags: List[Dict[str, str]], by_cat: Dict[str, float], total: float) -> List[str]:
    order: List[str] = []
    for f in flags:
        if f["cause"] not in order:
            order.append(f["cause"])
    if not order and verdict == "FAIL":
        order.append("other")
    return order


def breakdown_of(run: Path) -> Tuple[str, Any]:
    """('valid', object) | ('invalid', problems) | ('missing', None) for the run's breakdown.json."""
    if not (run / BD.FILE_NAME).is_file():
        return "missing", None
    try:
        obj = BD.read_breakdown(run)
    except ValueError as e:
        return "invalid", [str(e)]
    problems = BD.validate(obj)
    return ("invalid", problems) if problems else ("valid", obj)


def audit(idea: str, mode: str = "full", repo: Path = REPO) -> Dict[str, Any]:
    run = repo / "playground" / "_output" / idea / mode
    verdict_path, state_path = run / "verdict.json", run / "state.json"
    if not verdict_path.is_file():
        raise FileNotFoundError(f"{verdict_path} is missing")
    v = json.loads(verdict_path.read_text(encoding="utf-8"))
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    km = v.get("key_metrics") or {}
    if isinstance(km, str):
        km = {}
    detail = str(v.get("detail") or "")
    verdict = str(v.get("verdict") or "UNKNOWN")
    rows, by_cat, total = time_split(state)
    flags = metric_flags(km, detail)
    guess = first_guess(verdict, flags, by_cat, total)
    needs = verdict in ("FAIL", "INCOMPLETE", "BLOCKED", "ERROR", "UNKNOWN") or bool(flags)
    res = {"idea": idea, "mode": mode, "verdict": verdict, "passed": v.get("passed"), "total": v.get("total"),
           "detail": detail, "stage_seconds": [{"stage": n, "seconds": s, "category": c} for n, s, c in rows],
           "seconds_by_category": by_cat, "seconds_total": total, "flags": flags, "cause_first_guess": guess,
           "needs_agent_audit": needs, "causes_vocabulary": list(CAUSES)}
    status, payload = breakdown_of(run)
    if status == "valid":
        res["breakdown"] = payload
        largest = max(payload["budget_us"].items(), key=lambda kv: kv[1] or 0.0)
        res["breakdown_first_guess"] = largest[0] if (largest[1] or 0.0) > 0 else None
        share = payload["oracle_gap"]["possible_gain_pct"] if payload["oracle_gap"] else None
        if share is not None and share < NO_HEADROOM_PCT:
            res["cause_first_guess"] = ["no_headroom"] + [c for c in guess if c != "no_headroom"]
    elif status == "invalid":
        res["breakdown_problems"] = payload
    return res


def render_breakdown(a: Dict[str, Any]) -> List[str]:
    """The breakdown section, printed before the stage-seconds table."""
    if "breakdown" in a:
        bd = a["breakdown"]
        out = ["## Breakdown (breakdown.json)", "", BD.render_markdown(bd), ""]
        if a.get("breakdown_first_guess"):
            out.append(f"First guess from the breakdown: largest category `{a['breakdown_first_guess']}`.")
        share = bd["oracle_gap"]["possible_gain_pct"] if bd["oracle_gap"] else None
        if share is not None and share < NO_HEADROOM_PCT:
            out.append(f"Possible gain against the baseline {share:.1f} % (under {NO_HEADROOM_PCT:g} %): no headroom.")
        return out + [""]
    if "breakdown_problems" in a:
        return ["breakdown.json present but INVALID: " + "; ".join(a["breakdown_problems"])]
    return ["no breakdown.json (required for new ideas: tools/runq/breakdown.py)"]


def render(a: Dict[str, Any]) -> str:
    out = [f"# Failure audit (automatic first pass): {a['idea']} ({a['mode']})", "",
           f"Verdict: **{a['verdict']}** ({a['passed']} / {a['total']})  ", f"Detail: {a['detail'][:600]}", ""]
    out += render_breakdown(a)
    out += ["## Where the run's time went", "", "| stage | seconds | share | category |", "|---|---:|---:|---|"]
    tot = a["seconds_total"] or 0.0
    for r in a["stage_seconds"]:
        share = f"{100 * r['seconds'] / tot:.1f} %" if tot else "-"
        out.append(f"| {r['stage']} | {r['seconds']:.1f} | {share} | {r['category']} |")
    out += ["", "| category | seconds | share |", "|---|---:|---:|"]
    for cat, s in sorted(a["seconds_by_category"].items(), key=lambda x: -x[1]):
        out.append(f"| {cat} | {s:.1f} | {100 * s / tot:.1f} % |" if tot else f"| {cat} | {s:.1f} | - |")
    out += ["", "## Flags (recorded numbers that need a look)", ""]
    out += [f"- **{f['kind']}** ({f['cause']}){' x' + f['count'] if f.get('count', '1') != '1' else ''}: {f['text']}"
            for f in a["flags"]] or ["- none"]
    out += ["", f"First guess of the cause (not a decision): {', '.join(a['cause_first_guess']) or 'none'}", "",
            f"Needs the agent audit: **{'yes' if a['needs_agent_audit'] else 'no'}**. The agent audit (read-only) "
            "decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, "
            "gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero "
            "inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY "
            "(spoiled by something outside the idea).", ""]
    return "\n".join(out)


def write_audit(idea: str, mode: str = "full", repo: Path = REPO, out_dir: Optional[Path] = None) -> Dict[str, Any]:
    """audit() plus the two files next to the run's records (or in out_dir); returns the result."""
    res = audit(idea, mode, repo)
    dest = Path(out_dir) if out_dir else repo / "playground" / "_output" / idea / mode
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "failure_audit.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    (dest / "failure_audit.md").write_text(render(res), encoding="utf-8")
    return res


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("idea")
    ap.add_argument("--mode", default="full", choices=("full", "quick"))
    ap.add_argument("--repo", type=Path, default=REPO)
    ap.add_argument("--print", action="store_true", help="print the report too")
    ap.add_argument("--out", type=Path, default=None, help="write the two files to DIR instead of the run folder")
    a = ap.parse_args(argv)
    try:
        res = write_audit(a.idea, a.mode, a.repo, a.out)
    except (OSError, ValueError) as e:
        print(f"failure_audit: {e}")
        return 2
    if a.print:
        print(render(res))
    print(f"failure_audit {a.idea}: {res['verdict']}, {len(res['flags'])} flag(s), needs_agent_audit="
          f"{str(res['needs_agent_audit']).lower()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
