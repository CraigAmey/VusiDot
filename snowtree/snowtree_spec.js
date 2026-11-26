// The single description of the snowflake tree and its animation, shared by both renderers.
// The browser preview loads this file as a script; render_snowtree.py strips the // comment lines
// and reads the rest as JSON - so keep the body strict JSON (no inline comments, no trailing commas).
//
// World units: the scene fits a 1000 x 1000 box; y is UP in the 3D world and the trunk is the y axis.
// The tree is three upright planes crossing at the trunk (60 deg apart), each carrying snowflake-arm
// branches on both sides. Times are seconds from the start of the loop.
//
// tree.maxReach            horizontal reach of the lowest branches (the tips trace a cone)
// tree.angleTop/BottomDeg  branch angle from the trunk: upswept at the top, level at the bottom
// tree.minorRatio          length of the small in-between branches relative to the main ones
// tree.coreWeight          how bright each kind of line is; haloWeight: how much it adds to the glow
// star.turnsPerLoop        slow in-plane turn of the star; a multiple of 1/6 keeps the loop seamless
// light                    where the light comes from (for glints as the planes turn)
// accents                  ornament/flurry colours: light blue, deep blue, LED red. coreWhite = white
//                          mixed into each crystal's core; haloBoost = extra glow (red looks dimmer)
// motion.spinUpPower       > 1 gathers speed slowly then faster, like a motor winding up
// motion.dropTime          how quickly the burst kills the speed
// burst                    flakes are flung with the branch's own (scaled) velocity, slowed by drag,
//                          then drift on their own heading; bg* = background lit up by the burst
const SPEC = {
  "background": { "inner": [16, 32, 70], "outer": [2, 4, 12] },
  "camera": { "distance": 2200, "elevationDeg": 8, "zoom": 0.68, "offsetY": -30 },
  "tree": {
    "planes": 3,
    "trunkBottom": -410, "trunkTop": 360,
    "firstBranchY": -390, "lastBranchY": 300, "levels": 11,
    "maxReach": 400,
    "angleTopDeg": 55, "angleBottomDeg": 96,
    "minorRatio": 0.55,
    "barbs": { "count": 8, "angleDeg": 60, "lengthFrac": 0.38, "start": 0.14, "end": 0.92 },
    "twigs": { "minBarb": 28, "count": 2, "lengthFrac": 0.5, "angleDeg": 60 },
    "tip":   { "lengthFrac": 0.13, "minLength": 10, "widthFrac": 0.3 },
    "widths": { "trunk": 6, "branch": 3.2, "barb": 1.6, "twig": 1 },
    "coreWeight": { "trunk": 1, "branch": 1, "barb": 0.85, "twig": 0.6 },
    "haloWeight": { "trunk": 1, "branch": 0.8, "barb": 0.35, "twig": 0.12 }
  },
  "star": { "radius": 62, "turnsPerLoop": 0.5 },
  "look": { "core": [236, 246, 255], "halo": [100, 160, 255], "blurNear": 5, "blurFar": 16, "haloAlpha": 0.5,
            "depthNear": 1, "depthFar": 0.4, "edgeOnFloor": 0.5, "glintPower": 40 },
  "light": { "azimuthDeg": -40, "elevationDeg": 25 },
  "accents": { "colors": [[45, 150, 255], [60, 95, 235], [255, 0, 0]], "coreWhite": [0.35, 0.35, 0.08],
               "haloBoost": [1, 1, 1.5], "ornamentFill": 0.6, "ornamentSeed": 3, "flurryFraction": 0.33 },
  "motion": { "duration": 15, "idleRevPerSec": 0.125, "spinUpStart": 3.0, "burstAt": 8.5, "peakRevPerSec": 2.6,
              "spinUpPower": 2.2, "dropTime": 0.12, "glowWithSpeed": 0.4 },
  "burst": { "count": 200, "seed": 11, "sizeMin": 11, "sizeMax": 30,
             "flingScale": 0.34, "flingRandom": [0.5, 1.15], "outward": [80, 320], "upward": [150, 650],
             "drag": 1.8, "driftSpeed": [45, 140], "driftDown": [-30, 70], "sway": [10, 36], "swayHz": [0.4, 1.1],
             "tumbleHz": [0.25, 1.0], "spinHz": [-0.5, 0.5], "flash": 1.3, "flashDecay": 0.3, "fadeOut": 1.2,
             "bgFlash": 0.55, "bgFlashDecay": 0.45, "bgWithSpeed": 0.08, "bgColor": [150, 195, 255], "bgCenterY": -40 }
};
