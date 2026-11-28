// The single description of the spinning gold coin, shared by both renderers.
// The browser preview loads this file as a script; render_coin.py strips the // comment lines and reads
// the rest as JSON - so keep the body strict JSON (no inline comments, no trailing commas).
// The faces' relief comes from relief_front.png / relief_back.png, made by make_relief.py.
//
// Units: a 1000 x 1000 box centred on (0,0), y down. Angles in degrees, times in seconds.
//
// coin.relief          how tall the relief is, in world units (height 1 in the map = this tall)
// gold                 base colour, the colour of reflections, and the specular highlight colour. Two finishes,
//                      blended by each texel's frost value: mirror (the polished field and rim: mostly sharp
//                      reflection) and frost (the matte design: mostly diffuse light, soft highlights)
// coin.supersample     samples per pixel (each way) in the browser preview; videoSupersample in the video
// light                direction the light comes from (x right, y up, z towards the viewer)
// studio               the simple environment the gold reflects: dark floor, bright sky, a tall softbox to
//                      one side whose reflection sweeps across the coin as it turns, and a soft fill behind
//                      the camera (front) - what the coin's flat field reflects when it faces you
// spin                 hold the front, half-turn, hold the back, half-turn on round to the front;
//                      sway = a gentle back-and-forth during the holds (whole cycles per loop)
// edge.ridges          the reeding (milled grooves) round the coin's edge
const SPEC = {
  "duration": 8,
  "coin": { "r": 340, "thickness": 46, "relief": 16, "supersample": 2, "videoSupersample": 3 },
  "background": { "centre": [22, 96, 62], "edge": [2, 18, 12], "glowY": -60 },
  "shadow": { "dx": 26, "dy": 34, "blur": 26, "alpha": 0.55 },
  "gold": { "base": [215, 152, 40], "reflect": [255, 192, 80], "spec": [255, 246, 215], "cavity": 0.25,
            "mirror": { "ambient": 0.10, "diffuse": 0.25, "reflection": 1.0, "specular": 1.0, "shininess": 140 },
            "frost":  { "ambient": 0.30, "diffuse": 0.80, "reflection": 0.35, "specular": 0.35, "shininess": 12 } },
  "light": [-0.45, 0.55, 0.70],
  "studio": { "floor": 0.12, "sky": 0.95, "horizon": 0.15, "softboxX": -0.55, "softboxWidth": 0.16, "softbox": 0.9,
              "front": 0.42 },
  "spin": { "hold": 2.8, "turn": 1.2, "swayDeg": 7, "swayCycles": 2 },
  "edge": { "ridges": 150, "depth": 0.22, "shade": 0.85 }
};
