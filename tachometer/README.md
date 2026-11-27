# Tachometer

A 0–8000 rpm tachometer with a spun-metal dial, glowing blue markings and a red needle that blips to
6000, 7000 and 8000, then glides back to idle. Seamless 10-second loop.

| File | Purpose |
|---|---|
| `tach_spec.js` | The model: dial geometry and colours, face finish, engraved logo, and the rev keyframes. |
| `tach.html` | Live browser preview (play, scrub, rpm readout). |
| `render_tach.py` | Renders video or single frames from the same spec. |
| `fonts/` | Poppins (SIL Open Font License, see `fonts/OFL.txt`). |

## Rendering

```
pip install skia-python numpy        # ffmpeg must also be on the PATH
python render_tach.py                          # 480x480 @ 60 fps -> tach_480.mp4
python render_tach.py --size 1080              # 1080x1080
python render_tach.py --frame 3.55 --debug     # the 8000 rpm peak, with the rpm printed on it
```

## Changing the rev pattern

The needle follows `rev`: a list of `[time, rpm]` keyframes. By default the needle eases in and out of
each keyframe, momentarily stopping there, which is right for the peaks. Add a third value, a speed in
rpm/s, to make the needle sweep *through* a keyframe instead; the final descent uses this so it never
pauses on the way down:

```
[3.55, 8000], [4.75, 2500, -1200], [7.25, 1500]
```

Between keyframes the curve is a cubic Hermite spline, so position and speed are both continuous. Keep
`|speed| × segment time ≤ 3 × rpm change` or the needle will overshoot.

## How the dial is made

- **Spun-metal face:** a blue gradient, multiplied by concentric brushing (every thin ring of radius gets
  a random brightness from a seeded generator, so both renderers make the identical texture), plus a sheen
  where the brushing catches the light. Each pixel averages 3 × 3 samples, because the brushing is finer
  than a pixel at 480 and would otherwise alias into moiré bands.
- **Hub cap:** the same spun-metal function, darker, with a soft highlight offset towards the light so it
  looks domed.
- **Engraved logo:** a dark blue floor, and two edge bands, each made as "the logo minus the logo shifted
  by the wall depth": shifted away from the light for the shadow, towards it for the highlight.
- **Neon markings:** drawn once on their own layer, then blurred twice and added for the glow; the needle
  gets the same treatment every frame.
- **Numerals** are centred on their own ink rather than the font's em-box, so each sits exactly on its circle.
