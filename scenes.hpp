#pragma once
#include "frame.hpp"
#include "canopy.hpp"
#include "scintillation.hpp"
#include "weather_scene.hpp"
#include "estate.hpp"
#include <cstring>
#include <optional>

namespace scenery {

// Water animations use different shorelines in their source photographs.
inline float shoreline(int id) {
    return id==2 ? .60f : id==3 || id==54 ? .636f : id==53 ? .72f : .522f;
}

class SceneMotion {
    int w,h,id;
    air::Weather airspace;
    std::optional<Canopy> canopy;
    std::optional<Scintillation> lights;

    // Optical point spread with a soft shoulder, also for defocused insects.
    void glow(Pixel* dst, float x, float y, float rx, float ry,
              float power, float r, float g, float b) const {
        using namespace air;
        if(power<.003f) return;
        rx=std::max(.69f,rx); ry=std::max(.69f,ry);
        for(int j=std::max(0,int(y-2*ry));j<h && j<=y+2*ry;++j)
            for(int i=std::max(0,int(x-2*rx));i<w && i<=x+2*rx;++i) {
                float d=sq((i-x)/rx)+sq((j-y)/ry);
                if(d<4) tint(dst[j*w+i],std::min(1.f,power*std::exp(-d)),r,g,b);
            }
    }

    void particles(Pixel* dst,float t,float strength) const {
        using namespace air;
        bool summer=id==11, sand=id==14;
        int count=int((summer?116:sand?1400:310)*strength);
        for(int i=0;i<count;++i) {
            auto p=airspace.motes[i];
            float a=cycle(t+p.phase), f=tau*a, z=p.z, size=(.68f+2.4f*z)*w/1920;
            float life=ease(5*a)*ease(5-5*a);
            if(summer) {
                // Independent curved flight paths and short, unsynchronised
                // lantern pulses. Only the insect itself emits a bright core.
                float x=w*(.12f+.75f*p.x+(.02f+.055f*z)*std::sin(f+p.y*5)+.01f*std::sin(4*f));
                float y=h*(.54f+.26f*p.y+.057f*std::cos(2*f+p.speed*6)+.021f*std::sin(5*f));
                float pulse=cycle((3+int(4*p.speed))*a+.13f*std::sin(f*2));
                float gain=ease(pulse*9)*ease((.37f-pulse)*4)*(.46f+z*.77f);
                glow(dst,x,y,size*6,size*6,.21f*gain,195,215,43);
                glow(dst,x,y,size,size,1.75f*gain,252,255,133);
            } else if(sand) {
                float x=cycle(p.x+a*.31f);
                if(x<.33f || x>.96f) continue;
                float y=.98f-.83f*x-.125f*p.y*p.y-.021f*std::sin(f*3);
                glow(dst,x*w,y*h,size*2,size*.36f,.35f*life,255,188,121);
            } else {
                float x=cycle(p.x+.13f*a+.016f*std::sin(f*2+8*p.y));
                float y=p.y+.058f*std::sin(f+p.speed*5)-.07f*a;
                float power=life*ease(1.2f-std::abs(x-(id==10?.74f:.5f))*(id==10?5:2));
                glow(dst,x*w,y*h,size,size,power*(.45f+.25f*std::cos(f*3)),255,240,190);
            }
        }
    }

    void meteors(Pixel* dst,float t,float strength) const {
        // Trails end in clear sky on the respective sides of the arch.
        const float paths[][5]={{.127f,.91f,.064f,-.17f,.16f},{.64f,.35f,.03f,.15f,.13f}};
        for(auto& m:paths) {
            float age=(t-m[0])*24;
            if(age<0 || age>1.28f) continue;
            int samples=std::max(6,w/16);
            for(int i=0;i<samples;++i) {
                float u=float(i)/samples, q=age-u*.28f;
                float power=strength*(1-u)*air::ease(q*6)*air::ease((1-q)*3);
                glow(dst,w*(m[1]+q*m[3]),h*(m[2]+q*m[4]),w*.00064f,w*.00064f,power,215,235,255);
            }
        }
    }

    void northern(Pixel* dst,float t,float strength) const {
        // Modulate emission along the existing curtain, in tilted columns.
        using namespace air;
        std::vector<float> light(w+h);
        for(int k=0;k<w+h;++k) {
            float x=float(k)/w;
            light[k]=strength*(.21f*std::sin(23*x-t*tau)+.096f*std::sin(83*x-t*2*tau)
                              +.06f*std::sin(153*x+t*3*tau));
        }
        for(int y=0;y<int(.54f*h);++y) for(int x=0;x<w;++x) {
            auto& p=dst[y*w+x];
            float emit=std::max(0.f,p.g-.81f*p.r-9);
            float s=light[x+int(y*.34f)]*emit;
            p.r=byte(p.r+.54f*s); p.g=byte(p.g+s); p.b=byte(p.b+.65f*s);
        }
    }

    // A perspective grid of travelling wave slopes. Sample reflected light
    // only below the shoreline and clear of the near rocks. Angular speeds
    // are integral multiples of the loop frequency.
    void water(const Pixel* src, Pixel* dst,float t,float amount,float glints) const {
        using namespace air;
        float level=shoreline(id);
        float zoom=w/1280.f;
        for(int y=int(h*level);y<h;++y) {
            float v=float(y)/h, d=(v-level)/(1-level);
            float depth=ease(10*d)*(.33f+.67f*d);
            float shore=id==2?std::max(0.f,1.44f*(v-.695f)):id==3?std::max(.035f,1.99f*(v-.702f)):0;
            if(id==3 && v<.685f) shore=.27f;
            float k=1/(.37f+d);
            float a=std::sin(93*k+tau*t*6), b=std::sin(175*k-tau*t*11);
            float c=std::cos(39*k+tau*t*4);
            // Interpolate short wave segments instead of running
            // trigonometric functions at every pixel in a UHD export.
            int step=std::max(1,int(4*zoom));
            auto slope=[&](int x) {
                float u=float(x)/w;
                return Point{a*std::sin(71*u*k+tau*t*3)+c*std::cos(33*u*k-tau*t*2),
                             b*std::sin(103*u*k-tau*t*4)+.68f*std::cos(41*u*k+tau*t*3+19*k)+a*.51f};
            };
            int begin=std::max(0,int(shore*w));
            Point last=slope(begin);
            for(int start=begin;start<w;start+=step) {
                auto next=slope(start+step);
                for(int x=start;x<w && x<start+step;++x) {
                    float u=float(x)/w, p=float(x-start)/step;
                    float cover=depth*ease((u-shore)*33);
                    if(id==3) cover*=ease((.78f+.22f*u-v)*32);
                    float dx=mix(last.x,next.x,p),dy=mix(last.y,next.y,p);
                    float amp=cover*amount*zoom*(id==12?3.6f:id==53?4.6f:id==54?2.f:2.7f);
                    float sx=std::clamp(x+amp*dx,0.f,float(w-1));
                    float sy=std::clamp(y+amp*dy,0.f,float(h-1));
                    int i=std::min(w-2,int(sx)),j=std::min(h-2,int(sy));
                    const Pixel* q=src+j*w+i;
                    float hot=glints*cover*sq(std::max(0.f,dy+.5f*dx-1.32f))*74;
                    float sheen=cover*amount*(dx+dy)*(id==12?7.f:2.4f)+hot;
                    auto channel=[&](uint8_t Pixel::*f) {
                        return byte(mix(mix(q->*f,q[1].*f,sx-i),mix(q[w].*f,q[w+1].*f,sx-i),sy-j)+sheen);
                    };
                    dst[y*w+x]={channel(&Pixel::r),channel(&Pixel::g),channel(&Pixel::b),255};
                }
                last=next;
            }
        }
    }

    void beacon(Pixel* dst,float t,float amount) const {
        // Four revolutions in a loop. A brief yellow-white core and a much
        // broader veil of light scattered in the sea air as the lens passes.
        float angle=air::tau*(4*t-.26f), falloff=1-std::cos(angle);
        float x=w*(844.5f/1672)-.5f, y=h*(448.f/941)-.5f;
        float pulse=amount*std::exp(-10*falloff);
        glow(dst,x,y,w*.018f,w*.012f,.32f*pulse,255,185,85);
        glow(dst,x,y,w*.004f,w*.004f,1.12f*pulse,255,246,207);
        glow(dst,x,y,w*.062f,w*.0009f,.17f*pulse,255,235,189);
    }

    void pond(Pixel* dst,float t,float strength) const {
        using namespace air;
        for(int k=0;k<200*strength;++k) {
            auto p=airspace.motes[k];
            float a=cycle(p.phase+t*(9+int(7*p.speed)));
            float v=.56f+.46f*p.y,u=.39f+.63f*p.x;
            float distance=w*(.009f+.044f*p.y),r=distance*a;
            float ratio=.13f+.25f*p.y;
            float x=u*w, y=v*h, height=r*ratio;
            float weight=ease(7*a)*sq(1-a)*.65f;
            for(int j=std::max(0,int(y-height-2));j<h && j<=y+height+2;++j)
                for(int i=std::max(0,int(x-r-2));i<w && i<=x+r+2;++i) {
                    float q=std::sqrt(sq(i-x)+sq((j-y)/ratio));
                    float z=(q-r)/std::max(1.5f,distance*.042f);
                    float pulse=std::exp(-sq(z))-.55f*std::exp(-sq(z+1.6f))+.46f*std::exp(-sq(z+3.3f));
                    tint(dst[j*w+i],weight*std::abs(pulse),pulse>0?191:12,pulse>0?205:17,pulse>0?191:14);
                }
        }
    }
public:
    SceneMotion(const Pixel* src,int width,int height,int scene,int seed)
        :w(width), h(height), id(scene), airspace(src,w,h,id,seed) {
        if(id<=7 || id==16 || id==49 || id==50) lights.emplace(src,w,h,id,seed);
        if(id==8 || id==9) canopy.emplace(src,w,h,id,seed);
    }

    bool kitchen() const { return id>=67 && id<=76 && id%2; }
    Aperture aperture() const { return airspace.aperture(); }
    const std::vector<uint8_t>& glassMask() const { return airspace.mask(); }

    // Weather is a list of layers. fg is the user's traced foreground at
    // this frame size, or null.
    void render(const Pixel* src,Pixel* dst,double seconds,float main,float atmosphere,
                int mode,const air::Layer* weather,int layers,int aurora=0,float brightness=0,
                estate::Bath bath={},const float* colors=nullptr,const uint8_t* fg=nullptr) const {
        std::memcpy(dst,src,size_t(w)*h*sizeof(Pixel));
        float t=float(seconds/16);
        if(aurora && brightness>0) airspace.northernLights(dst,t,aurora,brightness,colors);
        if(lights && main) lights->draw(dst,seconds,main,mode);
        if(canopy && main) canopy->draw(src,dst,seconds,main);
        if(id==1 && atmosphere) meteors(dst,t,atmosphere);
        if(id==3 && atmosphere) northern(dst,t,atmosphere);
        if((id==2 || id==3) && atmosphere) water(src,dst,t,atmosphere,0);
        if(id==8 || id==11) airspace.mist(dst,t,atmosphere,true);
        if(id==10 || id==14 || id==51 || id==52) airspace.mist(dst,t,main,true);
        if(id==9 || id==10 || id==14) particles(dst,t,atmosphere);
        if(id==11) particles(dst,t,main);
        if((id==12 || id==54) && (main || atmosphere)) water(src,dst,t,main,atmosphere);
        if(id==53 && main) water(src,dst,t,main,0);
        if(id==53 && atmosphere) beacon(dst,t,atmosphere);
        if(id==13 && main) pond(dst,t,main);
        bool outside=false;
        for(int n=0;n<layers;++n)
            outside=outside || (weather[n].kind && weather[n].amount>0 && weather[n].depth==air::Outside);
        airspace.draw(dst,t,weather,layers,fg,true);
        if(outside || (aurora && brightness>0)) airspace.softenEdges(src,dst);
        // Reflect this instant of the composited exterior, including weather.
        if (id>=67 && id<=76)
            estate::draw(src,dst,w,h,id,t,main,atmosphere,bath,airspace.motes);
        // Weather inside the room and in front of it is not reflected.
        airspace.draw(dst,t,weather,layers,fg,false);
    }
};
} // namespace scenery
