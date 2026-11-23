"""Audit the ideas book against generic paper rules (owner, 2026-11-22, item 254).

Run from this folder:  python audit_paper_standards.py [--files]
Rules checked per .tex file (main.tex and everything it inputs):
  hardref    hard-coded 'Figure 3' / 'Table 2' / 'Section 4' / 'Equation (1)' in running text (use \\cref)
  tabcap     a table whose \\caption comes after its tabular (captions go ABOVE tables)
  figcap     a figure whose \\caption comes before its picture (captions go BELOW figures)
  nolabel    a captioned float without a \\label
  unref      a \\label{fig:/tab:/eq:...} that no \\cref / \\ref points to
  vrule      a tabular column spec with a vertical rule '|'
  spacing    \\vspace, \\hspace, \\linespread, \\baselinestretch, \\setstretch, \\enlargethispage, \\small inside text hacks
  eqnum      a numbered equation (equation / align) without a label
  hline      \\hline in a table (booktabs rules instead)
The log checks (overfull boxes, undefined references, missing citations) come from _build_main/main.log.
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def files() -> list[Path]:
    seen, order = set(), []

    def walk(p: Path):
        if p in seen or not p.exists():
            return
        seen.add(p)
        order.append(p)
        for m in re.finditer(r"\\(?:input|include)\{([^}]+)\}", p.read_text(encoding="utf-8")):
            q = HERE / m.group(1)
            walk(q if q.suffix == ".tex" else q.with_suffix(".tex"))

    walk(HERE / "main.tex")
    return order


def floats(tex: str, env: str):
    for m in re.finditer(r"\\begin\{" + env + r"\*?\}(.*?)\\end\{" + env + r"\*?\}", tex, re.S):
        yield m.group(1)


def audit(p: Path, labels_used: set) -> collections.Counter:
    c = collections.Counter()
    tex = p.read_text(encoding="utf-8")
    body = re.sub(r"(?m)^\s*%.*$", "", tex)
    c["hardref"] += len(re.findall(r"(?<![\\\w{])(?:Figure|Fig\.|Table|Section|Equation|Eq\.)~?\s*\(?\d+\)?", body))
    for t in floats(body, "table"):
        cap, tab = t.find("\\caption"), t.find("\\begin{tabular")
        if cap >= 0 and tab >= 0 and cap > tab:
            c["tabcap"] += 1
        if "\\caption" in t and "\\label" not in t:
            c["nolabel"] += 1
        c["hline"] += t.count("\\hline")
    for f in floats(body, "figure"):
        cap = f.find("\\caption")
        pic = min([i for i in (f.find("\\includegraphics"), f.find("\\begin{tikzpicture"), f.find("\\begin{axis"), f.find("\\pie")) if i >= 0] or [-1])
        if cap >= 0 and pic >= 0 and cap < pic:
            c["figcap"] += 1
        if "\\caption" in f and "\\label" not in f:
            c["nolabel"] += 1
    for spec in re.findall(r"\\begin\{(?:tabular|tabularx|longtable)\}(?:\{[^}]*\})?\{([^}]*)\}", body):
        if "|" in spec:
            c["vrule"] += 1
    c["spacing"] += len(re.findall(r"\\(?:vspace|hspace|linespread|enlargethispage|setstretch)\b|\\renewcommand\{\\baselinestretch", body))
    for e in re.findall(r"\\begin\{(?:equation|align)\}(.*?)\\end\{(?:equation|align)\}", body, re.S):
        if "\\label" not in e and "\\nonumber" not in e:
            c["eqnum"] += 1
    for lab in re.findall(r"\\label\{((?:fig|tab|eq|sec):[^}]+)\}", body):
        if lab not in labels_used:
            c["unref"] += 1
    return c


def main() -> None:
    fs = files()
    used = set()
    for p in fs:
        for grp in re.findall(r"\\(?:c?ref|Cref|autoref|eqref|pageref)\{([^}]+)\}", p.read_text(encoding="utf-8")):
            used.update(x.strip() for x in grp.split(","))
    total = collections.Counter()
    per = {}
    for p in fs:
        c = audit(p, used)
        per[p.relative_to(HERE).as_posix()] = c
        total.update(c)
    if "--files" in sys.argv:
        for name, c in per.items():
            if sum(c.values()):
                print(f"{name}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items()) if v))
    log = (HERE / "_build_main" / "main.log")
    if log.exists():
        t = log.read_text(encoding="latin-1")
        total["overfull"] = len(re.findall(r"^Overfull \\hbox", t, re.M))
        total["undefined-ref"] = len(re.findall(r"Reference `[^']+' on page \d+ undefined", t))
        total["undefined-cite"] = len(re.findall(r"Citation `[^']+' on page \d+ undefined", t))
    print(f"{len(fs)} files")
    for k in ("hardref", "tabcap", "figcap", "nolabel", "unref", "vrule", "hline", "spacing", "eqnum",
              "overfull", "undefined-ref", "undefined-cite"):
        print(f"  {k:15s} {total.get(k, 0)}")


if __name__ == "__main__":
    main()
