#pragma once
#include "frame.hpp"
#include <random>

namespace scenery {

// Use the emitters in the photograph. A new exposure changes just their cores
// and scattered light, leaving the grain and ambient illumination intact.
class Scintillation {
    static constexpr float tau = 6.28318530718f;
    struct Mask { uint8_t core, bloom; };
    struct Light {
        float x, y, radius, gain;
        float r, g, b;
        float phase, beat, cycles, travel;
        float sn=0, cs=1;
        int left=0, right=0, top=0, bottom=0;
        std::vector<Mask> mask{};
    };
    int w, h;
    bool stars, closeup, city;
    float offset;
    std::vector<Light> lights;

    static bool region(int scene, float x, float y) {
        // Landmarks in a 960 x 540 reference frame, with a little clearance
        // for the bloom to stay off the rock, snow line and window glass.
        x *= 960;
        y *= 540;
        switch (scene) {
        case 1: // sky and the opening below the sandstone arch
            return y < (x<250 ? x-143 : x<694 ? .47f*x-27 : 367) ||
                   (y>252 && y<375 && x>std::max(145.f,423-.9f*y) &&
                    x<1.39f*y-12 && y<.4f*x+242);
        case 2: // the lake's snowy ridge
            return y < (x<280 ? 228 : x<615 ? 278-.19f*x : x<770 ? 367-.34f*x : .46f*x-242);
        case 3: return y < 264;
        case 4: return x>109 && x<370+.18f*y && y<395;
        case 5: // market tree, overhead garlands and roof eaves
            return (std::abs(x-711)<27+.37f*y && y<407) ||
                   (x>145 && x<217 && y<136) ||
                   (x>175 && y>148 && y<279 && (x<600 || x>801)) ||
                   (x>282 && x<574 && y>=279 && y<337) ||
                   (x>25 && x<206 && y>240 && y<240+.52f*x);
        case 7: return std::abs(x-595) < 27+.37f*y && y<460;
        case 16: // Christmas tree, mantel garland and its two trailing ends
            return (x<104+.31f*y && y<382) || (x>220 && x<748 && y>88 && y<132) ||
                   (y>=132 && y<196 && ((x>199 && x<239) || (x>713 && x<749)));
        case 49: // Behind the water tanks, including the central tower.
            return y<335 && (y>150 || (y>15 && std::abs(x-485)<29));
        case 50: // Eiffel Tower and the amber apartment and dormer windows.
            return (y>103 && y<257 && std::abs(x-480)<.13f*(y-100)+8) ||
                   (x>24 && x<59 && ((y>207 && y<268) || (y>448 && y<510))) ||
                   (x>95 && x<125 && ((y>210 && y<266) || (y>323 && y<379))) ||
                   (x>177 && x<213 && y>321 && y<345) ||
                   (x>398 && x<552 && y>324 && y<353) ||
                   (x>655 && x<682 && ((y>274 && y<301) || (y>326 && y<357)));
        default: return false;
        }
    }

    float level(Pixel p) const {
        return stars ? (p.r + 2*p.g + p.b)*.25f : (.53f*p.r + .37f*p.g + .10f*p.b);
    }

    // Each foreground lamp has a tilted filament and a much broader pool of
    // reflected colour on the needles. The last three are distant bokeh.
    void bulbs(const Pixel* src, std::minstd_rand& rng) {
        struct Bulb { int x,y; float size, angle; };
        const Bulb fixtures[] = {
            {126,70,17,-.44f}, {241,221,16,-.14f}, {343,299,16,.43f},
            {459,273,14,.04f}, {568,362,15,.27f}, {645,431,14,-.12f},
            {748,460,15,.05f}, {801,379,14,.63f}, {877,341,13,.34f},
            {827,217,10,.08f}, {859,55,6,0}, {887,98,6,0}, {843,134,6,0}
        };
        std::uniform_real_distribution<float> random(0,1);
        for (auto b : fixtures) {
            float x=b.x*w/960.f-.5f, y=b.y*h/540.f-.5f;
            float radius=std::max(.7f,b.size*w/960.f);
            // Infer the gel colour from the glass, excluding the white-hot
            // centre. Use a neutral fallback for very small thumbnail sizes.
            float r=1, g=1, blue=1;
            for (int j=std::max(0,int(y-radius)); j<h && j<=y+radius; ++j)
                for (int i=std::max(0,int(x-radius)); i<w && i<=x+radius; ++i) {
                    auto p=src[j*w+i];
                    float wt=std::max({p.r,p.g,p.b})-std::min({p.r,p.g,p.b});
                    r+=p.r*wt;
                    g+=p.g*wt;
                    blue+=p.b*wt;
                }
            float peak=std::max({r,g,blue});
            lights.push_back({x,y,radius,b.size>8 ? 1.f : .65f,r/peak,g/peak,blue/peak,
                              random(rng)*tau,random(rng)*tau,3+std::floor(random(rng)*4),
                              x/w*tau,std::sin(b.angle),std::cos(b.angle)});
        }
    }

    // Finding compact peaks against a ring of local sky or foliage eliminates
    // flat highlights, window panes and the outlines of brightly lit clouds.
    void find(const Pixel* src, int scene, std::minstd_rand& rng) {
        struct Peak { int x, y; float contrast, background; };
        std::vector<Peak> peaks;
        const float scale = w / 1920.f;
        const bool indoor = scene==4 || scene==16;
        const int reach = std::max(2, int(std::round((stars ? 4 : (indoor || scene==50) ? 11 : 7)*scale)));
        const int diag = int(reach*.707f+.5f);
        const int ring[] = {reach, -reach, reach*w, -reach*w,
                            diag*w+diag, diag*w-diag, -diag*w+diag, -diag*w-diag};
        const float threshold = stars ? std::clamp(55*scale, 13.f, 49.f) : city ? 37.f : 68.f;
        const float minimum = stars ? threshold : city ? 97.f : std::clamp(126+160*scale,135.f,218.f);
        for (int y=reach; y<h-reach; ++y) for (int x=reach; x<w-reach; ++x) {
            auto p = src + y*w + x;
            float peak = level(*p);
            if (peak < minimum || (!stars && !city && p->r < p->b) ||
                !region(scene, (x+.5f)/w, (y+.5f)/h)) continue;
            if (scene==50 && p->r < p->b+24) continue; // exclude cool roof reflections
            bool maximum = true;
            for (int i : {1, w-1, w, w+1}) {
                if (peak <= level(p[-i]) || peak < level(p[i])) {
                    maximum = false;
                    break;
                }
            }
            if (!maximum) continue;
            float bg = 0;
            int bright = 0;
            for (int i : ring) {
                float v = level(p[i]);
                bg += v/8;
                bright += v > peak - threshold*.6f;
            }
            if (peak-bg >= threshold && bright < 3)
                peaks.push_back({x, y, peak-bg, bg});
        }
        // Prefer very bright filaments over the fainter specular reflections
        // of those same lights in adjacent glass ornaments.
        auto score = [this](Peak p) { return p.contrast + (stars ? 0.f : .85f*p.background); };
        std::sort(peaks.begin(), peaks.end(), [&](Peak a, Peak b) { return score(a)>score(b); });
        const float spacing = std::max(2.8f, scale*(indoor ? 16.f : 9.f));
        std::uniform_real_distribution<float> random(0,1);
        for (auto peak : peaks) {
            if (lights.size() >= (stars || city ? 600u : indoor ? 133u : 370u)) break;
            bool near = false;
            for (const Light& l : lights) {
                float dx = l.x-peak.x, dy = l.y-peak.y;
                if (dx*dx+dy*dy < spacing*spacing) {
                    near = true;
                    break;
                }
            }
            if (near) continue;
            // A clipped bulb may have many equally bright pixels. Measure its
            // centre and apparent size from the local half-maximum footprint.
            int n = 0;
            float x = 0, y = 0;
            for (int j=-reach; j<=reach; ++j) for (int i=-reach; i<=reach; ++i) {
                if (i*i+j*j <= reach*reach &&
                    level(src[(peak.y+j)*w+peak.x+i]) >= peak.background+.55f*peak.contrast) {
                    x += i;
                    y += j;
                    ++n;
                }
            }
            if (!n) continue;
            x = peak.x + x/n;
            y = peak.y + y/n;
            float gain = std::min(1.f, peak.contrast / (stars ? 130.f : scene==50 ? 105.f : 138.f));
            float radius = std::max(.68f, std::min(std::sqrt(n*.3183f),
                                            scale*(stars ? 2.f : indoor ? 5.f : 3.f)));
            float tint = random(rng);
            float travel = (scene == 4 || scene == 7) ? y/h+.32f*x/w : x/w;
            lights.push_back({x, y, radius, gain, stars ? .71f+.26f*tint : 1.f,
                              stars ? .86f+.08f*tint : .55f, stars ? 1.f : .15f,
                              random(rng)*tau, random(rng)*tau,
                              3+std::floor(random(rng)*(stars ? 10 : 5)), travel*tau});
            if (city) {
                auto p=src[peak.y*w+peak.x];
                float peakValue=std::max({p.r,p.g,p.b});
                auto& light=lights.back();
                light.r=p.r/peakValue;
                light.g=p.g/peakValue;
                light.b=p.b/peakValue;
            }
        }
    }

    // The lamp geometry is fixed. Cache both falloff curves so the per-frame
    // pass only needs two gains per channel and readily vectorizes.
    void prepare(Light& l) const {
        float spread = closeup || city ? 4.5f : 7.f;
        float extent = l.radius*spread;
        l.left = std::max(0,int(l.x-extent));
        l.right = std::min(w,int(l.x+extent)+1);
        l.top = std::max(0,int(l.y-extent));
        l.bottom = std::min(h,int(l.y+extent)+1);
        l.mask.reserve((l.right-l.left)*(l.bottom-l.top));
        float inv = 1/l.radius;
        for (int y=l.top; y<l.bottom; ++y) for (int x=l.left; x<l.right; ++x) {
            float dx = (x-l.x)*inv, dy = (y-l.y)*inv;
            float d = dx*dx+dy*dy;
            float core = 1/(1+.28f*d*d);
            if (closeup && l.gain==1) {
                float axial = l.sn*dx+l.cs*dy;
                float e = d-.74f*axial*axial;
                core = 1/(1+1.4f*e*e);
            }
            float edge = std::max(0.f,1-d/(spread*spread));
            float bloom = edge*edge/(1+.18f*d);
            // The soft cutoff also feathers long filaments near the edge.
            core *= std::min(1.f,4*edge);
            l.mask.push_back({uint8_t(255*core+.5f),uint8_t(255*bloom+.5f)});
        }
    }

    // Nearby windows share the same layers of air. Redistribute a little
    // light across each spot like a fractional shift of the lens footprint,
    // without moving the building or switching the lamps on and off.
    void skyline(Pixel* dst, float phase, float strength) const {
        for (const auto& l : lights) {
            float u=l.x/w, v=l.y/h;
            float a=std::sin(3*phase+offset+71*u+29*v);
            float b=std::sin(5*phase-offset-133*u+94*v);
            float k=strength*l.gain;
            float flux=k*(.034f*a+.022f*b+.020f*std::sin(phase*l.cycles+l.phase));
            float drift=k*(.056f*b+.036f*std::cos(phase*7+l.beat))/l.radius;
            auto m=l.mask.data();
            for (int y=l.top; y<l.bottom; ++y) {
                for (int x=l.left; x<l.right; ++x,++m) {
                    float shift=drift*((y-l.y)+.35f*(x-l.x));
                    float delta=flux*m->bloom+shift*m->core;
                    auto adjust=[delta](float base,float tint) {
                        float weight=(delta<0 ? base : 255-base)/255.f;
                        return uint8_t(base+delta*weight*tint+.5f);
                    };
                    auto& p=dst[y*w+x];
                    p.r=adjust(p.r,l.r);
                    p.g=adjust(p.g,l.g);
                    p.b=adjust(p.b,l.b);
                }
            }
        }
    }

    float signal(const Light& l, float phase, int mode) const {
        float flutter = std::sin(phase*l.cycles+l.phase + .72f*std::sin(phase*3+l.beat));
        float shimmer = std::cos(phase*(stars ? 17 : 9)+l.beat);
        if (stars || mode == 0)
            return .69f*flutter + .31f*shimmer;
        if (mode == 1)
            return .86f*std::sin(phase*4 - l.travel*1.73f + offset) + .14f*flutter;
        // A slow variation in tempo keeps the chase in step across a whole
        // 16-second loop without repeating the same pass every few seconds.
        float chase = phase*6+.6f*std::sin(phase+offset);
        float k = .5f+.5f*std::cos(chase - l.travel*3.24f + offset);
        return 1.72f*k*k*k*k - .72f;
    }

public:
    Scintillation(const Pixel* src, int width, int height, int scene, int seed)
        : w(width), h(height), stars(scene<4), closeup(scene==6), city(scene==49 || scene==50) {
        std::minstd_rand rng(seed);
        offset = std::fmod(seed*2.399963, tau);
        if (closeup) bulbs(src,rng);
        else if ((scene>=1 && scene<=7) || scene==16 || city) find(src,scene,rng);
        for (auto& l : lights) prepare(l);
    }

    void draw(Pixel* dst, double t, float strength, int mode) const {
        if (strength<=0) return;
        float phase = tau*float(std::fmod(t,16.)/16.);
        if (city) return skyline(dst,phase,strength);
        for (const auto& l : lights) {
            float pulse = strength*l.gain*signal(l,phase,mode);
            // Dimming a filament reveals the colour of the glass. Reduce
            // complementary channels first, especially on the vintage strand.
            struct Gain { int core, bloom; };
            auto gain = [&](float color) {
                float core = pulse<0 ? (stars ? .37f : .76f-.36f*color) : closeup ? .21f : .49f;
                float bloom = pulse<0 ? .21f : (closeup ? .77f : .5f)*color;
                float amplitude = std::abs(pulse)*256;
                return Gain{int(core*amplitude+.5f),int(bloom*amplitude+.5f)};
            };
            auto r = gain(l.r), g = gain(l.g), b = gain(l.b);
            const int target = pulse<0 ? 0 : 255;
            auto m = l.mask.data();
            for (int y=l.top; y<l.bottom; ++y) {
                for (int x=l.left; x<l.right; ++x,++m) {
                    auto adjust = [&](int base, Gain k) {
                        int weight = k.core*m->core + k.bloom*m->bloom;
                        return uint8_t(base + (((target-base)*weight+32768) >> 16));
                    };
                    auto& p = dst[y*w+x];
                    p.r = adjust(p.r,r);
                    p.g = adjust(p.g,g);
                    p.b = adjust(p.b,b);
                }
            }
        }
    }
};

} // namespace scenery
