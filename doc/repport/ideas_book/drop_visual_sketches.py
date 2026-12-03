"""Remove the "Visual" schematic section from every winner's detail file (owner, 2026-12-03: "horrible visual, it
explains nothing", "meaningless"). The sketches were boxes and arrows, not pictures of the method; real screenshots
replace them where a run saved some (a later pass). Idempotent.

Run from this folder: python drop_visual_sketches.py
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    n = 0
    for f in sorted((HERE / "winners").glob("**/*.tex")):
        s = f.read_text(encoding="utf-8")
        pieces = re.split(r"(?m)^(?=[ \t]*\\subsection\*\{)", s)
        keep = [p for p in pieces if not re.match(r"[ \t]*\\subsection\*\{Visual\}", p)]
        if len(keep) != len(pieces):
            with open(f, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("".join(keep))
            n += 1
    print("Visual sections removed from", n, "files")


if __name__ == "__main__":
    main()
