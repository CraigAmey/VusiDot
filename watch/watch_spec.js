// The single description of the VUSI watch and its animation, shared by both renderers.
// The browser preview loads this file as a script; render_watch.py reads the JSON between the
// first "{" and the last "}" — so keep the body strict JSON (no comments, no trailing commas).
//
// Units: the watch lives in a 1000 x 1000 box centred on (0,0); renderers scale to any output size.
// Watch angles are degrees clockwise from 12 o'clock. Times are seconds from the start of the loop.
const SPEC = {
  "duration": 10,
  "light": { "dx": -0.6, "dy": -0.8 },
  "fonts": { "bold": "fonts/Poppins-Bold.ttf", "medium": "fonts/Poppins-Medium.ttf", "regular": "fonts/Poppins-Regular.ttf" },
  "caseR": 498,
  "caseColor": [28, 22, 14],
  "bezel":  { "rInner": 400, "rOuter": 476, "gripOuter": 496, "notches": 120, "clickDeg": 6, "gripTiltDeg": 40 },
  "engrave": [40, 26, 4, 0.85],
  "rehaut": { "rInner": 384, "rOuter": 400 },
  "dial":   { "r": 384, "dark": [8, 44, 24], "bright": [92, 170, 110], "lobePower": 4, "lobeFloor": 0.12 },
  "gold":   { "lo": [110, 78, 28], "mid": [206, 166, 86], "hi": [255, 240, 190] },
  "lume":   [238, 243, 222],
  "track":  [232, 240, 222, 0.8],
  "indices":{ "rOuter": 340, "rInner": 272, "width": 22, "shadowLift": 4 },
  "chapter":{ "rOuter": 378, "rMinor": 367, "rMajor": 356 },
  "logo":   { "cx": 0, "cy": -182, "scale": 150,
              "bar":  { "x1": -0.175, "y1": -0.154, "x2": -0.036, "y2": 0.175, "width": 0.19 },
              "ring": { "cx": 0.2, "cy": -0.179, "r": 0.074, "width": 0.045 } },
  "name":   { "text": "VUSI", "y": -112, "size": 58, "spacing": 10 },
  "subname":{ "text": "AUTOMATIC", "y": -70, "size": 19, "spacing": 6, "color": [236, 242, 226, 0.85] },
  "date":   { "cx": 0, "cy": 250, "w": 74, "h": 58, "font": 44, "frame": 6,
              "tachLabel": "RPM", "tachLabelSize": 30, "tachLabelColor": [212, 32, 32] },
  "tach":   { "numeralR": 205, "zeroR": 222, "numeralSize": 40, "redFromDeg": 210, "redToDeg": 240,
              "label": "×1000 r/min", "labelY": 150, "labelSize": 22 },
  "start":  { "hours": 22.166666666666668, "date": 28 },
  "hands": {
    "hour":   { "length": 215, "tail": 40, "width": 32, "lift": 6 },
    "minute": { "length": 330, "tail": 40, "width": 24, "lift": 9 },
    "second": { "length": 360, "tail": 85, "width": 5,  "lift": 12, "counterweight": 13, "lollipopR": 11 }
  },
  "shadow": { "blur": 4, "opacity": 0.45 },
  "timeline": {
    "bezelOut":  { "start": 1.0, "end": 2.0, "clicks": 10 },
    "ffStart": 2.0, "ffEnd": 3.0,
    "tachIn":  [3.0, 3.5],
    "rev": [[3.0, 0], [3.35, 2300], [3.8, 1500], [4.3, 1500],
            [4.62, 7000], [5.35, 2000], [5.65, 7000], [6.4, 1900], [6.7, 7000],
            [7.8, 1500], [8.2, 1500], [8.5, 0]],
    "tachOut": [8.3, 8.8],
    "dateToTach": [3.0, 3.5],
    "dateFromTach": [8.6, 9.1],
    "rewind":  [8.6, 10.0],
    "bezelBack": { "start": 8.6, "end": 9.9, "clicks": 50 }
  }
};
