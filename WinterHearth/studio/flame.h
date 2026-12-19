#pragma once
#include "core.h"
namespace flame {
constexpr int fx=35,fy=396,fw=368,fh=332;
struct Source {float x,y,w,h,amp;};
struct Line{float x,heat,magnitude,radius2;};
struct Log{float x,y;};
static constexpr Log edge[]={{45,695},{74,688},{90,689},{110,682},{119,679},{116,662},{121,648},{130,644},{157,641},{182,634},{213,630},{230,625},{249,616},{256,624},{262,638},{259,644},{271,643},{287,648},{297,643},{309,648},{330,650},{341,652},{337,657},{333,672},{344,680},{355,686},{365,689},{376,694}};
static float behind(float x){
 for(int i=1;i<int(size(edge));i++)if(x<edge[i].x&&x>=edge[i-1].x)return lerp1(edge[i-1].y,edge[i].y,(x-edge[i-1].x)/(edge[i].x-edge[i-1].x));
 return 696;
}
static const Source bed[]={{93,696,16,76,.89},{126,683,18,110,.93},{155,670,29,151,1.09},{189,661,20,131,.97},{218,655,35,181,1.2},{248,655,21,133,.96},{277,666,26,157,1.14},{310,686,19,109,.96},{337,697,14,71,.8}};
static const Source front[]={{142,696,13,43,.65},{167,682,14,79,.94},{204,666,20,62,1.04},{237,687,13,54,.9},{289,697,12,48,.85},{317,696,9,32,.84}};
struct Field{
 vector<Color> col;
 float total=0;
 Field():col(fw*fh){}
 Color get(float x,float y)const{
  x-=fx;y-=fy;int i=(int)x,j=(int)y;
  if(x<0||y<0||i>=fw-1||j>=fh-1)return {};
  const Color* p=&col[j*fw+i];return mix(mix(p[0],p[1],x-i),mix(p[fw],p[fw+1],x-i),y-j);
 }
 template<int M> void layer(float t,const Source (&sources)[M],bool fg){
  float tt=t/duration;
  float seed=fg?15:0;
  float a0=tt*64*4,a1=tt*64*8,a2=tt*64*15,a3=tt*64*33;
  float u=cosf(tt*tau),v=sinf(tt*tau);
  float X0=4*u+seed,Z0=4*v, X1=6*v+seed,Z1=6*u+11;
  float X2=10*u+seed,Z2=10*v+9,X3=13*v+seed, Z3=13*u;
  float clip[fw];for(int px=0;px<fw;px++)clip[px]=behind(px+fx);
  for(int py=3;py<fh-1;py++){
   float y=py+fy;
   if(y>(fg?698:696)||y<(fg?551:425))continue;
   Line ls[M];int count=0;
   for(int i=0;i<M;i++){
    auto s=sources[i];float h=s.y-y;
    if(h<0||h>1.55f*s.h)continue;
    float p=i*7.91f+seed,tb=t-h*(1.f/303);
    float hmul=1+.177f*grid.signal(tb,3.9f,p)+.103f*grid.signal(tb,7.3f,p+18)+.112f*grid.signal(tb,1.7f,19);
    float rel=h/(s.h*.807f*clamp(hmul,.55f,1.34f));
    if(rel>1.39f)continue;
    float wind=ss(0,145,h)*(14*wave(27,tb,0)+10*wave(63,tb,.4)+15*grid.signal(tb,1.96,3.9)-6);
    float axis=s.x+wind+6*grid.signal(tb,3.76,p+1.1)+h*(223-s.x)*.00155;
    float energy=ss(1.55f,1.3f,h/s.h)*ss(0,fg?16:20,h)*ss(1.37f,.64f,rel)*s.amp;
    float radius=s.w*.707f*(.93f+.16f*ss(0,.18f,rel)-.55f*rel);
    ls[count++]={axis,rel,energy,1/sq(radius)};
   }
   if(!count)continue;
   float limitL=fx+fw,limitR=fx;
   for(int ii=0;ii<count;ii++){float rad=2/sqrtf(ls[ii].radius2)+(fg?40:74);limitL=min(limitL,ls[ii].x-rad);limitR=max(limitR,ls[ii].x+rad);}
   float rY=668-y;
   for(int px=2;px<fw-2;px++){
    float x=px+fx;if(x<limitL||x>limitR)continue;
    float occ=ss(fx,fx+34,x)*ss(fx+fw,fx+fw-34,x);occ*=fg?1:ss(clip[px]+4,clip[px]-3,y);if(occ==0)continue;
    float size=fg?.61f:1.f;
    float strength=ss(-24,94,rY);
    float qx=x/size,qy=rY/size;
    float sum=0,hot=0;
    // Integrate across a turbulent cross-section. Fade the reaction away from its front.
    for(int k=0;k<12;k++){
     float d=(k-5.5f)*(fg?2.32f:4.1f),qz=d/size;
     float ax=qx/38+X0, ay=qy/58-a0, az=qz/39+Z0;
     float m=grid.n(ax,ay,az), b=grid.n(ax+17,ay+37,az+7);
     float nx=(qx+m*14)/18+X1,ny=(qy+b*20)/28-a1,nz=(qz+b*9)/17+Z1;
     float j=grid.n(nx,ny,nz), f=grid.n(nx+20,ny+4,nz-17);
     float mx=(qx+m*11+j*7)/9+X2,my=(qy+b*15+f*9)/15-a2,mz=(qz+b*6+j*2)/12+Z2;
     float n=grid.n(mx,my,mz);
     float dx=(m*(16+10*strength)+j*(8+2*strength)+n*2.8f)*size;
     float xx=x+dx,zz=d+size*(b*8+f*4+n*1.55f);
     float zz2=zz*zz;
     float bright=0,heatval=0;
     float chaos=.39f*b+.24f*f+.15f*n;
     float small=grid.n((qx+m*10+j*7+n*3)/5+X3,(qy+b*14+f*10)/7-a3,qz/8+Z3);
     chaos+=.158f*small;
     for(int i=0;i<count;i++){
      Line l=ls[i];float v=(sq(xx-l.x)+zz2)*l.radius2;
      float q=1-v+chaos;
      float shell=ss(-.26,.14,q)*(1-.82f*ss(.14,.95f,q));
      float val=l.magnitude*shell;
      if(val>bright){bright=val;heatval=l.heat;}
     }
     float g=bright*fmaxf(0,1.0f+.33f*b+.34f*f+.2f*n);
     sum+=g;hot+=g*(1.06f-.47f*heatval+.1f*j);
    }
    float energy=occ*ss(425,484,y)*sum*(fg?.44f:.48f);
    float heat=hot/(sum+.002f);
    if(energy<=0)continue;
    Color &c=col[py*fw+px];
    float core=ss(.64,3.75,energy);
    Color emit=Color{492,63+113*heat+29*core,4+6*heat+core*48}*energy;
    if(fg)emit=emit*Color{.9,.86,.84};
    c+=emit;
    total+=energy;
   }
  }
 }
 void make(float t){layer(t,bed,false);layer(t,front,true);}
};
inline Color response(Color c){
 return {255*(1-expf(-c.r/214)),255*(1-expf(-c.g/288)),255*(1-expf(-c.b/335))};
}
}
