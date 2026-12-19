#pragma once
#include "frame.hpp"

namespace sky {
namespace paper {

inline float sq(float x) { return x*x; }
inline float smooth(float v) {
    v = std::clamp(v,0.f,1.f);
    return v*v*(3-2*v);
}

// Interpolating a triangular lattice leaves sharp angular folds in the
// sheet. The texture coordinates turn with the lamp, independent of time.
inline float noise(float u, float v) {
    auto hash=[](uint32_t k) {
        k=(k^(k>>15))*0x7feb352dU;
        return float(k^(k>>16))*4.656613e-10f-1;
    };
    int x=int(std::floor(u)), y=int(std::floor(v));
    float a=u-x, b=v-y;
    constexpr uint32_t dx=0x68bc21ebU, dy=0x02e5be93U;
    uint32_t k=x*dx+y*dy;
    float lo=hash(k), hi=hash(k+dx+dy);
    return a<b ? lo*(1-b)+hi*a+hash(k+dy)*(b-a) : lo*(1-a)+hi*b+hash(k+dx)*(a-b);
}

struct Lantern {
    float light, flame, lean, angle, pitch, flutter, seed, pixel;
    static constexpr float mouth=.344f, base=.597f, crown=-.57f;

    explicit Lantern(const Frame& f, float detail) {
        double t=f.t+(f.seed%4093)*.327;
        auto wave=[t](float speed) { return float(std::sin(t*speed)); };
        flame=.98f+.13f*wave(12.4f)+.09f*wave(18.2f)+.07f*wave(7.3f);
        light=(.36f+.94f*detail)*(.58f+.42f*flame+.056f*wave(3.6f));
        lean=.012f*wave(7.1f)+.009f*wave(12.4f);
        angle=.24f*wave(.51f)+.068f*wave(1.59f)+.19f;
        pitch=.33f+.033f*wave(1.62f);
        flutter=.013f*wave(2.2f);
        seed=float(f.seed%1031)*.067f;
        pixel=1/f.size;
    }

    float band(float distance, float width) const {
        float blur=.8f*pixel+.001f;
        return std::min(1.f,width/blur)*smooth(.5f+(std::max(width,blur)-std::abs(distance))/(2*blur));
    }
    static float radius(float y) {
        return .496f-.152f*smooth((y+.13f)/.695f)-.032f*smooth((-y-.31f)/.26f);
    }

    // Fiber density and panel overlaps modulate transmission. The two sides
    // of a compressed crease catch different amounts of the interior light.
    float sheet(float u, float y, float cosine) const {
        float x=.44f*(u+angle)+seed;
        float a=noise(6*x+2*y,7*y-3*x), b=noise(14*x-9*y,12*y+5*x+a), c=noise(27*x+39*y,24*y-23*x+b);
        // Fade detail below a pixel to avoid sparkling on distant lanterns.
        float scale=cosine/pixel;
        float grain=scale>75 ? noise(x*157-y*35,y*180+x*27)*smooth((scale-75)/210) : 0;
        auto fold=[](float n) { return n/(.021f+n*n); };
        float crease=.026f*fold(a)+.039f*fold(b)+.024f*fold(c);
        float panel=(u+angle+.018f*a+.006f*b+.045f*y)*.95493f;
        float joint=(panel-std::round(panel))*.48f*cosine;
        float seam=.26f*band(joint,.010f)+.20f*band(joint+.008f,.0018f);
        float hem=.34f*band(y-crown-.019f,.01f)+.35f*band(y-base+.028f,.011f);
        float folds=(crease+.04f*a+.055f*b+.077f*c)*std::min(1.f,scale/95);
        return (1+folds+.145f*grain)*(1-seam)*(1-hem);
    }

    // Look up into the wire hoop. The dark fuel pad and crossed wires sit
    // below the emitting wick, in front of the brightly lit inner wall.
    float burner(float x, float y, float radial) const {
        float z=(y-base)/pitch;
        float back=(1.3f+1.78f*(1-sq(radial/mouth)))*(1+.14f*noise(24*x+seed,13*z)
                  +.088f*noise(67*x,33*z))*(.78f-.16f*z);
        float a=angle+.51f, c=std::cos(a), s=std::sin(a);
        float wire=band(std::min(std::abs(x*c-z*s),std::abs(x*s+z*c))*pitch,.0025f);
        float pad=band(x,.056f)*band(y-base-.009f+.038f*x,.028f);
        float wick=(base-y)/(.123f*flame);
        float dx=x-lean*wick+.014f*std::sin(6*wick+flame*4)*wick;
        float fire=smooth(.53f+(y-base+.123f*flame)*45)*smooth((base-y+.02f)*72)*
                   std::exp(-sq(dx/(.046f-.042f*std::min(1.f,wick))));
        return back*(1-.955f*wire)*(1-.97f*pad)+fire*23*flame;
    }

    void expose(Pixel& p, float x, float y, float opacity) const {
        // Two overlapping volumes of scattered light, around the broad
        // diffuser and the smaller, much hotter opening.
        float d=sq(x)+sq(y-.21f), k=sq(x)+sq(y-base);
        if (d>=1.44f) return;
        float bloom=light*sq(1-d/1.44f)*(.35f/(1+3*d)+.61f/(1+42*k));
        float cover=0, energy=0;
        if (std::abs(x)<.56f+pixel && std::abs(y)<.78f+pixel) {
            float hoop=y>.40f ? std::sqrt(sq(x)+sq((y-base)/pitch)) : 2.f;
            float rim=(mouth-hoop)*pitch;
            if (rim>=0) {
                cover=1;
                energy=burner(x,y,hoop);
            } else {
                float roll=smooth((.50f-y)*2.4f);
                float w=noise(y*5+seed,x*5);
                x+=roll*(flutter+.017f*w+.004f*noise(y*23,seed+x*7));
                y+=roll*(.014f*w+.009f*noise(x*8,y*2+seed));
                float r=radius(y), end=y-std::clamp(y,crown,base);
                float distance=r-std::abs(x);
                if (end!=0)
                    distance=(r-std::sqrt(sq(x)+sq(end/pitch)))*
                             (1-(1-pitch)*smooth(std::abs(end)*20));
                cover=smooth(.5f+distance/(1.6f*pixel+.002f));
                if (cover>0) {
                    // Project the curved paper toward the viewer. Contract
                    // the depth near the lower taper where the lamp narrows.
                    float z=std::sqrt(std::max(0.f,r*r-x*x));
                    float h=y+z*pitch;
                    r=radius(h);
                    float cosine=std::min(1.f,z/r);
                    float u=std::atan2(x,z);
                    float flux=.042f+.405f/(r*r+sq(h-.49f)+.038f-2*lean*x);
                    energy=flux*(.47f+.53f*cosine)*sheet(u,h,cosine);
                }
            }
            if (std::abs(rim)<.009f+1.6f*pixel)
                energy*=1-.958f*band(rim,.0055f);
        }
        auto channel=[&](uint8_t value, float gain, float scatter) {
            float colour=value;
            if (cover>0) colour+=(255*(1-std::exp(-light*energy*gain))-value)*cover;
            colour+=(255-colour)*bloom*scatter;
            return uint8_t(std::clamp(value+(colour-value)*opacity+.5f,0.f,255.f));
        };
        p.r=channel(p.r,4.3f,1.f);
        p.g=channel(p.g,.738f,.42f);
        p.b=channel(p.b,.139f,.13f);
    }
};
} // namespace paper

inline void lantern(const Frame& f, float detail) {
    if (f.size<1 || f.opacity<=0) return;
    paper::Lantern lamp(f,detail);
    float c=std::cos(f.angle), s=std::sin(f.angle);
    float cx=f.origin.x-.21f*f.size*s, cy=f.origin.y+.21f*f.size*c;
    float radius=1.2f*f.size;
    int left=std::max(0,int(cx-radius)), right=std::min(f.w,int(cx+radius)+1);
    int top=std::max(0,int(cy-radius)), bottom=std::min(f.h,int(cy+radius)+1);
    for (int y=top;y<bottom;++y) for (int x=left;x<right;++x) {
        float dx=(x+.5f-f.origin.x)*lamp.pixel, dy=(y+.5f-f.origin.y)*lamp.pixel;
        lamp.expose(f.pixels[y*f.w+x],c*dx+s*dy,c*dy-s*dx,f.opacity);
    }
}
} // namespace sky
