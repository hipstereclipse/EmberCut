#pragma once
#include "weather.hpp"

namespace rose {
using namespace sky;
constexpr int count=22;
struct Mode{float kx,kz,amplitude,period,phase;};
struct Surface{
    C water;
    float mask,sun,specular,roughness;
    int pixel;
    alignas(32) float waves[count*2];
};
std::vector<Surface> ocean;
Field<float,6> atmosphere;
std::vector<float> skyMask(W*H),solar(W*H);

void prepare(){
    Mode spectrum[count];
    // In deep water omega^2 = g |k|. Quantise frequencies to whole
    // oscillations over 16 seconds, then derive wavelengths and headings.
    Rand rnd{0x553b1ca};
    for(int j=0;j<count;j++){
        float n=2+int(j*.733f);
        float k=sq(tau*n/16.f)/9.81f;
        float angle=rnd.f(-1.17f,1.04f);
        spectrum[j]={sinf(angle)*k,cosf(angle)*k,.88f*rnd.f(.55f,1.f),n,rnd.u()*tau};
    }
    float coast[][2]={{509,1280},{532,1270},{543,1004},{563,987},{577,901},{585,808},
        {631,827},{641,866},{657,855},{669,776},{693,706},{738,755},{800,791},
        {846,816},{907,850},{967,904},{1000,1034},{1080,1058}};
    ocean.reserve(570000);
    int h=0;
    for(int y=0;y<H;y++){
        float edge=1920;
        if(y>=coast[0][0]){
            while(y>coast[h+1][0])h++;
            edge=mix(coast[h][1],coast[h+1][1],(y-coast[h][0])/(coast[h+1][0]-coast[h][0]));
        }
        for(int x=0;x<W;x++){
            int i=y*W+x;
            C c=plate[i];
            solar[i]=spot(x,y,1518,505,259,106);
            skyMask[i]=ramp(512,374,y)*ramp(.137f,.295f,c.y())*ramp(193,617,x);
            if(x<=edge||y<520)continue;
            float mask=ramp(edge,edge+36,x)*ramp(518,625,y);
            if(y<570)mask*=ramp(17,31,hypotf(x-1798,y-548));
            if(x<1197 && y>789)mask*=ramp(.054f,.001f,c.r-c.b);
            if(mask<=.0001f)continue;
            float distance=y-511;
            constexpr float altitude=44.f,focal=1800.f;
            float z=altitude*focal/distance+19*fbm(.004f*x,.023f*y)*ramp(835,541,y);
            float lateral=(x-W*.5f)*altitude/distance;
            float slope=altitude*focal/sq(distance);
            C mean{};
            for(int v=-3;v<=3;v++)for(int u=-8;u<=8;u+=4)
                mean+=plate[std::clamp(y+v,0,H-1)*W+std::clamp(x+u,0,W-1)];
            mean=mean*(1.f/35.f);
            auto& s=ocean.emplace_back();
            s.pixel=i;s.mask=mask;
            s.water=mix(c,mean,.36f*ramp(601,931,y));
            s.sun=gauss((x-1519)/(87+.284f*distance));
            s.specular=s.sun*(.62f+.38f*gauss((y-634)/219));
            float weight=0;
            for(int j=0;j<count;j++){
                auto w=spectrum[j];
                float phase=w.kx*lateral+w.kz*z+w.phase;
                // Subpixel capillary waves converge to the average colour.
                float aa=w.amplitude*ramp(3.61f,.47f,w.kz*slope);
                s.waves[2*j]=sinf(phase)*aa;
                s.waves[2*j+1]=cosf(phase)*aa;
                weight+=sq(aa);
            }
            s.roughness=(.22f+.78f*ramp(571,847,y))/sqrtf(weight*.5f+1.22f);
        }
    }
}
void frame(float t){
    float pulse=cos1(t+.245f)*.57f+sin1(2*t+.371f)*.28f;
    Wind sky(t,1.014f,-.13f);
    atmosphere.fill([&](float x,float y){
        if(y>621)return 0.f;
        return sky.sample(x*.0038f,y*.014f+.0034f*x);
    });
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        int i=y*W+x;
        float cloud=atmosphere.at(x,y);
        float a=solar[i]*(.056f+.051f*pulse)+skyMask[i]*(.019f+.087f*cloud);
        out[i]=plate[i]+C{1.f,.481f,.231f}*(white-plate[i])*a;
    }
    alignas(32) float phases[count*2];
    for(int j=0;j<count;j++){
        float n=2+int(j*.733f);
        phases[2*j]=cos1(n*t);phases[2*j+1]=-sin1(n*t);
    }
    #pragma omp parallel for schedule(static)
    for(size_t i=0;i<ocean.size();i++){
        const Surface& s=ocean[i];
        float sum=0;
        #pragma omp simd reduction(+:sum)
        for(int j=0;j<count*2;j++)sum+=s.waves[j]*phases[j];
        float w=sum*s.roughness;
        float ridge=ramp(.78f,2.94f,w);
        float glint=ramp(1.79f,3.38f,w)*s.specular;
        C c=s.water*(1+.16f*w);
        c+=C{.0035f,.0043f,.0058f}*(w+.75f*ridge);
        c+=C{.95f,.416f,.216f}*(s.sun*(.019f+.051f*ridge+.012f*pulse)+glint*(.248f+.06f*pulse));
        out[s.pixel]=mix(out[s.pixel],c,s.mask);
    }
}
}
