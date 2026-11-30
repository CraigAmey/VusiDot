#!/usr/bin/env python3
"""
render_tach.py - render the tachometer animation described in tach_spec.js.

Mirrors the browser preview (tach.html) section by section, with the same function names, so a change in
one is easy to carry across to the other.

Examples
  python render_tach.py                          480x480, 60 fps  -> tach_480.mp4
  python render_tach.py --size 1080              1080x1080        -> tach_1080.mp4
  python render_tach.py --frame 3.55 --size 1080 one PNG at t = 3.55 s (the 8000 rpm peak)
  python render_tach.py --frame 3.55 --debug     same, with the rpm printed on it

Needs: skia-python, numpy, and ffmpeg on the PATH (for video).
"""
import argparse
import json
import math
import os
import subprocess
import sys

import numpy as np
import skia

HERE = os.path.dirname(os.path.abspath(__file__))
DEG = math.pi / 180
SPEC = None
SRC, PLUS = skia.BlendMode.kSrcOver, skia.BlendMode.kPlus


def load_spec(path):
    """tach_spec.js is '// comment' lines plus 'const SPEC = { strict JSON };'."""
    text = "".join(ln for ln in open(path, encoding="utf-8") if not ln.lstrip().startswith("//"))
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def color(c, a=1.0):
    return skia.Color4f(c[0] / 255, c[1] / 255, c[2] / 255, clamp(a))


def hexcol(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def fill(c, a=1.0, blend=SRC):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style, BlendMode=blend)
    p.setColor4f(color(c, a))
    return p


def stroke(c, width, a=1.0, cap=skia.Paint.kButt_Cap, blend=SRC):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width, StrokeCap=cap, BlendMode=blend)
    p.setColor4f(color(c, a))
    return p


def pt(deg, r):
    """Gauge angle (deg clockwise from 12 o'clock) + radius -> screen position."""
    return math.sin(deg * DEG) * r, -math.cos(deg * DEG) * r


def rng(seed):
    """mulberry32 - bit-for-bit the same sequence as rng() in the browser preview."""
    state = [seed & 0xFFFFFFFF]

    def nxt():
        s = (state[0] + 0x6D2B79F5) & 0xFFFFFFFF
        state[0] = s
        r = ((s ^ (s >> 15)) * (1 | s)) & 0xFFFFFFFF
        r = ((r + (((r ^ (r >> 7)) * (61 | r)) & 0xFFFFFFFF)) ^ r) & 0xFFFFFFFF
        return ((r ^ (r >> 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


# ================================================================ timeline (mirror of rpmAt / rpmToDeg)

def rpm_at(t):
    """Cubic Hermite through [time, rpm(, speed)] keyframes; speed defaults to 0 (ease in and out)."""
    K = SPEC["rev"]
    if t <= K[0][0]:
        return K[0][1]
    for prev, cur in zip(K, K[1:]):
        if t > cur[0]:
            continue
        t0, p0, v0 = prev[0], prev[1], (prev[2] if len(prev) > 2 else 0)
        t1, p1, v1 = cur[0], cur[1], (cur[2] if len(cur) > 2 else 0)
        T = t1 - t0
        u = (t - t0) / T
        u2, u3 = u * u, u * u * u
        return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * T * v0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * T * v1
    return K[-1][1]


def rpm_to_deg(rpm):
    return SPEC["startDeg"] + (SPEC["endDeg"] - SPEC["startDeg"]) * rpm / SPEC["maxRpm"]


# ================================================================ text helpers

class Fonts:
    def __init__(self):
        load = lambda n: skia.Typeface.MakeFromFile(os.path.join(HERE, "fonts", f"Poppins-{n}.ttf"))
        self.face = {400: load("Regular"), 500: load("Medium"), 700: load("Bold")}
        if None in self.face.values():
            sys.exit("Could not load the Poppins fonts from fonts/")

    def font(self, weight, size, italic=False):
        f = skia.Font(self.face[weight], size)
        if italic:
            f.setSkewX(-0.25)                    # synthetic oblique, as the browser does without an italic file
        return f


def text_middle(g, f, s, x, y, paint, spacing=0.0):
    """Centred text, vertically centred on the em-box (canvas textBaseline 'middle'), with letter spacing."""
    m = f.getMetrics()
    base = y - (m.fAscent + m.fDescent) / 2
    widths = [f.measureText(ch) for ch in s]
    cx = x - (sum(widths) + spacing * (len(s) - 1)) / 2
    for ch, w in zip(s, widths):
        g.drawString(ch, cx, base, f, paint)
        cx += w + spacing


def text_ink_centred(g, f, s, x, y, paint):
    """Text centred on its own ink (the digit's tight bounds), not the font's em-box."""
    path = skia.Path()
    for gid, pos in zip(f.textToGlyphs(s), f.getXPos(f.textToGlyphs(s))):
        gp = f.getPath(gid)
        if gp:
            path.addPath(gp, pos, 0)
    b = path.computeTightBounds()
    g.drawString(s, x - (b.left() + b.right()) / 2, y - (b.top() + b.bottom()) / 2, f, paint)


# ================================================================ static layers (mirror of drawBase / makeSpunDisc / drawNeon)

def make_spun_disc(N, F, R):
    """Spun-metal disc (dial face or hub cap) as an RGBA array, S x S samples per pixel:
    blue gradient x (1 + brushing) + sheen + optional domed highlight (spot) offset towards the light."""
    rand = rng(F["seed"])
    n = math.ceil(R * F["brushPerUnit"]) + 2
    coarse = np.array([rand() * 2 - 1 for _ in range(n)])
    fine = np.array([rand() * 2 - 1 for _ in range(n * 4 + 2)])

    def sample(tab, x):
        i = np.minimum(len(tab) - 2, np.floor(x)).astype(int)
        f = x - i
        return tab[i] + (tab[i + 1] - tab[i]) * f

    S, L = F["supersample"], F["lightDeg"] * DEG
    spot = F.get("spot", 0)
    sx0, sy0 = (math.sin(L) * F["spotOffset"] * R, -math.cos(L) * F["spotOffset"] * R) if spot else (0, 0)
    edge, centre, sheen_c = (np.array(F[k], float) for k in ("edge", "center", "sheen"))
    spot_c = np.array(F["spotColor"], float) if spot else np.zeros(3)
    out = np.zeros((N, N, 4), np.uint8)
    offs = (np.arange(S) + 0.5) / S
    lo = max(0, math.floor(N / 2 - (R + 2) * N / 1000) - 1)
    hi = min(N, math.ceil(N / 2 + (R + 2) * N / 1000) + 1)
    pxs = np.arange(lo, hi)
    for y0 in range(lo, hi, 64):                                 # in strips to keep memory modest
        py = np.arange(y0, min(hi, y0 + 64))
        PY = (py[:, None, None, None] + offs[None, None, :, None] - N / 2) * 1000 / N
        PX = (pxs[None, :, None, None] + offs[None, None, None, :] - N / 2) * 1000 / N
        X, Y = np.broadcast_arrays(PX, PY)
        r = np.hypot(X, Y)
        inside = r <= R
        u = r / R
        th = np.arctan2(X, -Y)
        brush = F["brush"] * sample(coarse, r * F["brushPerUnit"]) + F["fineBrush"] * sample(fine, r * F["brushPerUnit"] * 4)
        sheen = F["sheenAmount"] * np.abs(np.cos(th - L)) ** F["sheenPower"] * (0.3 + 0.7 * u)
        sp = spot * np.exp(-((X - sx0) ** 2 + (Y - sy0) ** 2) / (F["spotSize"] * R) ** 2) if spot else np.zeros_like(r)
        k = 1 - u * u
        col = (edge + (centre - edge) * k[..., None]) * (1 + brush[..., None]) + sheen_c * sheen[..., None] + spot_c * sp[..., None]
        col = np.where(inside[..., None], col, 0)
        cover = inside.sum(axis=(2, 3))
        rgb = np.where(cover[..., None] > 0, col.sum(axis=(2, 3)) / np.maximum(cover, 1)[..., None], 0)
        cx = (pxs + 0.5 - N / 2) * 1000 / N                       # skip pixels whose centre is outside R + 2
        cy = (py + 0.5 - N / 2) * 1000 / N
        keep = np.hypot(cx[None, :], cy[:, None]) <= R + 2
        out[py[0]:py[-1] + 1, lo:hi, :3] = np.clip(np.rint(np.where(keep[..., None], rgb, 0)), 0, 255)
        out[py[0]:py[-1] + 1, lo:hi, 3] = np.clip(np.rint(np.where(keep, 255 * cover / (S * S), 0)), 0, 255)
    return out


def spun_image(N, F, R):
    return skia.Image.fromarray(make_spun_disc(N, F, R), colorType=skia.kRGBA_8888_ColorType,
                                alphaType=skia.kUnpremul_AlphaType)


def draw_logo(g, col, alpha=1.0, blend=SRC):
    Lg = SPEC["logo"]
    g.save()
    g.translate(Lg["cx"], Lg["cy"])
    g.scale(Lg["scale"], Lg["scale"])
    b, r = Lg["bar"], Lg["ring"]
    g.drawLine(b["x1"], b["y1"], b["x2"], b["y2"], stroke(col, b["width"], alpha, skia.Paint.kRound_Cap, blend))
    g.drawCircle(r["cx"], r["cy"], r["r"], stroke(col, r["width"], alpha, skia.Paint.kRound_Cap, blend))
    g.restore()


class Renderer:
    def __init__(self, size):
        self.N = size
        self.fonts = Fonts()
        self.base = self._layer(self.draw_base)
        self.neon = self._layer(self.draw_neon)
        H = SPEC["hub"]
        self.hub_img = spun_image(size, H["cap"], H["r"] - H["rimWidth"] / 2)
        self.needle_surf = skia.Surface(size, size)
        self.main = skia.Surface(size, size)

    def world(self, c):
        c.resetMatrix()
        c.translate(self.N / 2, self.N / 2)
        c.scale(self.N / 1000, self.N / 1000)

    def _layer(self, fn):
        s = skia.Surface(self.N, self.N)
        c = s.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        self.world(c)
        fn(c)
        return s.makeImageSnapshot()

    def _blit(self, g, img, paint=None):
        g.save()
        g.resetMatrix()
        g.drawImage(img, 0, 0, skia.SamplingOptions(), paint)
        g.restore()

    def draw_base(self, g):
        C, D = SPEC["colors"], SPEC["dial"]
        g.drawRect(skia.Rect(-500, -500, 500, 500), fill(C["background"]))
        glow = skia.GradientShader.MakeRadial(skia.Point(0, 0), D["r"] * 1.12,
                                              [color(C["rimGlow"], 0), color(C["rimGlow"], 0), color(C["rimGlow"], 0.55), color(C["rimGlow"], 0)],
                                              [0, 0.85 / 1.12, (0.85 + 0.55 * 0.27) / 1.12, 1])
        g.drawRect(skia.Rect(-500, -500, 500, 500), skia.Paint(Shader=glow))
        g.drawCircle(0, 0, D["r"] + D["rimWidth"], fill(hexcol("#0b0f18")))
        self._blit(g, spun_image(self.N, SPEC["face"], D["r"]))
        g.drawCircle(0, 0, D["r"] + D["rimWidth"] - 1, stroke([120, 160, 255], 2, 0.35))
        R = SPEC.get("innerRim")
        if R:                                                    # edge-light: hidden lamp behind the face, bright at the rim
            n, f0 = 16, R["rInner"] / R["rOuter"]
            pos = [f0 + (1 - f0) * i / n for i in range(n + 1)]
            cols = [color(R["color"], R["alpha"] * (i / n) ** R["power"]) for i in range(n + 1)]
            sh = skia.GradientShader.MakeRadial(skia.Point(0, 0), R["rOuter"], [color(R["color"], 0)] + cols, [0] + pos)
            g.drawCircle(0, 0, R["rOuter"], skia.Paint(AntiAlias=True, Shader=sh))
        self.draw_printed_labels(g)
        self.draw_engraved_logo(g)

    def draw_printed_labels(self, g):
        """ATLAS, x1000 and RPM are printed on the face, not backlit: no glow, and shaded lighter at the top
        and darker at the bottom as if lit from above."""
        U, L, P = SPEC["units"], SPEC["label"], SPEC["printed"]

        def paint(y, size):
            p = fill([255, 255, 255])
            p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, y - size * 0.5), skia.Point(0, y + size * 0.5)],
                                                       [color(P["top"]), color(P["bottom"])]))
            return p
        def glow(y, size):                                      # a faint halo, much softer than the backlit numerals
            p = fill(SPEC["colors"]["label"], P["glowAlpha"])
            p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, P["glow"]))
            return p
        for mk in (glow, paint):
            text_middle(g, self.fonts.font(700, U["smallSize"], italic=True), U["small"], 0, U["smallY"], mk(U["smallY"], U["smallSize"]))
            text_middle(g, self.fonts.font(700, U["bigSize"]), U["big"], 0, U["bigY"], mk(U["bigY"], U["bigSize"]), 6)
            text_middle(g, self.fonts.font(700, L["size"]), L["text"], 0, L["y"], mk(L["y"], L["size"]), L["spacing"])

    def draw_engraved_logo(self, g):
        """Logo sunk into the dial: floor, then 'logo minus shifted logo' bands for the shadow and highlight."""
        Lg, a = SPEC["logo"], SPEC["face"]["lightDeg"] * DEG
        away = (-math.sin(a), math.cos(a))                     # unit vector pointing away from the light

        def band(dx, dy, col, alpha, blur):
            s = skia.Surface(self.N, self.N)
            t = s.getCanvas()
            t.clear(skia.ColorTRANSPARENT)
            self.world(t)
            draw_logo(t, [255, 255, 255])
            t.translate(dx, dy)
            draw_logo(t, [255, 255, 255], blend=skia.BlendMode.kDstOut)
            t.resetMatrix()
            p = fill(col, alpha, skia.BlendMode.kSrcIn)          # recolour what's left of the band
            t.drawRect(skia.Rect(0, 0, self.N, self.N), p)
            sig = blur * self.N / 1000
            self._blit(g, s.makeImageSnapshot(), skia.Paint(ImageFilter=skia.ImageFilters.Blur(sig, sig)))

        draw_logo(g, Lg["floor"], Lg["floorAlpha"])
        band(away[0] * Lg["depth"], away[1] * Lg["depth"], [0, 0, 0], Lg["shadowAlpha"], 1.2)
        band(-away[0] * Lg["depth"] * 0.5, -away[1] * Lg["depth"] * 0.5, Lg["highlight"], Lg["highlightAlpha"], 0.6)

    def draw_neon(self, g):
        C, T, Nm = SPEC["colors"], SPEC["ticks"], SPEC["numerals"]
        rpm = 0
        while rpm <= SPEC["maxRpm"]:                           # ticks: minor every minorRpm, major every 1000
            major, deg = rpm % 1000 == 0, rpm_to_deg(rpm)
            (x0, y0), (x1, y1) = pt(deg, T["outer"] - (T["majorLen"] if major else T["minorLen"])), pt(deg, T["outer"])
            g.drawLine(x0, y0, x1, y1, stroke(C["red"] if rpm >= SPEC["redFrom"] else C["blue"],
                                              T["majorWidth"] if major else T["minorWidth"]))
            rpm += T["minorRpm"]
        f = self.fonts.font(700, Nm["size"])
        k = 0
        while k * 1000 <= SPEC["maxRpm"]:                       # numerals, each centred on its own ink
            x, y = pt(rpm_to_deg(k * 1000), Nm["r"])
            text_ink_centred(g, f, str(k), x, y, fill(C["red"] if k * 1000 >= SPEC["redFrom"] else C["blue"]))
            k += 1
        g.drawCircle(0, 0, SPEC["hub"]["r"], stroke(C["blue"], SPEC["hub"]["rimWidth"]))

    # -------- per frame (mirror of drawNeedle / drawHub)
    def draw_needle(self, g, deg):
        Nd, H = SPEC["needle"], SPEC["hub"]
        g.save()
        g.rotate(deg)
        path = skia.Path()
        path.addPoly([skia.Point(-Nd["baseWidth"] / 2, -H["r"] + 4), skia.Point(Nd["baseWidth"] / 2, -H["r"] + 4),
                      skia.Point(Nd["tipWidth"] / 2, -Nd["length"]), skia.Point(-Nd["tipWidth"] / 2, -Nd["length"])], True)
        g.drawPath(path, fill(SPEC["colors"]["red"]))
        g.restore()

    def draw_hub(self, g, deg):
        Nd, H = SPEC["needle"], SPEC["hub"]
        g.save()
        g.rotate(deg)                                         # short dark counterweight stub opposite the needle
        rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-9, H["r"] - 6, 18, Nd["tail"] + 6), 6, 6)
        g.drawRRect(rr, fill(hexcol("#15171c")))
        g.drawRRect(rr, stroke(hexcol("#3a3f4a"), 2))
        g.restore()
        self._blit(g, self.hub_img)                           # spun-metal hub cap

    def glow_onto(self, m, img, amount):
        """Neon glow: two blurred copies added, then the sharp layer on top."""
        G, N = SPEC["glow"], self.N
        for sig in (G["blurFar"] * N / 1000, G["blurNear"] * N / 1000):
            p = skia.Paint(BlendMode=PLUS, ImageFilter=skia.ImageFilters.Blur(sig, sig))
            p.setAlphaf(amount)
            self._blit(m, img, p)
        self._blit(m, img)

    def render(self, t, debug=False):
        deg = rpm_to_deg(rpm_at(t))
        nc = self.needle_surf.getCanvas()
        nc.resetMatrix()
        nc.clear(skia.ColorTRANSPARENT)
        self.world(nc)
        self.draw_needle(nc, deg)
        m = self.main.getCanvas()
        m.resetMatrix()
        m.clear(skia.ColorBLACK)
        self._blit(m, self.base)
        self.glow_onto(m, self.neon, SPEC["glow"]["amount"])
        self.glow_onto(m, self.needle_surf.makeImageSnapshot(), SPEC["glow"]["needleAmount"])
        self.world(m)
        self.draw_hub(m, deg)
        if debug:
            m.drawString(f"t {t:.3f}s  rpm {rpm_at(t):.0f}  needle {deg:.1f} deg", -490, -470, skia.Font(None, 22),
                         skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(255, 120, 255, 120)))
        m.resetMatrix()
        return self.main


def main():
    global SPEC
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=480, help="output width/height in pixels (default 480)")
    ap.add_argument("--fps", type=int, default=60, help="frames per second (default 60)")
    ap.add_argument("--spec", default=os.path.join(HERE, "tach_spec.js"))
    ap.add_argument("--out", help="output file (default tach_<size>.mp4, or .png with --frame)")
    ap.add_argument("--frame", type=float, help="render one PNG at this time in seconds instead of a video")
    ap.add_argument("--debug", action="store_true", help="print the rpm on the image")
    ap.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default 16)")
    a = ap.parse_args()
    SPEC = load_spec(a.spec)
    r = Renderer(a.size)

    if a.frame is not None:
        out = a.out or f"tach_{a.size}_t{a.frame:.2f}.png"
        r.render(a.frame, a.debug).makeImageSnapshot().save(out, skia.kPNG)
        print("wrote", out)
        return

    out = a.out or f"tach_{a.size}.mp4"
    n = round(SPEC["duration"] * a.fps)               # frame i shows t = i/fps; the loop point itself is frame 0
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                           "-s", f"{a.size}x{a.size}", "-r", str(a.fps), "-i", "-",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for i in range(n):
        frame = r.render(i / a.fps, a.debug).makeImageSnapshot()
        ff.stdin.write(frame.toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    print(f"wrote {out}: {n} frames, {a.size}x{a.size} @ {a.fps} fps")


if __name__ == "__main__":
    main()
