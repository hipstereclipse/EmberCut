#pragma once
// Firebox coordinates match the original surrounds. Material coordinates are
// fixed to the wood so bark, char, checks and glowing pores move together.
#include "frame.hpp"
#include "blaze.hpp"
#include <fstream>
#include <string>

namespace hearth {
inline float sat(float t) { return std::clamp(t,0.f,1.f); }
inline float mix(float a,float b,float t) { return a+(b-a)*t; }
inline float step(float a,float b,float x) { return firelight::smooth((x-a)/(b-a)); }
inline float sq(float x) { return x*x; }
inline float bell(float x,float y) { return std::exp(-x*x-y*y); }
inline float hash(int x,int y) {
    uint32_t h=uint32_t(x)*0x9e3779b9U+(uint32_t(y)&65535U)*0x8da6b343U;
    h=(h^(h>>16))*0x7feb352dU;
    h=(h^(h>>15))*0x846ca68bU;
    return float((h^(h>>16))>>8)/16777216.f;
}
inline float noise(float x,float y) {
    int i=int(std::floor(x)), j=int(std::floor(y));
    float u=firelight::smooth(x-i), v=firelight::smooth(y-j);
    return mix(mix(hash(i,j),hash(i+1,j),u),mix(hash(i,j+1),hash(i+1,j+1),u),v);
}

// The nearest two centres define the ridges of each char scale. Warp the
// cells in grain space, then break up the ridges with the actual bark texture.
inline float check(float x,float y) {
    int i=int(std::floor(x)), j=int(std::floor(y));
    float first=10, second=10;
    for(int v=j-1;v<=j+1;v++) for(int u=i-1;u<=i+1;u++) {
        float r=sq(x-u-.09f-.82f*hash(u,v))+sq(y-v-.09f-.82f*hash(v,u+1));
        if(r<first) { second=first; first=r; }
        else second=std::min(second,r);
    }
    return std::sqrt(second)-std::sqrt(first);
}

enum Wood { Oak, Birch, Pine, Embers };
inline int species(int state) { return state==2 ? Embers : state-5; }

// Trace the individual silhouettes in the 768 x 256 material space. Region 0
// is loose fuel. The remaining pieces can pivot and slip independently.
template<size_t N> inline float edge(const Point (&p)[N],float x) {
    for(size_t i=1;i<N;i++) if(x<=p[i].x)
        return mix(p[i-1].y,p[i].y,sat((x-p[i-1].x)/(p[i].x-p[i-1].x)));
    return p[N-1].y;
}
inline int region(int wood,float x,float y,float rough) {
    if(wood==Oak) {
        static constexpr Point trunk[]={{50,130},{132,129},{187,139},{250,149},{315,161},
            {399,185},{493,184},{534,161},{571,148},{625,161},{707,163}};
        if(x>52 && x<710 && y<edge(trunk,x)+rough) {
            if(x<238-y*.32f+rough*2) return 3;
            if(x<472-y*.36f+rough*2) return 4;
            return 5;
        }
        if(x<213-y*.25f+rough && y<242) return 1;
        if(x>546 && y<211+.13f*(x-555)) return 2;
    } else if(wood==Birch) {
        static constexpr Point top[]={{176,112},{211,122},{337,132},{443,152},{495,131},{610,120},{666,108}};
        if(x>177 && x<662 && y<edge(top,x)+rough) return x<430-.36f*y+rough*2?3:4;
        static constexpr Point lower[]={{0,239},{80,241},{136,227},{276,202},{382,179},
                                         {408,174},{522,223},{691,247},{766,239}};
        if(y<edge(lower,x)+rough) return x<389?1:2;
    } else if(wood==Pine) {
        if(x<357 && y<296-.60f*x+rough && x<383-.63f*y) return 1;
        if(x>437 && y<.61f*(x-454)+81+rough && x<736) return 2;
        if(x>151 && x<458 && y<384-.695f*x+rough && y<212) return 3;
        if(x>352 && x<558 && y<1.04f*(x-342)+87 && y>1.08f*(x-356)+63 && y<221) return 4;
        if(y<215) return 5;
    }
    return 0;
}

// Pivot, grain slope, offset of the weak point along the grain, and the
// displacement and roll needed to seat the log on the grate.
struct Joint { float x,y,slope,fault,slide,drop,roll; };
constexpr Joint joints[][6]={
    {{384,210,0,0,0,12,0}, {94,169,-.38,14,21,30,.21}, {627,186,.3,9,-12,25,-.12},
     {142,81,.15,-24,-14,99,-.30}, {346,105,.17,-27,-7,90,.13}, {565,113,.04,-23,14,74,-.19}},
    {{384,210,0,0,0,10,0}, {174,168,-.17,35,20,34,.11}, {552,180,.08,42,-12,29,-.11},
     {288,85,.11,-7,-27,98,-.25}, {512,85,.10,-24,18,110,.19}, {}},
    {{384,210,0,0,0,12,0}, {172,119,-.57,56,24,65,.46}, {572,148,.55,-24,-26,58,-.46},
     {287,113,-.81,-18,33,75,.55}, {452,149,.87,-15,24,44,-.53}, {472,185,.04,25,-13,22,.04}}
};

struct Texel {
    Pixel color;
    uint8_t id, thickness, seam, pore, patch, relief, hot, ash, amber;
    int8_t fault;
};
struct Bounds { float left=768,right=0,top=256,bottom=0; };
inline uint8_t byte(float f) { return uint8_t(std::clamp(f,0.f,255.f)+.5f); }
struct Material {
    int width=0, height=0;
    float scale=1;
    std::vector<Texel> tex;
    Bounds bounds[6];
    // Precompute optical properties and a distance to exposed air once per
    // texture. The frame pass only needs the local temperature and burn front.
    void build(int wood,int w,const Pixel *src) {
        width=w; height=w/3; scale=w/768.f;
        int n=width*height;
        tex.resize(n);
        std::vector<float> dist(n);
        #pragma omp parallel for num_threads(3) if(n>75000)
        for(int i=0;i<n;i++) {
            Pixel p=src[i];
            if(!p.a) continue;
            float x=(i%w+.5f)/scale, y=(i/w+.5f)/scale;
            int id=region(wood,x,y,4*(noise(.17f*x,.29f*y)-.5f));
            float angle=wood==Embers?0:joints[wood][id].slope;
            float cs=std::cos(angle), sn=std::sin(angle);
            float u=x*cs+y*sn, v=y*cs-x*sn;
            float drift=noise(u*.022f,v*.035f), pore=noise(u*.122f,v*.31f);
            float ash=noise(x*.093f,y*.081f);
            float fine=hash(i%w,i/w);
            // Long checks follow the split grain. Break their edges with
            // the underlying fibres so the char never forms a uniform net.
            float grain=noise(u*.031f,v*.23f);
            float line=id ? check((u+15*drift+7*ash+3*pore)/48,
                                  (v+8*drift+3*grain+2*pore+fine)/14):1;
            line*=.58f+1.26f*grain;
            // A jagged transverse fracture follows softer fibres. Store
            // signed distance on the material so both sides fit together.
            float fault=0;
            if(id) {
                const auto &j=joints[wood][id];
                fault=u-j.x*cs-j.y*sn-j.fault
                      +30*(drift-.5f)+14*(ash-.5f)+7*(pore-.5f);
            }
            float hot=sat((p.r-1.48f*p.g-20)/141.f);
            // Separate firelight already in the photograph from the brown
            // grain. Yellow cores can be bright even when red is clipped.
            float ratio=p.r/(p.g+1.f);
            float amber=std::max(id ? step(1.8f,4.f,ratio) : step(1.4f,2.25f,ratio),
                                 step(201,248,p.r)*step(60,124,p.g-p.b));
            // Pale yellow fissures are hotter than their red margins. Retain
            // them in the heat map, without picking up tan bark or grey ash.
            if(!id) hot=std::max(hot,sat((p.r-p.b-34)/186.f)*step(1.45f,2.2f,ratio)
                +.92f*step(205,249,p.r)*step(65,147,p.g-p.b));
            float relief=0;
            if(i>w && i<n-w && i%w && i%w<w-1)
                relief=(src[i-w].g-src[i+w].g+.6f*(src[i-1].r-src[i+1].r))/146.f;
            tex[i]={p,uint8_t(id),0,byte(line*255),byte(255*(.46f*pore+.28f*fine+.26f*grain)),
                    byte(255*drift),byte(127+110*relief),byte(255*hot),byte(255*ash),byte(255*amber),
                    int8_t(std::clamp(std::floor(fault),-127.f,127.f))};
            if(p.a>90 && id) dist[i]=1e4f;
        }
        if(wood==Embers) return;
        std::fill_n(bounds,6,Bounds{});
        for(int dir:{1,-1}) for(int k=w+1;k<n-w-1;k++) {
            int i=dir==1?k:n-1-k;
            if(!dist[i]) continue;
            int j=i-w*dir;
            auto d=[&](int a) { return tex[i].id==tex[a].id?dist[a]:0.f; };
            dist[i]=std::min({dist[i],d(i-dir)+1,d(j)+1,d(j-dir)+1.41f,d(j+dir)+1.41f});
        }
        for(int i=0;i<n;i++) {
            auto &m=tex[i];
            if(!m.color.a) continue;
            m.thickness=byte(dist[i]*(255/(scale*(wood==Pine?32:49))));
            auto &b=bounds[m.id];
            float x=(i%w+.5f)/scale, y=(i/w+.5f)/scale;
            b.left=std::min(b.left,x-1/scale); b.right=std::max(b.right,x+1/scale);
            b.top=std::min(b.top,y-1/scale); b.bottom=std::max(b.bottom,y+1/scale);
        }
    }

    bool load(int texture,int size,int wood) {
        if(width) return true;
        std::ifstream file("fuel-"+std::to_string(size)+"-"+std::to_string(texture)+".rgba",std::ios::binary);
        std::vector<Pixel> buf(size*(size/3));
        if(!file.read(reinterpret_cast<char*>(buf.data()),buf.size()*sizeof(Pixel))) return false;
        build(wood,size,buf.data());
        return true;
    }
};

// The burn is a function of source time only. A direct seek reconstructs the
// same support failures, ember heat and ash as an uninterrupted export.
struct Burn {
    float ignition=1, blaze=.28f, collapse=0, coals=0, cooling=0;
    float flame=1, heat=1, ash=0;
    Burn(const Frame& f,int wood) {
        auto [a,b,c,d,e]=f.score->burn;
        if(b>0) {
            ignition=f.score->ignition(f.t);
            blaze=firelight::smooth((f.t-a)/(b-a));
            collapse=sat(float((f.t-b)/(c-b)));
            coals=firelight::smooth((f.t-c)/(d-c));
            cooling=(f.score->cold?1.f:.25f)*firelight::smooth((f.t-d)/(e-d));
        }
        if(wood==Embers) { collapse=1; coals=.16f; }
        flame=step(.025f,.89f,ignition)*(1-step(.03f,.94f,collapse));
        // A low, breathing glow spreads through the lower wood before any
        // flames can escape. Keep that warmth as the first jets appear.
        float base=.035f;
        if(f.score->smolder>0) base+=.29f*firelight::smooth(f.t/f.score->smolder);
        heat=mix(base,1,step(0,.66f,ignition))*(1-.32f*coals)*(1-cooling);
        ash=.06f*blaze+.53f*collapse+.15f*coals+.26f*cooling;
    }
};

// Slow sag and erosion follow the stage. A loss of support happens in
// seconds, even in an overnight burn. The sound uses the same impact time.
struct Fracture {
    float travel=0, split=0, recoil=0, flare=0, erosion=0;
    Fracture()=default;
    Fracture(float age,float when,float elapsed,float duration,float force) {
        float t=elapsed/duration;
        float lift=sat(t/.64f);
        float rebound=4*lift*(1-lift);
        float settled=step(when,1,age);
        travel=.22f*step(0,when,age)+.64f*sq(sat(1+t))+.14f*settled;
        split=.81f*step(-.12f,.84f,t)+.19f*settled;
        recoil=force*rebound;
        flare=force*step(-1.26f,-.85f,t)*step(2.5f,.19f,t);
        erosion=.63f*sq(age)+.43f*settled+.08f*split;
    }
};

struct Fragment {
    int id, side;
    float xx,xy,yx,yy,tx,ty;
    Fracture motion;
    Fragment(const Joint& j,int id,int side,float age,const Fracture& m):
            id(id),side(side),motion(m) {
        // After first contact the two halves roll away from the fracture.
        // Keep most of the displacement vertical as their bounce damps out.
        float roll=side*(m.split*.13f+m.recoil*.09f);
        float angle=j.roll*m.travel-roll, cs=std::cos(angle), sn=std::sin(angle);
        float x=j.x+j.slide*m.travel+side*(m.split*9+m.recoil*5);
        float y=j.y+j.drop*m.travel-m.recoil*(5+.05f*j.drop)+m.split*(j.drop*.12f+side*4);
        float shrink=step(.03f,1,age);
        xx=cs/(1-.09f*shrink); xy=sn/(1-.09f*shrink);
        float depth=(1-.35f*shrink)*(1-.16f*m.split);
        yx=-sn/depth; yy=cs/depth;
        tx=j.x-x*xx-y*xy; ty=j.y-x*yx-y*yy;
    }
};

struct Color {
    float r=0,g=0,b=0,a=0;
    Color towards(Color other,float t) const {
        return {mix(r,other.r,t),mix(g,other.g,t),mix(b,other.b,t),mix(a,other.a,t)};
    }
    void attenuate(float k) {
        r*=k; g*=k; b*=k; a*=k;
    }
    void over(Color src) {
        r=src.r+r*(1-src.a); g=src.g+g*(1-src.a);
        b=src.b+b*(1-src.a); a=src.a+a*(1-src.a);
    }
    void screen(float red,float green,float blue) {
        r+=(255-r)*red; g+=(255-g)*green; b+=(255-b)*blue;
        a+=(1-a)*std::max({red,green,blue});
    }
};

// Keep the non-emitting surface intact. Replace only the amber contribution
// from the texture and the simulated heat. Tabulate once per frame so Aurora
// follows the flame clock without evaluating radiance per bark sample.
struct EmberLight {
    static constexpr int count=768;
    firelight::RGB ramp[count];
    float amount;
    explicit EmberLight(const firelight::Palette& palette) : amount(palette.amount) {
        if(amount>0) for(int i=0;i<count;i++) ramp[i]=palette.ember(i/255.f);
    }

    Color shade(float alpha,firelight::RGB surface,firelight::RGB emission) const {
        if(amount==0) return {alpha*byte(surface.r+emission.r),alpha*byte(surface.g+emission.g),
                             alpha*byte(surface.b+emission.b),alpha};
        auto channel=[&](float base,float light,float tint) {
            float natural=std::min(255.f,base+light);
            return alpha*byte(mix(natural,std::min(255.f,base+255*tint),amount));
        };
        // The green channel carries fine variation inside red-hot cracks
        // that have already saturated the red channel of the source image.
        auto tint=ramp[std::clamp(int(emission.r+.48f*emission.g+.5f),0,count-1)];
        return {channel(surface.r,emission.r,tint.r),channel(surface.g,emission.g,tint.g),
                channel(surface.b,emission.b,tint.b),alpha};
    }
};

// Small, tumbling flakes of charcoal leave the fresh break. The cut edges
// are incandescent, while a turning face shows dark crust or powdery ash.
struct Chip {
    float x,y,cs,sn,rx,ry,alpha,heat,salt;
    void draw(Color& out,float u,float v,const EmberLight& light) const {
        float dx=u-x, dy=v-y;
        if(std::abs(dx)>rx+ry || std::abs(dy)>rx+ry) return;
        float a=(cs*dx+sn*dy)/rx, b=(cs*dy-sn*dx)/ry;
        float bevel=.74f*std::max(std::abs(a),std::abs(b))+.41f*std::abs(a+b)+.15f*std::abs(a-b);
        if(bevel>1.27f) return;
        float grain=noise(dx*.48f+salt,dy*.54f+salt);
        float edge=bevel+.48f*(grain-.5f);
        float coverage=alpha*step(1.18f,.67f,edge);
        float fire=heat*(.17f+grain*.36f+.65f*edge+.34f*b);
        float ash=12+grain*66;
        out.over(light.shade(coverage,{ash,.81f*ash,.72f*ash},{fire*263,sq(fire)*117,sq(fire)*25}));
    }
};

// Air reaches the back of the bed through different gaps than the front.
// Interpolate a broad draft and faster, local pulses on a low-resolution
// grid. Evaluate from source time so scrubbing and overnight renders agree.
struct CoalHeat {
    float air[17][49];

    explicit CoalHeat(const Frame& f) {
        float wind=.65f*f.wind(f.t-.18)+.35f*f.wind(f.t-.72);
        for(int j=0;j<=16;j++) for(int i=0;i<=48;i++) {
            auto pulse=[&](float x,float y,double time) {
                int k=int(std::floor(time));
                auto slice=[&](int n) {
                    return noise(x+93*hash(n,f.seed),y+71*hash(f.seed,n));
                };
                return mix(slice(k),slice(k+1),firelight::smooth(time-k));
            };
            float draft=pulse(i*.13f,j*.18f,.69*f.t-i*.042*wind+j*.027);
            float pocket=pulse(i*.43f,j*.51f,1.63*f.t+.75*draft);
            float flare=pulse(i*.74f,j*.88f,3.51*f.t+1.2*pocket);
            float supply=.54f*draft+.34f*pocket+.12f*flare;
            air[j][i]=1+.32f*std::abs(wind)+(.56f+.84f*f.flicker)*
                (2.6f*(supply-.5f)+.66f*step(.63f,.88f,pocket)*step(.34f,.75f,draft));
        }
    }

    float sample(float x,float y) const {
        float u=std::clamp(x/16,0.f,47.999f), v=std::clamp(y/16,0.f,15.999f);
        int i=int(u), j=int(v);
        return mix(mix(air[j][i],air[j][i+1],u-i),mix(air[j+1][i],air[j+1][i+1],u-i),v-j);
    }

    // A split admits oxygen briefly, then the newly exposed faces cool
    // over a longer interval. The flash spreads out from the point of impact.
    void impact(float x,float y,float dt,float force) {
        if(dt<0 || dt>1.35f) return;
        for(int j=0;j<=16;j++) for(int i=0;i<=48;i++) {
            float dx=i*16-x, dy=j*16-y;
            float age=dt-.0014f*std::abs(dx);
            air[j][i]+=1.48f*force*bell(dx/102,dy/69)*step(0,.11f,age)*step(1.15f,.11f,age);
        }
    }
};

struct Stack {
    int wood;
    const Material &logs,&bed;
    Burn burn;
    EmberLight embers;
    firelight::RGB reflected;
    std::vector<Fragment> pieces;
    std::vector<Chip> chips[10]; // bucket by height, in material space
    CoalHeat heatField;
    float light[33], level, emberGlow;
    Stack(const Frame& f,int wood,const Material& logs,const Material& bed,float power):
            wood(wood),logs(logs),bed(bed),burn(f,wood),embers(f.palette),
            heatField(f),level(std::sqrt(power)),emberGlow(f.emberGlow) {
        reflected=f.palette.bounce(32.f/70,10.f/70);
        double t=f.t+(f.seed%10007)*.019;
        for(int k=0;k<=32;k++) {
            light[k]=1+f.flicker*(.29*std::sin(6.73*t+.41*k)+.23*std::sin(13.34*t-.72*k)
                       +.19*std::sin(9.45*t+.28*k+.8*std::sin(2.56*t)));
        }
        float age=burn.collapse;
        if(age<=0 || wood==Embers) return;
        const auto &schedule=f.score->burn;
        double span=schedule[2]-schedule[1];
        float duration=std::min(.19,.12*span);
        Fracture motion[6];
        motion[0].travel=age;
        for(auto &event:f.score->breaks) {
            float dt=f.t-event.time, when=(event.time-schedule[1])/span;
            int id=event.piece;
            auto &m=motion[id];
            m=Fracture(age,when,dt,duration,event.force);
            const auto &j=joints[wood][id];
            float x=j.x+j.slide*.86f+j.fault*std::cos(j.slope+j.roll*.86f);
            float y=j.y+j.drop*.86f+j.fault*std::sin(j.slope+j.roll*.86f);
            heatField.impact(x,y,dt,event.force);
            if(age>=1) continue;
            if(dt>=0 && dt<1.5f)
                scatter(x,y,dt,event.force,f.seed+97*id+631*wood);
        }
        if(age>=1) return;
        // Let the upper logs follow a collapsing support part of the way
        // down. They still have their own fracture and landing time.
        auto sag=[&](int upper,int lower,float amount) {
            auto &m=motion[upper];
            m.travel+=amount*motion[lower].travel*(1-m.travel/.86f)*(1-m.split);
        };
        if(wood==Oak) { sag(3,1,.16f); sag(4,3,.12f); sag(5,2,.26f); }
        if(wood==Birch) { sag(3,1,.27f); sag(4,2,.23f); }
        if(wood==Pine) { sag(1,3,.25f); sag(2,5,.20f); }
        pieces.reserve(11);
        for(int i=0;i<(wood==Birch?5:6);i++) {
            auto add=[&](int side) { pieces.emplace_back(joints[wood][i],i,side,age,motion[i]); };
            if(motion[i].split>0) { add(-1); add(1); }
            else add(0);
        }
    }

    void scatter(float x,float y,float elapsed,float force,int seed) {
        constexpr float gravity=3100;
        for(int n=0;n<10+18*force;n++) {
            auto rand=[&](int k) { return hash(seed+17*n,k); };
            float t=elapsed-.092f*sq(rand(1));
            float life=.48f+.94f*rand(2);
            if(t<0 || t>life) continue;
            float scale=1.9f+10*sq(rand(3));
            float floor=207+30*rand(4)-scale*.6f;
            float origin=std::min(floor,y+48*(rand(5)-.5f));
            float vx=(rand(6)-.5f)*(240+330*force);
            float vy=(130+542*rand(7))*(.47f+.53f*force);
            float speed=std::sqrt(vy*vy+2*gravity*(floor-origin));
            float flight=(speed+vy)/gravity;
            float landed=std::max(0.f,t-flight);
            float u=x+42*(rand(8)-.5f)+vx*(std::min(t,flight)+.078f*step(0,.22f,landed));
            float v=t<flight ? origin+t*(.5f*gravity*t-vy)
                             : floor+std::min(0.f,landed*(.5f*gravity*landed-.29f*speed));
            float alpha=step(0,.025f,t)*step(life,life*.53f,t)*step(1,.87f,burn.collapse)
                       *step(4,28,std::min(u,768-u))*step(0,26,v);
            if(alpha<=0) continue;
            float spin=rand(9)*6+(rand(10)-.5f)*36*std::min(t,1.55f*flight);
            float heat=(.48f+1.26f*rand(11))*(1-.68f*t/life)*(.55f+.45f*level);
            Chip chip{u,v,std::cos(spin),std::sin(spin),scale,scale*(.4f+.4f*rand(12)),
                      alpha,heat,rand(13)*100};
            for(int row=std::max(0,int((v-20)/32));row<=std::min(9,int((v+20)/32));row++)
                chips[row].push_back(chip);
        }
    }

    Color shade(const Texel& m,const Fracture& motion,float air,float flicker,float y,bool coal) const {
        float patch=m.patch/255.f, pore=m.pore/255.f, relief=m.relief/255.f-.5f;
        float hot=m.hot/255.f, ash=m.ash/255.f;
        float alpha=m.color.a/255.f;
        float red=m.color.r, green=m.color.g, blue=m.color.b;
        float heat=burn.heat*(.56f+.44f*level)*emberGlow;
        float glow=std::clamp(air,.09f,2.65f)*(.72f+.56f*patch);
        float baked;
        firelight::RGB emission;
        if(coal || !m.id) {
            // Keep granular grey ash visible as the last cores go out.
            float cold=(.25f*red+.6f*green+.15f*blue)*(.39f+.20f*pore);
            // Ash occludes most of the surface. Concentrate emission in the
            // porous margins of each coal, with small yellow-white cores
            // appearing only at the hottest point of an oxygen pulse.
            float fuel=sat(hot*(.82f+.36f*pore)+.24f*step(.2f,.75f,hot)*ash);
            float alive=sat(heat*(.83f+fuel*(glow-.98f)));
            float ember=std::min(1.55f,heat*glow*fuel);
            float core=step(.72f,1.54f,ember);
            float dust=step(.27f,.75f,burn.ash)*(1-.7f*burn.cooling)*(1-hot);
            cold+=dust*(19+33*ash+21*pore);
            red=mix(cold,red,alive);
            green=mix(cold*.83f,green,alive);
            blue=mix(cold*.72f,blue,alive);
            baked=alive;
            emission={ember*144,sq(ember)*68+core*30,sq(ember)*6+core*52};
            if(!coal) alpha*=1-step(.28f,.86f,burn.collapse);
        } else {
            float thickness=m.thickness/255.f, seam=m.seam/255.f;
            float fault=std::abs(m.fault+.5f);
            thickness=std::min(thickness,1-motion.split+fault*.022f);
            float front=motion.erosion*(1.04f+.44f*(patch-.5f)+.27f*(pore-.5f)+.14f*step(.12f,.02f,seam));
            float margin=thickness-front;
            alpha*=step(-.06f,.04f,margin+.065f*(1-burn.collapse))*step(1,.93f,burn.collapse);
            if(alpha<=0) return {};
            float wear=.28f*burn.ignition+.43f*burn.blaze+.68f*burn.collapse;
            float charred=step(.46f,.99f,wear+.44f*hot+.38f*(patch-.5f)+.16f*(ash-.5f));
            float opened=step(.115f,.018f,seam);
            float crust=step(.16f,.62f,burn.ash+.35f*(ash-.5f)+.22f*(pore-.5f));
            float carbon=(5+.29f*green+16*pore+relief*46)*(1-.76f*opened);
            carbon+=crust*(11+54*pore+64*relief+22*ash)*(1-opened);
            // Grazing flame on raised fibres. Original end grain survives
            // longer than the exposed, already incandescent lower surface.
            float rim=step(.28f,0,thickness);
            float top=step(229,12,y);
            float sky=(.13f+.42f*top+.40f*rim)*burn.flame*flicker*level;
            float reflection=sky*(.5f+red*.0055f+relief*.91f)+.47f*rim*top*sky;
            float base=(.35f+.46f*burn.ignition)*(1-.73f*hot*(1-burn.ignition));
            float crack=step(.04f+.095f*charred,0,seam)*charred;
            crack*=step(.25f,.72f,.42f*pore+.38f*ash+.2f*patch+.21f*hot);
            float exposed=step(.18f,0,margin)*step(.04f,.58f,burn.collapse);
            float stress=motion.flare*(step(10,0,fault)+.46f*crack+.33f*rim);
            float fire=heat*glow*(.53f*hot+.72f*crack*(.24f+.94f*ash)+exposed*(.18f+.61f*pore)+stress);
            if(fire>1) fire=1+.49f*(fire-1)/fire;
            // The log artwork contains warm highlights. Reduce those on
            // the upward faces when a different light falls on the bark.
            float lift=embers.amount*burn.flame*(.46f+.54f*top)*(1-hot);
            red=mix(red*base*(1-lift*(.52f-.28f*reflected.r)),carbon,charred)+reflection*70*reflected.r;
            green=mix(green*base*(.91f-lift*.12f),carbon*.82f,charred)+reflection*70*reflected.g;
            blue=mix(blue*base*(.81f+lift*reflected.b*.48f),carbon*.73f,charred)+reflection*70*reflected.b;
            baked=base*(1-charred);
            emission={fire*254,sq(fire)*128,sq(fire)*22};
        }
        if(embers.amount>0) {
            baked*=m.amber/255.f;
            float r=baked*std::max(0,m.color.r-m.color.b);
            float g=baked*std::max(0,m.color.g-m.color.b);
            red-=r;
            green-=g;
            emission.r+=r;
            emission.g+=g;
        }
        return embers.shade(alpha,{red,green,blue},emission);
    }

    Color surface(const Material& material,float x,float y,float air,float flicker,bool coal,
                  const Fragment* piece=nullptr) const {
        float u=x*material.scale-.5f, v=y*material.scale-.5f;
        int i=int(u), j=int(v);
        if(u<0 || v<0 || i+1>=material.width || j+1>=material.height) return {};
        const Texel* p=material.tex.data()+j*material.width+i;
        float fx=u-i, fy=v-j;
        Color sum{};
        Fracture still;
        auto add=[&](const Texel& t,float k) {
            if(!t.color.a || (piece && (t.id!=piece->id ||
               (piece->side && (t.fault<0)!=(piece->side<0))))) return;
            auto c=shade(t,piece?piece->motion:still,air,flicker,y,coal);
            sum.r+=k*c.r; sum.g+=k*c.g; sum.b+=k*c.b; sum.a+=k*c.a;
        };
        add(p[0],(1-fx)*(1-fy)); add(p[1],fx*(1-fy));
        add(p[material.width],(1-fx)*fy); add(p[material.width+1],fx*fy);
        return sum;
    }

    Color sample(float x,float y) const {
        if(x<276 || x>684 || y<637 || y>792) return {};
        float u=(x-279)*768/402, v=(y-644)*768/402;
        float strip=std::clamp(u/24,0.f,31.999f);
        int i=int(strip);
        float air=heatField.sample(u,v-14), flicker=mix(light[i],light[i+1],strip-i);
        Color out;
        if(burn.collapse>0) {
            out=surface(bed,u,v-23,air,flicker,true);
            out.attenuate(step(0,.31f,burn.collapse));
        }
        if(burn.collapse<1) {
            v-=wood==Oak?8:wood==Pine?4:0;
            Color pile;
            if(pieces.empty()) pile=surface(logs,u,v,air,flicker,false);
            else {
                for(const auto& p:pieces) {
                    const auto& b=logs.bounds[p.id];
                    float a=u*p.xx+v*p.xy+p.tx, h=u*p.yx+v*p.yy+p.ty;
                    if(a<b.left || a>b.right || h<b.top || h>b.bottom) continue;
                    pile.over(surface(logs,a,h,air,flicker,false,&p));
                }
                for(const auto &chip:chips[std::clamp(int(v/32),0,9)])
                    chip.draw(pile,u,v,embers);
            }
            pile.attenuate(step(785,772,y));
            out.over(pile);
        }
        return out;
    }
};

// A second, much smaller reaction sheet escapes from the cracks between the
// front logs. The placement tracks the height of the pile as it settles.
struct Vent { float x,y,r,h; };
constexpr Vent vents[][5]={
    {{354,732,19,75},{420,741,24,94},{469,750,15,68},{536,746,18,81},{585,730,16,69}},
    {{396,753,18,65},{463,750,28,90},{591,709,22,81},{548,756,16,44},{425,711,16,75}},
    {{392,744,26,111},{491,750,32,112},{555,752,17,63},{458,700,21,85},{599,736,20,75}},
    {{370,752,12,22},{431,750,19,39},{485,766,21,31},{560,757,12,20},{603,746,16,27}}
};

// Hot vapour escapes intermittently through small gaps in the stack. Follow
// rising packets of fuel through a bending column and light the thin reaction
// zone around the outside. A poorly mixed core stays mostly transparent.
struct Jet {
    Vent root;
    float strength, wind, twist, phase;
    void draw(Color& color,float x,float y,const firelight::Palette& palette) const {
        if(strength<=0 || y>=root.y || y<root.y-1.32f*root.h) return;
        float u=x-root.x, rise=root.y-y;
        if(std::abs(u)>42+rise*.33f) return;
        float h=rise/root.h;
        float t=phase+.046f*rise;
        float swirl=noise(root.x*.4f+u*.045f,t)-.5f;
        float detail=noise(u*.12f+2.7f*swirl,t*2+swirl)-.5f;
        float fold=noise(u*.22f+swirl*5+detail,t*4+detail*2)-.5f;
        float deflection=twist*step(0,.62f,h);
        float d=u-rise*wind-deflection*(24*swirl+11*detail+4*fold);
        float radius=root.r*(.9f-h+.36f*swirl+.4f*detail+.14f*fold)*(.48f+.52f*step(0,.2f,h));
        float gap=radius-std::abs(d);
        if(gap< -6) return;
        float edge=step(-2,1,gap)*step(5,-1,gap);
        float flame=step(-1.2f,1.9f,gap)*(.85f-.62f*step(1,9,gap));
        float mixRate=step(0,.19f,h)*step(1.31f,.53f,h);
        float light=strength*mixRate*((flame+.55f*edge)*(1+.57f*detail)+.11f*step(-6,1,gap));
        float blue=.16f*strength*step(0,.07f,h)*step(.26f,.08f,h)*edge;
        firelight::RGB c{sat(light*1.64f),sat(light*.63f+.37f*blue),sat(light*light*.19f+blue)};
        if(palette.enabled) {
            float gas=strength*mixRate*step(-6,3,gap)*(.71f+.45f*swirl);
            float front=light*(1.8f-.73f*h)+.5f*blue;
            c=c.mix(palette.radiance(gas,front,.033f*light*light),palette.strength);
        }
        color.screen(c.r,c.g,c.b);
    }
};

struct Firebox {
    const Frame& f;
    Stack stack;
    float power;
    blaze::Fire fire;
    float center=480, flux=0, spill=0;
    firelight::RGB emberSpill;
    Jet jets[5];
    // Indirect light changes over centimetres. Cache it at eight-unit
    // intervals, reserving full-resolution sampling for bark and flame.
    struct Tap { float shade, bounce, scatter, halo, ember; };
    Tap field[74][83];
    Firebox(const Frame& f,int wood,const Material& logs,const Material& bed,float level):
        f(f), stack(f,wood,logs,bed,level),
        power(std::min(1.8f,level*(wood==Embers ? .20f*step(.66f,1.45f,stack.heatField.sample(384,188)) : stack.burn.flame+
              .07f*step(.53f,1,stack.burn.collapse)*stack.burn.heat*(1-.9f*stack.burn.coals)))),
        fire(f,wood,power) {
        // Meter the actual moving source before lighting walls and fuel.
        if(power>0) {
            float mass=0,moment=0, column[17]{};
            for(int j=0;j<9;j++) for(int i=-8;i<=8;i++) {
                auto c=fire.sample(480+20*i,689-23*j);
                mass+=c.g; moment+=c.g*i; column[i+8]+=c.g;
            }
            center+=20*moment/(mass+5);
            flux=stack.burn.flame*(.56f+.44f*std::clamp(mass/43,0.f,1.8f))*stack.level;
            for(int k=0;k<=32;k++) {
                float pos=std::clamp(8+(k-16)*.63f,0.f,15.999f);
                int i=int(pos);
                float local=mix(column[i],column[i+1],pos-i);
                stack.light[k]*=.81f+.137f*local;
            }
        }
        spill=.78f*flux+.22f*stack.burn.heat*stack.level;
        emberSpill=firelight::RGB{.41f,.096f,.012f}.mix(f.palette.ember(.50f),f.palette.amount);
        for(int i=0;i<5;i++) {
            auto v=vents[wood][i];
            float u=stack.burn.collapse;
            double phase=f.t*(3.65+.53*i)+i*1.7+f.seed*.053;
            float pulse=.42+.39*std::sin(phase)+.26*std::sin(phase*2.13)+.15*std::sin(phase*4.21);
            float amount=step(.19f,.86f,pulse)*std::min(1.f,power*1.7f);
            amount*=.55f+.45f*step(.63f,1.39f,stack.heatField.sample((v.x-279)*768/402,194));
            float high=v.h*(1-.59f*u)*std::min(1.25f,power)*(.56f+.65f*pulse);
            Vent root{v.x+5*float(std::sin(phase*.41)),mix(v.y,757,u),v.r*.71f,high};
            jets[i]={root,amount,.27f*f.wind(f.t)+.12f*float(std::sin(phase*.83)),
                     .61f+.78f*f.turbulence, float(std::remainder(i*83.-f.t*8.35,65536.))};
        }
        for(int j=0;j<74;j++) for(int i=0;i<83;i++)
            field[j][i]=lightAt(152+8*i,304+8*j);
        // Diffuse the actual moving light, keeping the solids sharp. Sample
        // on either side of the taps so narrow veins also illuminate the ash.
        auto diffuse=[&](float Tap::*channel,int first,int last) {
            float rows[74][83]{};
            auto blur=[](auto read) {
                return .28f*read(0)+.21f*(read(-1)+read(1))+
                       .11f*(read(-2)+read(2))+.04f*(read(-3)+read(3));
            };
            for(int j=first;j<last;j++) for(int i=3;i<80;i++)
                rows[j][i]=blur([&](int k){return field[j][i+k].*channel;});
            for(int j=std::max(3,first-3);j<std::min(71,last+3);j++) for(int i=0;i<83;i++)
                field[j][i].*channel=blur([&](int k){return rows[j+k][i];});
        };
        if(f.palette.enabled && power>0) diffuse(&Tap::halo,0,74);
        if(stack.burn.heat>0 && f.emberGlow>0) {
            for(int j=42;j<=61;j++) for(int i=16;i<=66;i++) {
                float sum=0;
                for(float y:{-2.f,2.f}) for(float x:{-2.f,2.f}) {
                    Color c=stack.sample(152+8*i+x,304+8*j+y);
                    // Meter live coals of any hue, excluding pale ash.
                    float peak=std::max({c.r,c.g,c.b});
                    sum+=step(98,255,peak)*step(52,181,peak-std::min({c.r,c.g,c.b}));
                }
                field[j][i].ember=sum*.25f*stack.burn.heat*std::min(1.35f,f.emberGlow);
            }
            diffuse(&Tap::ember,42,62);
            // Reflected light directly under each group of live coals.
            for(int i=13;i<=69;i++) {
                float radiance=0;
                for(int j=51;j<=59;j++) radiance+=field[j][i].ember;
                for(int j=60;j<=68;j++)
                    field[j][i].ember+=.16f*radiance*bell((j-61)/3.6f,0);
            }
        }
    }

    Tap lightAt(float x,float y) const {
        float dx=x-480, ax=std::abs(dx);
        float wall=f.surround.jamb ? f.surround.jamb-38 : f.lodge?236.f:f.gothic?197.f:211.f;
        float shade=(1.22f*bell(dx/222,(y-771)/9)+.51f*bell(dx/195,(y-757)/21))*step(228,177,ax);
        // The ledge catches a thin glint, the jambs a broader amber wash.
        float fall=step(326,258,ax)*step(884,840,y)*step(310,404,y);
        float jamb=bell((ax-wall)/36,(y-654)/126)*(1+(center-480)*dx*.000021f);
        float base=bell((x-center)/167,(y-799)/23);
        float haze=bell((x-center)/161,(y-619)/117);
        float bounce=fall*spill*(.45f*jamb+.32f*base+.21f*haze+.10f*bell(dx/184,(y-821)/59));
        if(f.surround.lintel) {
            // The inside bevel sees the tall flame. Lower tiles and brass
            // catch a narrower glint that moves with the flame's centroid.
            float edge=bell((y-f.surround.lintel)/19,(x-center)/172);
            float trim=bell((ax-f.surround.jamb)/13,(y-655)/151);
            float incidence=1+(center-480)*dx*.000029f;
            bounce+=.15f*flux*edge+.22f*f.surround.sheen*trim*incidence*spill;
        }
        float scatter=0;
        if(y>520 && y<800 && ax<220) {
            for(const auto &jet:jets) if(jet.strength>0) {
                auto v=jet.root;
                scatter+=jet.strength*(.19f*bell((x-v.x)/24,(y-v.y+9)/12)
                        +.09f*bell((x-v.x)/21,(y-v.y+v.h*.48f)/42));
            }
        }
        float halo=0;
        if(f.palette.enabled && power>0) {
            auto c=fire.sample(x,y,&f.palette);
            halo=std::max({c.r,c.g,c.b})*f.palette.strength*.23f;
        }
        return {sat(shade),bounce,scatter,halo,0};
    }

    Color sample(float x,float y,const Pixel& dst) const {
        float ax=std::abs(x-480);
        float u=(x-152)/8, v=(y-304)/8;
        int i=int(u), j=int(v);
        auto interp=[&](float Tap::*k) {
            return mix(mix(field[j][i].*k,field[j][i+1].*k,u-i),
                       mix(field[j+1][i].*k,field[j+1][i+1].*k,u-i),v-j);
        };
        Color out{0,0,0,interp(&Tap::shade)};
        float energy=sat(interp(&Tap::bounce)*(.59f+.0072f*dst.r));
        auto wash=f.palette.bounce(.39f,.061f);
        out.screen(energy*wash.r,energy*wash.g,energy*wash.b);
        if(f.palette.enabled) {
            auto tint=f.palette.reflected;
            float fog=interp(&Tap::halo);
            out.screen(fog*tint.r,fog*tint.g,fog*tint.b);
        }
        if(power>0 && ax<220 && y>342 && y<764) {
            auto c=fire.sample(x,y,&f.palette);
            float gate=step(220,194,ax)*step(342,372,y)*step(764,740,y);
            if(f.lodge) gate*=step(378,411,y);
            if(f.surround.lintel) gate*=step(f.surround.lintel,f.surround.lintel+23,y);
            out.screen(gate*c.r,gate*c.g,gate*c.b);
        }
        if(y>=637 && y<=792 && ax<=204) {
            auto solid=stack.sample(x,y);
            out.over(solid);
        }
        if(y>608 && y<856) {
            float glow=interp(&Tap::ember);
            out.screen(emberSpill.r*glow,emberSpill.g*glow,emberSpill.b*glow);
        }
        if(power>0 && y>490 && y<808 && ax<226) {
            float glow=interp(&Tap::scatter);
            auto c=f.palette.bounce(.31f,.044f);
            out.screen(glow*c.r,glow*c.g,glow*c.b);
            for(const auto& jet:jets) jet.draw(out,x,y,f.palette);
        }
        return out;
    }

    void draw(Point pivot,float skew) const {
        float cs=std::cos(f.angle), sn=std::sin(f.angle), scale=f.size/960;
        // Project the four corners of the active area. Inverse perspective
        // keeps the wood, local light and flame attached on angled inserts.
        float x0=f.w, y0=f.h, x1=0, y1=0;
        for(float dx:{-327.f,327.f}) for(float dy:{-171.f,405.f}) {
            float k=scale/(1+skew*dx/480);
            float x=pivot.x+k*(cs*dx-sn*dy), y=pivot.y+k*(sn*dx+cs*dy);
            x0=std::min(x0,x); x1=std::max(x1,x); y0=std::min(y0,y); y1=std::max(y1,y);
        }
        int left=std::max(0,int(x0)), right=std::min(f.w,int(x1)+1);
        int top=std::max(0,int(y0)), bottom=std::min(f.h,int(y1)+1);
        if(left>=right || top>=bottom) return;
        auto shade=[&](int i,int j) -> Color {
            float dx=(i+.5f-pivot.x)/scale, dy=(j+.5f-pivot.y)/scale;
            float u=dx*cs+dy*sn, v=dy*cs-dx*sn, w=1-skew*u/480;
            if(w<.5f || std::abs(u)>326*w || v< -170*w || v>404*w) return {};
            return sample(480+u/w,480+v/w,f.pixels[j*f.w+i]);
        };
        // During playback, very large fires can fill the entire viewport.
        // Interpolate only the premultiplied firebox layer, preserving the
        // original detail of the surround, moving smoke and passing sparks.
        int pitch=f.playback ? std::clamp(int(f.size/640+.5f),1,4) : 1;
        int cols=(right-left-1)/pitch+2, rows=(bottom-top-1)/pitch+2;
        std::vector<Color> grid;
        if(pitch>1) {
            grid.resize(cols*rows);
            #pragma omp parallel for schedule(static,4) num_threads(4)
            for(int j=0;j<rows;j++)
                for(int i=0;i<cols;i++)
                    grid[j*cols+i]=shade(std::min(right-1,left+i*pitch),std::min(bottom-1,top+j*pitch));
        }
        #pragma omp parallel for schedule(static,4) num_threads(4) if((right-left)*(bottom-top)>60000)
        for(int j=top;j<bottom;j++) {
            for(int i=left;i<right;i++) {
                Color c;
                if(pitch==1) c=shade(i,j);
                else {
                    auto row=&grid[(j-top)/pitch*cols+(i-left)/pitch];
                    float x=float((i-left)%pitch)/pitch, y=float((j-top)%pitch)/pitch;
                    c=row[0].towards(row[1],x).towards(row[cols].towards(row[cols+1],x),y);
                }
                Pixel& p=f.pixels[j*f.w+i];
                float a=f.opacity;
                p.r=byte(p.r+a*(c.r-p.r*c.a));
                p.g=byte(p.g+a*(c.g-p.g*c.a));
                p.b=byte(p.b+a*(c.b-p.b*c.a));
                p.a=byte(p.a+a*c.a*(255-p.a));
            }
        }
    }
};
} // namespace hearth
