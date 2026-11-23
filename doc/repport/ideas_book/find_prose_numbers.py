"""List the prose sentences of the winner chapters and the app chapter that still carry several numbers (item 253).

Run from this folder:  python find_prose_numbers.py [--min N] [--json]
Skips tables, charts, figures, tikz pictures, the winner card, \\src source lines and \\winnerposter calls: what is left
is running text. A sentence is reported when it holds at least N numbers (default 3); the count per chapter is printed.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NUM = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?(?:\s*\\?%)?")
SKIP_ENVS = ("table", "tabularx", "tabular", "figure", "tikzpicture", "nospchart", "winnercard", "axis", "longtable")


def prose(tex: str) -> str:
    out, depth = [], 0
    for line in tex.splitlines():
        s = line.strip()
        for env in SKIP_ENVS:
            if f"\\begin{{{env}}}" in s:
                depth += 1
        if depth == 0 and not s.startswith(("%", "\\src", "\\ideaheader", "\\nosppie", "\\cardrow", "\\includegraphics", "\\nospspec", "\\nosprange", "\\addplot")):
            out.append(line)
        for env in SKIP_ENVS:
            if f"\\end{{{env}}}" in s:
                depth = max(0, depth - 1)
    text = "\n".join(out)
    text = re.sub(r"\\winnerposter\{.*?\n\n", "\n", text, flags=re.S)  # the figure call
    text = re.sub(r"\\paragraph\{Ancestry\.\}.*?\n\n", "\n", text, flags=re.S)  # idea numbers, not values
    return text


def sentences(text: str):
    text = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.;])\s+(?=[A-Z\\])", text) if s.strip()]


def numbers(sentence: str):
    s = re.sub(r"\b(?:idea|ideas|item|items|winner|winners|seed|seeds|T\d+k|step|stage|Figure|Table)s?\s*[\d,\s/and+]*", " ", sentence)
    s = re.sub(r"\\texttt\{[^}]*\}|\\detokenize\{[^}]*\}", " ", s)
    return NUM.findall(s)


def main() -> None:
    n_min = int(sys.argv[sys.argv.index("--min") + 1]) if "--min" in sys.argv else 3
    files = sorted((HERE / "winners").glob("[0-9]*_*.tex"), key=lambda p: int(p.name.split("_")[0])) + [HERE / "app_chapter.tex"]
    report = {}
    for f in files:
        hits = [(len(numbers(s)), s) for s in sentences(prose(f.read_text(encoding="utf-8"))) if len(numbers(s)) >= n_min]
        report[f.name] = [{"numbers": n, "sentence": s[:400]} for n, s in hits]
    if "--json" in sys.argv:
        print(json.dumps(report, indent=1))
        return
    total = 0
    for name, hits in report.items():
        total += len(hits)
        print(f"{len(hits):3d}  {name}")
    print(f"{total} sentences with {n_min}+ numbers in running text")


if __name__ == "__main__":
    main()
