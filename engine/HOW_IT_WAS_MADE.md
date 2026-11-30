# How the jet engine was made

## Version 1

The first jet engine animation was made earlier, before this repository: a detailed fan that spooled
up behind an iris shutter. It looked good full-size, but on the badge itself (a 3-inch round screen on the
back of a car) it was too finely detailed, and at full speed the fan became a blur.

## Version 2 (this one)

Rebuilt from scratch in code with three goals from Craig: **fewer blades** (12), a **thicker cowl**, and a
**slower spin**, so that at full speed it still looks like something spinning.

**Choosing the top speed.** The limit is aliasing. Film a spinning fan at 60 frames a second and once it
turns more than half a blade gap per frame, the eye can match each blade to the *wrong* one in the next frame
and the fan seems to slow, stop or reverse. With 30° between blades, 1.2 rev/s (7.2° per frame) leaves
plenty of margin. A little motion blur, averaging several copies of the rotor over half a frame's turn,
takes the edge off the stepping without blurring the blades into a disc.

**The cowl** is lit per pixel: each point on the ring is treated as part of a rounded tube, its surface
direction worked out from where it sits across the ring, then lit with a soft light from the upper left and
a sharp specular highlight. That's why it looks like polished metal from just a few lines of numpy.

**Review rounds:**

- First blades were too wide and too bright, with polygon-looking tips. They were narrowed, darkened and
  given a true arc at the tip, following the casing.
- Then the opposite: Craig asked for much lighter blades, which read far better against the dark intake.
- The lights became curved rectangular segments following the arc of the cowl, each with a dark border,
  glowing navy blue when stopped and blending to bright red at full speed.
- The animation: 1 s stopped, accelerate to 0.5 rev/s over 4 s, on to full speed in 3 s, hold for 3 s,
  then a gradual 5 s slowdown to a stop.
- A ring painted on the blades came back from the first version. First white at half the fan's radius;
  moved out to three quarters; then, since white barely showed on the pale blades, **dark grey**. It's
  clipped to each blade so it only appears where there's blade, and reads as a circle turning with the fan.

**A bug along the way.** A scripted edit to the browser preview went wrong and repeated part of the file
thousands of times (a 225-line page became over 200,000 lines). Because the bad edit was a pure
insertion, removing every copy of the inserted text recovered the original exactly, and the edit was then
redone correctly.

## Things worth looking at in the code

- `build_angle_table()`: integrating speed into angle, and nudging the speed curve so the loop is a whole
  number of turns.
- `make_base()`: per-pixel lighting of the cowl in a dozen lines of numpy.
- The motion blur in `render()`: how many copies to draw is worked out from how far the fan turns per frame.
