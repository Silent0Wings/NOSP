"""Check that the idea report numbers match their sources (lane W3).

check() re-reads each playground/_output/<id>/full/verdict.json and the seed
sources named in report_data.json, then checks every cell of the summary,
baseline, family, idea and seed tables against the row it came from, using
the same fmt(), escape_tex() and escape_break() as report_tables.py. It also
confirms the element order and blank-line layout of ideas_body.tex, and that
caveats.tex and the not-comparable notes have the expected lines.
main() loads figures/idea_reports/report_data.json relative to doc/repport/,
prints the problems and exits 1 when there are any.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from report_tables import (  # noqa: E402
    BASELINE_CLASSES,
    CAVEATS,
    CHART_OPTS,
    DIAGRAM_OPTS,
    EMPTY,
    GROUPS,
    MAX_ROWS,
    NOT_COMPARABLE,
    NOT_COMPARABLE_LINE,
    OP_TEX,
    PARTIAL_NOTE,
    ROW_END,
    escape_break,
    escape_tex,
    fmt,
)

BASELINE_LABEL = dict(BASELINE_CLASSES)

# (idea num, seed_row label) -> key template in verdict.json key_metrics.
SEED_KEYS = {
    ("09", "model / heuristic"): "ratio_vs_heuristic_seed{seed}",
    ("59", "model / heuristic"): "ratio_vs_heuristic_seed{seed}",
    ("47", "H1 / H0"): "ratio_vs_node_wise_seed{seed}",
    ("47", "H1 / heuristic"): "ratio_vs_heuristic_seed{seed}",
    ("47", "H1 / SAH"): "h1_vs_sah_seed{seed}",
    ("61", "H1 / H0"): "ratio_vs_node_wise_seed{seed}",
    ("61", "H1 / heuristic"): "ratio_vs_heuristic_seed{seed}",
    ("61", "H1 / SAH"): "h1_vs_sah_seed{seed}",
    ("14", "view-dependence index"): "view_dependence_index",
    ("14", "oracle gain %"): "oracle_gain_pct",
}

GATE_ROW = re.compile(
    r"^\|\s*(\d+)\s*\|\s*([-+0-9.eE]+)\s*\[\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)\s*\]"
)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _same(a, b) -> bool:
    if not (_is_number(a) and _is_number(b)):
        return False
    return math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=0.0)


# ---------------------------------------------------------------- sources


def _check_verdict(idea: dict, repo: Path) -> list:
    ident = idea.get("id")
    path = repo / "playground" / "_output" / str(ident) / "full" / "verdict.json"
    if not path.is_file():
        return ["%s: verdict file missing: %s" % (ident, path)]
    try:
        verdict = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ["%s: cannot read %s: %s" % (ident, path, exc)]
    problems = []
    if verdict.get("verdict") != idea.get("verdict"):
        problems.append("%s: verdict %r in data, %r in verdict.json" % (ident, idea.get("verdict"), verdict.get("verdict")))
    for field in ("passed", "total"):
        if verdict.get(field) != idea.get(field):
            problems.append("%s: %s %r in data, %r in verdict.json" % (ident, field, idea.get(field), verdict.get(field)))
    key_metrics = verdict.get("key_metrics") or {}
    for row in idea.get("rows") or []:
        key = row.get("key")
        if key not in key_metrics:
            problems.append("%s: row key %s not in key_metrics" % (ident, key))
        elif not _same(key_metrics[key], row.get("value")):
            problems.append("%s: row %s value %r in data, %r in verdict.json" % (ident, key, row.get("value"), key_metrics[key]))
    return problems


def _check_seed_rows(idea: dict, repo: Path) -> list:
    ident = idea.get("id")
    num = idea.get("num")
    problems = []
    for seed_row in idea.get("seed_rows") or []:
        label = seed_row.get("label")
        seed = seed_row.get("seed")
        source = seed_row.get("source")
        if not source:
            problems.append("%s: seed row %r has no source" % (ident, label))
            continue
        path = Path(source)
        if not path.is_absolute():
            path = repo / path
        if not path.is_file():
            problems.append("%s: seed source missing: %s" % (ident, source))
            continue
        if path.name == "verdict.json":
            template = SEED_KEYS.get((num, label))
            if template is None:
                problems.append("%s: no key rule for seed label %r" % (ident, label))
                continue
            key = template.format(seed=seed) if seed is not None else template
            try:
                key_metrics = json.loads(path.read_text(encoding="utf-8")).get("key_metrics") or {}
            except (OSError, ValueError) as exc:
                problems.append("%s: cannot read %s: %s" % (ident, source, exc))
                continue
            if key not in key_metrics:
                problems.append("%s: seed key %s not in %s" % (ident, key, source))
            elif not _same(key_metrics[key], seed_row.get("value")):
                problems.append("%s: seed %s %s value %r in data, %r in source" % (ident, label, seed, seed_row.get("value"), key_metrics[key]))
            continue
        # Markdown gate summary: a seed row "| seed | value [low, high] | ...".
        found = None
        for line in path.read_text(encoding="utf-8").splitlines():
            match = GATE_ROW.match(line.strip())
            if match and seed is not None and int(match.group(1)) == seed:
                found = match
                break
        if found is None:
            problems.append("%s: seed %s not found in %s" % (ident, seed, source))
            continue
        values = (float(found.group(2)), float(found.group(3)), float(found.group(4)))
        data = (seed_row.get("value"), seed_row.get("ci_low"), seed_row.get("ci_high"))
        for name, got, want in zip(("value", "ci_low", "ci_high"), values, data):
            if not _same(got, want):
                problems.append("%s: seed %s %s %s %r in data, %r in source" % (ident, label, seed, name, want, got))
    return problems


# ---------------------------------------------------------------- expected cells


def _worst(idea: dict):
    rows = idea.get("rows") or []
    if not rows:
        return None
    return min(rows, key=lambda row: row.get("margin"))


def _expected_family(idea: dict) -> list:
    worst = _worst(idea)
    if worst is None:
        value, margin = NOT_COMPARABLE, EMPTY
    else:
        value, margin = fmt(worst.get("value")), fmt(worst.get("margin"))
        if idea.get("partial"):
            margin += " *"
    parts = []
    for crit in idea.get("criteria") or []:
        op = crit.get("op")
        parts.append("%s %s %s" % (escape_break(crit.get("metric")), OP_TEX.get(op, escape_tex(op)), fmt(crit.get("threshold"))))
    gate = "; ".join(parts) or EMPTY
    classes = idea.get("baseline_classes") or ["none"]
    baseline = BASELINE_LABEL.get(classes[0], escape_tex(classes[0]))
    return [
        "%s %s" % (escape_tex(idea.get("num")), escape_tex(idea.get("name"))),
        baseline,
        gate,
        value,
        margin,
        escape_tex(idea.get("verdict")),
        escape_tex(idea.get("integrity")),
    ]


def _expected_idea_rows(idea: dict) -> list:
    out = []
    for row in (idea.get("rows") or [])[:MAX_ROWS]:
        op = row.get("op")
        out.append([
            escape_break(row.get("criterion")),
            escape_break(row.get("key")),
            fmt(row.get("value")),
            OP_TEX.get(op, escape_tex(op)) + " " + fmt(row.get("threshold")),
            fmt(row.get("margin")),
            "yes" if row.get("passes") else "no",
        ])
    return out


def _expected_seed_rows(idea: dict) -> list:
    return [
        [
            escape_tex(sr.get("label")),
            fmt(sr.get("seed")),
            fmt(sr.get("value")),
            fmt(sr.get("ci_low")),
            fmt(sr.get("ci_high")),
        ]
        for sr in idea.get("seed_rows") or []
    ]


def _expected_summary(doc: dict, ideas: list) -> list:
    total = len(ideas)
    comparable = sum(1 for idea in ideas if idea.get("comparable"))
    pairs = [
        ("All ideas in the study", (doc.get("counts") or {}).get("total")),
        ("Ideas in this report", total),
        ("Comparable with their gate", comparable),
        ("Not comparable", total - comparable),
    ]
    verdicts = {}
    for idea in ideas:
        key = str(idea.get("verdict"))
        verdicts[key] = verdicts.get(key, 0) + 1
    for key in sorted(verdicts):
        pairs.append(("Verdict: " + key, verdicts[key]))
    kinds = {}
    for idea in ideas:
        kind = idea.get("failed_kind")
        if kind:
            kinds[kind] = kinds.get(kind, 0) + 1
    for kind in sorted(kinds):
        pairs.append(("Failed kind: " + kind, kinds[kind]))
    return [[escape_tex(label), fmt(value)] for label, value in pairs]


# ---------------------------------------------------------------- table readers


def _table_rows(lines: list) -> list:
    """Cell lists of the data rows between the first \\midrule and \\bottomrule."""
    try:
        start = lines.index(r"\midrule") + 1
    except ValueError:
        return []
    end = len(lines)
    for index in range(start, len(lines)):
        if lines[index].strip() == r"\bottomrule":
            end = index
            break
    return _row_cells(lines[start:end])


def _row_cells(lines: list) -> list:
    rows = []
    for line in lines:
        if line.strip() and line.endswith(ROW_END):
            rows.append(line[: -len(ROW_END)].split(" & "))
    return rows


def _compare(where: str, labels: list, got: list, want: list) -> list:
    if len(got) != len(want):
        return ["%s: %d data rows, expected %d" % (where, len(got), len(want))]
    problems = []
    for label, g, w in zip(labels, got, want):
        if g == w:
            continue
        if len(g) != len(w):
            problems.append("%s: %s has %d cells, expected %d" % (where, label, len(g), len(w)))
            continue
        for col, (gc, wc) in enumerate(zip(g, w)):
            if gc != wc:
                problems.append("%s: %s cell %d is %r, expected %r" % (where, label, col + 1, gc, wc))
    return problems


def _read_lines(path: Path):
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8").splitlines()


def _find_seq(lines: list, seq: list, begin: int):
    """Index of the first run of lines equal to seq, searching from begin."""
    for start in range(begin, len(lines) - len(seq) + 1):
        if lines[start:start + len(seq)] == seq:
            return start
    return None


# ---------------------------------------------------------------- table checks


def _check_summary(path: Path, expected: list) -> list:
    lines = _read_lines(path)
    if lines is None:
        return ["missing table: %s" % path]
    return _compare(str(path), [e[0] for e in expected], _table_rows(lines), expected)


def _check_baselines(path: Path, ideas: list) -> list:
    lines = _read_lines(path)
    if lines is None:
        return ["missing table: %s" % path]
    expected = []
    for key, label in BASELINE_CLASSES:
        members = [idea for idea in ideas if key in (idea.get("baseline_classes") or [])]
        example = EMPTY
        for idea in members:
            if idea.get("baseline_text"):
                example = "%s: %s" % (escape_tex(idea.get("num")), escape_tex(idea.get("baseline_text")))
                break
        expected.append([escape_tex(label), fmt(len(members)), example])
    return _compare(str(path), [e[0] for e in expected], _table_rows(lines), expected)


def _check_family(path: Path, fam_ideas: list) -> list:
    lines = _read_lines(path)
    if lines is None:
        return ["missing table: %s" % path]
    try:
        start = lines.index(r"\endlastfoot") + 1
    except ValueError:
        return ["%s: no \\endlastfoot" % path]
    problems = []
    note = r"\multicolumn{7}{l}{" + PARTIAL_NOTE + "}" + ROW_END
    if any(idea.get("partial") for idea in fam_ideas) and note not in lines[: start - 1]:
        problems.append("%s: missing the partial-gate note before \\endlastfoot" % path)
    body = []
    for line in lines[start:]:
        if line.startswith(r"\end{longtable}"):
            break
        if line.strip():
            body.append(line)
    got = []
    for line in body:
        if not line.endswith(ROW_END):
            return ["%s: unexpected line %r" % (path, line)]
        got.append(line[: -len(ROW_END)].split(" & "))
    labels = [str(idea.get("num")) for idea in fam_ideas]
    want = [_expected_family(idea) for idea in fam_ideas]
    problems += _compare(str(path), labels, got, want)
    return problems


def _check_idea(path: Path, idea: dict) -> list:
    rows = idea.get("rows") or []
    lines = _read_lines(path)
    if lines is None:
        return ["missing table: %s" % path]
    if not rows:
        ok = bool(lines) and lines[0] == "" and NOT_COMPARABLE_LINE in lines
        if not ok:
            return ["%s: expected a blank first line and the not-comparable note on its own line" % path]
        return []
    problems = _compare(
        str(path),
        [str(row.get("key")) for row in rows[:MAX_ROWS]],
        _table_rows(lines),
        _expected_idea_rows(idea),
    )
    if len(rows) > MAX_ROWS:
        more = fmt(len(rows) - MAX_ROWS)
        if not any(line.startswith(r"\par\noindent " + more + " more rows") for line in lines):
            problems.append("%s: missing the line saying %s more rows" % (path, more))
    return problems


def _check_seeds(path: Path, idea: dict) -> list:
    lines = _read_lines(path)
    if lines is None:
        return ["missing table: %s" % path]
    expected = _expected_seed_rows(idea)
    labels = [str(sr.get("label")) for sr in idea.get("seed_rows") or []]
    return _compare(str(path), labels, _table_rows(lines), expected)


def _check_caveats(path: Path) -> list:
    lines = _read_lines(path)
    if lines is None:
        return ["missing table: %s" % path]
    problems = []
    for text in CAVEATS:
        wanted = r"\item " + escape_tex(text)
        if wanted not in lines:
            problems.append("%s: missing caveat line %r" % (path, wanted))
    return problems


def _check_ideas_body(path: Path, group: str, fam_ids: list, titles: dict, ideas: list) -> list:
    """Each element in order, each after a blank line; images centred."""
    lines = _read_lines(path)
    if lines is None:
        return ["missing table: %s" % path]
    base = "figures/idea_reports/" + group
    elements = []  # each element is a list of exact lines

    def plain(text):
        elements.append([text])

    def image(opts, target):
        elements.append([
            r"\begin{center}",
            r"\includegraphics[" + opts + "]{" + target + "}",
            r"\end{center}",
        ])

    # Same order as the writer: each family's subsection, table and chart,
    # then that family's ideas.
    for fid in fam_ids:
        plain(r"\subsection{" + escape_tex(titles.get(fid, fid)) + "}")
        plain(r"\input{" + base + "/tables/family_" + fid + ".tex}")
        image(CHART_OPTS, base + "/family_" + fid + ".pdf")
        for idea in ideas:
            if idea.get("family") != fid:
                continue
            num = str(idea.get("num"))
            plain(r"\subsubsection{%s %s}" % (escape_tex(num), escape_tex(idea.get("name"))))
            if idea.get("diagram"):
                image(DIAGRAM_OPTS, idea["diagram"])
            plain(r"\input{" + base + "/tables/idea_" + num + ".tex}")
            if idea.get("why"):
                plain(escape_break(idea.get("why")))
            if group == "winning":
                if idea.get("mechanism"):
                    image(DIAGRAM_OPTS, idea["mechanism"])
                if idea.get("seed_rows"):
                    image(CHART_OPTS, base + "/seeds_" + num + ".pdf")
                    plain(r"\input{" + base + "/tables/seeds_" + num + ".tex}")

    problems = []
    pos = -1
    for seq in elements:
        start = _find_seq(lines, seq, pos + 1)
        if start is None:
            problems.append("%s: expected %r after the previous element, not found in that order" % (path, seq[0]))
            continue
        if start > 0 and lines[start - 1].strip() != "":
            problems.append("%s: no blank line before %r" % (path, seq[0]))
        pos = start + len(seq) - 1
    return problems


def _check_tables(doc: dict, out_root: Path) -> list:
    problems = []
    ideas_all = doc.get("ideas", [])
    titles = {}
    for fam in doc.get("families", []):
        titles[fam.get("id")] = fam.get("title") or fam.get("id")
    for idea in ideas_all:
        titles.setdefault(idea.get("family"), idea.get("family_title") or idea.get("family"))
    for group in GROUPS:
        ideas = [idea for idea in ideas_all if idea.get("group") == group]
        tdir = Path(out_root) / group / "tables"
        problems += _check_summary(tdir / "summary.tex", _expected_summary(doc, ideas))
        problems += _check_baselines(tdir / "baselines.tex", ideas)
        # Family order as the writer gives it: the document's families first,
        # then any family first seen among this group's ideas.
        present = {idea.get("family") for idea in ideas}
        fam_ids = []
        for fam in doc.get("families", []):
            if fam.get("id") in present and fam.get("id") not in fam_ids:
                fam_ids.append(fam.get("id"))
        for idea in ideas:
            if idea.get("family") not in fam_ids:
                fam_ids.append(idea.get("family"))
        problems += _check_ideas_body(tdir / "ideas_body.tex", group, fam_ids, titles, ideas)
        for fid in fam_ids:
            fam_ideas = [idea for idea in ideas if idea.get("family") == fid]
            problems += _check_family(tdir / ("family_%s.tex" % fid), fam_ideas)
        for idea in ideas:
            num = idea.get("num")
            problems += _check_idea(tdir / ("idea_%s.tex" % num), idea)
            if group == "winning" and idea.get("seed_rows"):
                problems += _check_seeds(tdir / ("seeds_%s.tex" % num), idea)
        if group == "winning":
            problems += _check_caveats(tdir / "caveats.tex")
    return problems


# ---------------------------------------------------------------- entry points


def check(doc: dict, out_root: Path, repo: Path) -> list:
    """Return the problems found; an empty list means the numbers agree."""
    problems = []
    for idea in doc.get("ideas", []):
        problems.extend(_check_verdict(idea, repo))
        problems.extend(_check_seed_rows(idea, repo))
    problems.extend(_check_tables(doc, Path(out_root)))
    return problems


def main() -> int:
    script = Path(__file__).resolve()
    report_root = script.parents[1]  # doc/repport
    repo = script.parents[3]
    out_root = report_root / "figures" / "idea_reports"
    data_path = out_root / "report_data.json"
    try:
        doc = json.loads(data_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("cannot load %s: %s" % (data_path, exc))
        return 1
    problems = check(doc, out_root, repo)
    for problem in problems:
        print(problem)
    if problems:
        print("%d problem(s)" % len(problems))
        return 1
    print("ok: the report numbers match the verdict files and the tables")
    return 0


if __name__ == "__main__":
    sys.exit(main())
