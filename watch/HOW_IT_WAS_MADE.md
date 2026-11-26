# How the watch was made

Built in one afternoon as a conversation between Craig (ideas, direction, review) and Claude (design and
code). These notes follow the order things actually happened, including the parts that didn't work.

## 1. The brief

The starting point was a photo of a classic green-dial luxury watch and a goal: a watch face built from
code, so the hands, bezel and date could be animated. Rather than copy a real brand's dial, we designed
an original: a green sunburst dial, gold baton markers, a timing bezel with a grip edge, a date window at
6 o'clock, and the Vusi Dot logo with the name VUSI.

## 2. Options before code

Three ways to render were discussed: SVG in a browser (live, easy to tweak), a Python frame renderer
(deterministic video), or both driven by one shared description. We chose both, and started with the
browser as a quick proof of concept.

The key realism decision was made up front: **lighting stays fixed while parts move**. Rotating a picture
of a bezel would carry its highlights round with it, and that looks fake. Instead every facet of the bezel
grip and every half of each hand is re-shaded every frame from a fixed light direction, so highlights
appear to slide across the metal. Hand shadows are offset away from the light by each hand's height
above the dial.

## 3. The joke

Craig's idea: after showing the time, the watch should turn into a tachometer, the way an earlier
BMW tach animation revved. The hour markers double as ×1000 rpm marks (12 o'clock = 0, 7–8 o'clock is
the red zone), the seconds hand becomes the needle, and it uses the same rev pattern as the tach
project: blip to 7000 and drop straight away, three times, then settle and switch off.

To make it loop seamlessly the hands unwind back to the start time at the end, so frame 0 and the last
frame join up.

## 4. Iterations

- **Logo:** first a placeholder, then the real Vusi Dot mark, measured from the supplied artwork. It was
  drawn with an outer ring the logo doesn't have, then made bigger, then far too big, then settled at
  two-thirds of that.
- **Date window:** the date originally rolled from 28 to 29 at midnight. Craig suggested it roll up to a
  symbol as the tach mode arrives, so it now shows **RPM** in the same red as the red zone.
- **Fonts:** the Python renderer needed a font it could always find, so both renderers switched to bundled
  Poppins files, which keeps the lettering identical.

## 5. Two renderers, one model

`watch_spec.js` holds every number. The browser and Python code are written to mirror each other, and
frames from both were compared side by side before rendering the videos.

## Things worth looking at in the code

- `facetLight()` / `facet_light()`: the whole "fixed light" trick in a few lines.
- `stateAt()` / `Timeline.state()`: the entire animation as a pure function of time.
- The bezel `bezelClicks()` ratchet: each click moves in the first half of its time slot, then rests.
