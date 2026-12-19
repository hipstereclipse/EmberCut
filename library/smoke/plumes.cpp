// Six second straight-alpha smoke loops in the fireplace's local coordinates.
// Advect many small suspended volumes in a buoyant, time-varying turbulent field.
// Each volume has a periodic birth and a finite lifetime so the seam needs no fade.
#include <algorithm>
#include <array>
#include <cmath>
#include <random>
#include <cstdio>
#include <cstdlib>
#include <vector>
using namespace std;
constexpr int N=480, frames=144;
constexpr float PI2=6.283185307f;
struct Particle {float life,x,y,r,mass;int spawn;};
struct Model {int jets;float speed,spread,side,curl,radius,opacity;int r,g,b;};
constexpr Model forms[]={
    {2,130,28, 4, .78,4.0,.30,214,205,189},  // One slender thread per log
    {4,114,68, 1, .88,7.5,.46,180,175,167},  // Low rolling woodsmoke
    {2,104,30,42, .73,5.5,.38,181,174,168},  // A cross draft
    {4,156,54,-6,1.24,8.0,.48,141,138,136}, // Warm, fast convection
    {6,80,82, 1, .56,10,.39,179,181,185},   // Coals cooling under ash
};
inline float sq(float x){return x*x;}
inline float cap(float x){return clamp(x,0.f,1.f);}
inline float smooth(float x){x=cap(x);return x*x*(3-2*x);}
int main(int argc,char** argv){
    if(argc!=2)return 1;
    int mode=atoi(argv[1]);if(mode<0||mode>=int(size(forms)))return 1;
    Model m=forms[mode];
    mt19937 gen(231+mode);normal_distribution<float> normal;
    // Work in 960 square coordinates. Visibility falls off inside the chimney.
    vector<vector<Particle>> samples(frames);
    for(int j=0;j<m.jets;j++){
        float jet=(2.f*j/(m.jets-1)-1)*m.spread;
        int n=mode?3500:5300;
        for(int k=0;k<n;k++){
            float birth=6.f*(k+normal(gen)*.4f)/n;
            float x=480+jet+normal(gen)*3+7*sinf(PI2*birth/3+j),y=(mode==4?708:674)+normal(gen)*6;
            float drift=normal(gen)*2, lift=m.speed*(1+.06*normal(gen));
            float density=.38f+.6f*sq(sinf(PI2*birth/2+j*3.8f));
            float radius=m.radius*clamp(1+normal(gen)*.22f,.55f,1.6f);
            int first=ceilf(24*birth);float dt=first/24.f-birth;
            for(int l=0;l<135;l++){
                float now=(first+l)/24.f,age=now-birth,h=665-y;
                float u=x-480;
                float a=PI2*now/6;
                // Curl field at three scales. Eddies travel upward with the plume.
                float vx=m.side+drift-.087f*u;
                float vy=lift;
                for(int q=0;q<3;q++){
                    float scale=.025f*(1<<q), strength=(46.f/(1<<q))*m.curl;
                    float X=u*scale+1.7f*cosf(a*(1+q)+q);
                    float Y=h*scale-a*(2+q*2)+q*2.1f+.65f*sinf(a);
                    vx+=strength*sinf(X)*cosf(Y);
                    vy-=strength*cosf(X)*sinf(Y);
                }
                x+=vx*dt;y-=vy*dt;
                if(y<315)break;
                float r=radius*(.55f+.80f*age);
                float amp=density*smooth(age/.42f)*smooth((y-374)/161)*smooth((182-abs(x-480))/64);
                if(amp>.001f)samples[(first+l+frames)%frames].push_back({age,x*.5f,y*.5f,r*.5f,amp/(r*r),first});
                dt=1.f/24;
            }
        }
    }
    vector<float> d(N*N);
    vector<unsigned char> rgba(4*N*N);
    for(int f=0;f<frames;f++){
        fill(d.begin(),d.end(),0.f);fill(rgba.begin(),rgba.end(),0);
        for(auto p:samples[f]){
            float r2=1/sq(p.r);
            for(int y=int(p.y-p.r);y<=int(p.y+p.r);y++){
                float b=1-sq(p.y-y)*r2;
                for(int x=int(p.x-p.r);x<=int(p.x+p.r);x++){
                    float u=max(0.f,b-sq(x-p.x)*r2);
                    d[y*N+x]+=u*u*p.mass;
                }
            }
        }
        for(int y=170;y<380;y++)for(int x=130;x<350;x++){
            int k=y*N+x;
            float edge=smooth((y-191)/24.f)*smooth((372-y)/20.f)*smooth((100-abs(x-240))/28.f);
            float alpha=edge*(1-expf(-d[k]*m.opacity*4.5f));
            if(alpha<.002)continue;
            float warmth=cap((y-246)/95.f);
            auto p=rgba.data()+4*k;
            p[0]=min(255.f,m.r+55*warmth);p[1]=m.g-20*warmth;p[2]=m.b-61*warmth;
            p[3]=roundf(255*alpha);
        }
        if(fwrite(rgba.data(),1,rgba.size(),stdout)!=rgba.size())return 1;
    }
}
