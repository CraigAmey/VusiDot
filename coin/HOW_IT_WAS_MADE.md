# How the gold coin was made

## Version 1: the Nasdaq tablet

The first version was a purple disc with the Nasdaq logo on one side and a dollar sign on the other,
turning between them on a purple-pink-gold background. The Nasdaq logo came from an Illustrator file. One
detail Craig caught: when the disc went exactly edge-on, a stray line appeared, which had to be tracked
down and fixed. It looked good, but it used Nasdaq's trademark, so it couldn't be published.

## Version 2: a gold coin (this one)

For the public version the faces became the Vusi Dot logo and the icon of Craig's Ploutos finance app,
which he designed himself. Three materials were considered: the original purple, each face in its own
colours like inlaid enamel, or gold. Gold won. It suits Ploutos, the Greek god of wealth, and it ties the
two faces together.

**From artwork to relief.** The Vusi logo is simple geometry, so it's drawn directly and bevelled. The
Ploutos icon is a picture, so its colours become heights. The first attempt left ragged edges on the
columns: the artwork's anti-aliased edge pixels are a blend of cream and green, and a yes/no colour test
flips back and forth along the edge. Grading "how cream" each pixel is by its brightness fixed it.

**Lighting gold.** Gold is mostly reflection, so it only looks like gold if there's something to reflect.
The first render had nothing behind the camera, so a coin facing you reflected darkness and came out bronze.
Adding a soft fill light behind the camera fixed that.

**"Still a little flat."** Craig's verdict on the next round. Two changes fixed it:

- **A proof finish**, as on collectors' coins: the raised design is frosted (matte, evenly lit) and the
  field is mirror-polished. The contrast makes the design stand out.
- **A dished field** that rises slightly towards the rim, so its mirror reflection shades across the face
  instead of being one flat colour.

**Preview versus video.** The browser preview has to draw a frame in a few milliseconds, so it cuts corners.
The video renderer takes its time: twice the relief resolution, smooth sampling and 9 samples per pixel.
Both share the same model and the same shading code, so what you tune in the preview is what the video shows.

**Later fix:** the temple sat a little low, its base running into the dotted border at the corners. Moving
the icon's anchor point (`ICON_CENTRE_PX` in `make_relief.py`) raised it about 9% of the face radius and
re-centred it on the coin.

## Things worth looking at in the code

- `make_relief.py`: two different ways to make relief, from geometry and from a picture.
- `sample_coin()`: how a flat height map becomes a turning 3D coin, with no 3D engine.
- `shade_gold()` and `studio()`: why metal needs an environment to reflect.
