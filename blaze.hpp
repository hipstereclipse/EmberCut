#pragma once
// A wood fire sampled in local 960-square hearth coordinates. Reconstruct
// rising gas at the requested source time, including the earlier cross-draft
// that reached the tips. No previous-frame state is needed on a seek.
#include "frame.hpp"

namespace blaze {
using firelight::RGB;

class Fire {
    // Four separate sheets along the viewing ray. The native filter uses
    // GCC/Clang vector arithmetic to evaluate all four together.
    using Vec = float __attribute__((vector_size(16)));
    static Vec clip(Vec v) { return v < 0 ? 0.f : v > 1 ? 1.f : v; }
    static float sum(Vec v) { return v[0]+v[1]+v[2]+v[3]; }
    static Vec mix(Vec a, Vec b, float t) { return a+(b-a)*t; }
    static float sat(float x) { return std::clamp(x,0.f,1.f); }
    static float smooth(float x) { x=sat(x); return x*x*(3-2*x); }

    struct Field {
        Vec values[64][64];
        Field() {
            uint32_t n=129;
            auto next=[&] {
                n=n*1664525u+1013904223u;
                return (n>>8)*(2.f/16777216.f)-1.f;
            };
            for (auto &row:values) for (auto &p:row) p=Vec{next(),next(),next(),next()};
        }
        Vec operator()(float x,float y) const {
            // Coordinates are positive and reduced modulo 64 before lookup.
            int i=int(x), j=int(y);
            float u=x-i, v=y-j;
            u=u*u*(3-2*u);
            v=v*v*(3-2*v);
            auto *a=values[j&63], *b=values[(j+1)&63];
            int k=(i+1)&63;
            return mix(mix(a[i&63],a[k],u),mix(b[i&63],b[k],u),v);
        }
    };
    inline static const Field noise{};

    // Fixed gas outlets stay behind the logs even on a dying fire. Only
    // the width, height and radiance of each flame follow the burn.
    static constexpr int step=6, width=87, rows=85;
    static constexpr float bottom=798, base=762;
    struct Cell { Vec mixture, emission; };
    std::vector<Cell> grid;
    float gain, height, turb, seed;
    float flow[6];
    bool coarse, detail;

public:
    Fire(const Frame& f, int wood, float strength) {
        float size=std::sqrt(std::max(0.f,strength));
        gain=smooth(strength*5)*(.73f+.27f*size);
        if (gain<=0) return;
        // Oak, birch, pine and embers have different widths and buoyancy.
        float radius=wood==0?20:wood==1?17:wood==2?18:13;
        float spread=.38f+.62f*std::min(1.f,size);
        height=(wood==0?259:wood==1?241:wood==2?284:96)*(.23f+.77f*size);
        turb=(.61f+.78f*f.turbulence)*(.39f+.61f*std::min(1.f,size));
        coarse=f.size<390;
        detail=f.size>=720;
        seed=128+std::fmod((f.seed%10007)*.2017f+wood*9.37f,64.f);
        // Reduce in double precision to preserve subframe motion hours into
        // the film. Successive eddies rise at slightly different velocities.
        double time=f.t*(wood==2?1.17:wood==0?.98:1.05);
        auto phase=[&](double freq){ return 128+float(std::remainder(seed-freq*time,64.)); };
        constexpr double rates[]={4.23071,8.5103,18.1419,37.7711,61.325,91.163};
        for (int i=0;i<6;++i) flow[i]=phase(rates[i]);

        // Stagger the jets on the four sheets so a channel in one flame
        // occasionally reveals another tongue burning behind it.
        float fuel[4][257]{};
        for (int j=0;j<4;++j) {
            float s=seed+j*8.78f;
            for (int k=-3;k<=3;++k) {
                auto fixed=noise(s+k,42.72f);
                auto flick=noise(s+k,phase(2.73))*f.flicker;
                float center=k*68+j*17-23+20*fixed[1]+15*flick[0];
                float w=std::max(7.f,radius+7*fixed[2]+7*flick[1]);
                float side=center/174;
                float amp=(.90f+.22f*fixed[0]+.37f*flick[2])*(1-.83f*side*side);
                for (int i=0;i<=256;++i) {
                    float d=((i-128)*2.f-center)/w;
                    fuel[j][i]=std::max(fuel[j][i],amp-.97f*d*d);
                }
            }
        }

        // Cache the large-scale motion on a coarse grid. Fine folds are
        // evaluated per output pixel and follow this rising flow.
        float wind=f.wind(f.t), tilt=std::cos(f.angle);
        grid.resize(width*rows);
        for (int j=0;j<rows;++j) {
            float h=std::max(0.f,base-bottom+j*step), r=h/height;
            if (r>1.65f) break;
            float age=h*.0028f;
            float draft=.41f*wind+.41f*f.wind(f.t-age*.53f)+.18f*f.wind(f.t-age);
            auto eddy=noise(seed,r*1.67f+phase(1.67));
            float dx=tilt*draft*h*.37f+turb*(.11f*h+7)*eddy[2];
            float stretch=(.55f+.45f*smooth(r*1.8f))*turb;
            float pulse=1+f.flicker*(eddy[0]*.24f+eddy[1]*.14f);
            float scale=(1+.16f*r)/spread;
            float v=h*(1-.11f*r);
            for (int i=0;i<width;++i) {
                float u=(i-width/2)*step-dx;
                auto a=noise(seed+u*.021f,flow[0]+v*.012f);
                auto b=noise(seed+u*.038f+.8f*a[0],flow[1]+v*.024f+.7f*a[1]);
                auto twist=(a*26+b*14)*stretch;
                auto heat=a*.32f+b*.19f;
                auto &cell=grid[j*width+i];
                for (int k=0;k<4;++k) {
                    float ix=std::clamp(128+(u+twist[k])*scale*.5f,0.f,255.99f);
                    int l=int(ix);
                    float p=fuel[k][l]+(fuel[k][l+1]-fuel[k][l])*(ix-l);
                    float q=heat[(k+2)%4];
                    cell.mixture[k]=p-r+q;
                    cell.emission[k]=(1.14f+1.73f*q)*pulse*smooth(p*4.6f);
                }
            }
        }
    }

    RGB sample(float x,float y,const firelight::Palette* palette=nullptr) const {
        if (gain<=0 || y>=base || y<=342 || std::abs(x-480)>=220) return {};
        float h=base-y, r=h/height;
        if (r>=1.65f) return {};

        // Follow fine turbulence backwards to the cached mixture. Drop
        // subpixel eddies in the small preview to keep tips from sparkling.
        float u=x-480, v=h*(1-.09f*r);
        auto a=noise(seed+u*.037f,flow[1]+v*.022f+7);
        auto b=noise(seed+u*.088f+.98f*a[0],flow[2]+v*.044f+.81f*a[1]);
        float jx=10*a[0]+6*b[0], jy=13*a[1]+7*b[2];
        auto heat=a*.148f+b*.114f;
        if (!coarse) {
            auto c=noise(seed+u*.193f+2.22f*a[0]+1.07f*b[0],flow[3]+v*.091f+1.74f*a[1]+.86f*b[2]);
            auto d=noise(seed+u*.268f+2.1f*a[3]+.87f*b[1],flow[4]+v*.143f+1.92f*a[1]+.83f*b[3]);
            jx+=3.6f*c[0]+1.74f*d[0];
            jy+=4.2f*c[1]+2.47f*d[1];
            heat+=c*.092f+d*.063f;
            if (detail) {
                auto e=noise(seed+u*.441f+2.1f*a[0]+1.71f*b[1]+.75f*c[3],
                             flow[5]+v*.215f+1.7f*a[2]+1.11f*b[1]+.65f*c[2]);
                heat+=e*.071f;
                jx+=1.07f*e[2];
                jy+=1.56f*e[3];
            }
        }
        float X=width/2+(u+jx*turb)/step, Y=(bottom-y+jy*turb)/step;
        int i=int(X), j=int(Y);
        if (i<0 || i+1>=width || j<0 || j+1>=rows) return {};
        auto p=&grid[i+width*j];
        auto interpolate=[&](Vec Cell::*field) {
            return mix(mix(p[0].*field,p[1].*field,X-i),mix(p[width].*field,p[width+1].*field,X-i),Y-j);
        };

        // Soot radiates most intensely at the interface with fresh air.
        // The fuel-rich core stays translucent. Sum radiance over depth,
        // then roll off orange, gold and white highlights independently.
        auto d=interpolate(&Cell::mixture)+heat;
        auto q=interpolate(&Cell::emission)*(heat*1.45f+1);
        auto body=clip(d*3.2f+.41f), rim=clip(d*-1.85f+1.13f);
        float mask=gain*smooth((y-342)*.016f)*smooth((220-std::abs(u))*.024f)
                  *smooth(h*.043f)*smooth(1.65f-r);
        float bright=mask*sum(body*(rim*.76f+.23f)*q);
        float glow=mask*sum(clip(d*1.52f+.88f)*q)*.31f;
        RGB natural{sat(1.67f*bright+glow),sat(.67f*bright+.229f*glow),
                    sat(.347f*bright*smooth(bright*.45f))};
        if(!palette || !palette->enabled) return natural;

        // In the colored gas, individual sheets remain visible through one
        // another. A narrow reaction front winds around the transparent
        // fuel. As the gas rises this bright band dissolves into a faint veil.
        auto z=d-heat*.28f;
        auto shell=z-.085f;
        auto reaction=clip(1.f/(1.f+shell*shell*78.f)-.06f);
        auto envelope=clip(z*4.3f+.85f)*clip(1.21f-z*1.52f);
        auto oxygen=clip(.6f+a*.44f+b*.24f-r*.38f);
        auto light=q*reaction*(.32f+oxygen*1.22f);
        float veil=mask*smooth((1.54f-r)*1.25f);
        float gas=veil*sum(q*(envelope*.5f+reaction*.39f))*(.71f+.72f*r);
        float front=veil*sum(light)*(2.63f-.94f*r);
        float heatLight=.036f*front*front+.035f*bright*bright;
        return natural.mix(palette->radiance(gas,front,heatLight),palette->strength);
    }
};
} // namespace blaze
