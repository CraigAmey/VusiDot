# How the umbrella storm was made

## Version 1: animating someone else's picture

The first version started from an image of a neon umbrella on leather that had been posted in the Vusi
forums. The code had to bring a still picture to life:

- paint out the four drops in the original and repair the leather behind them, so new drops could fall;
- find the scallop tips in the image and grow drips there in matching pink and cyan;
- add rain that stops at the canopy, lightning that lights the leather, and a neon flicker;
- enlarge the umbrella, widen the portrait image to a square by mirroring strips of plain leather, and
  make the whole thing loop.

It looked good, but the image belonged to someone else, so it couldn't be published here.

## Version 2: drawing everything (this one)

Rebuilt from scratch in code: the umbrella from geometry (two half-ellipses, four curves, two lines), the
leather from noise, and everything else as functions of time.

**First render problems, and fixes:**

- **The neon washed out to white.** Adding a bright pink glow to a bright pink tube to a white core
  saturates to white. The fix: add the blurred glows, but draw the sharp tube on top normally, and keep its
  white core thin and translucent. The colours came back.
- **The leather looked like worms.** The first texture had faint grain and thick, sparse creases. Finer,
  stronger grain and narrower, denser creases turned it into convincing pebbled hide.
- **A drip ran down the pole.** The middle scallop tip sits right on the pole, so drips now form only at
  the four outer tips.
- **Bolts at the edge of the frame** would be cut off by the Dot's round display, so they were moved
  inward. They now pass behind the see-through canopy, which Craig liked as it is.

**A seamless loop by construction:** every repeating thing repeats a whole number of times per loop. Each
raindrop falls a whole number of times, the flicker uses sine waves with whole numbers of cycles, and the
drips and flashes wrap around the loop point. The check `frame(15.0 s) == frame(0)` comes out
pixel-identical.

## Things worth looking at in the code

- `build_rain()`: how one pre-computed intersection gives the dry zone and the splash points.
- `bolt_points()`: lightning in ten lines.
- `leather_height()`: grain and creases from the same noise function at different scales.
- `storm()`: one curve drives the rain density, the drips and the flicker.
