#pragma once
#include "frame.hpp"

namespace sky {
namespace bolide {
inline float square(float x) { return x*x; }

// Accumulate light in a small plane aligned with the trajectory. Positive u
// points back along the wake. Add radiance before exposing the camera so
// overlapping fragments have white cores even against a dark sky.
struct Light { float r, g, b; };
struct Train {
    int scale, w, h;
    float blur;
    std::vector<Light> pixels;
    explicit Train(float size) :
        scale(std::clamp(int(size*1.35f), 64, 1536)), w(scale+2), h(scale/4+2),
        blur(.95f/size), pixels(w*h) {}

    // A line of incandescent material convolved with the lens. Widen
    // unresolved features at small sizes to preserve subpixel motion.
    void emit(float u, float v, float rx, float ry, float power, Light color) {
        float x=(u+.12f)*scale, y=v*scale+h*.5f;
        float a=std::sqrt(rx*rx+blur*blur), b=std::sqrt(ry*ry+blur*blur);
        power*=std::sqrt(rx*ry/(a*b));
        if(power<.0005f) return;
        a*=scale; b*=scale;
        int x0=std::max(0,int(x-a)), x1=std::min(w,int(x+a)+1);
        int y0=std::max(0,int(y-b)), y1=std::min(h,int(y+b)+1);
        float invA=1/a, invB=1/b;
        for(int j=y0; j<y1; ++j) {
            float base=1-square((j-y)*invB);
            for(int i=x0; i<x1; ++i) {
                float q=std::max(0.f,base-square((i-x)*invA));
                float energy=power*square(q*q);
                auto& p=pixels[j*w+i];
                p.r+=color.r*energy;
                p.g+=color.g*energy;
                p.b+=color.b*energy;
            }
        }
    }

    Light sample(float u, float v) const {
        float x=(u+.12f)*scale, y=v*scale+h*.5f;
        if (x<0 || x>=w-1 || y<0 || y>=h-1) return {};
        const Light* a=pixels.data()+int(y)*w+int(x);
        float dx=x-int(x), dy=y-int(y);
        auto interpolate=[&](float Light::*c) {
            return ((1-dx)*a[0].*c+dx*a[1].*c)*(1-dy)
                  +((1-dx)*a[w].*c+dx*a[w+1].*c)*dy;
        };
        return {interpolate(&Light::r),interpolate(&Light::g),interpolate(&Light::b)};
    }

    void ablate(double time, int seed, float progress, float detail) {
        double t=time+(seed%8191)*.03271;
        // Cooling plasma expands into a turbulent train. Sample emission
        // at the time each packet was shed, including earlier fluctuations.
        for(int i=0; i<124; ++i) {
            float u=i*.0065f, age=u*.62f;
            double born=t-age;
            float v=u*(.002f*std::sin(29*born)+.0015f*std::sin(85*born));
            float pulse=1+.15f*std::sin(42*born)+.12f*std::sin(123*born);
            float k=firelight::smooth((.834f-u)/.43f)*pulse;
            float hot=std::exp(-8*u);
            emit(u,v,.031f,.026f+.026f*u,k*(.18f*hot+.027f),{.56f,.85f,1});
            emit(u,v,.017f,.0027f+.006f*hot,k*(.49f+1.9f*hot),
                 {1,.47f+.82f*hot,.2f+1.03f*hot});
            float plume=.006f+.011f*u;
            float eddy=.55f*std::sin(43*born)+.37f*std::sin(79*born)+.26f*std::sin(137*born);
            emit(u,v+plume*eddy,.023f,plume,
                 k*.116f*(.68f+.32f*std::sin(142*born)),{.48f,.83f,1});
        }
        // Rebuild only recent emissions. Each chip loses speed to drag,
        // fans out from the parent and cools from white to amber.
        int64_t last=int64_t(std::floor(time*165));
        for(int i=0; i<110; ++i) {
            uint32_t state=uint32_t(last-i)+uint32_t(seed)*2654435761u;
            auto random=[&](){
                state=state*747796405u+2891336453u;
                return float((state^(state>>16))>>8)/16777216;
            };
            float age=float(time*165-(last-i)-random())/165;
            float life=.18f+.47f*random();
            if(age<=0 || age>=life) continue;
            float u=age*(.27f+.5f*random()+age*.65f);
            float v=age*(random()-.5f)*.202f+age*age*.013f;
            float glow=detail*firelight::smooth(age*30)*firelight::smooth(1.39f*(1-age/life));
            float gain=glow*(.2f+2.7f*square(random()));
            float rx=.006f+.033f*random(), ry=.0016f+.0019f*random();
            float heat=1-age/life;
            emit(u,v,rx,ry,gain,{1,.26f+.47f*heat,.1f+.25f*heat});
            emit(u,v,.025f,.013f,.14f*gain,{1,.38f,.11f});
        }
        // A larger breakup precedes the terminal flash. These pieces
        // survive longer and each has its own short, hot train.
        for(int i=0; i<4; ++i) {
            float age=std::max(0.f,progress-(.347f+.073f*i+.026f*std::sin(seed%211+float(i))));
            float q=(1.23f-.22f*i)*age;
            float u=q*(.22f+q);
            float v=(i%2?1:-1)*age*(.048f+.022f*i+.017f*std::cos(seed%179+float(i)));
            float gain=detail*firelight::smooth(age*11)*firelight::smooth((.64f-q)*4);
            emit(u+.054f,v,.121f,.0047f,1.1f*gain,{1,.56f,.18f});
            emit(u,v,.017f,.0075f,3.8f*gain,{1,.78f,.5f});
            emit(u,v,.052f,.038f,.52f*gain,{1,.46f,.17f});
        }
        emit(0,0,.026f,.015f,9,{1,1,1});
        emit(.028f,0,.093f,.012f,2.4f,{.76f,1,.94f});
    }
};
} // namespace bolide

inline void meteor(const Frame& f, float progress, float detail, int direction) {
    using bolide::square;
    if(f.size<1 || f.opacity<=0) return;
    float cs=std::cos(f.angle), sn=std::sin(f.angle);
    float headX=f.origin.x+direction*.33f*f.size*cs;
    float headY=f.origin.y+.33f*f.size*sn;
    float tailX=headX-direction*.88f*f.size*cs, tailY=headY-.88f*f.size*sn;
    float r=.25f*f.size+2, tailR=.125f*f.size+2;
    int x0=std::max(0,int(std::min(headX-r,tailX-tailR))), x1=std::min(f.w,int(std::max(headX+r,tailX+tailR))+1);
    int y0=std::max(0,int(std::min(headY-r,tailY-tailR))), y1=std::min(f.h,int(std::max(headY+r,tailY+tailR))+1);
    if(x0>=x1 || y0>=y1) return;
    bolide::Train train(f.size);
    train.ablate(f.t,f.seed,progress,detail);
    double t=f.t+(f.seed%8191)*.03271;
    float burst=std::exp(-square((progress-.755f)/.047f));
    float gain=(.76f+.36f*progress+.09f*std::sin(23*t)+.055f*std::sin(49*t))*(1+1.7f*burst);
    float inv=1/f.size;
    float tint=.5f+.5f*std::sin(float(f.seed%887));
    for(int y=y0; y<y1; ++y) for(int x=x0; x<x1; ++x) {
        float dx=direction*(x+.5f-headX)*inv, dy=(y+.5f-headY)*inv;
        float u=-dx*cs-dy*sn, v=dy*cs-dx*sn;
        auto l=train.sample(u,v);
        // Broad atmospheric scatter, tight optical bloom and a hint of
        // horizontal sensor flare in screen space.
        float d=dx*dx+dy*dy;
        if(d<.0625f) {
            float halo=square(1-16*d)*(.19f/(1+140*d)+1.78f/(1+3400*d)
                       +.26f/(1+420*dx*dx+1.2e5f*dy*dy));
            l.r+=(.33f+.13f*tint+.14f*burst)*halo;
            l.g+=(.81f+.24f*tint)*halo;
            l.b+=(1.14f-.28f*tint)*halo;
        }
        if(l.r+l.g+l.b<.001f) continue;
        // A rational fit of 1-exp(-exposure), bounded even at peak flare.
        auto expose=[&](float base,float energy){
            float e=gain*energy;
            return uint8_t(base+(255-base)*f.opacity*(1-1/(1+e*(1+e*(.5f+.23f*e))))+.5f);
        };
        Pixel& p=f.pixels[y*f.w+x];
        p.r=expose(p.r,l.r); p.g=expose(p.g,l.g); p.b=expose(p.b,l.b);
    }
}
} // namespace sky
