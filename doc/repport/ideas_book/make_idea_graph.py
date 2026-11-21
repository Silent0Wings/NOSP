"""Draw the graph of all NOSP ideas for the ideas book (owner, 2026-11-21).

    python doc/repport/ideas_book/make_idea_graph.py

Reads doc/ideas/lineage.json (parents, builds_on, status) and doc/ideas/catalog.json (families, graduated)
and writes doc/repport/ideas_book/figures/idea_graph.pdf and .png.

Layout: one horizontal lane per family, ideas placed left to right by idea number (the order they were
proposed). Solid arrows: "variant of" (the idea's main parent); faint dashed arrows: "builds on" (other
earlier ideas it reuses). Colour: gold star = winner (graduated), red = failed its gate, grey = everything else
(passed but not graduated, at rest, blocked, incomplete, not run, invalid). Nothing is estimated: every
node and edge comes from the two files.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "figures"

# Decisions that override a run file's status word (owner_decisions item 176: idea 167's pass is INVALID).
STATUS_OVERRIDE = {"167_scene_visibility_caches": "INVALID"}


def main() -> None:
    lineage = json.loads((REPO / "doc/ideas/lineage.json").read_text(encoding="utf-8"))
    catalog = json.loads((REPO / "doc/ideas/catalog.json").read_text(encoding="utf-8"))
    families = [f["id"] for f in catalog["families"]]
    titles = {f["id"]: f["title"] for f in catalog["families"]}
    winners = {i["id"] for i in catalog["ideas"] if i.get("graduated")}

    nodes = {n["id"]: n for n in lineage["nodes"]}
    lane = {f: k for k, f in enumerate(families)}
    pos = {}
    for nid, n in nodes.items():
        pos[nid] = (n["number"], -lane.get(n["family"], len(families)))

    def colour(nid: str) -> str:
        if nid in winners:
            return "#2E7D32"
        status = STATUS_OVERRIDE.get(nid, nodes[nid].get("status") or "")
        return "#C62828" if status.upper().startswith("FAIL") else "#9E9E9E"

    fig, ax = plt.subplots(figsize=(22, 9))
    for nid, n in nodes.items():
        x1, y1 = pos[nid]
        for b in n.get("builds_on") or []:
            if b in pos:
                x0, y0 = pos[b]
                ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                            arrowprops=dict(arrowstyle="-", color="#90A4AE", lw=0.5, ls=(0, (2, 3)), alpha=0.6,
                                            connectionstyle="arc3,rad=0.15"))
        p = n.get("parent")
        if p and p in pos:
            x0, y0 = pos[p]
            ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                        arrowprops=dict(arrowstyle="-|>", color="#37474F", lw=0.9, mutation_scale=7,
                                        connectionstyle="arc3,rad=0.2", shrinkA=4, shrinkB=4))
    for nid in nodes:
        x, y = pos[nid]
        win = nid in winners
        if win:
            ax.scatter([x], [y], s=420, marker="*", c="#FFC107", edgecolors="black", linewidths=1.0, zorder=5)
        else:
            ax.scatter([x], [y], s=60, c=colour(nid), edgecolors="none", zorder=3)
        ax.text(x, y + (0.24 if win else 0.2), str(nodes[nid]["number"]), ha="center", va="bottom",
                fontsize=8 if win else 6.5, fontweight="bold" if win else "normal",
                color="#8D6E00" if win else "black", zorder=6)

    ax.set_yticks([-k for k in range(len(families))])
    ax.set_yticklabels([titles[f] for f in families], fontsize=9)
    ax.set_xlabel("idea number (the order ideas were proposed)")
    ax.set_xlim(-2, max(n["number"] for n in nodes.values()) + 3)
    ax.set_ylim(-len(families) + 0.4, 0.8)
    ax.grid(axis="y", color="#ECEFF1", lw=6, zorder=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    counts = {"win": sum(1 for n in nodes if n in winners),
              "fail": sum(1 for n in nodes if n not in winners and colour(n) == "#C62828")}
    counts["other"] = len(nodes) - counts["win"] - counts["fail"]
    legend = [Line2D([], [], marker="*", ls="", markersize=16, markerfacecolor="#FFC107", markeredgecolor="black",
                     label=f"winner ({counts['win']})"),
              Line2D([], [], marker="o", ls="", markersize=8, markerfacecolor="#C62828", markeredgecolor="none",
                     label=f"failed its gate ({counts['fail']})"),
              Line2D([], [], marker="o", ls="", markersize=8, markerfacecolor="#9E9E9E", markeredgecolor="none",
                     label=f"other: passed not graduated, at rest, blocked, not run, invalid ({counts['other']})"),
              Line2D([], [], color="#37474F", lw=1, label="variant of (main parent)"),
              Line2D([], [], color="#90A4AE", lw=1, ls=(0, (2, 3)), label="builds on")]
    ax.legend(handles=legend, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=5, frameon=False, fontsize=9)
    ax.set_title(f"NOSP: {len(nodes)} ideas, {lineage['counts']['roots']} roots, "
                 f"{lineage['counts']['variant_edges']} variant edges, {lineage['counts']['builds_on_edges']} builds-on edges",
                 fontsize=12)
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "idea_graph.pdf")
    fig.savefig(OUT / "idea_graph.png", dpi=110)
    print(OUT / "idea_graph.pdf", counts)


if __name__ == "__main__":
    main()
