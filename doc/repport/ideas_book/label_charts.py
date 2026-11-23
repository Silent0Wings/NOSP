"""Give every nospchart and nosppie its own label inside its caption (item 254): fig:<file>-c<n> / fig:<file>-p<n>.

Run from this folder:  python label_charts.py [--apply]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from audit_paper_standards import files
from paper_conform import group_end

HERE = Path(__file__).resolve().parent


def stem_of(p: Path) -> str:
    s = re.sub(r"[^a-z0-9]+", "", p.stem.split("_")[0].lower()) if p.parent.name in ("winners", "others") else re.sub(r"[^a-z0-9]+", "", p.stem.lower())
    return (("w" if p.parent.name == "winners" else "o") + s) if p.parent.name in ("winners", "others") else s


def label_args(text: str, stem: str, stats: dict) -> str:
    out, pos, nc, npie = [], 0, 0, 0
    for m in re.finditer(r"\\begin\{nospchart\}|\\nosppie(?=\{)", text):
        if m.start() < pos:
            continue
        i = m.end()
        if m.group(0).startswith("\\begin"):
            if text[i] == "[":
                i = text.index("]", i) + 1
            for _ in range(2):  # x label, rows
                i = group_end(text, i)
            cap_open, cap_close = i, group_end(text, i)
            kind = "c"
        else:
            cap_open, cap_close = i, group_end(text, i)
            kind = "p"
        cap = text[cap_open:cap_close]
        if "\\label" in cap:
            continue
        if kind == "c":
            nc += 1
            lab = f"fig:{stem}-c{nc}"
        else:
            npie += 1
            lab = f"fig:{stem}-p{npie}"
        out.append(text[pos:cap_close - 1])
        out.append(f"\\label{{{lab}}}}}")
        pos = cap_close
        stats["labels"] += 1
    out.append(text[pos:])
    return "".join(out)


def main() -> None:
    apply = "--apply" in sys.argv
    stats = {"labels": 0}
    for p in files():
        if p.name in ("preamble.tex", "winner_poster.tex"):
            continue
        raw = p.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        new = label_args(text, stem_of(p), stats)
        if apply and new != text:
            with open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(new.replace("\n", "\r\n") if crlf else new)
    print(stats)


if __name__ == "__main__":
    main()
