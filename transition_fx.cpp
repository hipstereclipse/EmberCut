// FFmpeg feeds each join as two time-aligned pictures, outgoing above incoming.
// The filter has no history. The same frame can be rendered after any seek.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#ifdef _WIN32
#include "windows/keep_filter.hpp"
#endif
#include <new>
#include <sstream>
#include <string>
#include <vector>

namespace {
enum Style { Dissolve, Dip, Burn, Luma, Focus, Whip, Zoom, Push, Wipe, Iris, Prism, Ripple };
enum Curve { Smooth, Linear, EaseIn, EaseOut };
enum Direction { Left, Right, Up, Down };

float unit(float x) { return std::clamp(x,0.f,1.f); }
float smooth(float x) { x=unit(x); return x*x*(3-2*x); }
float square(float x) { return x*x; }

struct Pixel { uint8_t r, g, b, a; };

// Work in linear light and premultiply coverage before filtering. In particular,
// V2's clear margins must not inject black or hidden RGB into the visible shot.
struct Color {
    float r,g,b,a;
    Color operator+(Color c) const { return {r+c.r,g+c.g,b+c.b,a+c.a}; }
    Color operator-(Color c) const { return {r-c.r,g-c.g,b-c.b,a-c.a}; }
    Color operator*(float k) const { return {r*k,g*k,b*k,a*k}; }
};
Color mix(Color a, Color b, float q) { return a+(b-a)*q; }

const struct Transfer {
    float linear[256];
    uint8_t display[8193];
    Transfer() {
        for (int i=0; i<256; ++i) {
            double v=i/255.;
            linear[i]=v<=.04045 ? v/12.92 : std::pow((v+.055)/1.055,2.4);
        }
        for (int i=0; i<=8192; ++i) {
            double v=i/8192.;
            display[i]=uint8_t(.5+255*(v<=.0031308 ? 12.92*v : 1.055*std::pow(v,1/2.4)-.055));
        }
    }
} transfer;

Color decode(Pixel p) {
    float a=p.a/255.f;
    return {transfer.linear[p.r]*a,transfer.linear[p.g]*a,transfer.linear[p.b]*a,a};
}
Pixel encode(Color c) {
    if (c.a<.5f/255) return {};
    float k=8192.f/c.a;
    auto channel=[k](float v){ return transfer.display[std::clamp(int(v*k+.5f),0,8192)]; };
    return {channel(c.r),channel(c.g),channel(c.b),uint8_t(unit(c.a)*255+.5f)};
}
Color glow(Color c, float r, float g, float b) {
    return {c.r+(c.a-c.r)*r,c.g+(c.a-c.g)*g,c.b+(c.a-c.b)*b,c.a};
}

template<class Fetch>
Color sample(int w, int h, float x, float y, Fetch pixel) {
    x=std::clamp(x,0.f,float(w-1));
    y=std::clamp(y,0.f,float(h-1));
    int i=int(x), j=int(y), u=std::min(w-1,i+1), v=std::min(h-1,j+1);
    return mix(mix(pixel(j*w+i),pixel(j*w+u),x-i),
               mix(pixel(v*w+i),pixel(v*w+u),x-i),y-j);
}

struct Image {
    int w, h;
    std::vector<Color> pixels;
    Image(int width, int height) : w(width),h(height),pixels(w*h) {}

    Color at(float x, float y) const {
        return sample(w,h,x,y,[&](int i){return pixels[i];});
    }
};

struct Filter {
    int w, h, style=Dissolve, curve=Smooth, dir=Left;
    double offset=0, duration=1;
    std::string params;
    Filter(int width, int height) : w(width), h(height) {}

    void configure(const char *values) {
        params=values?values:"";
        std::string fields=params;
        std::replace(fields.begin(),fields.end(),'_',' ');
        std::istringstream in(fields);
        if (!(in>>style>>curve>>dir>>offset>>duration) || style<0 || style>Ripple ||
            curve<0 || curve>EaseOut || dir<0 || dir>Down || !std::isfinite(offset) ||
            !std::isfinite(duration) || duration<=0) {
            style=Dissolve; curve=Smooth; dir=Left; offset=0; duration=1;
        }
    }

    // Integrate the shutter over a continuous strip of both pictures. A running
    // integral gives the same cost for a one-pixel push and a long whip blur.
    void pan(const Pixel *a, const Pixel *b, Pixel *out, float p) const {
        bool vertical=dir==Up || dir==Down, reverse=dir==Right || dir==Down;
        int n=vertical?h:w, lines=vertical?w:h, step=vertical?w:1;
        if (reverse) step=-step;
        float shift=p*n, width=1;
        if (style==Whip) {
            shift=smooth(p)*n;
            width+=.18f*n*square(4*p*(1-p));
        }
        // The exposure must not reach outside the two source frames.
        float half=std::min(width*.5f,.5f+std::min(shift,n-shift));
        std::vector<Color> sums(4*(2*n+1));
        #pragma omp parallel for num_threads(4) if(w*h>100000)
        for (int block=0; block<4; ++block) {
            auto prefix=sums.data()+block*(2*n+1);
            for (int j=block*lines/4; j<(block+1)*lines/4; ++j) {
                int start=j*(vertical?1:w)+(reverse?(1-n)*step:0);
                for (int i=0; i<n; ++i)
                    prefix[i+1]=prefix[i]+decode(a[start+step*i]);
                for (int i=0; i<n; ++i)
                    prefix[n+i+1]=prefix[n+i]+decode(b[start+step*i]);
                auto integral=[&](float x) {
                    x=std::clamp(x,0.f,float(2*n));
                    int i=std::min(int(x),2*n-1);
                    return mix(prefix[i],prefix[i+1],x-i);
                };
                for (int i=0; i<n; ++i) {
                    float x=i+.5f+shift;
                    out[start+step*i]=encode((integral(x+half)-integral(x-half))*(.5f/half));
                }
            }
        }
    }

    // Filter at two neighboring resolutions to keep the blur radius continuous.
    // Pre-integration avoids separate ghosts even on a fast radial move at UHD.
    void lens(const Pixel *a, const Pixel *b, Pixel *out, float p) const {
        float strength=square(4*p*(1-p)), q=smooth((p-.25f)*2);
        float radius=1+strength*std::min(w,h)*(style==Focus?.028f:.009f);
        int step=1;
        while (2*step<radius) step*=2;
        float fraction=smooth(radius/step-1);
        Image fine((w+step-1)/step,(h+step-1)/step);
        Image coarse((fine.w+1)/2,(fine.h+1)/2);
        #pragma omp parallel for num_threads(4) if(w*h>100000)
        for (int y=0; y<fine.h; ++y) for (int x=0; x<fine.w; ++x) {
            int right=std::min(w,(x+1)*step), bottom=std::min(h,(y+1)*step);
            Color sum{};
            for (int j=y*step; j<bottom; ++j) for (int i=x*step; i<right; ++i)
                sum=sum+mix(decode(a[j*w+i]),decode(b[j*w+i]),q);
            fine.pixels[y*fine.w+x]=sum*(1.f/((right-x*step)*(bottom-y*step)));
        }
        for (int y=0; y<coarse.h; ++y) for (int x=0; x<coarse.w; ++x)
            coarse.pixels[y*coarse.w+x]=fine.at(2*x+.5f,2*y+.5f);
        if (style==Focus) {
            // Interpolate the independently reconstructed levels so the
            // slow rack never jumps in sharpness as the grid size changes.
            float scale=1-.026f*strength;
            #pragma omp parallel for num_threads(4) if(w*h>100000)
            for (int y=0; y<h; ++y) for (int x=0; x<w; ++x) {
                float u=(w*.5f+(x+.5f-w*.5f)*scale)/step;
                float v=(h*.5f+(y+.5f-h*.5f)*scale)/step;
                out[y*w+x]=encode(mix(fine.at(u-.5f,v-.5f),coarse.at(u*.5f-.5f,v*.5f-.5f),fraction));
            }
            return;
        }
        // Integrate on the filtered lattice, much smaller during a fast move.
        #pragma omp parallel for num_threads(4) if(fine.w*fine.h>100000)
        for (int y=0; y<fine.h; ++y) for (int x=0; x<fine.w; ++x) {
            Color &v=fine.pixels[y*fine.w+x];
            v=mix(v,coarse.at(x*.5f-.25f,y*.5f-.25f),fraction);
        }
        Image blurred(step>1?fine.w:0,step>1?fine.h:0);
        constexpr int taps=7;
        #pragma omp parallel for num_threads(4) if(fine.w*fine.h>100000)
        for (int y=0; y<fine.h; ++y) for (int x=0; x<fine.w; ++x) {
            Color sum{};
            for (int i=0; i<taps; ++i) {
                float scale=1-strength*(.147f+.016f*i);
                float u=w*.5f/step+(x+.5f-w*.5f/step)*scale;
                float v=h*.5f/step+(y+.5f-h*.5f/step)*scale;
                sum=sum+fine.at(u-.5f,v-.5f);
            }
            if (step==1) out[y*w+x]=encode(sum*(1.f/taps));
            else blurred.pixels[y*fine.w+x]=sum*(1.f/taps);
        }
        if (step==1) return;
        #pragma omp parallel for num_threads(4) if(w*h>100000)
        for (int y=0; y<h; ++y) for (int x=0; x<w; ++x)
            out[y*w+x]=encode(blurred.at((x+.5f)/step-.5f,(y+.5f)/step-.5f));
    }

    void render(const Pixel *a, Pixel *out, double t) const {
        const Pixel *b=a+w*h;
        float p=unit(float((t+offset)/duration));
        if (p==0 || p==1) {
            std::memcpy(out,p==0?a:b,w*h*sizeof(Pixel));
            return;
        }
        if (curve==Smooth) p=smooth(p);
        if (curve==EaseIn) p=p*p;
        if (curve==EaseOut) p=p*(2-p);
        if (style==Whip || style==Push) return pan(a,b,out,p);
        if (style==Focus || style==Zoom) return lens(a,b,out,p);

        const float invRadius=2.f/std::hypot(float(w),float(h));
        const bool vertical=dir==Up || dir==Down;
        const float dx=dir==Left?-1.f:dir==Right?1.f:0.f, dy=dir==Up?-1.f:dir==Down?1.f:0.f;
        #pragma omp parallel for num_threads(4) if(w*h>100000)
        for (int y=0; y<h; ++y) for (int x=0; x<w; ++x) {
            int i=y*w+x;
            float rx=x+.5f-w*.5f, ry=y+.5f-h*.5f;
            float u=.5f+dx*rx/w+dy*ry/h, v=vertical?rx/w:ry/h;
            auto join=[&](float k){ return mix(decode(a[i]),decode(b[i]),k); };
            auto refract=[&](float x1, float y1, float q) {
                return sample(w,h,x1,y1,[&](int j){return mix(decode(a[j]),decode(b[j]),q);});
            };
            Color c;
            switch (style) {
            case Dip:
                c=join(smooth((p-.4f)*5));
                c={c.r*square(2*p-1),c.g*square(2*p-1),c.b*square(2*p-1),c.a};
                break;
            case Burn: {
                // A broad amber leak followed by a hotter rolling edge.
                float d=1.66f*p-.33f-u+.18f*v+.047f*std::sin(7*v+6*p)+.026f*std::sin(16*v-8*p);
                float warm=smooth(1-std::abs(d-.06f)*2.2f)*4*p*(1-p);
                float hot=smooth(1-std::abs(d)*5.8f)*(.81f+.15f*std::cos(11*v+p*7));
                c=glow(join(smooth(.5f+d*3.1f)),warm*.5f,warm*.085f,warm*.019f);
                c=glow(c,hot,hot*.67f,hot*.23f);
                break;
            }
            case Luma: {
                auto light=[](Pixel z){return (.2126f*z.r+.7152f*z.g+.0722f*z.b)*z.a/(255*255);};
                float order=.8f*(1-light(b[i]))+.2f*light(a[i]);
                c=join(smooth((1.48f*p-order)/.48f));
                break;
            }
            case Wipe:
                c=join(smooth((1.26f*p-u)/.26f));
                break;
            case Iris: {
                float d=1.34f*p-.17f-invRadius*std::sqrt(rx*rx+ry*ry);
                float edge=.13f*smooth(1-std::abs(d)*7);
                c=glow(join(smooth(.5f+d/.34f)),edge,.83f*edge,.7f*edge);
                break;
            }
            case Prism: {
                float d=1.72f*p-.36f-u+.19f*v;
                if (std::abs(d)>.235f) { out[i]=d>0?b[i]:a[i]; continue; }
                float band=smooth(1-std::abs(d)/.235f), q=smooth(.5f+d*4.8f);
                float bend=.055f*band*std::sin(d*21)*std::min(w,h);
                auto tap=[&](float k){return refract(x+dx*k,y+dy*k,q);};
                c=tap(bend);
                float split=.013f*band*std::min(w,h);
                Color red=tap(bend+split), blue=tap(bend-split);
                c.r=red.a ? red.r*c.a/red.a : c.r;
                c.b=blue.a ? blue.b*c.a/blue.a : c.b;
                float rim=.09f*band*square(std::cos(34*d));
                c=glow(c,.75f*rim,.91f*rim,rim);
                break;
            }
            case Ripple: {
                float d=1.48f*p-.24f-invRadius*std::sqrt(rx*rx+ry*ry);
                if (std::abs(d)>.23f) { out[i]=d>0?b[i]:a[i]; continue; }
                float band=smooth(1-std::abs(d)/.23f);
                float bend=.047f*std::sin(63*d)*band;
                float sparkle=.064f*band*square(std::cos(63*d));
                c=glow(refract(x-rx*bend,y-ry*bend,smooth(.5f+d*6)),.6f*sparkle,.9f*sparkle,sparkle);
                break;
            }
            default: c=join(p);
            }
            out[i]=encode(c);
        }
    }
};
}

// Minimal frei0r v1 ABI, as in scenery.cpp. FFmpeg crops off the lower half.
extern "C" {
struct PluginInfo {
    const char *name, *author;
    int type, model, api, major, minor, count;
    const char *description;
};
struct ParamInfo { const char *name; int type; const char *description; };
int f0r_init() {
#ifdef _WIN32
    return keep_filter_loaded();
#else
    return 1;
#endif
}
void f0r_deinit() {}
void f0r_get_plugin_info(PluginInfo *info) {
    *info={"Transitions","Embercut",0,1,1,1,0,1,"Video transitions"};
}
void f0r_get_param_info(ParamInfo *info, int) { *info={"Join",4,"Style and timing"}; }
void *f0r_construct(unsigned w, unsigned h) {
    if (!w || w>16384 || !h || h>32768 || h%2) return nullptr;
    return new (std::nothrow) Filter(w,h/2);
}
void f0r_destruct(void *ptr) { delete static_cast<Filter*>(ptr); }
void f0r_set_param_value(void *ptr, void *param, int) {
    try { static_cast<Filter*>(ptr)->configure(*static_cast<char**>(param)); }
    catch (...) { static_cast<Filter*>(ptr)->style=Dissolve; }
}
void f0r_get_param_value(void *ptr, void *param, int) {
    *static_cast<char**>(param)=static_cast<Filter*>(ptr)->params.data();
}
void f0r_update(void *ptr, double time, const uint32_t *src, uint32_t *dst) {
    auto &fx=*static_cast<Filter*>(ptr);
    int size=fx.w*fx.h;
    try { fx.render(reinterpret_cast<const Pixel*>(src),reinterpret_cast<Pixel*>(dst),time); }
    catch (...) { std::memcpy(dst,src,sizeof(Pixel)*size); }
    std::memcpy(dst+size,src+size,sizeof(Pixel)*size);
}
}
