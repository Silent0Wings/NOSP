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


# boxes (fractions of the picture) painted white: a cut word and the next panel's arrow, read on the contact sheet
WHITE_OUT = {"162": [(0.94, 0.0, 1.0, 0.16), (0.96, 0.8, 1.0, 1.0)]}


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
    """The whole picture of one strip panel, never cut (owner, 2026-12-03: "clipped ... scale it down a bit").

    Rows with content inside the panel are grouped into blocks split by blank bands; the tallest block is the picture
    (the title above and the text lines below are shorter). The crop is that block's full extent plus a white margin.
    """
    im = Image.open(strip_png(pid)).convert("RGB")
    w, h = im.size
    pw = w / count
    x0 = int(pw * (panel - 1) + pw * 0.025)
    x1 = int(pw * panel - pw * 0.025)
    y0, y1 = int(h * 0.07), int(h * 0.80)
    area = im.crop((x0, y0, x1, y1))
    lum = area.convert("L")
    aw, ah = area.size
    px = lum.load()
    rows = [any(px[x, y] < 225 for x in range(0, aw, 2)) for y in range(ah)]
    gap = max(4, int(h * 0.008))
    blocks, start, blank = [], None, 0
    for y, r in enumerate(rows + [False] * (gap + 1)):
        if r:
            if start is None:
                start = y
            blank = 0
            end = y
        elif start is not None:
            blank += 1
            if blank > gap:
                blocks.append((start, end))
                start, blank = None, 0
    top, bot = max(blocks, key=lambda b: b[1] - b[0])
    band = area.crop((0, top, aw, bot + 1))
    # columns: drop narrow pieces (the panel's edge line, the arrow to the next panel, a sliver of the next panel)
    bl = band.convert("L").load()
    bw, bh = band.size
    cols = [any(bl[x, y] < 225 for y in range(0, bh, 2)) for x in range(bw)]
    cgap = max(6, int(bw * 0.012))
    cblocks, start, blank = [], None, 0
    for x, c in enumerate(cols + [False] * (cgap + 1)):
        if c:
            if start is None:
                start = x
            blank = 0
            cend = x
        elif start is not None:
            blank += 1
            if blank > cgap:
                cblocks.append((start, cend))
                start, blank = None, 0
    wide = [b for b in cblocks if b[1] - b[0] >= bw * 0.06] or cblocks
    band = band.crop((wide[0][0], 0, wide[-1][1] + 1, bh))
    for fx0, fy0, fx1, fy1 in WHITE_OUT.get(pid, []):  # stray marks too close to the picture to split off
        band.paste("white", (int(band.width * fx0), int(band.height * fy0), int(band.width * fx1), int(band.height * fy1)))
    g = band.convert("L").point(lambda v: 255 if v < 225 else 0)
    bb = g.getbbox() or (0, 0, band.width, band.height)
    pic = band.crop(bb)
    m = max(10, int(0.04 * max(pic.size)))
    out = Image.new("RGB", (pic.width + 2 * m, pic.height + 2 * m), "white")
    out.paste(pic, (m, m))
    return out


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
