"""
Idea 183 step 1: the table over the statues, from the records of scripts/statue_skip_share.py. A measurement aid: no
frame was timed; every saving is a PROJECTION from idea 179's quick-run rates.

    python scripts/report.py                  writes summary.json and summary.md beside the per-mesh records
    python scripts/report.py --sheets         also one picture sheet per mesh (whole, field, stored mask at 3 views)

Per mesh: triangles (published and as run), the share of the triangles the trained field skips on the held-out views
(median and range), the per-view-fit ceiling, the nearest-view stored mask, the wrongly hidden pixels of each
(reported only, never a criterion), the stored mask widened to the field's wrong-pixel level, break-even, projected
saving, and idea 179's answer rule (YES / NO / borderline). dragon_res1 is idea 179's own record, for comparison.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import yaml

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SPEC: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "statues.yaml").read_text(encoding="utf-8"))
OUT = REPO / "playground" / "_output" / IDEA.name / "skip_share"


def pct(v: Optional[float], nd: int = 1) -> str:
    return "n/a" if v is None else f"{100.0 * v:.{nd}f} %"


def span(t: Dict[str, float], nd: int = 1) -> str:
    return f"{pct(t['median'], nd)} ({100 * t['min']:.{nd}f} to {100 * t['max']:.{nd}f})"


def row_of(share: Dict[str, Any], eq: Optional[Dict[str, Any]], run: Optional[Dict[str, Any]],
           label: str) -> Dict[str, Any]:
    """The numbers of one mesh for the table (pure: tests/test_report.py)."""
    m, p = share["methods"], share["projection"]
    f = m.get("field_tool", m["field"])
    f_px = f.get("wrong_px", m["field"]["hidden_px"])
    mk = m.get("stored_mask_tool", m["stored_mask"])
    mk_px = mk.get("wrong_px", m["stored_mask"]["hidden_px"])
    row: Dict[str, Any] = {
        "mesh": label, "triangles": share["triangles"], "units": share["units"],
        "published_triangles": run["published_triangles"] if run else share["triangles"],
        "simplified": bool(run["simplified"]) if run else False,
        "field": f["tri_share"], "field_wrong_px": f_px,
        "ceiling": m["ceiling"]["tri_share"], "ceiling_wrong_px": m["ceiling"]["hidden_px"],
        "exact": m["exact"]["tri_share"],
        "stored_mask": mk["tri_share"], "stored_mask_wrong_px": mk_px,
        "auc": share["atlas_metrics"].get("auc_median"),
        "density_flag": None,
        "break_even": p["break_even_share"], "whole_us": p["whole_us"], "saving_us": p["saving_us"],
        "saving_share_of_whole": p["saving_us"]["median"] / p["whole_us"], "answer": p["answer"],
        "counted_by": "tool and labels" if "field_tool" in m else "labels",
        "seconds": run["seconds"] if run else None,
    }
    if eq:
        me = eq["mask_equal_held"]
        # The same widening read on the held-out views themselves: the smallest k at or below the field's wrong pixels
        # there (k was chosen on the validation views; the held-out views can land a little above the field's level).
        target = eq["field_held"]["hidden_px"]["median"]
        held_k = next((int(k) for k in sorted(eq["curve_held"], key=int)
                       if eq["curve_held"][k]["hidden_px_median"] <= target), None)
        if held_k is not None:
            c = eq["curve_held"][str(held_k)]
            row.update(k_equal_held=held_k, mask_equal_held_tri=c["tri_share_median"],
                       mask_equal_held_px=c["hidden_px_median"])
        row.update(k_equal=eq["k_equal"],
                   mask_equal=me["tri_share"] if me else None, mask_equal_wrong_px=me["hidden_px"] if me else None,
                   field_at_mask_px=eq["field_at_mask_px_held"]["tri_share"],
                   field_at_mask_px_wrong=eq["field_at_mask_px_held"]["hidden_px"])
    return row


def pattern_line(rows: Sequence[Dict[str, Any]], reference: str) -> str:
    """One plain line: on how many statues the projection says YES, against the reference."""
    statues = [r for r in rows if r["mesh"] != reference]
    yes = [r["mesh"] for r in statues if r["answer"] == "YES"]
    return (f"The projection says YES on {len(yes)} of {len(statues)} statue runs "
            f"({', '.join(yes) if yes else 'none'}); a projection, no frame was timed.")


def table_lines(rows: Sequence[Dict[str, Any]]) -> List[str]:
    lines = ["| mesh | triangles as run (published) | field skips | wrong px | ceiling | stored mask | wrong px | "
             "stored mask at the field's wrong px | field at the mask's wrong px | break-even | projected saving per frame | enough? |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        tri = f"{r['triangles']:,}" + (f" ({r['published_triangles']:,}" + (", simplified)" if r["simplified"] else ")"))
        if r.get("mask_equal") is not None:
            eq = f"{pct(r['mask_equal']['median'])} (k = {r['k_equal']}, {pct(r['mask_equal_wrong_px']['median'], 3)})"
            if r.get("k_equal_held") not in (None, r["k_equal"]):
                eq += (f"; {pct(r['mask_equal_held_tri'])} (k = {r['k_equal_held']}, "
                       f"{pct(r['mask_equal_held_px'], 3)})")
        elif "k_equal" in r:
            eq = "no k reaches it"
        else:
            eq = "not run"
        at = pct(r["field_at_mask_px"]["median"]) if "field_at_mask_px" in r else "not run"
        s = r["saving_us"]
        lines.append(f"| {r['mesh']} | {tri} | {span(r['field'])} | {pct(r['field_wrong_px']['median'], 3)} | "
                     f"{pct(r['ceiling']['median'])} | {pct(r['stored_mask']['median'])} | "
                     f"{pct(r['stored_mask_wrong_px']['median'], 3)} | {eq} | {at} | {pct(r['break_even'])} | "
                     f"{s['median']:+.0f} us ({s['min']:+.0f} to {s['max']:+.0f}; {pct(r['saving_share_of_whole'], 0)} of "
                     f"about {r['whole_us']:.0f} us) | **{r['answer']}** |")
    return lines


def load_rows() -> List[Dict[str, Any]]:
    rows = []
    for name in SPEC["meshes"]:
        d = OUT / name
        if name in SPEC.get("reference", {}) or not (d / "skip_share.json").is_file():
            continue
        share = json.loads((d / "skip_share.json").read_text(encoding="utf-8"))
        eq = json.loads((d / "equal_quality.json").read_text(encoding="utf-8")) if (d / "equal_quality.json").is_file() else None
        run = json.loads((d / "run.json").read_text(encoding="utf-8")) if (d / "run.json").is_file() else None
        row = row_of(share, eq, run, name)
        models = d / "05_train" / "models.json"
        if models.is_file():
            met = json.loads(models.read_text(encoding="utf-8"))[name][str(SPEC["seed"])]["metrics"]
            # At run time the field also keeps a half-float cos/sin row per unit (256 features x 2 x 2 bytes).
            row.update(atlas_bytes=met["atlas"]["bytes"], mask_bytes=met["mask"]["bytes"],
                       field_unit_table_bytes=share["units"] * 256 * 4)
        rows.append(row)
    for name, rel in SPEC.get("reference", {}).items():
        share = json.loads((REPO / rel).read_text(encoding="utf-8"))
        d = OUT / name     # the equal-quality stage of the reference, when this idea's script ran it on the same views
        eq = json.loads((d / "equal_quality.json").read_text(encoding="utf-8")) if (d / "equal_quality.json").is_file() else None
        rows.append(row_of(share, eq, None, name))
    return rows


def sheet(mesh: str) -> Optional[Path]:
    """One picture per mesh: rows = the 3 views, columns = whole, field, stored mask (the check stage's pictures)."""
    from PIL import Image, ImageDraw

    pics = OUT / mesh / "pictures"
    arms = ("whole", "field", "stored_mask")
    cells = [[pics / f"{mesh}_seed{SPEC['seed']}_{arm}_v{v}.png" for arm in arms] for v in range(3)]
    if not all(c.is_file() for r in cells for c in r):
        return None
    size = 384
    img = Image.new("RGB", (size * 3, size * 3 + 16), "white")
    draw = ImageDraw.Draw(img)
    for c, arm in enumerate(arms):
        draw.text((c * size + 4, 2), arm, fill="black")
    for r, row in enumerate(cells):
        # Every picture of a row is cut to the same square around the whole-mesh picture's drawn pixels, so the far
        # views are readable too.
        first = Image.open(row[0]).convert("RGB")
        box = first.getbbox() or (0, 0, first.width, first.height)
        side = min(max(box[2] - box[0], box[3] - box[1]) + 16, first.width, first.height)
        cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        x0 = min(max(cx - side // 2, 0), first.width - side)
        y0 = min(max(cy - side // 2, 0), first.height - side)
        for c, path in enumerate(row):
            pic = Image.open(path).convert("RGB").crop((x0, y0, x0 + side, y0 + side))
            img.paste(pic.resize((size, size)), (c * size, 16 + r * size))
    dest = OUT / "pictures" / f"{mesh}_whole_field_mask.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, optimize=True)
    return dest


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 183: the table over the statues (no frame timed)")
    ap.add_argument("--sheets", action="store_true")
    a = ap.parse_args(argv)
    rows = load_rows()
    ref = next(iter(SPEC.get("reference", {})), "")
    lines = ["# Idea 183 step 1: skip-share check on large statues (a measurement aid: no frame timed, never a result)", "",
             "Idea 179's check, unchanged, on each mesh: 2048 training views, 1792 anchors, 108 held-out views, seed 1337, "
             "trained on CUDA. Shares are triangles NOT drawn, median over the held-out views (lowest to highest view). "
             "Wrong pixels are reported only, never a criterion. The saving is a PROJECTION (4.3 microseconds per frame "
             "for the field against 0.29 microseconds per thousand triangles drawn, idea 179's quick-run rates).", ""]
    lines += table_lines(rows)
    lines += ["", "Stored mask at the field's wrong px: the mask widened to the k nearest stored views, k chosen on the "
              "validation views; after the semicolon, where it differs, the first k that is at or below the field's wrong "
              "pixels on the held-out views themselves. Field at the mask's wrong px: the field cut per view at the "
              "plain mask's wrong pixels (an oracle threshold per view).", ""]
    lines += ["| mesh | field model file | field's per-unit table at run time | stored mask file |", "|---|---:|---:|---:|"]
    lines += [f"| {r['mesh']} | {r['atlas_bytes'] / 1e6:.1f} MB | {r['field_unit_table_bytes'] / 1e6:.1f} MB | "
              f"{r['mask_bytes'] / 1e6:.1f} MB |" for r in rows if "atlas_bytes" in r]
    lines += ["", pattern_line(rows, ref)]
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "summary.json").write_text(json.dumps({"rows": rows}, indent=1), encoding="utf-8")
    print("\n".join(lines))
    if a.sheets:
        for name in SPEC["meshes"]:
            p = None if name in SPEC.get("reference", {}) else sheet(name)
            if p:
                print(f"sheet: {p}")
    return 0


def _ratio(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def gate_summary_lines(data: Dict[str, Any]) -> List[str]:
    """The plain-language gate summary of a timed run (pure: tests/test_flow_static.py reads its shape)."""
    lines = [f"# Idea 183 step 2: timed flow ({data['mode']} run)", "",
             f"**Verdict: {data['verdict']}.** {data['reason']}", "",
             f"Gate: {data['gate_name']}. Stored masks are timed and reported beside the field, never gated. Holes "
             "(wrongly hidden pixels) are reported only.", ""]
    gate = data.get("gate")
    if gate:
        lines += [f"Meshes passing: {gate['passed']} of {gate['total']} (needs {gate['at_least']}). Passed: "
                  f"{', '.join(gate['passed_meshes']) or 'none'}. Not passed: {', '.join(gate['failed_meshes']) or 'none'}.", ""]
    lines += ["## Per mesh: field against the whole-mesh draw", "",
              "Ratio = median over the held-out views of field frame time / whole-mesh frame time, for the worst seed "
              "(below 1 is faster); the 95 % bootstrap upper end must also be below 1. A/A twin = whole_b against whole.", "",
              "| mesh | statue | triangles | ratio (worst seed) | upper end | mesh passes | A/A error / half-width | A/A ok | widened mask k |",
              "|---|---|---:|---:|---:|---|---|---|---:|"]
    for r in data["meshes"]:
        c, aa = r["cell"], r["aa"]
        tri = f"{r['triangles']:,}" + (" (simplified)" if r["simplified"] else "")
        ok = "-" if data.get("mode") == "quick" else {True: "yes", False: "no", None: "-"}[r["pass"]]
        lines.append(f"| {r['mesh']} | {r['statue']} | {tri} | {_ratio(c['worst_median'])} | {_ratio(c['worst_hi'])} | "
                     f"{ok} | {aa['aa_abs_error']:.4f} / {aa['aa_halfwidth']:.4f} | {'yes' if aa['ok'] else 'no'} | "
                     f"{'-' if r['k_wide'] is None else r['k_wide']} |")
    lines += ["", "## Masks beside the field (timed, reported, not gated)", "",
              "Triangles not drawn (skipped) and wrongly hidden pixels, from the timed runs' stats pass, first seed. The "
              "last three columns are the widened stored mask that was actually timed. Holes are reported only.", "",
              "| mesh | field skipped | field wrong px | stored mask skipped | stored mask wrong px | widened k | "
              "widened mask skipped | widened mask wrong px |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in data["meshes"]:
        seed = next(iter(r["holes"]), None)
        h = r["holes"].get(seed, {}) if seed else {}
        g = lambda arm, key: pct(h.get(arm, {}).get(key), 3)  # noqa: E731
        k = "-" if r["k_wide"] is None else r["k_wide"]
        lines.append(f"| {r['mesh']} | {g('field', 'skipped_share')} | {g('field', 'wrong_px_share')} | "
                     f"{g('stored_mask', 'skipped_share')} | {g('stored_mask', 'wrong_px_share')} | {k} | "
                     f"{g('stored_mask_wide', 'skipped_share')} | {g('stored_mask_wide', 'wrong_px_share')} |")
    lines += ["", "The widened stored mask is an APPROXIMATION of step 1's equal-quality rule: a unit is drawn when any of "
              "the k nearest anchors of each anchor saw it (the union of each anchor's k nearest anchors), where step 1 "
              "unions the camera's own k nearest stored views; the tool has no arm for the latter.", ""]
    lines += ["## Reported arms (never gated)", "",
              "Median over the held-out views of each ratio, worst seed (the largest). Below 1 means the first arm is faster.",
              "", "| mesh | stored mask / whole | widened mask / whole | field / widened mask | field / stored mask |",
              "|---|---:|---:|---:|---:|"]
    for r in data["meshes"]:
        rep = r["reported"]["median_ratio_per_seed"]

        def worst(label: str) -> str:
            vals = rep.get(label, {})
            return _ratio(max(vals.values())) if vals else "-"

        lines.append(f"| {r['mesh']} | {worst('stored_mask/whole')} | {worst('stored_mask_wide/whole')} | "
                     f"{worst('field/stored_mask_wide')} | {worst('field/stored_mask')} |")
    lines.append("")
    lines += ["", "## Cost breakdown per mesh (idea 179's --mode profile; reported, a measurement aid)", ""]
    for r in data["meshes"]:
        if not r["cost"]:
            continue
        lines += [f"**{r['mesh']}**", "", "| stage | GPU us | GPU us minus draw |", "|---|---:|---:|"]
        lines += [f"| {c['name']} | {c.get('gpu_us', float('nan')):.1f} | {c.get('gpu_minus_draw_us', float('nan')):.1f} |"
                  for c in r["cost"]]
        lines.append("")
    lines += ["## Pictures (whole, field, stored masks; 3 views per mesh; read and confirmed before a result counts)", ""]
    for r in data["meshes"]:
        for p in r["pictures"]:
            if p:
                lines.append(f"- {p}")
    lines += ["", "## Limitation", "", data["disclaimer"], ""]
    if data.get("incomplete"):
        lines += ["## Stops and notes", ""] + [f"- {x}" for x in data["incomplete"]] + [""]
    return lines


def write_gate_summary(run_dir: Path, data: Dict[str, Any]) -> Path:
    out = Path(run_dir) / "gate_summary.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(gate_summary_lines(data)) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    raise SystemExit(main())
