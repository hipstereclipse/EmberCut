// Living lights for still pictures. Every value is evaluated from presentation
// time, so a seek, a still frame and an export all show the same flame.
//
// The light list comes from glimmer.py: numbers only, one line per emitter.
// Masks are measured once from the first frame, because the artwork is still.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

namespace glimmer {

struct Pixel { uint8_t r, g, b, a; };

constexpr float tau = 6.28318530718f;

static inline uint32_t mix(uint32_t x) {
    x ^= x >> 16; x *= 0x7feb352dU;
    x ^= x >> 15; x *= 0x846ca68bU;
    x ^= x >> 16;
    return x;
}
static inline float unit(uint32_t a, uint32_t b = 0, uint32_t c = 0) {
    return (mix(a ^ mix(b + 0x9e3779b9U) ^ mix(c * 0x85ebca6bU + 0x632be5abU)) >> 8) * (1.f / 16777216.f);
}

// One-dimensional gradient noise in about [-1, 1], smooth in time.
static float noise(uint32_t seed, double t) {
    double fl = std::floor(t);
    int64_t i = int64_t(fl);
    float f = float(t - fl);
    float g0 = unit(seed, uint32_t(i)) * 2 - 1, g1 = unit(seed, uint32_t(i + 1)) * 2 - 1;
    float u = f * f * f * (f * (f * 6 - 15) + 10);
    return 2.f * ((1 - u) * g0 * f + u * g1 * (f - 1));
}

static float smooth(float a, float b, float x) {
    float t = std::clamp((x - a) / (b - a), 0.f, 1.f);
    return t * t * (3 - 2 * t);
}

// Score version 3 adds the kinds after Glow. Their indices never change.
enum Kind { Flame = 0, Bulb = 1, Glow = 2, Torch = 3, Pulse = 4, Blink = 5, Chase = 6, Sparkle = 7, Faulty = 8 };
constexpr int lastKind = Faulty;

// Torches burn like candles, only harder: both bend from the base.
static inline bool flamelike(int kind) { return kind == Flame || kind == Torch; }

struct Light {
    int kind = Flame, follow = -1;
    float x, y, w, h, base, tint[3], amount;
    uint32_t seed;
    // Tempo of the flicker, how far a flame bends and stretches, and where
    // the draft reaches it. Lights in a group share all three and the seed.
    float speed = 1, sway = 1, air = 0;
    // Geometry in pixels, measured on the first frame.
    float cx, cy, fw, fh, fb, top;
    int gx0 = 0, gy0 = 0, gx1 = 0, gy1 = 0;
    std::vector<float> weight;
    int wx0 = 0, wy0 = 0, wx1 = 0, wy1 = 0;
    bool warp = false;
    std::vector<float> body;   // where the flame's own light is, slightly grown
    // Signals for the current frame.
    float level = 1, lean = 0, stretch = 1, ripple = 0, phase = 0, tempo = 1;
};

struct Effect {
    int w, h;
    std::string name;
    bool ready = false, prepared = false;
    double offset = 0;
    float strength = 1, draft = .35f, twinkle = .25f, haze = .5f;
    uint32_t seed = 29;
    std::vector<Light> lights;
    float lin[256];
    std::vector<uint8_t> srgb;
    std::vector<float> dx, dy;
    std::vector<int> touched;
    std::vector<uint8_t> mark;

    Effect(int width, int height) : w(width), h(height) {
        for (int i = 0; i < 256; ++i) {
            float v = i / 255.f;
            lin[i] = v <= .04045f ? v / 12.92f : std::pow((v + .055f) / 1.055f, 2.4f);
        }
        // 16-bit linear steps keep the deepest shadows within a code value.
        srgb.resize(65536);
        for (int i = 0; i < 65536; ++i) {
            float l = i / 65535.f;
            float v = l <= .0031308f ? 12.92f * l : 1.055f * std::pow(l, 1 / 2.4f) - .055f;
            srgb[i] = uint8_t(std::clamp(v * 255.f + .5f, 0.f, 255.f));
        }
    }

    uint8_t encode(float l) const {
        return srgb[int(std::clamp(l, 0.f, 1.f) * 65535.f + .5f)];
    }

    bool read(std::istream &in) {
        std::string magic;
        int version = 0, count = 0;
        if (!(in >> magic >> version) || magic != "glimmer" || version < 1 || version > 3) return false;
        if (!(in >> offset >> strength >> draft >> twinkle >> haze >> seed >> count)) return false;
        if (count < 0 || count > 400 || !std::isfinite(offset)) return false;
        strength = std::clamp(strength, 0.f, 3.f);
        draft = std::clamp(draft, 0.f, 1.f);
        twinkle = std::clamp(twinkle, 0.f, 1.f);
        haze = std::clamp(haze, 0.f, 1.f);
        lights.clear();
        for (int i = 0; i < count; ++i) {
            Light l;
            if (!(in >> l.kind >> l.x >> l.y >> l.w >> l.h >> l.base >> l.tint[0] >> l.tint[1] >> l.tint[2]
                     >> l.amount >> l.seed >> l.follow)) return false;
            l.air = l.x;
            if (version >= 2 && !(in >> l.speed >> l.sway >> l.air)) return false;
            if (!std::isfinite(l.speed) || !std::isfinite(l.sway) || !std::isfinite(l.air)) return false;
            l.speed = std::clamp(l.speed, .25f, 3.f);
            l.sway = std::clamp(l.sway, 0.f, 2.f);
            l.air = std::clamp(l.air, -1.f, 2.f);
            if (l.kind < 0 || l.kind > (version >= 3 ? lastKind : Glow) || !(l.x >= -1 && l.x <= 2 && l.y >= -1 && l.y <= 2)
                || !(l.w > 0 && l.w < 1 && l.h > 0 && l.h < 1) || !std::isfinite(l.base)) return false;
            l.amount = std::clamp(l.amount, 0.f, 3.f);
            for (float &t : l.tint) t = std::clamp(t, 0.f, 1.f);
            if (l.follow < -1 || l.follow >= count || l.follow == i) l.follow = -1;
            lights.push_back(l);
        }
        // A reflection follows a source, never another reflection.
        for (auto &l : lights)
            if (l.follow >= 0 && lights[l.follow].follow >= 0) l.follow = -1;
        return true;
    }

    bool setup(const char *param) {
        name = param ? param : "";
        if (name.size() < 2 || name[0] != 'g' || name.find_first_not_of("0123456789", 1) != std::string::npos)
            return false;
        std::ifstream in("glimmer-" + name.substr(1) + ".scene");
        prepared = false;
        return in && read(in);
    }

    float luma(const Pixel &p) const { return .2126f * lin[p.r] + .7152f * lin[p.g] + .0722f * lin[p.b]; }

    // Measure what share of each pixel's light comes from the emitter. The
    // ring at the edge of its reach is the room's own light without it.
    void prepare(const Pixel *in) {
        int count = 0;
        for (auto &l : lights) {
            l.cx = l.x * w;
            l.cy = l.y * h;
            l.fw = std::max(1.f, l.w * w);
            l.fh = std::max(1.f, l.h * h);
            l.fb = std::max(l.cy, l.base * h);
            l.top = l.fb - l.fh;
            float size = std::max(l.fw, l.fh);
            float reach = std::clamp(size * (l.kind == Torch ? 8.f : l.kind == Flame ? 7.f : 5.f), 6.f,
                                     .2f * std::min(w, h));
            l.gx0 = std::max(0, int(l.cx - reach));
            l.gx1 = std::min(w, int(l.cx + reach) + 1);
            l.gy0 = std::max(0, int(l.cy - reach));
            l.gy1 = std::min(h, int(l.cy + reach) + 1);
            double ring = 0;
            int n = 0;
            for (int y = l.gy0; y < l.gy1; ++y)
                for (int x = l.gx0; x < l.gx1; ++x) {
                    float d = std::hypot(x + .5f - l.cx, y + .5f - l.cy);
                    if (d > .8f * reach && d <= reach) {
                        ring += luma(in[y * w + x]);
                        ++n;
                    }
                }
            float ambient = n ? float(ring / n) : 0.f;
            // How much of the bright core itself dims. A flame's core stays
            // clipped; the switched and sparkling kinds dim right through.
            float coreGain = flamelike(l.kind) ? .35f : l.kind == Bulb ? .85f : l.kind == Glow ? .5f
                           : l.kind == Pulse ? .7f : .9f;
            l.weight.assign(size_t(std::max(0, (l.gx1 - l.gx0) * (l.gy1 - l.gy0))), 0.f);
            float rx = .5f * l.fw + 1, ry = .5f * l.fh + 1;
            for (int y = l.gy0; y < l.gy1; ++y)
                for (int x = l.gx0; x < l.gx1; ++x) {
                    float ex = x + .5f - l.cx, ey = y + .5f - l.cy;
                    float d = std::hypot(ex, ey);
                    float Y = luma(in[y * w + x]);
                    float share = std::clamp(1 - ambient / std::max(Y, 1e-4f), 0.f, 1.f);
                    float near = .35f + .65f / (1 + (d / (1.5f * size)) * (d / (1.5f * size)));
                    float halo = share * smooth(reach, .55f * reach, d) * near;
                    float core = smooth(1.6f, .6f, std::hypot(ex / rx, ey / ry)) * coreGain;
                    l.weight[(y - l.gy0) * (l.gx1 - l.gx0) + (x - l.gx0)] = std::max(halo, core);
                }
            // Only a flame large enough to show its shape is reshaped.
            l.warp = flamelike(l.kind) && l.follow < 0 && l.fh >= 6;
            if (l.warp) {
                l.wx0 = std::max(0, int(l.cx - 1.6f * l.fw - 3));
                l.wx1 = std::min(w, int(l.cx + 1.6f * l.fw + 4));
                l.wy0 = std::max(0, int(l.top - 3.2f * l.fh - 2));
                l.wy1 = std::min(h, int(l.fb + .35f * l.fh + 3));
                emission(l, in);
            }
            ++count;
        }
        dx.assign(size_t(w) * h, 0.f);
        dy.assign(size_t(w) * h, 0.f);
        mark.assign(size_t(w) * h, 0);
        prepared = true;
        (void)count;
    }

    // Move only the flame's light, not the tapestry or stone behind it: the
    // excess over the nearby ambient level, grown a little so a tip can lean
    // into the dark beside it.
    void emission(Light &l, const Pixel *in) {
        int bw = l.wx1 - l.wx0, bh = l.wy1 - l.wy0;
        if (bw < 1 || bh < 1) return;
        float size = std::max(l.fw, l.fh), r0 = 1.8f * size, r1 = 2.6f * size;
        std::vector<float> ring;
        for (int y = std::max(0, int(l.cy - r1)); y < std::min(h, int(l.cy + r1) + 1); ++y)
            for (int x = std::max(0, int(l.cx - r1)); x < std::min(w, int(l.cx + r1) + 1); ++x) {
                float d = std::hypot(x + .5f - l.cx, y + .5f - l.cy);
                if (d > r0 && d <= r1) ring.push_back(luma(in[y * w + x]));
            }
        float ambient = 0;
        if (!ring.empty()) {
            auto mid = ring.begin() + ring.size() * 3 / 4;
            std::nth_element(ring.begin(), mid, ring.end());
            ambient = *mid;
        }
        std::vector<float> m(size_t(bw) * bh);
        for (int y = 0; y < bh; ++y)
            for (int x = 0; x < bw; ++x) {
                float Y = luma(in[(y + l.wy0) * w + x + l.wx0]);
                m[size_t(y) * bw + x] = smooth(ambient + .06f, ambient + .35f, Y);
            }
        // Grow with a separable running maximum, then soften with a box blur.
        int r = std::max(1, int(.22f * l.fw + 1));
        auto pass = [&](bool horizontal, bool maximum) {
            std::vector<float> o(m.size());
            int n = horizontal ? bw : bh, lines = horizontal ? bh : bw;
            for (int j = 0; j < lines; ++j)
                for (int i = 0; i < n; ++i) {
                    float acc = 0;
                    int cnt = 0;
                    for (int k = std::max(0, i - r); k <= std::min(n - 1, i + r); ++k) {
                        float v = horizontal ? m[size_t(j) * bw + k] : m[size_t(k) * bw + j];
                        acc = maximum ? std::max(acc, v) : acc + v;
                        ++cnt;
                    }
                    (horizontal ? o[size_t(j) * bw + i] : o[size_t(i) * bw + j]) = maximum ? acc : acc / cnt;
                }
            m.swap(o);
        };
        pass(true, true); pass(false, true); pass(true, false); pass(false, false);
        l.body.swap(m);
    }

    // Filament lamps cool in a tenth of a second and warm a little slower.
    float blink(const Light &l, double t) const {
        uint32_t s = l.seed * 7919u + seed;
        if (unit(s, 11) >= twinkle) return 0;
        float period = 3.2f + 4.5f * unit(s, 12);
        int64_t slot = int64_t(std::floor(t / period));
        float dip = 0;
        for (int64_t k = slot - 1; k <= slot; ++k) {
            if (unit(s, uint32_t(k), 13) > .6f) continue;
            float dur = .35f + .9f * unit(s, uint32_t(k), 14);
            float start = float(k * period + unit(s, uint32_t(k), 15) * std::max(.1f, period - dur - .6f));
            float depth = .45f + .4f * unit(s, uint32_t(k), 16);
            float u = float(t) - start;
            if (u < 0) continue;
            float fall = depth * (1 - std::exp(-std::min(u, dur) / .09f));
            dip = std::max(dip, u <= dur ? fall : fall * std::exp(-(u - dur) / .16f));
        }
        return dip;
    }

    // A brief flare now and then, like a facet catching the light.
    float flare(uint32_t s, double t) const {
        float period = 1.1f + 1.8f * unit(s, 22);
        int64_t slot = int64_t(std::floor(t / period));
        float peak = 0;
        for (int64_t k = slot - 1; k <= slot; ++k) {
            if (unit(s, uint32_t(k), 23) > .7f) continue;
            float start = float(k * period + unit(s, uint32_t(k), 24) * period * .8f);
            float u = float(t) - start;
            if (u < 0) continue;
            float size = .6f + .4f * unit(s, uint32_t(k), 25);
            peak = std::max(peak, size * (1 - std::exp(-u / .03f)) * std::exp(-u / .2f));
        }
        return peak;
    }

    // A failing tube or a loose filament: steady, then a burst of dropouts.
    float stutter(uint32_t s, double t) const {
        float period = 2.2f + 2.5f * unit(s, 31);
        int64_t slot = int64_t(std::floor(t / period));
        for (int64_t k = slot - 1; k <= slot; ++k) {
            if (unit(s, uint32_t(k), 32) > .55f) continue;
            float start = float(k * period + unit(s, uint32_t(k), 33) * std::max(.1f, period - 1.f));
            float dur = .25f + .7f * unit(s, uint32_t(k), 34);
            float u = float(t) - start;
            if (u < 0 || u > dur) continue;
            // Eighteen steps a second, each fully off or nearly on.
            return unit(s, uint32_t(int64_t(std::floor(t * 18))), 35) < .55f ? 1.f : .15f;
        }
        return 0;
    }

    void signals(double t) {
        uint32_t room = seed * 2654435761u;
        for (auto &l : lights) {
            uint32_t s = l.seed * 2246822519u + seed;
            float a = strength * l.amount;
            // The draft crosses the room, so each flame feels it a little later.
            double late = t - 1.4 * l.air;
            double own = t * l.speed;
            float wind = noise(room ^ 0xd1, late * .33) * .7f + noise(room ^ 0xd2, late * .9) * .3f;
            float gust = smooth(.15f, .75f, .5f + .5f * noise(room ^ 0x6a, late * .085));
            float flick = .55f * noise(s ^ 1, own * 1.9) + .30f * noise(s ^ 2, own * 4.7) + .15f * noise(s ^ 3, own * 11.3);
            l.phase = unit(s, 4);
            l.tempo = l.speed;
            if (l.kind == Flame) {
                float gutter = gust * draft * (.65f + .35f * noise(s ^ 5, own * 7.5));
                float bend = a * l.sway;
                l.level = 1 + a * (.12f * flick - .16f * gutter + .05f * gutter * noise(s ^ 6, own * 13.));
                l.lean = bend * (.05f * noise(s ^ 7, own * .7) + draft * .2f * wind * (.45f + gust));
                l.stretch = std::clamp(1 + bend * (.08f * flick - .1f * gutter), .72f, 1.25f);
                l.ripple = bend * .045f * (1 + 2.2f * gust * draft);
            } else if (l.kind == Torch) {
                // Faster, deeper and ragged, with the odd crackle.
                double fast = own * 1.6;
                float rag = .5f * noise(s ^ 1, fast * 1.9) + .3f * noise(s ^ 2, fast * 4.7) + .2f * noise(s ^ 3, fast * 11.3);
                float crackle = std::max(0.f, noise(s ^ 20, fast * 6.5) - .45f) * 1.8f;
                float gutter = gust * draft * (.65f + .35f * noise(s ^ 5, fast * 7.5));
                float bend = a * l.sway;
                l.level = 1 + a * (.3f * rag - .2f * gutter + .16f * crackle);
                l.lean = bend * (.11f * noise(s ^ 7, fast * .8) + draft * .3f * wind * (.45f + gust));
                l.stretch = 1 + bend * (.17f * rag - .14f * gutter + .06f * crackle);
                l.ripple = bend * .08f * (1 + 2.2f * gust * draft);
                l.tempo = l.speed * 1.6f;
            } else if (l.kind == Bulb) {
                l.level = 1 + a * (.045f * noise(s ^ 8, own * .8) + .018f * noise(s ^ 9, own * 5.3))
                          - std::min(1.f, a) * blink(l, own);
            } else if (l.kind == Glow) {
                l.level = 1 + a * (.035f * noise(s ^ 10, own * .45) + .028f * flick);
            } else if (l.kind == Pulse) {
                // An even rise and fall, about every two and a half seconds.
                l.level = 1 + a * .3f * std::sin(tau * float(std::fmod(own / 2.6 + l.phase, 1.0)));
            } else if (l.kind == Blink) {
                // On and off with soft edges. A group blinks together.
                float c = float(std::fmod(own / 1.5 + l.phase, 1.0));
                float on = smooth(0, .05f, c) * smooth(.58f, .52f, c);
                l.level = 1 - std::clamp(.75f * a, 0.f, .95f) * (1 - on);
            } else if (l.kind == Chase) {
                // A wave that runs left to right along a strand.
                float c = float(std::fmod(own * .55 - 3.0 * l.x, 1.0));
                float v = .5f + .5f * std::cos(tau * c);
                l.level = 1 - std::clamp(.6f * a, 0.f, .92f) * (1 - v * v);
            } else if (l.kind == Sparkle) {
                l.level = 1 + a * (.03f * noise(s ^ 21, own * 2.3) + .9f * flare(s, own));
            } else {
                l.level = 1 + a * .025f * noise(s ^ 30, own * 31) - std::clamp(.8f * a, 0.f, .95f) * stutter(s, own);
            }
            l.lean = std::clamp(l.lean, -1.1f, 1.1f);
            l.stretch = std::clamp(l.stretch, .55f, 1.45f);
            l.ripple = std::min(l.ripple, .4f);
            // The first three kinds keep their original range, so saved clips look the same.
            l.level = l.kind <= Glow ? std::clamp(l.level, .2f, 1.6f) : std::clamp(l.level, .04f, 2.4f);
        }
        for (auto &l : lights)
            if (l.follow >= 0) l.level = 1 + .9f * (lights[l.follow].level - 1);
    }

    void displace(const Light &l, double t) {
        float hazeAmp = haze * strength * l.amount * std::min(3.f, .035f * l.fh) * (l.kind == Torch ? 1.5f : 1.f);
        int bw = l.wx1 - l.wx0;
        for (int y = l.wy0; y < l.wy1; ++y) {
            float above = l.top - (y + .5f);                    // > 0 above the tip
            float hn = std::clamp((l.fb - (y + .5f)) / l.fh, 0.f, 1.7f);
            float body = smooth(l.top - .9f * l.fh, l.top - .25f * l.fh, y + .5f)
                       * smooth(l.fb + .35f * l.fh, l.fb + .05f * l.fh, y + .5f);
            float plume = above > 0 ? smooth(0, .4f * l.fh, above) * smooth(3.2f * l.fh, 1.2f * l.fh, above) : 0;
            float half = 1.25f * l.fw + 2 + std::max(0.f, above) * .3f;
            float stretchY = (l.fb - (y + .5f)) * (1 - 1 / l.stretch);
            float bend = l.lean * l.fh * std::pow(hn, 1.5f);
            // Wrap the travelling ripple's clock so a twelve-hour clip stays precise.
            float cycle = float(std::fmod(t * l.tempo * 2.7, 1.0));
            float wave = l.ripple * l.fw * std::sin(tau * (hn * 1.1f - cycle + l.phase)) * hn;
            for (int x = l.wx0; x < l.wx1; ++x) {
                float u = std::abs(x + .5f - l.cx) / half;
                float side = smooth(1.f, .55f, u);
                float ox = 0, oy = 0;
                float wb = body * side * (l.body.empty() ? 1.f : l.body[size_t(y - l.wy0) * bw + (x - l.wx0)]);
                if (wb > 0) {
                    ox += (bend + wave) * wb;
                    oy += stretchY * wb;
                }
                float wp = plume * side;
                if (wp > 0 && hazeAmp > 0) {
                    float k = (y + .5f) / l.fh, q = (x + .5f) / l.fw;
                    // Rising, slightly irregular cells of warm air.
                    ox += hazeAmp * wp * (std::sin(k * 4.1f + float(t) * 6.3f + q * .9f + l.phase * tau)
                                          + .6f * std::sin(k * 7.7f + float(t) * 9.1f - q * 1.7f));
                }
                if (ox == 0 && oy == 0) continue;
                size_t p = size_t(y) * w + x;
                if (!mark[p]) {
                    mark[p] = 1;
                    touched.push_back(int(p));
                }
                dx[p] += ox;
                dy[p] += oy;
            }
        }
    }

    Pixel sample(const Pixel *in, float sx, float sy) const {
        sx = std::clamp(sx - .5f, 0.f, float(w - 1));
        sy = std::clamp(sy - .5f, 0.f, float(h - 1));
        int x0 = int(sx), y0 = int(sy);
        int x1 = std::min(w - 1, x0 + 1), y1 = std::min(h - 1, y0 + 1);
        float fx = sx - x0, fy = sy - y0;
        const Pixel &a = in[y0 * w + x0], &b = in[y0 * w + x1], &c = in[y1 * w + x0], &d = in[y1 * w + x1];
        float wa = (1 - fx) * (1 - fy), wb = fx * (1 - fy), wc = (1 - fx) * fy, wd = fx * fy;
        // Blend in linear light so the bright core does not darken as it moves.
        auto channel = [&](int k) {
            const uint8_t *pa = &a.r, *pb = &b.r, *pc = &c.r, *pd = &d.r;
            return encode(lin[pa[k]] * wa + lin[pb[k]] * wb + lin[pc[k]] * wc + lin[pd[k]] * wd);
        };
        Pixel out;
        out.r = channel(0);
        out.g = channel(1);
        out.b = channel(2);
        out.a = uint8_t(a.a * wa + b.a * wb + c.a * wc + d.a * wd + .5f);
        return out;
    }

    void apply(const Pixel *in, Pixel *out, double time) {
        if (!ready || lights.empty()) return;
        if (!prepared) prepare(in);
        double t = offset + time;
        signals(t);
        for (const auto &l : lights)
            if (l.warp) displace(l, t);
        for (int p : touched) {
            out[p] = sample(in, p % w + .5f - dx[p], p / w + .5f + dy[p]);
            dx[p] = dy[p] = 0;
            mark[p] = 0;
        }
        touched.clear();
        for (const auto &l : lights) {
            float change = l.level - 1;
            if (std::abs(change) < 1e-4f) continue;
            // Dimming a flame reddens it and dimming a bulb shows its glass:
            // the complementary channels change faster than the dominant one.
            float bias = l.kind == Flame ? 1.f : l.kind == Torch ? 1.2f : l.kind == Glow ? .6f : 1.6f;
            float e[3];
            for (int k = 0; k < 3; ++k) e[k] = 1 + bias * (1 - l.tint[k]);
            int span = l.gx1 - l.gx0;
            for (int y = l.gy0; y < l.gy1; ++y) {
                const float *wt = l.weight.data() + size_t(y - l.gy0) * span;
                Pixel *row = out + size_t(y) * w;
                for (int x = l.gx0; x < l.gx1; ++x) {
                    float k = wt[x - l.gx0];
                    if (k < .004f) continue;
                    Pixel &p = row[x];
                    float g = change * k;
                    p.r = encode(lin[p.r] * std::max(0.f, 1 + g * e[0]));
                    p.g = encode(lin[p.g] * std::max(0.f, 1 + g * e[1]));
                    p.b = encode(lin[p.b] * std::max(0.f, 1 + g * e[2]));
                }
            }
        }
    }
};

} // namespace glimmer

extern "C" {
// The editor preview uses the same code as the export, without FFmpeg.
void *glimmer_create(const char *score, int w, int h) {
    if (!score || w < 1 || h < 1) return nullptr;
    auto *fx = new glimmer::Effect(w, h);
    std::istringstream in(score);
    fx->ready = fx->read(in);
    if (!fx->ready) {
        delete fx;
        return nullptr;
    }
    return fx;
}
void glimmer_destroy(void *ptr) { delete static_cast<glimmer::Effect *>(ptr); }
// Each light's brightness at a moment, for the editor's flicker trace. It
// needs no picture, so a whole trace redraws as soon as a setting changes.
int glimmer_levels(void *ptr, double t, float *out, int n) {
    auto *fx = static_cast<glimmer::Effect *>(ptr);
    if (!fx || !out) return 0;
    fx->signals(fx->offset + t);
    int count = std::min(n, int(fx->lights.size()));
    for (int i = 0; i < count; ++i) out[i] = fx->lights[i].level;
    return count;
}
int glimmer_frame(void *ptr, const void *in, void *out, double t) {
    auto *fx = static_cast<glimmer::Effect *>(ptr);
    if (!fx) return 0;
    std::memcpy(out, in, sizeof(glimmer::Pixel) * size_t(fx->w) * fx->h);
    fx->apply(static_cast<const glimmer::Pixel *>(in), static_cast<glimmer::Pixel *>(out), t);
    return 1;
}

// Minimal frei0r v1 filter ABI (https://frei0r.dyne.org/).
struct PluginInfo {
    const char *name, *author;
    int type, model, api, major, minor, count;
    const char *description;
};
struct ParamInfo { const char *name; int type; const char *description; };
int f0r_init() { return 1; }
void f0r_deinit() {}
void f0r_get_plugin_info(PluginInfo *info) {
    *info = {"Glimmer", "Embercut", 0, 1, 1, 1, 0, 1, "Living flames and bulbs in still pictures"};
}
void f0r_get_param_info(ParamInfo *info, int) { *info = {"Lights", 4, "Numeric light list index"}; }
void *f0r_construct(unsigned w, unsigned h) { return new glimmer::Effect(int(w), int(h)); }
void f0r_destruct(void *ptr) { delete static_cast<glimmer::Effect *>(ptr); }
void f0r_set_param_value(void *ptr, void *param, int) {
    auto &fx = *static_cast<glimmer::Effect *>(ptr);
    fx.ready = fx.setup(*static_cast<char **>(param));
}
void f0r_get_param_value(void *ptr, void *param, int) {
    *static_cast<const char **>(param) = static_cast<glimmer::Effect *>(ptr)->name.c_str();
}
void f0r_update(void *ptr, double t, const uint32_t *in, uint32_t *out) {
    auto &fx = *static_cast<glimmer::Effect *>(ptr);
    std::memcpy(out, in, sizeof(glimmer::Pixel) * size_t(fx.w) * fx.h);
    fx.apply(reinterpret_cast<const glimmer::Pixel *>(in), reinterpret_cast<glimmer::Pixel *>(out), t);
}
}
