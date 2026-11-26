"""Original 3D medallion: domed 2x2 twill carbon centre, chrome beads, carbon outer ring.
make_badge(Rb) -> (rgb float32 HxWx3 in 0..1 display space, alpha float32 HxW), size 2*Rb+2*pad."""
import os
import numpy as np, cv2

def _norm(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)

def _env(R):
    # studio environment: bright soft-box sky, sharp dark horizon, grey floor; slight blue tint
    ry = R[..., 1]  # image y: negative = up
    sky = np.clip(-ry, 0, 1)
    c = np.where(ry < 0,
                 0.55 + 0.45 * sky ** 0.5,
                 0.10 + 0.28 * np.clip(ry * 2.5, 0, 1))
    c = c - 0.45 * np.exp(-(ry / 0.06) ** 2)        # horizon line
    # a vertical soft-box strip on the left
    c = c + 0.35 * np.exp(-((R[..., 0] + 0.45) / 0.12) ** 2) * (ry < 0.2)
    rgb = np.stack([c * 0.93, c * 0.97, c * 1.05], -1)
    return np.clip(rgb, 0, 1.3)

def _streaks(h, w, horiz, rng):
    n = rng.standard_normal((h, w)).astype(np.float32)
    k = (41, 1) if horiz else (1, 41)
    n = cv2.blur(n, k)
    return n / (n.std() + 1e-6)

def make_badge(Rb, ss=3, cell_px=9.0, seed=3, engrave=True, glyph_h=1.04):
    rng = np.random.default_rng(seed)
    pad = 24
    S = (2 * Rb + 2 * pad) * ss
    c0 = S / 2
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    X, Y = (xx - c0) / (Rb * ss), (yy - c0) / (Rb * ss)
    r = np.hypot(X, Y) + 1e-6
    ux, uy = X / r, Y / r

    # zones (in units of Rb)
    D = 0.66          # carbon dome
    B1 = (0.66, 0.73) # inner chrome bead
    RING = (0.73, 0.92)
    B2 = (0.92, 1.00) # outer chrome bezel

    N = np.zeros((S, S, 3), np.float32); N[..., 2] = 1
    # dome normal
    k = 0.30
    m = r < D
    g = 2 * k * r / D ** 2          # dh/dr
    N[m] = _norm(np.stack([g * ux, g * uy, np.ones_like(r)], -1))[m]
    # beads (half torus)
    def bead(a, b, h=1.0):
        mm = (r >= a) & (r < b)
        t = (r - a) / (b - a)
        phi = np.pi * (t - 0.5) * h
        n = np.stack([np.sin(phi) * ux, np.sin(phi) * uy, np.cos(phi)], -1)
        N[mm] = n[mm]
        return mm
    mb1 = bead(*B1, h=0.95)
    mb2 = bead(*B2, h=0.98)
    # outer ring: shallow cone sloping outward-down, slight dish
    mr = (r >= RING[0]) & (r < RING[1])
    tr = (r - RING[0]) / (RING[1] - RING[0])
    s = 0.18 * (tr - 0.5)
    N[mr] = _norm(np.stack([s * ux, s * uy, np.ones_like(r)], -1))[mr]

    L = _norm(np.array([-0.45, -0.75, 0.9], np.float32))
    V = np.array([0, 0, 1], np.float32)
    H = _norm(L + V)
    ndl = np.clip((N * L).sum(-1), 0, 1)
    ndh = np.clip((N * H).sum(-1), 0, 1)
    Rf = np.stack([2 * N[..., 2] * N[..., 0], 2 * N[..., 2] * N[..., 1], 2 * N[..., 2] ** 2 - 1], -1)
    env = _env(Rf)

    # ---- 2x2 twill carbon
    cell = cell_px * ss
    gx, gy = xx / cell, yy / cell
    ix, iy = np.floor(gx).astype(int), np.floor(gy).astype(int)
    fx, fy = gx - ix, gy - iy
    warp = ((ix + iy) % 4) < 2                      # warp (horizontal fibres) on top
    # tow cross-section shading (rounded tows, dark gaps)
    across = np.where(warp, np.sin(np.pi * fy), np.sin(np.pi * fx)).clip(0, 1) ** 0.45
    along_end = np.where(warp, np.minimum(((ix + iy) % 4 == 0) * fx + ((ix + iy) % 4 == 1) * (1 - fx), 1),
                         0)  # unused subtlety
    stH = _streaks(S, S, True, rng); stV = _streaks(S, S, False, rng)
    fib = np.where(warp, stH, stV) * 0.10
    # anisotropic sheen: contrast flips with position around the light (classic carbon look)
    ang = np.arctan2(Y + 0.25, X + 0.2)
    flip = np.cos(2 * ang + 0.5)
    sheen = np.where(warp, 0.5 + 0.38 * flip, 0.5 - 0.38 * flip)
    base = 0.035 + 0.20 * sheen * across * (0.75 + 0.25 * ndl) + fib * across * 0.35
    base = np.clip(base, 0.01, 1)
    carbon = np.stack([base * 0.92, base * 0.96, base * 1.05], -1)
    # clear coat: fresnel env reflection + sharp specular
    fres = 0.04 + 0.5 * (1 - N[..., 2]) ** 5
    coat = env * fres[..., None] * 0.9 + (ndh ** 60 * 0.45 + ndh ** 12 * 0.10)[..., None]
    carbon_lit = carbon + coat

    # dark blue polished metal: env reflection tinted deep blue, highlights stay bright blue-white
    lum = env.mean(-1, keepdims=True)
    DARK_BLUE = np.array([0.04, 0.10, 0.34], np.float32)
    chrome = DARK_BLUE * (0.18 + 1.05 * lum) + (lum ** 4 * 0.35) * np.array([0.55, 0.7, 1.0], np.float32) \
             + (ndh ** 90 * 1.0)[..., None] * np.array([0.75, 0.85, 1.0], np.float32)
    # outer ring carbon slightly darker and with finer weave rotated 0 (same weave continues)
    col = np.zeros((S, S, 3), np.float32)
    col[m] = carbon_lit[m]
    col[mr] = (carbon_lit * 0.8)[mr]
    col[mb1] = chrome[mb1]
    col[mb2] = chrome[mb2]
    # ambient occlusion in grooves next to beads
    for edge in (B1[0], B1[1], B2[0]):
        ao = 1 - 0.55 * np.exp(-((r - edge) / 0.012) ** 2)
        col *= ao[..., None]

    # ---- engraved treble clef (recessed, satin-chrome floor, lit bevel walls)
    if engrave:
        from PIL import Image, ImageDraw, ImageFont
        font = ImageFont.truetype(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts', 'FreeSerif-clef.ttf'), 1200)   # bundled: works on any OS
        g = Image.new('L', (1600, 2000), 0)
        ImageDraw.Draw(g).text((200, 100), '\U0001D11E', font=font, fill=255)
        g = np.array(g); ys, xs = np.nonzero(g > 8)
        g = g[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        h_target = glyph_h * Rb * ss
        sc = h_target / g.shape[0]
        g = cv2.resize(g, (max(1, int(g.shape[1] * sc)), int(h_target)), interpolation=cv2.INTER_AREA)
        mk = np.zeros((S, S), np.uint8)
        y0 = int(round(c0 - g.shape[0] / 2)); x0 = int(round(c0 - g.shape[1] / 2))
        mk[y0:y0 + g.shape[0], x0:x0 + g.shape[1]] = g
        m_ = mk.astype(np.float32) / 255
        mb = cv2.GaussianBlur(m_, (0, 0), 1.6 * ss)
        gy_, gx_ = np.gradient(mb)
        gm = np.hypot(gx_, gy_) + 1e-9
        wall = np.clip(gm / gm.max() * 1.8, 0, 1)
        lit = (gx_ * L[0] + gy_ * L[1]) / gm * wall          # >0: wall faces the light
        # satin chrome floor, slightly darker at top-left (in the recess shadow)
        floor_env = _env(np.stack([np.zeros_like(X) + 0.05 * X, 0.25 + 0.4 * Y, np.ones_like(X)], -1))
        floor = floor_env * 0.55 + 0.04
        shadow_in = np.clip(cv2.GaussianBlur(m_, (0, 0), 2.5 * ss), 0, 1)
        shift = int(2.5 * ss)
        occl = np.roll(np.roll(1 - m_, shift, 0), shift, 1) * m_     # cast shadow from top-left lip
        floor *= (1 - 0.55 * cv2.GaussianBlur(occl, (0, 0), 1.2 * ss))[..., None]
        col = col * (1 - m_[..., None]) + floor * m_[..., None]
        col += (np.clip(lit, 0, 1) ** 1.2 * 0.85)[..., None] * np.array([0.95, 0.98, 1.05], np.float32)
        col *= (1 - 0.6 * np.clip(-lit, 0, 1))[..., None]
        # thin clear-coat glint over the lip
        col += (ndh ** 60 * 0.25 * m_)[..., None]

    alpha = np.clip((1.0 - r) * Rb * ss / 1.5 + 0.5, 0, 1).astype(np.float32)
    col = np.clip(col, 0, 1)
    out_sz = 2 * Rb + 2 * pad
    col = cv2.resize(col, (out_sz, out_sz), interpolation=cv2.INTER_AREA)
    alpha = cv2.resize(alpha, (out_sz, out_sz), interpolation=cv2.INTER_AREA)
    return col.astype(np.float32), alpha.astype(np.float32), pad

if __name__ == '__main__':
    c, a, pad = make_badge(160)
    bgc = np.full_like(c, 0.04)
    img = c * a[..., None] + bgc * (1 - a[..., None])
    cv2.imwrite('badge_test.png', cv2.cvtColor((img * 255).astype(np.uint8), cv2.COLOR_RGB2BGR))

def carbon_background(W, cell_px=14.0, seed=11):
    """Subtle full-frame 2x2 twill carbon, linear-light values (dark), vignetted."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:W, 0:W].astype(np.float32)
    gx, gy = xx / cell_px, yy / cell_px
    ix, iy = np.floor(gx).astype(int), np.floor(gy).astype(int)
    fx, fy = gx - ix, gy - iy
    warp = ((ix + iy) % 4) < 2
    across = np.where(warp, np.sin(np.pi * fy), np.sin(np.pi * fx)).clip(0, 1) ** 0.45
    fib = np.where(warp, _streaks(W, W, True, rng), _streaks(W, W, False, rng)) * 0.08
    c = W / 2
    ang = np.arctan2(yy - c * 0.7, xx - c * 0.8)
    flip = np.cos(2 * ang + 0.4)
    sheen = np.where(warp, 0.5 + 0.4 * flip, 0.5 - 0.4 * flip)
    v = 0.010 + 0.040 * sheen * across + fib * across * 0.03
    # soft overhead light falloff
    rr = np.hypot(xx - c, yy - c * 0.85) / W
    v *= (1.25 - 0.9 * rr).clip(0.3, 1.3)
    return np.clip(np.stack([v * 0.9, v * 0.97, v * 1.12], -1), 0, 1).astype(np.float32)
