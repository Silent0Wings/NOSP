"""Render each runnable winner's mechanism diagram (from the ideas book) to a PNG the app shows for 2 seconds
(owner, 2026-11-21). Writes assets/ideas/<id>_mechanism.png.

    python doc/repport/ideas_book/make_app_diagrams.py
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import fitz  # PyMuPDF

BOOK = Path(__file__).resolve().parent
REPO = BOOK.parents[2]
OUT = REPO / "assets" / "ideas"
BS = chr(92)
WINNERS = {"168": "168_scene_stored_tables", "171": "171_scene_visibility_caches_fixed",
           "169": "169_scene_shadow_tables", "175": "175_scene_combined", "174": "174_scene_table_gpu_bins_pass",
           # batch 2 (2026-11-21)
           "145": "145_table_vs_live_occlusion",
           "149": "149_gpu_resident_visibility",
           "125": "125_occlusion_live_cache_rebuilt",
           "146": "146_shadow_caster_table_frustum",
           "164": "164_tiled_lights_wide_pose_table",
           "09": "09_recursive_node_wise_predictor",
           "47": "47_hybrid_global_local_split",
           "56": "56_classifier_vs_sah",
           "75": "75_root_split_bvh_index",
           "157": "157_grid_classifier_offset_bins",
           "14": "14_per_view_structure_selection",
           }
PLAIN = (BS + "begin{tikzpicture}[node distance=6mm and 10mm]\n"
         "  " + BS + "node[nosp/data] (in) {camera};\n"
         "  " + BS + "node[nosp/cpu, right=of in] (f) {each object:" + BS + BS + "box in the view?};\n"
         "  " + BS + "node[nosp/gpu, right=of f] (d) {draw every part" + BS + BS + "of the kept objects};\n"
         "  " + BS + "draw[nosp/arrow] (in) -- (f); " + BS + "draw[nosp/arrow] (f) -- (d);\n" + BS + "end{tikzpicture}")


def styles() -> str:
    pre = (BOOK / "preamble.tex").read_text(encoding="utf-8")
    a = pre.index(BS + "definecolor{nospWin}")
    b = pre.index("% Verdict tags")
    return pre[a:b]


def mechanism(tex: str) -> str:
    k = tex.index(BS + "subsection*{Mechanism}")
    a = tex.index(BS + "begin{tikzpicture}", k)
    b = tex.index(BS + "end{tikzpicture}", a) + len(BS + "end{tikzpicture}")
    return tex[a:b]


def render(name: str, title: str, pic: str) -> Path:
    doc = (BS + "documentclass[border=10pt]{standalone}\n" + BS + "usepackage[T1]{fontenc}\n" + BS + "usepackage{lmodern}\n"
           + BS + "usepackage{xcolor}\n" + BS + "usepackage{amsmath}\n" + BS + "usepackage{tikz}\n"
           + BS + "usetikzlibrary{arrows.meta,positioning,shapes.geometric,shapes.misc,fit,calc,backgrounds}\n"
           + styles() + BS + "begin{document}\n" + BS + "begin{tabular}{c}" + BS + "textbf{" + BS + "large " + title + "}"
           + BS + BS + "[6pt]\n" + pic + "\n" + BS + "end{tabular}\n" + BS + "end{document}\n")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "d.tex"
        src.write_text(doc, encoding="utf-8")
        subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "d.tex"], cwd=tmp, check=True,
                       capture_output=True)
        out = OUT / f"{name}_mechanism.png"
        with fitz.open(Path(tmp) / "d.pdf") as pdf:
            pdf[0].get_pixmap(dpi=200, alpha=False).save(out)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print(render("plain", "Plain pipeline (the baseline)", PLAIN))
    for short, idea in WINNERS.items():
        tex = (BOOK / "winners" / f"{idea}.tex").read_text(encoding="utf-8")
        print(render(short, f"Idea {short}: how it works", mechanism(tex)))


if __name__ == "__main__":
    main()
