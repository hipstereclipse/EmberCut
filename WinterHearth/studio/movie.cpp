#include "scene.h"
#include "flame.h"
#include "flame_alt/flame_alt.h"
#include <omp.h>
using namespace hall;
namespace hall {
void Frame::hearth(){
 using namespace flame;
 vector<_Float16> data(fw*fh*3);
 auto f=fopen((tmp+"/fire/"+to_string(id%frames)+".bin").c_str(),"rb");
 if(!f||fread(data.data(),2,data.size(),f)!=data.size())abort();
 fclose(f);
 vector<float> plumes(400*300*3);
 generateAlt(t,plumes.data());
 Field light;
 float sum=0;
 // Separate hot surfaces, flame tips, and the less opaque rear bed of coals.
 for(int y=0;y<fh;y++)for(int x=0;x<fw;x++){
  int i=y*fw+x;int ay=y+fy-410,ax=x+fx-10;
  Color back={(float)data[i*3],(float)data[i*3+1],(float)data[i*3+2]};
  Color front={};
  if(ay>=0&&ay<300&&ax>=0&&ax<400){
   int j=3*(400*ay+ax);
   front={plumes[j],plumes[j+1],plumes[j+2]};
   front=front*ss(0,13,ax)*ss(0,25,x)*ss(fw-1,fw-19,x);
  }
  float energy=.64f-.24f*ss(620,690,y+fy);
  Color flame=screen(back*energy,front*Color{.942f,1,.96f});
  flame.r=min(flame.r*1.084f,255.f);
  light.col[i]=flame;
  sum+=flame.g;
 }
 float flux=clamp((sum/3010000.f-1),-.33f,.37f);
 float flick=flux*.87f+.083f*grid.signal(t,2.63,8)+.038f*grid.signal(t,6.6,2.1f)+.022f*wave(22,t);
 // Indirect hearth light on wood, rug and stone.
 float exposure=.82f+flick*1.96f;
 for(int j=0;j<H;j++){
  for(int i=0;i<at(1090);i++){
   int k=j*W+i;
   image[k]=pix(Color(image[k])+relight[k]*exposure);
  }
 }
 glow(216,597,164,140,Color{34,8,1}*(1+flick*1.12f));
 glow(198,627,110,64,Color{25,5,0}*(1+flick*1.2f));
 // Changing embers along and below the log faces.
 region(54,603,399,749,[&](Color c,float x,float y,int){
  float fire=sat((c.r-c.g*.71f-36)/128)*ss(749,714,y)*ss(603,677,y)*ss(399,318,x)*ss(54,129,x);
  float a=grid.n(x*.081f,y*.12f,t/duration*128);
  float b=grid.n(x*.041f,y*.061f,t/duration*64);
  return c+Color{40,29,7}*(fire*(.26f+.64f*a+.85f*b+1.54f*flick));
 });
 region(fx,fy,fx+fw,fy+fh,[&](Color c,float x,float y,int){
  return screen(c,light.get(x,y));
 });
 // Rising orange sparks. A short blurred streak follows each moving ember.
 mt19937 rng(41086);
 auto r=[&](){return rng()*(1.f/4294967296.f);};
 for(int i=0;i<294;i++){
  float sec=duration*fract(t/duration+r());
  float life=.36f+1.54f*r(),a=sec/life;
  float p=tau*r(),x0=106+r()*214,y0=675-r()*49,size=.33f+.61f*r();
  float vx=(r()-.5f)*66,speed=66+r()*124,bright=.38f+r()*.61f;
  if(a>=1)continue;
  float y=y0-speed*sec*(1-.143f*sec);
  float x=x0+vx*sec+7*sinf(7*sec+p)+3*cosf(sec*12+p);
  float vel=vx+49*cosf(7*sec+p)-36*sinf(sec*12+p);
  float intensity=ss(0,.09f,a)*ss(1,.69f,a)*ss(435,494,y)*ss(65,114,x)*ss(390,334,x)*bright*(.83f+.17f*sinf(sec*28+p));
  if(intensity<.005f)continue;
  glow(x,y,size*4,size*4,Color{61,15,1}*intensity);
  region(x-5,y-6,x+5,y+6,[&](Color c,float px,float py,int){
   float a=clamp(-(py-y)*.94f/(speed*(1-.285f*sec)),-.009f,.009f);
   float d=sq((px-x-a*vel)/size)+sq((py-y+a*speed*(1-.285f*sec))/(size*1.27f));
   return c+Color{312,143,33}*(expf(-d)*intensity);
  });
 }
 if(id%96==0)fprintf(stderr,"Frame %d, flame flux %.3f\n",id,sum/3010000.f);
}
}
int main(int argc,char**argv){
 if(argc<3)return 1;
 setup(argv[1]);
 if(string(argv[2])=="png"){
  for(int i=3;i<argc;i++){
   Frame shot(atoi(argv[i]));shot.render();
   save((tmp+"/frame"+argv[i]+".png").c_str(),W,H,shot.image.data());
  }
  return 0;
 }
 int count=atoi(argv[2]),start=argc>3?atoi(argv[3]):0;
 #pragma omp parallel for ordered schedule(static,1)
 for(int n=0;n<count;n++){
  Frame shot((start+n)%frames);shot.render();
  #pragma omp ordered
  if(fwrite(shot.image.data(),3,area,stdout)!=area)abort();
 }
}
