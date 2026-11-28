// The single description of the neon umbrella storm, shared by both renderers.
// The browser preview loads this file as a script; render_umbrella.py strips the // comment lines and
// reads the rest as JSON - so keep the body strict JSON (no inline comments, no trailing commas).
//
// Units: a 1000 x 1000 box centred on (0,0), y pointing DOWN (screen convention). Times are seconds.
//
// umbrella             neon tubes: canopy = upper half of an ellipse; scallops = arcs between the tips
//                      (tipsX) rising by scallopRise; ribs = upper half of a narrower ellipse; pole; finial
// neon                 tube colour runs top -> bottom through the three stops; core = white-hot centre
// leather              procedural backdrop: fine grain (fbm noise) + creases (thin lines where a slow noise
//                      crosses zero), shaded as bumps by a light from lightDeg; lit = colour under lightning
// storm                rain intensity: `light` at the loop ends, rising to 1 over rampUp, falling over rampDown
// rain                 each drop falls a whole number of times per loop (cycles), so the rain loops seamlessly;
//                      a drop is visible when the storm intensity exceeds its own random threshold
// drips                neon drops that form at the scallop tips (`tips` = indexes into tipsX; not the middle
//                      one, which would run down the pole) and fall; more of them in heavy rain
// lightning.events     [time, x of the bolt (null = sheet lightning, no bolt), strength]
// flicker              neon flicker, stronger in heavy rain; dips = brief brown-outs [time, length, depth]
const SPEC = {
  "duration": 15,
  "umbrella": { "canopyY": 20, "halfWidth": 340, "top": -330, "tipsX": [-340, -170, 0, 170, 340],
                "scallopRise": 55, "ribHalfWidth": 170, "poleBottom": 400, "finial": 24,
                "tube": 15, "core": 3.5 },
  "neon": { "top": [255, 60, 200], "mid": [120, 90, 255], "bottom": [40, 215, 255], "core": [255, 235, 255], "coreAlpha": 0.55,
            "glowNear": 6, "glowFar": 20, "glowAmount": 0.55, "wallBlur": 70, "wallAmount": 0.45 },
  "leather": { "seed": 21, "base": [21, 23, 33], "lit": [150, 160, 205], "grain": 0.09, "octaves": 4,
               "crease": 0.011, "creaseWidth": 0.045, "creaseDepth": 0.7, "grainDepth": 0.6, "bump": 4.0,
               "mottle": 0.003, "lightDeg": -40, "vignette": 0.6 },
  "storm": { "light": 0.12, "rampUp": [2.5, 8.0], "rampDown": [11.0, 14.5] },
  "rain": { "count": 420, "seed": 7, "slant": 0.12, "top": -560, "bottom": 560, "length": [40, 95],
            "cycles": [4, 9], "alpha": [0.22, 0.65], "width": [1.2, 2.4], "color": [200, 215, 255],
            "splashTime": 0.14, "splashSize": 14 },
  "drips": { "count": 30, "seed": 12, "form": 0.7, "gravity": 1500, "size": [10, 14], "tipY": 26, "tips": [0, 1, 3, 4],
             "colors": [[255, 80, 210], [70, 225, 255]] },
  "lightning": { "seed": 3, "color": [215, 200, 255],
                 "events": [[6.1, null, 0.35], [7.4, null, 0.3], [8.4, 300, 1.0], [9.5, -320, 0.85], [10.9, 260, 1.0]],
                 "flashLit": 0.85, "flashTint": 0.12 },
  "flicker": { "amount": 0.07, "dips": [[9.62, 0.08, 0.5], [9.78, 0.05, 0.35], [12.2, 0.07, 0.4]] }
};
