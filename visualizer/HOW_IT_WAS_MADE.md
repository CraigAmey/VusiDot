# How the visualizer was made

Built as a conversation between Craig (ideas, direction, review) and Claude (design and code). Both
versions of the script are kept here, so you can compare the first working version with the final one.

## 1. The idea

A circular, radial-bar music visualizer for the round Vusi Dot display, with a carbon-fibre badge at
the centre. There was no music to visualise, so the code had to make its own. That turned out to be an
advantage: because the program writes the music, it knows exactly what happens when, and the visuals can
lock to it perfectly.

## 2. First version: `visualizer_v1_nonloop.py`

A 128 BPM clip with a classic dance-track shape: a build-up, a drop at about 3.75 s, a short breakdown,
and a final hit. It looked and sounded good, but it couldn't loop. The ending and the beginning were
different musical moments, so the Dot would visibly and audibly jump each time it restarted.

## 3. Making it loop: `visualizer.py`

Making something loop seamlessly takes more than cutting it to length. Three separate things had to
join up:

- **The music:** restructured into exactly five bars at 120 BPM (10 s): groove for three bars, a
  breakdown, a build, then back into the groove, so the end leads naturally into the start.
- **The audio tails:** a note that rings past the end of the loop should be heard at the start. The trick
  is to render two identical cycles and keep the second, whose start already contains the tails of the first.
- **The animation state:** bar smoothing, falling peaks and particles all depend on previous frames. A
  warm-up pass runs the whole loop once first, so frame 0 begins in exactly the state the last frame
  ends in. Particle randomness is seeded per frame so the warm-up and the real pass agree.

## 4. The badge

The medallion in `badge.py` is rendered from first principles rather than drawn: a domed carbon-fibre
centre with a 2×2 twill weave, chrome beads catching a simple studio environment, a carbon outer ring,
and an engraved treble clef whose walls are lit or shaded depending on which way they face.

## Things worth looking at in the code

- The audio section of `visualizer.py`: a whole track from oscillators, envelopes and filters, in about
  100 lines.
- The two-cycle render: the simplest possible fix for loop tails.
- `make_badge()` in `badge.py`: physically inspired shading using an environment map and surface normals.
- Diff the two versions to see what it took to turn a clip into a loop.

## Later: 60 fps

The original rendered at 30 fps, and its motion was tuned frame by frame: bars rising 75% of the way to their
target each frame, shockwaves growing 22 pixels a frame, sparks slowing by 2.5% a frame. Simply doubling the
frame rate would have made everything move twice as fast. So every per-frame step became a per-second rate:
a step of x per frame becomes x × (30 / fps), and a per-frame factor f becomes f ^ (30 / fps). Kick detection
compares with the frame 1/30 s earlier, as before, and fires once per kick. At 60 fps the motion matches the
original; any frame rate can be chosen with `--fps`.

