# Snowflake Christmas tree

A procedurally drawn snowflake tree for the Vusi Dot: it spins up, bursts into a flurry of snowflakes
at full speed, and drops straight back to a slow spin. One model, two renderers, seamless 15 s loop.

| File | Purpose |
|---|---|
| `snowtree_spec.js` | The model: tree shape, colours, camera, light, and the animation script. Edit this to change the look or the motion. |
| `snowtree.html` | Live browser preview (play, scrub, view-angle slider, debug readout). Open directly in a browser. |
| `render_snowtree.py` | Renders video or single frames from the same spec. |

## Rendering

```
pip install skia-python numpy        # ffmpeg must also be on the PATH
python render_snowtree.py                         # 480x480 @ 60 fps -> snowtree_480.mp4
python render_snowtree.py --size 1080             # 1080x1080
python render_snowtree.py --frame 8.6 --debug     # one PNG at t = 8.6 s with the animation state printed on it
python render_snowtree.py --check                 # values to compare against the browser preview
```

Frames are rendered in parallel (`--jobs`, default = number of CPU cores).

## How it works

- **Tree:** three upright planes crossing at the trunk, 60° apart, each carrying snowflake-arm branches
  on both sides. Barbs and twigs keep the snowflake's 60° geometry; branches level out towards the bottom
  so the outline is a tree, not a diamond. Branch-tip crystals are the coloured ornaments.
- **3D look:** true perspective; far branches are dimmer, each plane brightens as it faces the camera and
  glints as it catches the light. The star always faces the viewer.
- **Glow:** lines are drawn twice, a sharp white core and a coloured halo; the halo is blurred at two radii
  and everything is added together. Fine twigs add little to the halo so the centre doesn't burn out.
- **Flurry:** each flake is flung off with the velocity of the branch point it came from (scaled), slowed by
  drag, then drifts on its own heading while swaying and tumbling. Positions are closed-form functions of
  time, so any frame can be rendered on its own.
- **Determinism:** both renderers use the same random generator (mulberry32) with fixed seeds, so the browser
  and Python produce the same flurry. `--check` prints values to confirm they still agree.
- **Seamless loop:** the coloured ornaments mean the tree only looks the same after whole turns, so the
  wind-up curve's shape is solved automatically to make the loop exactly 6 turns, keeping idle (1/8 rev/s)
  and peak (2.6 rev/s) speeds as specified. The star turns half a turn per loop (6-fold symmetric), and all
  flakes have faded by the loop point.

## Timeline (seconds)

| t | What happens |
|---|---|
| 0–3 | Idle spin at 1/8 rev/s |
| 3–8.5 | Winds up to 2.6 rev/s; glow and background brighten with speed |
| 8.5 | Burst: flash, background lights up, 200 flakes fly; speed drops to 1/8 rev/s within 0.12 s |
| 8.5–15 | Flurry drifts off in all directions and fades by the loop point |
