# How the snowflake tree was made

Built over two sessions as a conversation between Craig (ideas, direction, review) and Claude (design and
code), working in small steps: the tree first, then the motion, then the burst, then colour, then video.

## 1. The idea

A Christmas tree made of snowflake crystals, mostly white, spinning on its vertical axis. At a certain
speed a flurry of snowflakes bursts out of it and drifts away. The reference was a photo of a single
snowflake, whose arms already look like little fir trees: a spine with side branches that shorten
towards the tip.

## 2. Choosing a structure

A flat shape turning on its axis just gets thinner and wider, which reads as a cardboard cut-out. Three
options were weighed:

1. three upright snowflake-arm planes crossing at the trunk, 60° apart (snowflake symmetry);
2. a full 3D crystal fir with branches at many angles;
3. a hybrid with twisted tiers.

Option 1 was chosen: the simplest, and the most obviously "snowflake". Depth comes from perspective,
dimming the far side, brightening each plane as it faces the camera, and a glint as it catches the light.

## 3. Dead ends that shaped the design

- **The white blob.** Thousands of overlapping lines added together saturated the centre to solid white.
  Fix: draw a sharp core layer with normal blending (overlaps don't pile up) and a separate halo layer
  that adds up and is blurred into the glow.
- **The diamond.** With every branch at the snowflake's 60°, the bottom of the tree tapered inward and
  the outline was a diamond. Fix: branches sweep up at the top and level out towards the bottom; only
  the barbs keep the 60° geometry.
- **Sticks.** Craig felt it looked like sticks, not snowflakes. The first attempt at "fuller" used about
  10,000 lines and turned back into a blob. Second try: moderate density, and the finest twigs contribute
  very little to the glow, so detail stays crisp.
- **Clipping.** The Dot is round. The tree was rescaled and raised to sit inside the circle with room to spare.

## 4. Motion and the burst

The tree idles at 1/8 rev/s, winds up like a motor (slowly, then faster) to 2.6 rev/s, bursts, and
drops straight back to 1/8 rev/s.

The peak is deliberately below about 5 rev/s: at 60 fps a six-fold symmetric object spinning faster than
that starts to look as if it's turning backwards (the wagon-wheel effect).

Each flake is flung off with the velocity of the branch point it came from (ω × r, scaled), slowed by
air drag, then drifts on its own heading while swaying and tumbling. All of this is closed-form, so a
flake's position at any time is a formula, not a simulation:

    position(t) = p0 + v_drift·t + (v0 − v_drift)·(1 − e^(−k·t)) / k

The first burst was too timid: the flakes barely left the tree. They were thrown harder, made bigger,
then thrown upward and outward in all directions, and the background was made to flash as if lit
by the burst.

## 5. Colour

Light blue, deep blue and red ornaments on the branch tips, and a third of the flurry in the same
colours. The red was changed to a pure LED red with almost no white in its core, and its glow boosted
because red looks dimmer to the eye than blue.

## 6. The seam bug

The loop was supposed to be seamless. Rendering frame 15.0 s and comparing it with frame 0 showed it
wasn't. The original fix assumed every 60° turn looks the same, which was true until the ornaments got
random colours. Now only whole turns match.

The fix keeps the idle and peak speeds exactly as specified, and instead **solves for the shape of the
wind-up curve** (by bisection) so that the total rotation over the loop is exactly 6 turns. After that,
frame 15.0 and frame 0 differ by at most 2/255 per pixel.

Lesson: a "seamless" loop is a testable claim. Test it.

## 7. Two renderers, one model

`snowtree_spec.js` holds every number. The browser preview and the Python renderer use the same random
number generator (mulberry32) with fixed seeds, so they produce the same flurry. `python render_snowtree.py
--check` prints values to compare against the browser and confirm the two still agree.

## Things worth looking at in the code

- `buildTree()` / `build_tree()`: snowflake geometry from a handful of rules.
- `flakeAt()` / `flake_at()`: the closed-form flight of each flake.
- The angle table and the bisection that makes the loop close on whole turns.
- `drawLayer()`: batching thousands of lines by brightness so each batch is a single draw call.
