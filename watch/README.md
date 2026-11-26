# VUSI watch animation

A procedurally drawn watch face for the Vusi Dot. One model, two renderers.

| File | Purpose |
|---|---|
| `watch_spec.js` | The model: dimensions, colours, light direction, logo geometry, and the animation timeline. Edit this to change the look or the motion. |
| `vusi_watch.html` | Live browser preview (play, scrub, debug overlay). Open directly in a browser. |
| `render_watch.py` | Renders video or single frames from the same spec. |
| `fonts/` | Poppins (SIL Open Font License, see `fonts/OFL.txt`), used by both renderers. |

## Rendering

```
pip install skia-python numpy        # ffmpeg must also be on the PATH
python render_watch.py                          # 480x480 @ 60 fps -> vusi_watch_480.mp4
python render_watch.py --size 1080              # 1080x1080
python render_watch.py --frame 5.6 --debug      # one PNG at t=5.6 s with the animation state printed on it
python render_watch.py --fps 30 --crf 20        # other frame rates / quality
```

## How it works

- Everything is drawn in a 1000 x 1000 box centred on (0,0), so any output size is just a scale.
- `Timeline.state(t)` (Python) / `stateAt(t)` (browser) turns a time into hand angles, bezel angle,
  date position and tach opacity. It is a pure function of t, so any frame can be rendered on its own.
- Moving parts (bezel grip, hand facets) are re-shaded every frame from a fixed light direction,
  so highlights stay put while the parts turn. Shadows are offset away from the light by each part's height.
- Static layers are rendered once and composited each frame, which is why rendering is fast.

## Timeline (seconds)

| t | What happens |
|---|---|
| 0–2 | Shows 22:10, smooth seconds sweep; bezel ratchets 10 clicks (1.0–2.0) |
| 2–3 | Fast-forward to midnight |
| 3–8.5 | Tach mode: date window rolls to a red RPM (3.0–3.5); seconds hand is the needle, revs to 7000 three times, idles, switches off |
| 8.6–10 | Hands unwind to 22:10, RPM rolls back to 28 (8.6–9.1), bezel completes its turn — seamless loop |
