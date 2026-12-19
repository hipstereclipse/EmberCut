#pragma once
#include "weather.hpp"

namespace dawn {
using namespace sky;
struct Valley {
    float nearFog,farFog,sunlight,angle,warmth,glow,transmission;
};
std::vector<Valley> valley(W*H);
constexpr int sectors=720;
float rays[sectors+1];
Field<float,4> nearAir,farAir;
void prepare(){
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        int i=y*W+x;
        C c=plate[i];float l=c.y();
        float u=x-298,v=y-91;
        float r=sqrtf(sq(u)+sq(v));
        float a=atan2f(v,u);
        float warm=spot(x,y,873,376,621,327)+.67f*spot(x,y,1268,535,232,105);
        float canopy=ramp(.006f,.044f,l);
        // Different ribbons of moisture sit on either side of the ridge.
        float low=spot(x,y+.133f*x,319,577,428,48)
            +.88f*spot(x,y+.128f*(x-809),809,637,307,66)
            +.54f*spot(x,y,522,598,327,102)
            +.66f*spot(x,y+.174f*(x-1103),1103,550,312,92);
        float high=spot(x,y-.14f*(x-718),718,410,327,49)
            +1.32f*spot(x,y,1148,453,335,63)
            +.74f*spot(x,y-.11f*(x-1226),1226,330,445,71)
            +.61f*spot(x,y+.23f*(x-1553),1553,235,385,53)
            +.48f*spot(x,y+.02f*x,193,247,209,40);
        float sun=ramp(64,243,r)*ramp(1485,821,r)*ramp(.16f,.42f,a)*ramp(1.26f,.57f,a);
        float shine=spot(x,y,305,97,225,156)+.8f*spot(x,y,925,279,688,145);
        float shineMask=shine*(.39f+.61f*canopy);
        float softness=ramp(.007f,.056f,l);
        valley[i]={low*(.23f+.77f*canopy),high*(.11f+.89f*softness),
            sun*(.27f+.73f*canopy),sat(a/1.39f)*sectors,sat(warm),shineMask,
            (.77f*warm+.55f*sun)*canopy*ramp(.67f,.09f,l)};
    }
}
void frame(float t){
    Wind near(t,1.48f,-.21f),curl(t,3.28f,-.48f),far(t,-1.19f,-.23f),ripple(t,-2.38f,-.59f);
    float sun=.34f*sin1(t+.09f)+.21f*sin1(2*t+.183f)+.143f*cos1(3*t+.721f);
    // The ray directions are locked to the sun. Variations in density near
    // the crest modulate the incident light without moving any scenery.
    for(int j=0;j<=sectors;j++){
        float a=j*1.39f/sectors;
        float l=fbm(12.5f*a+.72f*sin1(t+.51f*a),81.3f+.81f*cos1(t));
        float fine=fbm(51.4f*a+.31f*sin1(2*t+.61f*a),13.8f+.94f*cos1(t+.71f));
        float shafts=.57f*gauss((a-.423f)/.059f)+.48f*gauss((a-.561f)/.089f)
            +.31f*gauss((a-.769f)/.044f);
        rays[j]=(shafts+.091f)*sat(.58f+.34f*sun+.54f*l+.28f*fine);
    }
    nearAir.fill([&](float x,float y){
        if(y<351.f||y>951.f||x>1814)return 0.f;
        float a=near.sample(x*.0081f+3,y*.023f+x*.0023f+12);
        float b=curl.sample(.018f*x+31,.041f*y+.26f*a+.0032f*x);
        return ramp(-.39f,.59f,a+.4f*b);
    });
    farAir.fill([&](float x,float y){
        if(y>790)return 0.f;
        float a=far.sample(x*.0056f+17,y*.019f-.0028f*x+6);
        float b=ripple.sample(.013f*x+3,.032f*y-.002f*x+.73f*a);
        return ramp(-.4f,.68f,a+.38f*b);
    });
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        int i=y*W+x;
        Valley m=valley[i];
        float a=nearAir.at(x,y),b=farAir.at(x,y);
        int j=min(sectors-1,int(m.angle));
        float ray=mix(rays[j],rays[j+1],m.angle-j)*m.sunlight;
        C c=plate[i];
        float moisture=.217f*m.nearFog*a+.19f*m.farFog*b;
        C fog=mix(C{.163f,.195f,.221f},C{.614f,.442f,.274f},m.warmth);
        c=mix(c,fog,moisture);
        c=c*(1+sun*(m.transmission*.119f+.05f*m.glow));
        C light=C{.93f,.593f,.251f}*(.11f*ray*(.84f+b*.49f)+m.glow*.032f*(.43f+sun));
        out[i]=c+light*(white-c);
    }
    // Backlit floating motes. Each drifts through the light only briefly.
    Rand random{0x49ddb72};
    for(int j=0;j<182;j++){
        float age=fract(t+random.u()),p=random.u();
        float x=random.f(150,1550)+105*age+7.32f*sin1(3*t+p);
        float y=random.f(223,891)-68*age+6.58f*cos1(2*t+.53f*p);
        float depth=random.u();
        float bright=spot(x,y,859,457,611,255)*.049f*ramp(.02f,.35f,age)*ramp(.98f,.65f,age);
        particle(x,y,.56f+depth*1.07f,C{1.f,.716f,.321f},bright*(.49f+.31f*cos1(t*5+p)));
    }
}
}
