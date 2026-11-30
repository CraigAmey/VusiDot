// The single description of the tachometer and its rev animation, shared by both renderers.
// The browser preview loads this file as a script; render_tach.py strips the // comment lines and reads
// the rest as JSON - so keep the body strict JSON (no inline comments, no trailing commas).
//
// Units: a 1000 x 1000 box centred on (0,0). Gauge angles are degrees clockwise from 12 o'clock;
// the scale runs from startDeg (0 rpm) to endDeg (maxRpm). Times are seconds.
//
// dial.r               radius of the dial face; rim = the dark ring round it with the blue glow
// face                 spun-metal finish: blue gradient (centre -> edge), concentric brushing (random
//                      brightness per thin ring, seeded), and a sheen where the brushing catches the light
// ticks                minor tick every minorRpm; lengths and widths are in world units
// hub.cap              the needle's hub cap: the same spun-metal recipe as the face, darker, plus a soft
//                      domed highlight (spot) offset towards the light
// numerals.r           radius each numeral's centre sits on (centred on the digit's own shape)
// needle               from the hub edge to `length`; tail = short dark stub on the other side
// logo                 engraved into the dial: dark blue floor, shadowed on the side towards the light,
//                      lit on the far side; depth = how far the walls show, in world units
// rev                  [time, rpm] keyframes; the needle eases between them and stops momentarily at each
//                      one, unless a third value gives its speed there in rpm/s (it then passes through).
//                      Keep |speed| x segment time <= 3 x rpm change, or the needle overshoots.
// innerRim             edge-light: as if a lamp hidden behind the face lights the dial from its rim. Brightest
//                      (alpha) at rOuter, fading evenly to nothing at rInner, partway along the major tick marks.
//                      power > 1 makes the fade fall away faster from the edge.
// printed              ATLAS / x1000 / RPM are printed on the face with only a faint glow, shaded top -> bottom as if lit from above
const SPEC = {
  "duration": 10,
  "maxRpm": 8000, "startDeg": -130, "endDeg": 130,
  "colors": { "background": [3, 8, 24], "face": [4, 6, 12], "faceEdge": [10, 16, 32],
              "blue": [40, 140, 255], "red": [255, 40, 40], "label": [45, 115, 230], "white": [240, 244, 255],
              "rimGlow": [30, 90, 255] },
  "dial": { "r": 445, "rimWidth": 14 },
  "innerRim": { "rOuter": 445, "rInner": 388, "color": [215, 228, 255], "alpha": 0.32, "power": 1.6 },
  "face": { "center": [22, 36, 72], "edge": [6, 10, 24], "seed": 5, "brushPerUnit": 0.6, "supersample": 3,
            "brush": 0.15, "fineBrush": 0.07, "sheen": [70, 110, 190], "sheenAmount": 0.22,
            "sheenPower": 3, "lightDeg": -40 },
  "ticks": { "minorRpm": 200, "outer": 432, "majorLen": 58, "minorLen": 22, "majorWidth": 7, "minorWidth": 3.5 },
  "redFrom": 7000,
  "numerals": { "r": 312, "size": 92 },
  "hub": { "r": 78, "rimWidth": 5,
           "cap": { "center": [40, 48, 66], "edge": [12, 14, 22], "seed": 9, "brushPerUnit": 1.0, "supersample": 3,
                    "brush": 0.18, "fineBrush": 0.08, "sheen": [90, 110, 150], "sheenAmount": 0.25,
                    "sheenPower": 3, "lightDeg": -40,
                    "spot": 0.2, "spotColor": [160, 180, 225], "spotSize": 0.45, "spotOffset": 0.4 } },
  "needle": { "length": 420, "baseWidth": 9, "tipWidth": 4, "tail": 28 },
  "label": { "text": "ATLAS", "y": -175, "size": 50, "spacing": 10 },
  "logo": { "cx": 0, "cy": 190, "scale": 200,
            "floor": [36, 90, 185], "floorAlpha": 0.85, "depth": 5,
            "shadowAlpha": 0.8, "highlight": [120, 170, 255], "highlightAlpha": 0.5,
            "bar":  { "x1": -0.175, "y1": -0.154, "x2": -0.036, "y2": 0.175, "width": 0.19 },
            "ring": { "cx": 0.2, "cy": -0.179, "r": 0.074, "width": 0.045 } },
  "printed": { "top": [105, 160, 245], "bottom": [28, 62, 150], "glow": 6, "glowAlpha": 0.45 },
  "units": { "small": "x1000", "smallY": 300, "smallSize": 30, "big": "RPM", "bigY": 360, "bigSize": 52 },
  "glow": { "blurNear": 3, "blurFar": 12, "amount": 0.55, "needleAmount": 1.0 },
  "rev": [[0, 1500], [1.0, 1500], [1.35, 6000], [2.1, 2500], [2.45, 7000], [3.2, 2500],
          [3.55, 8000], [4.75, 2500, -1200], [7.25, 1500], [10, 1500]]
};
