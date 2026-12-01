"""
Seamless-loop radial music visualizer - 1080x1080, 10 s (5 bars at 120 BPM).
1. Synthesizes a loopable EDM clip: groove (bars 1-3) -> breakdown (bar 4) -> build (bar 5) -> back to the drop.
   Audio is rendered over two cycles and the second (steady-state) cycle is kept, so tails wrap around.
2. Analyzes it into log-spaced frequency bands, one analysis per video frame (circular padding).
3. Renders radial glowing bars: lowest freq at -90 deg (left), highest at +90 deg (right), sweeping
   through the top, mirrored about the horizontal axis; blue -> green -> red from inner ring to edge.
   One warm-up pass runs first so smoothing/particle state at frame 0 matches the end of the loop.
"""
import numpy as np, subprocess, cv2, sys
from scipy.signal import butter, sosfilt

SR, DUR, W = 44100, 10.0, 1080
FPS = 60
OUT = 'radial_visualizer.mp4'
for k_, a_ in enumerate(sys.argv):
    if a_ == '--fps': FPS = int(sys.argv[k_ + 1])
    if a_ == '--out': OUT = sys.argv[k_ + 1]
# The motion was tuned at 30 fps. Everything that moves or decays "per frame" is scaled by S so it moves the
# same amount per second at any frame rate: a step x becomes x*S, a per-frame factor f becomes f**S.
S = 30 / FPS
rng = np.random.default_rng(7)
N = int(SR * DUR)
N2 = 2 * N
t = np.arange(N2) / SR          # two identical cycles; keep the second
tl = t % DUR                    # time within the loop

# ------------------------------------------------------------------ audio synthesis
BPM = 120
BEAT = 60 / BPM                 # 0.5 s
BAR = 4 * BEAT                  # 2 s
BREAK, BUILD = 3 * BAR, 4 * BAR # 6 s, 8 s

def note(m): return 440 * 2 ** ((m - 69) / 12)
def lp(x, fc, order=4): return sosfilt(butter(order, fc, 'low', fs=SR, output='sos'), x)
def hp(x, fc, order=4): return sosfilt(butter(order, fc, 'high', fs=SR, output='sos'), x)
def bp(x, lo, hi): return sosfilt(butter(2, [lo, hi], 'band', fs=SR, output='sos'), x)
def sawp(ph): return 2 * (ph % 1) - 1
def cyc(times): return [s + c * DUR for c in (0, 1) for s in times]
def smooth_gate(g, n=300): return np.convolve(g, np.ones(n) / n, 'same')

def env_hits(times, attack, decay, length):
    e = np.zeros(N2)
    L = int(length * SR); k = np.arange(L) / SR
    shape = np.minimum(k / attack, 1) * np.exp(-k / decay)
    for s in times:
        i = int(round(s * SR))
        if i >= N2: continue
        n = min(L, N2 - i); e[i:i + n] = np.maximum(e[i:i + n], shape[:n])
    return e

groove = tl < BREAK
breakdown = (tl >= BREAK) & (tl < BUILD)
build_m = tl >= BUILD
ramp = np.clip((tl - BUILD) / BAR, 0, 1)
beats_l = np.arange(0, DUR, BEAT)
six_l = np.arange(0, DUR, BEAT / 4)

# Am  F  C  G  E (the E bar is the build, resolving back to Am at the loop point)
roots = [33, 29, 36, 31, 28]
chords = [[57, 60, 64], [53, 57, 60], [55, 60, 64], [55, 59, 62], [56, 59, 64]]
bar_idx = np.minimum((tl // BAR).astype(int), 4)
tb = tl - bar_idx * BAR                       # time within bar (phases reset each bar)

# kick: four on the floor through the groove
kick_l = [b for b in beats_l if b < BREAK]
click = rng.standard_normal(int(0.4 * SR))
kick = np.zeros(N2)
for s in cyc(kick_l):
    i = int(round(s * SR)); L = min(int(0.4 * SR), N2 - i); k = np.arange(L) / SR
    f = 45 + 110 * np.exp(-k / 0.03)
    ph = 2 * np.pi * np.cumsum(f) / SR
    kick[i:i + L] += np.sin(ph) * np.exp(-k / 0.16) + 0.3 * click[:L] * np.exp(-k / 0.004)
pump = 1 - 0.85 * env_hits(cyc(kick_l), 0.002, 0.11, 0.4)

# bass: bright + sub in the groove, dark and swelling in the build, silent in the breakdown
fb = np.array([note(roots[b] + 12) for b in range(5)])[bar_idx]
bph = fb * tb
braw = sawp(bph) + sawp(bph * 1.007)
bass = lp(braw, 900) * 0.35 + np.sin(2 * np.pi * bph / 2) * 0.5
bass = bass * smooth_gate(groove.astype(float)) + lp(braw, 180) * 0.35 * ramp * smooth_gate(build_m.astype(float))
bass *= pump

# supersaw chords: 8th-note stabs in the groove, sustained in breakdown, swelling in the build
pad = np.zeros(N2)
for b in range(5):
    m = bar_idx == b
    for n_ in chords[b]:
        for d in (-0.12, -0.05, 0, 0.05, 0.12):
            pad[m] += sawp(note(n_ + d) * tb + rng.random())[m]
pad /= 15
stab = env_hits(cyc([s for s in np.arange(0, BREAK, BEAT / 2)]), 0.004, 0.13, 0.3)
pad_env = np.where(groove, stab, np.where(breakdown, 0.55, 0.35 + 0.3 * ramp))
pad = lp(pad * pad_env, 5500) * pump

# arpeggio: 16ths over chord tones, filter closes in the breakdown and opens through the build
arp = np.zeros(N2)
pat = [0, 1, 2, 1]
note_len = int(0.12 * SR); kk = np.arange(note_len) / SR
for j, s in enumerate(six_l):
    b = min(int(s // BAR), 4)
    f = note(chords[b][pat[j % 4]] + 12 * (1 + (j // 4) % 2))
    w = (np.sign(np.sin(2 * np.pi * f * kk)) * 0.5 + np.sin(2 * np.pi * 2 * f * kk) * 0.3) * np.exp(-kk / 0.05)
    for s2 in cyc([s]):
        i = int(round(s2 * SR)); n = min(note_len, N2 - i); arp[i:i + n] += w[:n]
wA = np.where(groove, 1.0, np.where(breakdown, 0.0, ramp))
arp = (lp(arp, 2200) * (1 - wA) + lp(arp, 9000) * wA) * 0.18

# drums: hats, claps, snare roll into the drop
noise = np.tile(rng.standard_normal(N), 2)
hc_l = [s for j, s in enumerate(six_l) if not (BREAK <= s < BUILD) or j % 2 == 0]
hat_c = hp(noise, 7000) * env_hits(cyc(hc_l), 0.001, 0.015, 0.06) * 0.25
hat_o = hp(noise, 6000) * env_hits(cyc([b + BEAT / 2 for b in beats_l if b < BREAK]), 0.002, 0.08, 0.25) * 0.35
clap_l = [b for k_, b in enumerate(beats_l) if b < BREAK and k_ % 2 == 1]
clap = bp(noise, 900, 3500) * env_hits(cyc(clap_l), 0.002, 0.07, 0.3) * 0.9
roll = list(np.arange(BUILD, BUILD + 1.0, BEAT / 2)) + list(np.arange(BUILD + 1.0, BUILD + 1.5, BEAT / 4)) \
       + list(np.arange(BUILD + 1.5, DUR, BEAT / 8))
clap += bp(noise, 600, 5000) * env_hits(cyc(roll), 0.001, 0.04, 0.15) * (0.25 + 0.75 * ramp) * 0.6 * build_m

# riser through the build (phase is analytic so every cycle is identical)
tau = np.clip(tl - BUILD, 0, None)
renv = ramp ** 2 * build_m
riser = np.sin(2 * np.pi * (200 * tau + 250 * tau ** 3)) * 0.15 * renv + hp(noise, 2000) * renv * 0.2
# impacts: big crash on the drop (loop start), softer one into the breakdown
crash = hp(noise, 3000) * (env_hits(cyc([0.0]), 0.001, 0.6, 2.0) * 0.4 + env_hits(cyc([BREAK]), 0.001, 0.5, 1.6) * 0.22)

mix2 = kick * 0.9 + bass + pad * 0.9 + arp + hat_c + hat_o + clap + riser + crash
mix = mix2[N:]                                   # steady-state second cycle
mix = np.tanh(1.4 * mix / np.max(np.abs(mix)))
mix = 0.95 * mix / np.max(np.abs(mix))
wide = (pad * 0.9 + arp)[N:]
side = np.roll(wide, int(0.012 * SR)) - wide     # circular, so it wraps cleanly
stereo = np.stack([mix + 0.08 * side, mix - 0.08 * side], 1)
stereo = 0.95 * stereo / np.max(np.abs(stereo))
pcm = (stereo * 32767).astype('<i2')
with open('track.raw', 'wb') as f: f.write(pcm.tobytes())

# ------------------------------------------------------------------ analysis
NB = 96                     # bands per half circle
FFT = 4096
win = np.hanning(FFT)
freqs = np.fft.rfftfreq(FFT, 1 / SR)
edges = np.geomspace(32, 15000, NB + 1)
centers = np.sqrt(edges[:-1] * edges[1:])
tilt = 3.0 * np.log2(centers / 100)               # +3 dB/oct so highs are visible
padded = np.concatenate([mix[-FFT:], mix, mix[:FFT]])   # circular: loop-aware
nfr = int(DUR * FPS)
raw = np.zeros((nfr, NB)); bass_e = np.zeros(nfr); wave = []
for i in range(nfr):
    c = int(i / FPS * SR) + FFT
    seg = padded[c - FFT // 2: c + FFT // 2] * win
    P = np.abs(np.fft.rfft(seg)) ** 2
    for b in range(NB):
        m = (freqs >= edges[b]) & (freqs < edges[b + 1])
        raw[i, b] = P[m].mean() if m.any() else np.interp(centers[b], freqs, P)
    bass_e[i] = P[(freqs > 30) & (freqs < 140)].sum()
    wave.append(padded[c - 1024: c + 1024].copy())
db = 10 * np.log10(raw + 1e-12) + tilt
db -= np.percentile(db, 99.5)
lvl = np.clip((db + 55) / 55, 0, 1) ** 1.7
lvl = cv2.GaussianBlur(lvl.astype(np.float32), (3, 1), 0.7)   # slight smoothing across bands
bass_e = np.log10(bass_e + 1e-9); bass_e = np.clip((bass_e - np.percentile(bass_e, 20)) /
                                                   (bass_e.max() - np.percentile(bass_e, 20)), 0, 1)
LAG = max(1, round(1 / S))                        # compare with the frame 1/30 s earlier, as at 30 fps
onset = np.maximum(bass_e - np.roll(bass_e, LAG), 0)
kick = (onset > 0.18) & ~(np.roll(onset, 1) > 0.18)   # one burst per kick: only the first frame over threshold

# ------------------------------------------------------------------ render setup
cx = cy = W / 2
R, R0 = 500, 142                       # outer edge, inner ring
yy, xx = np.mgrid[0:W, 0:W].astype(np.float32)
rr = np.hypot(xx - cx, yy - cy)
u = np.clip((rr - R0) / (R - R0), 0, 1)
# linear blue -> green -> red along the radius
BLUE, GREEN, RED = np.array([0.15, 0.40, 1.0]), np.array([0.10, 1.0, 0.35]), np.array([1.0, 0.12, 0.10])
a = np.clip(u * 2, 0, 1)[..., None]; b_ = np.clip(u * 2 - 1, 0, 1)[..., None]
cmap = np.where(u[..., None] < 0.5, BLUE * (1 - a) + GREEN * a, GREEN * (1 - b_) + RED * b_).astype(np.float32)

# background: deep navy vignette + faint rings
from badge import carbon_background
bg = carbon_background(W)
vig = np.exp(-(rr / 620) ** 2)
bg += np.array([0.006, 0.010, 0.028], np.float32) * vig[..., None] * 1.5
rings = np.zeros((W, W), np.uint8)
for r_ in np.linspace(R0, R, 6): cv2.circle(rings, (540, 540), int(r_), 255, 1, cv2.LINE_AA)
bg += (rings / 255.0)[..., None].astype(np.float32) * cmap * 0.06
stars = np.zeros((W, W), np.float32)
sx, sy = rng.integers(0, W, 260), rng.integers(0, W, 260)
star_b = rng.random(260) * 0.5 + 0.2
star_ph = rng.random(260) * 6.28
outside = rr > R + 12

from badge import make_badge
RB = 136
BADGE, BALPHA, BPAD = make_badge(RB)
B0 = int(cx) - RB - BPAD
bs = BADGE.shape[0]
SHADOW = np.zeros((W, W), np.float32)
SHADOW[B0 + 9:B0 + 9 + bs, B0 + 5:B0 + 5 + bs] = BALPHA
SHADOW = cv2.GaussianBlur(SHADOW, (0, 0), 9)
angles = np.deg2rad(-90 + (np.arange(NB) + 0.5) * 180 / NB)   # clockwise from top
sin_a, cos_a = np.sin(angles), np.cos(angles)

def pt(r, s, c, mirror):
    return (int(round((cx + r * s) * 16)), int(round((cy + (r * c if mirror else -r * c)) * 16)))

def glow(img):
    small = cv2.resize(img, (W // 4, W // 4), interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(small, (0, 0), 2.5) * 1.0 + cv2.GaussianBlur(small, (0, 0), 7) * 0.9 \
        + cv2.GaussianBlur(small, (0, 0), 18) * 0.7
    return cv2.resize(g, (W, W), interpolation=cv2.INTER_LINEAR)

# particles
P_pos = np.zeros((0, 2)); P_vel = np.zeros((0, 2)); P_life = np.zeros(0)
shock = []   # (radius, strength)

STILL = float(sys.argv[sys.argv.index('--still') + 1]) if '--still' in sys.argv else None
ff = None if STILL is not None else subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error',
                       '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{W}', '-r', str(FPS), '-i', '-',
                       '-f', 's16le', '-ar', str(SR), '-ac', '2', '-i', 'track.raw',
                       '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p',
                       '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart',
                       OUT], stdin=subprocess.PIPE)

disp = np.zeros(NB); peak = np.zeros(NB); peak_v = np.zeros(NB)
for it in range(2 * nfr):                     # pass 1 warms up state, pass 2 is recorded
    i = it % nfr
    writing = it >= nfr
    tt = i / FPS
    target = lvl[i]
    disp = np.where(target > disp, disp + (target - disp) * (1 - 0.25 ** S), disp * 0.86 ** S + target * (1 - 0.86 ** S))
    falling = disp < peak
    peak_v = np.where(falling, peak_v + 0.0025 * S * S, 0)
    peak = np.where(falling, peak - peak_v, disp)

    be = bass_e[i]
    # --- shockwave rings + sparks on kicks (seeded per frame so both passes match)
    if kick[i]:
        fr = np.random.default_rng(1000 + i)
        shock.append([R0, 1.0])
        k = 70
        ang = fr.random(k) * 2 * np.pi
        spd = (fr.random(k) * 9 + 5) * S
        P_pos = np.vstack([P_pos, np.stack([cx + R0 * np.cos(ang), cy + R0 * np.sin(ang)], 1)])
        P_vel = np.vstack([P_vel, np.stack([np.cos(ang) * spd, np.sin(ang) * spd], 1)])
        P_life = np.concatenate([P_life, np.ones(k)])
    shock_draw = [(s_[0], s_[1]) for s_ in shock]
    for s_ in shock:
        s_[0] += 22 * S; s_[1] *= 0.86 ** S
    shock = [s_ for s_ in shock if s_[0] < R + 40 and s_[1] > 0.05]
    P_draw = (P_pos.copy(), P_life.copy())
    P_pos += P_vel; P_vel *= 0.975 ** S; P_life *= 0.95 ** S
    keep = (P_life > 0.06) & (np.hypot(P_pos[:, 0] - cx, P_pos[:, 1] - cy) < R + 30)
    P_pos, P_vel, P_life = P_pos[keep], P_vel[keep], P_life[keep]
    if not writing:
        continue
    # --- bars mask
    mask = np.zeros((W, W), np.uint8)
    dots = np.zeros((W, W), np.uint8)
    thick = 5
    half = np.deg2rad(180 / NB) * 0.30
    for b in range(NB):
        r1 = R0 + 4 + disp[b] * (R - R0 - 4)
        rp = R0 + 4 + peak[b] * (R - R0 - 4)
        a0 = angles[b]
        for m in (False, True):
            sg = 1 if m else -1
            quad = []
            for (r_, aa) in ((R0 + 4, a0 - half), (r1, a0 - half), (r1, a0 + half), (R0 + 4, a0 + half)):
                quad.append((int((cx + r_ * np.sin(aa)) * 16), int((cy - sg * r_ * np.cos(aa)) * 16)))
            cv2.fillConvexPoly(mask, np.array(quad, np.int32), 255, cv2.LINE_AA, 4)
            if peak[b] > 0.04:
                cv2.circle(dots, pt(rp + 7, sin_a[b], cos_a[b], m), int(2.2 * 16), 255, -1, cv2.LINE_AA, 4)
    mk = (mask / 255.0).astype(np.float32)[..., None]
    bars = cmap * mk
    # brighter cores toward the tip
    bars *= (0.55 + 0.45 * u[..., None])

    fx = np.zeros((W, W), np.uint8)
    for rad_, st_ in shock_draw:
        cv2.circle(fx, (540 * 16, 540 * 16), int(rad_ * 16), int(140 * st_), 3, cv2.LINE_AA, 4)
    for p, l in zip(*P_draw):
        cv2.circle(fx, (int(p[0] * 16), int(p[1] * 16)), int(2.2 * 16), int(255 * l), -1, cv2.LINE_AA, 4)
    fxf = (fx / 255.0).astype(np.float32)[..., None] * cmap

    # --- outer rim + inner ring
    rim = np.zeros((W, W), np.uint8)
    cv2.circle(rim, (540, 540), R + 6, 255, 2, cv2.LINE_AA)
    rimc = (rim / 255.0).astype(np.float32)[..., None] * RED.astype(np.float32) * (0.25 + 0.5 * be)
    # rotating tick ring outside the circle
    ticks = np.zeros((W, W), np.uint8)
    rot = np.pi * tt / DUR                 # 60 ticks per loop -> identical at the seam
    for k in range(120):
        aa = rot + k * 2 * np.pi / 120
        r_in = R + 14 + (6 if k % 10 == 0 else 0)
        p1 = (int((cx + (R + 12) * np.cos(aa)) * 16), int((cy + (R + 12) * np.sin(aa)) * 16))
        p2 = (int((cx + (r_in + 8) * np.cos(aa)) * 16), int((cy + (r_in + 8) * np.sin(aa)) * 16))
        cv2.line(ticks, p1, p2, 255, 1, cv2.LINE_AA, 4)
    tickc = (ticks / 255.0).astype(np.float32)[..., None] * np.array([0.35, 0.45, 0.8], np.float32) * (0.35 + 0.4 * be)

    # --- centre: static badge; only a halo behind it pulses with the bass
    core = (np.exp(-((rr - RB - 2) / 10) ** 2) * (0.25 + 1.1 * be)).astype(np.float32)[..., None] * BLUE.astype(np.float32)

    dotc = (dots / 255.0).astype(np.float32)[..., None] * cmap * 1.3

    # --- twinkling stars outside the circle
    st = np.zeros((W, W), np.float32)
    st[sy, sx] = star_b * (0.6 + 0.4 * np.sin(2 * np.pi * 5 * tt / DUR + star_ph)) * (0.6 + 0.6 * be)
    st[~outside] = 0
    st = cv2.GaussianBlur(st, (0, 0), 0.8)[..., None] * np.array([0.7, 0.8, 1.0], np.float32)

    emit = bars + dotc + fxf + core + rimc + tickc
    frame = bg + st + emit + glow(bars + dotc + fxf + rimc) * (0.45 + 0.45 * be) + glow(core) * 0.35
    # filmic tone map
    frame = 1 - np.exp(-frame * 1.0)
    dsp = np.clip(frame, 0, 1) ** (1 / 1.1)
    dsp *= (1 - 0.65 * SHADOW)[..., None]
    a_ = BALPHA[..., None]; reg = dsp[B0:B0 + bs, B0:B0 + bs]
    reg[:] = reg * (1 - a_) + np.clip(BADGE * (0.9 + 0.22 * be), 0, 1) * a_
    out = (dsp * 255).astype(np.uint8)
    if STILL is not None and i == int(STILL * FPS):
        cv2.imwrite('still_badge.png', cv2.cvtColor(out, cv2.COLOR_RGB2BGR)); sys.exit(0)
    if ff: ff.stdin.write(out.tobytes())
    if i % FPS == 0: print(it, file=sys.stderr, flush=True)
ff.stdin.close(); ff.wait()
print('done')
