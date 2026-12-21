#pragma once
// Local animation on a straight-alpha object plate. The filter is evaluated
// before the editor's rotation, fade and translation, so attachments follow
// the object. Every state is a pure function of source time (including seeks).
#include "frame.hpp"
#include <istream>
#include <string>

namespace atelier {
using firelight::smooth;
constexpr float tau = 6.28318530718f;
inline float sq(float x) { return x*x; }
inline float unit(float x) { return std::clamp(x,0.f,1.f); }
inline float fract(float x) { return x-std::floor(x); }
inline uint8_t byte(float x) { return uint8_t(std::clamp(x+.5f,0.f,255.f)); }
inline float noise(unsigned k) {
    k ^= k >> 16; k *= 0x7feb352dU; k ^= k >> 15; k *= 0x846ca68bU; k ^= k >> 16;
    return (k & 65535)/65535.f;
}
constexpr Pixel gold{255,181,81,255}, ivory{255,246,218,255}, blue{153,219,255,255};
inline void over(Pixel& p, Pixel color, float opacity) {
    if (opacity < .001f) return;
    float a=unit(opacity), b=p.a*(1-a)/255, alpha=a+b, m=a/alpha;
    p={byte(p.r+(color.r-p.r)*m),byte(p.g+(color.g-p.g)*m),
       byte(p.b+(color.b-p.b)*m),byte(alpha*255)};
}

struct Plate {
    Pixel *pixels;
    int w,h;
    float x,y,r,phase,seed;
    Pixel& at(int i,int j) const { return pixels[j*w+i]; }
    int left(float n) const { return std::clamp(int(n),0,w); }
    int top(float n) const { return std::clamp(int(n),0,h); }

    void spot(float cx,float cy,float rx,float ry,Pixel tint,float gain,float soft=1) const {
        if (gain<.001f) return;
        rx=std::max(1.f,rx); ry=std::max(1.f,ry);
        for(int j=top(cy-ry);j<top(cy+ry+1);++j) {
            float b=1-sq((j+.5f-cy)/ry);
            for(int i=left(cx-rx);i<left(cx+rx+1);++i) {
                float f=b-sq((i+.5f-cx)/rx);
                if (f>0) over(at(i,j),tint,gain*smooth(f/soft));
            }
        }
    }
    void light(float cx,float cy,float rad,float amount,Pixel color=gold) const {
        spot(cx,cy,rad,rad,color,.14f*amount);
        spot(cx,cy,rad*.57f,rad*.57f,color,.28f*amount);
        spot(cx,cy,rad*.28f,rad*.28f,ivory,.54f*amount);
    }
    void line(float a,float b,float c,float d,float radius,Pixel color,float gain=1) const {
        float dx=c-a,dy=d-b,scale=1/std::max(.01f,dx*dx+dy*dy);
        for(int j=top(std::min(b,d)-radius-1);j<top(std::max(b,d)+radius+2);++j)
            for(int i=left(std::min(a,c)-radius-1);i<left(std::max(a,c)+radius+2);++i) {
                float u=i+.5f-a,v=j+.5f-b,t=unit((u*dx+v*dy)*scale);
                float dist=std::sqrt(sq(u-t*dx)+sq(v-t*dy));
                over(at(i,j),color,gain*unit(radius+.56f-dist));
            }
    }
    void clock(const std::string& state, double t) const {
        // One long-running clock, restarted only by a timed trigger.
        double time=state=="tick"? std::floor(t+1e-6) : state=="fast"? 600*t :
                    state=="rewind"? -120*t : t;
        auto hand=[&](double a,float length,float width, Pixel color) {
            float dx=std::sin(a)*r,dy=-std::cos(a)*r;
            line(x-.10f*dx,y-.10f*dy,x+length*dx,y+length*dy,std::max(.56f,r*width),color);
        };
        hand(tau*(10.17+time/3600)/12,.49f,.032f,{51,35,24,255});
        hand(tau*(10+time/60)/60,.716f,.020f,{47,30,18,255});
        hand(tau*(35+time)/60,.835f,.009f,{172,42,23,255});
        spot(x,y,.049f*r,.049f*r,gold,1,.2f);
    }
    void steam(float gain,bool jet=false,bool boil=false) const {
        // Follow parcels of vapour as they cool. Spread grows with altitude.
        float rise=std::min(y*.96f,r*(jet?4.3f:3.15f));
        int plumes=boil?6:jet?2:3;
        for(int k=0;k<plumes;k++) {
            float a=k*2.39996f+seed,base=x+(jet?.10f:.66f)*r*std::cos(a);
            for(int j=top(y-rise);j<top(y);j++) {
                float t=(y-j)/std::max(1.f,rise);
                float f=2.5f*tau*t-phase*(jet?6:3)+a;
                // Half of three turns would flip the curl at the loop seam.
                // The broad bend makes one turn, or three for the faster jet.
                float bend=.5f*(f+(jet?0.f:phase));
                float curl=std::sin(bend+.52f*std::sin(f+phase))+.36f*std::cos(f+a);
                float center=base+r*t*(.57f*curl+(jet?-.93f:.26f));
                float width=std::max(1.5f,r*(.14f+.56f*t)*(.92f+.22f*std::sin(f)));
                float strength=gain*(jet?.58f:boil?.31f:.36f)*smooth(t*10)*(1-t)*(.82f+.18f*std::sin(f));
                for(int i=left(center-width);i<left(center+width+1);i++)
                    over(at(i,j),{231,230,221,255},strength*smooth(1-sq((i+.5f-center)/width)));
            }
        }
    }
    void candle(bool gust,bool snuff) const {
        float t=phase/tau;
        float fuel=snuff ? 1-smooth((t-.22f)*16)+smooth((t-.74f)*8) : 1;
        if (snuff) steam((1-fuel)*1.25f);
        if (fuel<=.001f) return;
        float flicker=.09f*std::sin(phase*13+seed)+.077f*std::sin(phase*23);
        float wind=.11f*std::sin(phase*4+seed)+flicker+(gust?.84f*std::sin(phase*2):0);
        float size=r*fuel*(1.19f+flicker-.33f*std::abs(wind));
        light(x,y-size*.42f,r*2.16f,fuel*(1.14f+flicker),{255,146,33,255});
        for(int j=top(y-size);j<top(y+size*.08f);j++) {
            float u=(y-j-.5f)/std::max(.1f,size);
            float mid=x+size*(wind*u*u+.034f*std::sin(u*8-phase*7)*u);
            float width=std::max(1.f,r*fuel*.279f*std::sqrt(unit((u+.07f)*3))*(1-u));
            for(int i=left(mid-width-1);i<left(mid+width+2);i++) {
                float f=1-std::abs(i+.5f-mid)/width;
                auto& p=at(i,j);
                over(p,{255,116,7,255},smooth(f*4));
                over(p,ivory,smooth(f*1.92f-u*.82f));
                if(u<.19f) over(p,{87,117,230,255},smooth((.19f-u)*5)*unit(f*2));
            }
        }
    }
    void shine(const std::string& state) const {
        float a=phase+seed, ca=std::cos(a),sa=std::sin(a);
        bool flame=state=="fire", sun=state=="window", leaves=state=="dapple", prism=state=="prism";
        float flicker=.32f*std::sin(phase*7+seed)+.22f*std::cos(phase*11)+.17f*std::sin(phase*18);
        for(int j=0;j<h;j++) {
            float v=(j+.5f)/h;
            for(int i=0;i<w;i++) {
                auto& p=at(i,j);
                if(!p.a) continue;
                float u=(i+.5f)/w,b=u+.32f*v,amount=0;
                Pixel tint=ivory;
                if(flame) {
                    amount=(1-u)*(.29f+.21f*flicker+.11f*std::sin(phase*3+v*4));
                    tint={255,125,47,255};
                } else if(sun) {
                    float s=b-.72f+.58f*ca;
                    amount=.31f*smooth((.30f-std::abs(s))*28)*smooth((std::abs(s)-.017f)*50)
                        *smooth((std::abs(v-.46f)-.026f)*45);
                } else if(leaves) {
                    float d=std::sin(u*29+v*17+sa*2)+std::cos(v*35-u*14+ca)+std::sin(v*12+u*31+ca);
                    amount=.42f*smooth(d+.17f);
                    tint={37,43,18,255};
                } else {
                    float f=(b-.65f+.84f*ca)*(prism?5:10);
                    amount=.58f*std::exp(-f*f);
                    if(prism) tint={byte(140+117*std::sin(4*f)),byte(160+92*std::cos(4*f)),byte(145-108*std::sin(4*f)),255};
                }
                p.r=byte(p.r+(tint.r-p.r)*amount);
                p.g=byte(p.g+(tint.g-p.g)*amount);
                p.b=byte(p.b+(tint.b-p.b)*amount);
            }
        }
    }
    void particles(const std::string& state) const {
        bool bugs=state=="firefly", gems=state=="sparkle";
        float size=std::min(w,h);
        for(int k=0;k<(bugs?9:26);k++) {
            float start=noise(k+49)*tau, t=fract((phase+start)/tau);
            float cx=w*(.13f+.73f*noise(k+29)+.083f*std::sin(2*phase+start));
            float cy=h*(.83f-.72f*t);
            float opacity=std::sin(t*tau*.5f);
            float dot=std::max(1.25f,size*(bugs?.012f:.006f));
            if(gems) {
                cx=x+(noise(k+41)-.5f)*.73f*w;cy=y+(noise(k+27)-.5f)*.68f*h;
                if(cx<0 || cy<0 || cx>=w || cy>=h || at(int(cx),int(cy)).a<60)continue;
                float flash=std::pow(unit(std::cos(phase*2+start)),12);
                light(cx,cy,dot*12,flash,blue);
                spot(cx,cy,dot*7,dot,ivory,flash);spot(cx,cy,dot,dot*7,ivory,flash);
            } else {
                if(bugs) {
                    cy=h*(.15f+.61f*noise(k+91)+.11f*std::sin(phase+start));
                    opacity=sq(.55f+.44f*std::cos(3*phase+start));
                    light(cx,cy,dot*6,opacity,{228,255,93,255});
                }
                spot(cx,cy,dot,dot,ivory,opacity);
            }
        }
    }
    void fountain(const std::string& state) const {
        for(int k=0;k<28;k++) {
            float off=noise(k+21), t=fract(phase/tau*3+off), side=noise(k+57)*2-1;
            if(state=="ripple" || k<5) {
                if(k>=5) break;
                float rad=t*.69f*r;
                float dx=x+side*r*.26f;
                for(int i=left(dx-rad);i<left(dx+rad);i++) {
                    float dy=.20f*std::sqrt(std::max(0.f,rad*rad-sq(i-dx)));
                    for(float b:{y+dy,y-dy})
                        if(b>=0 && b<h) over(at(i,int(b)),blue,(1-t)*.79f);
                }
            } else if(state=="rain") {
                float cx=x+(side+.14f*t)*r, cy=y-(1-t)*y;
                line(cx,cy,cx+r*.02f,cy+.105f*r,.62f,blue,.8f);
            } else {
                float cx=x+side*t*r*.84f,cy=y-std::min(y*.91f,r)*4*t*(1-t)*(.51f+.48f*off);
                spot(cx,cy,.027f*r,.041f*r,blue,.82f);
            }
        }
    }
    void screen(const std::string& state, double t) const {
        for(int j=top(y-r*.72f);j<top(y+r*.72f);j++) {
            float row=(j-y)/r;
            float v=fract(.5f+row*.675f+(state=="roll"?phase*2/tau:0));
            for(int i=left(x-r);i<left(x+r);i++) {
                float u=(i-x)/r;
                float edge=unit(18*(1-std::pow(std::abs(u),6.f)-std::pow(std::abs(row*1.38f),6.f)));
                Pixel color;
                if(state=="snow") {
                    auto n=byte(230*noise(i*3253u+j*41u+unsigned(t*25)));
                    color={n,n,n,255};
                } else {
                    float mountain=.59f+.06f*std::sin(u*11+phase)+.12f*std::sin(4*u+phase);
                    color=v>mountain?Pixel{35,54,81,255}:Pixel{byte(74+v*237),byte(99+v*114),151,255};
                    if(sq(u-.37f*std::cos(phase))+sq((v-.36f)*1.48f)<.016f)color=ivory;
                }
                float bar=sq(std::cos(v*3.14159f-phase*1.5f));
                over(at(i,j),color,edge*(.73f+.21f*bar-.15f*(j&1)));
            }
        }
    }
    // A flexible plant bends above the soil. Compression is constrained at
    // the floor and a speaker's suspension moves only inside its surround.
    void deform(const std::string& state) const {
        bool plant=state=="breeze" || state=="gust", cone=state=="bass" || state=="tremolo";
        bool press=state=="compress", drop=state=="settle";
        float t=phase/tau, amp=std::sin(phase*4),att=std::exp(-6*t);
        float knock=std::sin(t*52)*att;
        float push=state=="bass"?std::pow(unit(std::sin(phase*8)),3.f):std::sin(phase*26)*.56f;
        float bounce=state=="beat"?sq(std::sin(phase*4))*.032f:drop?.044f*sq(std::sin(phase*.5f))*std::abs(std::sin(phase*2.5f)) : 0;
        float jitter=state=="shake"?knock*.024f:state=="vibrate"?.011f*std::sin(phase*26)*sq(amp):0;
        std::vector<Pixel> src(pixels,pixels+size_t(w)*h);
        for(int j=0;j<h;j++) {
            float dx=w*jitter,dy=h*bounce;
            if(plant) {
                float flex=unit((y-j)/std::max(1.f,y));
                dx=w*sq(flex)*(state=="gust"?.073f:.029f)*
                    (.72f*std::sin(2*phase-1.3f*flex+seed)+.26f*std::sin(5*phase+flex*3));
            }
            if(press)dy=-.084f*(h-j)*sq(std::sin(phase)) * smooth(3.*j/h);
            for(int i=0;i<w;i++) {
                float u=i+dx,v=j+dy;
                if(cone) {
                    float dist=(sq(i-x)+sq(j-y))/sq(r);
                    if(dist>1)continue;
                    float m=push*.34f*sq(1-dist);
                    u-=m*(i-x); v-=m*(j-y);
                }
                int a=int(std::floor(u)),b=int(std::floor(v));
                float red=0,green=0,bl=0,alpha=0;
                for(int l=std::max(b,0);l<=std::min(h-1,b+1);l++)
                    for(int k=std::max(a,0);k<=std::min(w-1,a+1);k++) {
                        auto p=src[l*w+k];
                        float weight=(1-std::abs(u-k))*(1-std::abs(v-l))*p.a;
                        red+=weight*p.r;green+=weight*p.g;bl+=weight*p.b;alpha+=weight;
                    }
                at(i,j)=alpha>.01f?Pixel{byte(red/alpha),byte(green/alpha),byte(bl/alpha),byte(alpha)}:Pixel{};
            }
        }
        if(cone) light(x,y,.74f*r,.46f+.36f*push,blue);
    }
    void electric(const std::string& state) const {
        float t=phase/tau, wave=.5f+.5f*std::sin(phase);
        float gain=.85f+.52f*wave;
        if(state=="surge") gain=1.76f*smooth((t-.09f)*16)*smooth((.88f-t)*3.1f);
        if(state=="beacon")gain=1.95f*smooth((std::cos(phase*4)-.25f)*4);
        if(state=="faulty")gain=1.45f*unit(.48f+std::sin(phase*17+seed)+.61f*std::sin(phase*39));
        if(state=="signal")gain=1.65f*sq(std::sin(phase*6));
        if(state=="flash" || state=="burst" || state=="timer") {
            float beat=fract((t+(state=="timer"?.2f:0.f))*(state=="burst"?4:1));
            float flash=std::exp(-24*beat);
            if(state=="timer" && t<.79f)
                light(x,y,r*1.42f,sq(std::sin(phase*6)),{255,50,15,255});
            else light(x,y,std::min(w,h)*.55f,flash*3,blue);
            spot(x,y,r,.78f*r,ivory,flash);
            return;
        }
        light(x,y,r*1.97f,gain);
    }
};

#include "kinetics.hpp"

struct Animation {
    struct Event { double start, end; std::string state; };
    double clock=0,speed=1,period=0;
    float u=.5f,v=.5f,r=.2f,seed=0;
    std::vector<Event> loop,cues;
    std::string kind;
    float exposure=1,contact=0;
    float steamStrength=1;
    double steamSeconds=0;
    std::vector<uint8_t> shade;
    int floor=0;

    // Trace the lowest opaque point of each strip. Feet get separate dark
    // contacts, while the broad shadow below the body is much softer.
    void ground(Pixel *pixels,int w,int h) {
        if (shade.empty()) {
            int bottom=0,left=w,right=0;
            std::vector<int> foot(w,-1);
            for(int x=0;x<w;++x) {
                for(int y=h-1;y>=0;y--) {
                    if(pixels[y*w+x].a<90)continue;
                    foot[x]=y; bottom=std::max(bottom,y);
                    left=std::min(left,x); right=std::max(right,x);
                    break;
                }
            }
            if(right<=left)return;
            floor=std::max(0,bottom-int(.16f*h)-1);
            shade.resize(size_t(h-floor)*w);
            int blur=std::max(1,int(.018f*w));
            float mid=(right+left)*.5f, half=(right-left)*.54f;
            float depth=std::max(1.f,std::min(.071f*w,.11f*h));
            for(int x=0;x<w;++x) {
                int near=foot[x];
                for(int a=std::max(0,x-blur);a<=std::min(w-1,x+blur);++a)
                    near=std::max(near,foot[a]-std::abs(a-x));
                float base=sq((x-mid)/half);
                float fade=smooth((bottom-near)/depth);
                for(int y=floor;y<h;y++) {
                    float penumbra=.63f*smooth(1-base-sq((y-bottom+.45f*depth)/depth));
                    float edge=.82f*(1-fade)*smooth(1-sq((y-near)/(.36f*depth+1)));
                    shade[(y-floor)*w+x]=byte(255*contact*unit(penumbra+edge)*smooth((h-y-1)/(.32f*depth)));
                }
            }
        }
        for(int j=floor;j<h;j++)for(int i=0;i<w;i++) {
            auto a=shade[(j-floor)*w+i];
            auto& p=pixels[j*w+i];
            if(a && p.a<255) {
                Pixel temp{15,9,6,a};
                over(temp,p,p.a/255.f);
                p=temp;
            }
        }
    }

    bool read(std::istream& in) {
        int n,m;
        if (!(in>>clock>>speed>>u>>v>>r>>seed>>n>>m>>kind>>exposure>>contact) || n<1 || n>12 || m<0 || m>256 ||
            speed<.5 || speed>2 || u<0 || u>1 || v<0 || v>1 || r<=0 || r>4) return false;
        if(kind=="steam" && (!(in>>steamStrength>>steamSeconds) ||
            !(steamStrength>=0 && steamStrength<=1.5f && steamSeconds>=0 && steamSeconds<=43200))) return false;
        loop.resize(n);cues.resize(m);period=0;
        for(auto& e:loop) {
            double duration;
            if(!(in>>duration>>e.state) || duration<=0)return false;
            e.start=period;e.end=period+=duration;
        }
        for(auto& e:cues) {
            double duration;
            if(!(in>>e.start>>duration>>e.state) || duration<=0)return false;
            e.end=e.start+duration;
        }
        return true;
    }

    void draw(Pixel *pixels,int w,int h,double elapsed) {
        // A cue can restart an animation, but a cooling cup keeps its source
        // age through cue changes, six-second loops, trims and timeline cuts.
        const double age=std::max(0.,clock+elapsed*speed);
        double t=age;
        const Event *chosen=nullptr;
        for(auto it=cues.rbegin();it!=cues.rend();++it)
            if(t+1e-7>=it->start && t+1e-7<it->end) { chosen=&*it; t=std::max(0.,t-it->start); break; }
        if(!chosen) {
            double local=std::fmod(t+1e-7,period);
            for(auto& e:loop) if(local<e.end) {chosen=&e;break;}
        }
        if(!chosen || w<1 || h<1)return;
        if(exposure!=1) {
            for(int i=0;i<w*h;i++) {
                auto& p=pixels[i];
                if(!p.a)continue;
                p.r=byte(p.r*exposure);p.g=byte(p.g*exposure);p.b=byte(p.b*exposure);
            }
        }
        if(contact>0)ground(pixels,w,h);
        const auto& s=chosen->state;
        Plate p{pixels,w,h,u*w,v*h,std::max(1.f,r*w),float(tau*std::fmod(t,6.)/6),seed*.715f};
        if(kind=="piano" || kind=="compass" || kind=="spindle" || kind=="wheel") {
            if(s!="still")kinetic(p,s);
            else if(kind=="compass" || kind=="spindle")kinetic(p,kind+"_stop");
            return;
        }
        if(kind=="radio") {
            tuning(p,s=="tune");
            if(s=="tune" || s=="still")return;
        }
        if(s=="still") {
            if(kind=="clock")p.clock("tick",0);
            return;
        }
        if(s=="tick" || s=="sweep" || s=="fast" || s=="rewind")p.clock(s,t);
        else if(s=="flame" || s=="draft" || s=="snuff")p.candle(s=="draft",s=="snuff");
        else if(s=="steam" || s=="whistle" || s=="simmer") {
            float gain=steamStrength;
            if(steamSeconds>0)gain*=smooth(4*(1-age/steamSeconds));
            if(gain>0)p.steam(gain,s=="whistle",s=="simmer");
        }
        else if(s=="fire" || s=="window" || s=="dapple" || s=="prism" || s=="sheen")p.shine(s);
        else if(s=="pollen" || s=="firefly" || s=="sparkle")p.particles(s);
        else if(s=="ripple" || s=="rain" || s=="jet")p.fountain(s);
        else if(s=="scan" || s=="snow" || s=="roll")p.screen(s,t);
        else if(s=="breeze" || s=="gust" || s=="compress" || s=="settle" || s=="shake" ||
                s=="beat" || s=="vibrate" || s=="bass" || s=="tremolo")p.deform(s);
        else p.electric(s);
    }
};
} // namespace atelier
