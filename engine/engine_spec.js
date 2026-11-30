// The single description of the jet engine, shared by both renderers.
// The browser preview loads this file as a script; the Python renderer strips the // comment lines and reads
// the rest as JSON - so keep the body strict JSON (no inline comments, no trailing commas).
//
// Units: a 1000 x 1000 box centred on (0,0), y down. Angles in degrees, clockwise from 12 o'clock.
//
// cowl                 the polished lip round the intake: a rounded ring from rIn to rOut, lit as metal
// leds                 curved rectangular lights (each an arc segment from rIn to rOut, widthDeg wide) with
//                      a dark border, set in a groove just inside the cowl; colour follows the fan speed
//                      from the first colour (stopped) to the last (full speed)
// fan.sweepDeg         how far each blade curves round from root to tip
// fan.rootWidthDeg/tipWidthDeg   angular width of each blade at root and tip (the rest of the 360/blades is gap)
// fan.shading          brightness at the leading edge, trailing edge, and how much a blade brightens when it
//                      faces the light (that flicker is what tells the eye it is turning)
// spinner              the bronze nose cone, with a painted spiral (like real engines) and a centre target
// motionBlur.shutter   fraction of each frame the "camera shutter" is open (0.5 = film's classic 180 degrees)
// speed.maxRevPerSec   kept low enough that each frame turns the fan well under half a blade spacing
// timeline.keys        [time, rev/s(, rate of change)] - the fan speed eases between them (cubic Hermite, as on the
//                      tachometer); a third value lets the speed carry on changing through a key instead of
//                      levelling off there. The whole curve is scaled very slightly so one loop is a whole number
//                      of turns (the spinner's spiral only matches up after whole turns), so the loop is seamless
// ring: dark grey band painted across the blades (only where there is blade) at radius r - about three quarters of the way out along the blades
const SPEC = {
  "light": [-0.5, 0.6, 0.62],
  "cowl": { "rIn": 372, "rOut": 478, "color": [96, 118, 150], "spec": [235, 242, 255], "ambient": 0.25,
            "diffuse": 0.75, "specular": 0.9, "shininess": 40 },
  "leds": { "count": 24, "rIn": 354, "rOut": 370, "widthDeg": 9, "border": 3, "borderColor": [4, 6, 10],
            "groove": [346, 378], "glow": 10, "colors": [[28, 50, 190], [255, 28, 28]] },
  "intake": { "inner": [14, 20, 32], "outer": [4, 6, 10] },
  "fan": { "blades": 12, "rRoot": 112, "rTip": 346, "sweepDeg": 38, "sweepPower": 1.3,
           "rootWidthDeg": 13, "tipWidthDeg": 17, "color": [190, 204, 224],
           "shading": { "leading": 1.12, "trailing": 0.62, "facing": 0.15 }, "edge": [245, 249, 255] },
  "ring": { "r": 260, "width": 12, "color": [60,64,72], "alpha": 1.0 },
  "spinner": { "r": 108, "color": [150, 100, 60], "highlight": [255, 215, 170], "spiral": [245, 245, 240],
               "spiralTurns": 0.9, "spiralWidth": 9, "targetR": 26 },
  "motionBlur": { "shutter": 0.5, "maxSubframes": 10, "degPerSubframe": 0.8 },
  "speed": { "maxRevPerSec": 1.2 },
  "timeline": { "duration": 16,
                "keys": [[0, 0], [1, 0], [5, 0.5, 0.18], [8, 1.2], [11, 1.2], [16, 0]] }
};
