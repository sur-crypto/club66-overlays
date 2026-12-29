/*{
  "DESCRIPTION": "Large pills on a gently rolling surface, streaming towards the viewer; each tumbles and stretches between a sphere and a pill as it comes. One-way flow, out of the screen.",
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

  const int NZ = 17;                                     // 14 rows of the surface's period, and 3 more below the frame
  float dz = 0.36, depth = 14.0 * dz;
  float shift = ph * depth;                              // one period per loop: seamless
  float o = mod(-shift, dz);
  float ct = cos(0.5), sn = sin(0.5), F = 3.4, SX = 0.55;
  float amp = 0.12 + 0.14 * drive;
  for (int m = NZ - 1; m >= 0; m--) {                    // far rows first: nearer ones cover them
    float gz = o + float(m) * dz - 1.6 - 3.0 * dz;       // from well below the frame (nothing vanishes on screen)
    float wz = gz + shift;                               // the row's place on the surface, which moves with it
    float row = mod(floor(wz / dz + 0.5), 14.0);         // which row of the pattern: its period is 14 rows (depth), not the 17 drawn
    float k0 = F / (F + gz * ct);
    float c0 = floor(p.x / (0.36 * k0) / SX + 0.5);
    float grow = easeIO((depth - 1.6 - gz) / 0.6);       // rise out of the distance
    float fog = smoothstep(1.2, depth - 1.6, gz) * 0.55;
    for (int c = -1; c <= 1; c++) {
      float ci = clamp(c0 + float(c), -8.0, 8.0);        // wide enough for the far field's whole width
      float gx = ci * SX;
      float gy = amp * sin(1.4 * gx + TAU * 2.0 * wz / depth) * cos(TAU * wz / depth);
      float h = hash(vec2(ci, row));
      float yaw = TAU * (2.0 * ph + h), pitch = 0.5 * sin(TAU * 3.0 * ph + h * 6.0);
      float st = easeIO(0.5 + 0.5 * sin(TAU * 2.0 * ph + h * TAU));
      float r = 0.09 * grow, hl = (0.02 + 0.08 * st) * grow;   // short enough not to run into the next row
      vec3 ax = rotY(rotZ(vec3(1.0, 0.0, 0.0), pitch), yaw);       // tips up and down as it turns (a real tumble)
      vec3 C = vec3(gx, gy + 0.09, gz);
      // the surface's tilt and perspective, for the centre and both ends of the pill
      float yc = C.y * ct + C.z * sn, zc = -C.y * sn + C.z * ct, kc = F / (F + zc);
      vec3 A = C - ax * hl, B = C + ax * hl;
      float ya = A.y * ct + A.z * sn, za = -A.y * sn + A.z * ct, ka = F / (F + za);
      float yb = B.y * ct + B.z * sn, zb = -B.y * sn + B.z * ct, kb = F / (F + zb);
      vec3 a3 = vec3(A.x * 0.36 * ka, -0.1 + ya * 0.36 * ka, -(za - zc) * 0.36 * kc);
      vec3 b3 = vec3(B.x * 0.36 * kb, -0.1 + yb * 0.36 * kb, -(zb - zc) * 0.36 * kc);
      vec3 v = rotY(rotZ(vec3(0.0, 1.0, 0.0), pitch), yaw);
      vec4 s = capsule3(p, a3, b3, max(r * 0.36 * kc, 1e-4), v, gy / max(amp, 0.05) * 0.15 + wz / depth + h * 0.3, px);
      col = mix(col, mix(s.rgb, ground(p), fog), s.a);
    }
  }
  gl_FragColor = vec4(dither(col), 1.0);
}
