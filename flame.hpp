// Local flame radiance and cross-draft response on a composited RGBA plate.
#pragma once
#include "frame.hpp"
#include <algorithm>
#include <cmath>
#include <vector>

namespace flame {
inline float square(float x) { return x*x; }
inline float ramp(float a, float b, float x) {
    float u = std::clamp((x-a)/(b-a), 0.f, 1.f);
    return u*u*(3-2*u);
}

// Coordinates across the flame and upwards, relative to its attachment point.
struct Axes {
    float c, s;
    explicit Axes(float angle) : c(std::cos(angle)), s(std::sin(angle)) {}
    Point local(float x, float y) const { return {x*c+y*s, x*s-y*c}; }
};

struct Bounds {
    int left, top, right, bottom;
    Bounds(const Frame& f, Axes axes, float radius, float low, float high) {
        float y = .5f*(high+low), dy = .5f*(high-low);
        float x0 = f.origin.x+y*axes.s, y0 = f.origin.y-y*axes.c;
        float rx = radius*std::abs(axes.c)+dy*std::abs(axes.s);
        float ry = radius*std::abs(axes.s)+dy*std::abs(axes.c);
        left = std::max(0, int(x0-rx)-2);
        top = std::max(0, int(y0-ry)-2);
        right = std::min(f.w, int(x0+rx)+3);
        bottom = std::min(f.h, int(y0+ry)+3);
    }
};

// Integrate an emitting shell along the line of sight. Cool fuel vapour
// leaves a dark hollow at the wick, surrounded by a thin blue reaction zone.
struct Candle {
    float height, radius, bend, gust, phase, wave, gain, softness;
    struct Light { float r, g, b; };
    Light sample(float x, float y) const {
        float h = y/height+.068f;
        if (h<-.55f || h>1.26f) return {};
        float u = std::clamp(h, 0.f, 1.f);
        float centre = u*u*(bend + wave*std::sin(phase-7*u)) + u*gust;
        float dx = std::abs(x-centre)/radius;
        if (dx>3.65f) return {};
        float halo = .305f*std::exp(-square(dx*.66f)-square((h-.39f)*2.5f));
        if (dx>1.85f || h<-.075f || h>1.15f)
            return {halo*gain,.43f*halo*gain,.09f*halo*gain};
        // A rounded foot joins an elongated diffusion flame. The upper
        // edge is thinner and less luminous as the remaining soot burns off.
        float foot = 1-square(std::max(0.f, 1-h/.213f));
        float r = std::sqrt(std::max(0.f, foot)) * std::pow(1-u, .81f);
        float edge = r-dx-std::max(0.f,h-1)*2.1f;
        float chord = std::sqrt(std::max(0.f, r*r-dx*dx));
        float mask = ramp(-softness,softness,edge) * ramp(-.012f,.035f,h) * ramp(1.04f,.96f,h);
        float core = std::sqrt(std::max(0.f, square(r*.84f*ramp(.315f,.095f,h))-dx*dx));
        float path = std::max(0.f,chord-core);
        float blue = mask*(.14f+1.8f*path)*ramp(.234f,.092f,h-.02f*dx);
        float soot = mask*(.135f+path)*ramp(.092f,.275f,h+.062f*dx);
        float hot = ramp(.04f,.47f,chord)*ramp(.155f,.38f,h)*ramp(.95f,.58f,h);
        // Local lens scatter softens the rim. Broader spill and reflected
        // illumination on the wax, metal and room are handled separately.
        float glow = halo+.245f*std::exp(-square(std::min(0.f,edge)*3.7f))*ramp(.08f,.28f,h)*ramp(1.08f,.71f,h);
        float wick = .74f*std::exp(-square(x/(radius*.21f))-square((y+1.5f)/(height*.046f)));
        auto expose = [this](float energy){ return 1-std::exp(-gain*energy); };
        return {expose(7.3f*soot + .30f*blue + glow + wick),
                expose((2.55f+1.65f*hot)*soot + .59f*blue + .43f*glow + .18f*wick),
                expose((.34f+1.78f*hot)*soot + 1.51f*blue + .09f*glow)};
    }
};

inline void candle(const Frame& f) {
    // The base follows the current draft. The tip carries the earlier draft
    // from when that packet of gas left the wick.
    float sideways = std::cos(f.angle);
    float wind = sideways*(.58f*f.wind(f.t)+.42f*f.wind(f.t-.055));
    float tip = sideways*(.6f*f.wind(f.t-.10)+.4f*f.wind(f.t-.16));
    double t = f.t + (f.seed%10007)*.2017;
    auto wave = [t](double speed){ return float(std::sin(t*speed)); };
    float sway = f.flicker*(.076f*wave(5.1)+.047f*wave(9.31)+.029f*wave(16.7));
    float tilt = std::atan(.78f*wind+sway);
    Axes axes(f.angle+tilt);
    float hot = std::sqrt(f.heat);
    float height = f.size*(f.taper ? .198f : .221f)*(.33f+.67f*hot) *
                   (1-.12f*wind*wind+f.flicker*(.055f*wave(7.3)+.038f*wave(19.65)));
    float radius = f.size*(f.taper ? .039f : .044f)*(.37f+.63f*hot);
    // Supersample only where a few screen pixels span the bright interior.
    int n = radius<2 ? 4 : radius<4 ? 2 : 1;
    Candle profile{height, radius, height*(.32f*tip-.108f*wind+sway),
                   -.054f*height*wind, float(std::remainder(t*15.76,6.283185307)),
                   height*(.018f*f.flicker+.042f*f.turbulence)*(.45f+std::abs(wind)),
                   std::min(1.5f,hot)*ramp(0,.18f,f.heat),
                   std::min(.6f,.074f+.55f/(radius*n))};
    Bounds box(f,axes,4.25f*radius,-.62f*height,1.20f*height);
    float amount = f.opacity/(n*n);
    for (int y=box.top;y<box.bottom;++y) {
        for (int x=box.left;x<box.right;++x) {
            Candle::Light light{};
            for (int j=0;j<n;++j) for (int i=0;i<n;++i) {
                Point p = axes.local(x-f.origin.x+(i+.5f)/n,y-f.origin.y+(j+.5f)/n);
                auto l = profile.sample(p.x,p.y);
                light.r+=l.r; light.g+=l.g; light.b+=l.b;
            }
            Pixel& dst = f.pixels[y*f.w+x];
            auto add = [amount](float base,float l){return uint8_t(base+(255-base)*amount*l+.5f);};
            dst.r=add(dst.r,light.r); dst.g=add(dst.g,light.g); dst.b=add(dst.b,light.b);
        }
    }
}

struct Plate {
    Bounds bounds;
    int stride;
    std::vector<Pixel> source;
    Plate(const Frame& f, Bounds b) : bounds(b), stride(b.right-b.left), source(stride*(b.bottom-b.top)) {
        for(int y=b.top;y<b.bottom;++y)
            std::copy_n(f.pixels+y*f.w+b.left,stride,source.data()+(y-b.top)*stride);
    }
    // Keep fractional motion even on a small preview or a rotated prop.
    Pixel sample(float x,float y) const {
        int i=int(x), j=int(y);
        const Pixel* p=source.data()+(j-bounds.top)*stride+i-bounds.left;
        float a=x-i, b=y-j;
        if (b==0) {
            auto lerp=[a](float v,float u){return uint8_t(v+(u-v)*a+.5f);};
            return {lerp(p->r,p[1].r),lerp(p->g,p[1].g),lerp(p->b,p[1].b),255};
        }
        auto mix=[a,b](float v,float u,float w,float z) {
            return uint8_t((1-b)*(v+(u-v)*a)+b*(w+(z-w)*a)+.5f);
        };
        return {mix(p[0].r,p[1].r,p[stride].r,p[stride+1].r),
                mix(p[0].g,p[1].g,p[stride].g,p[stride+1].g),
                mix(p[0].b,p[1].b,p[stride].b,p[stride+1].b),255};
    }
};

inline void hearth(const Frame& f) {
    // Preserve the filmed grate. Its foreground tracery and flame cannot
    // be separated reliably within one plate.
    if (f.tavern) return;
    Axes axes(f.angle);
    float scale=f.size/960;
    float radius=f.lodge?217.f:f.gothic?166.f:185.f;
    float low=f.lodge?62.f:46.f, high=f.lodge?307.f:296.f;
    Bounds b(f,axes,radius*scale,low*scale,high*scale);
    if (b.right<=b.left+1 || b.bottom<=b.top+1) return;

    // Draft is carried upwards with the plume. Sample history just once
    // per band and interpolate continuously between neighbouring bands.
    constexpr int bands=16;
    float drift[bands+1];
    double t = f.t + (f.seed%10007)*.157;
    float current=f.wind(f.t);
    bool moving=false;
    for (int i=0;i<=bands;++i) {
        float age=.43f*i/bands;
        float flow=.36f*f.wind(f.t-age)+.44f*f.wind(f.t-age*.52f)+.20f*current;
        float eddy=.062f*std::sin(11.1*t-15*age)+.034f*std::sin(16.7*t-39*age);
        drift[i]=axes.c*.47f*flow+eddy*f.turbulence;
        moving |= drift[i]!=0;
    }
    if ((!moving && f.power==1) || f.heat<=.05f) return;
    Plate plate(f,b);
    // Do the common upright case once per scanline. The same transform is
    // evaluated in local coordinates for a rotated fireplace.
    struct Section { float shift, lift, light, finial; };
    auto section=[&](float rise) {
        float h=std::clamp((rise-low)/(high-low),0.f,1.f);
        float band=std::min(bands-.001f,bands*h);
        int i=int(band);
        return Section{
            (drift[i]+(drift[i+1]-drift[i])*(band-i))*ramp(0,.75f,h)*ramp(1,.8f,h),
            .54f*(1-f.power)*(rise-low)*(1-h),
            (f.power-1)*.58f*ramp(0,.21f,h)*ramp(1,.8f,h),
            f.gothic ? ramp(132,80,rise) : 0
        };
    };
    float strength=f.opacity*ramp(.05f,.225f,f.heat);
    bool upright=f.angle==0;
    for(int y=b.top;y<b.bottom;++y) {
        Section row=section((f.origin.y-y-.5f)/scale);
        for(int x=b.left;x<b.right;++x) {
            Point p=axes.local((x+.5f-f.origin.x)/scale,(y+.5f-f.origin.y)/scale);
            if (p.y<=low || p.y>=high || std::abs(p.x)>=radius) continue;
            Section v=upright ? row : section(p.y);
            float side=p.x/radius;
            float clearance=1-ramp(.53f,.66f,std::abs(side))*v.finial;
            float shift=v.shift*clearance;
            // A bounded shear pins both jambs without mirroring the
            // texture or smearing the outer pixels into a strong draft.
            float dx=radius*shift*(side*side-1)/(1-shift*side);
            float dy=v.lift*(1-side*side)*clearance;
            float sx=x+scale*(dx*axes.c+dy*axes.s);
            float sy=y+scale*(dx*axes.s-dy*axes.c);
            if (sx<b.left || sy<b.top || sx>=b.right-1 || sy>=b.bottom-1) continue;
            Pixel& dst=f.pixels[y*f.w+x];
            Pixel src=plate.sample(sx,sy);
            if (strength==1 && v.light==0) {
                dst={src.r,src.g,src.b,dst.a};
                continue;
            }
            float light=v.light*(1-side*side)*clearance;
            auto shade=[strength,light](float a,float b,float response){
                float value=b+light*response*b;
                return uint8_t(std::clamp(a+strength*(value-a),0.f,255.f)+.5f);
            };
            dst.r=shade(dst.r,src.r,.43f);
            dst.g=shade(dst.g,src.g,.84f);
            dst.b=shade(dst.b,src.b,1.31f);
        }
    }
}

inline void render(const Frame& f) {
    if (f.opacity<=0 || f.heat<=0 || f.size<1) return;
    if (f.candle) candle(f);
    else hearth(f);
}
} // namespace flame
