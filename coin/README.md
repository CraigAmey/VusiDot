# Gold coin

A polished gold coin that turns between two faces: the Vusi Dot logo and the Ploutos temple. It has a
proof finish (frosted relief on a mirror-polished, dished field), a reeded edge, and an 8-second seamless loop.

| File | Purpose |
|---|---|
| `coin_spec.js` | The model: coin size, gold finishes, light and studio, spin timing, edge reeding. |
| `make_relief.py` | Builds the faces' height maps from the artwork (run it when the artwork or its settings change). |
| `ploutos_icon.png` | The Ploutos app icon, the source for the back face. |
| `relief_front.png`, `relief_back.png` | Generated: height (red + green, 16 bit) and frost (blue), 2048 px. |
| `coin_reliefs.js` | Generated: 1024 px copies as data URLs for the browser preview. |
| `coin.html` | Live browser preview (play, scrub, angle readout). |
| `render_coin.py` | Renders video or stills from the same spec at full quality. |

## Rendering

```
pip install skia-python numpy pillow scipy     # ffmpeg must also be on the PATH
python make_relief.py                          # only needed if the artwork changes
python render_coin.py                          # 480x480 @ 60 fps -> coin_480.mp4
python render_coin.py --size 1080              # 1080x1080 (frames render in parallel, one per CPU core)
python render_coin.py --frame 5.5 --size 1080  # a still of the Ploutos face
```

## How it works

1. **Relief maps.** `make_relief.py` turns each face into a height map. The Vusi logo is drawn and given
   a rounded bevel using a distance transform (how far each point is inside the shape). The Ploutos icon is
   converted by colour: cream is the highest, the gold medallion ring and laurel slightly lower, and the
   medallion's centre and the pediment's triangles recessed. Both get a rim, a bead ring and a dished field.
   A second channel marks which parts are frosted.
2. **Normals.** The slopes of the height map give a surface direction (normal) for every texel.
3. **Turning.** Each frame, every pixel on the coin is traced back to a point on the visible face (or on
   the edge band). That point's normal is rotated by the coin's current angle, then lit.
4. **Gold.** Two finishes are blended by the frost map. Mirror: mostly a sharp reflection of a simple
   studio (bright sky, dark floor, a tall softbox, a soft fill behind the camera). Frost: mostly diffuse
   light with a soft highlight. As the coin turns, the reflections sweep across the mirror field while the
   frosted design stays evenly lit, which is what makes the relief stand out.
5. **Quality.** The preview takes 2 × 2 samples per pixel from 1024 px maps; the video takes 3 × 3 from
   2048 px maps, sampled smoothly.
