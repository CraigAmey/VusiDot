#!/usr/bin/env python3
"""
render_umbrella.py - render the neon umbrella storm described in umbrella_spec.js.

Mirrors the browser preview (umbrella.html) section by section, with the same function names, so a change in
one is easy to carry across to the other. Both use the same seeded random numbers, so they make the same
rain, drips, lightning and leather.

Examples
  python render_umbrella.py                          480x480, 60 fps  -> umbrella_480.mp4
  python render_umbrella.py --size 1080              1080x1080        -> umbrella_1080.mp4
  python render_umbrella.py --frame 8.42 --size 1080 one PNG at t = 8.42 s (first lightning bolt)
  python render_umbrella.py --frame 8.42 --debug     same, with storm / flash / neon levels printed on it
  python render_umbrella.py --frame 10.95 --size 1080 --cover   the cover still: full bolt, flash held low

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
SPEC = None
PLUS = skia.BlendMode.kPlus


def load_spec(path):
    """umbrella_spec.js is '// comment' lines plus 'const SPEC = { strict JSON };'."""
    text = "".join(ln for ln in open(path, encoding="utf-8") if not ln.lstrip().startswith("//"))
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def lerp(a, b, f):
    return a + (b - a) * f


def prog(t, ab):
    return clamp((t - ab[0]) / (ab[1] - ab[0]))


def color(c, a=1.0):
    return skia.Color4f(c[0] / 255, c[1] / 255, c[2] / 255, clamp(a))


def stroke(c, width, a=1.0, cap=skia.Paint.kRound_Cap):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width, StrokeCap=cap,
                   StrokeJoin=skia.Paint.kRound_Join)
    p.setColor4f(color(c, a))
    return p


def fill(c, a=1.0):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style)
    p.setColor4f(color(c, a))
    return p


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


# ================================================================ timeline (mirror of storm / flashOf / neonLevel)

def storm(t):
    """Storm intensity: light at the loop ends, full in the middle."""
    S = SPEC["storm"]
    return S["light"] + (1 - S["light"]) * (smooth(prog(t, S["rampUp"])) - smooth(prog(t, S["rampDown"])))


def flash_of(ev, t):
    """A bright flash and a weaker second flicker, the way real strokes re-strike."""
    tau = (t - ev[0]) % SPEC["duration"]
    if tau > 1.2:
        return 0.0
    f = math.exp(-tau / 0.09) + (0.7 * math.exp(-(tau - 0.16) / 0.12) if tau > 0.16 else 0)
    return min(1.0, ev[2] * f)


def total_flash(t):
    return min(1.0, sum(flash_of(ev, t) for ev in SPEC["lightning"]["events"]))


def neon_level(t):
    """Small flicker (whole numbers of cycles per loop) growing with the storm, plus brief brown-outs."""
    F, w = SPEC["flicker"], 2 * math.pi * t / SPEC["duration"]
    b = 1 - F["amount"] * storm(t) * (0.5 * math.sin(23 * w) + 0.3 * math.sin(61 * w + 1) + 0.2 * math.sin(137 * w + 2))
    for td, ln, depth in F["dips"]:
        u = t - td
        if 0 <= u < ln:
            b -= depth * math.sin(math.pi * u / ln)
    return clamp(b, 0, 1.2)


# ================================================================ geometry (mirror of umbrellaPath / buildRain / buildDrips / buildBolts)

def U():
    return SPEC["umbrella"]


def canopy_top_y(x):
    u = U()
    ry = u["canopyY"] - u["top"]
    return u["canopyY"] - ry * math.sqrt(max(0.0, 1 - (x / u["halfWidth"]) ** 2))


def umbrella_path():
    u = U()
    ry, cy = u["canopyY"] - u["top"], u["canopyY"]
    p = skia.Path()
    p.addArc(skia.Rect(-u["halfWidth"], cy - ry, u["halfWidth"], cy + ry), 180, 180)          # canopy
    p.addArc(skia.Rect(-u["ribHalfWidth"], cy - ry, u["ribHalfWidth"], cy + ry), 180, 180)   # ribs
    xs = u["tipsX"]
    for a, b in zip(xs, xs[1:]):                                                               # scallops
        p.moveTo(a, cy)
        p.quadTo((a + b) / 2, cy - 2 * u["scallopRise"], b, cy)
    p.moveTo(0, cy); p.lineTo(0, u["poleBottom"])                                             # pole
    p.moveTo(0, u["top"]); p.lineTo(0, u["top"] - u["finial"])                                # finial
    return p


def build_rain():
    R, D, u = SPEC["rain"], SPEC["duration"], U()
    rand, span, drops = rng(R["seed"]), R["bottom"] - R["top"], []
    for _ in range(R["count"]):
        d = {"x0": rand() * 1300 - 650, "phase": rand(), "len": lerp(R["length"][0], R["length"][1], rand())}
        d["cycles"] = R["cycles"][0] + math.floor(rand() * (R["cycles"][1] - R["cycles"][0] + 1))
        d["alpha"] = lerp(R["alpha"][0], R["alpha"][1], rand())
        d["width"] = lerp(R["width"][0], R["width"][1], rand())
        d["thr"], d["yStop"], d["xStop"] = rand(), None, 0.0
        d["speed"] = d["cycles"] * span / D
        y = R["top"]
        while y <= u["canopyY"]:                              # first point of the path on the canopy
            x = d["x0"] + R["slant"] * y
            if abs(x) <= u["halfWidth"] and y >= canopy_top_y(x):
                d["yStop"], d["xStop"] = y, x
                break
            y += 2
        drops.append(d)
    return drops


def build_drips():
    P, D = SPEC["drips"], SPEC["duration"]
    rand, ev = rng(P["seed"]), []
    while len(ev) < P["count"]:
        t0 = rand() * D
        if rand() < 0.2 + 0.8 * storm(t0):
            ev.append({"t0": t0, "tip": P["tips"][math.floor(rand() * len(P["tips"]))],
                       "col": math.floor(rand() * len(P["colors"])), "size": lerp(P["size"][0], P["size"][1], rand())})
    return ev


def bolt_points(rand, x0, y0, x1, y1, depth, rough):
    """Midpoint displacement: each segment's midpoint is pushed sideways by a random amount."""
    pts = [(x0, y0), (x1, y1)]
    for _ in range(depth):
        out = [pts[0]]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            ln = math.hypot(bx - ax, by - ay)
            off = (rand() * 2 - 1) * rough * ln
            out += [((ax + bx) / 2 - (by - ay) / ln * off, (ay + by) / 2 + (bx - ax) / ln * off), (bx, by)]
        pts = out
    return pts


def build_bolts():
    L = SPEC["lightning"]
    bolts = []
    for k, ev in enumerate(L["events"]):
        if ev[1] is None:                                     # sheet lightning: a flash, no bolt
            bolts.append(None)
            continue
        rand, x = rng(L["seed"] + k), ev[1]
        x0 = x + (rand() - 0.5) * 60
        x1 = x + (rand() - 0.5) * 160
        main = bolt_points(rand, x0, -560, x1, 180, 7, 0.22)
        branches = []
        for _ in range(3):
            p = main[math.floor(lerp(0.15, 0.6, rand()) * len(main))]
            sign = -1 if rand() < 0.5 else 1
            ang = sign * lerp(25, 55, rand()) * math.pi / 180
            ln = lerp(110, 220, rand())
            branches.append(bolt_points(rand, p[0], p[1], p[0] + math.sin(ang) * ln, p[1] + math.cos(ang) * ln, 5, 0.25))
        bolts.append({"main": main, "branches": branches})
    return bolts


# ================================================================ leather (mirror of makeNoise / leatherHeight / makeLeather)

class Noise:
    """Value noise from a seeded 256 x 256 table (float32, exactly as the browser's Float32Array)."""

    def __init__(self, seed):
        rand = rng(seed)
        self.T = np.array([rand() * 2 - 1 for _ in range(256 * 256)], np.float32).astype(np.float64)

    def __call__(self, x, y):
        xi, yi = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
        fx, fy = x - xi, y - yi
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        T = self.T
        a = T[((yi & 255) << 8) | (xi & 255)]
        b = T[((yi & 255) << 8) | ((xi + 1) & 255)]
        c = T[(((yi + 1) & 255) << 8) | (xi & 255)]
        d = T[(((yi + 1) & 255) << 8) | ((xi + 1) & 255)]
        return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy


def leather_height(noise, x, y):
    L = SPEC["leather"]
    grain, amp, f = 0.0, 1.0, L["grain"]
    for o in range(L["octaves"]):
        grain = grain + amp * noise(x * f + o * 31.7, y * f + o * 17.3)
        amp *= 0.5
        f *= 2
    n = noise(x * L["crease"] + 101.3, y * L["crease"] + 53.1) + 0.5 * noise(x * L["crease"] * 2.3 + 7.7, y * L["crease"] * 2.3 + 3.3)
    ridge = np.maximum(0, 1 - np.abs(n) / L["creaseWidth"]) ** 2     # thin lines where the slow noise crosses zero
    return L["grainDepth"] * grain - L["creaseDepth"] * ridge


def make_leather(N):
    """The same bumpy surface twice: in its normal dim light, and fully lit (shown during lightning)."""
    L = SPEC["leather"]
    noise, e, la = Noise(L["seed"]), 1.5, L["lightDeg"] * math.pi / 180
    lx, ly = math.sin(la), -math.cos(la)
    base, lit = np.zeros((N, N, 4), np.uint8), np.zeros((N, N, 4), np.uint8)
    xs = (np.arange(N) + 0.5 - N / 2) * 1000 / N
    for y0 in range(0, N, 128):                                       # in strips to keep memory modest
        ys = xs[y0:y0 + 128]
        X, Y = np.meshgrid(xs, ys)
        dx = (leather_height(noise, X + e, Y) - leather_height(noise, X - e, Y)) / (2 * e)
        dy = (leather_height(noise, X, Y + e) - leather_height(noise, X, Y - e)) / (2 * e)
        shade = np.clip(1 - L["bump"] * (dx * lx + dy * ly), 0.2, 2.2)   # slopes facing the light are brighter
        mottle = 0.85 + 0.3 * noise(X * L["mottle"] + 211, Y * L["mottle"] + 97)
        vig = 1 - L["vignette"] * np.clip(np.hypot(X, Y) / 700, 0, 1) ** 2
        for ch in range(3):
            base[y0:y0 + 128, :, ch] = np.clip(np.rint(L["base"][ch] * shade * mottle * vig), 0, 255)
            lit[y0:y0 + 128, :, ch] = np.clip(np.rint(L["lit"][ch] * shade * mottle * (0.6 + 0.4 * vig)), 0, 255)
    base[..., 3] = lit[..., 3] = 255
    mk = lambda a: skia.Image.fromarray(a, colorType=skia.kRGBA_8888_ColorType)
    return mk(base), mk(lit)


# ================================================================ renderer

class Renderer:
    def __init__(self, size):
        self.N = size
        self.rain, self.drips, self.bolts = build_rain(), build_drips(), build_bolts()
        self.leather_base, self.leather_lit = make_leather(size)
        neon = self._layer(self.draw_neon)
        Nn = SPEC["neon"]
        # The umbrella never moves, so its glow layers are blurred once and reused at the frame's brightness.
        self.neon = neon
        self.neon_wall = self._blurred(neon, Nn["wallBlur"])
        self.neon_far = self._blurred(neon, Nn["glowFar"])
        self.neon_near = self._blurred(neon, Nn["glowNear"])
        self.fx = skia.Surface(size, size)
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

    def _blurred(self, img, blur):
        s = skia.Surface(self.N, self.N)
        c = s.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        sig = blur * self.N / 1000
        c.drawImage(img, 0, 0, skia.SamplingOptions(), skia.Paint(ImageFilter=skia.ImageFilters.Blur(sig, sig)))
        return s.makeImageSnapshot()

    def add(self, m, img, alpha, blur=0):
        """Additive blend, optionally blurred (mirror of add() in the browser)."""
        p = skia.Paint(BlendMode=PLUS)
        p.setAlphaf(clamp(alpha))
        if blur:
            sig = blur * self.N / 1000
            p.setImageFilter(skia.ImageFilters.Blur(sig, sig))
        m.save(); m.resetMatrix()
        m.drawImage(img, 0, 0, skia.SamplingOptions(), p)
        m.restore()

    # -------- drawing (mirror of drawNeon / drawRain / drawSplash / teardrop / drawDrips / drawBolts)
    def draw_neon(self, g):
        u, Nn = U(), SPEC["neon"]
        y0, y1 = u["top"] - u["finial"], u["poleBottom"]
        grad = skia.GradientShader.MakeLinear(
            [skia.Point(0, y0), skia.Point(0, y1)], [color(Nn["top"]), color(Nn["mid"]), color(Nn["bottom"])],
            [0, (u["canopyY"] - y0) / (y1 - y0), 1])
        path = umbrella_path()
        p = stroke([255, 255, 255], u["tube"])
        p.setShader(grad)
        g.drawPath(path, p)
        g.drawPath(path, stroke(Nn["core"], u["core"], Nn["coreAlpha"]))

    def draw_rain(self, g, t, flash):
        R, D = SPEC["rain"], SPEC["duration"]
        s, span = storm(t), R["bottom"] - R["top"]
        for d in self.rain:
            vis = clamp((s - d["thr"]) / 0.06)
            if vis <= 0:
                continue
            head = R["top"] + (d["phase"] * span + t * d["speed"]) % span
            tail = head - d["len"]
            a = d["alpha"] * vis * (1 + 1.5 * flash)
            h2 = head
            if d["yStop"] is not None and head >= d["yStop"]:
                k = (head - d["yStop"]) / (d["speed"] * R["splashTime"])   # splash while the head is just past the canopy
                if k < 1:
                    self.draw_splash(g, d["xStop"], d["yStop"], k, a)
                if tail >= d["yStop"]:
                    continue
                h2 = d["yStop"]
            g.drawLine(d["x0"] + R["slant"] * tail, tail, d["x0"] + R["slant"] * h2, h2, stroke(R["color"], d["width"], a))

    def draw_splash(self, g, x, y, k, a):
        S = SPEC["rain"]["splashSize"] * (0.4 + k)
        p = stroke(SPEC["rain"]["color"], 1.4, (1 - k) * 0.9 * a)
        for ang in (-70, -30, 30, 70):
            r = ang * math.pi / 180
            g.drawLine(x + math.sin(r) * S * 0.3, y - math.cos(r) * S * 0.3, x + math.sin(r) * S, y - math.cos(r) * S, p)

    @staticmethod
    def teardrop(x, y, r):
        """Round bottom, pointed top."""
        p = skia.Path()
        p.moveTo(x, y - 2.2 * r)
        p.quadTo(x + 1.05 * r, y - 0.9 * r, x + r, y)
        p.arcTo(skia.Rect(x - r, y - r, x + r, y + r), 0, 180, False)
        p.quadTo(x - 1.05 * r, y - 0.9 * r, x, y - 2.2 * r)
        p.close()
        return p

    def draw_drips(self, g, t):
        P, D, u = SPEC["drips"], SPEC["duration"], U()
        for ev in self.drips:
            tau = (t - ev["t0"]) % D
            x, col = u["tipsX"][ev["tip"]], P["colors"][ev["col"]]
            if tau < P["form"]:                                        # swelling at the tip
                r = ev["size"] * smooth(tau / P["form"])
                y = P["tipY"] + r * 1.3
            else:                                                      # falling
                r = ev["size"]
                y = P["tipY"] + r * 1.3 + 0.5 * P["gravity"] * (tau - P["form"]) ** 2
            if r < 0.5 or y > 560:
                continue
            g.drawPath(self.teardrop(x, y, r), fill(col, 0.9))
            g.drawCircle(x - r * 0.35, y - r * 0.2, r * 0.25, fill([255, 255, 255], 0.7))

    def draw_bolts(self, g, t):
        L = SPEC["lightning"]
        drew = False
        for ev, b in zip(L["events"], self.bolts):
            f = flash_of(ev, t)
            if not b or f < 0.03:
                continue
            drew = True
            for pts, w in [(b["main"], 4)] + [(br, 2) for br in b["branches"]]:
                p = skia.Path()
                p.addPoly([skia.Point(x, y) for x, y in pts], False)
                g.drawPath(p, stroke(L["color"], w, f))
        return drew

    def _fx(self, fn):
        c = self.fx.getCanvas()
        c.resetMatrix()
        c.clear(skia.ColorTRANSPARENT)
        self.world(c)
        drew = fn(c)
        return self.fx.makeImageSnapshot(), drew

    def render(self, t, debug=False):
        Nn, N = SPEC["neon"], self.N
        b, flash = neon_level(t), total_flash(t)
        m = self.main.getCanvas()
        m.resetMatrix()
        m.drawImage(self.leather_base, 0, 0)
        self.add(m, self.neon_wall, Nn["wallAmount"] * b)                          # neon light spilling on the wall
        self.add(m, self.leather_lit, flash * SPEC["lightning"]["flashLit"])        # lightning lights the leather
        tint = skia.Paint(BlendMode=PLUS)
        tint.setColor4f(color(SPEC["leather"]["lit"], flash * SPEC["lightning"]["flashTint"]))
        m.drawRect(skia.Rect(0, 0, N, N), tint)
        bolts, drew = self._fx(lambda c: self.draw_bolts(c, t))                     # bolts behind the umbrella
        if drew:
            self.add(m, bolts, 1, 10); self.add(m, bolts, 1, 3); self.add(m, bolts, 1)
        self.world(m)
        self.draw_rain(m, t, flash)
        m.resetMatrix()
        self.add(m, self.neon_far, Nn["glowAmount"] * b)                           # the neon umbrella
        self.add(m, self.neon_near, Nn["glowAmount"] * b)
        p = skia.Paint()
        p.setAlphaf(clamp(b))
        m.drawImage(self.neon, 0, 0, skia.SamplingOptions(), p)                      # sharp tube on top, not added
        drips, _ = self._fx(lambda c: self.draw_drips(c, t))                       # drips glowing in their colours
        self.add(m, drips, 0.8, 8)
        m.drawImage(drips, 0, 0)
        if debug:
            m.drawString(f"t {t:.3f}s  storm {storm(t):.2f}  flash {flash:.2f}  neon {b:.2f}", 10, 26,
                         skia.Font(None, 20 * N / 1000 * 2), skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(255, 120, 255, 120)))
        return self.main


def main():
    global SPEC
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=480, help="output width/height in pixels (default 480)")
    ap.add_argument("--fps", type=int, default=60, help="frames per second (default 60)")
    ap.add_argument("--spec", default=os.path.join(HERE, "umbrella_spec.js"))
    ap.add_argument("--out", help="output file (default umbrella_<size>.mp4, or .png with --frame)")
    ap.add_argument("--frame", type=float, help="render one PNG at this time in seconds instead of a video")
    ap.add_argument("--debug", action="store_true", help="print the storm / flash / neon levels on the image")
    ap.add_argument("--cover", nargs="?", const=0.2, type=float, metavar="FLASH",
                    help="still only: draw bolts at full strength but scale the wall flash by FLASH (default 0.2), "
                         "so the frame shows forked lightning without the washed-out flash")
    ap.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default 16)")
    a = ap.parse_args()
    SPEC = load_spec(a.spec)
    if a.cover is not None:
        # In the animation a bolt's brightness and the wall flash rise and fall together, so no single frame
        # has a strong bolt without the washout. For a cover still, decouple them.
        global flash_of, total_flash
        orig = flash_of
        flash_of = lambda ev, t: 1.0 if ev[1] is not None and orig(ev, t) >= 0.03 else 0.0
        total_flash = lambda t: a.cover * min(1.0, sum(orig(ev, t) for ev in SPEC["lightning"]["events"]))
    r = Renderer(a.size)

    if a.frame is not None:
        out = a.out or f"umbrella_{a.size}_t{a.frame:.2f}.png"
        r.render(a.frame, a.debug).makeImageSnapshot().save(out, skia.kPNG)
        print("wrote", out)
        return

    out = a.out or f"umbrella_{a.size}.mp4"
    n = round(SPEC["duration"] * a.fps)              # frame i shows t = i/fps; the loop point itself is frame 0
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
