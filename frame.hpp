#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <vector>

struct Pixel { uint8_t r, g, b, a; };
struct Point { float x, y; };

namespace firelight {
constexpr double pi = 3.141592653589793;
inline float smooth(double x) {
    float v = float(std::clamp(x, 0., 1.));
    return v*v*(3-2*v);
}

struct Cue {
    double end;
    int state, motion;
    float amount;
};

struct Key { double time; float strength; };

struct Score {
    float strength = 0, gust = 0, period = 4;
    std::vector<Key> keys;
    std::vector<Cue> cues;
    double cut = -1;
    std::array<double,5> burn{};
    bool cold = false;

    const Cue& action(double t) const {
        const double loop = cues.back().end;
        double phase = std::fmod(std::max(0.,t) + 1e-6, loop);
        for (auto &cue : cues)
            if (phase < cue.end) return cue;
        return cues.front();
    }

    float draft(double seconds) const {
        float base = strength;
        if (!keys.empty()) {
            base = keys.front().strength;
            for (size_t i=1; i<keys.size() && seconds>keys[i-1].time; ++i) {
                auto &a = keys[i-1], &b = keys[i];
                base = a.strength + (b.strength-a.strength)*smooth((seconds-a.time)/(b.time-a.time));
            }
        }
        // Gusts share a clock across props. Long lulls and short squalls
        // avoid the visible repetition of a single sinusoid.
        if (gust>0) {
            double a = 2*pi*seconds/period;
            float wave = .59*std::sin(a+.76*std::sin(.297*a)) + .27*std::sin(.43*a)
                       + .14*std::sin(2.31*a+.3);
            base += gust*wave;
        }
        return std::clamp(base,-1.f,1.f);
    }
};
}

struct Frame {
    Pixel *pixels = nullptr;
    int w = 0, h = 0;
    bool candle = false, taper = false, gothic = false, lodge = false, tavern = false;
    double t = 0, seconds = 0, speed = 1;
    int seed = 1;
    float size = 0, density = 0, linger = 3.5f, turbulence = .5f, sparks = 0;
    float heat = 1, opacity = 1, angle = 0, power = 1, flicker = .5f;
    Point origin{};
    const firelight::Score *score = nullptr;

    float wind(double time) const {
        return score ? score->draft(seconds+(time-t)/speed) : 0;
    }
    float fuel(double time) const {
        using firelight::smooth;
        if (!score) return 1;
        if (candle && score->cut>=0) return smooth((score->cut-time)/.13);
        const auto &[a,b,c,d,e] = score->burn;
        if (a>0) {
            // Ignition, blaze, collapse, coals and final cooling follow
            // the same source clock as the scheduled animation plates.
            if (time<a) return smooth(time/a);
            if (time<b) return 1;
            if (time<c) return 1-.79f*smooth((time-b)/(c-b));
            if (time<d) return .21f-.09f*smooth((time-c)/(d-c));
            return score->cold ? .12f*smooth((e-time)/(e-d)) : .12f;
        }
        switch (score->action(time).state) {
            case 1: return 0;      // empty hearth
            case 2: return .15f;   // embers
            default: return 1;
        }
    }
};
