#pragma once
// Short-lived Lagrangian tracers. Only reconstruct emissions that are still
// airborne. This makes seeking into a long burn identical to continuous play.
#include "frame.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace plume {
inline float fade(float x) {
    x = std::clamp(x, 0.f, 1.f);
    return x * x * (3 - 2 * x);
}

// Build eddies from four divergence-free waves, then damp their vertical
// component inside the flue. Reduce phase before converting to float to
// retain subframe precision at long timeline offsets.
struct Air {
    float p, q, r, s;
    static float phase(double cycles) { return float(cycles - std::floor(cycles)); }
    static float wave(float cycles) {
        float x = cycles - std::floor(cycles) - .5f;
        return x * (8 * std::abs(x) - 4);
    }
    void advect(Point& pos, float lift, float swirl, float dt, float drift, float updraft = 1.f) const {
        float x = pos.x, y = pos.y;
        float a = wave(1.36f * x + 1.02f * y + p);
        float b = wave(1.1f * x - 2.2f * y + q);
        float c = wave(2.8f * x + 4.f * y + r);
        float d = wave(6.f * x - 4.f * y + s);
        pos.x += drift + dt * swirl * (.24f * a + .32f * b + .15f * c + .06f * d);
        pos.y += dt * (lift + updraft * swirl * (-.32f * a + .16f * b - .105f * c + .09f * d));
    }
};

struct Puff {
    Point center;
    float radius, depth;
};

// Unit of length is one candle canvas or 200 pixels of the 960px hearth.
// +Y is up. Only the first part of the current time step is integrated.
constexpr int rate = 20;
constexpr int maxTicks = rate * 12;
struct History {
    std::array<Air, maxTicks + 1> air;
    std::array<float, maxTicks + 1> lift, drift;
    int ticks;
    int64_t tick;
    float remainder;
    double time(int offset) const { return double(tick - offset) / rate; }
    History(const Frame& f) {
        ticks = std::min(maxTicks, int(std::ceil(rate * std::max(f.linger, 2.f))));
        tick = int64_t(std::floor(f.t * rate));
        remainder = float(f.t - time(0));
        double seed = (f.seed % 8191) * .01327;
        float scale = f.candle ? .91f : .54f * std::cos(f.angle);
        for (int i = 0; i <= ticks; ++i) {
            double t = time(i);
            drift[i] = (i ? drift[i - 1] : 0) + f.wind(t) * scale * (i ? 1.f / rate : remainder);
            air[i] = {Air::phase(seed - .36 * t), Air::phase(2 * seed + .61 * t),
                      Air::phase(3 * seed - 1.3 * t), Air::phase(.5 * seed + 1.7 * t)};
            // Decay of thermal buoyancy as the smoke mixes with ambient air.
            lift[i] = .105f + .74f * std::exp(-float(i) / (rate * 1.35f));
        }
    }
};

inline float emission(const Frame& f, double born, float fuel) {
    if (!f.candle) {
        // Damp wood smokes most as it first heats. A burn that opens on
        // full flame already has a column of hot gas at frame zero.
        if (f.score && f.score->burn[1] > 0) {
            const auto& [ignite, blaze, collapse, coals, cool] = f.score->burn;
            if (ignite > 0 && born < ignite) return 1 + .44f * (1 - fuel);
            float mass = .45f + .55f * fuel;
            return born <= collapse ? mass : mass * fade((coals - born) / (coals - collapse));
        }
        // An independent smoke preset can also be used on an unlit grate.
        return f.smokeStyle ? 1.f : fuel;
    }
    // Extinguishing a wick briefly releases a thicker stream. Linger
    // is also the deadline for this short-lived puff.
    float amount = fuel * (.20f + .8f * f.density * f.density);
    if (f.score && f.score->cut >= 0 && born >= f.score->cut) {
        float duration = std::min(.8f, .35f * f.linger);
        float time = float(born - f.score->cut) / duration;
        amount = 2.3f * fade(time * 8) * fade(1.4f * (1 - time)) *
                 fade(float(f.score->cut + f.linger - f.t) / (.36f * f.linger));
    }
    return amount;
}

// Interpolate stretched segments with quadratic splines so even strong
// drafts leave continuous filaments. Each sample carries a share of the mass.
inline void strand(std::vector<Puff>& puffs, Point a, Puff p, Point b) {
    Point d{b.x - a.x, b.y - a.y};
    float stretch = std::sqrt(d.x * d.x + d.y * d.y) / p.radius;
    int n = std::clamp(int(std::ceil(2.4f * stretch)), 1, 15);
    p.depth *= .43f + std::min(.86f, stretch * .79f);
    for (int z = 0; z < n; ++z) {
        float u = (z + .5f) / n, l = .5f * (1 - u) * (1 - u), r = .5f * u * u;
        Point c{l * a.x + (1 - l - r) * p.center.x + r * b.x, l * a.y + (1 - l - r) * p.center.y + r * b.y};
        puffs.push_back({c, p.radius, p.depth / n});
    }
}

// Source distribution in the log bed. The scene controls also adjust the
// wind, lifetime and turbulence of the air surrounding each stream.
struct Source {
    int jets;
    float spread, rise, width, mass;
};
inline Source sourceFor(const Frame& f) {
    if (f.candle) return {2, 0, 1, .026f, 1.3f};
    switch (f.smokeStyle) {
        case 1: return {2, .22f, 1.08f, .060f, .84f}; // wisp
        case 2: return {3, .31f, .99f, .086f, .77f};  // side draft
        case 3: return {5, .41f, 1.11f, .14f, .56f};  // billow
        case 4: return {4, .34f, 1.82f, .12f, .78f};  // updraft
        case 5: return {6, .59f, .66f, .114f, .52f};  // smoulder
        default: return {5, .47f, 1.25f, .108f, .62f};
    }
}

inline std::vector<Puff> smoke(const Frame& f, const History& h) {
    Source src = sourceFor(f);
    int jets = src.jets;
    std::vector<Puff> puffs;
    puffs.reserve(h.ticks * jets * 4);
    for (int j = 0; j < jets; ++j) {
        Puff last{};
        Point prev{};
        auto source = [&](float a, float b) -> Point {
            if (f.candle) return {.011f * (a + j - .5f), 0};
            return {src.spread * (2.f * j / (jets - 1) - 1) + .098f * a + .024f * b, -.045f + .024f * b};
        };
        for (int i = 0; i <= h.ticks; ++i) {
            float age = float(i) / rate + h.remainder;
            if (age >= f.linger) break;
            double born = h.time(i);
            // Older puffs are broad enough to overlap. Merge neighbouring
            // emission samples gradually. Choosing the surviving ticks by
            // absolute time avoids alternating between them on each frame.
            auto tick = h.tick - i;
            float weight = 1;
            for (int level = 0; level < 3; ++level) {
                float blend = fade((age - (2.4f + level * 2.7f)) * .85f);
                weight *= 1 + ((tick & (1 << level)) ? -blend : blend);
            }
            if (weight <= 0) continue;
            float fuel = f.fuel(born);
            // Only the emission rate follows the fire. Existing smoke keeps
            // travelling through the air when a source goes out.
            float mass = emission(f, born, fuel);
            if (mass <= 0) {
                if (last.depth > .0005f) strand(puffs, prev, last, last.center);
                last.depth = 0;
                continue;
            }
            double phase = born * 3.17 + (f.seed % 8191) * .057 + j * 2.31;
            float a = float(std::sin(phase)), b = float(std::cos(phase * 1.93));
            Point pos = source(a, b);
            float rise = src.rise * (.81f + .19f * fuel + .042f * b);
            if (!f.candle) rise *= 1 + .12f * a + .052f * b;
            // Use longer integration steps after cooling, but still apply
            // every 50 ms wind sample. Step boundaries are tied to birth.
            for (int k = i; k >= 0;) {
                int elapsed = i - k;
                int step = elapsed < 30 ? 1 : elapsed < 60 ? 2 : 4;
                int next = k - step;
                float dt = next >= 0 ? float(step) / rate : float(k) / rate + h.remainder;
                float wind = h.drift[k] - (next >= 0 ? h.drift[next] : 0);
                float swirl = f.turbulence * (.43f + 1.32f * fade(pos.y * 2.8f)) / (1 + .006f * elapsed);
                h.air[k].advect(pos, h.lift[elapsed] * rise, swirl, dt, wind, f.candle ? 1 : .74f);
                k = next;
            }
            bool snuffed = f.candle && fuel == 0;
            float radius = (snuffed ? .038f : src.width) * std::sqrt(1 + age * 2.3f);
            float birth = fade(age / std::min(snuffed ? .14f : .25f, .51f * f.linger));
            float decay = fade(1.45f * (1 - age / f.linger));
            float pulse = f.candle ? .72f + .22f * a + .16f * b : .74f + .34f * a + .23f * b;
            float depth = weight * f.density * mass * birth * decay * pulse * src.mass / (1 + .61f * age);
            if (!f.candle) {
                // Entrained air draws the column inward beneath the flue.
                // Slow and diffuse older smoke in a reservoir above the logs.
                pos.x /= std::sqrt(1 + 1.14f * pos.x * pos.x);
                if (pos.y > 1.20f) pos.y = 1.20f + (pos.y - 1.20f) / (1 + 1.54f * (pos.y - 1.20f));
                float mix = fade((pos.y - .42f) * 1.05f);
                radius = std::min(.35f, radius * (1 + .32f * mix + .18f * a));
                depth /= (1 + .15f * age) * (1 + .51f * mix);
            }
            if (last.depth > .0005f) strand(puffs, prev, last, pos);
            // A newly emitted spline starts at the wick or log. Never pull
            // an isolated airborne ribbon back down after a break in fuel.
            if (i == 0) {
                double next = phase + 3.17 / rate;
                prev = source(std::sin(next), std::cos(next * 1.93));
                if (!f.candle) prev.x /= std::sqrt(1 + 1.14f * prev.x * prev.x);
            } else
                prev = last.depth > 0 || i == 1 ? last.center : pos;
            last = {pos, radius, depth};
        }
        if (last.depth > .0005f) strand(puffs, prev, last, last.center);
    }
    return puffs;
}

struct Projection {
    const Frame& f;
    float unit, cs, sn, perspective;
    Projection(const Frame& f)
        : f(f), unit(f.size * (f.candle ? 1.f : 200.f / 960)), cs(f.candle ? 1.f : std::cos(f.angle)),
          sn(f.candle ? 0.f : std::sin(f.angle)), perspective(f.skew * (200.f / 480)) {}
    // The inset is projected around (480,480), while gas is emitted at
    // (480,690), or 1.05 units below that pivot.
    Point screen(Point p) const {
        if (perspective) {
            float w = std::max(.5f, 1 + perspective * p.x);
            p = {p.x / w, 1.05f + (p.y - 1.05f) / w};
        }
        return {f.origin.x + unit * (p.x * cs + p.y * sn), f.origin.y + unit * (p.x * sn - p.y * cs)};
    }
    Point local(float x, float y) const {
        float u = cs * x + sn * y, v = sn * x - cs * y;
        if (!perspective) return {u, v};
        float w = std::max(.5f, 1 - perspective * u);
        return {u / w, 1.05f + (v - 1.05f) / w};
    }
    float aperture(float x, float y) const {
        if (f.candle) return 1;
        float dx = std::abs(x);
        float top = f.lodge ? 1.54f : f.gothic ? 1.99f - .4f * dx - .28f * x * x : 1.78f - .41f * x * x;
        if (f.surround.lintel) top = (690-f.surround.lintel)/200;
        return fade(((f.lodge ? 1.13f : .99f) - dx) / .22f) * fade((top - y) / .52f);
    }
};

// Small-scale eddies are shared by neighboring strands. Precompute a tile
// of randomly placed vortices, spinning fastest near their centers and
// falling smoothly to rest at the edges. Each twist preserves area.
struct Eddies {
    static constexpr int side = 128;
    Point map[side][side]{};
    Eddies() {
        uint32_t seed = 127;
        auto random = [&]() {
            seed = 1664525u * seed + 1013904223u;
            return (seed >> 8) * (1.f / 16777216);
        };
        for (int r : {22, 11, 6, 3}) {
            int count = side * side / (r * r);
            for (int i = 0; i < count; ++i) {
                float x0 = side * random(), y0 = side * random();
                float twist = (random() - .5f) * 4.7f;
                for (int y = int(y0) - r; y <= int(y0) + r; y++)
                    for (int x = int(x0) - r; x <= int(x0) + r; x++) {
                        float a = x - x0, b = y - y0;
                        float fall = 1 - (a * a + b * b) / (r * r);
                        if (fall <= 0) continue;
                        float theta = fall * fall * twist;
                        Point& p = map[y & (side - 1)][x & (side - 1)];
                        p.x += (std::cos(theta) - 1) * a - std::sin(theta) * b;
                        p.y += (std::cos(theta) - 1) * b + std::sin(theta) * a;
                    }
            }
        }
    }
    Point at(float x, float y) const {
        int i = int(std::floor(x)), j = int(std::floor(y));
        float a = x - i, b = y - j;
        int k = (i + 1) & (side - 1), l = (j + 1) & (side - 1);
        i &= side - 1;
        j &= side - 1;
        auto lerp = [](Point u, Point v, float f) {
            return Point{u.x + (v.x - u.x) * f, u.y + (v.y - u.y) * f};
        };
        return lerp(lerp(map[j][i], map[j][k], a), lerp(map[l][i], map[l][k], a), b);
    }
};
inline void folds(const Projection& proj, std::vector<float>& depth, int w, int h, float leftEdge,
                  float topEdge, float step) {
    const auto& f = proj.f;
    if (f.turbulence == 0 || proj.unit < 12) return;
    static const Eddies eddies;
    float scale = proj.unit / step;
    double clock = (f.t + (f.seed % 8191) * .09672) * sourceFor(f).rise;
    // Reduce the phase before converting to float to keep fine sub-pixel
    // motion on long burns. Rotate the finer tile to break up repetition.
    float q = Eddies::side * Air::phase(-.40 * clock);
    float r = Eddies::side * Air::phase(-.72 * clock);
    float p = Eddies::side * Air::phase(.027 * clock);
    std::vector<float> result(w * h);
#pragma omp parallel for num_threads(3) if (w * h > 26000)
    for (int j = 0; j < h; ++j)
        for (int i = 0; i < w; ++i) {
            float base = depth[j * w + i];
            if (base <= .0005f) continue;
            float x = (leftEdge + i * step - f.origin.x) / proj.unit,
                  y = (topEdge + j * step - f.origin.y) / proj.unit;
            auto [a, b] = proj.local(x, y);
            float swirl = f.turbulence * (.29f + .58f * fade(b * 2.2f));
            Point d = eddies.at(p + 84 * a, q + 84 * b);
            Point e = eddies.at(167 * b + r + swirl * d.y * 2, -167 * a - swirl * d.x * 2);
            float dx = swirl * (d.x - .51f * e.y) * .011f;
            float dy = swirl * (d.y + .51f * e.x) * .011f;
            float sx = i + scale * (proj.cs * dx + proj.sn * dy);
            float sy = j + scale * (proj.sn * dx - proj.cs * dy);
            if (proj.perspective) {
                auto warped = proj.screen({a + dx, b + dy});
                sx = (warped.x - leftEdge) / step;
                sy = (warped.y - topEdge) / step;
            }
            if (sx < 0 || sx >= w - 1 || sy < 0 || sy >= h - 1) continue;
            int l = int(sx), t = int(sy);
            float fx = sx - l, fy = sy - t;
            auto s = &depth[t * w + l];
            float z = (s[0] + (s[1] - s[0]) * fx) * (1 - fy) + (s[w] + (s[w + 1] - s[w]) * fx) * fy;
            result[j * w + i] =
                (.29f * base + .71f * z * fade(base * 210)) * std::max(0.f, 1 + .052f * swirl * (e.x - e.y));
        }
    depth.swap(result);
}

// Rasterize into a bounded optical-depth buffer, then sample at output
// resolution. One compositing pass independent of overlap and particle order.
inline void scatter(const Projection& proj, std::vector<Puff>& puffs) {
    const Frame& f = proj.f;
    auto tint = firelight::RGB{236,141,53}.mix(
        {94+77*f.palette.reflected.r,99+77*f.palette.reflected.g,108+77*f.palette.reflected.b},
        f.palette.amount);
    const float step = std::max(1.f, proj.unit / (f.candle ? 118.f : 96.f));
    float left = f.w, right = 0, top = f.h, bottom = 0;
    for (auto& p : puffs) {
        p.radius = std::max(1.25f, p.radius * proj.unit / (1 + proj.perspective * p.center.x));
        p.center = proj.screen(p.center);
        left = std::min(left, p.center.x - p.radius);
        right = std::max(right, p.center.x + p.radius);
        top = std::min(top, p.center.y - p.radius);
        bottom = std::max(bottom, p.center.y + p.radius);
    }
    if (left >= right || top >= bottom) return;
    int x0 = std::max(0, int(left)), y0 = std::max(0, int(top));
    int x1 = std::min(f.w, int(right) + 1), y1 = std::min(f.h, int(bottom) + 1);
    if (x0 >= x1 || y0 >= y1) return;
    // Anchor the grid to the source. A newly arrived particle can change
    // the bounds but mustn't cause the other wisps to shimmer.
    float leftEdge = f.origin.x + step * std::floor((x0 - f.origin.x) / step);
    float topEdge = f.origin.y + step * std::floor((y0 - f.origin.y) / step);
    int w = int((x1 - leftEdge) / step) + 2, h = int((y1 - topEdge) / step) + 2;
    std::vector<float> depth(w * h);
    float skirt = f.candle ? .43f : .26f, core = f.candle ? 1.55f : .86f;
    for (const auto& p : puffs) {
        float x = (p.center.x - leftEdge) / step, y = (p.center.y - topEdge) / step;
        float r = p.radius / step, k = 1 / (r * r);
        int l = std::max(0, int(x - r)), end = std::min(w, int(x + r) + 1);
        for (int j = std::max(0, int(y - r)); j < h && j <= y + r; ++j) {
            float m = 1 - (j - y) * (j - y) * k;
            for (int i = l; i < end; ++i) {
                float q = std::max(0.f, m - (i - x) * (i - x) * k);
                float peak = std::max(0.f, 8 * q - 7.f);
                depth[j * w + i] += (skirt * q * q * q + core * peak * peak) * p.depth;
            }
        }
    }
    if (!f.candle) folds(proj, depth, w, h, leftEdge, topEdge, step);
#pragma omp parallel for num_threads(4) if (!f.candle && (y1 - y0) * (x1 - x0) > 60000)
    for (int y = y0; y < y1; ++y) {
        float v = (y - topEdge) / step, fy = v - int(v);
        float dy = (y - f.origin.y) / proj.unit;
        for (int x = x0; x < x1; ++x) {
            float u = (x - leftEdge) / step, fx = u - int(u);
            const float* p = &depth[int(v) * w + int(u)];
            float d = (p[0] + (p[1] - p[0]) * fx) * (1 - fy) + (p[w] + (p[w + 1] - p[w]) * fx) * fy;
            if (d < .001f) continue;
            float dx = (x - f.origin.x) / proj.unit;
            auto [across, height] = proj.local(dx, dy);
            float gate = proj.aperture(across, height);
            // Approximate transmittance. Keep the bright part of the flame
            // visible through the wisps and warm them with indirect light.
            auto& pix = f.pixels[y * f.w + x];
            float peak = f.palette.enabled ? std::max({pix.r,pix.g,pix.b}) : pix.r;
            float alpha = f.opacity * gate * (d / (1 + d)) * (1 - .88f * fade((peak - 165) / 88.f));
            if (!f.candle) {
                if (pix.a < 255) pix.a = uint8_t(pix.a + alpha * (255 - pix.a) + .5f);
                // The denser interior self-shadows. The lower, thinner
                // folds catch flame light before cooling under the flue.
                float warmth = std::min(1.f, f.heat) * fade(1.31f - height * .81f);
                float veil = .69f + .31f / (1 + d);
                auto lit = firelight::RGB{122,128,141}.mix(tint,warmth);
                pix.r = uint8_t(pix.r + alpha * (veil * lit.r - pix.r) + .5f);
                pix.g = uint8_t(pix.g + alpha * (veil * lit.g - pix.g) + .5f);
                pix.b = uint8_t(pix.b + alpha * (veil * lit.b - pix.b) + .5f);
                continue;
            }
            float warmth = std::min(1.f, f.heat) * fade(1 - height * .78f);
            pix.r = uint8_t(pix.r + alpha * (155 + 78 * warmth - pix.r) + .5f);
            pix.g = uint8_t(pix.g + alpha * (162 + 11 * warmth - pix.g) + .5f);
            pix.b = uint8_t(pix.b + alpha * (172 - 59 * warmth - pix.b) + .5f);
        }
    }
}

inline void sparks(const Projection& proj, const History& h) {
    const Frame& f = proj.f;
    for (int i = 0; i <= rate * 2; ++i) {
        double born = h.time(i);
        // Seed each emission from its absolute tick. No random state to rewind.
        uint32_t seed = uint32_t(h.tick - i) + uint32_t(f.seed);
        auto random = [&]() {
            seed = seed * 747796405u + 2891336453u;
            return float((seed ^ (seed >> 16)) >> 8) * (1.f / 16777216);
        };
        float strength = fade((f.sparks - random()) * 8);
        float age = float(f.t - born), lifetime = .52f + 1.16f * random();
        if (strength == 0 || age >= lifetime) continue;
        float fuel = f.fuel(born);
        if (fuel <= 0) continue;
        Point pos{(random() - .5f) * 1.2f, 0};
        float lift = 1.15f + 1.35f * random(), drift = (random() - .5f) * .34f;
        // Once the logs have fallen, fewer flakes lift from the lower bed.
        // A tiny flake still burns brightly as it tumbles and loses heat.
        bool coals = f.score->burn[1]>0 ? born >= f.score->burn[2] : f.score->action(born).state==2;
        if (coals) {
            if (random()>.42f) continue;
            pos.y=-.25f+.13f*random();
            lift*=.57f+.27f*random();
            fuel=std::min(.86f,4.5f*fuel);
        }
        for (int j = i; j >= 0; --j) {
            float dt = j == 0 ? h.remainder : 1.f / rate;
            h.air[j].advect(pos, lift, f.turbulence, dt, h.drift[j] - (j ? h.drift[j - 1] : 0));
            pos.x += drift * dt;
            // Gravity and drag act against the upward air current.
            lift -= (1.3f * (lift - .48f) + .58f) * dt;
        }
        float power = f.opacity * fuel * strength * proj.aperture(pos.x, pos.y) * fade(6 * age) *
                      fade(1.55f * (1 - age / lifetime));
        if (power < .01f) continue;
        // Estimate the streak during a short shutter exposure from the
        // ember's current velocity. Include both the cross-draft and the
        // horizontal kick as it detaches from the coal.
        Point last = pos;
        float shutter = .016f;
        h.air[0].advect(last, lift, f.turbulence, -shutter, -shutter * f.wind(f.t) * .54f * proj.cs);
        last.x -= drift * shutter;
        Point center = proj.screen(pos), tail = proj.screen(last);
        float vx = tail.x - center.x, vy = tail.y - center.y;
        float inverse = 1 / std::max(.0001f, vx * vx + vy * vy);
        float radius = std::max(.86f, proj.unit * (.0023f + .0029f * random()));
        float spinRate = 3 + 6 * random();
        float spin = Air::wave(age * spinRate + random());
        float hot = power * (.85f + .15f * spin);
        int left = std::max(0, int(std::min(center.x, tail.x) - 4 * radius));
        int top = std::max(0, int(std::min(center.y, tail.y) - 4 * radius));
        int right = std::min(f.w, int(std::max(center.x, tail.x) + 4 * radius) + 1);
        int bottom = std::min(f.h, int(std::max(center.y, tail.y) + 4 * radius) + 1);
        for (int y = top; y < bottom; ++y)
            for (int x = left; x < right; ++x) {
                float dx = x + .5f - center.x, dy = y + .5f - center.y;
                float u = std::clamp((vx * dx + vy * dy) * inverse, 0.f, 1.f);
                dx -= u * vx;
                dy -= u * vy;
                float r2 = (dx * dx + dy * dy) / (radius * radius);
                float core = std::max(0.f, 1 - .52f * r2), halo = std::max(0.f, 1 - .0625f * r2);
                float energy = hot * (1 - .61f * u);
                float glow = .23f * halo * halo;
                auto& pix = f.pixels[y * f.w + x];
                float heat = energy * (1.52f * core + glow);
                firelight::RGB c{std::min(1.f, heat),
                    energy * ((.42f + .48f * hot) * core + .27f * glow),
                    energy * (.23f * hot * core + .06f * glow)};
                if (f.palette.amount > 0)
                    c = c.mix(f.palette.ember(heat), f.palette.amount);
                pix.r += uint8_t((255 - pix.r) * c.r);
                pix.g += uint8_t((255 - pix.g) * c.g);
                pix.b += uint8_t((255 - pix.b) * c.b);
                if (pix.a < 255) pix.a += uint8_t((255 - pix.a) * std::max({c.r, c.g, c.b}));
            }
    }
}

inline void render(const Frame& f) {
    if (f.opacity <= 0 || f.size <= 0 || (f.density <= 0 && (f.candle || f.sparks <= 0))) return;
    History h(f);
    Projection proj(f);
    if (f.density > 0) {
        auto puffs = smoke(f, h);
        scatter(proj, puffs);
    }
    if (!f.candle && f.sparks > 0) sparks(proj, h);
}
} // namespace plume
