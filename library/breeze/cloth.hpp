#pragma once
#include "mesh.hpp"
namespace breeze {
// Pinned position-based cloth. Warp, weft, diagonal shear and longer
// bending links are measured in the hanging, pleated rest configuration.
struct Cloth{
    struct Link{int i,j;float length,weight;};
    Mesh& m;
    bool gust;
    vector<Vec> x,old,reference;
    vector<Link> links;
    explicit Cloth(Mesh& mesh,bool windy):m(mesh),gust(windy),
        x(m.vertices.size()),old(x),reference(x){
        for(int j=0;j<rows;j++)for(int i=0;i<m.cols;i++){
            int k=j*m.cols+i;auto& v=m.vertices[k];
            float a=float(j)/(rows-1),b=v.base.x;
            float curved=m.velvet?b-22*a*a*a: b+33*sq(a)+8*sine(.61f*a);
            v.base.z=(m.velvet?4.53f:3.93f)*sine(curved/31.4f+.057f*sine(1.42f*a))
                +1.28f*cosine(curved/17.97f)+2.72f*sine(a*.8f+b/77.f)
                +a*a*6.12f*sine(b/93.f-.17f*a);
            x[k]=old[k]=v.pos=v.base;
        }
        auto attach=[&](int i,int j,float stiffness){
            links.push_back({i,j,(x[i]-x[j]).length(),stiffness*(i<m.cols?1.f:.5f)});
        };
        int w=m.cols;
        for(int j=0;j<rows;j++)for(int i=0;i<w;i++){
            int a=j*w+i;
            if(i+1<w)attach(a,a+1,.94f);
            if(j+1<rows)attach(a,a+w,.99f);
            if(j+1<rows&&i+1<w)attach(a,a+w+1,.53f);
            if(j+1<rows&&i>0)attach(a,a+w-1,.53f);
            if(i+2<w)attach(a,a+2,.38f);
            if(j+2<rows)attach(a,a+2*w,.54f);
            if(j+4<rows)attach(a,a+4*w,.27f);
        }
        // Settle through two full wind periods before taking the first pose.
        for(int f=0;f<2*frames;f++)step(f%frames);
        reference=x;
    }
    void step(int frame){
        constexpr int steps=4;constexpr float dt=1.f/(24*steps);
        float sign=m.velvet?1.f:-1.f;
        float amplitude=(gust?.807f:.241f)*(m.velvet?.76f:1.f);
        for(int q=0;q<steps;q++){
            float t=(frame+float(q)/steps)/frames;
            for(int j=1;j<rows;j++){
                float h=float(j)/(rows-1),u=t-.092f*h;
                float wind=sine(u+.03f)+.49f*sine(2*u+.48f)
                          +.256f*sine(3*u+.09f)+.148f*sine(5*u+.34f);
                float lift=.71f*cosine(2*u+.39f)+.53f*sine(3*u-.27f)+.24f*sine(5*u+.41f);
                for(int i=0;i<m.cols;i++){
                    int k=j*m.cols+i;
                    float s=float(i)/(m.cols-1);
                    float pulse=sine(2.1f*s+5*t-.74f*h);
                    float side=.48f+.54f*(m.velvet?s:1-s);
                    Vec pull=m.vertices[k].base-x[k];
                    Vec pressure{sign*(384.f*wind+27*pulse),-26*fabsf(wind),
                        side*(287*lift+86*pulse+41*cosine(3*s+4*t+h))};
                    Vec f=pressure*(amplitude*h*(.59f+.44f*side))
                         +Vec{0,184.f,0}+pull*12.7f;
                    Vec velocity=(x[k]-old[k])*.955f;
                    old[k]=x[k];
                    x[k]+=velocity+f*(dt*dt);
                }
            }
            for(int iteration=0;iteration<3;iteration++){
                for(const auto& l:links){
                    Vec d=x[l.i]-x[l.j];
                    float distance=d.length();
                    Vec impulse=d*(l.weight*(1-l.length/max(.001f,distance)));
                    if(l.i>=m.cols)x[l.i]-=impulse;
                    x[l.j]+=impulse;
                }
            }
        }
    }
    void pose(int frame){
        if(frame)step(frame-1);
        for(size_t i=0;i<x.size();i++){
            auto& v=m.vertices[i];
            v.pos=frame?v.base+(x[i]-reference[i]):v.base;
        }
    }
};
}
