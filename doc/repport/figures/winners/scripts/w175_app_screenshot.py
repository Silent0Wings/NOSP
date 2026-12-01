"""Real picture for winner 175: one app screenshot of the chosen method in a
shaded frame (debug view of the scene, shadows from the sun map).

Source (read only, no re-render):
- .ignore/package/smoke_stage/feature_175.png (screenshot, 1280 x 720).
  The overlay text in that picture reads: scene 510, camera recorded path
  mix_1, frame 60 of 500; kept 6 of 10 objects in the chosen pass; the record
  lines it quotes are "12 to 15 % faster than 169 alone (items 219, 221)" and
  "30 % faster than the plain pipeline (27 % at the careful end)".
  The live comparison numbers in the overlay are shown as "warming up" and are
  illustrative only; the recorded numbers are in
  playground/_output/175_scene_combined/full/06_summary/gate_summary.md.
Output: doc/repport/figures/winners/w175_app_screenshot.png
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.image as mpimg  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / ".ignore" / "package" / "smoke_stage" / "feature_175.png"
OUT = Path(__file__).resolve().parents[1] / "w175_app_screenshot.png"

TEXT = "#1F2937"
GREY_DARK = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "text.color": TEXT})

img = mpimg.imread(SRC)

fig, ax = plt.subplots(figsize=(7.0, 4.0))
ax.imshow(img)
ax.set_axis_off()
ax.set_title("App screenshot of 175 in one shaded frame (real render, not a plot)",
             loc="left", fontsize=8.5, fontweight="bold")
fig.text(0.01, 0.01,
         "Debug view: shadows come from the sun map. Source: .ignore/package/smoke_stage/feature_175.png. "
         "Overlay numbers are live and illustrative; recorded numbers are in the gate summary.",
         fontsize=5.8, color=GREY_DARK, ha="left", va="bottom")

fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print(f"wrote {OUT}")
