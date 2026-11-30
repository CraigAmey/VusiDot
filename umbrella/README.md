# Neon umbrella storm

A neon umbrella on a dark leather wall. Light rain builds into a storm with lightning, neon drips fall from
the scallop tips, then the rain eases off again. Seamless 15-second loop, drawn entirely in code.

| File | Purpose |
|---|---|
| `umbrella_spec.js` | The model: umbrella geometry and neon colours, leather texture, storm curve, rain, drips, lightning, flicker. |
| `umbrella.html` | Live browser preview (play, scrub, storm / flash / neon readout). |
| `render_umbrella.py` | Renders video or single frames from the same spec. |

## Rendering

```
pip install skia-python numpy        # ffmpeg must also be on the PATH
python render_umbrella.py                          # 480x480 @ 60 fps -> umbrella_480.mp4
python render_umbrella.py --size 1080              # 1080x1080
python render_umbrella.py --frame 8.42 --debug     # the first lightning bolt, with levels printed on it
python render_umbrella.py --frame 10.95 --size 1080 --cover   # cover.png: full bolt, wall flash held low
```

## How it works

- **Neon tubes:** the umbrella is one path (an ellipse for the canopy, a narrower one for the ribs,
  quadratic curves for the scallops, lines for the pole and finial), stroked with a pink → violet → cyan
  gradient and a thin white-hot core. Because it never moves, its three glow layers (the wide wall glow and
  two halos) are blurred once and reused every frame at the current flicker brightness.
- **Leather:** value noise from a seeded table, summed into fine grain plus creases (thin lines wherever a
  slow noise field crosses zero), then lit as a bumpy surface. Two versions are made: dim, and fully lit
  for the lightning.
- **Rain:** each drop falls a whole number of times per loop, so the rain repeats exactly. Each drop has a
  random threshold and shows only when the storm intensity exceeds it, so the rain thickens and thins. A
  drop's path is traced once to find where it meets the canopy: it stops and splashes there, which is what
  keeps the area under the umbrella dry.
- **Lightning:** bolts are made by midpoint displacement (keep pushing each segment's midpoint sideways at
  random), with a few branches. Each flash has a re-strike flicker and lights up the leather and the rain.
- **Drips:** neon teardrops swell at the scallop tips, then fall under gravity; more start in heavy rain.
