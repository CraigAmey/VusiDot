# Radial music visualizer

A 10-second seamless-loop music visualizer, 1080 × 1080 at 60 fps (plus a 480 version for the badge), **with its own soundtrack**: the code
synthesises an EDM clip, analyses it, and draws glowing radial frequency bars around a carbon-fibre
medallion engraved with a treble clef.

| File | Purpose |
|---|---|
| `visualizer.py` | The looping version: synthesises the audio, analyses it and renders the video (with sound). |
| `visualizer_v1_nonloop.py` | The first, non-looping version (build-up → drop → break → final hit), kept for comparison. |
| `badge.py` | The 3D medallion: domed 2×2-twill carbon centre, chrome beads, carbon outer ring, engraved clef. Also supplies the carbon background. |
| `fonts/FreeSerif-clef.ttf` | The single treble-clef glyph from GNU FreeFont (see `fonts/FONT-LICENSE.txt`). |

## Running

```
pip install numpy scipy opencv-python pillow     # plus ffmpeg on the PATH
python visualizer.py                 # -> radial_visualizer.mp4 (1080, 60 fps, video + audio), plus track.raw (the raw audio)
python visualizer.py --out visualizer_1080.mp4 --fps 30    # choose the output name and frame rate
python visualizer.py --still 4.6     # -> still_badge.png, the frame at 4.6 s (the cover)
ffmpeg -i visualizer_1080.mp4 -vf scale=480:480:flags=lanczos -c:a copy visualizer_480.mp4   # the badge size
python badge.py                      # -> badge_test.png, the medallion on its own
```

Run it from any folder; output files are written to the current folder.

## How it works

1. **Audio synthesis.** Kick, bass, chords, hats and risers are built from oscillators, envelopes and
   filters (scipy's Butterworth filters), five bars at 120 BPM: groove, breakdown, build, back to the drop.
   For a seamless loop the audio is rendered over **two** cycles and the second is kept, so reverb and
   filter tails from the end of the loop wrap round into its start.
2. **Analysis.** The audio is cut into log-spaced frequency bands once per video frame (with circular padding at the
   loop point), plus a bass-energy track that drives the kick effects.
3. **Rendering.** Bars radiate from the medallion: lowest frequencies at the left, highest at the right,
   sweeping over the top and mirrored below, coloured blue → green → red from the inner ring outward.
   Peaks hold and fall, and kicks send out shockwave rings and sparks.
4. **Seamless visuals.** Smoothing and particles carry state from frame to frame, so one warm-up pass is
   run first. That way the state at frame 0 matches the end of the loop. Particle randomness is seeded per
   frame so both passes agree.

The medallion is lit like real metal: the chrome reflects a simple studio environment (bright soft-box
sky, dark horizon line, grey floor), and the engraved clef's walls are shaded according to whether they
face the light.
