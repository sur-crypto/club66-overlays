/*{
  "DESCRIPTION": "Three double spirals of pills rising steadily through the frame, turning in 3D: pills on the far side of each spiral pass behind those on the near side, and each pill lies along its strand. One-way flow upward; at most six pills across.",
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

void main() {
  vec2 res = RENDERSIZE;
  float px = 1.0 / res.y;
  vec2 p = (gl_FragCoord.xy - 0.5 * res) / res.y;      // in frame heights, centre origin, y up
  float ph = fract(TIME / loopSeconds);                 // every movement makes whole cycles per loop: seamless
  vec3 col = ground(p);

  float dy = 0.11, R = 0.2, r = 0.036;                   // step between pills up a strand, spiral radius, pill radius
  float turnsPer = 12.0;                                 // pills per full turn of a strand
  float rise = ph * dy * 24.0;                           // the spirals rise 24 pills per loop: seamless
  // three spirals across the frame, each turning its own way; pills at the back are drawn first
  for (int pass = 0; pass < 2; pass++) {
    for (int hx = 0; hx < 3; hx++) {
      float cx = (float(hx) - 1.0) * 0.62;
      if (abs(p.x - cx) > R + 0.12) continue;             // far from this spiral: nothing of it here
      float dir = hx == 1 ? -1.0 : 1.0;
      float n0 = floor((p.y + rise) / dy);
      for (int dn = -1; dn <= 1; dn++) {                  // a pill reaches at most one step up or down its strand
        float n = n0 + float(dn);
        for (int strand = 0; strand < 2; strand++) {
          float phi = dir * TAU * n / turnsPer + float(strand) * 3.14159265 + float(hx) * 1.3;
          float zf = sin(phi);                            // depth: positive is nearer the viewer
          if ((pass == 0) == (zf > 0.0)) continue;        // back pass, then front pass
          float y = n * dy - rise;
          vec3 c3 = vec3(cx + R * cos(phi), y, R * zf);
          vec3 tg = normalize(vec3(-sin(phi) * dir * TAU * R / turnsPer, dy, cos(phi) * dir * TAU * R / turnsPer));
          float hl = 0.026 * (1.0 + 0.4 * drive);           // short: a gap between pills along the strand
          float hue = float(strand) * 0.5 + float(hx) * 0.17 + mod(n, 24.0) / 24.0;
          vec4 s = capsule3(p - vec2(c3.x, c3.y), vec3(-tg * hl), vec3(tg * hl), r * (1.0 + 0.25 * zf),
                            normalize(vec3(cos(phi), 0.0, sin(phi))), hue, px);
          col = mix(col, mix(s.rgb, ground(p), 0.35 * max(-zf, 0.0)), s.a);   // the back of a spiral a little darker
        }
      }
    }
  }
  gl_FragColor = vec4(dither(col), 1.0);
}
