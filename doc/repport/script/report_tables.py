"""Write the LaTeX table fragments of the two idea reports (lane W3).

Output goes to figures/idea_reports/<g>/tables/ for g in failed, winning.
Every number printed here goes through fmt(); every text taken from the
data goes through escape_tex() or escape_break(). check_report_numbers.py
uses the same functions, so the printed numbers and the check agree.
"""
from __future__ import annotations

import math
from pathlib import Path

GROUPS = ("failed", "winning")

NOT_COMPARABLE = "not comparable"
NOT_COMPARABLE_LINE = r"\noindent\textit{" + NOT_COMPARABLE + "}"
EMPTY = "--"
MAX_ROWS = 12
ROW_END = r" \\"
PARTIAL_NOTE = "* Only some gate conditions have a recorded number."

ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
}

OP_TEX = {
    "<": r"$<$",
    "<=": r"$\leq$",
    ">": r"$>$",
    ">=": r"$\geq$",
    "==": r"$=$",
}

BASELINE_CLASSES = [
    ("sah", "SAH"),
    ("oracle", "Per-view oracle"),
    ("heuristic", "Hand-written heuristic"),
    ("best_single", "Best single structure"),
    ("constant", "Best constant"),
    ("prior_idea", "Earlier idea or model"),
    ("other", "Other"),
    ("none", "No baseline"),
]
BASELINE_LABEL = dict(BASELINE_CLASSES)

CAVEATS = [
    "Costs are counted, not timed.",
    "Only 56 and 62 beat SAH.",
    "Idea 58 timed the trees of 56 and found no wall-clock gain.",
    "14's gain is an in-sample oracle and its gate is coverage only.",
]

CHART_OPTS = r"width=0.85\linewidth,height=0.38\textheight,keepaspectratio"
DIAGRAM_OPTS = r"width=\linewidth,height=0.40\textheight,keepaspectratio"
TABLE_OPEN = r"{\small\setlength{\tabcolsep}{3pt}"
TABLE_CLOSE = "}"


def _pcol(width: str) -> str:
    return r">{\raggedright\arraybackslash}p{" + width + r"\linewidth}"


FAMILY_COLS = "".join(_pcol(w) for w in ("0.17", "0.13", "0.19", "0.09", "0.09", "0.13", "0.09"))
FAMILY_HEADER = "Idea & Baseline & Gate & Value & Margin & Verdict & Integrity"
IDEA_COLS = "@{}" + "".join(_pcol(w) for w in ("0.24", "0.32", "0.09", "0.08", "0.08", "0.07")) + "@{}"
IDEA_HEADER = "Criterion & Key & Value & Limit & Margin & Passes"


def escape_tex(text) -> str:
    """Escape LaTeX special characters in text taken from the data."""
    if text is None:
        return ""
    return "".join(ESCAPES.get(ch, ch) for ch in str(text))


def escape_break(text) -> str:
    """escape_tex, plus a permitted line break after each underscore and backslash."""
    return (
        escape_tex(text)
        .replace(r"\_", r"\_\allowbreak{}")
        .replace(r"\textbackslash{}", r"\textbackslash{}\allowbreak{}")
    )


def fmt(value) -> str:
    """Print a number with 5 significant digits at most; None prints as '--'."""
    if value is None or isinstance(value, bool):
        return EMPTY
    x = float(value)
    if not math.isfinite(x):
        return EMPTY
    if x == 0:
        return "0"
    exp = math.floor(math.log10(abs(x)))
    decimals = 4 - exp
    if decimals >= 0:
        text = "%.*f" % (decimals, x)
    else:
        step = 10 ** (-decimals)
        text = str(int(round(x / step)) * step)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-0"):
        text = "0"
    return text


def _ideas_in(doc: dict, group: str) -> list:
    return [idea for idea in doc.get("ideas", []) if idea.get("group") == group]


def _families_in(doc: dict, ideas: list) -> list:
    """Return (family id, title) for families that have ideas in this group."""
    order = []
    titles = {}
    for fam in doc.get("families", []):
        titles[fam["id"]] = fam.get("title") or fam["id"]
        order.append(fam["id"])
    for idea in ideas:
        fid = idea.get("family")
        if fid not in titles:
            titles[fid] = idea.get("family_title") or fid
            order.append(fid)
    present = {idea.get("family") for idea in ideas}
    return [(fid, titles[fid]) for fid in order if fid in present]


def _tally(values) -> dict:
    counts = {}
    for value in values:
        key = str(value)
        counts[key] = counts.get(key, 0) + 1
    return counts


def _worst(idea: dict):
    rows = idea.get("rows") or []
    if not rows:
        return None
    return min(rows, key=lambda row: row.get("margin"))


def _op(op) -> str:
    return OP_TEX.get(op, escape_tex(op))


def _criterion_text(criterion: dict) -> str:
    return "%s %s %s" % (
        escape_break(criterion.get("metric")),
        _op(criterion.get("op")),
        fmt(criterion.get("threshold")),
    )


def _idea_label(idea: dict) -> str:
    return "%s %s" % (escape_tex(idea.get("num")), escape_tex(idea.get("name")))


def _baseline_label(idea: dict) -> str:
    classes = idea.get("baseline_classes") or ["none"]
    return BASELINE_LABEL.get(classes[0], escape_tex(classes[0]))


def summary_table(doc: dict, ideas: list) -> str:
    total = len(ideas)
    comparable = sum(1 for idea in ideas if idea.get("comparable"))
    rows = [
        ("All ideas in the study", (doc.get("counts") or {}).get("total")),
        ("Ideas in this report", total),
        ("Comparable with their gate", comparable),
        ("Not comparable", total - comparable),
    ]
    verdicts = _tally(idea.get("verdict") for idea in ideas)
    for verdict in sorted(verdicts):
        rows.append(("Verdict: " + verdict, verdicts[verdict]))
    kinds = _tally(idea.get("failed_kind") for idea in ideas if idea.get("failed_kind"))
    for kind in sorted(kinds):
        rows.append(("Failed kind: " + kind, kinds[kind]))
    lines = [
        r"\begin{tabular}{@{}lr@{}}",
        r"\toprule",
        "Count & Ideas" + ROW_END,
        r"\midrule",
    ]
    for label, number in rows:
        lines.append(escape_tex(label) + " & " + fmt(number) + ROW_END)
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def baselines_table(ideas: list) -> str:
    lines = [
        r"\begin{tabular}{@{}>{\raggedright\arraybackslash}p{0.26\linewidth}r"
        r">{\raggedright\arraybackslash}p{0.58\linewidth}@{}}",
        r"\toprule",
        "Baseline class & Ideas & Example baseline text" + ROW_END,
        r"\midrule",
    ]
    for key, label in BASELINE_CLASSES:
        members = [idea for idea in ideas if key in (idea.get("baseline_classes") or [])]
        example = EMPTY
        for idea in members:
            if idea.get("baseline_text"):
                example = "%s: %s" % (escape_tex(idea.get("num")), escape_tex(idea.get("baseline_text")))
                break
        lines.append(
            escape_tex(label) + " & " + fmt(len(members)) + " & " + example + ROW_END
        )
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def family_table(title: str, ideas: list) -> str:
    lines = [
        TABLE_OPEN,
        r"\begin{longtable}{" + FAMILY_COLS + "}",
        r"\caption{" + escape_tex(title) + "}" + ROW_END,
        r"\toprule",
        FAMILY_HEADER + ROW_END,
        r"\midrule",
        r"\endfirsthead",
        r"\toprule",
        FAMILY_HEADER + ROW_END,
        r"\midrule",
        r"\endhead",
        r"\midrule",
        r"\multicolumn{7}{r}{\emph{continued on next page}}" + ROW_END,
        r"\endfoot",
        r"\bottomrule",
    ]
    if any(idea.get("partial") for idea in ideas):
        lines.append(r"\multicolumn{7}{l}{" + PARTIAL_NOTE + "}" + ROW_END)
    lines.append(r"\endlastfoot")
    for idea in ideas:
        worst = _worst(idea)
        if worst is None:
            value, margin = NOT_COMPARABLE, EMPTY
        else:
            value, margin = fmt(worst.get("value")), fmt(worst.get("margin"))
            if idea.get("partial"):
                margin += " *"
        gate = "; ".join(_criterion_text(c) for c in idea.get("criteria") or []) or EMPTY
        cells = [
            _idea_label(idea),
            _baseline_label(idea),
            gate,
            value,
            margin,
            escape_tex(idea.get("verdict")),
            escape_tex(idea.get("integrity")),
        ]
        lines.append(" & ".join(cells) + ROW_END)
    lines += [r"\end{longtable}", TABLE_CLOSE]
    return "\n".join(lines) + "\n"


def idea_table(idea: dict) -> str:
    rows = idea.get("rows") or []
    if not rows:
        # Leading empty line: a paragraph break before the note.
        return "\n" + NOT_COMPARABLE_LINE + "\n"
    lines = [
        TABLE_OPEN,
        r"\begin{tabular}{" + IDEA_COLS + "}",
        r"\toprule",
        IDEA_HEADER + ROW_END,
        r"\midrule",
    ]
    for row in rows[:MAX_ROWS]:
        cells = [
            escape_break(row.get("criterion")),
            escape_break(row.get("key")),
            fmt(row.get("value")),
            _op(row.get("op")) + " " + fmt(row.get("threshold")),
            fmt(row.get("margin")),
            "yes" if row.get("passes") else "no",
        ]
        lines.append(" & ".join(cells) + ROW_END)
    lines += [r"\bottomrule", r"\end{tabular}", TABLE_CLOSE]
    if len(rows) > MAX_ROWS:
        more = len(rows) - MAX_ROWS
        lines.append(
            r"\par\noindent " + fmt(more)
            + " more rows are in the recorded verdict file and not shown here."
        )
    return "\n".join(lines) + "\n"


def seeds_table(idea: dict) -> str:
    lines = [
        r"\begin{tabular}{@{}lrrrr@{}}",
        r"\toprule",
        "Label & Seed & Value & CI low & CI high" + ROW_END,
        r"\midrule",
    ]
    for seed_row in idea.get("seed_rows") or []:
        cells = [
            escape_tex(seed_row.get("label")),
            fmt(seed_row.get("seed")),
            fmt(seed_row.get("value")),
            fmt(seed_row.get("ci_low")),
            fmt(seed_row.get("ci_high")),
        ]
        lines.append(" & ".join(cells) + ROW_END)
    lines += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(lines) + "\n"


def caveats_list() -> str:
    lines = [r"\begin{itemize}"]
    for text in CAVEATS:
        lines.append(r"\item " + escape_tex(text))
    lines.append(r"\end{itemize}")
    return "\n".join(lines) + "\n"


def image_block(opts: str, path: str) -> str:
    """A centred image, as three lines."""
    return "\n".join([r"\begin{center}", r"\includegraphics[" + opts + "]{" + path + "}", r"\end{center}"])


def ideas_body(group: str, families: list, ideas: list) -> str:
    """Elements separated by blank lines: each one is a block joined by a blank line."""
    base = "figures/idea_reports/" + group
    blocks = []
    for fid, title in families:
        fam_ideas = [idea for idea in ideas if idea.get("family") == fid]
        blocks.append(r"\subsection{" + escape_tex(title) + "}")
        blocks.append(r"\input{" + base + "/tables/family_" + fid + ".tex}")
        blocks.append(image_block(CHART_OPTS, base + "/family_" + fid + ".pdf"))
        for idea in fam_ideas:
            num = idea.get("num")
            blocks.append(r"\subsubsection{" + _idea_label(idea) + "}")
            if idea.get("diagram"):
                blocks.append(image_block(DIAGRAM_OPTS, idea["diagram"]))
            blocks.append(r"\input{" + base + "/tables/idea_" + num + ".tex}")
            if idea.get("why"):
                blocks.append(escape_break(idea.get("why")))
            if group == "winning":
                if idea.get("mechanism"):
                    blocks.append(image_block(DIAGRAM_OPTS, idea["mechanism"]))
                if idea.get("seed_rows"):
                    blocks.append(image_block(CHART_OPTS, base + "/seeds_" + num + ".pdf"))
                    blocks.append(r"\input{" + base + "/tables/seeds_" + num + ".tex}")
    return "\n\n".join(blocks) + "\n"


def build_tables(doc: dict, out_root: Path) -> list[Path]:
    """Write every table fragment for both groups; return the paths written."""
    written = []
    for group in GROUPS:
        ideas = _ideas_in(doc, group)
        families = _families_in(doc, ideas)
        tdir = Path(out_root) / group / "tables"
        tdir.mkdir(parents=True, exist_ok=True)
        files = {
            "summary.tex": summary_table(doc, ideas),
            "baselines.tex": baselines_table(ideas),
            "ideas_body.tex": ideas_body(group, families, ideas),
        }
        for fid, title in families:
            fam_ideas = [idea for idea in ideas if idea.get("family") == fid]
            files["family_%s.tex" % fid] = family_table(title, fam_ideas)
        for idea in ideas:
            files["idea_%s.tex" % idea.get("num")] = idea_table(idea)
        if group == "winning":
            for idea in ideas:
                if idea.get("seed_rows"):
                    files["seeds_%s.tex" % idea.get("num")] = seeds_table(idea)
            files["caveats.tex"] = caveats_list()
        for name, text in files.items():
            path = tdir / name
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            written.append(path)
    return written
