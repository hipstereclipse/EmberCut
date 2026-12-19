#pragma once
#include "mesh.hpp"
namespace breeze {
// Elastic rotation at the root of each stem. Neighbouring stems share
// trunk movement but retain their own mass, damping, axis and wind delay.
struct Branch{
    Vec hinge,tip;
    float radius,stiffness,phase,flex;
    Vec rotation,velocity,initial,delta;
};
struct Weights{float root=0;vector<pair<int,float>> bones;};
struct Plant{
    Mesh& m;
    bool gust;
    vector<Branch> bones;
    vector<Weights> skin;
    explicit Plant(Mesh& mesh,bool windy):m(mesh),gust(windy),skin(mesh.vertices.size()){
        auto add=[&](float x,float y,float a,float b,float radius,float k,float flex){
            float sx=m.w/(m.tree?377.f:511.f),sy=height/565.f;
            float phase=.196f*bones.size()+.02f;
            bones.push_back({{x*sx,y*sy,0},{a*sx,b*sy,0},radius,k,phase,flex,{},{},{},{}});
        };
        if(m.tree){
            add(187,435,191,6,62,29,.38f);
            add(191,153,149,87,35,44,1.21f);
            add(192,152,250,93,38,63,1.36f);
            add(190,202,72,176,42,50,.95f);
            add(190,220,303,155,41,46,1.22f);
            add(189,289,54,241,33,65,1.08f);
            add(190,289,310,240,41,47,.87f);
            add(189,302,24,339,49,31,1.11f);
            add(187,301,353,325,42,45,1.04f);
            add(187,348,15,396,41,49,.91f);
            add(187,362,339,388,34,37,.85f);
            add(187,386,43,452,31,42,.83f);
            add(191,379,299,462,26,51,.84f);
            // Ornaments hang from branch tips on shorter, faster pivots.
            add(144,105,144,139,17,75,.92f);
            add(225,167,225,210,22,66,.84f);
            add(142,204,137,237,21,81,.81f);
            add(274,263,274,304,22,69,.71f);
            add(106,310,106,344,21,72,.73f);
            add(238,368,238,407,22,70,.69f);
        }else{
            add(245,298,240,55,84,33,.81f);
            add(202,298,119,13,31,54,1.22f);
            add(223,299,29,104,56,43,.97f);
            add(253,293,277,17,46,55,1.15f);
            add(289,298,458,83,44,49,1.12f);
            add(266,288,488,212,47,57,.88f);
            add(240,294,14,233,44,45,.73f);
            add(274,293,457,313,31,50,.72f);
            // Heavier flower heads on stems with different natural frequencies.
            add(219,299,132,170,58,35,.69f);
            add(249,297,233,217,70,28,.61f);
            add(277,300,339,91,61,32,.63f);
        }
        for(size_t i=0;i<m.vertices.size();i++){
            auto& v=m.vertices[i];auto& q=skin[i];
            Vec p=v.base;
            q.root=m.tree?ramp(413,330,p.y):ramp(281,217,p.y);
            if(m.tree)q.root=max(q.root,ramp(55,123,fabsf(p.x-176))*ramp(453,384,p.y));
            if(!m.tree)q.root=max(q.root,ramp(121,182,fabsf(p.x-233))*ramp(315,264,p.y));
            if(q.root<.00001f)continue;
            float total=.035f;
            for(int j=1;j<int(bones.size());j++){
                auto& b=bones[j];
                Vec axis=b.tip-b.hinge;
                float along=sat((p-b.hinge).dot(axis)/axis.dot(axis));
                float d=(p-(b.hinge+axis*along)).length();
                float w=expf(-sq(d/b.radius))*ramp(.05f,.74f,along);
                if(m.tree&&j>=13)w*=2.8f;
                if(!m.tree&&j>=8)w*=4.6f;
                if(w<.002f)continue;
                q.bones.push_back({j,w});total+=w;
            }
            for(auto& influence:q.bones)influence.second/=total;
            v.base.z=q.root*(9*sine(.0047f*p.x+.48f)+5*cosine(.0126f*p.y-.0027f*p.x));
        }
        for(int i=0;i<frames*2;i++)step(i%frames);
        for(auto& b:bones)b.initial=b.rotation;
    }
    void step(int frame){
        constexpr float dt=1.f/120;
        for(int j=0;j<5;j++)for(auto& b:bones){
            float t=(float(frame)+j*.2f)/frames;
            float lag=.13f*(1-b.tip.y/height)+.029f*sine(b.phase);
            float u=t+lag;
            float breeze=sine(u+.08f)+.43f*sine(2*u+.42f)+.31f*sine(3*u+.08f);
            float rustle=cosine(5*t+b.phase)+.41f*sine(7*t+1.37f*b.phase);
            float strength=(gust?.052f:.014f)*b.flex*(m.tree?.91f:.47f);
            Vec target=Vec{.47f*cosine(2*u)+.14f*rustle,
                          .51f*sine(3*u+.51f*b.phase),breeze+.39f*rustle}*strength;
            Vec a=(target-b.rotation)*b.stiffness-b.velocity*(1.12f*sqrtf(b.stiffness));
            b.velocity+=a*dt;b.rotation+=b.velocity*dt;
        }
    }
    void pose(int frame){
        if(frame)step(frame-1);
        for(auto& b:bones)b.delta=b.rotation-b.initial;
        auto& stem=bones[0];
        for(size_t i=0;i<m.vertices.size();i++){
            auto& v=m.vertices[i];
            auto& q=skin[i];
            v.pos=v.base;
            if(q.root<=.00001f)continue;
            Vec arm=v.base-stem.hinge;
            Vec movement=(arm.rotate(stem.delta)-arm)*(.63f+.37f*ramp(356,0,v.base.y));
            for(auto [id,weight]:q.bones){
                auto& b=bones[id];
                Vec d=v.base-b.hinge;
                movement+=(d.rotate(b.delta)-d)*weight;
            }
            v.pos+=movement*q.root;
        }
    }
};
}
