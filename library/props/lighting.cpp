// Offline relighting and occlusion pass for render-props.sh.
// The paintings are in display RGB. We sample and filter them premultiplied,
// then convert back to straight alpha once, at the very end.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
using std::max;
using std::min;
using std::vector;
constexpr int frames = 144;

float clamp01(float a) { return std::clamp(a, 0.f, 1.f); }
float sq(float a) { return a * a; }
float fade(float a, float b, float x) {
    float t = clamp01((x - a) / (b - a));
    return sq(t) * (3 - 2 * t);
}
float bell(float x, float y) { return expf(-sq(x) - sq(y)); }

struct RGBA {
    uint8_t r, g, b, a;
};
struct Light {
    float r = 0, g = 0, b = 0;
    Light operator+(Light c) const { return {r + c.r, g + c.g, b + c.b}; }
    Light operator*(float k) const { return {r * k, g * k, b * k}; }
};
Light premult(RGBA p) { return Light{float(p.r), float(p.g), float(p.b)} * (p.a / 255.f); }
RGBA straight(Light c, float a) {
    if (a < .5f / 255)
        return {};
    auto byte = [](float x) { return uint8_t(std::clamp(x, 0.f, 255.f) + .5f); };
    return {byte(c.r / a), byte(c.g / a), byte(c.b / a), byte(a * 255)};
}

// A pair of separable blur passes softens the cast shadow of the mantel.
vector<float> blur(vector<float> a, int w, int h, int radius) {
    vector<float> tmp(w * h);
    for (int pass = 0; pass < 2; ++pass) {
        for (int y = 0; y < h; ++y) {
            float v = 0;
            for (int x = -radius; x < w; ++x) {
                if (x + radius < w)
                    v += a[y * w + x + radius];
                if (x > radius)
                    v -= a[y * w + x - radius - 1];
                if (x >= 0)
                    tmp[y * w + x] = v / (2 * radius + 1);
            }
        }
        for (int x = 0; x < w; ++x) {
            float v = 0;
            for (int y = -radius; y < h; ++y) {
                if (y + radius < h)
                    v += tmp[(y + radius) * w + x];
                if (y > radius)
                    v -= tmp[(y - radius - 1) * w + x];
                if (y >= 0)
                    a[y * w + x] = v / (2 * radius + 1);
            }
        }
    }
    return a;
}

struct Shape {
    bool candle, gothic, taper, lodge;
    int w, h, fw, fh, fx, fy, scaleW, scaleH;
    Shape(const char *name) {
        taper = !strcmp(name, "candlestick");
        gothic = !strcmp(name, "gothic");
        lodge = !strcmp(name, "lodge");
        candle = taper || !strcmp(name, "beeswax");
        w = candle ? 512 : 960;
        h = candle ? 720 : 960;
        fw = candle ? 160 : 480;
        fh = candle ? 200 : 320;
        if (candle) {
            fx = taper ? 178 : 156;
            fy = taper ? 20 : 180;
            scaleW = taper ? 156 : 174;
            scaleH = taper ? 195 : 218;
        } else if (lodge) {
            fx = 217;
            fy = 339;
            scaleW = 526;
            scaleH = 375;
        } else {
            fx = gothic ? 296 : 244;
            fy = gothic ? 379 : 381;
            scaleW = gothic ? 366 : 456;
            scaleH = gothic ? 361 : 358;
        }
    }
    Light sample(const RGBA *raw, int x, int y) const {
        float u = (x - fx + .5f) * fw / scaleW - .5f, v = (y - fy + .5f) * fh / scaleH - .5f;
        if (u < 0 || v < 0 || u >= fw - 1 || v >= fh - 1)
            return {};
        int i = int(v) * fw + int(u);
        u -= int(u);
        v -= int(v);
        return (premult(raw[i]) * (1 - u) + premult(raw[i + 1]) * u) * (1 - v) +
               (premult(raw[i + fw]) * (1 - u) + premult(raw[i + fw + 1]) * u) * v;
    }
};

// Integrate the luminance of the actual moving source. Separate left and
// right lobes give highlights different timing on the opposing jambs.
using Meter = std::array<float, 3>;
std::array<Meter, frames> exposure(const Shape &s, const RGBA *raw) {
    std::array<Meter, frames> power{}, result{};
    Meter avg{};
    for (int t = 0; t < frames; t++) {
        for (int y = 0; y < s.fh; y++)
            for (int x = 0; x < s.fw; x++) {
                auto c = premult(raw[(t * s.fh + y) * s.fw + x]);
                float energy = c.r * .35f + c.g;
                float mid = 2.f * x / s.fw - 1;
                power[t][0] += energy * sq(1 - mid);
                power[t][1] += energy;
                power[t][2] += energy * sq(1 + mid);
            }
        for (int k = 0; k < 3; ++k)
            avg[k] += power[t][k] / frames;
    }
    for (int t = 0; t < frames; t++)
        for (int k = 0; k < 3; ++k) {
            float sum = 0;
            for (int j = -2; j <= 2; ++j)
                sum += power[(t + j + frames) % frames][k] * (3 - std::abs(j));
            float change = sum / (9 * max(1.f, avg[k])) - 1;
            result[t][k] = 1 + std::clamp(change * (s.candle ? 1.8f : 1.3f), -.32f, .32f);
        }
    return result;
}

struct Material {
    Light base, bounce; // premultiplied RGB plus reflected light at mean exposure
    float alpha = 0, spill = 0, visible = 1;
    RGBA shade(float illumination, Light flame) const {
        // Preserve small steady indirect highlights without quantization chatter.
        float glow = clamp01(spill * (1 + (illumination - 1) * fade(5, 28, spill)) / 255.f);
        float a = alpha + (1 - alpha) * glow;
        Light c = base + bounce * illumination + Light{255, 128, 40} * glow;
        // The cooler, optically thin edges curling onto the wood redden
        // faster than the bright heart of the flame.
        if (visible < 1) {
            float heat = fade(.4f, 1, visible);
            flame.r *= sqrtf(visible);
            flame.g *= visible * (.50f + .50f * heat);
            flame.b *= visible * (.19f + .81f * heat);
        }
        // Screen blend the colored emission over the warm stone. Straight
        // alpha source-over would turn light into a dark orange cutout.
        float coverage = max(flame.r, max(flame.g, flame.b)) / 255;
        c.r += flame.r * (1 - c.r / 255);
        c.g += flame.g * (1 - c.g / 255);
        c.b += flame.b * (1 - c.b / 255);
        return straight(c, a + (1 - a) * coverage);
    }
};

#include "firewood.h"

struct Coord {
    float x, y;
};
template <size_t N> float curve(const Coord (&points)[N], float x) {
    if (x <= points[0].x)
        return points[0].y;
    for (unsigned i = 1; i < N; i++) {
        auto a = points[i - 1], b = points[i];
        if (x <= b.x)
            return a.y + (b.y - a.y) * ((x - a.x) / (b.x - a.x));
    }
    return points[N - 1].y;
}

// Silhouette of the partly charred front logs, in the scaled hearth artwork.
// The taller flames originate behind the wood. Small tongues lick over it.
float occlusion(float x, float y, const Shape &s) {
    static constexpr Coord stoneTop[] = {{300, 731}, {329, 710}, {345, 695}, {394, 695},
                                         {447, 684}, {494, 666}, {505, 681}, {515, 708},
                                         {540, 695}, {630, 706}, {655, 731}};
    static constexpr Coord gothicTop[] = {{310, 723}, {333, 697}, {385, 695}, {472, 672},
                                          {488, 691}, {551, 676}, {587, 707}, {640, 715}};
    static constexpr Coord lodgeTop[] = {{245, 716}, {287, 675}, {329, 658}, {350, 640}, {376, 644},
                                         {408, 678}, {438, 661}, {448, 671}, {465, 645}, {507, 654},
                                         {533, 633}, {612, 648}, {629, 664}, {672, 672}, {705, 710}};
    float h = y - (s.lodge ? curve(lodgeTop, x) : s.gothic ? curve(gothicTop, x) : curve(stoneTop, x));
    float exposed =
        .003f + .86f * (bell((x - (s.lodge ? 414 : 439)) / 15, h / 34) +
                        bell((x - (s.lodge ? 566 : 548)) / 12, h / 31) + bell((x - 360) / 12, h / 25));
    float transmission = 1 - (1 - exposed) * fade(-1.5f, 4, h);
    if (s.gothic) {
        static constexpr Coord finial[] = {{606, 0}, {633, 9},  {642, 14}, {645, 5},  {667, 5},
                                           {692, 7}, {707, 17}, {714, 19}, {720, 10}, {748, 9}};
        float dx = std::abs(std::abs(x - 480) - 133);
        transmission *= 1 - fade(1.8f, -1.f, dx - curve(finial, y)) * fade(604, 610, y);
    }
    return transmission;
}
void fireplace(Material &m, const Shape &s, float x, float y, float alpha, float near, float far) {
    float dx = std::abs(x - 480);
    float edge = fade(0, 58, x) * fade(959, 901, x) * fade(0, 50, y) * fade(959, 930, y);
    float floor = fade(833, 880, y);
    float foot = fade(422, 378, dx) * bell((y - 865) / 10, 0);
    float shadow = max(foot * .93f, max(near * .83f, far * .66f));
    m.alpha = alpha + (1 - alpha) * shadow * edge;
    m.spill = (1 - alpha) * edge * floor * (1 - shadow) * 53 * bell(dx / 235, (y - 887) / 53);
    if (alpha <= 0)
        return;

    float arch = s.lodge ? 375 : s.gothic ? 279 + .4f * dx + .0014f * sq(dx) : 323 + .00205f * sq(dx);
    float lintel = bell((y - arch + 8) / 24, dx / 288);
    float opening = fade(arch - 1, arch + 8, y) * fade(247, 204, dx) * fade(789, 744, y);
    float jamb = bell((dx - (s.lodge ? 235 : 213)) / 55, (y - 615) / 159);
    float shelf = bell(dx / 175, (y - (s.lodge ? 800 : 807)) / 29);
    float logs = bell(dx / 151, (y - 713) / 42);
    float light = 1.37f * jamb + .81f * lintel + 1.14f * shelf + 1.53f * logs;
    // Keep as much of the source texture as possible. Brighter stone
    // facets, bark and polished brass catch more of the reflected light.
    Light c = m.base;
    float f = light * alpha;
    float shine = (.75f * c.r + .25f * c.g);
    m.bounce = Light{14 + .29f * shine, 4 + .18f * shine, 1 + .039f * shine} * f;
    m.base = m.base * max(.78f, 1 - .09f * light);
    float haze = opening * (31 * bell(dx / 170, (y - 595) / 136) + 33 * logs);
    m.bounce = m.bounce + Light{1, .29f, .046f} * haze;
    if (x >= s.fx && x < s.fx + s.scaleW && y >= s.fy && y < s.fy + s.scaleH)
        m.visible = occlusion(x, y, s);
}
void candle(Material &m, const Shape &s, float x, float y, float alpha) {
    float dx = x - (s.taper ? 256 : 243);
    float edge = fade(0, 64, x) * fade(511, 447, x) * fade(0, 45, y) * fade(719, 696, y);
    float h = y - (s.taper ? 159 : 336);
    float contact = bell(dx / (s.taper ? 84 : 124), (y - (s.taper ? 686 : 668)) / 18);
    float cast = bell((dx - 31) / (s.taper ? 117 : 169), (y - 659) / 43);
    float shadow = clamp01(.88f * contact + .47f * cast);
    m.alpha = alpha + (1 - alpha) * shadow * edge;
    float pool = bell(dx / 210, (y - 613) / 74) * (1 - shadow);
    float halo = bell(dx / 100, (h + 36) / 101);
    float air = bell(dx / 162, (h + 28) / 161);
    m.spill = (1 - alpha) * edge * (83 * pool + 46 * halo + 12 * air);
    if (alpha <= 0)
        return;
    float wax = bell(dx / (s.taper ? 20 : 71), (h - 28) / (s.taper ? 44 : 61));
    float oil = bell(dx / (s.taper ? 17 : 58), (h - 27) / 12);
    float metal = bell(dx / 125, (y - (s.taper ? 390 : 585)) / (s.taper ? 204 : 69));
    float glint = sq(m.base.r / 255);
    m.bounce = Light{51, 37, 13} * (wax * alpha) + Light{31, 24, 11} * (oil * alpha) +
               Light{99, 55, 12} * (metal * (.07f + glint) * alpha);
    m.base = m.base * (1 - .06f * metal);
}
// Clear the fuel from the recessed firebox, extending the hearth slab
// towards the back wall. Sample the actual ledge for the matching stone.
void unlit(Material &m, const Shape &s, const vector<RGBA> &base, float x, float y) {
    m.bounce = {};
    m.spill = 0;
    float dx = std::abs(x - 480);
    if (y < 336 || y > 856 || dx > 295)
        return;
    float gate = fade(336, 542, y) * fade(856, 804, y) * fade(295, 204, dx);
    float tint = .77f * gate;
    float grey = (m.base.r * .41f + m.base.g * .41f + m.base.b * .18f);
    m.base = m.base * (1 - tint) + Light{grey, grey * .83f, grey * .69f} * (tint * .44f);

    float side = s.lodge ? 242 : s.gothic ? 221 : 204;
    float front = s.lodge ? 784 : s.gothic ? 797 : 782;
    float mask = fade(side + 8, side - 16, dx) * fade(528, 600, y) * fade(front + 6, front - 7, y);
    float back = 719 + max(0.f, dx - side + 35) * .82f;
    float f = clamp01((y - back) / (front - back));
    float sx = 480 + (x - 480) * (.92f - .1f * f);
    float sy = (s.lodge ? 791 : 803) + 22 * f;
    auto sample = [&](int ox, int oy) {
        auto c = base[(int(sy) + oy) * 960 + int(sx) + ox];
        return c.r * .29f + c.g * .52f + c.b * .19f;
    };
    float u = sx - int(sx), v = sy - int(sy);
    float texture = (sample(0, 0) * (1 - u) + sample(1, 0) * u) * (1 - v) +
                    (sample(0, 1) * (1 - u) + sample(1, 1) * u) * v;
    float floor = texture * (.13f + .36f * f * f);
    floor *= fade(back - 2, back + 3, y) * (.60f + .40f * fade(side, side - 56, dx));
    float noise = base[(int(y) % 25 + 798) * 960 + int(x)].g / 255.f;
    float value = 2 + floor + (1 + f * 8) * noise;
    m.base = m.base * (1 - mask) + Light{value, value * .83f, value * .71f} * mask;
}

int main(int argc, char **argv) {
    if (argc != 4) {
        fprintf(stderr, "usage: lighting <style> <base.rgba> <animation.rgba>\n");
        return 2;
    }
    Shape s(argv[1]);
    Firewood wood(argv[1], s);
    bool empty = !strcmp(argv[3], "empty");
    if (empty && (s.candle || wood.enabled))
        return 2;
    int pixels = s.w * s.h;
    vector<RGBA> base(pixels), source(empty ? 0 : frames * s.fw * s.fh), out(pixels);
    auto load = [](const char *path, vector<RGBA> &v) {
        FILE *f = fopen(path, "rb");
        if (!f)
            return false;
        size_t got = fread(v.data(), sizeof(RGBA), v.size(), f);
        fclose(f);
        return got == v.size();
    };
    if (!load(argv[2], base) || (!empty && !load(argv[3], source))) {
        fprintf(stderr, "Could not load prop artwork or flame frames.\n");
        return 1;
    }

    vector<float> columnLight(s.w);
    vector<Material> layer(pixels);
    vector<float> alpha(pixels);
    for (int i = 0; i < pixels; ++i)
        alpha[i] = base[i].a / 255.f;
    vector<float> near, far;
    if (!s.candle && !wood.enabled) {
        near = blur(alpha, s.w, s.h, 8);
        far = blur(alpha, s.w, s.h, 27);
    }
    for (int i = 0; i < pixels; ++i) {
        int x = i % s.w, y = i / s.w;
        auto &m = layer[i];
        m.base = premult(base[i]);
        if (wood.enabled)
            wood.prepare(m, i, x, y, alpha[i]);
        else if (s.candle)
            candle(m, s, x, y, alpha[i]);
        else
            fireplace(m, s, x, y, alpha[i], near[max(0, x - 6) + s.w * max(0, y - 5)],
                      far[max(0, x - 34) + s.w * max(0, y - 16)]);
        if (empty) {
            unlit(m, s, base, x, y);
            out[i] = m.shade(0, {});
        }
    }
    if (empty)
        return fwrite(out.data(), sizeof(RGBA), out.size(), stdout) == out.size() ? 0 : 1;
    auto lighting = exposure(s, source.data());
    for (int t = 0; t < frames; ++t) {
        auto p = lighting[t];
        for (int x = 0; x < s.w; ++x)
            columnLight[x] =
                s.candle ? p[1] : p[1] + (p[x < 480 ? 0 : 2] - p[1]) * fade(0, 223, std::abs(x - 480));
        for (int y = 0; y < s.h; ++y)
            for (int x = 0; x < s.w; ++x) {
                int i = y * s.w + x;
                Light flame;
                if (x >= s.fx && y >= s.fy && x < s.fx + s.scaleW && y < s.fy + s.scaleH)
                    flame = s.sample(source.data() + t * s.fw * s.fh, x, y);
                if (wood.enabled && y >= 602 && y < 780 && x >= 278 && x < 683) {
                    Material local = layer[i];
                    flame = wood.burning(flame, local, s, source.data() + ((t + 47) % frames) * s.fw * s.fh,
                                         i, x, y, 6.2831853f * t / frames);
                    out[i] = local.shade(columnLight[x], flame);
                } else
                    out[i] = layer[i].shade(columnLight[x], flame);
            }
        if (fwrite(out.data(), sizeof(RGBA), out.size(), stdout) != out.size())
            return 1;
    }
    return fflush(stdout) != 0;
}
