#pragma once
#include "core.h"
namespace hall{
constexpr int W=2560,H=1440;
constexpr float S=W/1672.f;
constexpr int area=W*H;
struct Point {float x,y;};
using Plate=vector<Pixel>;
Plate background(area);
vector<float> window(area);
vector<Color> relight(area);
string tmp;
constexpr int at(float x){return int(x*S);}
inline float coord(int pixel){return (pixel+.5f)/S-.5f;}
template<size_t size> float lookup(const Point (&points)[size],float x){
 for(int i=1;i<(int)size;i++)if(x<points[i].x)return lerp1(points[i-1].y,points[i].y,sat((x-points[i-1].x)/(points[i].x-points[i-1].x)));
 return points[size-1].y;
}
void setup(const string& dir) {
 tmp=dir;
 auto f=fopen((tmp+"/hall.rgb").c_str(),"rb");
 if(!f || fread(background.data(),3,area,f)!=area)abort();
 fclose(f);
 // The opening narrows around the cushions, loose fleece and carved columns.
 constexpr Point bottom[]={{1040,490},{1067,498},{1087,506},{1120,504},{1159,497},{1166,519},{1198,517},{1203,515},{1210,545},{1218,565},{1252,562},{1272,568},{1298,563},{1341,568},{1379,564},{1419,572},{1456,567},{1496,568},{1529,530},{1550,536},{1570,531},{1592,511},{1618,516},{1652,511}};
 constexpr Point left[]={{0,1197},{58,1190},{112,1146},{170,1112},{203,1082},{274,1064},{300,1065},{301,1073},{334,1070},{342,1058},{501,1059}};
 constexpr Point right[]={{0,1480},{56,1520},{128,1599},{165,1616},{221,1632},{224,1625},{254,1629},{272,1644},{285,1638},{290,1644},{500,1646}};
 for(int j=0;j<H;j++){
  float y=coord(j);
  for(int i=0;i<W;i++){
   int k=j*W+i;Color c=background[k];float x=coord(i);
   if(x>1042&&x<1651&&y<575){
    float arch=ss(lookup(left,y)-1,lookup(left,y)+1,x)*ss(lookup(right,y)+1,lookup(right,y)-1,x);
    float stone=ss(5,32,c.b-c.r);
    float inside=ss(278,320,y)+ss(278,241,y)*ss(5,0,fabsf(y-184)/12+fabsf(x-1480)/12);
    float mask=arch*ss(-.8,1.6,lookup(bottom,x)-y)*max(stone,inside);
    window[k]=sat(mask);
   }
   if(x<1090) {
    float light=expf(-sq((x-225)/455)-sq((y-654)/364))*ss(1089,899,x);
    float reflected=expf(-sq((x-316)/454)-sq((y-805)/96));
    float direct=expf(-sq((x-220)/251)-sq((y-608)/190));
    // Warm direct and indirect light fall off at different rates.
    relight[k]=Color{.147f,.116f,.079f}*c*light+Color{11,3.24f,.41f}*direct+Color{7.5,3.5,1}*reflected;
   }
  }
 }
}
struct Frame {
 Plate image;
 int id;float t;
 Frame(int n):image(background),id(n),t(float(n)/fps){}
 template<typename Func>
 void region(float x1,float y1,float x2,float y2,Func fn){
  int i0=max(0,at(x1)),i1=min(W,at(x2)+2),j0=max(0,at(y1)),j1=min(H,at(y2)+2);
  for(int j=j0;j<j1;j++)for(int i=i0;i<i1;i++){
   int k=j*W+i;image[k]=pix(fn(Color(image[k]),coord(i),coord(j),k));
  }
 }
 void glow(float x,float y,float rx,float ry,Color light){
  region(x-2.15f*rx,y-2.15f*ry,x+2.15f*rx,y+2.15f*ry,[=](Color c,float px,float py,int){
   float d=sq((px-x)/rx)+sq((py-y)/ry);
   return c+light*expf(-d);
  });
 }
 void night(){
  // Wisps of mist in moonlight.
  float moon=2.4f*wave(2,t)+1.8f*wave(3,t,1.2f);
  region(1250,0,1655,370,[&](Color c,float x,float y,int k){
   return c+Color{.69,.84,1}*(moon*window[k]*expf(-sq((x-1479)/111)-sq((y-184)/109)));
  });
  // Variable reflected light on the moving water.
  constexpr Point riverBank[]={{1318,534},{1350,527},{1423,527},{1456,531},{1494,537},{1520,542}};
  constexpr Point nearBank[]={{1318,538},{1351,552},{1387,558},{1430,564},{1483,565},{1510,563}};
  region(1318,520,1526,570,[&](Color c,float x,float y,int k){
   float w=window[k]*ss(0,2,y-lookup(riverBank,x))*ss(0,4,lookup(nearBank,x)-y);
   float a=grid.n(x*.064f,y*.79f,64*t/duration);
   float b=grid.n(x*.123f,y*1.6f,128*t/duration);
   float v=(a*.7f+b*.38f)*w;
   float gleam=(bump((x-1393)*.17f)+bump((x-1438)*.082f)+.58f*bump((x-1349)*.33f));
   return c+Color{1.18f,.93f,.61f}*((9+gleam*28)*v);
  });
  mt19937 gen(66311);
  auto randf=[&](){return gen()*(1.f/4294967296.f);};
  // Snow in perspective. Depth changes the fall speed, focus, trajectory and translucency.
  float breeze=16*wave(4,t)+11*wave(7,t,3)+6*wave(12,t);
  for(int i=0;i<2016;i++){
   float depth=powf(randf(),2.72f), phase=randf()*tau;
   float drift=1+depth*1.54f;
   float count=roundf((2.2f+6.9f*depth)*(.75f+.55f*randf()));
   float sy=fract(randf()+count*t/duration);
   float base=randf();
   float y=sy*682-61+(2+5*depth)*wave(16+i%20,t,phase);
   float vx=-1-roundf(randf()*2.1f+depth*1.8f);
   float sx=fract(base+vx*t/duration);
   float wind=breeze*drift+(6+17*depth)*wave(6+i%14,t,phase)+3.1f*drift*wave(15+i%24,t,phase*3);
   float x=923.f+855.f*fract(sx+wind/855);
   float focus=ss(.7,1.,depth);
   float radius=(.672f+depth*1.6f)*(.61f+.78f*randf())+.89f*focus;
   float power=(.52f+.52f*randf())*(.75f+.22f*wave(11+i%27,t,phase*3))*(.72f+.32f*depth-.49f*focus);
   if(x<1041||x>1656||y>585||y<-10) continue;
   float ry=sqrtf(sq(radius)+sq(count*682/(duration*fps)*.231f));
   float rx=radius;
   region(x-2*rx-1,y-2*ry,x+2*rx+1,y+2*ry,[&](Color c,float px,float py,int k){
    float d=sq((px-x+.19f*(py-y))/rx)+sq((py-y)/ry);
    return mix(c,{226,242,255},window[k]*power*expf(-d*(1.06f-focus*.15f)));
   });
  }
 }
 void tree(){
  // Individual tapers and glints in the tree.
  static const Point lights[]={{810,146},{876,223},{864,264},{766,282},{775,310},{742,273},{823,229},{927,347},{793,393},{886,410},{700,370},{665,431},{732,426},{773,457},{911,485},{645,478},{638,587},{693,554},{780,594},{804,582},{920,574},{953,548},{845,538},{813,365},{859,190},{976,481},{723,356},{954,622},{729,407},{900,405},{686,563},{705,591}};
  int i=0;
  for(auto l:lights){
   float a=.5f+.29f*wave(9+i%14,t,i*5.1f)+.21f*wave(25+i%9,t,i*2.3f);
   float v=.03f+.78f*sq(a)+.17f*grid.signal(t,3.4f,i*2.7f);
   float r=(i%5)*1.3f+9.2f;
   if(!i)r=44;
   glow(l.x,l.y,r,r,Color{46,24,5}*v);
   if(i)glow(l.x,l.y,4,4,Color{46,32,10}*v);
   i++;
  }
 }
 void candles(){
  struct Wick{float x,y,h,r;};
  constexpr Wick lights[]={{1472.4,667.9,41.6,5.15},{1536.6,731.6,35.2,5.0},{76.9,21.4,12.5,3.05},{123.3,111.6,13.8,2.85},{489,184.1,14.6,2.42},{533.6,232.4,15.6,2.84}};
  int i=0;
  float paired=0;
  for(auto [x,y,h,r]:lights){
   float seed=i*3.794f+9;
   float f=.52f*grid.signal(t,4.35f,seed)+.25f*grid.signal(t,10.2f,seed+9)+.21f*wave(53+i,t,seed);
   float tilt=(.082f*grid.signal(t,4.3f,seed+2.4f)+.048f*wave(52+i,t,i)+.038f*wave(27,t))*h;
   float height=h*(1+.154f*f+.032f*wave(142+i,t,i));
   float waver=r*.4f*grid.signal(t,6.33f,seed-3);
   float scale=i<2?1:.52f;
   if(i<2)paired+=f*.5;
   // Rebuild each flame above its wick with an independently drifting hot core.
   region(x-6*r,y-1.38f*h,x+6*r,y+3,[&](Color c,float px,float py,int k){
    float d=px-x,dy=y-py;
    float k0=ss(2.33f,1.34f,fabsf(d)/r)*ss(-.7f,1.12f,dy)*ss(1.13f,.93f,dy/h);
    int w=at(r*2.06f);
    Color sample=mix(background[k-w],background[k+w],sat(.5f+.24f*d/r));
    c=mix(c,sample,k0);
    float z=sat(dy/height);
    float axis=tilt*powf(z,1.73f)+waver*sinf(z*tau-.1f)*z;
    float width=r*(1.05f-.11f*f)*powf(max(.0f,1-sq(z)),.88f)*ss(-.13,.21,z);
    float q=(fabsf(d-axis)-width);
    float visible=ss(-.8f,1.6f,dy)*ss(height+1,height-1,dy);
    float core=ss(r*.38f,-r*.57f,q)*visible;
    float glow=expf(-sq((d-axis)/(r*1.51f)))*visible;
    c=screen(c,Color{123,94,35}*glow);
    return mix(c,{255,255,244},core);
   });
   glow(x,y-h*.49f,32*scale,38*scale,Color{25,19,9}*f);
   glow(x,y+5,117*scale,127*scale,Color{12,9,3.1f}*f);
   i++;
  }
  glow(1493,923,141,79,Color{26,18,8}*paired);
 }
 void cup(){
  region(792,571,969,755,[&](Color c,float x,float y,int){
   float h=754-y;
   if(h<0)return c;
   float u=h/164;
   float m=grid.n(x*.028f,h*.024f-64*t/duration,3+cosf(t*tau/duration));
   float v=grid.n(x*.059f+1.1f*m,h*.047f-128*t/duration,1.06f);
   float q=grid.n(x*.119f+1.1f*v,h*.089f-256*t/duration,9);
   float a=(1+1.34f*u);
   float d=(x-878-10*u-m*11*a-v*4*a-q*1.2f*a);
   float w=.63f*bump((d+8)/11)+.39f*bump((d-8)/6.1f)+.41f*bump((d-14)/12);
   float steam=ss(0,16,h)*ss(157,25,h)*w*(1+.41f*m+.28f*v+.16f*q);
   return screen(c,Color{43,40,31}*steam);
  });
 }
 void hearth();
 void render(){hearth();night();tree();candles();cup();}
};
}
