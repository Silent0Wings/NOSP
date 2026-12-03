"""Put \\input{plain/<id>.tex} right after the \\ideaheader of each winner chapter (owner, 2026-12-03: "In plain words").

Run from this folder: python insert_plain.py   (idempotent: a chapter that already has the line is left alone)
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def header_end(s: str) -> int:
    i = s.index("\\ideaheader")
    j = i + len("\\ideaheader")
    for _ in range(8):  # eight brace arguments
        while s[j] in " \n\r\t":
            j += 1
        assert s[j] == "{", s[j:j + 40]
        depth = 0
        while True:
            c = s[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1
    return j


def main() -> None:
    done = missing = 0
    for f in sorted((HERE / "winners").glob("[0-9]*.tex")):
        pid = re.match(r"(\d+)_", f.name).group(1)
        box = HERE / "plain" / f"{pid}.tex"
        if not box.exists():
            print("no box", f.name)
            missing += 1
            continue
        s = f.read_text(encoding="utf-8")
        line = f"\\input{{plain/{pid}.tex}}"
        if line in s:
            continue
        k = header_end(s)
        s = s[:k] + "\n" + line + "\n" + s[k:]
        with open(f, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(s)
        done += 1
    print("inserted", done, "missing", missing)


if __name__ == "__main__":
    main()
