#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace sky {
using std::min;
using std::max;
constexpr int W=1920,H=1080,FPS=24,N=16*FPS;
constexpr float tau=6.283185307179586f;
inline float sat(float x){return std::clamp(x,0.f,1.f);}
inline float sq(float x){return x*x;}
inline float mix(float a,float b,float t){return a+(b-a)*t;}
inline float fract(float a){return a-floorf(a);}
inline float smooth(float t){return t*t*(3.f-2.f*t);}
inline float ramp(float a,float b,float x){return smooth(sat((x-a)/(b-a)));}
inline float gauss(float x){return expf(-x*x);}
inline float spot(float x,float y,float cx,float cy,float sx,float sy){
    return expf(-sq((x-cx)/sx)-sq((y-cy)/sy));
}
inline float sin1(float cycles){return sinf(tau*cycles);}
inline float cos1(float cycles){return cosf(tau*cycles);}
struct C{
    float r=0,g=0,b=0;
    C operator+(C q)const{return {r+q.r,g+q.g,b+q.b};}
    C operator-(C q)const{return {r-q.r,g-q.g,b-q.b};}
    C operator*(float k)const{return {r*k,g*k,b*k};}
    C operator*(C q)const{return {r*q.r,g*q.g,b*q.b};}
    C& operator+=(C q){r+=q.r;g+=q.g;b+=q.b;return *this;}
    float y()const{return .213f*r+.715f*g+.072f*b;}
};
inline C mix(C a,C b,float t){return a+(b-a)*t;}
constexpr C white{1,1,1};
inline C rgb(float r,float g,float b){return {sq(r/255),sq(g/255),sq(b/255)};}
struct Rand{
    uint32_t s;
    float u(){s^=s<<13;s^=s>>17;s^=s<<5;return (s>>8)/16777216.f;}
    float f(float a,float b){return mix(a,b,u());}
    int count(int n){return int(u()*n);}
};
std::vector<C> plate(W*H),out(W*H);
std::vector<unsigned char> pixels(W*H*3);
float tex[256][256];
void readPlate(){
    if(fread(pixels.data(),1,pixels.size(),stdin)!=pixels.size()){
        fprintf(stderr,"Expected one 1920 x 1080 frame of RGB24 on standard input\n");
        exit(2);
    }
    for(int i=0;i<W*H;i++)plate[i]=rgb(pixels[3*i],pixels[3*i+1],pixels[3*i+2]);
    Rand r{0x35f477ba};
    for(auto& row:tex)for(float& v:row)v=r.f(-1,1);
}
void output(){
    #pragma omp parallel for schedule(static)
    for(int i=0;i<W*H;i++){
        pixels[3*i]=int(sqrtf(sat(out[i].r))*255.f+.5f);
        pixels[3*i+1]=int(sqrtf(sat(out[i].g))*255.f+.5f);
        pixels[3*i+2]=int(sqrtf(sat(out[i].b))*255.f+.5f);
    }
    if(fwrite(pixels.data(),1,pixels.size(),stdout)!=pixels.size())exit(3);
}
inline float noise(float x,float y){
    int a=int(floorf(x)),b=int(floorf(y));
    float sx=smooth(x-a),sy=smooth(y-b);
    int q=(a+1)&255,t=(b+1)&255;
    a&=255;b&=255;
    return mix(mix(tex[b][a],tex[b][q],sx),mix(tex[t][a],tex[t][q],sx),sy);
}
inline float fbm(float x,float y){
    float sum=0.f,amp=.553f;
    for(int i=0;i<5;i++){
        sum+=noise(x,y)*amp; amp*=.518f;
        float tx=x*1.64f+y*1.23f+26.74f;
        y=-x*1.23f+y*1.64f+17.35f;
        x=tx;
    }
    return sum;
}
// Two continuously advected density layers, exchanging weight as each
// reaches its periodic boundary. Both layers keep the same wind direction.
struct Wind{
    float t,s,w,dx,dy;
    Wind(float u,float x,float y):t(u),s(fract(u+.5f)),w(sq(sin1(u*.5f))),dx(x),dy(y){}
    float sample(float x,float y)const{
        float a=fbm(x-t*dx,y-t*dy);
        float b=fbm(19.61f+x-s*dx,78.34f+y-s*dy);
        return mix(b,a,w);
    }
};
// Low spatial frequency optical depth fields are sampled on a coarser
// grid. Occlusion, material masks and all small particles use native pixels.
template<class T,int stride> struct Field{
    static constexpr int w=W/stride+2,h=H/stride+2;
    std::vector<T> a=std::vector<T>(w*h);
    template<class F>void fill(F f){
        #pragma omp parallel for schedule(static)
        for(int y=0;y<h;y++)for(int x=0;x<w;x++)a[y*w+x]=f(x*stride,y*stride);
    }
    T at(int x,int y) const{
        int k=(y/stride)*w+x/stride;
        float p=float(x%stride)/stride,q=float(y%stride)/stride;
        return mix(mix(a[k],a[k+1],p),mix(a[k+w],a[k+w+1],p),q);
    }
};
// Integrate a short shutter interval of a moving, slightly defocused point.
void particle(float x,float y,float radius,C light,float density,float dx=0,float dy=0){
    if(density<.00002f)return;
    float size=2.15f*radius;
    int l=max(0,int(x-size-fabsf(dx))),r=min(W-1,int(x+size+fabsf(dx)+1));
    int b=max(0,int(y-size-fabsf(dy))),e=min(H-1,int(y+size+fabsf(dy)+1));
    float inv=1.f/sq(radius),a=dx*.339f,h=dy*.339f;
    for(int iy=b;iy<=e;iy++)for(int ix=l;ix<=r;ix++){
        float i=ix-x,j=iy-y;
        float d=sq(i)+sq(j);
        float coverage=expf(-d*inv);
        if(dx!=0||dy!=0)
            coverage=(coverage+expf(-(sq(i-a)+sq(j-h))*inv)+expf(-(sq(i+a)+sq(j+h))*inv))*.3333333f;
        C& target=out[iy*W+ix];
        target=mix(target,light,density*coverage);
    }
}

struct Star{float x,y,brightness,radius,p,frequency;};
std::vector<Star> stars;
template<class F>void starField(int count,uint32_t seed,F mask){
    Rand rng{seed};
    for(int k=0;k<count;k++){
        float x=rng.f(0,W),y=rng.f(0,.46f*H);
        float m=mask(x,y);
        if(m<.05f)continue;
        float size=powf(rng.u(),4.7f);
        stars.push_back({x,y,(.018f+.251f*size)*m,.51f+.47f*size,rng.u(),float(2+rng.count(9))});
    }
}
void starlight(float t){
    for(auto s:stars){
        float twinkle=.79f+.13f*sin1(s.p+s.frequency*t)+.067f*cos1(4*s.p+13*t);
        float intensity=s.brightness*twinkle;
        C color{.77f,.845f+.12f*s.p,1.f};
        particle(s.x,s.y,s.radius,color,intensity);
        if(s.radius>.83f)particle(s.x,s.y,2.76f,color,intensity*.039f);
    }
}
} // namespace sky
