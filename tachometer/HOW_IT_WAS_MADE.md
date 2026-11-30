# How the tachometer was made

## Version 1: editing a picture

The first tachometer started from an image of a blue-glow speedometer. Over a long session it was
converted into a 0–8000 rpm BMW tach: new numerals in royal blue, a red zone, the car's ///M5 badge and
its name, ATLAS, in Marina Bay Blue, then animated with the needle revving. It became one of Craig's
favourites, but it was built on someone else's image and BMW's logo, so it couldn't be published.

## Version 2: drawing everything (this one)

Rebuilt from scratch in code, with the Vusi Dot logo in place of the ///M5 badge, keeping ATLAS
(the car's name and its number plate).

**Measuring the original.** Rather than guess, the original video was analysed frame by frame to track
the needle's angle. That gave the gauge geometry exactly: a 260° sweep, 0 rpm at −130°, 8000 at +130°.
It also showed the rev pattern: blips peaking at precisely 6000, 7000 and 8000.

The first attempt at tracking gave nonsense, because the red stripe in the ///M5 badge was being counted as
part of the needle. Masking out the badge fixed it.

**Changing the motion.** Craig preferred the way the needle moved on the watch animation to the original
tach, where the needle jiggled at idle and then stopped dead. So the needle now eases between keyframes.
That introduced its own problem: on the final descent the needle visibly paused at an intermediate
keyframe, because every keyframe meant "come to a stop here". The fix was to let a keyframe carry a speed
and switch to cubic Hermite curves, so the needle sweeps through 2500 rpm still moving and decelerates
continuously into idle.

**Review rounds:**

- The dial face looked too flat and black. It became spun metal: blue gradient, concentric brushing and
  a sheen. The first version shimmered with moiré bands at 480; supersampling fixed it.
- The white logo was too prominent. It's now engraved into the dial in a blue just under Marina Bay Blue,
  with a shadowed edge and a lit edge.
- The 3, 4 and 5 were touching their tick marks. Fonts centre text on an "em-box" with extra room above
  digits, which pushed every numeral outward. They're now centred on their actual shapes.
- "x1000 RPM" moved to Marina Bay Blue to match ATLAS.
- The hub was a flat black hole. It now uses the same spun-metal recipe as the dial, in dark gunmetal
  with a soft domed highlight (toned down after the first try), so the face and hub share one texture function.
- A later round added an **edge-light**, a nod to gauges lit from behind the face: a pale blue-white
  glow, brightest at the rim and fading evenly inwards. The first try was a thin white line; Craig wanted
  "a light source hidden behind the face", so it became a wide radial gradient, then narrowed to two
  thirds of that width so it ends partway along the major ticks.
- ATLAS, x1000 and RPM stopped glowing like the numerals. They're **printed** on the face instead: shaded
  lighter at the top and darker at the bottom as if lit from above, with just a faint halo. That makes
  them read as a different kind of marking from the backlit numerals and ticks.

## Things worth looking at in the code

- `rpm_at()`: a Hermite spline in a dozen lines. Compare it with the watch's simpler `smooth()` keyframes.
- `make_spun_disc()`: per-pixel procedural texture with supersampling, vectorised with numpy.
- `draw_engraved_logo()`: a convincing engraving from three copies of the same shape.
