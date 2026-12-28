/*{
  "DESCRIPTION": "Flat, full frame: one continuous sheet flowing sideways, with shapes of different sizes pressed up into it in five close, straight lanes. A morph crosses the sheet as a wave (a circle stretches into a pill, pinches in two, one half swells as the other shrinks, and they melt back); shapes that meet melt into one, and the sheet is drawn up around them, tenting between neighbours. Colour comes from the slope and drifts through the palette over the loop. The whole sheet moves one way.",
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
    },
    {
      "NAME": "bpm",
      "TYPE": "float",
      "DEFAULT": 120.0,
      "MIN": 60.0,
      "MAX": 180.0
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
  float alongS;                                         // a smooth "along" for near-spheres (no hard colour line)
  if (t > 0.0) {
    vec3 q = ro + t * rd - a;
    along = sph ? 0.5 : clamp(dot(q, ax) / dot(ax, ax), 0.0, 1.0);
    n = (q - ax * along) / r;
    alongS = sph ? 0.5 : clamp(0.5 + 0.5 * dot(q - 0.5 * ax, normalize(ax)) / (0.5 * length(ax) + r), 0.0, 1.0);
  } else {                                              // the anti-aliased rim just outside the hit
    along = h;
    n = vec3(e / max(length(e), 1e-6), 0.0);
    alongS = clamp(0.5 + 0.5 * (h - 0.5) * length(ba) / (0.5 * length(ba) + r), 0.0, 1.0);
  }
  along = mix(alongS, along, smoothstep(0.0, r, length(ax)));   // pills a radius or longer: as before
  return vec4(shade(n, hue + 0.3 * dot(n, v) + 0.2 * along), cov);
}
// 2D distance to a segment, and Inigo Quilez's quadratic smooth minimum (MIT): shapes that merge like liquid.
float sdSeg2(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0)); }
float smin(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
float backOut(float x) { x = clamp(x, 0.0, 1.0) - 1.0; return 1.0 + x * x * (2.70158 * x + 1.70158); }
vec3 rotY(vec3 q, float a) { return vec3(cos(a) * q.x + sin(a) * q.z, q.y, -sin(a) * q.x + cos(a) * q.z); }
vec3 rotX(vec3 q, float a) { return vec3(q.x, cos(a) * q.y - sin(a) * q.z, sin(a) * q.y + cos(a) * q.z); }
vec3 rotZ(vec3 q, float a) { return vec3(cos(a) * q.x - sin(a) * q.y, sin(a) * q.x + cos(a) * q.y, q.z); }

float gD, gS, gHue;
// One shape's morph at this moment: its size, how far its two halves are apart along the lane, their radii, and how
// soft the neck between them is. Shared by the outline, the sheet and the 3D shape, so all three agree.
void msMorph(vec2 cm, float ph, float R0, out float R, out float st, out float dist, out float r1, out float r2,
             out float kk) {
  R = R0 * (0.9 + 0.2 * hash(cm));                      // shapes of slightly different sizes
  float m = fract(4.0 * ph + cm.x / 8.0 + cm.y * 0.3);   // four morphs per loop, a wave across the sheet
  st = backOut(clamp(m / 0.2, 0.0, 1.0)) * (1.0 - smoothstep(0.8, 1.0, m));      // stretch, with overshoot
  float sp = smoothstep(0.25, 0.45, m) * (1.0 - smoothstep(0.7, 0.9, m));       // pinch in two
  // straight paths: the halves stay on the lane; one swells while the other shrinks, then they even out
  float tr = sin(3.14159265 * clamp((m - 0.42) / 0.36, 0.0, 1.0)) * backOut(clamp((m - 0.42) / 0.12, 0.0, 1.0));
  dist = R * (0.8 * st + 0.6 * sp);
  float r = R * (1.0 - 0.2 * st);
  r1 = r * (1.0 + 0.3 * tr); r2 = r * (1.0 - 0.3 * tr);
  kk = R * mix(1.2, 0.3, sp);                            // the split keeps a soft neck
}
// The shapes as one 3D object (lobes are spheres on the sheet, z up; shapes that meet melt into one). Negative
// inside. Its slice at z = 0 is the outline used for coverage, so the rim and the shading agree.
float msField(vec3 P, vec2 CC, float ph) {
  float D = 1e3, R0 = CC.y * 0.33;
  float j0 = floor(P.y / CC.y);
  for (int j = -1; j <= 1; j++) {
    float row = j0 + float(j);
    float off = mod(row, 2.0) * 0.5 * CC.x;              // alternate lanes half a cell along
    float i0 = floor((P.x - off) / CC.x);
    for (int i = -1; i <= 1; i++) {
      vec2 cid = vec2(i0 + float(i), row);
      vec2 cm = vec2(mod(cid.x, 8.0), row);              // repeats every 8 cells along a lane: seamless, wider than the frame
      vec2 q = P.xy - vec2((cid.x + 0.5) * CC.x + off, (row + 0.5) * CC.y);
      float R, st, dist, r1, r2, kk;
      msMorph(cm, ph, R0, R, st, dist, r1, r2, kk);
      D = smin(D, smin(length(vec3(q.x - dist, q.y, P.z)) - r1, length(vec3(q.x + dist, q.y, P.z)) - r2, kk),
               0.4 * R0);
    }
  }
  return D;
}
// The sheet around the shapes at w: gD the outline (the 3D object's slice at z = 0); gS the sheet drawn up around
// the shapes, the rises added so it tents between neighbours, from a softer outline so it has no creases; gHue each
// shape's colour, by nearness.
void sheetF(vec2 w, vec2 CC, float ph, float drv) {
  float D = 1e3, S = 0.0, hs = 0.0, ws = 0.0, R0 = CC.y * 0.33;
  float j0 = floor(w.y / CC.y);
  for (int j = -1; j <= 1; j++) {
    float row = j0 + float(j);
    float off = mod(row, 2.0) * 0.5 * CC.x;
    float i0 = floor((w.x - off) / CC.x);
    for (int i = -1; i <= 1; i++) {
      vec2 cid = vec2(i0 + float(i), row);
      vec2 cm = vec2(mod(cid.x, 8.0), row);
      vec2 q = w - vec2((cid.x + 0.5) * CC.x + off, (row + 0.5) * CC.y);
      float R, st, dist, r1, r2, kk;
      msMorph(cm, ph, R0, R, st, dist, r1, r2, kk);
      float a1 = length(q - vec2(dist, 0.0)) - r1, a2 = length(q + vec2(dist, 0.0)) - r2;
      float win = 1.0 - smoothstep(0.9 * CC.y, 1.45 * CC.y, length(q));   // nothing reaches past the 3 x 3 search
      D = smin(D, smin(a1, a2, kk), 0.4 * R0);
      float ds = smin(a1, a2, max(kk, 0.6 * R));         // softer: no crease in the sheet between split halves
      S += R * (0.42 + 0.12 * drv) * exp(-max(ds, 0.0) / (0.6 * R)) * win;
      float wt = exp(-max(smin(a1, a2, kk), 0.0) / (0.25 * R)) * win + 1e-5;
      ws += wt; hs += wt * (cm.x * 0.03 + cm.y * 0.05 + 0.12 * st);
    }
  }
  gD = D;
  gS = S + CC.y * 0.06 * sin(TAU * w.x / (2.0 * CC.x)) * sin(TAU * w.y / (2.0 * CC.y) + 1.0);   // a gentle wave in the sheet
  gHue = hs / ws;
}

void main() {
  vec2 res = RENDERSIZE;
  float px = 1.0 / res.y;
  vec2 p = (gl_FragCoord.xy - 0.5 * res) / res.y;      // in frame heights, centre origin, y up
  float ph = fract(TIME / loopSeconds);                 // every movement makes whole cycles per loop: seamless
  vec3 col = ground(p);

  // Five full lanes (more would be a stripe pattern under ITU-R BT.1702); cells 1.8 times as wide as a lane, so
  // the shapes, nearly filling their lanes, sit about two widths apart along it, as in the reference.
  vec2 CC = vec2(0.36, 0.2);
  vec2 w = vec2(p.x + 8.0 * CC.x * ph, p.y + 0.5);       // the sheet moves one way, eight cells per loop
  float zs = 0.75 + 0.25 * drive;                        // how tall the shapes stand
  sheetF(w, CC, ph, drive);
  float D = gD, S = gS, hue = gHue;
  sheetF(w + vec2(px, 0.0), CC, ph, drive);
  float Sx = gS;
  sheetF(w + vec2(0.0, px), CC, ph, drive);
  float Sy = gS;
  vec3 L = normalize(vec3(-0.45, 0.6, 0.66));
  // The sheet: colour from the slope along the flow (leading and trailing crescents), soft light, no gloss; only a
  // little of each shape's own colour, so the sheet reads as one surface.
  vec3 ns = normalize(vec3(-(Sx - S) / px, -(Sy - S) / px, 1.0));
  col = ramp(0.2 * hue + ph + 0.3 * ns.x + 0.2 * (1.0 - ns.z));    // gentle: five lanes pack the slopes close
  col *= 0.55 + 0.45 * clamp((dot(ns, L) + 0.4) / 1.4, 0.0, 1.0);
  if (D < 2.0 * px) {
    // The shapes: the true height of the melted 3D shape, by bisection, and its normal from the field's gradient,
    // so necks are smooth and big lobes round (no ridges, no flat tops).
    float lo = 0.0, hi = 0.6 * CC.y;
    for (int it = 0; it < 14; it++) {
      float z = 0.5 * (lo + hi);
      if (msField(vec3(w, z), CC, ph) < 0.0) lo = z; else hi = z;
    }
    vec3 P = vec3(w, 0.5 * (lo + hi));
    float ee = CC.y * 0.006;
    vec3 nd = normalize(vec3(msField(P + vec3(ee, 0.0, 0.0), CC, ph) - msField(P - vec3(ee, 0.0, 0.0), CC, ph),
                             msField(P + vec3(0.0, ee, 0.0), CC, ph) - msField(P - vec3(0.0, ee, 0.0), CC, ph),
                             (msField(P + vec3(0.0, 0.0, ee), CC, ph) - msField(P - vec3(0.0, 0.0, ee), CC, ph)) / zs
                             + 1e-6));
    float fr = 1.0 - nd.z;
    // One colour per shape with a soft turn at the edge, shaded by light rather than banded: with five lanes, bands
    // inside each shape would add light-dark pairs down the frame (ITU-R BT.1702).
    vec3 cd = ramp(hue + ph + 0.15 + 0.35 * fr * fr + 0.1 * nd.x);
    cd = cd * (0.55 + 0.45 * clamp((dot(nd, L) + 0.4) / 1.4, 0.0, 1.0))
       + mix(vec3(1.0), cd, 0.5) * pow(clamp(dot(nd, normalize(L + vec3(0.0, 0.0, 1.0))), 0.0, 1.0), 60.0) * 0.12;
    col = mix(col, cd, clamp(-D / px + 0.5, 0.0, 1.0));  // the rim anti-aliased by coverage
  }
  gl_FragColor = vec4(dither(col), 1.0);
}
