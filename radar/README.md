# Radar

A green phosphor radar display: the beam sweeps once every 4 seconds, echoes flare and fade as it passes,
and the Vusi Dot logo shows up as a contact at bearing 090 with ping rings. Seamless 4-second loop.

| File | Purpose |
|---|---|
| `radar_spec.js` | The model: scope geometry, colours, sweep, phosphor decay, echo positions, contact. |
| `radar.html` | Live browser preview (play, scrub, debug readout). |
| `render_radar.py` | Renders video or single frames from the same spec. |
| `fonts/` | DejaVu Sans Mono Bold for the bearing labels (licence in `fonts/LICENSE.txt`). |

## Rendering

```
pip install skia-python numpy        # ffmpeg must also be on the PATH
python render_radar.py                         # 480x480 @ 60 fps -> radar_480.mp4
python render_radar.py --size 1080 --loops 3   # 1080x1080, three sweeps (12 s)
python render_radar.py --frame 1.35 --debug    # one PNG with the beam state printed on it
```

## How it works

Everything is a function of **one number, the beam's bearing**:

- `since_pass(beam, brg)`: how many degrees ago the beam passed a target.
- `echo_level(d)`: phosphor brightness, `floor + (1 − floor)·e^(−d/decay)`, so a target flares when hit
  and fades towards a dim glow.
- The ping rings use the same number converted to seconds since the hit.

The beam turns exactly once per loop, so every effect repeats exactly and the loop is seamless by
construction. The scope (disc, grid, labels) never changes, so it's drawn once and reused. Only the
sweep, echoes and contact are drawn per frame, on their own layer, so they can be blurred into a
phosphor glow without blurring the grid.
