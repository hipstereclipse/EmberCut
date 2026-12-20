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
struct Break { double time; int piece; float force; };

struct RGB {
    float r, g, b;
    static RGB unpack(unsigned hex) {
        return {(hex>>16 & 255)/255.f,(hex>>8 & 255)/255.f,(hex & 255)/255.f};
    }
    RGB mix(RGB next,float t) const {
        return {r+(next.r-r)*t,g+(next.g-g)*t,b+(next.b-b)*t};
    }
};

struct Palette {
    bool enabled=false, aurora=false;
    RGB edge{}, core{}, reflected{};
    float amount=0, strength=1;

    void light(double time) {
        if (!enabled) return;
        if (aurora) {
            float wave=.5+.5*std::sin(.97*time+.62*std::sin(.41*time));
            edge=edge.mix(RGB::unpack(0x007edb),wave);
            core=core.mix(RGB::unpack(0xff83f8),1-wave);
        }
        reflected=edge.mix(core,.57f);
        // The heat of the wood and the height of the flame vary independently.
        // Each emitter already scales its own light as it cools.
        amount=strength;
    }
    // Accumulate transparent outer gas and thin, brighter fronts before
    // applying a soft shoulder. Only hot overlapping fronts approach white.
    RGB radiance(float gas,float front,float thermal) const {
        auto expose=[&](float a,float b) {
            float v=gas*a*a+front*b*b+thermal;
            return 1.f-1.f/(1.f+v+.41f*v*v);
        };
        return {expose(edge.r,core.r),expose(edge.g,core.g),expose(edge.b,core.b)};
    }
    // A cooler rim gives way to the flame's inner color. Only the hottest
    // cores emit enough broad-spectrum light to approach white.
    RGB ember(float heat) const {
        float hot=heat*heat;
        return radiance(1.16f*heat+.37f*hot,1.48f*hot,.021f*hot*hot);
    }
    RGB bounce(float green,float blue) const {
        RGB ambient{.16f+.48f*reflected.r,.1f+.50f*reflected.g,.06f+.51f*reflected.b};
        return RGB{1,green,blue}.mix(ambient,amount);
    }
};

struct Score {
    float strength = 0, gust = 0, period = 4;
    std::vector<Key> keys;
    std::vector<Cue> cues;
    double cut = -1;
    std::array<double,5> burn{};
    double smolder = 0;
    std::vector<Break> breaks;
    bool cold = false;

    float ignition(double t) const {
        return burn[0]>0 ? smooth((t-smolder)/(burn[0]-smolder)) : 1.f;
    }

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
    // Measured on the 960-square fire plate, before rotation or scaling.
    struct Surround { float lintel, jamb, sheen; } surround{};
    bool playback = false;
    double t = 0, seconds = 0, speed = 1;
    int seed = 1, smokeStyle = 0;
    float size = 0, density = 0, linger = 3.5f, turbulence = .5f, sparks = 0;
    float heat = 1, opacity = 1, angle = 0, skew = 0, power = 1, flicker = .5f, emberGlow = 1;
    Point origin{};
    const firelight::Score *score = nullptr;
    firelight::Palette palette;

    float wind(double time) const {
        return score ? score->draft(seconds+(time-t)/speed) : 0;
    }
    float fuel(double time) const {
        using firelight::smooth;
        if (!score) return 1;
        if (candle && score->cut>=0) return smooth((score->cut-time)/.13);
        const auto &[a,b,c,d,e] = score->burn;
        if (b>0) {
            // Ignition, blaze, collapse, coals and final cooling follow
            // the same source clock as the scheduled animation plates.
            if (a>0 && time<a) return score->ignition(time);
            if (time<b) return 1;
            if (time<c) return 1-.79f*smooth((time-b)/(c-b));
            if (time<d) return .21f-.09f*smooth((time-c)/(d-c));
            return .12f-(score->cold?.12f:.03f)*smooth((time-d)/(e-d));
        }
        switch (score->action(time).state) {
            case 1: return 0;      // empty hearth
            case 2: return .15f;   // embers
            default: return 1;
        }
    }
};
