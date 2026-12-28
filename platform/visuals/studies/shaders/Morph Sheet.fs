/*{
  "DESCRIPTION": "Flat, full frame: one continuous sheet flowing sideways, with shapes pressed up into it from below. Each shape morphs on its own time as a wave crosses the sheet (a circle stretches into a pill, pinches in two, turns and melts back), and the sheet stretches between neighbours and relaxes as they change. Colour comes from the sheet's slope and drifts through the palette over the loop. The whole sheet moves one way.",
  "CREDIT": "CLUB66, 2026. Ray-capsule and ray-sphere intersections and 2D distances after Inigo Quilez (MIT).",
  "ISFVSN": "2",
  "CATEGORIES": [
    "Generator",
    "CLUB66"
  ],
  "INPUTS": [
    {
      "NAME": "colorA",
      "TYPE": "color",
      "DEFAULT": [
        1.0,
        0.369,
        0.471,
        1.0
      ]
    },
    {
      "NAME": "colorB",
      "TYPE": "color",
      "DEFAULT": [
        1.0,
        0.667,
        0.275,
        1.0
      ]
    },
    {
      "NAME": "colorC",
      "TYPE": "color",
      "DEFAULT": [
        0.588,
        0.314,
        0.902,
        1.0
      ]
    },
    {
      "NAME": "drive",
      "TYPE": "float",
      "DEFAULT": 0.3,
      "MIN": 0.0,
      "MAX": 1.0
    },
    {
      "NAME": "loopSeconds",
      "TYPE": "float",
      "DEFAULT": 16.0,
      "MIN": 10.0,
      "MAX": 240.0
    }
  ]
}*/

const float TAU = 6.28318530718;
// The palette as a cyclic ramp through its three colours, in bands: mostly flat, with soft edges.
vec3 ramp(float t) {
  t = fract(t) * 3.0;
  float f = smoothstep(0.2, 0.8, fract(t));
  if (t < 1.0) return mix(colorA.rgb, colorB.rgb, f);
  if (t < 2.0) return mix(colorB.rgb, colorC.rgb, f);
  return mix(colorC.rgb, colorA.rgb, f);
}
// Colour that follows the form: the ramp read by how far the surface turns away from the viewer (fresnel), so bands
// run round each shape; a clay diffuse light from the upper left, a highlight tinted by the surface, and a rim of the
// opposite colour. Light and view are in screen space, whatever the object does.
vec3 shade(vec3 n, float hue) {
  vec3 L = normalize(vec3(-0.45, 0.6, 0.66));
  vec3 Hv = normalize(L + vec3(0.0, 0.0, 1.0));
  float fr = 1.0 - max(n.z, 0.0);
  vec3 base = ramp(hue + 1.4 * fr * fr - 0.25 * n.y);
  float diff = clamp((dot(n, L) + 0.4) / 1.4, 0.0, 1.0);
  float sp = pow(clamp(dot(n, Hv), 0.0, 1.0), 48.0);
  return base * (0.12 + 0.88 * diff) + mix(vec3(1.0), base, 0.35) * sp * 0.55 + ramp(hue + 0.5) * pow(fr, 3.0) * 0.6;
}
// Near black, a little lighter in the middle: the colour carries the picture.
vec3 ground(vec2 p) { return vec3(0.027, 0.027, 0.035) * (1.0 - 0.35 * clamp(p.x * p.x * 0.8 + p.y * p.y * 1.4, 0.0, 1.0)); }
float hash(vec2 q) { return fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453); }
vec3 dither(vec3 c) { return c + (hash(gl_FragCoord.xy) - 0.5) / 255.0; }
float easeIO(float x) { x = clamp(x, 0.0, 1.0); return x * x * (3.0 - 2.0 * x); }
// Ray-sphere and ray-capsule intersections (Inigo Quilez, MIT): distance along the ray, or -1.
float sphIntersect(vec3 ro, vec3 rd, vec3 ce, float ra) {
  vec3 oc = ro - ce;
  float b = dot(oc, rd), c = dot(oc, oc) - ra * ra, h = b * b - c;
  return h < 0.0 ? -1.0 : -b - sqrt(h);
}
float capIntersect(vec3 ro, vec3 rd, vec3 pa, vec3 pb, float ra) {
  vec3 ba = pb - pa, oa = ro - pa;
  float baba = dot(ba, ba), bard = dot(ba, rd), baoa = dot(ba, oa), rdoa = dot(rd, oa), oaoa = dot(oa, oa);
  float a = baba - bard * bard, b = baba * rdoa - baoa * bard, c = baba * oaoa - baoa * baoa - ra * ra * baba;
  float h = b * b - a * c;
  if (h >= 0.0) {
    float t = (-b - sqrt(h)) / a;
    float y = baoa + t * bard;
    if (y > 0.0 && y < baba) return t;
    vec3 oc = (y <= 0.0) ? oa : ro - pb;
    b = dot(rd, oc); c = dot(oc, oc) - ra * ra; h = b * b - c;
    if (h > 0.0) return -b - sqrt(h);
  }
  return -1.0;
}
// A capsule from a to b (3D, frame heights, centred; a == b is a sphere) of radius r, seen straight on. Coverage is
// from its silhouette, which for a straight-on view is exactly the 2D stadium round the projected axis, anti-aliased
// over one pixel; the surface is from the ray hit. v: a direction across the capsule that turns with it, so its
// colour rolls round the surface as it spins. rgb: colour; a: coverage.
vec4 capsule3(vec2 p, vec3 a, vec3 b, float r, vec3 v, float hue, float px) {
  vec2 pa = p - a.xy, ba = b.xy - a.xy;
  float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-8), 0.0, 1.0);
  vec2 e = pa - ba * h;
  float cov = clamp((r - length(e)) / px + 0.5, 0.0, 1.0);
  if (cov <= 0.0) return vec4(0.0);
  // The ray starts just in front of the shape: from far away (z = 10) the intersection cancelled badly in single
  // precision for small shapes and their highlights speckled (review, 28 Dec).
  vec3 ro = vec3(p, max(a.z, b.z) + r + 0.01), rd = vec3(0.0, 0.0, -1.0), ax = b - a;
  bool sph = dot(ax, ax) < 1e-8;
  float t = sph ? sphIntersect(ro, rd, a, r) : capIntersect(ro, rd, a, b, r);
  vec3 n;
  float along;
  if (t > 0.0) {
    vec3 q = ro + t * rd - a;
    along = sph ? 0.5 : clamp(dot(q, ax) / dot(ax, ax), 0.0, 1.0);
    n = (q - ax * along) / r;
  } else {                                              // the anti-aliased rim just outside the hit
    along = h;
    n = vec3(e / max(length(e), 1e-6), 0.0);
  }
  return vec4(shade(n, hue + 0.3 * dot(n, v) + 0.2 * along), cov);
}
// 2D distance to a segment, and Inigo Quilez's quadratic smooth minimum (MIT): shapes that merge like liquid.
float sdSeg2(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0)); }
float smin(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
float backOut(float x) { x = clamp(x, 0.0, 1.0) - 1.0; return 1.0 + x * x * (2.70158 * x + 1.70158); }
vec3 rotY(vec3 q, float a) { return vec3(cos(a) * q.x + sin(a) * q.z, q.y, -sin(a) * q.x + cos(a) * q.z); }
vec3 rotX(vec3 q, float a) { return vec3(q.x, cos(a) * q.y - sin(a) * q.z, sin(a) * q.y + cos(a) * q.z); }
vec3 rotZ(vec3 q, float a) { return vec3(cos(a) * q.x - sin(a) * q.y, sin(a) * q.x + cos(a) * q.y, q.z); }

float gHue;
// The sheet's height at w (scroll space, frame heights). Each shape is two lobes melted by its own amount; inside it
// a dome; around it the sheet is drawn up towards it, so between neighbours it stretches. Heights are joined by a
// smooth maximum, so the sheet is one surface.
float sheetH(vec2 w, float C, float ph, float drv) {
  float K = 14.0 / C, acc = 0.0, hs = 0.0, ws = 0.0;
  float j0 = floor(w.y / C);
  for (int j = -1; j <= 1; j++) {
    float row = j0 + float(j);
    float off = mod(row, 2.0) * 0.5 * C;                 // alternate rows half a cell along
    float i0 = floor((w.x - off) / C);
    for (int i = -1; i <= 1; i++) {
      vec2 cid = vec2(i0 + float(i), row);
      vec2 cm = mod(cid, vec2(4.0, 2.0));                // the pattern repeats every 4 x 2 cells: seamless
      vec2 q = w - vec2((cid.x + 0.5) * C + off, (row + 0.5) * C);
      float m = fract(2.0 * ph + (cm.x + cm.y * 4.0) / 8.0);   // two morphs per loop, a wave across the sheet
      float st = backOut(clamp(m / 0.2, 0.0, 1.0)) * (1.0 - smoothstep(0.8, 1.0, m));
      float sp = smoothstep(0.25, 0.45, m) * (1.0 - smoothstep(0.7, 0.9, m));
      float ang = 1.5707963 * backOut(clamp((m - 0.5) / 0.22, 0.0, 1.0));
      vec2 u = vec2(cos(ang), sin(ang));
      float R = C * 0.3;
      float dist = R * (0.9 * st + 0.8 * sp), r = R * (1.0 - 0.2 * st);
      float d = smin(length(q - u * dist) - r, length(q + u * dist) - r, R * mix(1.2, 0.1, sp));
      float t = clamp(1.0 + d / r, 0.0, 1.0);
      float s0 = r * (0.5 + 0.15 * drv);                 // how far the sheet is drawn up at the shape's edge
      // the sheet drawn up around the shape, faded out before the edge of the 3 x 3 search (no seams)
      float skirt = s0 * exp(-max(d, 0.0) / (0.9 * r)) * (1.0 - smoothstep(0.85 * C, 1.35 * C, length(q)));
      // the dome sits on top of the rise: one surface with a crisp rim, no trough
      float b = d < 0.0 ? s0 + (r * (0.85 + 0.25 * drv) - s0 * 0.4) * sqrt(max(0.0, 1.0 - t * t)) : skirt;
      float e = exp(K * b);
      acc += e;
      float wt = e - 1.0 + 1e-4;                         // shapes far away (height 0) have no say in the colour
      hs += wt * (cm.x * 0.07 + cm.y * 0.13 + 0.2 * st); ws += wt;
    }
  }
  gHue = hs / ws;
  // a gentle wave through the sheet itself, moving with it, so it curves everywhere (whole periods per loop)
  float base = C * 0.12 * sin(TAU * w.x / (2.0 * C)) * sin(TAU * w.y / (2.0 * C) + 1.0);
  return log(acc) / K + base;
}

void main() {
  vec2 res = RENDERSIZE;
  float px = 1.0 / res.y;
  vec2 p = (gl_FragCoord.xy - 0.5 * res) / res.y;      // in frame heights, centre origin, y up
  float ph = fract(TIME / loopSeconds);                 // every movement makes whole cycles per loop: seamless
  vec3 col = ground(p);

  float C = 1.0 / 2.6;                                   // about four and a half shapes across, two and a half down
  vec2 w = vec2(p.x + 4.0 * C * ph, p.y);                // the sheet moves one way, four cells per loop
  float h = sheetH(w, C, ph, drive);
  float hue = gHue;
  float hx = sheetH(w + vec2(px, 0.0), C, ph, drive), hy = sheetH(w + vec2(0.0, px), C, ph, drive);
  vec3 n = normalize(vec3(-(hx - h) / px, -(hy - h) / px, 1.0));
  // Colour from the slope, strongly, so the whole sheet carries bands; light, highlight and rim as everywhere else.
  // The colour drifts once through the palette per loop.
  vec3 L = normalize(vec3(-0.45, 0.6, 0.66)), Hv = normalize(L + vec3(0.0, 0.0, 1.0));
  float fr = 1.0 - n.z;
  vec3 base = ramp(hue + ph + 2.6 * fr + 0.3 * n.x - 0.2 * n.y);
  float diff = clamp((dot(n, L) + 0.4) / 1.4, 0.0, 1.0);
  float sp = pow(clamp(dot(n, Hv), 0.0, 1.0), 40.0);
  col = base * (0.18 + 0.82 * diff) + mix(vec3(1.0), base, 0.3) * sp * 0.6 + ramp(hue + ph + 0.5) * pow(fr, 2.0) * 0.5;
  gl_FragColor = vec4(dither(col), 1.0);
}
