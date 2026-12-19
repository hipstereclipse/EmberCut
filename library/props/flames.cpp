// Offline generator. Build with c++ -O3 -std=c++17 flames.cpp -o flames
// flames fire   > fire.rgba      (480 x 320; also birch, oak, embers, pine)
// flames candle > candle.rgba    (160 x 200)
// Both streams are 144 frames, 24 fps, straight alpha, no repeated end frame.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
namespace winterflame {
using std::max;
using std::min;
inline float lerpf(float a, float b, float f) { return a + (b - a) * f; }
inline float clamp01(float a) { return min(1.f, max(0.f, a)); }
inline float smooth(float a) { return (3 - 2 * a) * a * a; }
inline float step(float a, float b, float x) { return smooth(clamp01((x - a) / (b - a))); }

constexpr float tau = 6.283185307179586f;

// Store emitted light as a translucent layer so a normal overlay on black
// reconstructs the original radiance without dark edges on another background.
void pixel(uint8_t *rgba, float r, float g, float b) {
    float a = min(255.f, max(r, max(g, b)));
    if (a < .5f) {
        memset(rgba, 0, 4);
        return;
    }
    auto channel = [a](float x) { return uint8_t(clamp01(x / a) * 255 + .5f); };
    rgba[0] = channel(r);
    rgba[1] = channel(g);
    rgba[2] = channel(b);
    rgba[3] = uint8_t(a + .5f);
}

// The noise field repeats every 32 cells along the direction of travel.
// Each octave travels a whole number of periods every six seconds.
struct Field {
    static inline unsigned mix(unsigned x) {
        x ^= x >> 16;
        x *= 0x7feb352dU;
        x ^= x >> 15;
        x *= 0x846ca68bU;
        x ^= x >> 16;
        return x;
    }
    float v[32][256];
    Field() {
        for (int y = 0; y < 32; ++y)
            for (int x = 0; x < 256; ++x)
                v[y][x] = int32_t(mix(256 * y + x + 12257)) * 4.656612873e-10f;
    }
    inline float n(float x, float y) const {
        int X = int(floorf(x)), Y = int(floorf(y));
        float u = smooth(x - X), w = smooth(y - Y);
        return lerpf(lerpf(v[Y & 31][X & 255], v[Y & 31][(X + 1) & 255], u),
                     lerpf(v[(Y + 1) & 31][X & 255], v[(Y + 1) & 31][(X + 1) & 255], u), w);
    }
};
struct Plume {
    float x, y, width, height, weight, tilt;
};
struct Row {
    float x, y, w, h, weight, tilt, seed;

    Row(Plume p, int i)
        : x(p.x), y(p.y), w(p.width), h(p.height), weight(p.weight), tilt(p.tilt), seed(30.58f * i + 21.3f) {}
};
constexpr int W = 480, H = 320;
inline void draw(float *fire, const Field &f, Row p, int i, float t) {
    float size = 0.18f + .82f * min(p.h * .01f, 1.f), off = p.seed;
    int x0 = max(0, int(p.x - p.w * 2.4 - 54 * size + min(0.f, p.tilt * p.h))),
        x1 = min(W, int(p.x + p.w * 2.4 + 54 * size + max(0.f, p.tilt * p.h))),
        y0 = max(0, int(p.y - p.h * 1.57f)), y1 = min(H, int(p.y) + 1);
    // Different propagation speeds for the eddies and the elongated strands.
    float t1 = t * 32, t2 = t1 * 2, t3 = t1 * 4, t4 = t1 * 8;
    for (int y = y0; y < y1; ++y) {
        float h = p.y - y, r = h / p.h;
        float adv = 1.f / (size * 46.f);
        float b = off + adv * h;
        float sizeN = size * (.4f + .6f * step(0, .68, r));
        // A shared draft advects the thinner tips at the back of the fire.
        float wind = f.n(3.25f + p.x * .004f, h * .011f - t1);
        float sweep = (f.n(off, b * .79f - t1) * 16 + wind * 17 * r) * sizeN;
        float power = .93f + .27f * f.n(off + 97.86f, b * .77f - t1) +
                      .19f * f.n(off + 113.77f, 1.28f * b - t2) +
                      .17f * f.n(off + 31.24f, off * .9f + t1 + .4f * b);
        float drift = p.x + p.tilt * h + sweep + size * 11 * f.n(off + 76.6f, b * .47f - t1);
        float core = step(0, .22, r) * step(1.1, .35, r);
        float spread = p.w * (.53f + .45f * core) * (1 + .34f * f.n(off + 39.13f, t1 - b * .5f));
        float activity =
            .74f + .4f * f.n(off - 19.301f, b * .25f - t1) + .2f * f.n(off + 117.4f, b * .47f - t1);
        if (i >= 8)
            activity = step(.27, .9, activity);
        float opacity = p.weight * step(1.55, 1.08, r) * step(.006f, .17f, r) * activity * step(2, 39, y) *
                        step(319, 307, y);
        if (opacity < .0001f)
            continue;
        // Bound the remaining perturbations at each octave.
        float radius = sizeN * 40.5f + (power + .526f - r) * spread + 3;
        int l = max(x0, int(drift - radius)), end = min(x1, int(drift + radius) + 1);
        for (int x = l; x < end; x++) {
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
                (body * (1 - soot * .91f) * bright + .43f * rim) * opacity * step(1.52, .53, r);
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

float sq(float x) { return x * x; }

enum class Fuel { hearth, birch, oak, embers, pine };
void sparks(float *energy, float t, Fuel fuel) {
    // Each coal has a different rise speed, lateral drift and burn time.
    // Sample along the velocity vector for a brief moving trail.
    unsigned count = fuel == Fuel::pine ? 138 : fuel == Fuel::embers ? 19 : fuel == Fuel::oak ? 64 : 51;
    unsigned seed = 167 * unsigned(fuel);
    for (unsigned i = seed; i < seed + count; ++i) {
        auto rand = [i](unsigned k) { return (Field::mix(1731 + i * 21 + k) >> 8) * (1.f / 16777216.f); };
        float life = .84f + rand(1) * 1.12f;
        float phase = t + rand(0);
        float age = (phase - floorf(phase)) * 6 / life;
        if (age >= 1)
            continue;
        float rise = 95 + 162 * rand(4);
        float radius = .49f + .53f * rand(5);
        float x0 = 90 + 301 * rand(2), y0 = 275 + 29 * rand(3);
        float angle = tau * rand(6), freq = 4 + 7 * rand(7);
        float drift = 74 * rand(8) - 37;
        float power = (.63f + .97f * rand(9)) * step(0, .11f, age) * step(1.f, .52f, age);
        power *= .75f + .25f * sinf(17 * age + angle);
        for (int j = -3; j <= 3; ++j) {
            float u = age + j * .0035f / life;
            float ax =
                x0 + u * drift + (7 + 9 * rand(10)) * sinf(angle + u * freq) + 4 * sinf(angle + u * 19);
            float ay = y0 - rise * u * (1.19f - .19f * u);
            for (int y = max(0, int(ay) - 6); y < min(H, int(ay) + 7); ++y)
                for (int x = max(0, int(ax) - 6); x < min(W, int(ax) + 7); ++x) {
                    float d = sq(x - ax) + sq(y - ay);
                    energy[y * W + x] += power / 7 * (expf(-d / sq(radius)) + .055f * expf(-d / 11));
                }
        }
    }
}

// Each fuel has its own draft and placement. Slender birch flames fan
// apart, a dense oak fire pulls inward, pine sends up long sparks, and
// embers only sustain short, intermittent tongues.
Row shape(Plume p, int i, Fuel fuel) {
    Row row(p, i + int(fuel) * 41);
    switch (fuel) {
    case Fuel::birch:
        row.w *= .80f;
        row.h *= i % 3 == 0 ? .96f : .74f;
        row.x += row.x < 240 ? -24 : 21;
        row.tilt += .112f;
        row.weight *= .91f;
        break;
    case Fuel::oak:
        row.w *= 1.05f;
        row.weight *= .83f;
        row.x = 240 + (row.x - 240) * .88f;
        row.h *= i % 5 == 0 ? .74f : 1.04f;
        row.tilt += (240 - row.x) * .00072f;
        break;
    case Fuel::pine:
        row.w *= .78f;
        row.h *= i % 3 == 0 ? 1.37f : 1.06f;
        row.tilt -= .09f;
        row.x = 480 - row.x;
        row.weight *= 1.08f;
        break;
    case Fuel::embers:
        row.w *= .64f;
        row.y += min(12.f, 318.f - row.y);
        row.h *= i % 4 == 0 ? .50f : .24f;
        row.weight *= i % 3 == 0 ? .65f : .42f;
        break;
    default:
        break;
    }
    return row;
}

void hearth(float t, uint8_t *rgba, Fuel fuel) {
    t -= floorf(t);
    static const Field data;
    if (fuel != Fuel::hearth) {
        float phase = t * tau;
        t += .023f * sinf(phase * 2 + int(fuel)) + .007f * cosf(phase * 5);
    }
    constexpr Plume plumes[]{
        {100, 299, 18, 91, .74, .18},   {140, 293, 26, 134, .84, .16},  {197, 289, 33, 191, .93, .07},
        {243, 283, 27, 171, .84, -.10}, {290, 294, 34, 158, .76, -.16}, {355, 300, 23, 116, .74, -.20},
        {166, 304, 24, 135, .88, -.09}, {323, 306, 19, 91, .81, .15},   {402, 303, 15, 59, .87, .13},
        {376, 312, 13, 58, .87, .09},   {177, 317, 15, 64, .85, .15},   {194, 308, 13, 102, .91, .05},
        {64, 311, 12, 65, .71, .24},    {129, 313, 15, 45, .84, .06},   {326, 313, 16, 65, .93, -.10},
        {260, 271, 19, 196, .85, .09},  {181, 279, 19, 171, .68, .27},  {216, 315, 13, 77, .73, .08},
        {284, 309, 21, 109, .93, -.11}, {381, 285, 9, 72, .61, .21},    {87, 303, 9, 63, .72, -.14},
        {312, 280, 14, 113, .79, -.09}, {123, 294, 10, 71, .71, -.14},  {244, 318, 17, 68, .92, .21},
        {228, 302, 14, 84, .85, .37},   {227, 278, 17, 167, .68, -.23}, {339, 294, 10, 89, .72, -.30},
        {281, 281, 17, 125, .63, .21},  {155, 307, 12, 56, .76, .12},   {411, 314, 9, 46, .72, -.17},
        {133, 316, 15, 101, .66, .20},  {87, 301, 13, 72, .57, .39},    {351, 284, 19, 132, .59, -.23},
        {165, 312, 26, 80, .96, .11},   {218, 315, 17, 85, .97, .14},   {262, 307, 26, 89, .96, -.18},
        {301, 319, 27, 77, .82, .16},   {306, 287, 25, 118, .56, -.11}, {369, 319, 12, 56, .74, -.35},
        {254, 286, 21, 186, .71, .25}};
    std::vector<float> fire(W * H, 0.f), bloom(W * H), glow(W * H);
    // Average three times across the exposure for softer moving tips.
    for (int j = -1; j <= 1; ++j)
        for (unsigned i = 0; i < sizeof(plumes) / sizeof(*plumes); i++)
            draw(fire.data(), data, shape(plumes[i], i, fuel), i, t + j * (.0098f / 6));
    for (float &e : fire)
        e *= .3333333f;
    std::vector<float> embers(W * H);
    sparks(embers.data(), t, fuel);
    box(fire.data(), bloom.data(), 2);
    box(bloom.data(), glow.data(), 9);
    box(glow.data(), glow.data(), 8);
    for (int i = 0; i < W * H; i++) {
        int y = i / W, x = i % W;
        if (x < 8 || x > W - 9 || y < 3 || y > H - 4) {
            memset(rgba + 4 * i, 0, 4);
            continue;
        }
        // Fine common eddies in the air above the logs.
        float a = x * .036f, b = (H - y) * .025f - t * 64;
        float w = data.n(a, b), z = data.n(a + 13, b + 17);
        float dx = 4.1f * w + 1.91f * data.n(a * 3.f + 1.6f * w, b * 2 + z) + .71f * data.n(a * 7, b * 4 + w);
        float dy = 1.24f * z + 1.21f * data.n(a * 4 + z, b * 2.f + w);
        int ux = int(floorf(dx)), uy = int(floorf(dy)), j = i + uy * W + ux;
        dx -= ux;
        dy -= uy;
        float energy = lerpf(lerpf(fire[j], fire[j + 1], dx), lerpf(fire[j + W], fire[j + W + 1], dx), dy);

        float fade = step(H - 4, H - 24, y) * step(3, 33, y) * step(8, 52, x) * step(W - 9, W - 53, x);
        float v = max(0.f, energy + 1.5f * embers[i] + .08f * bloom[i] + .025f * glow[i]);
        float g = max(0.f, .92f * glow[i] + .25f * bloom[i]);
        float r = min(255.f, 420 * v + 123 * g);
        float green = min(255.f, 206 * v * step(-.42, .54, v) + 32 * g);
        float blue = min(238.f, 94 * v * step(.25f, 1.85f, v) + 2.7f * g);
        if (fuel == Fuel::birch) {
            green = min(255.f, green * 1.17f);
            blue = min(244.f, blue * 1.31f);
        }
        if (fuel == Fuel::embers) {
            green *= .86f;
            blue *= .55f;
        }
        if (fuel == Fuel::pine) {
            green *= .94f;
            blue *= .82f;
        }
        pixel(rgba + 4 * i, fade * r, fade * green, fade * blue);
    }
}

constexpr int cw = 160, ch = 200;
void candle(float t, uint8_t *rgba) {
    float a = (t - floorf(t) + 7.f / 144) * tau;
    float sway =
        5.8f * sinf(a * 3) + 3.2f * sinf(a * 7 + .3f) + 2.3f * sinf(a * 11) + 1.3f * sinf(a * 17 + .95f);
    float length =
        99 + 5 * sinf(5 * a + .3f) + 3 * sinf(a * 13) + 2 * sinf(a * 18 + 1.75f) + 1.3f * sinf(23 * a);
    float intensity = (.94f + .06f * sinf(a * 7) + .044f * cosf(13 * a) + .018f * sinf(29 * a));
    for (int y = 0; y < ch; ++y) {
        float u = (148 - y) / length, h = clamp01(u);
        float center = 80 + sq(h) * (sway + 1.3f * sinf(11 * a - 7 * h)) + h * 1.9f * sinf(8 * a - 6 * h);
        float radius = 20.5f * sqrtf(clamp01(1 - sq(clamp01(1 - h / .23f)))) * powf(1 - h, .83f);
        radius *= 1 + .023f * sinf(7 * a + 8 * h) - .022f * sinf(19 * a - 12 * h);
        for (int x = 0; x < cw; ++x) {
            float dx = std::abs(x - center);
            float d = min(radius - dx - max(0.f, u - 1) * length * .48f, (1 - u) * length * .42f);
            d = lerpf(17 - sqrtf(sq(dx) + sq(u * length - 17)), d, step(.07f, .22f, h));
            float flame = step(-2.4f, 1.2f, d);
            // The fuel-rich zone near the wick is dim. A narrow blue shell
            // becomes visible where it meets the air.
            float blue = step(.21f, .07f, h - .028f * (1 - clamp01(dx / 16)));
            float inner = step(0, 6, d) * step(.32f, .07f, h) * step(16, 2, dx + 15 * h);
            float body = flame * (1 - .90f * inner) * (.27f + .73f * step(-.025f, .125f, h));
            float hot = step(-1, 10, d) * step(.98f, .63f, h) * step(.065f, .31f, h);
            float halo = expf(-sq((x - 80 - sway * .24f) / 46) - sq((y - 110) / 55.f));
            float aura = expf(-sq((x - center) / 23) - sq((y - 112) / 40.f));
            float edge =
                step(0, 23, x) * step(cw - 1, cw - 24, x) * step(0, 31, y) * step(ch - 1, ch - 26, y);
            float glow = (42 * halo + 82 * aura + 47 * expf(-sq(max(0.f, -d) / 6)) * step(-.02f, .27f, h)) *
                         intensity * edge * (1 - .63f * blue * flame);
            float r = body * (258 - 218 * blue) + glow;
            float g = body * (161 + 73 * hot - 86 * blue) + glow * .49f;
            float b = body * (33 + 180 * hot + 106 * blue) + glow * .115f;
            pixel(rgba + 4 * (y * cw + x), r, g, b);
        }
    }
}
} // namespace winterflame

int main(int argc, char **argv) {
    using namespace winterflame;
    const char *modes[] = {"fire", "birch", "oak", "embers", "pine", "candle"};
    int mode = 0;
    while (mode < 6 && (argc != 2 || strcmp(argv[1], modes[mode])))
        ++mode;
    if (mode == 6) {
        fprintf(stderr, "Usage: flames fire|birch|oak|embers|pine|candle > output.rgba\n");
        return 2;
    }
    bool fire = mode < 5;
    std::vector<uint8_t> frame(4 * (fire ? W * H : cw * ch));
    for (int i = 0; i < 144; i++) {
        if (fire)
            hearth(i / 144.f, frame.data(), Fuel(mode));
        else
            candle(i / 144.f, frame.data());
        if (fwrite(frame.data(), 1, frame.size(), stdout) != frame.size())
            return 1;
    }
    return fflush(stdout) != 0;
}
