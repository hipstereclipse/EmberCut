#pragma once
#include "frame.hpp"
#include "motion.hpp"
#include "meteor.hpp"
#include "sky_lantern.hpp"
#include "saucer.hpp"
#include <sstream>

namespace sky {
struct Visit {
    int index;
    double on, off;
};

struct Flight : animation::Transform {
    double zero, start, length, phase, span, fade, offset, speed, soften;
    int kind, motion, direction, seed;
    float travel, detail, x, y, width, angle, opacity, waterline;
    std::vector<Visit> events;
    // A drawn path, sampled on visit progress (0 to 1): x, y and a size factor.
    animation::Transform route;
    bool read(std::istream& in) {
        events.clear();
        for (auto& curve:curves) curve.clear();
        for (auto& curve:route.curves) curve.clear();
        if (!(in >> zero >> kind >> motion >> direction >> travel >> detail >> seed >> soften
                 >> x >> y >> width >> angle >> opacity >> start >> length >> phase >> span
                 >> fade >> offset >> speed >> waterline)) return false;
        Visit event;
        while (in >> event.index >> event.on >> event.off) {
            if (event.index>=0) {
                events.push_back(event);
            } else if (event.index<=-11 && event.index>=-13) {
                if (!route.append(event.index+10,event.on,event.off,in)) return false;
            } else {
                if (!append(event.index,event.on,event.off,in)) return false;
            }
        }
        return !events.empty() && width>0 && width<=2;
    }

    // A column of specular glints, broken up by long swells and short ripples.
    // The optional shore belongs to the scene, so its clock never resets.
    void reflection(const Frame& f, int sign, float power, double seconds) const {
        using namespace disc;
        float shore=waterline*f.h;
        Point light=f.origin;
        if (kind==1) {
            light.x+=sign*.33f*f.size*std::cos(f.angle);
            light.y+=.33f*f.size*std::sin(f.angle);
        }
        if(light.y>=shore || light.x<0 || light.x>f.w) return;
        float width=std::min(f.w*.08f, f.size*(kind==2?.68f:kind==1?.105f:.24f));
        float gain=f.opacity*(kind==0?.17f+.73f*power:kind==1?.22f:.41f+.48f*power);
        gain*=smooth((shore-light.y)/(.08f*f.h));
        RGB tint=kind==2 ? RGB{1,.43f,.075f}:ice;
        double t=seconds;
        for (int y=int(shore);y<f.h;++y) {
            float v=(y+.5f-shore)/f.h;
            float swell=std::sin(74*v-2.17f*t)+.5f*std::sin(171*v+1.21f*t);
            float ripple=std::sin(351*v+1.4f*swell-1.45f*t)+std::sin(793*v+2.19f*t);
            float spread=width*(.29f+1.25f*v+.18f*std::abs(swell));
            float center=light.x+spread*(.44f*swell+.2f*ripple);
            float fall=.81f*gain*smooth(v*89)*smooth((.405f-v)*7);
            float mirror=(y+light.y-2*shore)/f.h;
            fall*=.3f+.81f/(1+sq(6*mirror));
            int left=std::max(0,int(center-3.4f*spread)), right=std::min(f.w,int(center+3.4f*spread)+1);
            for(int x=left;x<right;++x) {
                float u=(x-center)/spread;
                float w=std::sin(ripple*1.47f+1.7f*u+.55f*std::sin(3*u+swell)+t*1.53f);
                float glint=.066f+1.15f*sq(sat(w+.26f*ripple))+.18f*sat(swell);
                float energy=fall*glint*sq(1-sq(u/3.5f))/(1+sq(u*1.46f));
                auto& p=f.pixels[y*f.w+x];
                auto mix=[&](float base,float color) {
                    float a=energy*color;
                    return uint8_t(base+(255-base)*a/(1+a)+.5f);
                };
                p.r=mix(p.r,tint.r); p.g=mix(p.g,tint.g); p.b=mix(p.b,tint.b);
            }
        }
    }

    // 'zero' is the seek position. The layer clock and the per-visit clock
    // both survive a cut. None of the paths depend on previous video frames.
    bool apply(Frame f, double time, float* bounds=nullptr) const {
        using firelight::smooth;
        double elapsed = zero + time - start;
        if (elapsed+1e-8<0 || elapsed+1e-8>=length) return false;
        double t=phase+elapsed;
        auto event=std::lower_bound(events.begin(), events.end(), t+1e-8,
            [](const Visit& v, double s) {return v.off<=s;});
        if (event==events.end() || t+1e-8<event->on) return false;
        double duration=event->off-event->on;
        double age=std::max(0.,t-event->on);
        float u=age/duration;
        f.t=std::max(0.,offset+(elapsed-event->on)*speed);
        f.seed=1+(seed-1+uint32_t(event->index)*7919u)%65535;
        f.opacity=opacity*sample(4,t,1);
        if (fade>0) f.opacity*=std::clamp(std::min(t,span-t)/fade,0.,1.);
        if (soften>0) f.opacity*=smooth(std::min(age,duration-age)/std::min(soften,duration*.5));
        f.origin={sample(0,t,x)*f.w,sample(1,t,y)*f.h};
        f.size=width*f.w*sample(2,t,1);
        f.angle=sample(3,t,angle);
        int sign=direction ? direction : ((uint32_t(f.seed)*2654435761u)>>31 ? -1:1);
        // A slight change of altitude between visits keeps an object near
        // the placed anchor while making repeated passes feel less mechanical.
        double s=f.t+f.seed*.031337;
        float lift=event->index ? .034f*std::sin(f.seed*3.77) : 0;
        f.origin.y+=lift*f.h;
        float distance=travel*f.w;
        float strength=detail;
        if (!route.curves[0].empty()) {
            // Follow the drawn path once per visit. Keep each object's own
            // character: the saucer bobs and banks, the meteor's head leads,
            // the lantern sways.
            double a=std::clamp(double(u),0.,1.), e=1e-3;
            double a0=std::max(0.,a-e), a1=std::min(1.,a+e);
            f.origin={route.sample(0,a,x)*f.w, route.sample(1,a,y)*f.h+lift*f.h};
            f.size=width*f.w*route.sample(2,a,1);
            float per=float(duration*(a1-a0));
            float vx=per>0 ? (route.sample(0,a1,x)-route.sample(0,a0,x))*f.w/per : 0;
            float vy=per>0 ? (route.sample(1,a1,y)-route.sample(1,a0,y))*f.h/per : 0;
            if (std::abs(vx)>1e-3f*f.w) sign=vx>0 ? 1:-1;
            float pace=std::hypot(vx,vy)/std::max(1.f,f.size);
            if (kind==0) {
                f.angle-=.13f*std::tanh(vx/std::max(1.f,2.5f*f.size));
                // The searchlight comes on where the saucer slows down.
                strength*=1/(1+disc::sq(pace/2.2f));
                f.origin.y+=f.size*(.029f*std::sin(2.13*s)+.021f*std::sin(.91*s));
                f.angle+=.023f*std::sin(1.08*s);
            } else if (kind==1) {
                f.angle=angle+std::atan2(vy,std::abs(vx)+1e-6f);
            } else {
                f.origin.x+=f.size*.084f*std::sin(s*1.05);
                f.origin.y+=f.size*.062f*std::sin(s*1.44);
                f.angle+=.089f*std::sin(1.3*s)+.03f*std::sin(2.7*s)-sign*.046f;
            }
        } else if (kind==0) {
            float path=u-.5f;
            if (motion==0) {
                path=.091f*std::sin(.75*s)+.019f*std::sin(1.41*s);
                f.angle+=sign*.047f*std::cos(.75*s);
            } else if (motion==1) {
                f.angle-=sign*.15f*path;
                f.origin.y+=distance*.17f*path*path;
                f.size*=1-.97f*path*path;
            } else {
                // Brake to a hover, scan, then bank hard into a climbing exit.
                float arrival=std::pow(std::max(0.f,1-u/.34f),3);
                float departure=std::pow(std::max(0.f,(u-.75f)*4),3);
                path=.5f*(departure-arrival);
                f.origin.y-=distance*(.09f*arrival+.26f*departure);
                f.angle+=sign*(.21f*arrival-.46f*std::sqrt(departure));
                f.size*=1-.46f*arrival-.78f*departure;
                strength*=smooth((u-.20)/.17)*smooth((.78-u)/.09);
            }
            f.origin.x+=sign*distance*path;
            f.origin.y+=f.size*(.029f*std::sin(2.13*s)+.021f*std::sin(.91*s));
            f.angle+=.023f*std::sin(1.08*s);
        } else if (kind==1) {
            // Mirror the slope with the direction. Rotation turns the
            // whole trajectory, including the tail, in screen coordinates.
            f.angle=sign*angle+(motion==0?.263f:motion==1?.91f:.057f);
            float run=std::min(distance,1.1f*f.h/(.01f+std::abs(std::sin(f.angle))));
            f.origin.x+=sign*run*(u-.5f)*std::cos(f.angle);
            f.origin.y+=run*(u-.5f)*std::sin(f.angle);
        } else {
            if (motion==0) {
                f.origin.y-=travel*f.h*(u-.5f);
                f.origin.x+=sign*distance*(u-.5f)*.19f;
                f.size*=1.12f-.24f*u;
            } else if (motion==1) {
                f.origin.x+=sign*distance*(u-.5f);
                f.origin.y-=travel*f.h*(u-.5f)*.27f;
            } else {
                f.origin.x+=sign*distance*.047f*std::sin(s*.58);
            }
            f.origin.x+=f.size*.084f*std::sin(s*1.05);
            f.origin.y+=f.size*.062f*std::sin(s*1.44);
            f.angle+=.089f*std::sin(1.3*s)+.03f*std::sin(2.7*s)-sign*.046f;
        }
        if (bounds) {
            bounds[0]=f.origin.x/f.w; bounds[1]=f.origin.y/f.h;
            bounds[2]=f.size/f.w; bounds[3]=kind==1 ? sign*f.angle : f.angle;
        }
        if (f.size>=1 && f.opacity>0) {
            if (waterline>=0) reflection(f,sign,strength,zero+time);
            if (kind==0) saucer(f,strength);
            else if (kind==1) meteor(f,u,strength,sign);
            else lantern(f,strength);
        }
        return true;
    }
};
} // namespace sky

// Direct RGBA composition for the Layers canvas. The still and the production
// filter use the same pose, lighting and event boundaries.
extern "C" int sky_frame(const char* data, double time, Pixel *pixels, int w, int h, float* bounds) {
    try {
        std::istringstream in(data);
        sky::Flight flight;
        Frame f;
        f.pixels=pixels; f.w=w; f.h=h;
        return flight.read(in) && flight.apply(f,time,bounds);
    } catch (...) {
        return 0;
    }
}
