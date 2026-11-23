"""Mechanical paper conventions for the ideas book (owner, 2026-11-22, item 254).

Run from this folder:  python paper_conform.py [--apply]
  * a table's \\caption (with its \\label) moves above the tabular: captions go above tables;
  * every captioned figure or table without a \\label gets one: fig:<file>-<n> / tab:<file>-<n>, placed right after
    its caption, so the text can point to it with \\cref.
Without --apply it only counts. Line endings of each file are kept.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from audit_paper_standards import files

HERE = Path(__file__).resolve().parent


def group_end(s: str, i: int) -> int:
    """Index just after the brace group that opens at s[i] == '{'."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{" and (j == 0 or s[j - 1] != "\\"):
            depth += 1
        elif s[j] == "}" and s[j - 1] != "\\":
            depth -= 1
            if depth == 0:
                return j + 1
    raise ValueError("unbalanced braces")


def caption_span(body: str):
    k = body.find("\\caption")
    if k < 0:
        return None
    j = k + len("\\caption")
    while body[j] == "[":
        j = body.index("]", j) + 1
    end = group_end(body, j)
    lab = re.match(r"\s*\\label\{[^}]*\}", body[end:])
    if lab:
        end += lab.end()
    return k, end


def fix_float(env: str, body: str, stem: str, counter: list, stats: dict) -> str:
    span = caption_span(body)
    if not span:
        return body
    k, end = span
    cap = body[k:end]
    if "\\label" not in cap and "\\label" not in body:
        counter[0] += 1
        cap = cap + f"\\label{{{'tab' if env == 'table' else 'fig'}:{stem}-{counter[0]}}}"
        stats["labels"] += 1
    if env == "table":
        tab = body.find("\\begin{tabular")
        if tab >= 0 and k > tab:
            rest = body[:k].rstrip() + body[end:]
            tab = rest.find("\\begin{tabular")
            # put the caption after \centering / size commands, right before the tabular
            body = rest[:tab] + cap + "\n" + rest[tab:]
            stats["moved"] += 1
            return body
    return body[:k] + cap + body[end:]


def conform(text: str, stem: str, stats: dict) -> str:
    counter = [0]
    out, pos = [], 0
    for m in re.finditer(r"\\begin\{(figure|table)\}(\[[^\]]*\])?", text):
        env = m.group(1)
        start = m.end()
        close = text.find(f"\\end{{{env}}}", start)
        if close < 0 or start < pos:
            continue
        out.append(text[pos:start])
        out.append(fix_float(env, text[start:close], stem, counter, stats))
        pos = close
    out.append(text[pos:])
    return "".join(out)


def main() -> None:
    apply = "--apply" in sys.argv
    stats = {"moved": 0, "labels": 0}
    for p in files():
        raw = p.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        stem = re.sub(r"[^a-z0-9]+", "", p.stem.split("_")[0].lower()) if p.parent.name in ("winners", "others") else re.sub(r"[^a-z0-9]+", "", p.stem.lower())
        if p.parent.name in ("winners", "others"):
            stem = ("w" if p.parent.name == "winners" else "o") + stem
        new = conform(text, stem, stats)
        if apply and new != text:
            with open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(new.replace("\n", "\r\n") if crlf else new)
    print(stats)


if __name__ == "__main__":
    main()
