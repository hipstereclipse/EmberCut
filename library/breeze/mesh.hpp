#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace breeze {
using namespace std;
constexpr float tau=6.28318530718f;
constexpr int frames=144,rows=133,height=528;
inline float sq(float a){return a*a;}
inline float sine(float a){return sinf(tau*a);}
inline float cosine(float a){return cosf(tau*a);}
inline float sat(float a){return clamp(a,0.f,1.f);}
inline float ramp(float a,float b,float v){float t=sat((v-a)/(b-a));return t*t*(3-2*t);}
struct Vec{
    float x=0,y=0,z=0;
    Vec operator+(Vec q)const{return {x+q.x,y+q.y,z+q.z};}
    Vec operator-(Vec q)const{return {x-q.x,y-q.y,z-q.z};}
    Vec operator*(float a)const{return {x*a,y*a,z*a};}
    Vec& operator+=(Vec a){x+=a.x;y+=a.y;z+=a.z;return *this;}
    Vec& operator-=(Vec a){x-=a.x;y-=a.y;z-=a.z;return *this;}
    float dot(Vec a)const{return x*a.x+y*a.y+z*a.z;}
    Vec cross(Vec a)const{return {y*a.z-z*a.y,z*a.x-x*a.z,x*a.y-y*a.x};}
    float length()const{return sqrtf(dot(*this));}
    Vec normal()const{return *this*(1/max(.0001f,length()));}
    Vec rotate(Vec angles)const{
        float n=angles.length();Vec u=angles*(1/max(n,.0000001f));
        float c=cosf(n),s=sinf(n);
        return *this*c+u.cross(*this)*s+u*(dot(u)*(1-c));
    }
};
struct Pixel{
    float r=0,g=0,b=0,a=0;
    Pixel operator+(Pixel p)const{return {r+p.r,g+p.g,b+p.b,a+p.a};}
    Pixel operator*(float s)const{return {r*s,g*s,b*s,a*s};}
};
struct RGBA{uint8_t r,g,b,a;};
struct Vertex {Vec base,pos,screen;float diffuse=1;};
struct Mesh{
    string name;
    int w,W,H=560,cols,offset=9;
    bool plant,tree,velvet;
    vector<Vertex> vertices;
    explicit Mesh(string id):name(id){
        tree=id=="evergreen";plant=tree||id=="flowers";velvet=id=="curtain";
        w=tree?352:plant?480:176;W=tree?416:plant?544:288;
        cols=w/4+1;vertices.resize(rows*cols);
        for(int j=0;j<rows;j++)for(int i=0;i<cols;i++){
            auto& v=vertices[j*cols+i];
            v.pos=v.base={i*4.f,j*4.f,0};
        }
    }
    Vec normal(int j,int i,bool rest){
        auto point=[&](int x,int y){
            const Vertex& v=vertices[y*cols+x];
            return rest?v.base:v.pos;
        };
        Vec dx=point(min(i+1,cols-1),j)-point(max(i-1,0),j);
        Vec dy=point(i,min(j+1,rows-1))-point(i,max(j-1,0));
        return dx.cross(dy).normal();
    }
    void project(){
        Vec key={-.644f,-.213f,.734f};
        Vec rim={.92f,-.21f,.31f};
        for(int j=0;j<rows;j++)for(int i=0;i<cols;i++){
            Vertex& v=vertices[j*cols+i];
            Vec n=normal(j,i,false),n0=normal(j,i,true);
            float delta=(n-n0).dot(key);
            float rimDelta=max(0.f,n.dot(rim))-max(0.f,n0.dot(rim));
            float lighting=(plant?.144f:.251f)*delta+.095f*rimDelta;
            v.diffuse=1+clamp(lighting,-.32f,.34f);
            float perspective=1.f/(1.f-(v.pos.z-v.base.z)/1730.f);
            v.screen={2*(.5f*W+(v.pos.x-w*.5f)*perspective),
                      2*(offset+height*.5f+(v.pos.y-height*.5f)*perspective),v.pos.z};
        }
    }
};
// Rasterise the simulated geometry with depth testing. The working texture
// and the 2x2 reconstruction surface contain premultiplied linear light.
struct Renderer {
    Mesh& m;
    int w,h,tw;
    vector<Pixel> texture,buffer;
    vector<float> depth,shadow;
    vector<RGBA> output;
    explicit Renderer(Mesh& mesh):m(mesh),w(2*m.W),h(2*m.H),tw(2*m.w),
        texture(2*height*tw),buffer(w*h),depth(w*h),shadow(m.W*m.H),output(m.W*m.H){
        vector<RGBA> data(texture.size());
        if(fread(data.data(),sizeof(RGBA),data.size(),stdin)!=data.size())exit(4);
        for(size_t k=0;k<data.size();k++){
            auto c=data[k];float a=c.a/255.f;
            // The input is premultiplied in display units before scaling.
            float inv=1.f/max(1.f,float(c.a));
            texture[k]={sq(c.r*inv)*a,sq(c.g*inv)*a,sq(c.b*inv)*a,a};
        }
        for(int j=0;j<m.H;j++)for(int i=0;i<m.W;i++){
            float x=i-m.W*.5f,y=j-(m.tree?530:535);
            float sx=m.tree?82:85;
            shadow[j*m.W+i]=m.plant?
                .39f*expf(-sq(x/(sx*.81f))-sq(y/4.9f))
                +.26f*expf(-sq((x-15)/sx)-sq(y/10.7f)):0.f;
        }
    }
    Pixel sample(float x,float y){
        x=clamp(x*2-.5f,0.f,tw-1.001f);
        y=clamp(y*2-.5f,0.f,height*2-1.001f);
        int i=int(x),j=int(y);float a=x-i,b=y-j;
        const Pixel* p=texture.data()+j*tw+i;
        return (p[0]*(1-a)+p[1]*a)*(1-b)+(p[tw]*(1-a)+p[tw+1]*a)*b;
    }
    void triangle(const Vertex& a,const Vertex& b,const Vertex& c){
        Vec p=a.screen,u=b.screen-p,v=c.screen-p;
        float det=u.x*v.y-u.y*v.x;
        if(fabsf(det)<.0001f)return;
        float inv=1/det;
        int x1=max(0,int(floorf(min({p.x,b.screen.x,c.screen.x}))));
        int x2=min(w,int(ceilf(max({p.x,b.screen.x,c.screen.x}))));
        int y1=max(0,int(floorf(min({p.y,b.screen.y,c.screen.y}))));
        int y2=min(h,int(ceilf(max({p.y,b.screen.y,c.screen.y}))));
        for(int j=y1;j<y2;j++)for(int i=x1;i<x2;i++){
            float x=i+.5f-p.x,y=j+.5f-p.y;
            float s=(x*v.y-y*v.x)*inv,t=(y*u.x-x*u.y)*inv,r=1-s-t;
            if(min({r,s,t})<-.00003f)continue;
            int k=j*w+i;
            float z=r*p.z+s*b.screen.z+t*c.screen.z;
            if(z<depth[k])continue;
            Pixel q=sample(a.base.x*r+b.base.x*s+c.base.x*t,
                           a.base.y*r+b.base.y*s+c.base.y*t);
            if(q.a<.001f)continue;
            depth[k]=z;
            float f=r*a.diffuse+s*b.diffuse+t*c.diffuse;
            buffer[k]={q.r*f,q.g*f,q.b*f,q.a};
        }
    }
    static uint8_t byte(float c){return uint8_t(255*sat(c)+.5f);}
    void draw(){
        fill(depth.begin(),depth.end(),-999.f);
        fill(buffer.begin(),buffer.end(),Pixel{});
        m.project();
        for(int j=0;j<rows-1;j++)for(int i=0;i<m.cols-1;i++){
            const auto* v=&m.vertices[j*m.cols+i];
            triangle(v[0],v[1],v[m.cols]);
            triangle(v[1],v[m.cols+1],v[m.cols]);
        }
        for(int j=0;j<m.H;j++)for(int i=0;i<m.W;i++){
            int k=j*m.W+i;
            auto p=buffer.data()+2*j*w+2*i;
            Pixel q=(p[0]+p[1]+p[w]+p[w+1])*.25f;
            float shade=shadow[k]*(1-q.a);
            q.a+=shade;
            q.r+=shade*.0016f;q.g+=shade*.0006f;q.b+=shade*.0002f;
            if(q.a<.002f){output[k]={};continue;}
            float a=1/q.a;
            output[k]={byte(sqrtf(q.r*a)),byte(sqrtf(q.g*a)),byte(sqrtf(q.b*a)),byte(q.a)};
        }
        if(fwrite(output.data(),4,output.size(),stdout)!=output.size())exit(5);
    }
};
}
