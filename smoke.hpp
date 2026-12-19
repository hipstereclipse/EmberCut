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

// Extinguishing a wick briefly replaces clean combustion with a visibly
// thicker stream. Linger is also the deadline for this short-lived puff.
inline float emission(const Frame& f, double born, float fuel) {
    if (!f.candle) return fuel;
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

inline std::vector<Puff> smoke(const Frame& f, const History& h) {
    int jets = f.candle ? 2 : 4;
    std::vector<Puff> puffs;
    puffs.reserve(h.ticks * jets * 4);
    for (int j = 0; j < jets; ++j) {
        Puff last{};
        Point prev{};
        auto source = [&](float a, float b) -> Point {
            return {f.candle ? .011f * (a + j - .5f) : .29f * (j - 1.5f) + .064f * a + .015f * b, 0};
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
            float rise = (.81f + .19f * fuel + .042f * b) * (f.candle ? 1 : 1.32f);
            // Use longer integration steps after cooling, but still apply
            // every 50 ms wind sample. Step boundaries are tied to birth.
            for (int k = i; k >= 0;) {
                int elapsed = i - k;
                int step = elapsed < 30 ? 1 : elapsed < 60 ? 2 : 4;
                int next = k - step;
                float dt = next >= 0 ? float(step) / rate : float(k) / rate + h.remainder;
                float wind = h.drift[k] - (next >= 0 ? h.drift[next] : 0);
                float swirl = f.turbulence * (.43f + 1.32f * fade(pos.y * 2.8f)) / (1 + .006f * elapsed);
                h.air[k].advect(pos, h.lift[elapsed] * rise, swirl, dt, wind, f.candle ? 1 : .47f);
                k = next;
            }
            bool snuffed = f.candle && fuel == 0;
            float radius = (snuffed ? .038f : f.candle ? .026f : .067f) * std::sqrt(1 + age * 2.3f);
            float birth = fade(age / std::min(snuffed ? .14f : .25f, .51f * f.linger));
            float decay = fade(1.45f * (1 - age / f.linger));
            float pulse = .72f + .22f * a + .16f * b;
            float depth = weight * f.density * mass * birth * decay * pulse * (f.candle ? 1.3f : .81f) /
                          (1 + .61f * age);
            if (!f.candle) {
                // Entrained air draws the column inward beneath the flue.
                // Slow and diffuse older smoke in a reservoir above the logs.
                pos.x /= std::sqrt(1 + 1.14f * pos.x * pos.x);
                if (pos.y > 1.20f) pos.y = 1.20f + (pos.y - 1.20f) / (1 + 1.54f * (pos.y - 1.20f));
                float mix = fade((pos.y - .42f) * 1.05f);
                radius = std::min(.219f, radius * (1 + .51f * mix));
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
    float unit, cs, sn;
    Projection(const Frame& f)
        : f(f), unit(f.size * (f.candle ? 1.f : 200.f / 960)), cs(f.candle ? 1.f : std::cos(f.angle)),
          sn(f.candle ? 0.f : std::sin(f.angle)) {}
    Point screen(Point p) const {
        return {f.origin.x + unit * (p.x * cs + p.y * sn), f.origin.y + unit * (p.x * sn - p.y * cs)};
    }
    float aperture(float x, float y) const {
        if (f.candle) return 1;
        float dx = std::abs(x);
        float top = f.lodge ? 1.54f : f.gothic ? 1.99f - .4f * dx - .28f * x * x : 1.78f - .41f * x * x;
        return fade(((f.lodge ? 1.13f : .99f) - dx) / .22f) * fade((top - y) / .52f);
    }
};

// Rasterize into a bounded optical-depth buffer, then sample at output
// resolution. One compositing pass independent of overlap and particle order.
inline void scatter(const Projection& proj, std::vector<Puff>& puffs) {
    const Frame& f = proj.f;
    const float step = std::max(1.f, proj.unit / (f.candle ? 118.f : 68.f));
    float left = f.w, right = 0, top = f.h, bottom = 0;
    for (auto& p : puffs) {
        p.center = proj.screen(p.center);
        p.radius = std::max(1.25f, p.radius * proj.unit);
        left = std::min(left, p.center.x - p.radius);
        right = std::max(right, p.center.x + p.radius);
        top = std::min(top, p.center.y - p.radius);
        bottom = std::max(bottom, p.center.y + p.radius);
    }
    if (left >= right || top >= bottom) return;
    int x0 = std::max(0, int(left)), y0 = std::max(0, int(top));
    int x1 = std::min(f.w, int(right) + 1), y1 = std::min(f.h, int(bottom) + 1);
    // Anchor the grid to the source. A newly arrived particle can change
    // the bounds but mustn't cause the other wisps to shimmer.
    float leftEdge = f.origin.x + step * std::floor((x0 - f.origin.x) / step);
    float topEdge = f.origin.y + step * std::floor((y0 - f.origin.y) / step);
    int w = int((x1 - leftEdge) / step) + 2, h = int((y1 - topEdge) / step) + 2;
    std::vector<float> depth(w * h);
    for (const auto& p : puffs) {
        float x = (p.center.x - leftEdge) / step, y = (p.center.y - topEdge) / step;
        float r = p.radius / step, k = 1 / (r * r);
        int l = std::max(0, int(x - r)), end = std::min(w, int(x + r) + 1);
        for (int j = std::max(0, int(y - r)); j < h && j <= y + r; ++j) {
            float m = 1 - (j - y) * (j - y) * k;
            for (int i = l; i < end; ++i) {
                float q = std::max(0.f, m - (i - x) * (i - x) * k);
                float peak = std::max(0.f, 8 * q - 7.f);
                depth[j * w + i] += (.43f * q * q * q + 1.55f * peak * peak) * p.depth;
            }
        }
    }
    for (int y = y0; y < y1; ++y) {
        float v = (y - topEdge) / step, fy = v - int(v);
        float dy = (y - f.origin.y) / proj.unit;
        for (int x = x0; x < x1; ++x) {
            float u = (x - leftEdge) / step, fx = u - int(u);
            const float* p = &depth[int(v) * w + int(u)];
            float d = (p[0] + (p[1] - p[0]) * fx) * (1 - fy) + (p[w] + (p[w + 1] - p[w]) * fx) * fy;
            if (d < .001f) continue;
            float dx = (x - f.origin.x) / proj.unit;
            float height = proj.sn * dx - proj.cs * dy;
            float gate = proj.aperture(proj.cs * dx + proj.sn * dy, height);
            // Approximate transmittance. Keep the bright part of the flame
            // visible through the wisps and warm them with indirect light.
            auto& pix = f.pixels[y * f.w + x];
            float alpha = f.opacity * gate * (d / (1 + d)) * (1 - .88f * fade((pix.r - 165) / 88.f));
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
        Point center = proj.screen(pos);
        float r = std::max(1.45f, proj.unit * (.007f + .005f * random()));
        for (int y = std::max(0, int(center.y - r * 3)); y < f.h && y <= center.y + r * 3; ++y) {
            for (int x = std::max(0, int(center.x - r * 3)); x < f.w && x <= center.x + r * 3; ++x) {
                float dx = (x - center.x) / r, dy = (y - center.y) / r;
                float rr = dx * dx + dy * dy;
                float core = std::max(0.f, 1 - 1.6f * dx * dx - .42f * dy * dy);
                float glow = std::max(0.f, 1 - .11f * rr);
                float light = power * (.16f * glow * glow + core * core);
                auto& pix = f.pixels[y * f.w + x];
                pix.r += uint8_t(light * (255 - pix.r) * .86f);
                pix.g += uint8_t(light * (255 - pix.g) * .54f);
                pix.b += uint8_t(light * (255 - pix.b) * .19f);
            }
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
