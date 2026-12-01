"""Real pictures for winner 222: the atlas field and the sine field on four statues, one fresh view, seed 1337.

Writes ../w222_real_pictures.png (300 dpi, white background). Takes no arguments.
The pictures are the run screenshots the record already holds; nothing is re-rendered. The armadillo pair is
left out because the section shows it already (fig:w222-2).

Sources (read only):
  winning_ideas/_output/222_sine_field_small_file/full/06_shots/shots/<statue>_seed1337_field_v0.png  (atlas field)
  winning_ideas/_output/222_sine_field_small_file/full/06_shots/shots/<statue>_seed1337_sine_v0.png   (sine field)
  winning_ideas/_output/222_sine_field_small_file/full/06_shots/logs/shots_<statue>_seed1337.log      (run log)
  winning_ideas/222_sine_field_small_file/GRADUATION.md                                              (screenshots read)
The record's count of differing pixels is in doc/ideas/catalog.json (entry 222_sine_field_small_file); it is not
drawn here.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.image import imread  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SHOTS = os.path.join(ROOT, "winning_ideas", "_output", "222_sine_field_small_file", "full", "06_shots", "shots")
OUT = os.path.normpath(os.path.join(HERE, "..", "w222_real_pictures.png"))

DARK = "#1F2937"
SLATE = "#475569"
ORANGE = "#E8701A"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

STATUES = [
    ("dragon_res1", "Stanford dragon"),
    ("happy_buddha", "Happy Buddha"),
    ("lucy_2m5", "Lucy"),
    ("thai_statue_2m5", "Thai Statue"),
]
ARMS = [("field", "atlas field (winner 183)"), ("sine", "sine field (idea 222)")]

fig, axes = plt.subplots(2, 4, figsize=(7.0, 4.1), gridspec_kw={"wspace": 0.04, "hspace": 0.16})
for c, (stem, title) in enumerate(STATUES):
    axes[0, c].set_title(title, fontsize=7.6, color=DARK, pad=3)
    for r, (arm, _) in enumerate(ARMS):
        path = os.path.join(SHOTS, f"{stem}_seed1337_{arm}_v0.png")
        ax = axes[r, c]
        ax.imshow(imread(path))
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#94A3B8")
            s.set_linewidth(0.6)
for r, (_, label) in enumerate(ARMS):
    axes[r, 0].set_ylabel(label, fontsize=7.2, color=DARK if r == 1 else SLATE)
    axes[r, 0].yaxis.set_visible(True)
fig.text(0.5, 0.005, "Run pictures, seed 1337, fresh view v0. Rows: atlas field, then sine field.",
         ha="center", va="bottom", fontsize=6.8, color=SLATE)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
