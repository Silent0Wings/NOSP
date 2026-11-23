"""Link every 'idea N' / 'ideas N and M' / 'winner N' mention to idea N's chapter (owner, 2026-11-23, item 256).

Run from this folder:  python link_ideas.py [--apply]
A number becomes \\idearef{N} (preamble.tex) when the book has a chapter for idea N (its label idea:N comes from the
chapter title). Left alone: paths and file names (\\src, \\texttt, \\nolinkurl, \\path), section titles, the
\\ideaheader line, \\winnerposter blocks, labels, comments, and numbers already linked.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from audit_paper_standards import files

HERE = Path(__file__).resolve().parent
LEAD = r"(?<![\w\\{])((?:[Ii]deas?|[Ww]inners?)(?:~|\s+))"
NUM = r"(\d{1,3})(?![\d.]*\s*(?:%|\\%|ms|s\b|seconds|minutes|us\b))"
SEQ = re.compile(LEAD + NUM + r"((?:\s*(?:,|and|or|to|\+|/|then)\s*\d{1,3}(?![\d.]))*)")
PROTECT = re.compile(r"\\(?:texttt|nolinkurl|path|url|idearef|hyperref|label|ref|cref|Cref|cite[pt]?|detokenize|includegraphics)\s*(?:\[[^\]]*\])?\{[^{}]*\}")
SKIP_LINE = re.compile(r"^\s*(?:%|\\src|\\ideaheader|\\(?:sub)*section|\\paragraph\{Ancestry|\\label|\\addcontentsline)")
# Never link inside charts, cards or posters: a chart's row names are matched as plain text by its \addplot /
# \nosprange lines, so a link in one and not the other makes pgfplots loop forever (the book build hung on idea 164).
SKIP_ANYWHERE = re.compile(r"\\begin\{nospchart\}|\\nosprange|\\nospratio|\\addplot|\\nosppie|\\nospspec|\\winnerposter")


def known_ideas() -> set:
    ids = set()
    for p in list((HERE / "winners").glob("[0-9]*_*.tex")) + list((HERE / "others").glob("[0-9]*_*.tex")):
        m = re.search(r"\\ideaheader\{.*?\}\{Idea (\d+):", p.read_text(encoding="utf-8"))
        if m:
            ids.add(int(m.group(1)))
    return ids


def link_line(line: str, ids: set, stats: dict) -> str:
    holes = []

    def hide(m):
        holes.append(m.group(0))
        return f"\x00{len(holes) - 1}\x00"

    work = PROTECT.sub(hide, line)

    def repl(m):
        lead, first, rest = m.group(1), m.group(2), m.group(3)

        def one(n: str) -> str:
            if int(n) in ids:
                stats["links"] += 1
                return f"\\idearef{{{n}}}"
            return n

        rest2 = re.sub(r"\d{1,3}", lambda k: one(k.group(0)), rest)
        return lead + one(first) + rest2

    work = SEQ.sub(repl, work)
    return re.sub(r"\x00(\d+)\x00", lambda m: holes[int(m.group(1))], work)


def main() -> None:
    apply = "--apply" in sys.argv
    ids = known_ideas()
    stats = {"links": 0, "files": 0}
    for p in files():
        if p.name in ("preamble.tex", "winner_poster.tex", "main.tex"):
            continue
        raw = p.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        lines, out, in_poster = raw.replace("\r\n", "\n").split("\n"), [], False
        for line in lines:
            if "\\winnerposter{" in line:
                in_poster = True
            if in_poster or SKIP_LINE.match(line) or SKIP_ANYWHERE.search(line):
                out.append(line)
                if in_poster and line.strip() == "":
                    in_poster = False
                continue
            out.append(link_line(line, ids, stats))
        new = "\n".join(out)
        if new != raw.replace("\r\n", "\n"):
            stats["files"] += 1
            if apply:
                with open(p, "w", encoding="utf-8", newline="") as fh:
                    fh.write(new.replace("\n", "\r\n") if crlf else new)
    print(f"{len(ids)} ideas with a chapter; {stats['links']} mentions linked in {stats['files']} files" + ("" if apply else " (dry run)"))


if __name__ == "__main__":
    main()
