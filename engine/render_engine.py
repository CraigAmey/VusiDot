#!/usr/bin/env python3
"""
render_engine.py - render the jet engine animation described in engine_spec.js.

Mirrors the browser preview (engine.html) section by section, with the same function names, so a change in
one is easy to carry across to the other.

Examples
  python render_engine.py                          480x480, 60 fps  -> engine_480.mp4
  python render_engine.py --size 1080              1080x1080        -> engine_1080.mp4
  python render_engine.py --frame 9.5 --size 1080  one PNG at t = 9.5 s (full speed)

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
PLUS = skia.BlendMode.kPlus


def load_spec(path):
    """engine_spec.js is '// comment' lines plus 'const SPEC = { strict JSON };'."""
    text = "".join(ln for ln in open(path, encoding="utf-8") if not ln.lstrip().startswith("//"))
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def lerp(a, b, f):
    return a + (b - a) * f


def color(c, a=1.0):
    return skia.Color4f(*(clamp(v, 0, 255) / 255 for v in c[:3]), clamp(a))


def pt(deg, r):
    """Clock angle (deg clockwise from 12 o'clock) + radius -> screen position."""
    return math.sin(deg * DEG) * r, -math.cos(deg * DEG) * r


def norm3(v):
    l = math.sqrt(sum(c * c for c in v))
    return [c / l for c in v]


def fill(c, a=1.0, shader=None):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style)
    p.setColor4f(color(c, a))
    if shader:
        p.setShader(shader)
    return p


def stroke(c, w, a=1.0, cap=skia.Paint.kButt_Cap, join=skia.Paint.kMiter_Join):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w, StrokeCap=cap, StrokeJoin=join)
    p.setColor4f(color(c, a))
    return p


def poly(points, close=True):
    p = skia.Path()
    p.addPoly([skia.Point(x, y) for x, y in points], close)
    return p


# ================================================================ timeline (mirror of rawRevPerSec / angleAt)

def raw_rev_per_sec(t):
    K = SPEC["timeline"]["keys"]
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


ANGLE_DT = 0.001
SCALE, ANGLE = 1.0, None


def build_angle_table():
    """Integrate the speed into an angle table; scale the speed curve (by about 1%) so one loop is a whole
    number of turns - the spinner's spiral only matches up after whole turns."""
    global SCALE, ANGLE
    n = round(SPEC["timeline"]["duration"] / ANGLE_DT)
    v = np.array([raw_rev_per_sec(i * ANGLE_DT) for i in range(n + 1)])
    a = np.zeros(n + 1)
    a[1:] = np.cumsum(360 * ANGLE_DT * 0.5 * (v[:-1] + v[1:]))
    turns = a[-1] / 360
    SCALE = max(1, round(turns)) / turns
    ANGLE = a * SCALE


def rev_per_sec(t):
    return raw_rev_per_sec(t) * SCALE


def angle_at(t):
    x = clamp(t / ANGLE_DT, 0, len(ANGLE) - 1)
    i = min(len(ANGLE) - 2, math.floor(x))
    return ANGLE[i] + (ANGLE[i + 1] - ANGLE[i]) * (x - i)


def led_color(f):
    """LED colour for a speed fraction 0..1, through the listed colours."""
    C = SPEC["leds"]["colors"]
    x = clamp(f) * (len(C) - 1)
    i = min(len(C) - 2, math.floor(x))
    return [lerp(a, b, x - i) for a, b in zip(C[i], C[i + 1])]


# ================================================================ renderer

class Renderer:
    def __init__(self, size):
        self.N = size
        L = norm3(SPEC["light"])
        self.L, self.HV = L, norm3([L[0], L[1], L[2] + 1])
        self.light_deg = math.atan2(L[0], L[1]) / DEG          # where the light is, as a clock angle
        self.base = self.make_base()
        self.sub = skia.Surface(size, size)
        self.rotor = skia.Surface(size, size)
        self.main = skia.Surface(size, size)

    def world(self, c):
        c.resetMatrix()
        c.translate(self.N / 2, self.N / 2)
        c.scale(self.N / 1000, self.N / 1000)

    # -------- static (mirror of makeBase)
    def make_base(self):
        N, C, L, HV = self.N, SPEC["cowl"], self.L, self.HV
        rm, hw, px = (C["rIn"] + C["rOut"]) / 2, (C["rOut"] - C["rIn"]) / 2, 1000 / N
        xs = (np.arange(N) + 0.5 - N / 2) * px
        X, Y = np.meshgrid(xs, xs)
        r = np.maximum(np.hypot(X, Y), 1e-6)
        a = np.clip((hw - np.abs(r - rm)) / px + 0.5, 0, 1)             # anti-aliased ring edges
        s = np.clip((r - rm) / hw, -1, 1)
        nx, ny, nz = s * X / r, -s * Y / r, np.sqrt(1 - s * s)          # the ring's surface direction
        diff = np.maximum(0, nx * L[0] + ny * L[1] + nz * L[2])
        spec = np.maximum(0, nx * HV[0] + ny * HV[1] + nz * HV[2]) ** C["shininess"]
        env = 0.5 + 0.5 * ny                                            # brighter where it faces up
        img = np.zeros((N, N, 4), np.uint8)
        for ch in range(3):
            v = a * (C["color"][ch] * (C["ambient"] + C["diffuse"] * diff + 0.35 * env) + C["spec"][ch] * spec * C["specular"])
            img[..., ch] = np.clip(np.rint(v), 0, 255)
        img[..., 3] = 255
        surf = skia.Surface(N, N)
        g = surf.getCanvas()
        g.drawImage(skia.Image.fromarray(img, colorType=skia.kRGBA_8888_ColorType), 0, 0)
        self.world(g)
        Lg, I = SPEC["leds"], SPEC["intake"]
        g.drawCircle(0, 0, Lg["groove"][1], fill([7, 9, 14]))           # LED groove
        ig = skia.GradientShader.MakeRadial(skia.Point(0, 0), Lg["groove"][0], [color(I["inner"]), color(I["outer"])], [0, 1])
        g.drawCircle(0, 0, Lg["groove"][0], fill([0, 0, 0], 1, ig))     # the intake, seen between the blades
        g.drawCircle(0, 0, Lg["groove"][0], stroke([150, 170, 210], 2, 0.25))
        return surf.makeImageSnapshot()

    # -------- rotor (mirror of bladeOutline / drawRotor / drawSpinner)
    @staticmethod
    def blade_outline(a):
        F, n = SPEC["fan"], 24
        le, te, tip = [], [], []
        for i in range(n + 1):
            u = i / n
            r = lerp(F["rRoot"], F["rTip"], u)
            c = a + F["sweepDeg"] * u ** F["sweepPower"]
            w = lerp(F["rootWidthDeg"], F["tipWidthDeg"], u) / 2
            le.append(pt(c + w, r))                                      # fan turns clockwise: + side leads
            te.append(pt(c - w, r))
        ct, wt = a + F["sweepDeg"], F["tipWidthDeg"] / 2
        for j in range(1, 8):
            tip.append(pt(ct + wt - j / 8 * 2 * wt, F["rTip"]))
        return le, te, tip

    def draw_rotor(self, g, rot):
        F = SPEC["fan"]
        Sh, step = F["shading"], 360 / F["blades"]
        for k in range(F["blades"]):
            a = rot + k * step
            le, te, tip = self.blade_outline(a)
            mid = len(le) // 2
            mdeg = a + F["sweepDeg"] * 0.5 ** F["sweepPower"]
            facing = 1 + Sh["facing"] * math.cos((mdeg - self.light_deg) * DEG)   # blades towards the light are brighter
            grad = skia.GradientShader.MakeLinear(
                [skia.Point(*le[mid]), skia.Point(*te[mid])],
                [color([v * Sh["leading"] * facing for v in F["color"]]), color([v * Sh["trailing"] * facing for v in F["color"]])])
            blade = poly(le + tip + te[::-1])
            g.drawPath(blade, fill([0, 0, 0], 1, grad))
            R = SPEC.get("ring")
            if R:                                                        # white ring painted on the blades only
                g.save()
                g.clipPath(blade, doAntiAlias=True)
                g.drawCircle(0, 0, R["r"], stroke(R["color"], R["width"], R["alpha"]))
                g.restore()
            g.drawPath(poly(le, False), stroke(F["edge"], 2.2, 0.55 * facing, join=skia.Paint.kRound_Join))
        self.draw_spinner(g, rot)

    def draw_spinner(self, g, rot):
        S = SPEC["spinner"]
        g.drawCircle(0, 0, S["r"], fill(S["color"]))
        pts = []                                                         # painted spiral (turns with the fan)
        for i in range(41):
            u = i / 40
            pts.append(pt(rot + S["spiralTurns"] * 360 * u, lerp(S["targetR"] + 6, S["r"] * 0.93, u)))
        g.drawPath(poly(pts, False), stroke(S["spiral"], S["spiralWidth"], 0.9, skia.Paint.kRound_Cap, skia.Paint.kRound_Join))
        hx, hy = pt(self.light_deg, S["r"] * 0.45)                       # dome shading: highlight to the light, dark rim
        hl = S["highlight"]
        dome = skia.GradientShader.MakeTwoPointConical(
            skia.Point(hx, hy), 0, skia.Point(0, 0), S["r"],
            [color(hl, 0.55), color(hl, 0.05), color([0, 0, 0], 0.2), color([0, 0, 0], 0.6)], [0, 0.45, 0.8, 1])
        g.drawCircle(0, 0, S["r"], fill([0, 0, 0], 1, dome))
        g.drawCircle(0, 0, S["targetR"], fill([26, 18, 8]))               # centre target
        g.drawCircle(0, 0, S["targetR"] * 0.62, stroke([232, 160, 48], 5))
        g.drawCircle(0, 0, S["targetR"] * 0.2, fill([240, 192, 96]))

    # -------- compositing (mirror of render)
    def render(self, t, fps=60):
        rot, rps = angle_at(t), rev_per_sec(t)
        M, N = SPEC["motionBlur"], self.N
        k = N / 1000
        span = M["shutter"] * 360 * rps / fps                            # degrees turned while the shutter is open
        K = max(1, min(M["maxSubframes"], math.ceil(span / M["degPerSubframe"])))
        acc = self.rotor.getCanvas()
        acc.resetMatrix()
        acc.clear(skia.ColorTRANSPARENT)
        sg = self.sub.getCanvas()
        for i in range(K):                                               # copies drawn opaque, then added at 1/K
            sg.resetMatrix()
            sg.clear(skia.ColorTRANSPARENT)
            self.world(sg)
            self.draw_rotor(sg, rot - span * (0 if K == 1 else i / (K - 1) - 0.5))
            p = skia.Paint(BlendMode=PLUS)
            p.setAlphaf(1 / K)
            acc.drawImage(self.sub.makeImageSnapshot(), 0, 0, skia.SamplingOptions(), p)
        m = self.main.getCanvas()
        m.resetMatrix()
        m.drawImage(self.base, 0, 0)
        m.drawImage(self.rotor.makeImageSnapshot(), 0, 0)
        # LEDs: curved segments that follow the cowl, glowing in the speed colour, with a dark border
        Lg = SPEC["leds"]
        col = led_color(rps / SPEC["speed"]["maxRevPerSec"])
        self.world(m)
        segs = []
        for i in range(Lg["count"]):
            c = i * 360 / Lg["count"]
            a0, a1 = c - Lg["widthDeg"] / 2 - 90, c + Lg["widthDeg"] / 2 - 90
            p = skia.Path()
            p.arcTo(skia.Rect(-Lg["rOut"], -Lg["rOut"], Lg["rOut"], Lg["rOut"]), a0, a1 - a0, True)
            p.arcTo(skia.Rect(-Lg["rIn"], -Lg["rIn"], Lg["rIn"], Lg["rIn"]), a1, -(a1 - a0), False)
            p.close()
            segs.append(p)
        glow = fill(col)
        glow.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, Lg["glow"] / 2, True))
        for p in segs:
            m.drawPath(p, glow)
            m.drawPath(p, fill([v + (255 - v) * 0.25 for v in col]))
        for p in segs:
            m.drawPath(p, stroke(Lg["borderColor"], Lg["border"], join=skia.Paint.kRound_Join))
        m.resetMatrix()
        return self.main


def main():
    global SPEC
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=480, help="output width/height in pixels (default 480)")
    ap.add_argument("--fps", type=int, default=60, help="frames per second (default 60)")
    ap.add_argument("--spec", default=os.path.join(HERE, "engine_spec.js"))
    ap.add_argument("--out", help="output file (default engine_<size>.mp4, or .png with --frame)")
    ap.add_argument("--frame", type=float, help="render one PNG at this time in seconds instead of a video")
    ap.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default 16)")
    a = ap.parse_args()
    SPEC = load_spec(a.spec)
    build_angle_table()
    r = Renderer(a.size)

    if a.frame is not None:
        out = a.out or f"engine_{a.size}_t{a.frame:.2f}.png"
        r.render(a.frame, a.fps).makeImageSnapshot().save(out, skia.kPNG)
        print("wrote", out)
        return

    out = a.out or f"engine_{a.size}.mp4"
    n = round(SPEC["timeline"]["duration"] * a.fps)  # frame i shows t = i/fps; the loop point itself is frame 0
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                           "-s", f"{a.size}x{a.size}", "-r", str(a.fps), "-i", "-",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for i in range(n):
        frame = r.render(i / a.fps, a.fps).makeImageSnapshot()
        ff.stdin.write(frame.toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    print(f"wrote {out}: {n} frames, {a.size}x{a.size} @ {a.fps} fps (speed curve scaled by {SCALE:.4f})")


if __name__ == "__main__":
    main()
