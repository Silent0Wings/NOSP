"""Load the data of the two idea reports from the recorded results.

Reads doc/ideas/catalog.json, doc/ideas/integrity_snapshot.json, every
playground/_output/<id>/full/verdict.json and the seed tables of ideas 56 and
62. The result is one document (see load_ideas) that every report script
reads. Absent values are None; no value is invented.
"""

from __future__ import annotations

import json
import math
import operator
import re
from collections import Counter
from pathlib import Path

WINNERS = ("09", "14", "47", "56", "59", "61", "62")
LOST_CONFIRMATION = ("23", "24", "43")
NO_RESULT = ("35",)
SEEDS = (1337, 7, 42)

PARTNERS = {
    "09": ("59", "confirmed_by"),
    "47": ("61", "confirmed_by"),
    "56": ("62", "confirmed_by"),
    "59": ("09", "confirms"),
    "61": ("47", "confirms"),
    "62": ("56", "confirms"),
    "23": ("63", "lost_to"),
    "24": ("64", "lost_to"),
    "43": ("60", "lost_to"),
}

# Winners whose metric names differ from their criteria: (key prefix, criterion).
# A key matches when it is the prefix, optionally followed by digits (the seed).
ALIASES = {
    "56": (
        ("classifier_vs_sah_cap_holdout_seed", "ratio_vs_sah"),
        ("classifier_vs_sah_ci_upper_cap_holdout_seed", "ratio_vs_sah_ci_upper"),
        ("classifier_vs_constant_ci_upper_cap_holdout_seed", "ratio_vs_constant_ci_upper"),
    ),
    "62": (
        ("rejitter_vs_sah_seed", "ratio_vs_sah"),
        ("rejitter_vs_sah_ci_upper_seed", "ratio_vs_sah_ci_upper"),
        ("rejitter_vs_constant_ci_upper_seed", "ratio_vs_constant_ci_upper"),
    ),
    "37": (
        ("pooled_ray_reduction_e1_vs_c1", "pooled_ray_reduction_vs_c1"),
        ("pooled_ray_reduction_e1_vs_e0", "pooled_ray_reduction"),
    ),
}

# Winners whose seed rows come from a gate summary table: (path, heading or None).
GATE_TABLES = {
    "56": (
        "playground/_output/56_classifier_vs_sah/full/07_summary/gate_summary.md",
        "## Gated: cap_holdout",
    ),
    "62": (
        "playground/_output/62_classifier_rejittered_rays/full/04_summary/gate_summary.md",
        None,
    ),
}

# Winners whose seed rows come from key_metrics: (label, key template with {seed}).
RATIO_SEED_SPECS = {
    "09": (("model / heuristic", "ratio_vs_heuristic_seed{seed}"),),
    "59": (("model / heuristic", "ratio_vs_heuristic_seed{seed}"),),
    "47": (
        ("H1 / H0", "ratio_vs_node_wise_seed{seed}"),
        ("H1 / heuristic", "ratio_vs_heuristic_seed{seed}"),
        ("H1 / SAH", "h1_vs_sah_seed{seed}"),
    ),
    "61": (
        ("H1 / H0", "ratio_vs_node_wise_seed{seed}"),
        ("H1 / heuristic", "ratio_vs_heuristic_seed{seed}"),
        ("H1 / SAH", "h1_vs_sah_seed{seed}"),
    ),
}
PLAIN_SEED_SPECS = {
    "14": (
        ("view-dependence index", "view_dependence_index"),
        ("oracle gain %", "oracle_gain_pct"),
    ),
}

BASELINE_KEYWORDS = (
    ("sah", ("sah",)),
    ("oracle", ("oracle",)),
    ("heuristic", ("heuristic", "longest-axis", "longest axis")),
    ("best_single", ("global best", "globally best", "global-top", "best single", "single structure")),
    ("constant", ("constant", "majority")),
    ("prior_idea", ("idea ", "model ", "phase ")),
)

OPS = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "==": operator.eq,
}

NUM = r"[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?"
SEED_LINE = re.compile(
    r"^\|\s*(\d+)\s*\|\s*(" + NUM + r")\s*\[\s*(" + NUM + r")\s*,\s*(" + NUM + r")\s*\]"
)


def read_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as handle:
        return handle.read()


def is_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def as_int(value: object) -> int | None:
    return None if value is None else int(value)


def margin_of(value: float, op: str, threshold: float) -> float:
    if op in ("<", "<="):
        return float(threshold - value)
    if op in (">", ">="):
        return float(value - threshold)
    if op == "==":
        return float(-abs(value - threshold))
    raise ValueError("unknown op: " + op)


def passes(value: float, op: str, threshold: float) -> bool:
    return bool(OPS[op](value, threshold))


def baseline_classes(text: str | None) -> list[str]:
    if not text or not text.strip():
        return ["none"]
    low = text.lower()
    found = [name for name, keywords in BASELINE_KEYWORDS if any(k in low for k in keywords)]
    return found or ["other"]


def idea_ids(repo: Path) -> list[str]:
    root = repo / "playground"
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and p.name[:2].isdigit())


def verdict_path(repo: Path, idea_id: str) -> Path:
    return repo / "playground" / "_output" / idea_id / "full" / "verdict.json"


def verdict_source(idea_id: str) -> str:
    return "playground/_output/" + idea_id + "/full/verdict.json"


def gate_criteria(spec: object) -> list[dict]:
    if not isinstance(spec, dict):
        return []
    groups = [spec] if "criteria" in spec else [v for v in spec.values() if isinstance(v, dict)]
    out = []
    for group in groups:
        for crit in group.get("criteria") or []:
            out.append({"metric": crit.get("metric"), "op": crit.get("op"), "threshold": crit.get("threshold")})
    return out


def baseline_of(spec: object) -> str | None:
    if not isinstance(spec, dict):
        return None
    if "criteria" in spec:
        return spec.get("baseline")
    texts = [sub.get("baseline") for sub in spec.values() if isinstance(sub, dict) and sub.get("baseline")]
    return "; ".join(texts) if texts else None


def criterion_for_key(key: str, criteria: list[dict], aliases: tuple) -> str | None:
    for prefix, metric in aliases:
        rest = key[len(prefix):]
        if key.startswith(prefix) and (rest == "" or rest.isdigit()):
            return metric
    best = None
    for crit in criteria:
        metric = crit["metric"]
        if not isinstance(metric, str):
            continue
        if (key == metric or key.startswith(metric + "_")) and (best is None or len(metric) > len(best)):
            best = metric
    return best


def find_criterion(criteria: list[dict], metric: str | None) -> dict | None:
    return next((c for c in criteria if c["metric"] == metric), None)


def build_rows(key_metrics: dict, criteria: list[dict], aliases: tuple) -> list[dict]:
    rows = []
    for key, value in key_metrics.items():
        if not is_number(value):
            continue
        crit = find_criterion(criteria, criterion_for_key(key, criteria, aliases))
        if crit is None or crit["op"] not in OPS or not is_number(crit["threshold"]):
            continue
        val, op, thr = float(value), crit["op"], crit["threshold"]
        rows.append({
            "criterion": crit["metric"],
            "key": key,
            "value": val,
            "op": op,
            "threshold": thr,
            "margin": margin_of(val, op, thr),
            "passes": passes(val, op, thr),
        })
    return rows


def seed_row(label: str, seed: int | None, value: object, ci_low: float | None,
             ci_high: float | None, source: str) -> dict:
    return {
        "label": label,
        "seed": seed,
        "value": float(value) if is_number(value) else None,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "source": source,
    }


def table_seed_rows(text: str, heading: str | None, source: str) -> list[dict]:
    lines = text.splitlines()
    start = 0
    if heading:
        starts = [i for i, line in enumerate(lines) if line.startswith(heading)]
        if not starts:
            return []
        start = starts[0]
    rows = []
    for line in lines[start:]:
        match = SEED_LINE.match(line)
        if match is None:
            if rows:
                break
            continue
        seed, value, low, high = match.groups()
        rows.append(seed_row("classifier / SAH", int(seed), float(value), float(low), float(high), source))
    return rows


def winner_seed_rows(num: str, key_metrics: dict, idea_id: str, repo: Path) -> list[dict]:
    if num in GATE_TABLES:
        rel, heading = GATE_TABLES[num]
        text = read_text(repo / rel)
        return table_seed_rows(text, heading, rel) if text else []
    source = verdict_source(idea_id)
    rows = []
    for label, template in RATIO_SEED_SPECS.get(num, ()):
        for seed in SEEDS:
            value = key_metrics.get(template.format(seed=seed))
            rows.append(seed_row(label, seed, value, None, None, source))
    for label, key in PLAIN_SEED_SPECS.get(num, ()):
        rows.append(seed_row(label, None, key_metrics.get(key), None, None, source))
    return rows


def failed_kind(num: str, group: str) -> str | None:
    if group == "winning":
        return None
    if num in LOST_CONFIRMATION:
        return "lost_confirmation"
    if num in NO_RESULT:
        return "no_result"
    return "fail"


def integrity_word(summary: str | None) -> str:
    words = summary.split(":", 1)[0].split() if summary else []
    return words[0] if words else "not checked"


def first_sentence(text: str | None) -> str | None:
    if not text or not text.strip():
        return None
    match = re.match(r"(.+?[.!?])(?:\s|$)", text.strip(), re.S)
    return match.group(1) if match else text.strip()


def plural(unit: str | None, count: int | None) -> str:
    if not unit or count == 1:
        return unit or ""
    if " x " in unit:
        return unit + " combinations"
    if unit.endswith("s"):
        return unit
    if unit.endswith(("sh", "ch", "x")):
        return unit + "es"
    return unit + "s"


def unit_phrase(unit: str | None, count: int | None) -> str:
    word = plural(unit, count)
    return " " + word if word else ""


def need_text(idea: dict) -> str:
    if idea["quantifier"] == "every":
        return "every " + (idea["unit"] or "item")
    if idea["at_least"] is not None:
        return "at least %s%s" % (idea["at_least"], unit_phrase(idea["unit"], idea["at_least"]))
    return "all its conditions"


def fail_why(idea: dict) -> str:
    progress = "It did not meet its gate."
    if idea["passed"] is not None and idea["total"] is not None:
        progress = "It met the gate on %s of %s%s." % (
            idea["passed"], idea["total"], unit_phrase(idea["unit"], idea["total"]))
    return "It tested: %s %s The gate needed %s." % (idea["one_line"] or "", progress, need_text(idea))


def lost_why(idea: dict, partner_num: str | None) -> str:
    return "It passed its own run (%s of %s), then failed its confirmation %s: %s of %s." % (
        idea["passed"], idea["total"], partner_num, idea["partner_passed"], idea["partner_total"])


def no_result_why(idea: dict) -> str:
    sentence = first_sentence(idea["detail"])
    return "It has no result: " + sentence if sentence else "It has no result."


def winning_why(idea: dict, partner_num: str | None) -> str:
    text = "It met its gate."
    if idea["passed"] is not None and idea["total"] is not None:
        text = "It met the gate on %s of %s%s." % (
            idea["passed"], idea["total"], unit_phrase(idea["unit"], idea["total"]))
    if partner_num and idea["partner_role"] == "confirmed_by":
        text += " Confirmed by idea %s." % partner_num
    elif partner_num and idea["partner_role"] == "confirms":
        text += " It confirms idea %s." % partner_num
    return text


def build_why(idea: dict, partner_num: str | None) -> str:
    if idea["group"] == "winning":
        return winning_why(idea, partner_num)
    if idea["failed_kind"] == "lost_confirmation":
        return lost_why(idea, partner_num)
    if idea["failed_kind"] == "no_result":
        return no_result_why(idea)
    return fail_why(idea)


def find_partner(ids: list[str], num: str | None) -> str | None:
    return next((i for i in ids if num and i[:2] == num), None)


def build_idea(repo: Path, idea_id: str, ids: list[str], ctx: dict) -> dict:
    num = idea_id[:2]
    entry = ctx["catalog"].get(idea_id) or {}
    verdict = read_json(verdict_path(repo, idea_id)) or {}
    spec = (verdict.get("provenance") or {}).get("gate_spec")
    named = isinstance(spec, dict) and "criteria" in spec
    group = "winning" if num in WINNERS else "failed"
    summary = ctx["snapshot"].get(idea_id)
    key_metrics = verdict.get("key_metrics") or {}
    criteria = gate_criteria(spec)
    baseline_text = baseline_of(spec)
    rows = build_rows(key_metrics, criteria, ALIASES.get(num, ()))
    margins = [r["margin"] for r in rows]
    covered = {r["criterion"] for r in rows}
    partner_num, role = PARTNERS.get(num, (None, None))
    partner = find_partner(ids, partner_num)
    pverdict = (read_json(verdict_path(repo, partner)) if partner else None) or {}
    idea = {
        "id": idea_id,
        "num": num,
        "name": idea_id[3:].replace("_", " "),
        "family": entry.get("family"),
        "family_title": ctx["family_titles"].get(entry.get("family")),
        "one_line": entry.get("one_line"),
        "abstract": entry.get("abstract"),
        "group": group,
        "failed_kind": failed_kind(num, group),
        "verdict": verdict.get("verdict"),
        "passed": as_int(verdict.get("passed")),
        "total": as_int(verdict.get("total")),
        "finished_utc": verdict.get("finished_utc"),
        "integrity": integrity_word(summary),
        "integrity_summary": summary,
        "gate_text": verdict.get("gate"),
        "quantifier": spec.get("quantifier") if named else None,
        "unit": spec.get("unit") if named else None,
        "at_least": spec.get("at_least") if named else None,
        "baseline_text": baseline_text,
        "baseline_classes": baseline_classes(baseline_text),
        "criteria": criteria,
        "detail": verdict.get("detail"),
        "key_metrics": key_metrics,
        "rows": rows,
        "comparable": bool(rows),
        "partial": bool(rows) and any(c["metric"] not in covered for c in criteria),
        "worst_margin": min(margins) if margins else None,
        "diagram": "diagrams/%s.png" % idea_id,
        "mechanism": "diagrams/mechanism_%s.png" % idea_id if group == "winning" else None,
        "partner": partner,
        "partner_role": role if partner else None,
        "partner_verdict": pverdict.get("verdict"),
        "partner_passed": as_int(pverdict.get("passed")),
        "partner_total": as_int(pverdict.get("total")),
        "why": "",
        "seed_rows": winner_seed_rows(num, key_metrics, idea_id, repo) if group == "winning" else [],
    }
    idea["why"] = build_why(idea, partner_num)
    return idea


def counts_of(ideas: list[dict]) -> dict:
    winning = sum(1 for i in ideas if i["group"] == "winning")
    kinds = Counter(i["failed_kind"] for i in ideas)
    return {
        "total": len(ideas),
        "winning": winning,
        "failed": len(ideas) - winning,
        "fail": kinds["fail"],
        "lost_confirmation": kinds["lost_confirmation"],
        "no_result": kinds["no_result"],
    }


def load_ideas(repo: Path) -> dict:
    base = repo / "doc" / "ideas"
    catalog = read_json(base / "catalog.json") or {}
    snapshot = (read_json(base / "integrity_snapshot.json") or {}).get("ideas") or {}
    families = catalog.get("families") or []
    ctx = {
        "catalog": {c["id"]: c for c in catalog.get("ideas") or []},
        "family_titles": {f["id"]: f.get("title") for f in families},
        "snapshot": snapshot,
    }
    ids = idea_ids(repo)
    ideas = [build_idea(repo, idea_id, ids, ctx) for idea_id in ids]
    return {
        "families": [
            {"id": f["id"], "title": f.get("title"), "intro": f.get("intro")} for f in families
        ],
        "counts": counts_of(ideas),
        "ideas": ideas,
    }


def write_data(doc: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=1, sort_keys=False, ensure_ascii=False)
        handle.write("\n")
