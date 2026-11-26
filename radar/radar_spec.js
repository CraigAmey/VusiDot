// The single description of the radar animation, shared by both renderers.
// The browser preview loads this file as a script; render_radar.py strips the // comment lines and
// reads the rest as JSON - so keep the body strict JSON (no inline comments, no trailing commas).
//
// Units: a 1000 x 1000 box centred on (0,0). Bearings are degrees clockwise from north (000 = up),
// ranges are fractions of the display radius. Times are seconds; one sweep = one loop.
//
// scope.rings          range rings (bright); minorRings = dim rings between them
// scope.spokes         bright radial lines every 30 deg; minorSpokeDeg = dim ones (from the first ring out)
// sweep.trailDeg       angular length of the phosphor trail behind the beam; trailPower shapes its fade
// phosphor.decayDeg    how far (in degrees of beam travel) a painted echo takes to fade to ~37 %
// contact              the target: the Vusi Dot logo, revealed as the beam crosses it, with ping rings
// logo                 Vusi Dot mark, normalised to a unit circle (same geometry as the watch)
const SPEC = {
  "period": 4.0,
  "startBearing": 348,
  "colors": { "background": [0, 0, 0], "disc": [0, 46, 6], "phosphor": [60, 255, 60], "hot": [200, 255, 200] },
  "scope": { "radius": 432, "rings": 4, "minorRings": 4, "spokes": 12, "minorSpokeDeg": 6,
             "ringWidth": 2.4, "minorWidth": 1.0, "ringAlpha": 0.9, "minorAlpha": 0.35, "outerWidth": 3 },
  "labels": { "everyDeg": 6, "radius": 462, "size": 15, "alpha": 0.75, "cardinalAlpha": 1.0 },
  "sweep": { "trailDeg": 56, "trailPower": 1.6, "trailAlpha": 0.32, "beamWidth": 5 },
  "phosphor": { "decayDeg": 150, "floor": 0.18 },
  "blips": [ [302, 0.78], [318, 0.55], [334, 0.82], [228, 0.38], [251, 0.71], [148, 0.47] ],
  "blipRadius": 6,
  "contact": { "bearing": 90, "range": 0.62, "logoScale": 110, "ringR": 62, "pingCount": 2, "pingSpeed": 140,
               "pingLife": 1.1, "pingGap": 0.35 },
  "logo": { "bar": { "x1": -0.175, "y1": -0.154, "x2": -0.036, "y2": 0.175, "width": 0.19 },
            "ring": { "cx": 0.2, "cy": -0.179, "r": 0.074, "width": 0.045 } },
  "glow": { "blurNear": 3, "blurFar": 10, "amount": 0.7 }
};
