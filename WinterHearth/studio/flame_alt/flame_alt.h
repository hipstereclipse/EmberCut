#pragma once

// Original looping hearth fire. Add the 400 x 300 RGB output to hall.png at
// (10, 410), in the original color space, then clamp at display white.
// Call generateAlt(frameNumber / 24.f, rgb) for frames 0 through 1151.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
namespace winterflame {
using std::max;
using std::min;
inline float lerpf(float a, float b, float f) { return a + (b - a) * f; }
inline float clamp01(float a) { return min(1.f, max(0.f, a)); }
inline float smooth(float a) { return (3 - 2 * a) * a * a; }
inline float step(float a, float b, float x) { return smooth(clamp01((x - a) / (b - a))); }

inline float line(float x, float a, float b, float va, float vb) {
    return lerpf(va, vb, clamp01((x - a) / (b - a)));
}
// The advected noise table repeats at integer multiples of 256 cells.
// Every time-dependent term advances an integral number of wraps in 48 seconds.
struct Field {
    static inline unsigned mix(unsigned x) {
        x ^= x >> 16;
        x *= 0x7feb352dU;
        x ^= x >> 15;
        x *= 0x846ca68bU;
        x ^= x >> 16;
        return x;
    }
    float v[256][256];
    Field() {
        for (int y = 0; y < 256; ++y)
            for (int x = 0; x < 256; ++x)
                v[y][x] = int32_t(mix(256 * y + x + 12257)) * 4.656612873e-10f;
    }
    inline float n(float x, float y) const {
        int X = int(floorf(x)), Y = int(floorf(y));
        float u = smooth(x - X), w = smooth(y - Y);
        return lerpf(lerpf(v[Y & 255][X & 255], v[Y & 255][(X + 1) & 255], u),
                     lerpf(v[(Y + 1) & 255][X & 255], v[(Y + 1) & 255][(X + 1) & 255], u), w);
    }
};
// Back layers of flame disappear behind the uppermost logs.
inline float logTop(float x) {
    return 273.f + line(x, 93, 109, 0, -36) + line(x, 109, 195, 0, -16) + line(x, 195, 240, 0, -15) +
           line(x, 240, 253, 0, 26) + line(x, 253, 322, 0, 10) + line(x, 322, 336, 0, 29);
}
struct Plume {
    float x, y, width, height, weight, tilt;
};
struct Row {
    float x, y, w, h, weight, tilt, seed;

    Row(Plume p, int i)
        : x(p.x), y(p.y), w(p.width), h(p.height), weight(p.weight), tilt(p.tilt), seed(30.58f * i + 21.3f) {}
};
constexpr int W = 400, H = 300;
inline void draw(float *fire, const Field &f, Row p, int i, float t) {
    float size = 0.18f + .82f * min(p.h * .01f, 1.f), off = p.seed;
    int x0 = max(0, int(p.x - p.w * 2.4 - 54 * size + min(0.f, p.tilt * p.h))),
        x1 = min(W, int(p.x + p.w * 2.4 + 54 * size + max(0.f, p.tilt * p.h))),
        y0 = max(0, int(p.y - p.h * 1.57f)), y1 = min(H, int(p.y) + 1);
    // Different propagation speeds for the eddies and the elongated strands.
    float t1 = t * 256, t2 = t1 * 2, t3 = t1 * 4, t4 = t1 * 8;
    for (int y = y0; y < y1; ++y) {
        float h = p.y - y, r = h / p.h;
        float adv = 1.f / (size * 46.f);
        float b = off + adv * h;
        float sizeN = size * (.4f + .6f * step(0, .68, r));
        float sweep = f.n(off, b * .79f - t1) * 18 * sizeN;
        float power = .93f + .27f * f.n(off + 97.86f, b * .77f - t1) +
                      .19f * f.n(off + 113.77f, 1.28f * b - t2) +
                      .17f * f.n(off + 31.24f, off * .9f + t1 + .4f * b);
        float drift = p.x + p.tilt * h + sweep + size * 11 * f.n(off + 76.6f, b * .47f - t1);
        float core = step(0, .22, r) * step(1.1, .35, r);
        float spread = p.w * (.55f + .39f * core) * (1 + .34f * f.n(off + 39.13f, t1 - b * .5f));
        float activity =
            .74f + .4f * f.n(off - 19.301f, b * .25f - t1) + .2f * f.n(off + 117.4f, b * .47f - t1);
        if (i >= 6)
            activity = step(.27, .9, activity);
        float opacity = p.weight * step(1.55, 1.08, r) * step(.025f, .22f, r) * activity * step(2, 39, y) *
                        step(298, 288, y);
        if (opacity < .0001f)
            continue;
        // Bound the remaining perturbations at each octave.
        float radius = sizeN * 40.5f + (power + .526f - r) * spread + 3;
        int l = max(x0, int(drift - radius)), end = min(x1, int(drift + radius) + 1);
        for (int x = l; x < end; x++) {
            float clip = (y > 201 && (i < 6 || i == 15 || i == 16)) ? step(-3, 1, logTop(x) - y) : 1;
            if (clip <= 0)
                continue;
            float a = (x - p.x) * adv;
            float u = a + off, v = b;
            float w = f.n(1.98f * u, 1.08f * v - t1);
            float q = f.n(1.35f * u + 5, v - t1 - .5f);
            float d0 = (x - drift) + sizeN * (22 * w);
            if (std::abs(d0) > sizeN * 18.5f + (power + .26f * q + .267f - r) * spread + 3)
                continue;
            float k = 2.5f * w, j = 1.72f * q;
            float s = f.n(3.7f * u + k, 2 * v - t2 + j);
            float g = f.n(3.3f * u + k + 7, 2 * v - t2 + j + 6);
            float d1 = d0 + sizeN * (10.5f * s);
            if (std::abs(d1) > sizeN * 8.f + (power + .26f * q + .148f * g + .118f - r) * spread + 3)
                continue;
            float z = f.n(7 * u + k * 2 + s, 4 * v - t3 + j * 2 + g);
            float e = f.n(14 * u + k * 4 + s * 2 + z * .9f, 8 * v - t4 + j * 4 + 2 * g);
            float turbulence = 5.65f * z + 2.35f * e;
            float d = d1 + sizeN * turbulence;
            float height = power + .26f * q + .148f * g + .076f * z + .042f * e;
            float D = (height - r) * spread - std::abs(d);
            // The luminous reaction zone edges around a translucent core.
            float body = step(-3 * size, 2.f, D);
            float rim = step(-2, 1.2f, D) * step(5.f * size + .7f, .0f, D);
            float soot = step(.5f, spread * .78f, D) * step(.79, .11, r);
            float bright = .69f + .34f * q + .21f * g + .13f * z + .045f * e;
            float combustion =
                (body * (1 - soot * .91f) * bright + .43f * rim) * opacity * clip * step(1.52, .53, r);
            fire[y * W + x] += combustion;
        }
    }
}
inline void box(const float *src, float *dst, int rad) {
    float temp[W * H];
    float s = 1.f / (rad * 2 + 1);
    for (int y = 0; y < H; y++) {
        float v = 0;
        for (int x = -rad; x < W; ++x) {
            v += (x + rad < W ? src[y * W + x + rad] : 0) - (x > rad ? src[y * W + x - rad - 1] : 0);
            if (x >= 0)
                temp[y * W + x] = v * s;
        }
    }
    float v[W] = {};
    for (int y = -rad; y < H; y++)
        for (int x = 0; x < W; x++) {
            v[x] += (y + rad < H ? temp[(y + rad) * W + x] : 0) - (y > rad ? temp[(y - rad - 1) * W + x] : 0);
            if (y >= 0)
                dst[y * W + x] = v[x] * s;
        }
}
inline void render(float time, float *rgb) {
    static const Field data;
    constexpr Plume plumes[]{
        {123, 246, 16, 91, .60, .18},    {163, 233, 27, 128, .84, .125}, {211, 229, 29, 156, .93, -.015},
        {247, 235, 17, 119, .78, -.145}, {279, 241, 32, 100, .65, -.29}, {311, 250, 15, 63, .63, -.26},
        {184, 250, 21, 98, .98, -.15},   {224, 248, 13, 82, .91, .04},   {262, 269, 13, 55, .69, -.1},
        {282, 269, 12, 36, .79, .11},    {166, 287, 13, 33, .85, .15},   {202, 277, 11, 72, .91, .055},
        {77, 278, 9, 44, .57, .24},      {129, 258, 12, 32, .64, .06},   {312, 281, 7, 25, .69, -.1},
        {214, 223, 16, 163, .82, .13},   {143, 237, 12, 155, .56, .27},  {177, 262, 11, 49, .73, .08},
        {231, 265, 13, 99, .81, -.11},   {308, 253, 8, 43, .59, .21},    {96, 273, 9, 39, .72, -.14},
        {262, 246, 12, 68, .79, -.28},   {149, 246, 10, 53, .71, -.14},  {245, 258, 14, 54, .56, .21},
        {232, 255, 11, 44, .82, .31},    {193, 234, 10, 132, .58, -.24}, {288, 253, 8, 48, .62, -.2},
        {268, 251, 12, 100, .53, .21}};
    std::vector<float> fire(W * H, 0.f), bloom(W * H), glow(W * H);
    float t = fmodf(time, 48.f) * (1.f / 48);
    // Average three times across the exposure for softer moving tips.
    for (int j = -1; j <= 1; ++j)
        for (unsigned i = 0; i < sizeof(plumes) / sizeof(*plumes); i++)
            draw(fire.data(), data, Row(plumes[i], i), i, t + j * (.0075f / 48));
    for (float &e : fire)
        e *= .3333333f;
    box(fire.data(), bloom.data(), 2);
    box(bloom.data(), glow.data(), 9);
    box(glow.data(), glow.data(), 8);
    for (int i = 0; i < W * H; i++) {
        int y = i / W, x = i % W;
        if (x < 18 || x > 380 || y < 3 || y > 296) {
            rgb[i * 3] = rgb[i * 3 + 1] = rgb[i * 3 + 2] = 0;
            continue;
        }
        // Fine common eddies in the air above the logs.
        float a = x * .036f, b = (300 - y) * .025f - t * 512;
        float w = data.n(a, b), z = data.n(a + 13, b + 17);
        float dx = 4.1f * w + 1.91f * data.n(a * 3.f + 1.6f * w, b * 2 + z) + .71f * data.n(a * 7, b * 4 + w);
        float dy = 1.24f * z + 1.21f * data.n(a * 4 + z, b * 2.f + w);
        int ux = int(floorf(dx)), uy = int(floorf(dy)), j = i + uy * W + ux;
        dx -= ux;
        dy -= uy;
        float energy = lerpf(lerpf(fire[j], fire[j + 1], dx), lerpf(fire[j + W], fire[j + W + 1], dx), dy);
        float fade = step(296, 287, y) * step(3, 15, y) * step(18, 34, x) * step(380, 364, x);
        float v = fade * max(0.f, energy + .08f * bloom[i] + .025f * glow[i]);
        float g = fade * max(0.f, .92f * glow[i] + .25f * bloom[i]);
        rgb[i * 3] = min(269.f, 420 * v + 129 * g);
        rgb[i * 3 + 1] = min(255.f, 203 * v * step(-.46, .54, v) + 29 * g);
        rgb[i * 3 + 2] = min(215.f, 82 * v * step(.3f, 1.9f, v) + .5f * g);
    }
}
} // namespace winterflame
inline void generateAlt(float seconds, float *rgb) { winterflame::render(seconds, rgb); }
