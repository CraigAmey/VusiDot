#!/usr/bin/env python3
"""
make_relief.py - build the height maps ("relief") for the two faces of the gold coin.

A height map is a greyscale picture where brightness means height: 0 = the flat field of the coin,
1 = the top of the raised rim. The renderers turn it into surface normals and light it as gold.

  front  the Vusi Dot logo, raised with a rounded bevel
  back   the Ploutos icon (ploutos_icon.png), layered: temple at full height, the medallion ring and
         laurel slightly lower, the medallion's centre and the pediment's triangles recessed
  both   a raised rim and a ring of beads, like a minted coin, and a slightly dished field (it rises
         towards the rim, so its mirror reflections shade across the face)

Besides height, each texel records its finish: "frost" = 1 for the matte, frosted design (and the beads),
0 for the mirror-polished field and rim - the classic proof-coin look.

Outputs (run this whenever the artwork or the settings below change):
  relief_front.png, relief_back.png   2048 px: 16-bit height in red (high byte) + green (low byte),
                                      frost in blue. Used by the video renderer.
  coin_reliefs.js                     1024 px versions as data URLs, for the browser preview (which can
                                      then read their pixels when opened straight from disk)

Needs: numpy, scipy, pillow.
"""
import base64
import io
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
TS = 2048                      # texture size; the coin face (radius 1) spans the whole texture
PREVIEW_TS = 1024              # smaller copy for the browser preview
SS = 2                         # supersampling for drawn shapes

# Coin furniture (fractions of the face radius)
RIM_IN, RIM_OUT, RIM_H = 0.915, 0.985, 0.9
DISH = 0.22                    # the field rises this much from centre to rim
ART_H = 0.6                    # height of the artwork's top above the field
BEAD_R, BEAD_SIZE, BEAD_COUNT, BEAD_H = 0.875, 0.013, 72, 0.55

# Vusi Dot logo, normalised to the circle it was drawn in (same numbers as the other projects)
LOGO_BAR = (-0.175, -0.154, -0.036, 0.175, 0.19)        # x1, y1, x2, y2, width
LOGO_RING = (0.2, -0.179, 0.074, 0.045)                 # cx, cy, r, width
LOGO_SCALE = 1.45                                       # logo units -> face radii
LOGO_BEVEL = 0.035                                      # bevel width, face radii

# Ploutos icon placement: the temple (x 215..1030 px of the 1254 px icon) spans this many face radii
ICON_TEMPLE_PX = (215, 1030)
ICON_WIDTH = 1.30
ICON_CENTRE_PX = (622, 645)
MEDALLION_PX, MEDALLION_R_PX = (625, 445), 132


def face_grid(n):
    """Face coordinates (x right, y down) of every texel centre; radius 1 = edge of the face."""
    c = (np.arange(n) + 0.5) / n * 2 - 1
    return np.meshgrid(c, c)


def coin_furniture():
    """Raised rim with bevelled edges, plus a ring of domed beads."""
    X, Y = face_grid(TS)
    r = np.hypot(X, Y)
    bev = 0.012
    rim = RIM_H * np.clip((r - RIM_IN) / bev, 0, 1) * np.clip((RIM_OUT + 0.012 - r) / bev, 0, 1)
    th = np.arctan2(Y, X)
    k = np.round(th / (2 * np.pi) * BEAD_COUNT)              # nearest bead
    bx, by = BEAD_R * np.cos(k * 2 * np.pi / BEAD_COUNT), BEAD_R * np.sin(k * 2 * np.pi / BEAD_COUNT)
    d = np.hypot(X - bx, Y - by) / BEAD_SIZE
    beads = BEAD_H * np.sqrt(np.clip(1 - d * d, 0, 1))      # little domes
    return np.maximum(rim, beads)


def bevelled(mask_hi, bevel_px):
    """A plateau with a rounded edge: height rises over `bevel_px` from the mask's outline inwards."""
    inside = ndimage.distance_transform_edt(mask_hi)
    m = np.clip(inside / (bevel_px * SS), 0, 1)
    h = np.sin(m * np.pi / 2)                                # quarter-round profile
    return np.asarray(Image.fromarray(h.astype(np.float32)).resize((TS, TS), Image.BILINEAR))


def front_relief():
    n = TS * SS
    img = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(img)
    to_px = lambda x, y: ((x * LOGO_SCALE + 1) / 2 * n, (y * LOGO_SCALE + 1) / 2 * n)
    x1, y1, x2, y2, w = LOGO_BAR
    wpx = w * LOGO_SCALE / 2 * n
    d.line([to_px(x1, y1), to_px(x2, y2)], fill=255, width=round(wpx))
    for x, y in ((x1, y1), (x2, y2)):                        # round caps
        cx, cy = to_px(x, y)
        d.ellipse([cx - wpx / 2, cy - wpx / 2, cx + wpx / 2, cy + wpx / 2], fill=255)
    cx, cy, rr, rw = LOGO_RING
    px, py = to_px(cx, cy)
    ro, ri = (rr + rw / 2) * LOGO_SCALE / 2 * n, (rr - rw / 2) * LOGO_SCALE / 2 * n
    d.ellipse([px - ro, py - ro, px + ro, py + ro], fill=255)
    d.ellipse([px - ri, py - ri, px + ri, py + ri], fill=0)
    mask = np.asarray(img) > 127
    return bevelled(mask, LOGO_BEVEL / 2 * TS)


def back_relief():
    """Ploutos icon -> layered heights, by colour: cream = 1, medallion ring/laurel = 0.75-0.9 by
    brightness, medallion centre ~0.45, the pediment's gold triangles 0.35, green background = 0."""
    icon = Image.open(os.path.join(HERE, "ploutos_icon.png")).convert("RGBA")
    a = np.asarray(icon).astype(float)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    # Gold = strongly warm pixels. Everything else is graded by brightness from the dark green background
    # (0) to the cream temple (1), so the artwork's anti-aliased edges become smooth slopes rather than
    # a yes/no test that flips from row to row and leaves ragged edges.
    gold = ((r - b) > 120) & (al >= 128)
    lum = 0.30 * r + 0.59 * g + 0.11 * b
    cream_level = np.clip((lum - 90) / (225 - 90), 0, 1) * (al / 255)
    H, W = r.shape
    yy, xx = np.mgrid[0:H, 0:W]
    in_medal = np.hypot(xx - MEDALLION_PX[0], yy - MEDALLION_PX[1]) < MEDALLION_R_PX
    bright = np.clip(((r + g) - 280) / (430 - 280), 0, 1)    # laurel and ring are the brightest gold
    level = cream_level.copy()
    level[gold & in_medal] = (0.42 + 0.45 * bright)[gold & in_medal]
    level[gold & ~in_medal] = 0.35
    level = ndimage.median_filter(level, size=3)              # remove the odd stray pixel
    # place the icon on the face
    px_per_face_r = (ICON_TEMPLE_PX[1] - ICON_TEMPLE_PX[0]) / ICON_WIDTH
    size = TS * SS
    scale = size / 2 / px_per_face_r                          # texture px per icon px
    lv = Image.fromarray(level.astype(np.float32)).resize((round(W * scale), round(H * scale)), Image.BILINEAR)
    canvas = Image.new("F", (size, size), 0.0)
    canvas.paste(lv, (round(size / 2 - ICON_CENTRE_PX[0] * scale), round(size / 2 - ICON_CENTRE_PX[1] * scale)))
    hi = np.asarray(canvas)
    hi = ndimage.gaussian_filter(hi, sigma=2.2 * SS)            # soften the steps into rounded bevels
    return np.asarray(Image.fromarray(hi.astype(np.float32)).resize((TS, TS), Image.BILINEAR))


def pack(h, frost, size):
    """Height 0..1 -> red (high byte) + green (low byte); frost 0..1 -> blue. Exact in both renderers."""
    if size != h.shape[0]:
        h = np.asarray(Image.fromarray(h.astype(np.float32)).resize((size, size), Image.BILINEAR))
        frost = np.asarray(Image.fromarray(frost.astype(np.float32)).resize((size, size), Image.BILINEAR))
    v = np.round(np.clip(h, 0, 1) * 65535).astype(np.uint32)
    rgb = np.zeros(h.shape + (3,), np.uint8)
    rgb[..., 0], rgb[..., 1] = v >> 8, v & 255
    rgb[..., 2] = np.round(np.clip(frost, 0, 1) * 255)
    return Image.fromarray(rgb, "RGB")


def main():
    furniture = coin_furniture()
    X, Y = face_grid(TS)
    r = np.hypot(X, Y)
    inside = r <= RIM_IN                                      # artwork stays inside the rim
    field = np.where(inside, DISH * (r / RIM_IN) ** 2, 0)     # dished field
    beads = furniture * (np.abs(r - BEAD_R) < BEAD_SIZE * 1.5)
    out = {}
    for name, art in (("front", front_relief()), ("back", back_relief())):
        art = np.where(inside, np.clip(art, 0, 1), 0)
        h = np.maximum(furniture, field + ART_H * art)
        frost = np.maximum(np.clip(art / 0.15, 0, 1), (beads > 0.05).astype(float))   # design + beads frosted
        pack(h, frost, TS).save(os.path.join(HERE, f"relief_{name}.png"), optimize=True)
        buf = io.BytesIO()
        pack(h, frost, PREVIEW_TS).save(buf, "PNG", optimize=True)
        out[name] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        print(f"relief_{name}.png written; preview copy {len(buf.getvalue()) // 1024} KB")
    with open(os.path.join(HERE, "coin_reliefs.js"), "w") as f:
        f.write("// Generated by make_relief.py - the coin's height maps as data URLs for the browser preview.\n")
        f.write(f'const RELIEFS = {{\n  "front": "{out["front"]}",\n  "back": "{out["back"]}"\n}};\n')
    print("coin_reliefs.js written")


if __name__ == "__main__":
    main()
