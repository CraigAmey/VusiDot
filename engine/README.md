# Jet engine

A jet engine seen head-on: a polished cowl, twelve pale swept fan blades with a dark ring painted
across them, a bronze spinner with a spiral, and a ring of LED segments in the intake that glow navy
when stopped and bright red at full speed. The fan sits still, spools up, holds at full speed and
winds down to a stop. Seamless 16-second loop.

| File | Purpose |
|---|---|
| `engine_spec.js` | The model: cowl, LEDs, blades, ring, spinner, motion blur and the speed timeline. |
| `engine.html` | Live browser preview (play, scrub, speed readout, motion blur on/off). |
| `render_engine.py` | Renders video or single frames from the same spec. |

## Rendering

```
pip install skia-python numpy        # ffmpeg must also be on the PATH
python render_engine.py                          # 480x480 @ 60 fps -> engine_480.mp4
python render_engine.py --size 1080              # 1080x1080
python render_engine.py --frame 9.5 --size 1080  # a still at full speed
```

## The timeline

`timeline.keys` is a list of `[time, revolutions per second]` keyframes, joined by cubic Hermite curves
(the same as the tachometer's needle). A third value gives the speed's rate of change there, so the
curve passes through instead of levelling off:

```
[0, 0], [1, 0], [5, 0.5, 0.18], [8, 1.2], [11, 1.2], [16, 0]
```

Stopped for 1 s, up to 0.5 rev/s by 5 s, on to 1.2 rev/s by 8 s, held for 3 s, then 5 s to wind down.

**Whole turns.** The spinner's spiral isn't symmetric, so the loop only joins up if the fan makes a whole
number of turns. The code adds up the rotation over the loop and scales the whole speed curve to the nearest
whole number of turns (here by 0.45%, to exactly 10 turns), which is far too small to see.

## Why 12 blades and 1.2 rev/s

On a 3-inch badge, fine detail turns to mush, and a fast fan becomes a grey blur, or worse, appears to
turn backwards (the wagon-wheel effect). With 12 blades they're 30° apart; at 1.2 rev/s and 60 fps the fan
turns 7.2° per frame, well under half the blade spacing, so the eye always tracks the blades going the
right way. A light **motion blur** (several copies of the rotor, averaged over half a frame's turn) smooths
the motion without smearing the blades away.
