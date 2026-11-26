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
| <img src="snowtree/preview.jpg" width="200"> | [**snowtree**](snowtree/) | A Christmas tree made of snowflake crystals with LED-coloured ornaments. It winds up to 2.6 rev/s and bursts into a flurry of snowflakes, lighting up the sky, then drops back to a gentle spin. 15 s loop. |

## How the projects are built

Each project follows the same pattern:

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

Code: MIT (see [LICENSE](LICENSE)). The Poppins font files in `watch/fonts` are under the SIL Open Font
License (see `watch/fonts/OFL.txt`).
