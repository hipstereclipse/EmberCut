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

// Saved projects store the index. Append new kinds only.
enum Kind { Clear, Snow, Rain, Fog, Blizzard, Storm, Drizzle, Sleet, Hail,
            Motes, Fireflies, Leaves, Petals, Kinds };
// Outside stays behind the glass. Room fills the picture behind the user's
// traced foreground shapes. Front passes over everything in the picture.
enum Depth { Outside, Room, Front };
struct Layer { int kind=0; float amount=0; int depth=0; float wind=0; };
// Nearer layers have fewer, larger and faster particles.
constexpr float depthSize[3]={1.f,1.5f,3.f}, depthCount[3]={1.f,.62f,.3f},
                depthSpeed[3]={1.f,1.25f,1.7f}, depthOpacity[3]={1.f,.95f,.8f};

// One falling particle family. The original snow, rain and blizzard
// constants are kept exactly so older projects render as before.
struct Fall {
    float count, loop0, loopZ, loopS;   // loops per 16 s: floor(loop0+loopZ*z+loopS*speed)
    float drift, driftS, sway;          // sideways travel per fall and flutter
    float r0, rSize, rZ, rZ2;           // radius terms in 1080p pixels
    float opacity, stretch;             // streak length per loop
    bool streak; float r,g,b;
};
inline Fall fall(int kind) {
    switch(kind) {
    case Rain:     return {3900,12,18,7,-.085f,0,0,.60f,0,.5f,0,.20f,.00137f,true,225,237,252};
    case Storm:    return {3900,12,18,7,-.235f,0,0,.60f,0,.5f,0,.20f,.00137f,true,225,237,252};
    case Blizzard: return {5800,2.45f,3,1.3f,.42f,.046f,1,.73f,.68f,0,2.3f,.81f,.00093f,false,225,237,252};
    case Drizzle:  return {2600,8,11,5,-.05f,0,0,.45f,0,.35f,0,.13f,.00105f,true,214,226,240};
    case Sleet:    return {1500,4,5,2,.02f,.01f,.25f,.55f,.4f,0,.6f,.88f,.00125f,false,236,242,250};
    case Hail:     return {1100,7,8,4,-.02f,0,0,.8f,.7f,0,1.2f,.95f,.0006f,false,245,248,252};
    default:       return {2150,1.45f,3,1.3f,.055f,.046f,1,.73f,.68f,0,2.3f,.81f,.00093f,false,225,237,252};
    }
}

// The same coordinates are used at every resolution. Outside layers live
// behind the glass, including behind the foreground furniture.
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

    // How much of a layer shows at pixel i. fg is the union of the user's
    // traced foreground shapes at this frame size, or null.
    float cover(int i,int depth,const uint8_t* fg) const {
        if(depth==Outside && !window.empty() && !window[i]) return 0;
        if(depth!=Front && fg) return 1-fg[i]/255.f;
        return 1;
    }
    const Particle& mote(int k,int layer) const {
        return motes[layer ? (k*7+layer*1931)%motes.size() : k];
    }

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
    void mist(Pixel* dst,float t,float amount,bool local,
              int depth=Outside,const uint8_t* fg=nullptr,int slot=0) const {
        if(amount<=0) return;
        // Nearer fog is thinner and drifts faster across the frame.
        if(depth==Front) amount*=.72f;
        constexpr int nx=180,ny=102;
        std::array<float,(nx+1)*(ny+1)> grid;
        float rate=(local && scene==14 ? 8.f : 2.1f)*depthSpeed[std::clamp(depth,0,2)];
        float seed=slot*29.f;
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
            float d=mix(layer(other,17+seed),layer(t,seed),blend);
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
                float c=local ? float(window.empty() || window[i]) : cover(i,depth,fg);
                if(c<=0) continue;
                float gx=float(x)*nx/w;
                int k=int(gx);
                float a=mix(mix(row[k],row[k+1],gx-k),mix(row[k+nx+1],row[k+nx+2],gx-k),gy-int(gy));
                a*=c;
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

    // Lightning lights the sky behind the glass. A nearer storm layer also
    // floods the room, over furniture and traced shapes alike.
    void flash(Pixel* dst,float t,float amount,int depth) const {
        float glow=amount*(.39f*std::exp(-sq(53*(t-.277f)))+.23f*std::exp(-sq(46*(t-.319f)))
                         +.32f*std::exp(-sq(35*(t-.741f))));
        if(depth!=Outside) glow*=.45f;
        if(glow>.002f) for(int i=0;i<w*h;++i)
            if(depth!=Outside || window.empty() || window[i]) tint(dst[i],glow,193,216,255);
    }

    void precipitation(Pixel* dst,float t,const Fall& f,float amount,int depth,float wind,
                       int slot,const uint8_t* fg) const {
        float scale=w/1920.f, size=depthSize[depth];
        int count=std::min(int(motes.size()),int(amount*f.count*depthCount[depth]));
        float shift=slot ? .37f*slot : 0.f;
        for(int k=0;k<count;++k) {
            const auto& p=mote(k,slot);
            float loops=std::max(1.f,std::floor((f.loop0+f.loopZ*p.z+f.loopS*p.speed)*depthSpeed[depth]));
            float a=cycle(t*loops+p.y+shift), sway=tau*(p.phase+2*a+t);
            float y=(a*1.14f-.07f)*h;
            float drift=f.drift+f.driftS*p.speed+wind*(f.streak?.35f:.5f);
            float flutter=f.sway*((.005f+.009f*p.size)*std::sin(sway)+.012f*std::sin(tau*t+3*a));
            float x=w*(1.12f*cycle(p.x+shift+drift*a+flutter)-.06f);
            float dy=h*loops*f.stretch;
            float dx=dy*w/h*(drift+f.sway*.12f*std::cos(sway));
            float radius=(f.r0+f.rSize*p.size+f.rZ*p.z+f.rZ2*sq(p.z))*scale*size;
            radius=std::max(.61f,radius);
            float opacity=f.opacity*(.62f+.38f*p.speed)*(1-.47f*p.z)*depthOpacity[depth];
            float inv=1/(dx*dx+dy*dy+.00001f), r2=1/sq(radius);
            int first=std::max(0,int(y-2*radius)), last=std::min(h-1,int(y+dy+2*radius+1));
            for(int j=first;j<=last;++j) {
                float yy=j-y,cx=x+dx*std::clamp(yy/dy,0.f,1.f);
                int lo=std::max(0,int(cx-3*radius)), hi=std::min(w-1,int(cx+3*radius+1));
                for(int i=lo;i<=hi;++i) {
                    float c=cover(j*w+i,depth,fg);
                    if(c<=0) continue;
                    float xx=i-x, q=std::clamp((xx*dx+yy*dy)*inv,0.f,1.f);
                    float d=(sq(xx-dx*q)+sq(yy-dy*q))*r2;
                    if(d<4) tint(dst[j*w+i],c*opacity*std::exp(-d)*(f.streak?.38f+.62f*q:1.f),f.r,f.g,f.b);
                }
            }
        }
    }

    void disc(Pixel* dst,float x,float y,float radius,float alpha,int depth,const uint8_t* fg,
              float r,float g,float b) const {
        if(alpha<.003f) return;
        radius=std::max(.61f,radius);
        float r2=1/sq(radius);
        for(int j=std::max(0,int(y-2*radius));j<h && j<=y+2*radius;++j)
            for(int i=std::max(0,int(x-2*radius));i<w && i<=x+2*radius;++i) {
                float d=(sq(i-x)+sq(j-y))*r2;
                if(d>=4) continue;
                float c=cover(j*w+i,depth,fg);
                if(c>0) tint(dst[j*w+i],c*alpha*std::exp(-d),r,g,b);
            }
    }

    // Dust motes hang in a lazy orbit and catch the light. Fireflies wander
    // lower down and blink. Integer frequencies keep the 16 s loop seamless.
    void glimmer(Pixel* dst,float t,const Layer& L,int slot,const uint8_t* fg) const {
        bool fly=L.kind==Fireflies;
        int depth=L.depth;
        float scale=w/1920.f*depthSize[depth];
        int count=std::min(int(motes.size()),int(L.amount*(fly?240:1500)*depthCount[depth]));
        float travel=std::round(L.wind*2);
        for(int k=0;k<count;++k) {
            const auto& p=mote(k+(fly?2000:0),slot+1);
            float fx=1+std::floor(2*p.speed), fy=1+std::floor(2*p.phase);
            float x=w*cycle(p.x+(fly?.05f:.025f)*std::sin(tau*(fx*t+p.phase))+travel*t);
            float base=fly ? .3f+.66f*p.y : p.y;
            float y=h*(base+(fly?.04f:.03f)*std::sin(tau*(fy*t+p.size)));
            if(fly) {
                float beat=3+std::floor(4*p.speed);
                float pulse=(.12f+.88f*std::pow(std::max(0.f,std::sin(tau*(beat*t+p.phase))),3.f))
                            *std::min(1.f,.4f+L.amount);
                float radius=(2.3f+1.7f*p.z)*scale;
                disc(dst,x,y,radius*3.8f,.42f*pulse,depth,fg,190,240,90);
                disc(dst,x,y,radius,.95f*pulse,depth,fg,238,255,170);
            } else {
                float beat=1+std::floor(3*p.size);
                float twinkle=.55f+.45f*std::sin(tau*(beat*t+p.phase));
                disc(dst,x,y,(1.2f+1.7f*p.size)*scale,.85f*twinkle*(1-.4f*p.z)*depthOpacity[depth],
                     depth,fg,255,228,178);
            }
        }
    }

    // Leaves and petals tumble as they fall: each turns and foreshortens.
    void flutter(Pixel* dst,float t,const Layer& L,int slot,const uint8_t* fg) const {
        static constexpr float leaves[5][3]={{178,64,22},{214,120,32},{190,52,30},{226,168,40},{140,70,30}};
        static constexpr float petals[3][3]={{246,196,210},{240,170,190},{252,220,228}};
        bool petal=L.kind==Petals;
        int depth=L.depth;
        float scale=w/1920.f*depthSize[depth];
        int count=std::min(int(motes.size()),int(L.amount*(petal?640:340)*depthCount[depth]));
        for(int k=0;k<count;++k) {
            const auto& p=mote(k+(petal?3000:1000),slot+1);
            float loops=std::max(1.f,std::floor((1+1.6f*p.z+.8f*p.speed)*depthSpeed[depth]));
            float a=cycle(t*loops+p.y);
            float y=(a*1.2f-.1f)*h;
            float drift=(petal?.08f:.05f)+.03f*p.speed+.5f*L.wind;
            float x=w*(1.2f*cycle(p.x+drift*a+.03f*std::sin(tau*(p.phase+2*a)))-.1f);
            float angle=tau*(p.size+(1+std::floor(2*p.speed))*a)+.6f*std::sin(tau*(3*a+p.phase));
            float turn=std::cos(tau*((2+std::floor(3*p.phase))*a+p.size));
            float rx=(petal?6.f:11.f)*(.7f+.6f*p.size)*(1+1.2f*p.z)*scale;
            float ry=std::max(.6f,rx*(petal?.62f:.48f)*std::max(.18f,std::abs(turn)));
            rx=std::max(.8f,rx);
            const float* tone=petal ? petals[k%3] : leaves[k%5];
            float lift=turn<0 ? .15f : 0.f;   // the paler underside
            float r=mix(tone[0],255,lift), g=mix(tone[1],255,lift), b=mix(tone[2],255,lift);
            float opacity=.92f*(1-.35f*p.z)*depthOpacity[depth];
            float co=std::cos(angle), si=std::sin(angle), reach=rx+2;
            for(int j=std::max(0,int(y-reach));j<h && j<=y+reach;++j)
                for(int i=std::max(0,int(x-reach));i<w && i<=x+reach;++i) {
                    float dx=i-x, dy=j-y;
                    float u=(dx*co+dy*si)/rx, v=(dy*co-dx*si)/ry;
                    float q=u*u+v*v;
                    if(q>=1.3f) continue;
                    float edge=std::clamp((1-q)*ry*.8f,0.f,1.f);
                    float c=cover(j*w+i,depth,fg);
                    if(c<=0 || edge<=0) continue;
                    float shade=1-.18f*u-(petal?0.f:.25f*(std::abs(v)<.14f));
                    tint(dst[j*w+i],c*opacity*edge,r*shade,g*shade,b*shade);
                }
        }
    }

    void draw(Pixel* dst,float t,Layer L,int slot=0,const uint8_t* fg=nullptr) const {
        if(L.kind<=Clear || L.kind>=Kinds || L.amount<=0) return;
        L.depth=std::clamp(L.depth,0,2);
        L.wind=std::clamp(L.wind,-1.f,1.f);
        int kind=L.kind, depth=L.depth;
        if(kind==Fog) return mist(dst,t,L.amount,false,depth,fg,slot);
        if(kind==Motes || kind==Fireflies) return glimmer(dst,t,L,slot,fg);
        if(kind==Leaves || kind==Petals) return flutter(dst,t,L,slot,fg);
        if(kind==Blizzard || kind==Storm) mist(dst,t,L.amount*.56f,false,depth,fg,slot);
        if(kind==Storm) flash(dst,t,L.amount,depth);
        if(kind==Sleet) precipitation(dst,t,fall(Drizzle),L.amount*.7f,depth,L.wind,slot+7,fg);
        precipitation(dst,t,fall(kind),L.amount,depth,L.wind,slot,fg);
    }

    // Each layer only once, in order. Outside layers come first so the glass
    // edges can be softened before anything inside the room is drawn.
    void draw(Pixel* dst,float t,const Layer* layers,int count,const uint8_t* fg,bool outside) const {
        for(int n=0;n<count;++n)
            if((layers[n].depth==Outside)==outside) draw(dst,t,layers[n],n,fg);
    }
};
} // namespace air
} // namespace scenery
