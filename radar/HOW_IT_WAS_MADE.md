# How the radar was made

## Version 1: animating a picture

The first radar animation started from a still image of a green radar display that Craig supplied, with
a BMW roundel as the detected contact. The code had to turn a static picture into a moving one:

- **Removing the sweep and blips from the picture.** A radar grid is point-symmetric, so the wedge and the
  blips were painted out by copying from the same image rotated 180°, where the grid was clean.
- **Rebuilding the sweep from measurements:** the lead line's width, the trail's angular length (56°),
  and how its green blended, all measured from the original and redrawn so it could rotate.
- **Revealing the contact pixel by pixel** as the beam crossed it.

It worked well, but it depended on someone else's image and on BMW's logo, so it couldn't be published here.

## Version 2: drawing everything (this one)

For the public repo the radar was rebuilt from scratch in code, keeping the look of the first version:
the same 56° trail, 4-second sweep, six echoes, bearing labels every 6° and a contact at 3 o'clock, now
the Vusi Dot logo.

The rewrite turned out simpler than the original. Version 1 spent most of its code repairing a picture;
version 2 just describes a radar:

- a disc, rings and spokes;
- a beam whose bearing is a function of time;
- echoes whose brightness is a function of how long ago the beam passed them.

That last idea, making every effect a function of the beam's bearing, is what makes the loop seamless
with no special handling: one sweep is one loop, so everything is periodic automatically. The check
`frame(4.0 s) == frame(0)` comes out pixel-identical.

Two small fixes during review:

- The first draft rotated every bearing label with its bearing, so the bottom half read upside down.
  Labels between 090 and 270 are now flipped.
- The trail was too bright near the beam and saturated towards white, so it was toned down.

## Things worth looking at in the code

- `echo_level()`: one line of physics-flavoured maths that gives phosphor its character.
- `draw_scope()`: the static layer, drawn once.
- The two-layer glow: blur only the moving parts, keep the grid crisp.
