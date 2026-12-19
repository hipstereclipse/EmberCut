// Offline background animation. Coordinates measured in a 1080 x 607.5 layout.
#include <array>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <random>
#include <vector>
using namespace std;
constexpr int W=1920,H=1080,N=576;
constexpr float scale=W/1080.f, tau=6.2831853f;
struct RGB{unsigned char r,g,b;};
struct Snow{float x,y,r,phase,alpha;int falls,drift;};
inline float sq(float v){return v*v;}
inline float fade(float x){return min(1.f,max(0.f,x));}
float pane(float x,float y){
    float m=0;
    // Three pointed openings, separated by solid stone mullions.
    for(auto [center,half,base]:vector<array<float,3>>{{676.5,46,51},{783,41.7,33},{886.5,43,51}}){
        float u=abs(x-center)/half;
        float edge=base+30*u+52*u*u*u+9*powf(u,18);
        float border=min(min(half-abs(x-center),374-y),y-edge);
        if(border<0)continue;
        float lead=min(abs(remainderf(x-center+(y-40)*.755f,36.f)),
                       abs(remainderf(x-center-(y-40)*.755f,36.f)));
        m=max(m,fade(border/1.6f)*(.12f+.88f*fade((lead-.5f)*1.8f)));
    }
    return m;
}
int main(int argc,char**){
    const bool cabin=argc>1;
    vector<RGB> room(W*H),frame;
    if(fread(room.data(),3,W*H,stdin)!=W*H)return 1;
    vector<float> mask(W*H),light(W*H);
    for(int j=0;j<H;j++)for(int i=0;i<W;i++){
        float x=i/scale,y=j/scale;
        if(cabin){
            float edge=min(min(x-558,1044-x),min(y-16,429-y));
            float seat=clamp((x-953.f)/16,0.f,1.f);
            if(x>=899)edge=min(edge,320.f-26*seat-y);
            mask[j*W+i]=fade(edge/2.4f);
        }else if(x>620 && x<940 && y<378)mask[j*W+i]=pane(x,y);
        light[j*W+i]=expf(-sq((x-257)/240)-sq((y-395)/222))*fade((600-x)/90);
    }
    mt19937 rng(12368);uniform_real_distribution<float> random(0,1);
    vector<Snow> flakes;
    for(int i=0;i<(cabin?1140:660);i++){
        int layer=i%660,depth=layer<430?0:(layer<620?1:2);
        flakes.push_back({cabin?495+600*random(rng):580+430*random(rng),random(rng),
            (.5f+depth*.45f)*(.7f+.7f*random(rng)),random(rng)*tau,
            (.37f+random(rng)*.57f)*(depth==2?.7f:1.f),1+depth+int(random(rng)*2),1+int(random(rng)*3)});
    }
    for(int n=0;n<N;n++){
        float t=(float)n/N, a=t*tau;frame=room;
        float shimmer=.052f*sinf(a*43)+.04f*sinf(a*55)+.032f*cosf(a*72)+.043f*sinf(a*15);
        for(int y=0;y<H;y++)for(int x=0;x<1067;x++){
            int k=y*W+x;float brightness=light[k]*shimmer;
            auto& p=frame[k];
            p.r=clamp(int(.5f+p.r*(1.f+brightness)),0,255);
            p.g=clamp(int(.5f+p.g*(1.f+.9f*brightness)),0,255);
        }
        for(auto f:flakes){
            float y=(-12+(cabin?462:408)*fmodf(f.y+f.falls*t,1.f))*scale;
            float x=(f.x+15.f*sinf(a*f.drift+f.phase)+8*sinf(a*5+f.phase)+19*sinf(a+1.3f))*scale;
            float size=scale*f.r, op=f.alpha*(.8f+.2f*sinf(f.phase+6*a));
            int extent=int(size*2+1);
            for(int j=max(0,int(y)-extent);j<=int(y)+extent;j++)for(int i=max(0,int(x)-extent);i<=min(W-1,int(x)+extent);i++){
                int k=j*W+i;
                float b=op*mask[k]*expf(-(sq(i-x)+.7f*sq(j-y))/sq(size));
                auto& p=frame[k];
                p.r=roundf(p.r+b*(220-p.r));p.g=roundf(p.g+b*(237-p.g));p.b=roundf(p.b+b*(254-p.b));
            }
        }
        if(cabin){
            // Rising steam over the stoneware mug. The wisps spread as they cool.
            for(int j=616;j<837;j++){
                float z=(837-j)/221.f;
                float dissipation=fade((1.f-z)*2)*fade(z*22);
                for(int f=0;f<3;f++){
                    float phase=-a*(4+f)+z*(9+f*2);
                    float width=6+z*13+4*sinf(phase*2);
                    float x=1740+14*f+z*(18*sinf(phase)+6*cosf(phase*2+f)+18);
                    float opacity=(.039f+.025f*sinf(phase-f))*dissipation;
                    for(int i=x-2*width;i<x+2*width;i++){
                        float b=opacity*expf(-sq((i-x)/width));
                        auto& p=frame[j*W+i];
                        p.r=roundf(p.r+b*(232-p.r));p.g=roundf(p.g+b*(223-p.g));p.b=roundf(p.b+b*(211-p.b));
                    }
                }
            }
        }
        if(fwrite(frame.data(),3,W*H,stdout)!=W*H)return 1;
    }
}
