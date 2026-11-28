#!/usr/bin/env python3
"""
render_coin.py - render the spinning gold coin described in coin_spec.js, using the relief maps made by
make_relief.py (relief_front.png, relief_back.png).

Mirrors the browser preview (coin.html) section by section, with the same function names, so a change in
one is easy to carry across to the other. The video uses the full 2048 px relief maps, samples them
smoothly, and takes videoSupersample x videoSupersample samples per pixel, so it is much cleaner than the
live preview.

Examples
  python render_coin.py                          480x480, 60 fps  -> coin_480.mp4
  python render_coin.py --size 1080              1080x1080        -> coin_1080.mp4
  python render_coin.py --frame 5.5 --size 1080  one PNG at t = 5.5 s (the Ploutos face)

Needs: skia-python, numpy, pillow, and ffmpeg on the PATH (for video).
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
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DEG = math.pi / 180
SPEC = None


def load_spec(path):
    """coin_spec.js is '// comment' lines plus 'const SPEC = { strict JSON };'."""
    text = "".join(ln for ln in open(path, encoding="utf-8") if not ln.lstrip().startswith("//"))
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clamp(x, a=0.0, b=1.0):
    return min(b, max(a, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def smooth_np(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def norm3(v):
    l = math.sqrt(sum(c * c for c in v))
    return [c / l for c in v]


# ================================================================ timeline (mirror of angleAt)

def angle_at(t):
    """Hold the front, half-turn, hold the back, half-turn on round to the front (a whole turn per loop),
    plus a gentle sway with whole cycles per loop."""
    S, D = SPEC["spin"], SPEC["duration"]
    h, u = S["hold"], S["turn"]
    if t < h:
        a = 0
    elif t < h + u:
        a = 180 * smooth((t - h) / u)
    elif t < 2 * h + u:
        a = 180
    else:
        a = 180 + 180 * smooth((t - 2 * h - u) / u)
    return a + S["swayDeg"] * math.sin(2 * math.pi * S["swayCycles"] * t / D)


# ================================================================ relief -> normals (mirror of loadRelief / normals)

def load_relief(name):
    """Height (red + green, 16 bit) and frost (blue) from relief_<name>.png, plus surface normals."""
    a = np.asarray(Image.open(os.path.join(HERE, f"relief_{name}.png")).convert("RGB")).astype(np.float64)
    h = (a[..., 0] * 256 + a[..., 1]) / 65535
    frost = a[..., 2] / 255
    n = h.shape[0]
    C = SPEC["coin"]
    k = C["relief"] / (2 * C["r"] / n) / 2
    hp = np.pad(h, 1, mode="edge")
    dx = (hp[1:-1, 2:] - hp[1:-1, :-2]) * k
    dy = (hp[2:, 1:-1] - hp[:-2, 1:-1]) * k                    # image rows run down
    l = np.sqrt(dx * dx + dy * dy + 1)
    nrm = np.stack([-dx / l, dy / l, 1 / l], -1)               # y up in 3D
    return {"n": n, "h": h.astype(np.float32), "frost": frost.astype(np.float32), "nrm": nrm.astype(np.float32)}


def bilinear(arr, fx, fy):
    """Sample a 2D (or 2D x channels) array at fractional texel positions, smoothly."""
    n = arr.shape[0]
    fx, fy = np.clip(fx - 0.5, 0, n - 1.001), np.clip(fy - 0.5, 0, n - 1.001)
    x0, y0 = fx.astype(np.int64), fy.astype(np.int64)
    tx, ty = fx - x0, fy - y0
    if arr.ndim == 3:
        tx, ty = tx[:, None], ty[:, None]
    a, b = arr[y0, x0], arr[y0, x0 + 1]
    c, d = arr[y0 + 1, x0], arr[y0 + 1, x0 + 1]
    return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty


# ================================================================ gold (mirror of studio / shadeGold)

def studio(rx, ry, rz, soft=False):
    """Brightness of the environment seen in reflection direction (rx, ry, rz). `soft` = the same studio
    seen in a matte (frosted) surface: everything spread out and softened."""
    S = SPEC["studio"]
    if soft:
        sky = S["floor"] + (S["sky"] - S["floor"]) * smooth_np((ry + 0.4) / 1.2)
        box = 0.35 * S["softbox"] * np.exp(-(((rx - S["softboxX"]) / (3 * S["softboxWidth"])) ** 2))
        return sky + box + 0.5 * S["front"] * np.maximum(0, rz)
    sky = S["floor"] + (S["sky"] - S["floor"]) * smooth_np((ry + 0.05) / 0.65) - S["horizon"] * np.exp(-(((ry + 0.02) / 0.06) ** 2))
    box = S["softbox"] * np.exp(-(((rx - S["softboxX"]) / S["softboxWidth"]) ** 2)) * np.clip((ry + 0.6) / 0.6, 0, 1)
    return sky + box + S["front"] * np.maximum(0, rz) ** 2       # soft fill behind the camera


def shade_gold(nx, ny, nz, h, frost):
    """Gold colour (N x 3) for normals in view space: a mirror finish and a frosted finish, blended by frost."""
    G = SPEC["gold"]
    L = norm3(SPEC["light"])
    HV = norm3([L[0], L[1], L[2] + 1])
    diff = np.maximum(0, nx * L[0] + ny * L[1] + nz * L[2])
    nh = np.maximum(0, nx * HV[0] + ny * HV[1] + nz * HV[2])
    rx, ry, rz = 2 * nz * nx, 2 * nz * ny, 2 * nz * nz - 1     # reflect the view ray
    cav = (1 - G["cavity"] * (1 - h))[:, None]                 # low areas a little darker
    base, refl, spec = (np.array(G[k], float) for k in ("base", "reflect", "spec"))
    out = []
    for fin, soft in (("mirror", False), ("frost", True)):
        F = G[fin]
        env = studio(rx, ry, rz, soft)
        col = (base * (F["ambient"] + F["diffuse"] * diff)[:, None] * cav + refl * (env * F["reflection"])[:, None] * cav
               + spec * (nh ** F["shininess"] * F["specular"])[:, None])
        out.append(col)
    f = frost[:, None]
    return out[0] * (1 - f) + out[1] * f


# ================================================================ coin (mirror of coinGeometry / sampleCoin)

def coin_geometry(t):
    C = SPEC["coin"]
    phi = angle_at(t) * DEG
    c, s = math.cos(phi), math.sin(phi)
    front = c >= 0
    ce, se = (c, s) if front else (-c, -s)                     # view the back as a front turned 180
    return {"phi": phi, "c": c, "s": s, "front": front, "ce": ce, "se": se, "a": C["r"] * ce, "xc": C["thickness"] / 2 * se}


def sample_coin(x, y, G, tex):
    """Colour and coverage for arrays of sample points (world units, y down)."""
    C, E = SPEC["coin"], SPEC["edge"]
    R = C["r"]
    v = y / R
    col = np.zeros(x.shape + (3,))
    cover = np.zeros(x.shape, bool)
    ok = np.abs(v) <= 1
    half = np.sqrt(np.clip(1 - v * v, 0, 1))
    face = np.zeros(x.shape, bool)
    if G["a"] > 1e-3:                                          # on the visible face
        u = (x - G["xc"]) / G["a"]
        face = ok & (u * u + v * v <= 1)
        if face.any():
            n = tex["n"]
            fx, fy = (u[face] + 1) / 2 * n, (v[face] + 1) / 2 * n
            nrm = bilinear(tex["nrm"], fx, fy)
            nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
            nx, ny, nz = nrm[:, 0], nrm[:, 1], nrm[:, 2]
            col[face] = shade_gold(nx * G["ce"] + nz * G["se"], ny, -nx * G["se"] + nz * G["ce"],
                                   bilinear(tex["h"], fx, fy), bilinear(tex["frost"], fx, fy))
    edge = ok & ~face & (np.abs(x) <= abs(G["xc"]) + G["a"] * half)
    if edge.any():                                             # the reeded edge: a cylinder round the coin's axis
        Y = -v[edge]
        ue = -(1 if G["s"] >= 0 else -1) * half[edge]           # the side of it facing the viewer
        c = shade_gold(ue * G["c"], Y, -ue * G["s"], np.ones_like(Y), np.zeros_like(Y))
        th = np.arctan2(ue, Y)
        k = E["shade"] * (1 - E["depth"] * (0.5 + 0.5 * np.cos(E["ridges"] * th)))
        col[edge] = c * k[:, None]
    cover = face | edge
    return col, cover


class Renderer:
    def __init__(self, size, supersample):
        self.N, self.S = size, supersample
        self.tex = {"front": load_relief("front"), "back": load_relief("back")}
        self.surf = skia.Surface(size, size)

    def background(self, G):
        B, Sh, C = SPEC["background"], SPEC["shadow"], SPEC["coin"]
        N = self.N
        k = N / 1000
        c = self.surf.getCanvas()
        c.resetMatrix()
        cen = skia.Point(N / 2, N / 2 + B["glowY"] * k)
        c.drawRect(skia.Rect(0, 0, N, N), skia.Paint(Shader=skia.GradientShader.MakeRadial(
            cen, N * 0.75, [skia.Color4f(*(v / 255 for v in B["centre"]), 1), skia.Color4f(*(v / 255 for v in B["edge"]), 1)], [0, 1])))
        # soft shadow: the coin's outline, offset and blurred
        path = skia.Path()
        R, ax, steps = C["r"], abs(G["xc"]), 90
        pts = [(Sh["dx"] + ax + G["a"] * math.sqrt(max(0, 1 - v * v)) + 0.5, Sh["dy"] + v * R) for v in (-1 + 2 * i / steps for i in range(steps + 1))]
        pts += [(Sh["dx"] - ax - G["a"] * math.sqrt(max(0, 1 - v * v)) - 0.5, Sh["dy"] + v * R) for v in (-1 + 2 * i / steps for i in reversed(range(steps + 1)))]
        path.addPoly([skia.Point(N / 2 + px * k, N / 2 + py * k) for px, py in pts], True)
        p = skia.Paint(AntiAlias=True, Color=skia.Color4f(0, 0, 0, Sh["alpha"]))
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, Sh["blur"] * k))
        c.drawPath(path, p)
        return self.surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[..., :3].astype(np.float64)

    def render(self, t):
        G = coin_geometry(t)
        tex = self.tex["front" if G["front"] else "back"]
        C, N, S = SPEC["coin"], self.N, self.S
        img = self.background(G)
        k = N / 1000
        half_w = abs(G["xc"]) + G["a"] + 2
        x0, x1 = max(0, math.floor(N / 2 - half_w * k)), min(N, math.ceil(N / 2 + half_w * k))
        y0, y1 = max(0, math.floor(N / 2 - (C["r"] + 2) * k)), min(N, math.ceil(N / 2 + (C["r"] + 2) * k))
        if x1 > x0:
            offs = (np.arange(S) + 0.5) / S
            acc = np.zeros((y1 - y0, x1 - x0, 3))
            cov = np.zeros((y1 - y0, x1 - x0))
            for oy in offs:                                    # S x S samples per pixel
                for ox in offs:
                    X, Y = np.meshgrid((np.arange(x0, x1) + ox - N / 2) / k, (np.arange(y0, y1) + oy - N / 2) / k)
                    col, cover = sample_coin(X, Y, G, tex)
                    acc += col * cover[..., None]
                    cov += cover
            a = (cov / (S * S))[..., None]
            avg = acc / np.maximum(cov, 1)[..., None]
            img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - a) + np.clip(avg, 0, 255) * a
        return np.clip(np.rint(img), 0, 255).astype(np.uint8)


_R = None


def _init(spec, size, ss):
    global SPEC, _R
    SPEC = spec
    _R = Renderer(size, ss)


def _frame(t):
    return _R.render(t).tobytes()


def main():
    global SPEC
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", type=int, default=480, help="output width/height in pixels (default 480)")
    ap.add_argument("--fps", type=int, default=60, help="frames per second (default 60)")
    ap.add_argument("--spec", default=os.path.join(HERE, "coin_spec.js"))
    ap.add_argument("--out", help="output file (default coin_<size>.mp4, or .png with --frame)")
    ap.add_argument("--frame", type=float, help="render one PNG at this time in seconds instead of a video")
    ap.add_argument("--supersample", type=int, help="samples per pixel each way (default: videoSupersample in the spec)")
    ap.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default 16)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count(), help="frames rendered in parallel")
    a = ap.parse_args()
    SPEC = load_spec(a.spec)
    ss = a.supersample or SPEC["coin"]["videoSupersample"]

    if a.frame is not None:
        out = a.out or f"coin_{a.size}_t{a.frame:.2f}.png"
        Image.fromarray(Renderer(a.size, ss).render(a.frame)).save(out)
        print("wrote", out)
        return

    out = a.out or f"coin_{a.size}.mp4"
    n = round(SPEC["duration"] * a.fps)              # frame i shows t = i/fps; the loop point itself is frame 0
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{a.size}x{a.size}", "-r", str(a.fps), "-i", "-",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    with mp.Pool(a.jobs, initializer=_init, initargs=(SPEC, a.size, ss)) as pool:
        for i, frame in enumerate(pool.imap(_frame, [i / a.fps for i in range(n)], chunksize=2)):
            ff.stdin.write(frame)
            if i % a.fps == 0:
                print(f"\r{i}/{n} frames", end="", flush=True)
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg failed")
    print(f"\rwrote {out}: {n} frames, {a.size}x{a.size} @ {a.fps} fps")


if __name__ == "__main__":
    main()
