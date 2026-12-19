#pragma once
#include "weather.hpp"

namespace aurora {
using namespace sky;
std::vector<float> skyMask(W*H),lake(W*H),window(W*H);
float horizon[W];
void prepare(){
    // Silhouette positions on the 1080p gate, with a feathered lower edge.
    float ridge[][2]={{0,475},{72,459},{151,498},{200,457},{249,446},{311,419},
        {381,411},{420,381},{446,370},{510,385},{605,446},{683,382},{737,344},
        {811,367},{920,375},{974,412},{1026,455},{1184,417},{1265,389},
        {1329,452},{1392,442},{1499,481},{1572,519},{1610,537},{1644,481},
        {1696,545},{1757,510},{1813,528},{1876,462},{1919,491}};
    int j=0;
    for(int x=0;x<W;x++){
        while(x>ridge[j+1][0])j++;
        horizon[x]=mix(ridge[j][1],ridge[j+1][1],(x-ridge[j][0])/(ridge[j+1][0]-ridge[j][0]));
    }
    starField(597,0x436be1,[](float x,float y){
        float h=horizon[int(x)];
        return ramp(h-15,h-120,y)*.92f;
    });
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        int i=y*W+x;
        float h=horizon[x];
        skyMask[i]=ramp(h-4,h-95,y);
        lake[i]=spot(x,y,361,756,417,72)*ramp(695,722,y)*ramp(864,807,y)
            *ramp(.02f,.09f,plate[i].y());
        window[i]=spot(x,y,1494,653,34,43)+spot(x,y,1496,673,69,47)*.28f;
    }
}

// Approximate line-of-sight integration through folded auroral sheets.
// The bright lower edge gives way to a soft violet upper emission layer.
struct Column{float base,scale,flux;};
constexpr int margin=120;
Column curtain[2][W+margin*2];
void sheets(float t){
    for(int k=0;k<2;k++){
        for(int ix=-margin;ix<W+margin;ix++){
            float x=ix*.001f;
            float longitude=x+.023f*sin1(1.34f*x+t+2*k)+.013f*sin1(2.42f*x-2*t+.57f*k);
            float folded=sin1(1.13f*longitude-.42f*k+.046f*cos1(2*t+x));
            float bend=cos1(2.43f*longitude+.08f*folded-.3f*k+.05f*sin1(t));
            float ribbon=k==0?132+242*x-147*x*x+47*folded+22*bend+17*sin1(t+x):
                          206+114*x-48*x*x-53*folded+14*bend-14*cos1(t+x);
            float depth=fbm(6.41f*x+3*k+.44f*sin1(t),7.3f*k+.68f*cos1(t));
            float activity=noise(21*x+.65f*cos1(2*t+.3f*x),18.1f*k+.93f*sin1(t));
            float striations=fbm(90*longitude,11.5f*k+.72f*sin1(t+2.f*x)+.47f*cos1(t));
            float gain=(1+.31f*depth+.095f*activity+.145f*striations)
                      *(.69f+.25f*sin1(longitude*.9f+t+.72f*k)+.145f*cos1(4.16f*x-2*t+.3f*k));
            float fade=k==0?gauss((x-.336f)/.702f):.37f*gauss((x-1.065f)/.64f);
            curtain[k][ix+margin]={ribbon+27*depth,.0112f*(1.f-.19f*depth+.12f*k),gain*fade};
        }
    }
}
C skyLight(int x,int y){
    C sum{};
    for(int k=0;k<2;k++){
        float xi=margin+x+(.23f-.00016f*x)*(y-204.f);
        int j=int(xi);
        auto& a=curtain[k][j];auto& b=curtain[k][j+1];
        float base=mix(a.base,b.base,xi-j),inv=mix(a.scale,b.scale,xi-j);
        float h=(base-y)*inv;
        float flux=mix(a.flux,b.flux,xi-j);
        float green=gauss((h-.41f)*.91f)*(.26f+.74f*ramp(-.54f,.275f,h));
        float high=gauss((h-1.73f)*.89f);
        sum+=(C{.0045f,.112f,.062f}*green+C{.0094f,.0073f,.022f}*high)*flux;
    }
    return sum;
}

// Buoyancy and a rightward crosswind govern both flues. Advected turbulent
// opacity is evaluated along the plume, expanding as it entrains cooler air.
void chimney(float t,float cx,float cy,float travel,float strength,float phase){
    Wind wind(t,1.89f,-9.48f),fine(t,3.48f,-15.26f);
    for(int y=int(cy-travel);y<=cy;y++){
        float h=cy-y,u=h/travel;
        float sway=sin1(phase+3.6f*u-3*t)+.53f*cos1(phase*2+u*6-4*t);
        float center=cx+h*(.09f+.76f*u)+sway*u*8.72f;
        float size=3.1f+h*.249f;
        float alpha=ramp(0,7,h)*ramp(1.0f,.37f,u)*strength;
        for(int x=int(center-2.7f*size);x<=center+2.7f*size;x++){
            float v=(x-center)/size;
            float a=wind.sample(.51f*v+phase,-5.45f*u+phase);
            float b=fine.sample(.95f*v+phase*6,-12.3f*u-.51f*a);
            float cloud=sat(.67f+a*.54f+b*.36f);
            float amount=alpha*cloud*gauss((v+a*.95f+b*.37f)*(.93f-b*.23f));
            C& c=out[y*W+x];
            c=mix(c,C{.272f,.327f,.431f},amount);
        }
    }
}
void frame(float t){
    sheets(t);
    float glow=.51f+.19f*sin1(t)+.069f*cos1(t*3-.13f)+.089f*sin1(7*t+.26f)
        +.061f*cos1(t*13)+.048f*sin1(17*t)+.034f*cos1(29*t)+.02f*sin1(41*t);
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        int i=y*W+x;
        C c=plate[i];
        if(skyMask[i]>0)c+=skyLight(x,y)*skyMask[i];
        if(lake[i]>.002f)c+=skyLight(x,max(10,1700-2*y))*(lake[i]*.21f);
        if(window[i]>.0001f){
            float lit=ramp(.012f,.17f,c.r-c.b);
            c=c*(1+lit*(glow-.50f)*.445f*window[i])+C{.029f,.009f,.0012f}*(glow*window[i]);
        }
        out[i]=c;
    }
    starlight(t);
    chimney(t,1542,572,117,.17f,7.11f);
    chimney(t,1443,608,115,.139f,1.16f);
}
}
