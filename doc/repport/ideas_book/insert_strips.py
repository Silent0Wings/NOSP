"""Put each winner's step-by-step strip (figures/winners/w<id>_steps.png) at the top of its "How it works" section, on a
landscape page, and drop the old "Visual" sketch from its appendix page (owner, 2026-12-03: "make all 38").

A chapter with no "How it works" section gets one, just before "Test gate". Captions come from strip_captions.json
({id: caption text}); a missing caption falls back to a plain one. Idempotent: a chapter that already has its strip is
left alone (its caption is refreshed).

Run from this folder: python insert_strips.py
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIG = HERE.parents[0] / "figures" / "winners"


def block(pid: str, caption: str, png: str) -> str:
    n = int(pid)
    return ("\\Cref{fig:w%s-steps} shows the method step by step on real data from its run.\n"
            "\\begin{sidewaysfigure}\\centering\n"
            "\\includegraphics[width=\\linewidth,height=0.85\\textheight,keepaspectratio]{figures/winners/%s}\n"
            "\\caption{%s}\\label{fig:w%s-steps}\n"
            "\\end{sidewaysfigure}\n\n") % (pid, png, caption, pid) if n >= 0 else ""


def main() -> None:
    caps = {}
    cj = HERE / "strip_captions.json"
    if cj.exists():
        caps = json.loads(cj.read_text(encoding="utf-8"))
    placed, dropped, refreshed = [], 0, []
    for f in sorted((HERE / "winners").glob("[0-9]*_*.tex")):
        pid = f.name.split("_")[0]
        png = next((n for n in (f"w{pid}_steps.png", f"w{int(pid):03d}_steps.png") if (FIG / n).exists()), None)
        if png is None:
            continue
        cap = caps.get(pid, f"{pid} step by step on real data from its run. The panels name their data; the source "
                            f"line in the figure lists every file and says what is schematic.")
        s = f.read_text(encoding="utf-8")
        if f"fig:w{pid}-steps" in s:
            new = re.sub(r"\\caption\{[^\n]*\}\\label\{fig:w%s-steps\}" % pid,
                         lambda _m: "\\caption{%s}\\label{fig:w%s-steps}" % (cap, pid), s, count=1)
            if new != s:
                refreshed.append(pid)
                s = new
        else:
            head = "\\subsection*{How it works}\n"
            if head in s:
                s = s.replace(head, head + block(pid, cap, png), 1)
            else:
                k = s.index("\\subsection*{Test gate}")
                s = s[:k] + head + block(pid, cap, png) + s[k:]
            placed.append(pid)
        with open(f, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(s)
        d = HERE / "winners" / "detail" / f"{pid}.tex"
        if d.exists():
            t = d.read_text(encoding="utf-8")
            pieces = re.split(r"(?m)^(?=[ \t]*\\subsection\*\{)", t)
            keep = [p for p in pieces if not re.match(r"[ \t]*\\subsection\*\{Visual\}", p)]
            if len(keep) != len(pieces):
                with open(d, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write("".join(keep))
                dropped += 1
    print("placed", placed, "refreshed", refreshed, "visual sketches dropped", dropped)


if __name__ == "__main__":
    main()
