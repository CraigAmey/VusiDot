# Vusi Dot animations

Procedurally generated animations for the Vusi Dot, a round 480 × 480 LCD badge.
Everything here is drawn from code: no image editing, no video generation, just geometry, a bit of
physics and some lighting tricks. The finished videos are published free on the Vusi forums.

Designed by Craig Amey; code written together with Claude (Anthropic). Each project has a
**HOW_IT_WAS_MADE.md** describing how the design evolved: the ideas, the dead ends, and why each
decision was made.

| | Project | What it does |
|---|---|---|
| <img src="watch/preview.jpg" width="200"> | [**watch**](watch/) | A gold-and-green luxury watch face. Shows the time, ratchets its bezel, then the hands sweep into a working tachometer that revs to 7000 rpm while the date window rolls to RPM. 10 s loop. |
| <img src="visualizer/preview.jpg" width="200"> | [**visualizer**](visualizer/) | A radial music visualizer that writes its own soundtrack: synthesised EDM, analysed into frequency bands and drawn as glowing bars around a carbon-fibre medallion. Seamless 10 s loop, with sound. |
| <img src="radar/preview.jpg" width="200"> | [**radar**](radar/) | A green phosphor radar: the beam sweeps, echoes flare and fade, and the Vusi Dot logo appears as a contact with ping rings. Drawn entirely in code. Seamless 4 s loop. |
| <img src="tachometer/preview.jpg" width="200"> | [**tachometer**](tachometer/) | A 0–8000 rpm tach with a spun-metal dial and an engraved logo. The needle blips to 6000, 7000 and 8000 and glides back to idle. Seamless 10 s loop. |
| <img src="umbrella/preview.jpg" width="200"> | [**umbrella**](umbrella/) | A neon umbrella on dark leather: rain builds into a lightning storm, neon drips fall from the scallops, then it eases off. Seamless 15 s loop. |
| <img src="coin/preview.jpg" width="200"> | [**coin**](coin/) | A polished gold proof coin turning between the Vusi Dot logo and the Ploutos temple: relief maps made from the artwork, lit per pixel as mirror and frosted gold. Seamless 8 s loop. |
| <img src="engine/preview.jpg" width="200"> | [**engine**](engine/) | A jet engine head-on: polished cowl, twelve pale swept blades and LED segments in the intake that glow navy at rest and red at full speed. It spools up, holds and winds down to a stop. Seamless 16 s loop. |
| <img src="snowtree/preview.jpg" width="200"> | [**snowtree**](snowtree/) | A Christmas tree made of snowflake crystals with LED-coloured ornaments. It winds up to 2.6 rev/s and bursts into a flurry of snowflakes, lighting up the sky, then drops back to a gentle spin. 15 s loop. |

Each project folder also has a **`cover.png`**: a 1080 × 1080 still from the animation, for use as a
cover or thumbnail.

## How the projects are built

The watch, radar, tachometer, umbrella, coin, jet engine and snowflake tree follow the same pattern (the visualizer is a single Python script that also
generates its audio):

- **`*_spec.js`: the model.** Every dimension, colour and timing lives in one file, shared by both renderers.
- **`*.html`: live preview.** Open it in a browser to play, pause and scrub through the animation.
- **`render_*.py`: video renderer.** Uses [skia-python](https://github.com/kyamagu/skia-python) to draw the
  same frames and pipes them to ffmpeg, producing 480 × 480 or 1080 × 1080 video at 60 fps.

The animation is a **pure function of time**: given *t*, the code works out where every part is.
That's what lets both renderers agree frame for frame, lets you render any single moment as a still,
and makes seamless loops something you can check rather than hope for.

```
pip install skia-python numpy      # plus ffmpeg on the PATH
cd snowtree
python render_snowtree.py --size 1080
```

## Licence

Code: MIT (see [LICENSE](LICENSE)). Bundled fonts keep their own licences: Poppins in `watch/fonts` and `tachometer/fonts`
(SIL Open Font License, see `OFL.txt`), DejaVu Sans Mono in `radar/fonts` (Bitstream Vera licence, see
`LICENSE.txt`) and the treble-clef subset of GNU FreeFont in `visualizer/fonts`
(GPL with font exception, see `FONT-LICENSE.txt`).
