"""
Radial music visualizer — 1080x1080, 10 s.
1. Synthesizes a dynamic 128 BPM EDM-style clip (build-up -> drop -> break -> final hit).
2. Analyzes it into log-spaced frequency bands at 30 fps.
3. Renders radial glowing bars: lowest freq at -90 deg (left), highest at +90 deg (right),
   sweeping through the top, mirrored about the horizontal axis.
   Colour runs blue -> green -> red linearly from the inner ring to the circle edge.
"""
import numpy as np, subprocess, cv2, sys
from scipy.signal import butter, sosfilt

SR, DUR, FPS, W = 44100, 10.0, 30, 1080
rng = np.random.default_rng(7)
N = int(SR * DUR)
t = np.arange(N) / SR

# ------------------------------------------------------------------ audio synthesis
BPM = 128
BEAT = 60 / BPM
BAR = 4 * BEAT
DROP = 2 * BAR                 # 3.75 s
BREAK0, BREAK1 = 7.5, 8.2      # short breakdown before final hit

def note(m): return 440 * 2 ** ((m - 69) / 12)
def lp(x, fc, order=4): return sosfilt(butter(order, fc, 'low', fs=SR, output='sos'), x)
def hp(x, fc, order=4): return sosfilt(butter(order, fc, 'high', fs=SR, output='sos'), x)
def bp(x, lo, hi): return sosfilt(butter(2, [lo, hi], 'band', fs=SR, output='sos'), x)
def saw(f, ph=0): return 2 * ((f * t + ph) % 1) - 1

def env_hits(times, attack, decay, length):
    e = np.zeros(N)
    L = int(length * SR); k = np.arange(L) / SR
    shape = np.minimum(k / attack, 1) * np.exp(-k / decay)
    for s in times:
        i = int(s * SR)
        if i >= N: continue
        n = min(L, N - i); e[i:i + n] = np.maximum(e[i:i + n], shape[:n])
    return e

beats = np.arange(0, DUR, BEAT)
sixteenths = np.arange(0, DUR, BEAT / 4)
in_break = lambda s: BREAK0 <= s < BREAK1

# chord roots per bar: Am F C G  (A1, F1, C2, G1)
roots = [33, 29, 36, 31]
chords = [[57, 60, 64], [53, 57, 60], [55, 60, 64], [55, 59, 62]]
bar_idx = (t // BAR).astype(int) % 4

# kick (only after drop, 4 on the floor) + a single kick at final hit
kick_times = [b for b in beats if b >= DROP and not in_break(b)]
kick = np.zeros(N)
for s in kick_times:
    i = int(s * SR); L = min(int(0.4 * SR), N - i); k = np.arange(L) / SR
    f = 45 + 110 * np.exp(-k / 0.03)
    ph = 2 * np.pi * np.cumsum(f) / SR
    kick[i:i + L] += np.sin(ph) * np.exp(-k / 0.16) + 0.3 * rng.standard_normal(L) * np.exp(-k / 0.004)

# sidechain pump
pump = 1 - 0.85 * env_hits(kick_times, 0.002, 0.11, 0.4)

# bass: detuned saws on root, filtered; opens up across the build
bass_f = np.array([note(roots[b] + 12) for b in bar_idx])
bass_ph = np.cumsum(bass_f) / SR
bass_raw = (2 * (bass_ph % 1) - 1) + (2 * ((bass_ph * 1.007) % 1) - 1)
bass_dark = lp(bass_raw, 180); bass_bright = lp(bass_raw, 900)
mix_open = np.clip((t - DROP + 0.2) / 0.2, 0, 1)
bass = (bass_dark * (1 - mix_open) + bass_bright * mix_open) * 0.35
bass += np.sin(2 * np.pi * np.cumsum(bass_f / 2) / SR) * 0.5 * mix_open   # sub
bass *= pump
bass_gate = np.where((t >= BREAK0) & (t < BREAK1), 0.0, 1.0)
bass *= np.convolve(bass_gate, np.ones(400) / 400, 'same')

# supersaw chords (pads), stabbed on 8ths after drop
pad = np.zeros(N)
for b in range(4):
    m = bar_idx == b
    for n_ in chords[b]:
        for d in (-0.12, -0.05, 0, 0.05, 0.12):
            f = note(n_ + d)
            pad[m] += saw(f, rng.random())[m]
pad /= 15
stab = env_hits([s for s in np.arange(DROP, DUR, BEAT / 2)], 0.004, 0.13, 0.3)
build = np.clip(t / DROP, 0, 1)
pad_env = np.where(t < DROP, 0.25 + 0.35 * build, stab)
pad_env = np.where((t >= BREAK0) & (t < BREAK1), 0.5, pad_env)
pad = lp(pad * pad_env, 5500) * np.where(t < DROP, 1, pump)

# arpeggio: 16ths cycling chord tones up an octave
arp = np.zeros(N)
for j, s in enumerate(sixteenths):
    b = int(s // BAR) % 4
    m = chords[b][j % 3] + 12 * (1 + (j // 3) % 2)
    i = int(s * SR); L = min(int(0.12 * SR), N - i); k = np.arange(L) / SR
    f = note(m)
    w = np.sign(np.sin(2 * np.pi * f * k)) * 0.5 + np.sin(2 * np.pi * 2 * f * k) * 0.3
    arp[i:i + L] += w * np.exp(-k / 0.05)
arp = (lp(arp, 2200) * (1 - build) + lp(arp, 9000) * build) * 0.18

# hats: offbeat open + 16th closed
noise = rng.standard_normal(N)
hat_c = hp(noise, 7000) * env_hits([s for s in sixteenths if not in_break(s)], 0.001, 0.015, 0.06) * 0.25
hat_o = hp(noise, 6000) * env_hits([b + BEAT / 2 for b in beats if b >= DROP and not in_break(b)],
                                   0.002, 0.08, 0.25) * 0.35
# clap on 2 & 4 after drop, snare roll accelerating into drop
clap_t = [b for k_, b in enumerate(beats) if b >= DROP and k_ % 2 == 1 and not in_break(b)]
roll = list(np.arange(BAR, DROP, BEAT / 2)) + list(np.arange(1.5 * BAR, DROP, BEAT / 4)) \
       + list(np.arange(1.75 * BAR, DROP, BEAT / 8))
clap = bp(noise, 900, 3500) * env_hits(clap_t, 0.002, 0.07, 0.3) * 0.9
snr_env = env_hits(roll, 0.001, 0.04, 0.15) * np.clip((t - BAR) / BAR, 0, 1)
clap += bp(noise, 600, 5000) * snr_env * 0.6

# riser into the drop + reverse-ish swell into the final hit
riser_env = np.clip((t - 0.5) / (DROP - 0.5), 0, 1) ** 2 * (t < DROP)
rf = 200 + 3000 * riser_env
riser = np.sin(2 * np.pi * np.cumsum(rf) / SR) * 0.15 * riser_env
riser += hp(noise, 2000) * riser_env * 0.18
swell = np.clip((t - BREAK0) / (BREAK1 - BREAK0), 0, 1) * (t < BREAK1)
riser += hp(noise, 1500) * swell ** 2 * 0.25
# impact (crash) at drop and final hit
crash = hp(noise, 3000) * env_hits([DROP, BREAK1], 0.001, 0.6, 2.0) * 0.4

mix = kick * 0.9 + bass + pad * 0.9 + arp + hat_c + hat_o + clap + riser + crash
mix = np.tanh(1.4 * mix / np.max(np.abs(mix)))
mix *= np.clip((DUR - t) / 0.3, 0, 1) * np.clip(t / 0.02, 0, 1)
mix = 0.95 * mix / np.max(np.abs(mix))
# light stereo: pad/arp widened with a short delay on one side
side = np.roll(pad * 0.9 + arp, int(0.012 * SR)) - (pad * 0.9 + arp)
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
padded = np.concatenate([np.zeros(FFT), mix, np.zeros(FFT)])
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
onset = np.maximum(np.diff(bass_e, prepend=0), 0)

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

STILL = float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == '--still' else None
ff = None if STILL is not None else subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error',
                       '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{W}', '-r', str(FPS), '-i', '-',
                       '-f', 's16le', '-ar', str(SR), '-ac', '2', '-i', 'track.raw',
                       '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p',
                       '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart',
                       'radial_visualizer.mp4'], stdin=subprocess.PIPE)

disp = np.zeros(NB); peak = np.zeros(NB); peak_v = np.zeros(NB)
for i in range(nfr):
    tt = i / FPS
    target = lvl[i]
    disp = np.where(target > disp, disp + (target - disp) * 0.75, disp * 0.86 + target * 0.14)
    falling = disp < peak
    peak_v = np.where(falling, peak_v + 0.0025, 0)
    peak = np.where(falling, peak - peak_v, disp)

    be = bass_e[i]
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

    # --- shockwave rings on kicks
    if onset[i] > 0.18 and tt > 0.2:
        shock.append([R0, 1.0])
        k = 70
        ang = rng.random(k) * 2 * np.pi
        spd = rng.random(k) * 9 + 5
        P_pos = np.vstack([P_pos, np.stack([cx + R0 * np.cos(ang), cy + R0 * np.sin(ang)], 1)])
        P_vel = np.vstack([P_vel, np.stack([np.cos(ang) * spd, np.sin(ang) * spd], 1)])
        P_life = np.concatenate([P_life, np.ones(k)])
    fx = np.zeros((W, W), np.uint8)
    for s in shock:
        cv2.circle(fx, (540 * 16, 540 * 16), int(s[0] * 16), int(140 * s[1]), 3, cv2.LINE_AA, 4)
        s[0] += 22; s[1] *= 0.86
    shock = [s for s in shock if s[0] < R + 40 and s[1] > 0.05]
    # particles
    P_pos += P_vel; P_vel *= 0.975; P_life *= 0.95
    keep = (P_life > 0.06) & (np.hypot(P_pos[:, 0] - cx, P_pos[:, 1] - cy) < R + 30)
    P_pos, P_vel, P_life = P_pos[keep], P_vel[keep], P_life[keep]
    for p, l in zip(P_pos, P_life):
        cv2.circle(fx, (int(p[0] * 16), int(p[1] * 16)), int(2.2 * 16), int(255 * l), -1, cv2.LINE_AA, 4)
    fxf = (fx / 255.0).astype(np.float32)[..., None] * cmap

    # --- outer rim + inner ring
    rim = np.zeros((W, W), np.uint8)
    cv2.circle(rim, (540, 540), R + 6, 255, 2, cv2.LINE_AA)
    rimc = (rim / 255.0).astype(np.float32)[..., None] * RED.astype(np.float32) * (0.25 + 0.5 * be)
    # rotating tick ring outside the circle
    ticks = np.zeros((W, W), np.uint8)
    rot = tt * 0.35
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
    st[sy, sx] = star_b * (0.6 + 0.4 * np.sin(tt * 3 + star_ph)) * (0.6 + 0.6 * be)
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
    if i == int(4.6 * FPS): cv2.imwrite('preview_frame.png', cv2.cvtColor(out, cv2.COLOR_RGB2BGR))
    if i % 30 == 0: print(i, file=sys.stderr, flush=True)
ff.stdin.close(); ff.wait()
print('done')
