#pragma once
#include "glass.hpp"
#include "window_aurora.hpp"
namespace glass{
struct Rand{
    uint32_t s;
    float u(){s^=s<<13;s^=s>>17;s^=s<<5;return (s>>8)/16777216.f;}
    float f(float lo,float hi){return mix(lo,hi,u());}
};
struct Air {
    float grid[256][256];
    Air(){
        Rand rnd{13373882};
        for(auto& row:grid)for(float& v:row)v=rnd.f(-1,1);
    }
    float noise(float x,float y)const{
        int a=int(floorf(x)),b=int(floorf(y));
        float u=ramp(0,1,x-a),v=ramp(0,1,y-b);
        int c=(a+1)&255,d=(b+1)&255;
        a&=255;b&=255;
        return mix(mix(grid[b][a],grid[b][c],u),mix(grid[d][a],grid[d][c],u),v);
    }
    float fractal(float x,float y)const{
        float sum=0,a=.57f;
        for(int j=0;j<5;j++){
            sum+=a*noise(x,y);a*=.534f;
            float next=1.526f*x+1.295f*y+7.81f;
            y=-1.295f*x+1.526f*y+11.33f;x=next;
        }
        return sum;
    }
    float wind(float x,float y,float t,float speed)const{
        float a=fractal(x-speed*t,y+.34f*t);
        float s=phase(t+.5f);
        float b=fractal(x-speed*s+19.1f,y+.34f*s+37.81f);
        return mix(b,a,sq(sine(t*.5f)));
    }
};
struct Particle{
    float x,age,p,radius,cycles,velocity,light,sway;
};
struct Atmosphere{
    Gate g;
    Mask mask;
    Air air;
    bool original,snow,rain,storm,blizzard,fog;
    float amount;
    vector<Particle> falling,drops;
    vector<Color> scene;
    vector<float> mist;
    int mw,mh;
    Atmosphere(Gate gate,string name,float intensity,bool useOriginal):
        g(gate),mask(g),original(useOriginal),
        snow(name=="snow"||name=="blizzard"),rain(name=="rain"||name=="storm"),
        storm(name=="storm"),blizzard(name=="blizzard"),fog(name=="fog"),
        amount(name=="none"?0:intensity),scene(g.w*g.h),mw(g.w/4+2),mh(g.h/4+2){
        mist.resize(mw*mh);
        Rand rnd{0x3454ba48};
        float count=g.w*g.h*(rain?.0049f:blizzard?.0088f:.00313f)*amount;
        if((snow||rain)&&amount>0)for(int k=0;k<count;k++){
            float depth=powf(rnd.u(),2.2f);
            float cycles=rain?floorf((11.f+rnd.f(1,9)+23*depth)*(storm?1.19f:.93f)):
                floorf(1.15f+rnd.f(.4f,1.48f)+depth*3.51f+(blizzard?.94f:0.f));
            float radius=rain?rnd.f(.37f,.71f)+depth*.59f:
                rnd.f(.53f,1.16f)+.91f*depth+1.54f*sq(depth);
            float opacity=rain?rnd.f(.079f,.301f)*(.49f+depth):
                rnd.f(.29f,.89f)*(1-.41f*sq(depth));
            float speed=rain?(storm?rnd.f(322,425):rnd.f(67,117)):
                (blizzard?rnd.f(455,780):rnd.f(65,169));
            falling.push_back({rnd.u(),rnd.u(),rnd.u(),radius,cycles,speed,opacity,rnd.f(.61f,1.3f)});
        }
        if(rain&&amount>0)for(int k=0;k<g.w*g.h*.00118f*amount;k++){
            float r=.73f+powf(rnd.u(),4.f)*rnd.f(2.87f,5.89f);
            drops.push_back({rnd.f(0,g.w),rnd.u(),rnd.u(),r,floorf(rnd.f(1.f,3.5f)),
                (r<2?0.f:rnd.f(.17f,1.f)),rnd.f(.44f,.91f),rnd.f(0,g.h)});
        }
    }
    void scatter(float t){
        if(amount<=0)return;
        float speed=blizzard?7.7f:storm?5.15f:fog?1.75f:1.34f;
        #pragma omp parallel for num_threads(4) schedule(static)
        for(int j=0;j<mh;j++)for(int i=0;i<mw;i++){
            float x=i*4.f,y=j*4.f,v=y/g.h;
            float a=air.wind(x*.0056f,y*.014f+.0011f*x,t,speed);
            float b=air.wind(x*.009f+41.3f,y*.029f+.47f*a,t,speed*1.52f);
            float cloud=ramp(-.56f,.71f,.74f*a+.42f*b);
            float horizon=expf(-sq((v-.51f)*2.94f));
            if(fog)mist[j*mw+i]=amount*(.118f+(.25f+.82f*cloud)*(.37f+.64f*horizon));
            else if(blizzard)mist[j*mw+i]=amount*(.196f+.43f*cloud+.097f*horizon);
            else if(storm)mist[j*mw+i]=amount*(.115f+.209f*cloud+.075f*horizon);
            else mist[j*mw+i]=amount*(.039f+.115f*cloud)*(.41f+.65f*horizon);
        }
    }
    float fogDensity(int x,int y)const{
        int i=(y/4)*mw+x/4;
        float u=float(x%4)*.25f,v=float(y%4)*.25f;
        return mix(mix(mist[i],mist[i+1],u),mix(mist[i+mw],mist[i+mw+1],u),v);
    }
    void environment(const Buffer& room,const Buffer& outside,float t,const northern::Aurora& sky){
        scatter(t);
        // Broad, cloud-diffused thunderhead light, with long afterglow.
        float flash=storm?amount*(.43f*expf(-sq((t-.286f)*54))
                                +.24f*expf(-sq((t-.714f)*34))):0.f;
        Color light=storm?Color{112,133,158}:rain?Color{142,162,176}:
            fog?Color{193,206,213}:Color{173,195,214};
        float occlusion=amount*(storm?.32f:rain?.119f:blizzard?.081f:0);
        #pragma omp parallel for num_threads(4) schedule(static)
        for(int y=0;y<g.h;y++)for(int x=0;x<g.w;x++){
            int i=y*g.w+x;
            RGB pixel=original?room[(y+g.top)*W+x+g.left]:outside[i];
            if(sky.active())sky.illuminate(pixel,(x+.5f)/g.w,(y+.5f)/g.h);
            Color c=color(pixel);
            float m=fogDensity(x,y);
            float brightness=.59f+.46f*ramp(16,169,c.luma());
            Color shade=light*brightness;
            c=c*(1-occlusion);
            c=mix(c,shade,m);
            scene[i]=mix(c,{213,226,244},flash*(1-.59f*y/g.h));
        }
    }
    // Integrate the shutter as a capsule in screen space. A linear fade
    // along each rain streak makes its leading edge slightly brighter.
    void streak(float x,float y,float sx,float sy,float r,float opacity){
        int first=max(0,int(y-2*r)),last=min(g.h-1,int(y+sy+2*r+1));
        float slope=sx/max(.01f,sy),inv=1/(sq(sx)+sq(sy)+.0001f);
        float margin=r*(2+fabsf(slope)),ir=1/sq(r);
        Color light=rain?Color{196,218,232}:Color{230,242,255};
        for(int j=first;j<=last;j++){
            float b=j-y,cx=x+clamp(b,0.f,sy)*slope;
            int lo=max(0,int(cx-margin)),hi=min(g.w-1,int(cx+margin+1));
            for(int i=lo;i<=hi;i++){
                float a=i-x;
                float u=saturate((a*sx+b*sy)*inv);
                float q=(sq(a-u*sx)+sq(b-u*sy))*ir;
                if(q>4.42f)continue;
                float strength=opacity*expf(-q)*(rain?.33f+.67f*u:1.f);
                Color& c=scene[j*g.w+i];
                c=mix(c,light,strength);
            }
        }
    }
    void precipitation(float t){
        for(const auto& p:falling){
            float a=phase(p.age+t*p.cycles);
            float h=g.h+136,w=g.w+168;
            float y=h*a-68;
            float gust=blizzard?82.f:storm?27.f:rain?5.f:13.f;
            float angle=t+.31f*y/g.h;
            float wave=3*a+p.p;
            float drift=rain?.87f:p.sway*(blizzard?24.1f:13.4f);
            float x=p.x*w+a*p.velocity+drift*sine(wave)+gust*sine(angle)+.22f*gust*cosine(3*t+p.p);
            x=phase(x/w)*w-84;
            float shutter=rain?.42f:.37f;
            float sy=h*p.cycles/N*shutter;
            float sx=sy*(p.velocity+tau*(3*drift*cosine(wave)+gust*(.31f+1.f/p.cycles)*cosine(angle)))/h;
            float op=p.light*(rain?1.f:.86f+.14f*sine(p.p+t*11));
            streak(x,y,sx,sy,p.radius,op*(.45f+.77f*sqrtf(amount)));
        }
    }
    // Water beads condense, gather mass and slide slowly down the pane.
    // Sample the outside through a curved cap and reflect the bright sky.
    void droplets(float t){
        for(const auto& p:drops){
            float age=phase(t*p.cycles+p.age);
            float gain=ramp(0,.16f,age)*ramp(1,.71f,age);
            float slide=p.velocity*(storm?233:134)*ramp(.35f,1,age);
            float r=p.radius*(.31f+.69f*ramp(0,.46f,age));
            float x=p.x+2.13f*sine(.019f*slide+p.p),y=p.sway+slide;
            float height=r*(1+.42f*p.velocity);
            if(y-height>g.h||gain<=.001f)continue;
            for(int j=max(0,int(y-height));j<=min(g.h-1,int(y+height+1));j++){
                for(int i=max(0,int(x-r));i<=min(g.w-1,int(x+r+1));i++){
                    float u=(i-x)/r,v=(j-y)/height;
                    float q=u*u+v*v;
                    if(q>1)continue;
                    float lens=1.37f+.64f*sqrtf(1-q);
                    int sx=clamp(int(x-lens*u*r),0,g.w-1),sy=clamp(int(y-lens*v*height),0,g.h-1);
                    Color c=scene[sy*g.w+sx];
                    float glint=expf(-21.f*(sq(u+.19f)+sq(v-.63f)));
                    c=c*(.86f+.18f*v)+Color{144,170,184}*(glint+.036f);
                    auto& px=scene[j*g.w+i];
                    px=mix(px,c,p.light*gain*ramp(1,.65f,q)*(.61f+.37f*amount));
                }
            }
        }
    }
    void compose(const Buffer& room,const Buffer& outside,Buffer& frame,float t,int aurora,float brightness,
                 const float* colors=nullptr){
        northern::Aurora sky(aurora,brightness,73,t,colors);
        if(original&&amount==0&&!sky.active())return;
        if(sky.active())sky.mask(original?room.data()+g.top*W+g.left:outside.data(),
                                 original?W:g.w,g.w,g.h);
        environment(room,outside,t,sky);
        precipitation(t);
        if(rain)droplets(t);
        #pragma omp parallel for num_threads(4) schedule(static)
        for(int y=0;y<g.h;y++)for(int x=0;x<g.w;x++){
            int i=y*g.w+x,k=(y+g.top)*W+x+g.left;
            const Surface& glass=mask.panes[i];
            if(glass.coverage==0 && (original || glass.rim==0))continue;
            if(original){
                float transmission=glass.coverage*(1-mask.originalLead(room,k,x,y));
                frame[k]=bytes(mix(color(room[k]),scene[i],transmission));
            }else{
                frame[k]=bytes(glass.composite(color(room[k]),scene[i],outside,g,x,y));
            }
        }
    }
};
}
