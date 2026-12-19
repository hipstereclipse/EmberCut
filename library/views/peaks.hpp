#pragma once
#include "weather.hpp"

namespace peaks {
using namespace sky;
struct Crystal{
    float x,age,phase,cycles,drift,sway,frequency,sigma,opacity;
};
std::vector<Crystal> snow;
std::vector<float> veil(W*H),moon(W*H);
Field<float,4> cirrus;

void prepare(){
    starField(437,21654361,[](float x,float y){
        float height=220-99*ramp(1190,1490,x)+54*gauss((x-918)/219);
        return ramp(283,357,x)*ramp(1790,1650,x)*ramp(height,height-39,y)
            *(1-.96f*spot(x,y,1354,189,372,165));
    });
    // Camera space fall paths. The fastest, defocused flakes occupy the
    // foreground. They enter and leave beyond both edges of the film gate.
    Rand rng{0x974eba6c};
    for(int i=0;i<2340;i++){
        float depth=powf(rng.u(),2.7f);
        float softness=powf(depth,3.7f);
        float radius=rng.f(.56f,1.04f)+.86f*depth+softness*2.37f;
        float gain=rng.f(.045f,.237f)*(1-.65f*softness);
        snow.push_back({rng.f(-100,W+100),rng.u(),rng.u(),float(1+int(depth*3.46f)),
            rng.f(117,314),rng.f(5.3f,19.2f)*(1+.58f*depth),float(2+rng.count(4)),radius,gain});
    }
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        int i=y*W+x;
        float lum=plate[i].y();
        float mountain=spot(x,y,884,584,571,204)+.57f*spot(x,y,1288,327,429,136);
        float highSky=spot(x,y,1084,145,640,177);
        veil[i]=(mountain+.32f*highSky)*ramp(.002f,.046f,lum)*ramp(.41f,.077f,lum);
        moon[i]=spot(x,y,1354,189,282,158)*ramp(.003f,.027f,lum)*ramp(.84f,.31f,lum);
    }
}
void frame(float t){
    Wind high(t,1.13f,-.57f),low(t,-1.56f,.18f);
    cirrus.fill([&](float x,float y){
        float n=high.sample(x*.0037f+5,y*.011f-x*.0018f+3);
        float b=low.sample(x*.0056f+74,y*.023f+x*.007f+13+n*.61f);
        return n*.47f+b*.53f;
    });
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        int i=y*W+x;
        float haze=cirrus.at(x,y);
        float amount=veil[i]*.164f*ramp(-.44f,.65f,haze);
        C scene=mix(plate[i],C{.217f,.289f,.391f},amount);
        out[i]=scene+C{.046f,.049f,.058f}*(moon[i]*(.391f+haze*.46f));
    }
    starlight(t);
    for(auto p:snow){
        float age=fract(p.age+p.cycles*t),a=age*p.frequency+p.phase;
        float y=age*(H+80)-40+3.79f*sin1(2*a);
        float x=p.x+p.drift*age+p.sway*sin1(a)+11.21f*cos1(2*t+p.phase)+42.f*sin1(t+.31f*y/H);
        x-=floorf((x+42)/(W+84))*(W+84);
        float dx=(p.drift+p.sway*tau*p.frequency*cos1(a))*p.cycles/(16*FPS)*.46f;
        float dy=(H+80+7.58f*tau*p.frequency*cos1(2*a))*p.cycles/(16*FPS)*.46f;
        float sparkle=.83f+.137f*sin1(a*2.17f)+.074f*cos1(p.phase+17*t);
        float backlit=1.f+.58f*spot(x,y,1306,205,298,297);
        particle(x,y,p.sigma,{.605f,.757f,.973f},p.opacity*backlit*sparkle,dx,dy);
    }
}
}
