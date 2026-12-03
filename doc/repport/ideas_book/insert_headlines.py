"""Put \\nextheadline{...} just before each winner's \\ideaheader (owner, 2026-12-03: a Main result row in the header).

Each line is the first clause of the checked "What it gave" sentence in plain/<id>.tex (decisions 460 to 462).
Run from this folder: python insert_headlines.py   (replaces an existing \\nextheadline line, so it is safe to rerun)
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
P = r"\,\%"
HEAD = {
    "09": f"6 to 7{P} cheaper trees than the simple split rule (counted)",
    "59": f"repeat of 09: 6 to 7{P} cheaper again; it held",
    "14": f"another structure is best on 40{P} of views (a measurement)",
    "47": f"about 2{P} cheaper than the simple split rule; about 1{P} dearer than SAH",
    "61": "repeat of 47 on more views; it held",
    "56": f"0.2 to 0.5{P} cheaper than SAH (counted)",
    "62": "repeat of 56 on new rays; it held",
    "75": f"up to 11.5{P} cheaper than the plain bvh-index tree; 1.5 to 15.5{P} vs the default SAH tree (counted)",
    "81": f"up to 11.5{P} faster than its own library's single tree; 1.4 to 86.7{P} vs the default SAH tree",
    "191": f"repeat of 81 in Turbo: up to 11.5{P} faster than its library's tree; it held",
    "157": f"0.9{P} cheaper than AA-SAH, an axis-aligned SAH split search (counted)",
    "125": f"13 to 25{P} faster than the whole-mesh draw",
    "145": f"16 to 29{P} faster than the whole-mesh draw",
    "147": f"18 to 33{P} faster than the whole-mesh draw",
    "149": f"37 to 52{P} faster than the whole-mesh draw",
    "160": f"15 to 45{P} faster than the whole-mesh draw; slower than 149's table",
    "165": f"40 to 52{P} faster than the whole-mesh draw; 12 to 31{P} faster than 160",
    "180": f"12 to 30{P} faster than winner 160",
    "146": f"49 to 55{P} faster than checking every part (an untuned check)",
    "162": f"33 to 46{P} faster than a tuned check (shadow step)",
    "164": f"42 to 44{P} faster than rebuilding the light lists",
    "168": f"17.6{P} faster than per-object frustum culling",
    "169": f"shadow step 27 to 29{P} faster than drawing every part",
    "171": f"31 to 33{P} faster than per-object frustum culling",
    "174": f"10 to 24{P} faster than per-object frustum culling",
    "175": f"whole lit frame about 30{P} faster than the plain pipeline",
    "209": f"frames 81 to 87{P} shorter than draw-everything",
    "211": f"average frame about 65{P} shorter; the typical frame tied",
    "212": f"average frame 61 to 67{P} shorter than live frustum culling",
    "213": f"average frame 50 to 59{P} shorter than live frustum culling (mixed scenes)",
    "183": f"17 to 24{P} faster than the whole-mesh draw",
    "190": f"repeat of 183 in Turbo: 14 to 22{P} faster; it held",
    "205": f"updates 60{P} faster than the usual engine rule",
    "222": "as fast as 183 on 4 of 5 statues, from a file 345 times smaller",
    "223": f"shadow pass 3 to 13{P} faster",
    "220": f"25 to 32{P} faster at near-identical pictures",
    "231": f"2 to 3{P} faster than the best fixed setting",
    "232": f"4 to 7{P} faster than the best fixed setting",
    "238": f"4 to 7{P} faster at a 28\\,dB quality floor",
}


def main() -> None:
    n = 0
    for f in sorted((HERE / "winners").glob("[0-9]*.tex")):
        pid = re.match(r"(\d+)_", f.name).group(1)
        text = HEAD[pid]
        s = f.read_text(encoding="utf-8")
        s = re.sub(r"\\nextheadline\{[^\n]*\}\n", "", s)
        i = s.index("\\ideaheader")
        s = s[:i] + "\\nextheadline{" + text + "}\n" + s[i:]
        with open(f, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(s)
        n += 1
    print("headlines", n, "of", len(HEAD))


if __name__ == "__main__":
    main()
