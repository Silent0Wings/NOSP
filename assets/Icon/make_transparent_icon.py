"""icon.png has an opaque white background. Write icon_transparent.png: the white that touches the image border becomes
transparent, with a soft edge (owner, 2026-11-23: the white showed on the dark site). Run: python make_transparent_icon.py"""
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
im = np.asarray(Image.open(HERE / 'icon.png').convert('RGBA')).astype(np.float32)
h, w = im.shape[:2]
rgb = im[..., :3]
whiteness = rgb.min(axis=2)              # 255 = pure white
bg = np.zeros((h, w), bool)
q = deque((y, x) for y in range(h) for x in (0, w - 1)) + deque((y, x) for x in range(w) for y in (0, h - 1))
seen = np.zeros((h, w), bool)
for y, x in q:
    seen[y, x] = True
while q:
    y, x = q.popleft()
    if whiteness[y, x] < 200:            # stop at the drawing
        continue
    bg[y, x] = True
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ny, nx = y + dy, x + dx
        if 0 <= ny < h and 0 <= nx < w and not seen[ny, nx]:
            seen[ny, nx] = True
            q.append((ny, nx))
# white pockets enclosed by the orbit loops do not touch the border: clear every near-pure, neutral white pixel too
# (the drawing's glows are cyan or blue, never neutral white)
neutral_white = (whiteness >= 236) & ((rgb.max(axis=2) - rgb.min(axis=2)) <= 14)
bg |= neutral_white
alpha = np.where(bg, 0.0, 255.0)
# soft edge: drawing pixels next to the background keep an alpha that falls as they get whiter
edge = ~bg & (np.roll(bg, 1, 0) | np.roll(bg, -1, 0) | np.roll(bg, 1, 1) | np.roll(bg, -1, 1))
soft = np.clip((255.0 - whiteness) / (255.0 - 120.0), 0.0, 1.0) * 255.0
alpha = np.where(edge, np.minimum(alpha, soft), alpha)
# un-mix the white from half-transparent edge pixels
a = np.maximum(alpha / 255.0, 1e-3)[..., None]
rgb = np.where(edge[..., None], np.clip((rgb - 255.0 * (1 - a)) / a, 0, 255), rgb)
out = np.dstack([rgb, alpha]).astype(np.uint8)
Image.fromarray(out, 'RGBA').save(HERE / 'icon_transparent.png', optimize=True)
print('background pixels made transparent:', int(bg.sum()), 'of', h * w)
