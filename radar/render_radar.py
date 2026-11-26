#!/usr/bin/env python3
"""
render_radar.py - render the radar animation described in radar_spec.js.

Mirrors the browser preview (radar.html) section by section, with the same function names, so a change in
one is easy to carry across to the other.

Examples
  python render_radar.py                         480x480, 60 fps  -> radar_480.mp4
  python render_radar.py --size 1080             1080x1080        -> radar_1080.mp4
  python render_radar.py --frame 1.35 --size 1080   one PNG at t = 1.35 s
  python render_radar.py --frame 1.35 --debug       same, with the beam state printed on it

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


def load_spec(path):
    """radar_spec.js is '// comment' lines plus 'const SPEC = { strict JSON };'."""
    text = "".join(ln for ln in open(path, encoding="utf-8") if not ln.lstrip().startswith("//"))
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def color(c, a=1.0):
    return skia.Color4f(c[0] / 255, c[1] / 255, c[2] / 255, clamp(a))


def stroke(c, a, width, blend=skia.BlendMode.kSrcOver, cap=skia.Paint.kButt_Cap):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width, StrokeCap=cap, BlendMode=blend)
    p.setColor4f(color(c, a))
    return p


def fill(c, a, blend=skia.BlendMode.kSrcOver):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style, BlendMode=blend)
    p.setColor4f(color(c, a))
    return p


def polar(brg, rng):
    """Bearing (deg clockwise from north) + range (fraction of the scope radius) -> screen position."""
    R = SPEC["scope"]["radius"]
    return math.sin(brg * DEG) * rng * R, -math.cos(brg * DEG) * rng * R


# ================================================================ timeline (mirror of beamAt / sincePass / echoLevel)
# Everything is a function of the beam's bearing, and the beam turns once per loop, so the loop is seamless.

def beam_at(t):
    return (SPEC["startBearing"] + 360 * t / SPEC["period"]) % 360


def since_pass(beam, brg):
    """Degrees the beam has travelled since it last passed `brg` (0 = passing it now)."""
    return (beam - brg) % 360


def echo_level(d):
    """Phosphor brightness of an echo the beam passed `d` degrees ago: flares, then fades towards a floor."""
    P = SPEC["phosphor"]
    return P["floor"] + (1 - P["floor"]) * math.exp(-d / P["decayDeg"])


# ================================================================ static scope (mirror of drawScope)

def draw_scope(g, font_face):
    S, C, L = SPEC["scope"], SPEC["colors"], SPEC["labels"]
    R = S["radius"]
    g.drawCircle(0, 0, R, fill(C["disc"], 1))
    minor = stroke(C["phosphor"], S["minorAlpha"], S["minorWidth"])
    for i in range(1, S["rings"] + 1):                       # dim rings between the range rings
        for j in range(1, S["minorRings"]):
            g.drawCircle(0, 0, R * (i - 1 + j / S["minorRings"]) / S["rings"], minor)
    major_step = 360 / S["spokes"]
    for b in range(0, 360, S["minorSpokeDeg"]):              # dim spokes, from the first ring outwards
        if b % major_step == 0:
            continue
        (x0, y0), (x1, y1) = polar(b, 1 / S["rings"]), polar(b, 1)
        g.drawLine(x0, y0, x1, y1, minor)
    bright = stroke(C["phosphor"], S["ringAlpha"], S["ringWidth"])
    for i in range(1, S["rings"]):
        g.drawCircle(0, 0, R * i / S["rings"], bright)
    for k in range(S["spokes"]):
        x1, y1 = polar(k * major_step, 1)
        g.drawLine(0, 0, x1, y1, bright)
    g.drawCircle(0, 0, R, stroke(C["phosphor"], S["ringAlpha"], S["outerWidth"]))
    # Bearing labels, rotated to read round the rim; the lower half is flipped to read upright.
    font = skia.Font(font_face, L["size"])
    m = font.getMetrics()
    for b in range(0, 360, L["everyDeg"]):
        x, y = polar(b, L["radius"] / R)
        txt = f"{b:03d}"
        g.save()
        g.translate(x, y)
        g.rotate(b + 180 if 90 < b < 270 else b)
        p = fill(C["phosphor"], L["cardinalAlpha"] if b % 90 == 0 else L["alpha"])
        g.drawString(txt, -font.measureText(txt) / 2, -(m.fAscent + m.fDescent) / 2, font, p)
        g.restore()


# ================================================================ per frame (mirror of drawFx / drawContact)

def draw_fx(g, t):
    C, R, W = SPEC["colors"], SPEC["scope"]["radius"], SPEC["sweep"]
    PLUS = skia.BlendMode.kPlus
    beam = beam_at(t)
    # Phosphor trail: thin slices behind the beam, fading with angle.
    n = 112
    oval = skia.Rect(-R, -R, R, R)
    for i in range(n):
        a0, a1 = i / n, (i + 1) / n
        f = (1 - (a0 + a1) / 2) ** W["trailPower"]
        b0, b1 = beam - a1 * W["trailDeg"], beam - a0 * W["trailDeg"] + 0.15
        path = skia.Path()
        path.moveTo(0, 0)
        path.arcTo(oval, b0 - 90, b1 - b0, False)
        path.close()
        g.drawPath(path, fill(C["phosphor"], W["trailAlpha"] * f, PLUS))
    # Echoes: brightness depends on how long ago the beam passed them.
    for brg, rng in SPEC["blips"]:
        lv = echo_level(since_pass(beam, brg))
        x, y = polar(brg, rng)
        g.drawCircle(x, y, SPEC["blipRadius"], fill(C["hot"] if lv > 0.8 else C["phosphor"], lv, PLUS))
    draw_contact(g, t, beam)
    # The beam itself: a bright line with a hot core.
    bx, by = polar(beam, 1)
    g.drawLine(0, 0, bx, by, stroke(C["phosphor"], 1, W["beamWidth"], PLUS, skia.Paint.kRound_Cap))
    g.drawLine(0, 0, bx, by, stroke(C["hot"], 0.9, W["beamWidth"] * 0.4, PLUS, skia.Paint.kRound_Cap))


def draw_contact(g, t, beam):
    """The Vusi Dot logo painted in phosphor, a ring round it, and ping rings each time the beam crosses."""
    K, C, Lg = SPEC["contact"], SPEC["colors"], SPEC["logo"]
    PLUS = skia.BlendMode.kPlus
    d = since_pass(beam, K["bearing"])
    lv = echo_level(d)
    x, y = polar(K["bearing"], K["range"])
    col = C["hot"] if lv > 0.8 else C["phosphor"]
    g.save()
    g.translate(x, y)
    g.drawCircle(0, 0, K["ringR"], stroke(C["phosphor"], lv * 0.9, 3, PLUS))
    since = d / 360 * SPEC["period"]                         # seconds since the beam crossed the contact
    for k in range(K["pingCount"]):
        s = since - k * K["pingGap"]
        if 0 < s < K["pingLife"]:
            g.drawCircle(0, 0, K["ringR"] + K["pingSpeed"] * s,
                         stroke(C["phosphor"], 0.8 * (1 - s / K["pingLife"]), 3 * (1 - 0.5 * s / K["pingLife"]), PLUS))
    g.scale(K["logoScale"], K["logoScale"])
    b, r = Lg["bar"], Lg["ring"]
    g.drawLine(b["x1"], b["y1"], b["x2"], b["y2"], stroke(col, lv, b["width"], PLUS, skia.Paint.kRound_Cap))
    g.drawCircle(r["cx"], r["cy"], r["r"], stroke(col, lv, r["width"], PLUS, skia.Paint.kRound_Cap))
    g.restore()


def draw_debug(g, t):
    beam = beam_at(t)
    d = since_pass(beam, SPEC["contact"]["bearing"])
    p = skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(255, 255, 255, 120))
    g.drawString(f"t {t:.3f}s  beam {beam:.1f}  contact {d:.1f} deg ago  level {echo_level(d):.2f}",
                 -490, -480, skia.Font(None, 20), p)


# ================================================================ compositing

class Renderer:
    def __init__(self, size):
        self.N = size
        face = skia.Typeface.MakeFromFile(os.path.join(HERE, "fonts", "DejaVuSansMono-Bold.ttf"))
        if face is None:
            sys.exit("Could not load fonts/DejaVuSansMono-Bold.ttf")
        scope = skia.Surface(size, size)
        c = scope.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        self._world(c)
        draw_scope(c, face)                               # the scope never changes: draw it once
        self.scope_img = scope.makeImageSnapshot()
        self.fx = skia.Surface(size, size)
        self.main = skia.Surface(size, size)

    def _world(self, c):
        c.resetMatrix()
        c.translate(self.N / 2, self.N / 2)
        c.scale(self.N / 1000, self.N / 1000)

    def render(self, t, debug=False):
        N, G = self.N, SPEC["glow"]
        fx = self.fx.getCanvas()
        fx.resetMatrix()
        fx.clear(skia.ColorTRANSPARENT)
        self._world(fx)
        draw_fx(fx, t)
        fx_img = self.fx.makeImageSnapshot()
        m = self.main.getCanvas()
        m.resetMatrix()
        m.clear(color(SPEC["colors"]["background"]).toColor())
        m.drawImage(self.scope_img, 0, 0)
        # Phosphor glow: two blurred copies of the moving parts, then the sharp layer, all added together.
        for sigma in (G["blurFar"] * N / 1000, G["blurNear"] * N / 1000):
            p = skia.Paint(BlendMode=skia.BlendMode.kPlus, ImageFilter=skia.ImageFilters.Blur(sigma, sigma))
            p.setAlphaf(G["amount"])
            m.drawImage(fx_img, 0, 0, skia.SamplingOptions(), p)
        m.drawImage(fx_img, 0, 0, skia.SamplingOptions(), skia.Paint(BlendMode=skia.BlendMode.kPlus))
        if debug:
            self._world(m)
            draw_debug(m, t)
        return self.main


def main():
    global SPEC
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=480, help="output width/height in pixels (default 480)")
    ap.add_argument("--fps", type=int, default=60, help="frames per second (default 60)")
    ap.add_argument("--loops", type=int, default=1, help="number of sweeps in the video (default 1; it loops seamlessly)")
    ap.add_argument("--spec", default=os.path.join(HERE, "radar_spec.js"))
    ap.add_argument("--out", help="output file (default radar_<size>.mp4, or .png with --frame)")
    ap.add_argument("--frame", type=float, help="render one PNG at this time in seconds instead of a video")
    ap.add_argument("--debug", action="store_true", help="print the beam state on the image")
    ap.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default 16)")
    a = ap.parse_args()
    SPEC = load_spec(a.spec)
    r = Renderer(a.size)

    if a.frame is not None:
        out = a.out or f"radar_{a.size}_t{a.frame:.2f}.png"
        r.render(a.frame, a.debug).makeImageSnapshot().save(out, skia.kPNG)
        print("wrote", out)
        return

    out = a.out or f"radar_{a.size}.mp4"
    n = round(SPEC["period"] * a.loops * a.fps)       # frame i shows t = i/fps; the loop point itself is frame 0
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
                           "-s", f"{a.size}x{a.size}", "-r", str(a.fps), "-i", "-",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for i in range(n):
        frame = r.render((i / a.fps) % SPEC["period"], a.debug).makeImageSnapshot()
        ff.stdin.write(frame.toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    print(f"wrote {out}: {n} frames, {a.size}x{a.size} @ {a.fps} fps")


if __name__ == "__main__":
    main()
