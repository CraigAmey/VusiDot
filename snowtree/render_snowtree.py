#!/usr/bin/env python3
"""
render_snowtree.py - render the snowflake Christmas tree animation described in snowtree_spec.js.

The look, the tree geometry and the animation script all come from snowtree_spec.js, shared with the
browser preview (snowtree.html). This file mirrors the preview's code section by section (same function
names) so a change in one is easy to carry across to the other.

Examples
  python render_snowtree.py                          480x480, 60 fps   -> snowtree_480.mp4
  python render_snowtree.py --size 1080              1080x1080         -> snowtree_1080.mp4
  python render_snowtree.py --frame 8.6 --size 1080  one PNG at t = 8.6 s
  python render_snowtree.py --frame 8.6 --debug      same, with the animation state printed on it
  python render_snowtree.py --check                  print values to compare against the browser

Needs: skia-python, numpy, and ffmpeg on the PATH (for video).
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import subprocess
import sys

import numpy as np
import skia

HERE = os.path.dirname(os.path.abspath(__file__))
DEG = math.pi / 180
BUCKETS = 10
SPEC = None          # loaded in main() / worker init


# ================================================================ helpers

def load_spec(path):
    """snowtree_spec.js is '// comment' lines plus 'const SPEC = { strict JSON };'."""
    text = "".join(ln for ln in open(path, encoding="utf-8") if not ln.lstrip().startswith("//"))
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def js_round(x):                      # JavaScript Math.round (halves round up), not Python's banker's rounding
    return math.floor(x + 0.5)


def add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def scale(a, s):
    return [a[0] * s, a[1] * s, a[2] * s]


def norm(a):
    l = math.sqrt(sum(v * v for v in a))
    return scale(a, 1 / l)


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


def color(c, a=1.0):
    return skia.Color4f(c[0] / 255, c[1] / 255, c[2] / 255, clamp(a))


def paint_stroke(c, a, width, blend):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width,
                   StrokeCap=skia.Paint.kRound_Cap, BlendMode=blend)
    p.setColor4f(color(c, a))
    return p


def paint_fill(c, a, blend):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style, BlendMode=blend)
    p.setColor4f(color(c, a))
    return p


# ================================================================ geometry (mirror of buildTree / spear)

def spear(end, d, perp, length, az):
    """A faceted spear-head crystal at a branch end (a rhombus in the branch's plane)."""
    w = length * SPEC["tree"]["tip"]["widthFrac"]
    mid = add(end, scale(d, length * 0.35))
    return {"az": az, "pts": [add(end, scale(d, -length * 0.15)), add(mid, scale(perp, w)),
                              add(end, scale(d, length)), add(mid, scale(perp, -w))]}


def build_tree():
    T = SPEC["tree"]
    segs, tips = [], []
    UP = [0, 1, 0]
    segs.append({"a": [0, T["trunkBottom"], 0], "b": [0, T["trunkTop"], 0], "k": "trunk", "az": None})
    tips.append(spear([0, T["trunkTop"], 0], UP, [1, 0, 0], 26, None))

    for k in range(T["planes"] * 2):
        az = k * 180 / T["planes"]
        out = [math.cos(az * DEG), 0, math.sin(az * DEG)]

        def direction(ang, out=out):  # in-plane direction, `ang` degrees from straight up towards `out`
            return add(scale(UP, math.cos(ang * DEG)), scale(out, math.sin(ang * DEG)))

        def frac(y):
            return (y - T["firstBranchY"]) / (T["lastBranchY"] - T["firstBranchY"])

        def angle_at(y):  # level at the bottom, upswept at the top
            return T["angleBottomDeg"] + (T["angleTopDeg"] - T["angleBottomDeg"]) * frac(y)

        def length_at(y):  # tips trace a cone
            return T["maxReach"] * (T["trunkTop"] - y) / (T["trunkTop"] - T["firstBranchY"]) / math.sin(angle_at(y) * DEG)

        def branch(base, ang, L, az=az, direction=direction):
            """A spine with barbs angled towards its tip; long barbs carry twigs."""
            d = direction(ang)
            end = add(base, scale(d, L))
            segs.append({"a": base, "b": end, "k": "branch", "az": az})
            tips.append(spear(end, d, direction(ang + 90), max(T["tip"]["minLength"], L * T["tip"]["lengthFrac"]), az))
            B, W = T["barbs"], T["twigs"]
            n = max(1, js_round(B["count"] * math.sqrt(L / T["maxReach"])))
            for j in range(n):
                s = B["start"] + (B["end"] - B["start"]) * (0.5 if n == 1 else j / (n - 1))
                p = add(base, scale(d, L * s))
                l = B["lengthFrac"] * L * (1 - 0.75 * (s - B["start"]) / (B["end"] - B["start"]))
                for side in (-1, 1):
                    bd = direction(ang + side * B["angleDeg"])
                    segs.append({"a": p, "b": add(p, scale(bd, l)), "k": "barb", "az": az})
                    if l > W["minBarb"]:
                        for m in range(1, W["count"] + 1):
                            q = add(p, scale(bd, l * m / (W["count"] + 1)))
                            tl = W["lengthFrac"] * l * (1 - m / (W["count"] + 1))
                            for s2 in (-1, 1):
                                segs.append({"a": q, "b": add(q, scale(direction(ang + side * B["angleDeg"] + s2 * W["angleDeg"]), tl)),
                                             "k": "twig", "az": az})

        step = (T["lastBranchY"] - T["firstBranchY"]) / (T["levels"] - 1)
        for i in range(T["levels"]):
            y = T["firstBranchY"] + i * step
            branch([0, y, 0], angle_at(y), length_at(y))
            if i < T["levels"] - 1:
                ym = y + step / 2
                branch([0, ym, 0], angle_at(ym), length_at(ym) * T["minorRatio"])

    # Ornaments: every branch-tip crystal gets one of the accent colours.
    pick = rng(SPEC["accents"]["ornamentSeed"])
    for tp in tips:
        tp["ci"] = -1 if tp["az"] is None else math.floor(pick() * len(SPEC["accents"]["colors"]))
    return {"segs": segs, "tips": tips}


# ================================================================ timeline (mirror of revPerSec / angleAt / stateAt)

def rev_per_sec(t, power=None):
    """Spin speed. `power` shapes the wind-up curve (solved in build_angle_table so the loop closes on whole turns)."""
    M = SPEC["motion"]
    power = SPIN_POWER if power is None else power
    if t < M["spinUpStart"]:
        return M["idleRevPerSec"]
    if t < M["burstAt"]:
        return M["idleRevPerSec"] + (M["peakRevPerSec"] - M["idleRevPerSec"]) * \
            ((t - M["spinUpStart"]) / (M["burstAt"] - M["spinUpStart"])) ** power
    if t < M["burstAt"] + M["dropTime"]:
        return M["peakRevPerSec"] + (M["idleRevPerSec"] - M["peakRevPerSec"]) * smooth((t - M["burstAt"]) / M["dropTime"])
    return M["idleRevPerSec"]


ANGLE_DT = 0.001
ANGLE = None
SPIN_POWER = None


def integrate_angle(power):
    """Angle table (radians): trapezoid integral of the speed - same steps as the browser."""
    n = js_round(SPEC["motion"]["duration"] / ANGLE_DT)
    v = np.array([rev_per_sec(i * ANGLE_DT, power) for i in range(n + 1)])
    a = np.zeros(n + 1)
    a[1:] = np.cumsum(2 * math.pi * ANGLE_DT * 0.5 * (v[:-1] + v[1:]))
    return a


def build_angle_table():
    """The coloured ornaments make the tree look different after anything but a whole turn, so for a seamless
    loop the total rotation must be a whole number of turns. Idle and peak speeds stay as specified; the
    wind-up curve's power is solved by bisection to land on the nearest whole turn, and any tiny residue is
    spread evenly over the loop."""
    global SPIN_POWER
    M, TURN = SPEC["motion"], 2 * math.pi
    target = js_round(integrate_angle(M["spinUpPower"])[-1] / TURN) * TURN
    lo, hi = 0.3, 8.0                          # the total turns decrease as the power increases
    SPIN_POWER = M["spinUpPower"]
    if integrate_angle(lo)[-1] >= target and integrate_angle(hi)[-1] <= target:
        for _ in range(40):
            mid = (lo + hi) / 2
            if integrate_angle(mid)[-1] > target:
                lo = mid
            else:
                hi = mid
        SPIN_POWER = (lo + hi) / 2
    a = integrate_angle(SPIN_POWER)
    a += (target - a[-1]) * np.arange(len(a)) / (len(a) - 1)
    return a


def angle_at(t):
    x = clamp(t / ANGLE_DT, 0, len(ANGLE) - 1)
    i = min(len(ANGLE) - 2, math.floor(x))
    return ANGLE[i] + (ANGLE[i + 1] - ANGLE[i]) * (x - i)


def state_at(t):
    M, B = SPEC["motion"], SPEC["burst"]
    rps, u = rev_per_sec(t), t - M["burstAt"]
    sp = (rps - M["idleRevPerSec"]) / (M["peakRevPerSec"] - M["idleRevPerSec"])
    glow = 1 + M["glowWithSpeed"] * sp + (B["flash"] * math.exp(-u / B["flashDecay"]) if u >= 0 else 0)
    bg = B["bgWithSpeed"] * (sp if u < 0 else 0) + (B["bgFlash"] * math.exp(-u / B["bgFlashDecay"]) if u >= 0 else 0)
    phase = ("idle" if t < M["spinUpStart"] else "spin-up" if t < M["burstAt"]
             else "BURST" if t < M["burstAt"] + M["dropTime"] else "flurry")
    return {"t": t, "theta": angle_at(t), "rps": rps, "glow": glow, "bg": bg, "phase": phase}


# ================================================================ flakes (mirror of buildFlakes / flakeAt)

FLAKE_SHAPES = [   # arm descriptions: [position along arm, barb length] pairs, plus a hexagonal plate
    {"barbs": [[0.45, 0.3], [0.72, 0.2]], "plate": 0},
    {"barbs": [[0.35, 0.18], [0.55, 0.26], [0.78, 0.14]], "plate": 0},
    {"barbs": [[0.6, 0.35]], "plate": 0.28},
    {"barbs": [[0.5, 0.22]], "plate": 0.45},
]


def build_flakes(geo):
    """Each flake's launch state at the burst; flake_at() gives its position later in closed form."""
    B, M = SPEC["burst"], SPEC["motion"]
    rand, tint = rng(B["seed"]), rng(B["seed"] + 1000)

    def rr(ab):
        return ab[0] + (ab[1] - ab[0]) * rand()
    th = angle_at(M["burstAt"])
    c, s, w = math.cos(th), math.sin(th), 2 * math.pi * M["peakRevPerSec"]
    branchy = [sg for sg in geo["segs"] if sg["k"] != "trunk"]
    flakes = []
    for _ in range(B["count"]):     # NB: the order of rand() calls must match the browser exactly
        sg = branchy[math.floor(rand() * len(branchy))]
        f = rand()
        p = [sg["a"][i] + (sg["b"][i] - sg["a"][i]) * f for i in range(3)]
        x, z = p[0] * c + p[2] * s, -p[0] * s + p[2] * c          # where that point is at the burst
        r = math.hypot(x, z) or 1
        fling = B["flingScale"] * rr(B["flingRandom"])
        out = rr(B["outward"])
        fl = {"p0": [x, p[1], z]}
        vx, vz = w * z * fling + x / r * out, -w * x * fling + z / r * out
        fl["v0"] = [vx, rr(B["upward"]), vz]                        # tangential + outward + up
        a = rand() * 2 * math.pi
        spd = rr(B["driftSpeed"])
        fl["drift"] = [math.cos(a) * spd, -rr(B["driftDown"]), math.sin(a) * spd]
        fl["sway"], fl["swayHz"], fl["swayPh"] = rr(B["sway"]), rr(B["swayHz"]), rand() * 6.283
        fl["tumbleHz"], fl["tumblePh"] = rr(B["tumbleHz"]), rand() * 6.283
        fl["spinHz"], fl["rot0"] = rr(B["spinHz"]), rand() * 6.283
        fl["size"] = B["sizeMin"] + (B["sizeMax"] - B["sizeMin"]) * rand() ** 1.6
        fl["shape"] = math.floor(rand() * len(FLAKE_SHAPES))
        fl["ci"] = math.floor(tint() * len(SPEC["accents"]["colors"])) if tint() < SPEC["accents"]["flurryFraction"] else -1
        flakes.append(fl)
    return flakes


def flake_at(fl, t):
    B, M = SPEC["burst"], SPEC["motion"]
    u = t - M["burstAt"]
    if u < 0:
        return None
    k = B["drag"]
    e = 1 - math.exp(-k * u)
    vt = fl["drift"]                                                # velocity once the fling has died away
    pos = [fl["p0"][i] + vt[i] * u + (fl["v0"][i] - vt[i]) * e / k for i in range(3)]
    sw = fl["sway"] * e                                              # sway grows in as the fling dies away
    pos[0] += sw * math.sin(2 * math.pi * fl["swayHz"] * u + fl["swayPh"])
    pos[2] += sw * math.cos(2 * math.pi * fl["swayHz"] * 0.8 * u + fl["swayPh"])
    fade = clamp((M["duration"] - t) / B["fadeOut"]) * clamp(u / 0.05)
    return {"pos": pos, "tumble": 2 * math.pi * fl["tumbleHz"] * u + fl["tumblePh"],
            "rot": fl["rot0"] + 2 * math.pi * fl["spinHz"] * u, "fade": fade}


# ================================================================ projection + shading (mirror of makeView / intensity)

class View:
    def __init__(self, theta, elev_deg):
        self.c, self.s = math.cos(theta), math.sin(theta)
        self.ce, self.se = math.cos(elev_deg * DEG), math.sin(elev_deg * DEG)
        C, L = SPEC["camera"], SPEC["light"]
        self.F, self.Z, self.OY = C["distance"], C["zoom"], C["offsetY"]
        ld = norm([math.sin(L["azimuthDeg"] * DEG), math.sin(L["elevationDeg"] * DEG), math.cos(L["azimuthDeg"] * DEG)])
        self.half = norm(add(ld, [0, 0, 1]))                          # halfway between light and viewer -> glints

    def project(self, p):
        x, z = p[0] * self.c + p[2] * self.s, -p[0] * self.s + p[2] * self.c   # spin about the trunk
        y2, z2 = p[1] * self.ce - z * self.se, p[1] * self.se + z * self.ce     # camera slightly above
        k = self.F / (self.F - z2) * self.Z
        return (x * k, -y2 * k + self.OY, z2)

    def project_np(self, P):                                          # same, for an (n,3) array
        x = P[:, 0] * self.c + P[:, 2] * self.s
        z = -P[:, 0] * self.s + P[:, 2] * self.c
        y2, z2 = P[:, 1] * self.ce - z * self.se, P[:, 1] * self.se + z * self.ce
        k = self.F / (self.F - z2) * self.Z
        return x * k, -y2 * k + self.OY, z2

    def plane_light_np(self, az):
        """face (1 = plane faces camera, 0 = edge-on) and glint for half-planes at azimuths `az` (NaN = trunk)."""
        nx, nz = -np.sin(az * DEG), np.cos(az * DEG)
        rx, rz = nx * self.c + nz * self.s, -nx * self.s + nz * self.c
        face = np.abs(rz)
        glint = np.abs(rx * self.half[0] + rz * self.half[2]) ** SPEC["look"]["glintPower"]
        trunk = np.isnan(az)
        return np.where(trunk, 1.0, face), np.where(trunk, 0.0, glint)


def intensity_np(view, az, depth):
    K = SPEC["look"]
    face, glint = view.plane_light_np(az)
    dz = np.clip((depth + 420) / 840, 0, 1)
    depth_cue = K["depthFar"] + (K["depthNear"] - K["depthFar"]) * dz
    return np.minimum(1.6, depth_cue * (K["edgeOnFloor"] + (1 - K["edgeOnFloor"]) * face) + glint * 0.9)


def accent_color(ci, layer, fallback):
    """Halo = pure accent colour; core = accent warmed with white."""
    if ci < 0:
        return fallback
    A = SPEC["accents"]
    c, w = A["colors"][ci], A["coreWhite"][ci]
    return [v + (255 - v) * w for v in c] if layer == "core" else c


def accent_boost(ci, layer):
    return SPEC["accents"]["haloBoost"][ci] if ci >= 0 and layer == "halo" else 1


# ================================================================ renderer

class Renderer:
    KINDS = ["trunk", "branch", "barb", "twig"]

    def __init__(self, size, elev=None):
        self.N = size
        self.elev = SPEC["camera"]["elevationDeg"] if elev is None else elev
        self.geo = build_tree()
        self.flakes = build_flakes(self.geo)
        segs = self.geo["segs"]
        self.A = np.array([sg["a"] for sg in segs], float)
        self.B = np.array([sg["b"] for sg in segs], float)
        self.az = np.array([np.nan if sg["az"] is None else sg["az"] for sg in segs], float)
        self.kind = np.array([self.KINDS.index(sg["k"]) for sg in segs])
        self.surf_core = skia.Surface(size, size)
        self.surf_halo = skia.Surface(size, size)
        self.surf_main = skia.Surface(size, size)

    def _world_canvas(self, surf):
        c = surf.getCanvas()
        c.resetMatrix()
        c.clear(skia.ColorTRANSPARENT)
        c.translate(self.N / 2, self.N / 2)
        c.scale(self.N / 1000, self.N / 1000)
        return c

    def draw_layer(self, g, view, col, width_mul, alpha_mul, blend, weights, layer):
        T = SPEC["tree"]
        ax, ay, az_ = view.project_np(self.A)
        bx, by, bz = view.project_np(self.B)
        w = np.array([weights[k] for k in self.KINDS])[self.kind]
        I = intensity_np(view, self.az, (az_ + bz) / 2) * w
        bucket = np.minimum(BUCKETS, np.floor(I / 1.6 * BUCKETS + 0.5)).astype(int)
        key = self.kind * 100 + bucket
        # Batch by kind + brightness, in order of first appearance (as the browser's Map does).
        uniq, first = np.unique(key, return_index=True)
        for kv in uniq[np.argsort(first)]:
            kind, bkt = divmod(int(kv), 100)
            if bkt == 0:
                continue
            idx = np.nonzero(key == kv)[0]
            path = skia.Path()
            for i in idx:
                path.moveTo(ax[i], ay[i])
                path.lineTo(bx[i], by[i])
            g.drawPath(path, paint_stroke(col, min(1, alpha_mul * bkt / BUCKETS * 1.6),
                                          T["widths"][self.KINDS[kind]] * width_mul, blend))
        # Spear-head crystals / ornaments: translucent fill plus bright edges.
        for tp in self.geo["tips"]:
            P = [view.project(p) for p in tp["pts"]]
            azv = np.array([np.nan if tp["az"] is None else tp["az"]])
            Iv = min(1, float(intensity_np(view, azv, np.array([P[0][2]]))[0]) / 1.6 * 1.3)
            path = skia.Path()
            path.addPoly([skia.Point(x, y) for x, y, _ in P], True)
            c = accent_color(tp["ci"], layer, col)
            fill_a = 0.35 if tp["ci"] < 0 else SPEC["accents"]["ornamentFill"]
            am = alpha_mul * accent_boost(tp["ci"], layer)
            g.drawPath(path, paint_fill(c, min(1, fill_a * Iv * am), blend))
            g.drawPath(path, paint_stroke(c, min(1, Iv * am), 1.4 * width_mul, blend))

    def draw_star(self, g, view, t, col, width_mul, alpha_mul, blend):
        """Six-armed snowflake star: always faces the viewer and turns slowly in its own plane."""
        S, C = SPEC["star"], SPEC["camera"]
        top = view.project([0, SPEC["tree"]["trunkTop"] + S["radius"] * 0.95, 0])
        R = S["radius"] * C["distance"] / (C["distance"] - top[2]) * C["zoom"]
        rot = t / SPEC["motion"]["duration"] * S["turnsPerLoop"] * 360
        g.save()
        g.translate(top[0], top[1])
        g.rotate(rot)
        s60, c60 = math.sin(60 * DEG), math.cos(60 * DEG)
        for i in range(6):
            g.save()
            g.rotate(i * 60)
            g.drawLine(0, 0, 0, -R, paint_stroke(col, alpha_mul, 3.2 * width_mul, blend))
            p2 = paint_stroke(col, alpha_mul, 2 * width_mul, blend)
            for f, l in ((0.4, 0.32), (0.7, 0.22)):
                for sd in (-1, 1):
                    g.drawLine(0, -R * f, sd * s60 * R * l, -R * f - c60 * R * l, p2)
            g.restore()
        hexagon = skia.Path()
        for i in range(7):
            a = i * math.pi / 3
            (hexagon.lineTo if i else hexagon.moveTo)(math.sin(a) * R * 0.18, -math.cos(a) * R * 0.18)
        g.drawPath(hexagon, paint_stroke(col, alpha_mul, 1.6 * width_mul, blend))
        g.restore()

    def draw_flakes(self, g, world, t, col, width_mul, alpha_mul, layer):
        K, C = SPEC["look"], SPEC["camera"]
        blend = skia.BlendMode.kPlus
        for fl in self.flakes:
            st = flake_at(fl, t)
            if st is None or st["fade"] <= 0:
                continue
            x, y, z = world.project(st["pos"])
            if y > 560 or abs(x) > 560:
                continue
            R = fl["size"] * C["distance"] / (C["distance"] - z) * C["zoom"]
            face = abs(math.cos(st["tumble"]))
            dz = clamp((z + 420) / 840)
            depth_cue = K["depthFar"] + (K["depthNear"] - K["depthFar"]) * dz
            a = st["fade"] * depth_cue * (0.45 + 0.55 * face + 0.8 * face ** 30) * alpha_mul
            g.save()
            g.translate(x, y)
            g.rotate(st["rot"] / DEG)
            g.scale(1, max(0.08, face))            # tumbling: the flake turns edge-on
            g.rotate(-st["rot"] * 0.3 / DEG)
            shp = FLAKE_SHAPES[fl["shape"]]
            path = skia.Path()
            for i in range(6):
                ca, sa = math.cos(i * math.pi / 3), math.sin(i * math.pi / 3)

                def P(u, v, ca=ca, sa=sa):         # arm-local (along, across) -> flake coordinates
                    return (u * sa * R + v * ca * R, -u * ca * R + v * sa * R)
                path.moveTo(*P(0, 0)); path.lineTo(*P(1, 0))
                for f, l in shp["barbs"]:
                    for sd in (-1, 1):
                        path.moveTo(*P(f, 0)); path.lineTo(*P(f + l * 0.5, sd * l * 0.866))
                if shp["plate"]:
                    c2, s2 = math.cos((i + 1) * math.pi / 3), math.sin((i + 1) * math.pi / 3)
                    path.moveTo(*P(shp["plate"], 0)); path.lineTo(shp["plate"] * s2 * R, -shp["plate"] * c2 * R)
            g.drawPath(path, paint_stroke(accent_color(fl["ci"], layer, col), min(1, a * accent_boost(fl["ci"], layer)),
                                          max(0.6, R * 0.09) * width_mul, blend))
            g.restore()

    def draw_debug(self, g, s):
        font = skia.Font(None, 24)
        p = skia.Paint(AntiAlias=True, Color=skia.ColorSetARGB(255, 120, 255, 120))
        lines = [f"t {s['t']:.3f}s  {s['phase']}  {s['rps']:.2f} rev/s",
                 f"angle {(s['theta'] / DEG) % 360:.1f}  glow {s['glow']:.2f}  bg {s['bg']:.2f}"]
        for i, ln in enumerate(lines):
            g.drawString(ln, -490, -460 + i * 30, font, p)

    def render(self, t, debug=False):
        """Render frame t into the main surface and return it."""
        s = state_at(t)
        K, N = SPEC["look"], self.N
        view, world = View(s["theta"], self.elev), View(0, self.elev)
        SRC, PLUS = skia.BlendMode.kSrcOver, skia.BlendMode.kPlus

        core = self._world_canvas(self.surf_core)
        self.draw_layer(core, view, K["core"], 1, 1, SRC, SPEC["tree"]["coreWeight"], "core")   # overlaps don't pile up
        self.draw_star(core, view, t, K["core"], 1, 1, SRC)
        self.draw_flakes(core, world, t, K["core"], 1, 1, "core")
        halo = self._world_canvas(self.surf_halo)
        self.draw_layer(halo, view, K["halo"], 1.8, K["haloAlpha"] * s["glow"], PLUS, SPEC["tree"]["haloWeight"], "halo")
        self.draw_star(halo, view, t, K["halo"], 2.4, min(1, s["glow"]), PLUS)
        self.draw_flakes(halo, world, t, K["halo"], 2.2, 0.8, "halo")

        m = self.surf_main.getCanvas()
        m.resetMatrix()
        # Background: dark navy fading to black.
        bgp = skia.Paint(Shader=skia.GradientShader.MakeRadial(
            skia.Point(N / 2, N / 2), N * 0.72, [color(SPEC["background"]["inner"]), color(SPEC["background"]["outer"])], [0, 1]))
        m.drawRect(skia.Rect(0, 0, N, N), bgp)
        # Background lit by the tree's energy: builds a little with speed, flashes at the burst.
        if s["bg"] > 0.002:
            B = SPEC["burst"]
            a = min(1, s["bg"])
            cy = N / 2 + B["bgCenterY"] * N / 1000
            fp = skia.Paint(BlendMode=PLUS, Shader=skia.GradientShader.MakeRadial(
                skia.Point(N / 2, cy), N * 0.75,
                [color(B["bgColor"], a), color(B["bgColor"], a * 0.35), color(B["bgColor"], 0)], [0, 0.45, 1]))
            m.drawRect(skia.Rect(0, 0, N, N), fp)
        # Glow = wide blurred halo + tight blurred halo + sharp core, all added together.
        halo_img, core_img = self.surf_halo.makeImageSnapshot(), self.surf_core.makeImageSnapshot()
        for sigma in (K["blurFar"] * N / 1000, K["blurNear"] * N / 1000):
            m.drawImage(halo_img, 0, 0, skia.SamplingOptions(),
                        skia.Paint(BlendMode=PLUS, ImageFilter=skia.ImageFilters.Blur(sigma, sigma)))
        m.drawImage(core_img, 0, 0, skia.SamplingOptions(), skia.Paint(BlendMode=PLUS))
        if debug:
            m.save(); m.translate(N / 2, N / 2); m.scale(N / 1000, N / 1000)
            self.draw_debug(m, s)
            m.restore()
        return self.surf_main


# ================================================================ main

_R = None


def _init_worker(spec, size, debug):
    global SPEC, ANGLE, _R, _DEBUG
    SPEC = spec
    ANGLE = build_angle_table()
    _R, _DEBUG = Renderer(size), debug


def _render_frame(t):
    surf = _R.render(t, _DEBUG)
    return surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType).tobytes()


def main():
    global SPEC, ANGLE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=480, help="output width/height in pixels (default 480)")
    ap.add_argument("--fps", type=int, default=60, help="frames per second (default 60)")
    ap.add_argument("--spec", default=os.path.join(HERE, "snowtree_spec.js"))
    ap.add_argument("--out", help="output file (default snowtree_<size>.mp4, or .png with --frame)")
    ap.add_argument("--frame", type=float, help="render one PNG at this time in seconds instead of a video")
    ap.add_argument("--debug", action="store_true", help="print the animation state on the image")
    ap.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default 16)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count(), help="frames rendered in parallel")
    ap.add_argument("--check", action="store_true", help="print values for comparison with the browser preview")
    a = ap.parse_args()

    SPEC = load_spec(a.spec)
    ANGLE = build_angle_table()

    if a.check:      # compare these with the same expressions evaluated in the browser preview
        geo = build_tree()
        fl = build_flakes(geo)
        r = rng(11)
        print("rng(11):", [round(r(), 9) for _ in range(3)])
        print("segments", len(geo["segs"]), "crystals", len(geo["tips"]), "ornament colours", [tp["ci"] for tp in geo["tips"][:12]])
        print("angle at end (deg)", round(angle_at(SPEC["motion"]["duration"]) / DEG, 6), "wind-up power", round(SPIN_POWER, 6))
        st = flake_at(fl[17], 10.0)
        print("flake17 @10s", [round(v, 4) for v in st["pos"]], round(st["tumble"], 4), fl[17]["ci"], fl[17]["shape"])
        return

    if a.frame is not None:
        out = a.out or f"snowtree_{a.size}_t{a.frame:.2f}.png"
        Renderer(a.size).render(a.frame, a.debug).makeImageSnapshot().save(out, skia.kPNG)
        print("wrote", out)
        return

    out = a.out or f"snowtree_{a.size}.mp4"
    n = js_round(SPEC["motion"]["duration"] * a.fps)    # frame i shows t = i/fps; the loop point itself is frame 0
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
           "-s", f"{a.size}x{a.size}", "-r", str(a.fps), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", out]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with mp.Pool(a.jobs, initializer=_init_worker, initargs=(SPEC, a.size, a.debug)) as pool:
        for i, frame in enumerate(pool.imap(_render_frame, [i / a.fps for i in range(n)], chunksize=4)):
            ff.stdin.write(frame)
            if i % a.fps == 0:
                print(f"\r{i}/{n} frames", end="", flush=True)
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    print(f"\rwrote {out}: {n} frames, {a.size}x{a.size} @ {a.fps} fps")


if __name__ == "__main__":
    main()
