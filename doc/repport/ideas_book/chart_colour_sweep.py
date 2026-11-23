"""Make every chart's colours and baselines mean what they show (owner, 2026-11-22, item 253).

  * Ratio charts ([nosp ratio ...]): each plain \\addplot bar becomes \\nospratio{Row}{value}{colour}: a bar from the
    baseline (1) to the value, so small differences show. Every ratio in the book is a cost or time ratio (lower is
    better): below 1 green, above 1 red, exactly 1 grey; a same-to-same control row (A/A, twin) purple. xmin=0 is dropped.
  * Gain charts ([nosp gain ...]): a negative value (slower, worse) is always red, whatever style it had.
Run from this folder:  python chart_colour_sweep.py [--apply]   (without --apply it only reports)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ADDPLOT = re.compile(r"^(\s*)\\addplot\[([^\]]*)\]\s*coordinates\s*\{(.*)\};\s*$")
COORD = re.compile(r"\(\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*,\s*([^()]+?)\s*\)")


def ratio_colour(value: float, row: str) -> str:
    if re.search(r"\bA/?A\b|twin|control", row, re.I):
        return "nospPurple"
    if abs(value - 1.0) < 1e-12:
        return "nospRest"
    return "nospWin" if value < 1.0 else "nospFail"


def sweep(text: str, report: list) -> str:
    out, kind = [], None
    for line in text.split("\n"):
        m_begin = re.search(r"\\begin\{nospchart\}\[([^\]]*)\]", line)
        if m_begin:
            opts = m_begin.group(1)
            kind = "ratio" if "nosp ratio" in opts else "gain"
            if kind == "ratio" and re.search(r"(?<![\w.])xmin=0(?![.\d])\s*,?", opts):
                new_opts = re.sub(r",?\s*(?<![\w.])xmin=0(?![.\d])", "", opts)
                line = line.replace("[" + opts + "]", "[" + new_opts + "]", 1)
                report.append("  ratio chart: dropped xmin=0")
        if "\\end{nospchart}" in line:
            kind = None
        m = ADDPLOT.match(line) if kind else None
        if m and "nosp span" not in m.group(2) and "draw=none" not in m.group(2):
            indent, style, body = m.groups()
            coords = [(float(v), r.strip(), v) for v, r in COORD.findall(body)]
            if kind == "ratio" and coords:
                for value, row, raw in coords:
                    out.append(f"{indent}\\nospratio{{{row}}}{{{raw}}}{{{ratio_colour(value, row)}}}")
                report.append(f"  ratio bars -> from 1: {', '.join(f'{r}={v}' for _, r, v in coords)}")
                continue
            if kind == "gain" and coords:
                neg = [c for c in coords if c[0] < 0]
                pos = [c for c in coords if c[0] >= 0]
                if neg and "nosp worse" not in style:
                    if pos:
                        out.append(f"{indent}\\addplot[{style}] coordinates {{{' '.join(f'({v},{r})' for _, r, v in pos)}}};")
                    out.append(f"{indent}\\addplot[nosp worse] coordinates {{{' '.join(f'({v},{r})' for _, r, v in neg)}}};")
                    report.append(f"  slower bars now red: {', '.join(f'{r}={v}' for _, r, v in neg)} (were {style})")
                    continue
                if "nosp worse" in style and pos:
                    report.append(f"  CHECK by hand: red bar with a positive gain: {', '.join(f'{r}={v}' for _, r, v in pos)}")
        out.append(line)
    return "\n".join(out)


def main() -> None:
    apply = "--apply" in sys.argv
    files = sorted((HERE / "winners").glob("[0-9]*_*.tex")) + [HERE / "app_chapter.tex"]
    for f in files:
        raw = f.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        report: list = []
        new = sweep(text, report)
        if report:
            print(f.name)
            print("\n".join(report))
        if apply and new != text:
            with open(f, "w", encoding="utf-8", newline="") as fh:
                fh.write(new.replace("\n", "\r\n") if crlf else new)


if __name__ == "__main__":
    main()
