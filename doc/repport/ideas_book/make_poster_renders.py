"""Write assets/renders/<id>.jpg, the "real example" picture of every winner's poster (owner, 2026-12-03).

Two sources, chosen by reading every candidate:
- APP: a clean app screenshot taken with --gui-smoke-clean (and --gui-smoke-debug where the debug colours show the kept
  and skipped parts), from assets/renders/candidates/<id>_<mode>.png, cropped to the scene.
- STRIP: where the app picture is too small, faint or unclear, the result panel of the winner's own step-by-step strip
  (figures/winners/w<id>_steps.png): the real mesh drawn from the recorded data, labelled as such on the poster.
Repeats and variants without their own app scene use their parent's picture (labelled on the poster).
Run: <venv python> make_poster_renders.py
"""
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
CAND = HERE / "assets" / "renders" / "candidates"
OUT = HERE / "assets" / "renders"
FIG = HERE.parents[0] / "figures" / "winners"

APP = {"168": "debug", "171": "debug", "174": "debug", "169": "debug", "146": "debug", "175": "clean",
       "183": "clean", "212": "clean", "213": "clean", "220": "clean", "222": "clean", "223": "clean",
       "231": "clean", "232": "clean", "238": "clean", "164": "debug"}
PARENT_APP = {"209": ("212", "clean"), "211": ("212", "clean")}
# strip panel to cut (1-based) and the strip's panel count
STRIP = {"09": (3, 4), "14": (1, 4), "47": (2, 4), "56": (3, 4), "75": (1, 4), "157": (1, 4), "125": (4, 4),
         "145": (4, 4), "147": (3, 4), "149": (4, 4), "160": (4, 4), "165": (4, 4), "180": (4, 4), "205": (1, 4),
         "59": (3, 5), "61": (3, 5), "62": (3, 5), "81": (1, 4), "191": (1, 4), "162": (4, 5),
         "190": (3, 4)}


def strip_png(pid):
    for n in (f"w{pid}_steps.png", f"w{int(pid):03d}_steps.png"):
        if (FIG / n).exists():
            return FIG / n
    raise FileNotFoundError(pid)


def crop_app(pid, mode):
    im = Image.open(CAND / f"{pid}_{mode}.png").convert("RGB")
    w, h = im.size
    box = im.crop((0, 0, w, int(h * 0.95)))  # drop the bottom "CHOSEN" line
    # trim the dark border around the scene
    g = box.convert("L").point(lambda v: 255 if v > 40 else 0)
    bb = g.getbbox()
    if bb:
        pad = 12
        bb = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(box.width, bb[2] + pad), min(box.height, bb[3] + pad))
        box = box.crop(bb)
    return box


def crop_strip(pid, panel, count):
    im = Image.open(strip_png(pid)).convert("RGB")
    w, h = im.size
    pw = w / count
    x0, x1 = int(pw * (panel - 1)) + 10, int(pw * panel) - 10
    box = im.crop((x0 + int(pw * 0.03), int(h * 0.13), x1 - int(pw * 0.03), int(h * 0.42)))
    g = box.convert("L").point(lambda v: 255 if v < 235 else 0)
    bb = g.getbbox()
    return box.crop(bb) if bb else box


def main():
    done = []
    for pid, mode in APP.items():
        crop_app(pid, mode).save(OUT / f"{pid}.jpg", quality=90)
        done.append(pid)
    for pid, (src, mode) in PARENT_APP.items():
        crop_app(src, mode).save(OUT / f"{pid}.jpg", quality=90)
        done.append(pid)
    for pid, (panel, count) in STRIP.items():
        crop_strip(pid, panel, count).save(OUT / f"{pid}.jpg", quality=90)
        done.append(pid)
    print(len(done), "renders written")


if __name__ == "__main__":
    main()
