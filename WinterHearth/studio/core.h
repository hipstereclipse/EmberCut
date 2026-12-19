#pragma once
#include <algorithm>
#include <array>
#include <vector>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <random>
#include <png.h>
#include <string>
#include <chrono>
#include <cstring>
using namespace std;
constexpr float tau=6.28318530718f, duration=48, fps=24;
constexpr int frames=duration*fps;
inline float sat(float a){return fmaxf(0.f, fminf(1.f,a));}
inline float sq(float a){return a*a;}
inline float smooth(float v){ v=sat(v); return v*v*(3-2*v); }
inline float ss(float a,float b,float v){return smooth((v-a)/(b-a));}
inline float lerp1(float a,float b,float d){return a+(b-a)*d;}
inline float bump(float x){return expf(-x*x);}
inline float wave(float n,float t, float off=0){return sinf((tau/duration)*n*t+off);}
inline float fract(float k){return k-floorf(k);}
struct Color{
 float r,g,b;
 Color operator+(Color o) const{return {r+o.r,g+o.g,b+o.b};}
 Color operator-(Color o) const{return {r-o.r,g-o.g,b-o.b};}
 Color operator*(float s) const{return {r*s,g*s,b*s};}
 Color operator*(Color o) const{return {r*o.r,g*o.g,b*o.b};}
 void operator+=(Color o){r+=o.r;g+=o.g;b+=o.b;}
};
struct Pixel{uint8_t r,g,b;operator Color()const{return {(float)r,(float)g,(float)b};}};
inline Pixel pix(Color c){return {(uint8_t)(sat(c.r/255)*255+.5f),(uint8_t)(sat(c.g/255)*255+.5f),(uint8_t)(sat(c.b/255)*255+.5f)};}
inline Color mix(Color a,Color b,float v){return a+(b-a)*v;}
inline Color screen(Color c,Color d){return c+d*(Color{1,1,1}-c*(1.f/255));}
inline void save(const char *name,int w,int h,const Pixel *data){
 png_image p={};p.version=PNG_IMAGE_VERSION;p.width=w;p.height=h;p.format=PNG_FORMAT_RGB;
 if (!png_image_write_to_file(&p,name,0,data,0,nullptr)) abort();
}
struct Grid{
 static constexpr int N=64;
 float field[N*N*N];
 Grid(){mt19937 rng(34);normal_distribution<float> v(0,0.82);for(float &f:field)f=v(rng);}
 inline float n(float x,float y,float z)const{
  int ix=(int)floorf(x),iy=(int)floorf(y),iz=(int)floorf(z);
  float a=smooth(x-ix),b=smooth(y-iy),c=smooth(z-iz);
  int X=ix&63,Y=(iy&63)*64,Z=(iz&63)*4096;
  int X2=(ix+1)&63,Y2=((iy+1)&63)*64,Z2=((iz+1)&63)*4096;
  auto bil=[&](int k){return lerp1(lerp1(field[k+Y+X],field[k+Y+X2],a),lerp1(field[k+Y2+X],field[k+Y2+X2],a),b);};
  return lerp1(bil(Z),bil(Z2),c);
 }
 // A periodic one-dimensional filtered random signal.
 float signal(float t,float freq,float seed)const{
  float phase=t*tau/duration;
  float r=freq*duration/tau;
  return n(seed+r*sinf(phase),52+r*cosf(phase),seed*2.63f);
 }
};
const Grid grid;
