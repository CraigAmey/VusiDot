#!/usr/bin/env python3
"""
render_watch.py - render the VUSI watch animation described in watch_spec.js.

The look and the animation script both come from watch_spec.js (shared with the browser
preview, vusi_watch.html), so the two renderers draw the same watch.

Examples
  python render_watch.py                          480x480, 60 fps  -> vusi_watch_480.mp4
  python render_watch.py --size 1080              1080x1080        -> vusi_watch_1080.mp4
  python render_watch.py --frame 5.6 --size 1080  one PNG at t = 5.6 s (for checking a moment)
  python render_watch.py --frame 5.6 --debug      same, with the animation state printed on it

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


# ---------------------------------------------------------------- spec + small helpers

def load_spec(path):
    """watch_spec.js is 'const SPEC = { strict JSON };' plus // comment lines; extract the JSON."""
    lines = [ln for ln in open(path, encoding="utf-8") if not ln.lstrip().startswith("//")]
    text = "".join(lines)
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def smooth(t):                        # ease in/out, zero velocity at both ends
    t = clamp(t)
    return t * t * (3 - 2 * t)


def lerp(a, b, f):
    return a + (b - a) * f


def mix(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def pt(w, r):                         # point at watch angle w (deg clockwise from 12), radius r
    return (r * math.sin(w * DEG), -r * math.cos(w * DEG))


def argb(c, alpha=1.0):               # [r,g,b] or [r,g,b,a(0..1)] -> skia colour
    a = (c[3] if len(c) > 3 else 1.0) * alpha
    return skia.ColorSetARGB(round(255 * clamp(a)), *(round(clamp(v, 0, 255)) for v in c[:3]))


def poly(points):
    p = skia.Path()
    p.addPoly([skia.Point(*q) for q in points], True)
    return p


def fill(color=None, shader=None, alpha=None):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style)
    if color is not None:
        p.setColor(color)
    if shader is not None:
        p.setShader(shader)
    if alpha is not None:
        p.setAlphaf(alpha)
    return p


def stroke(width, color=None, shader=None, cap=skia.Paint.kButt_Cap):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width, StrokeCap=cap)
    if color is not None:
        p.setColor(color)
    if shader is not None:
        p.setShader(shader)
    return p


def linear(x1, y1, x2, y2, stops):
    """stops: list of (offset, colour). Mirrors an SVG linearGradient in user space."""
    return skia.GradientShader.MakeLinear([skia.Point(x1, y1), skia.Point(x2, y2)],
                                          [c for _, c in stops], [o for o, _ in stops])


def bbox_linear(box, fr, stops):
    """SVG objectBoundingBox gradient: box=(l,t,r,b), fr=(x1,y1,x2,y2) as fractions of the box."""
    l, t, r, b = box
    return linear(l + fr[0] * (r - l), t + fr[1] * (b - t), l + fr[2] * (r - l), t + fr[3] * (b - t), stops)


# ---------------------------------------------------------------- timeline (mirror of stateAt in the HTML)

class Timeline:
    """What every moving part is doing at time t. A pure function of t, so frames are independent."""

    def __init__(self, spec):
        self.S, self.T = spec, spec["timeline"]

    @staticmethod
    def _prog(t, ab):
        return clamp((t - ab[0]) / (ab[1] - ab[0]))

    @staticmethod
    def bezel_clicks(t, ph):          # ratchet: each click moves during the first half of its slot
        p = clamp((t - ph["start"]) / (ph["end"] - ph["start"])) * ph["clicks"]
        if p >= ph["clicks"]:
            return ph["clicks"]
        k = math.floor(p)
        return k + smooth((p - k) / 0.5)

    def rpm(self, t):
        K = self.T["rev"]
        if t <= K[0][0]:
            return K[0][1]
        for (t0, r0), (t1, r1) in zip(K, K[1:]):
            if t <= t1:
                return lerp(r0, r1, smooth((t - t0) / (t1 - t0)))
        return K[-1][1]

    def state(self, t):
        T, H0 = self.T, self.S["start"]["hours"]
        if t < T["ffStart"]:
            phase, H, sec = "showing time", H0 + t / 3600, t * 6
        elif t < T["ffEnd"]:
            f = smooth(self._prog(t, [T["ffStart"], T["ffEnd"]]))
            phase, H, sec = "fast-forward", lerp(H0 + T["ffStart"] / 3600, 24, f), lerp(T["ffStart"] * 6, 360, f)
        elif t < T["rewind"][0]:
            phase, H, sec = "tachometer", 24.0, self.rpm(t) / 1000 * 30
        else:
            f = smooth(self._prog(t, T["rewind"]))
            phase, H, sec = "rewind", lerp(24, H0, f), lerp(360, 0, f)
        rpm = self.rpm(t) if T["ffEnd"] <= t < T["rewind"][0] else None
        # Date wheel position: the cell after the start date carries "RPM"; it rolls into view with the tach.
        date = self.S["start"]["date"] + smooth(self._prog(t, T["dateToTach"])) - smooth(self._prog(t, T["dateFromTach"]))
        bezel = -self.S["bezel"]["clickDeg"] * (self.bezel_clicks(t, T["bezelOut"]) + self.bezel_clicks(t, T["bezelBack"]))
        tach = smooth(self._prog(t, T["tachIn"])) - smooth(self._prog(t, T["tachOut"]))
        return dict(t=t, phase=phase, H=H, hourDeg=H * 30, minDeg=H * 360, secDeg=sec,
                    date=date, bezel=bezel, tach=tach, rpm=rpm)


# ---------------------------------------------------------------- renderer

class WatchRenderer:
    def __init__(self, spec, size):
        self.S, self.N = spec, size
        self.scale = size / 1000.0
        L = spec["light"]
        self.Ldx, self.Ldy = L["dx"], L["dy"]
        self.light_angle = math.atan2(self.Ldy, self.Ldx)
        self.tf = {k: skia.Typeface.MakeFromFile(os.path.join(HERE, v)) for k, v in spec["fonts"].items()}
        for k, v in self.tf.items():
            if v is None:
                sys.exit(f"Could not load font '{k}' from {spec['fonts'][k]}")
        g = spec["gold"]
        self.gold_ring = [(0, argb(g["hi"])), (0.35, argb(g["mid"])), (0.55, argb(g["lo"])),
                          (0.75, argb(g["mid"])), (1, argb(g["lo"]))]
        self.gold_text = [(0, argb(g["hi"])), (0.5, argb(g["mid"])), (1, argb(g["lo"]))]
        self.hand_shapes = self._hand_shapes()
        # Layers that never change are rendered once to images and composited each frame.
        self.img_case = self._bake(self._draw_case_and_bezel_base)
        self.img_dial = self._bake(self._draw_rehaut_dial_track)
        self.img_applied = self._bake(self._draw_applied)
        self.img_top = self._bake(self._draw_hub_and_glare)

    # -------- lighting: moving parts are re-shaded every frame so highlights stay with the light
    def facet_light(self, normal_angle, ambient=0.28):
        d = math.cos(normal_angle) * self.Ldx + math.sin(normal_angle) * self.Ldy
        return ambient + (1 - ambient) * max(0.0, d)

    def gold_shade(self, b):
        g = self.S["gold"]
        c = mix(g["lo"], g["mid"], b / 0.5) if b < 0.5 else mix(g["mid"], g["hi"], (b - 0.5) / 0.5)
        return argb(c)

    # -------- canvas plumbing
    def _to_watch_units(self, canvas):
        canvas.translate(self.N / 2, self.N / 2)
        canvas.scale(self.scale, self.scale)

    def _bake(self, draw_fn):
        surf = skia.Surface(self.N, self.N)
        c = surf.getCanvas()
        c.clear(skia.ColorTRANSPARENT)
        self._to_watch_units(c)
        draw_fn(c)
        return surf.makeImageSnapshot()

    @staticmethod
    def _blit(canvas, img):
        canvas.save()
        canvas.resetMatrix()
        canvas.drawImage(img, 0, 0)
        canvas.restore()

    def text(self, canvas, s, x, y, size, face="bold", paint=None, spacing=0.0, anchor="middle", shader_fn=None):
        """Draw text with SVG-like behaviour: dominant-baseline central, letter-spacing after each glyph."""
        font = skia.Font(self.tf[face], size)
        m = font.getMetrics()
        base = y - (m.fAscent + m.fDescent) / 2
        widths = [font.measureText(ch) for ch in s]
        total = sum(widths) + spacing * len(s)
        x0 = x - total / 2 if anchor == "middle" else x
        if shader_fn:                       # gradient spanning the text's box (like SVG objectBoundingBox)
            paint = fill(shader=shader_fn((x0, base + m.fAscent, x0 + total, base + m.fDescent)))
        for ch, w in zip(s, widths):
            canvas.drawString(ch, x0, base, font, paint)
            x0 += w + spacing

    # -------- static layers
    def _draw_case_and_bezel_base(self, c):
        S, B = self.S, self.S["bezel"]
        c.drawCircle(0, 0, S["caseR"], fill(argb(S["caseColor"])))
        ring = skia.Path()
        ring.addCircle(0, 0, B["rOuter"])
        ring.addCircle(0, 0, B["rInner"])
        ring.setFillType(skia.PathFillType.kEvenOdd)
        r = B["rOuter"]
        c.drawPath(ring, fill(shader=bbox_linear((-r, -r, r, r), (0.15, 0.05, 0.85, 0.95), self.gold_ring)))

    def _draw_rehaut_dial_track(self, c):
        S, D, R = self.S, self.S["dial"], self.S["rehaut"]
        ring = skia.Path()
        ring.addCircle(0, 0, R["rOuter"])
        ring.addCircle(0, 0, R["rInner"])
        ring.setFillType(skia.PathFillType.kEvenOdd)
        r = R["rOuter"]
        steel = [(0, argb([242, 242, 242])), (0.5, argb([138, 143, 148])), (1, argb([214, 217, 220]))]
        c.drawPath(ring, fill(shader=bbox_linear((-r, -r, r, r), (0.15, 0.05, 0.85, 0.95), steel)))
        # Sunburst: brightness varies with angle to the light -> two bright opposing lobes.
        n = 720
        cols, pos = [], []
        for i in range(n + 1):
            theta = 2 * math.pi * i / n          # sweep shader angle: 0 = +x, clockwise on screen (same as our maths)
            b = (0.5 + 0.5 * math.cos(2 * (theta - self.light_angle))) ** D["lobePower"]
            cols.append(argb(mix(D["dark"], D["bright"], D["lobeFloor"] + (1 - D["lobeFloor"]) * b)))
            pos.append(i / n)
        c.drawCircle(0, 0, D["r"], fill(shader=skia.GradientShader.MakeSweep(0, 0, cols, pos)))
        vig = skia.GradientShader.MakeRadial(skia.Point(0, 0), D["r"],
                                             [argb([0, 0, 0, 0]), argb([0, 0, 0, 0.5])], [0.55, 1.0])
        c.drawCircle(0, 0, D["r"], fill(shader=vig))
        # Chapter ring (minute track)
        C, col = S["chapter"], argb(S["track"])
        c.drawCircle(0, 0, C["rOuter"] + 1, stroke(1.5, col))
        for m in range(60):
            w, major = m * 6, m % 5 == 0
            (x1, y1), (x2, y2) = pt(w, C["rMajor"] if major else C["rMinor"]), pt(w, C["rOuter"])
            c.drawLine(x1, y1, x2, y2, stroke(4 if major else 2, col))

    def _batons(self):
        idx = self.S["indices"]
        out = []
        for h in range(1, 13):
            if h == 6:
                continue                                  # the date window lives at 6
            hw = idx["width"] / 2 * (0.8 if h == 12 else 1)
            for ox in ([-15, 15] if h == 12 else [0]):
                out.append((h * 30, ox, hw))
        return out

    def _draw_applied(self, c):
        """Applied parts: index shadows, indices, logo, name, date frame."""
        S, idx = self.S, self.S["indices"]
        ro, ri = idx["rOuter"], idx["rInner"]
        # Shadows cast by the applied indices
        sh = fill(argb([0, 0, 0]), alpha=0.55)
        sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, S["shadow"]["blur"]))
        c.save()
        c.translate(-self.Ldx * idx["shadowLift"], -self.Ldy * idx["shadowLift"])
        for w, ox, hw in self._batons():
            c.save(); c.rotate(w)
            c.drawPath(poly([(ox - hw, -ro), (ox + hw, -ro), (ox + hw, -ri), (ox - hw, -ri)]), sh)
            c.restore()
        c.restore()
        # Indices: two bevelled halves, each lit from its fixed angle, with a lume strip
        lume = fill(argb(S["lume"]), alpha=0.9)
        for w, ox, hw in self._batons():
            c.save(); c.rotate(w)
            c.drawPath(poly([(ox - hw, -ro), (ox, -ro), (ox, -ri), (ox - hw, -ri)]),
                       fill(self.gold_shade(self.facet_light((w + 180) * DEG))))
            c.drawPath(poly([(ox, -ro), (ox + hw, -ro), (ox + hw, -ri), (ox, -ri)]),
                       fill(self.gold_shade(self.facet_light(w * DEG))))
            c.drawRect(skia.Rect.MakeXYWH(ox - hw * 0.35, -ro + 7, hw * 0.7, ro - ri - 14), lume)
            c.restore()
        # Vusi Dot logo (geometry normalised to the circle the artwork sat in)
        lg = S["logo"]
        c.save(); c.translate(lg["cx"], lg["cy"]); c.scale(lg["scale"], lg["scale"])
        bar, ring = lg["bar"], lg["ring"]
        top = min(bar["y1"], ring["cy"] - ring["r"]) - bar["width"] / 2
        bot = max(bar["y2"], ring["cy"] + ring["r"]) + bar["width"] / 2
        grad = linear(0, top, 0, bot, self.gold_text)
        c.drawLine(bar["x1"], bar["y1"], bar["x2"], bar["y2"], stroke(bar["width"], shader=grad, cap=skia.Paint.kRound_Cap))
        c.drawCircle(ring["cx"], ring["cy"], ring["r"], stroke(ring["width"], shader=grad))
        c.restore()
        # Name
        nm, sub = S["name"], S["subname"]
        self.text(c, nm["text"], 0, nm["y"], nm["size"], "bold", spacing=nm["spacing"],
                  shader_fn=lambda box: bbox_linear(box, (0, 0, 0, 1), self.gold_text))
        self.text(c, sub["text"], 0, sub["y"], sub["size"], "regular", fill(argb(sub["color"])), spacing=sub["spacing"])
        # Date frame (the numbers behind it are drawn per frame)
        d, f = S["date"], S["date"]["frame"]
        box = (d["cx"] - d["w"] / 2 - f, d["cy"] - d["h"] / 2 - f, d["cx"] + d["w"] / 2 + f, d["cy"] + d["h"] / 2 + f)
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect(*box), 7, 7),
                    fill(shader=bbox_linear(box, (0.15, 0.05, 0.85, 0.95), self.gold_ring)))

    def _draw_hub_and_glare(self, c):
        S, g = self.S, self.S["gold"]
        c.drawCircle(0, 0, 18, fill(shader=self._hub_shader(0, 0, 18)))
        c.drawCircle(0, 0, 5, fill(argb(g["lo"])))
        r = S["rehaut"]["rOuter"]
        glare = bbox_linear((-r, -r, r, r), (0.15, 0.05, 0.85, 0.95),
                            [(0, argb([255, 255, 255, 0.13])), (0.45, argb([255, 255, 255, 0]))])
        c.drawCircle(0, 0, r, fill(shader=glare))

    def _hub_shader(self, cx, cy, r):   # domed gold: highlight towards the light (SVG cx 35%, cy 30%)
        g = self.S["gold"]
        return skia.GradientShader.MakeRadial(skia.Point(cx - r + 0.7 * r, cy - r + 0.6 * r), r,
                                              [argb(g["hi"]), argb(g["lo"])], [0, 1])

    # -------- hand geometry (local coords, pointing up). Split down the centre into two facets.
    def _hand_shapes(self):
        H, out = self.S["hands"], {}
        for name in ("hour", "minute"):
            L, T, W = H[name]["length"], H[name]["tail"], H[name]["width"]
            right = [(0, T), (W * 0.22, T), (W * 0.5, -L * 0.22), (0, -L)]
            left = [(-x, y) for x, y in right]
            lume = [(-W * 0.14, -L * 0.28), (W * 0.14, -L * 0.28), (W * 0.05, -L * 0.83), (-W * 0.05, -L * 0.83)]
            out[name] = dict(left=poly(left), right=poly(right), outline=[poly(left + right[::-1])], circles=[], lume=poly(lume))
        s = H["second"]
        L, T, W = s["length"], s["tail"], s["width"]
        right = [(0, T), (W * 0.5, T), (W * 0.5, -L), (0, -L - 3)]
        left = [(-x, y) for x, y in right]
        out["second"] = dict(left=poly(left), right=poly(right), outline=[poly(left + right[::-1])],
                             circles=[(T * 0.62, s["counterweight"]), (-L * 0.78, s["lollipopR"])], lume=None,
                             lume_dot=(-L * 0.78, 6.5))
        return out

    # -------- per-frame drawing
    def _draw_bezel_moving(self, c, bezel_deg):
        S, B = self.S, self.S["bezel"]
        n, half = B["notches"], 180 / B["notches"]
        for i in range(n):            # grip notches: two facets each, shaded from where they are NOW
            w = i * 360 / n
            for side in (-1, 1):
                q = [pt(w + bezel_deg, B["rOuter"]), pt(w + bezel_deg + side * half, B["rOuter"]),
                     pt(w + bezel_deg + side * half, B["gripOuter"]), pt(w + bezel_deg, B["gripOuter"])]
                normal = (w + bezel_deg - 90 + side * B["gripTiltDeg"]) * DEG
                c.drawPath(poly(q), fill(self.gold_shade(self.facet_light(normal, 0.2))))
        eng = argb(S["engrave"])
        c.save(); c.rotate(bezel_deg)
        for m in range(1, 60):
            w, major = m * 6, m % 5 == 0
            (x1, y1), (x2, y2) = pt(w, 446 if major else 452), pt(w, 470)
            c.drawLine(x1, y1, x2, y2, stroke(5 if major else 2.5, eng))
            if m % 10 == 0:
                x, y = pt(w, 424)
                c.save(); c.translate(x, y); c.rotate(w)
                self.text(c, str(m), 0, 0, 32, "bold", fill(eng))
                c.restore()
        c.drawPath(poly([(0, -472), (-22, -432), (22, -432)]), fill(eng))
        c.drawCircle(0, -446, 7, fill(argb(S["lume"])))
        c.restore()

    def _draw_tach(self, c, opacity):
        if opacity <= 0.001:
            return
        S, C, T = self.S, self.S["chapter"], self.S["tach"]
        c.saveLayerAlpha(None, round(255 * opacity))
        r1, r2, w0, w1 = C["rMajor"] - 2, C["rOuter"] + 1, T["redFromDeg"], T["redToDeg"]
        red = skia.Path()
        red.arcTo(skia.Rect(-r2, -r2, r2, r2), w0 - 90, w1 - w0, True)
        red.arcTo(skia.Rect(-r1, -r1, r1, r1), w1 - 90, -(w1 - w0), False)
        red.close()
        c.drawPath(red, fill(argb([212, 32, 32]), alpha=0.9))
        for k in range(9):
            x, y = pt(k * 30, T["zeroR"] if k == 0 else T["numeralR"])
            col = argb([255, 74, 58]) if k >= 7 else argb([242, 244, 234])
            self.text(c, str(k), x, y, T["numeralSize"], "bold", fill(col))
        self.text(c, T["label"], 0, T["labelY"], T["labelSize"], "regular", fill(argb([242, 244, 234])), spacing=2)
        c.restore()

    def _draw_date(self, c, date):
        d = self.S["date"]
        win = skia.Rect.MakeXYWH(d["cx"] - d["w"] / 2, d["cy"] - d["h"] / 2, d["w"], d["h"])
        c.save()
        c.clipRRect(skia.RRect.MakeRectXY(win, 3, 3), skia.ClipOp.kIntersect, True)
        c.drawRect(win, fill(argb([247, 245, 238])))
        first = max(1, math.floor(date) - 1)          # only the numbers that can be visible
        for n in range(first, first + 4):
            y = d["cy"] + (n - date) * d["h"]
            if n == self.S["start"]["date"] + 1:      # the wheel's special cell
                self.text(c, d["tachLabel"], d["cx"], y, d["tachLabelSize"], "bold", fill(argb(d["tachLabelColor"])))
            else:
                self.text(c, str((n - 1) % 31 + 1), d["cx"], y, d["font"], "medium", fill(argb([17, 17, 17])))
        c.drawRect(win, fill(shader=linear(0, win.top(), 0, win.bottom(),
                                           [(0, argb([0, 0, 0, 0.35])), (0.25, argb([0, 0, 0, 0]))])))
        c.restore()

    def _draw_hands(self, c, s):
        S = self.S
        order = [("hour", s["hourDeg"]), ("minute", s["minDeg"]), ("second", s["secDeg"])]
        sh = fill(argb([0, 0, 0]), alpha=S["shadow"]["opacity"])
        sh.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, S["shadow"]["blur"]))
        for name, deg in order:       # shadows first: offset away from the light, more for higher hands
            lift = S["hands"][name]["lift"]
            hs = self.hand_shapes[name]
            c.save(); c.translate(-self.Ldx * lift, -self.Ldy * lift); c.rotate(deg)
            for p in hs["outline"]:
                c.drawPath(p, sh)
            for cy, r in hs["circles"]:
                c.drawCircle(0, cy, r, sh)
            c.restore()
        for name, deg in order:
            hs = self.hand_shapes[name]
            c.save(); c.rotate(deg)
            c.drawPath(hs["right"], fill(self.gold_shade(self.facet_light(deg * DEG))))
            c.drawPath(hs["left"], fill(self.gold_shade(self.facet_light((deg + 180) * DEG))))
            if hs["lume"] is not None:
                c.drawPath(hs["lume"], fill(argb(S["lume"]), alpha=0.92))
            for cy, r in hs["circles"]:
                c.drawCircle(0, cy, r, fill(shader=self._hub_shader(0, cy, r)))
            if hs.get("lume_dot"):
                cy, r = hs["lume_dot"]
                c.drawCircle(0, cy, r, fill(argb(S["lume"])))
            c.restore()

    def _draw_debug(self, c, s):
        hh = int(round((s["H"] % 24) * 3600))
        lines = [f"t {s['t']:.2f}s  {s['phase']}",
                 f"watch {hh // 3600:02d}:{hh // 60 % 60:02d}:{hh % 60:02d}  date {s['date']:.2f}",
                 f"bezel {s['bezel']:.1f}  tach {s['tach']:.2f}" + (f"  rpm {round(s['rpm'])}" if s["rpm"] is not None else "")]
        for i, ln in enumerate(lines):
            self.text(c, ln, -490, -470 + i * 30, 24, "regular", fill(argb([120, 255, 120])), anchor="start")
        x0, y0 = 380, -380                 # arrow pointing towards the light
        c.drawLine(x0, y0, x0 + self.Ldx * 90, y0 + self.Ldy * 90, stroke(6, argb([0, 255, 0])))
        c.drawCircle(x0 + self.Ldx * 90, y0 + self.Ldy * 90, 10, fill(argb([255, 255, 0])))

    def render(self, canvas, s, debug=False):
        canvas.clear(skia.ColorBLACK)
        canvas.save()
        self._to_watch_units(canvas)
        self._blit(canvas, self.img_case)
        self._draw_bezel_moving(canvas, s["bezel"])
        self._blit(canvas, self.img_dial)
        self._draw_tach(canvas, s["tach"])
        self._blit(canvas, self.img_applied)
        self._draw_date(canvas, s["date"])
        self._draw_hands(canvas, s)
        self._blit(canvas, self.img_top)
        if debug:
            self._draw_debug(canvas, s)
        canvas.restore()


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=480, help="output width/height in pixels (default 480)")
    ap.add_argument("--fps", type=int, default=60, help="frames per second (default 60)")
    ap.add_argument("--spec", default=os.path.join(HERE, "watch_spec.js"))
    ap.add_argument("--out", help="output file (default vusi_watch_<size>.mp4, or .png with --frame)")
    ap.add_argument("--frame", type=float, help="render a single PNG at this time in seconds instead of a video")
    ap.add_argument("--debug", action="store_true", help="print the animation state on the image")
    ap.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default 16)")
    a = ap.parse_args()

    spec = load_spec(a.spec)
    tl, rr = Timeline(spec), WatchRenderer(spec, a.size)
    surf = skia.Surface(a.size, a.size)
    canvas = surf.getCanvas()

    if a.frame is not None:
        out = a.out or f"vusi_watch_{a.size}_t{a.frame:.2f}.png"
        rr.render(canvas, tl.state(a.frame), a.debug)
        surf.makeImageSnapshot().save(out, skia.kPNG)
        print("wrote", out)
        return

    out = a.out or f"vusi_watch_{a.size}.mp4"
    n = round(spec["duration"] * a.fps)        # frame n shows t = n/fps; the last frame is one step before the loop point
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
           "-s", f"{a.size}x{a.size}", "-r", str(a.fps), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", out]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        rr.render(canvas, tl.state(i / a.fps), a.debug)
        frame = surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        ff.stdin.write(np.ascontiguousarray(frame).tobytes())
        if i % a.fps == 0:
            print(f"\r{i}/{n} frames", end="", flush=True)
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    print(f"\rwrote {out}: {n} frames, {a.size}x{a.size} @ {a.fps} fps")


if __name__ == "__main__":
    main()
