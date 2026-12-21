#pragma once
#include "frame.hpp"
#include "glazing.hpp"
#include "window_aurora.hpp"
#include <random>

namespace scenery {
namespace air {
constexpr float tau = 6.28318530718f;
inline float cycle(float u) { return u - std::floor(u); }
inline float sq(float x) { return x*x; }
inline float ease(float x) { return firelight::smooth(x); }
inline float mix(float a, float b, float u) { return a+(b-a)*u; }
inline uint8_t byte(float x) { return uint8_t(std::clamp(x+.5f,0.f,255.f)); }
inline void tint(Pixel& p, float a, float r, float g, float b) {
    p.r=byte(mix(p.r,r,a)); p.g=byte(mix(p.g,g,a)); p.b=byte(mix(p.b,b,a));
}
struct Particle { float x,y,z,phase,speed,size; };

// The same coordinates are used at every resolution. Indoor precipitation
// lives behind the glass, including behind the foreground furniture.
class Weather {
    int w,h,scene,variation;
    Aperture box{};
    std::vector<int> edges;
    std::vector<uint8_t> window;
    std::array<float,64*64> noise;
    float sample(float x,float y) const {
        int i=int(std::floor(x)), j=int(std::floor(y));
        float u=ease(x-i),v=ease(y-j);
        auto at=[&](int a,int b){ return noise[(a&63)+64*(b&63)]; };
        return mix(mix(at(i,j),at(i+1,j),u),mix(at(i,j+1),at(i+1,j+1),u),v);
    }
public:
    std::vector<Particle> motes;
    Weather(const Pixel* src,int width,int height,int id,int seed)
        : w(width), h(height), scene(id), variation(seed) {
        std::minstd_rand rng(1789+seed*37+scene);
        auto unit=[&](){return std::generate_canonical<float,23>(rng);};
        for(auto& p:noise) p=unit()-.5f;
        for(int i=0;i<5800;++i) motes.push_back({unit(),unit(),sq(unit()),unit(),unit(),unit()});
        if(hasWindows(scene)) {
            box=bounds(id,w,h);
            glassMask(window,box,src,w,h,id);
            for(int y=box.top;y<box.top+box.height;++y)
                for(int i=y*w+box.left;i<y*w+box.left+box.width;++i)
                    if(window[i] && window[i]<255) edges.push_back(i);
        }
    }

    Aperture aperture() const { return box; }
    const std::vector<uint8_t>& mask() const { return window; }

    void softenEdges(const Pixel* src,Pixel* dst) const {
        for(int i:edges) {
            auto& p=src[i];
            tint(dst[i],1-window[i]/255.f,p.r,p.g,p.b);
        }
    }

    void northernLights(Pixel* dst,float t,int palette,float strength,
                        const float* colors=nullptr) const {
        if(!box.width) return;
        northern::Aurora sky(palette,strength,variation,t,colors);
        if(!sky.active()) return;
        sky.mask(dst+box.top*w+box.left,w,box.width,box.height);
        for(int y=0;y<box.height;++y) {
            float v=(y+.5f)/box.height;
            if(v>=.54f) break;
            for(int x=0;x<box.width;++x) {
                int i=(box.top+y)*w+box.left+x;
                if(window[i]) sky.illuminate(dst[i],(x+.5f)/box.width,v);
            }
        }
    }

    // Two advecting fields crossfade at the ends of their lifetimes, so the
    // wisps keep travelling in one direction across the loop seam.
    void mist(Pixel* dst,float t,float amount,bool local) const {
        if(amount<=0) return;
        constexpr int nx=180,ny=102;
        std::array<float,(nx+1)*(ny+1)> grid;
        float rate=local && scene==14 ? 8.f : 2.1f;
        float blend=sq(std::sin(t*tau*.5f)), other=cycle(t+.5f);
        for(int j=0;j<=ny;++j) for(int i=0;i<=nx;++i) {
            float u=float(i)/nx, v=float(j)/ny;
            float x=u*6, y=v*11;
            if(local && scene==14) y+=x*1.05f;
            auto layer=[&](float a,float offset) {
                float s=x-rate*a+offset, q=y+.55f*a+offset;
                float n=sample(s,q);
                return .56f*n+.28f*sample(s*2.9f,q*2.5f+n)+.16f*sample(s*6.3f,q*5.6f);
            };
            float d=mix(layer(other,17),layer(t,0),blend);
            float weight=.69f-.43f*sq(v-.45f);
            if(local) {
                if(scene==8) {
                    float ridge=.34f+.32f*u;
                    weight=.51f*ease(1-std::abs(v-ridge)*3.9f);
                } else if(scene==10) {
                    weight=.52f*ease((u-.52f)*9)*ease((.94f-u)*9)*ease((.84f-v)*3);
                } else if(scene==11) {
                    weight=.36f*ease(1-std::abs(v-.65f)*5)*ease(1-std::abs(u-.5f)*2.4f);
                } else if(scene==51) {
                    // The two valleys pass behind the central castle and headland.
                    float slope=std::abs(u-.511f);
                    weight=.47f*ease(1-std::abs(v-.32f-.34f*slope)*3.3f)
                                *ease((slope-.02f-.26f*std::max(0.f,v-.16f))*20);
                } else if(scene==52) {
                    weight=.26f*ease(1-std::abs(v-.48f)*4.4f)*ease(1-std::abs(u-.51f)*3.8f);
                } else {
                    float ridge=u<.47f ? .39f-.07f*u : .66f-.52f*u;
                    weight=.51f*ease(1-std::abs(v-ridge)*6.8f);
                }
            }
            grid[j*(nx+1)+i]=amount*weight*ease(.46f+1.65f*d);
        }
        bool warm=local && scene==14, dusk=scene==11 || scene<=3 || scene==24 || scene==49 || scene==52;
        float r=warm?255:dusk?108:211, g=warm?156:dusk?133:219, b=warm?71:dusk?156:224;
        for(int y=0;y<h;++y) {
            float gy=float(y)*ny/h;
            auto row=&grid[int(gy)*(nx+1)];
            for(int x=0;x<w;++x) {
                int i=y*w+x;
                if(!window.empty() && !window[i]) continue;
                float gx=float(x)*nx/w;
                int k=int(gx);
                float a=mix(mix(row[k],row[k+1],gx-k),mix(row[k+nx+1],row[k+nx+2],gx-k),gy-int(gy));
                if(a<.002f) continue;
                auto& p=dst[i];
                // Backlit ground fog is occluded by the dark foreground canopy.
                if(local && (scene==8 || scene==10)) a*=ease((p.r+p.g+p.b-120.f)/250);
                if(local && (scene==51 || scene==52)) a*=ease((p.b-p.r-3.f)/23)*ease((p.b-42.f)/75);
                if(local && scene==14) a*=ease((p.r-66.f)/77);
                tint(p,a,r,g,b);
            }
        }
    }

    void draw(Pixel* dst,float t,int kind,float amount) const {
        if(!kind || amount<=0) return;
        if(kind==3) return mist(dst,t,amount,false);
        const bool rain=kind==2 || kind==5, squall=kind==4;
        if(squall || kind==5) mist(dst,t,amount*.56f,false);
        if(kind==5) {
            // Two distant lightning strikes and a diffuse afterflash.
            float glow=amount*(.39f*std::exp(-sq(53*(t-.277f)))+.23f*std::exp(-sq(46*(t-.319f)))
                             +.32f*std::exp(-sq(35*(t-.741f))));
            if(glow>.002f) for(int i=0;i<w*h;++i)
                if(window.empty() || window[i]) tint(dst[i],glow,193,216,255);
        }
        float scale=w/1920.f;
        int count=int(amount*(rain?3900:squall?5800:2150));
        for(int k=0;k<count;++k) {
            auto p=motes[k];
            float loops=rain?std::floor(12+18*p.z+7*p.speed):std::floor(1.45f+3*p.z+1.3f*p.speed+(squall?1:0));
            float a=cycle(t*loops+p.y), sway=tau*(p.phase+2*a+t);
            float y=(a*1.14f-.07f)*h;
            float drift=rain?(kind==5?-.235f:-.085f):(squall?.42f:.055f)+.046f*p.speed;
            float x=w*(1.12f*cycle(p.x+drift*a+(rain?0:(.005f+.009f*p.size)*std::sin(sway)
                      +.012f*std::sin(tau*t+3*a)))-.06f);
            float dy=h*loops*(rain?.00137f:.00093f);
            float dx=dy*w/h*(drift+(rain?0:.12f*std::cos(sway)));
            float radius=(rain?.60f+.5f*p.z:.73f+.68f*p.size+2.3f*sq(p.z))*scale;
            radius=std::max(.61f,radius);
            float opacity=(rain?.20f:.81f)*(.62f+.38f*p.speed)*(1-.47f*p.z);
            float inv=1/(dx*dx+dy*dy+.00001f), r2=1/sq(radius);
            int first=std::max(0,int(y-2*radius)), last=std::min(h-1,int(y+dy+2*radius+1));
            for(int j=first;j<=last;++j) {
                float yy=j-y,cx=x+dx*std::clamp(yy/dy,0.f,1.f);
                int lo=std::max(0,int(cx-3*radius)), hi=std::min(w-1,int(cx+3*radius+1));
                for(int i=lo;i<=hi;++i) {
                    if(!window.empty() && !window[j*w+i]) continue;
                    float xx=i-x, f=std::clamp((xx*dx+yy*dy)*inv,0.f,1.f);
                    float d=(sq(xx-dx*f)+sq(yy-dy*f))*r2;
                    if(d<4) tint(dst[j*w+i],opacity*std::exp(-d)*(rain?.38f+.62f*f:1.f),225,237,252);
                }
            }
        }
    }
};
} // namespace air
} // namespace scenery
