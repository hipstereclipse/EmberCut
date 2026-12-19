#pragma once
#include "frame.hpp"

// A turned hull seen from below. Slice the surface of revolution at each
// screen x, intersect the near and far arcs, and keep the closest surface.
// Units are hull radii. Positive y points down, positive z toward the lens.
namespace sky {
namespace disc {
using firelight::smooth;
inline float sq(float x) { return x*x; }
inline float sat(float x) { return std::clamp(x,0.f,1.f); }
inline float fract(float x) { return x-std::floor(x); }
struct RGB {
    float r=0, g=0, b=0;
    RGB operator*(float k) const {return {r*k,g*k,b*k};}
    RGB operator+(RGB v) const {return {r+v.r,g+v.g,b+v.b};}
};
constexpr RGB ice{.35f,.82f,1.12f}, silver{.82f,.93f,1.03f}, amber{1,.43f,.15f};
struct Texel {
    RGB color;
    float alpha=0, z=-2;
};
enum Material {Metal, Glass, Ports, Rim, Vent, Thruster, Coil, Core};
struct Ring {float r, h; Material mat=Metal;};
// Each material describes the strip from the preceding ring.
constexpr Ring hull[]={
    {0,-.399},{.10,-.391,Glass},{.19,-.366,Glass},{.252,-.330,Glass},
    {.30,-.275,Glass},{.321,-.267},{.334,-.248},{.341,-.244,Vent},
    {.378,-.239},{.382,-.211,Ports},{.398,-.200},{.473,-.185},
    {.48,-.176,Vent},{.55,-.158},{.683,-.119},{.74,-.107},{.75,-.095,Vent},
    {.868,-.074},{.944,-.051},{.983,-.036},{.993,-.023},{.992,.007,Rim},
    {1,.012},{.994,.024},{.967,.033},{.948,.04,Vent},{.937,.046,Coil},
    {.88,.060},{.859,.073},{.814,.078,Vent},{.80,.087},{.77,.093,Thruster},
    {.721,.102},{.689,.106,Vent},{.68,.114},{.57,.13},{.55,.14},
    {.489,.144,Vent},{.477,.153},{.44,.158,Coil},{.4,.163,Vent},{.385,.177},
    {.329,.184},{.316,.212,Vent},{.302,.223},{.279,.234,Coil},{.23,.237},
    {.216,.232,Vent},{.184,.238},{.158,.252,Core},{.12,.271,Core},
    {.071,.282,Core},{0,.285,Core}
};

struct Hull {
    int radius, w, h;
    float sn,cs,spin,pulse,search;
    std::array<Point, 12> lamps;
    RGB sky, ground;
    std::vector<Texel> data;

    // Sample a broad patch on either side of the craft. A warm sunset,
    // moonlit snow and deep blue water should not give identical reflections.
    static RGB ambient(const Frame& f, int side) {
        RGB rgb{};
        for(int i=-5;i<=5;++i) for(int j=1;j<=5;++j) {
            int x=std::clamp(int(f.origin.x+i*f.size*.16f),0,f.w-1);
            int y=std::clamp(int(f.origin.y+side*j*f.h*.085f),0,f.h-1);
            auto p=f.pixels[y*f.w+x];
            rgb=rgb+RGB{float(p.r),float(p.g),float(p.b)};
        }
        return rgb*(1.f/(55*255));
    }

    explicit Hull(const Frame& f, float beam) :
        radius(std::clamp(int(f.size*.84f),117,740)), w(2*radius+4), h(radius+4),
        search(beam), sky(ambient(f,-1)), ground(ambient(f,1)), data(w*h) {
        double t=f.t+f.seed*.031337;
        sn=.203f+.057f*std::sin(t*1.21)+.014f*std::sin(2.91*t);
        cs=std::sqrt(1-sn*sn);
        spin=std::fmod(t*.49,2*firelight::pi);
        pulse=.92f+.07f*std::sin(4.97*t)+.024f*std::sin(19.9*t);
        for (int i=0;i<12;++i) {
            float a=(i+.5f)*.52359878f-spin;
            lamps[i]={.785f*std::sin(a),.09f*cs-.785f*sn*std::cos(a)};
        }
        for(int i=0;i<w;++i) {
            float x=(i+.5f-.5f*w)/radius;
            if(std::abs(x)>=1) continue;
            for (int side : {-1,1}) {
                for(size_t k=1;k<std::size(hull);++k) {
                    auto a=hull[k-1], b=hull[k];
                    float edge=std::abs(x);
                    if(a.r<=edge && b.r<=edge) continue;
                    float dr=b.r-a.r, dh=b.h-a.h;
                    float inv=1/std::sqrt(dr*dr+dh*dh);
                    if(a.r<edge) {a.h+=dh*(edge-a.r)/dr; a.r=edge;}
                    if(b.r<edge) {b.h+=dh*(edge-b.r)/dr; b.r=edge;}
                    float za=side*std::sqrt(std::max(0.f,sq(a.r)-x*x));
                    float zb=side*std::sqrt(std::max(0.f,sq(b.r)-x*x));
                    float ya=(a.h*cs-za*sn)*radius+h*.5f;
                    float yb=(b.h*cs-zb*sn)*radius+h*.5f;
                    if((yb-ya)*side<=0) continue;
                    int begin=int(std::min(ya,yb)+.5f), end=int(std::max(ya,yb)+.5f);
                    for(int j=std::max(begin,0);j<std::min(end,h);++j) {
                        float u=(j+.5f-ya)/(yb-ya);
                        float z=za+u*(zb-za);
                        float depth=z*cs+(a.h+u*(b.h-a.h))*sn;
                        auto& tex=data[j*w+i];
                        if(depth<tex.z) continue;
                        float r=std::sqrt(x*x+z*z);
                        tex={shade(x/r,z/r,r,dh*inv,-dr*inv,b.mat,u),1,depth};
                    }
                }
            }
        }
    }

    RGB shade(float nx, float nz, float r, float radial, float vertical,
              Material mat, float u) const {
        float phi=std::atan2(nx,nz);
        float sector=(phi+spin)*.15915494f+2;
        float az=sector*24;
        float cell=fract(az);
        // Bevels, service panels and radial ribs travel with the spinning drum.
        float panel=std::floor(az*2)+std::floor(r*22)*53;
        float grain=fract(std::sin(panel*72.317f)*172.75f);
        float small=fract(std::sin((std::floor(az*7)+.37f*std::floor(182*r))*4.7165f)*271.f);
        float scratch=fract(std::sin(std::floor(r*441)*17.27f)*11.31f);
        float seams=.18f*smooth((.055f-std::abs(fract(az*2)-.5f))/.04f)
                   +.17f*smooth((.10f-std::min(u,1-u))/.08f);
        float nY=vertical*cs-radial*nz*sn, nZ=radial*nz*cs+vertical*sn;
        float face=sat(nZ), fresnel=sq(1-face);
        float ry=2*face*nY, rx=2*face*radial*nx;
        float horizon=1/(1+sq((ry+.09f)*18));
        float grazing=1/(1+sq((nx+.67f)*11));
        float highlight=1/(1+sq((rx+.7f)*8)+sq((ry+.51f)*8));
        float key=sat(-.64f*radial*nx-.59f*nY+.24f*nZ);
        RGB env=sky*(.22f+.44f*sat(-ry))+ground*(.11f+.27f*sat(ry));
        float edge=1/(1+sq((nx+.79f+.05f*vertical)*51));
        float polish=.38f+.63f*small+.35f*scratch;
        float clouds=1/(1+sq(12*(ry-.16f+.11f*std::sin(7*rx))));
        RGB col=env*(.56f+clouds)+silver*(.012f+.095f*key+.047f*fresnel+.21f*horizon
              +.31f*grazing*(.24f+key)+.78f*highlight+.55f*edge*key);
        col=col*((1-seams)*(.58f+.42f*grain)*(.56f+.49f*polish));
        col=col+amber*(.047f/(1+sq(4*(nx-.87f))));
        if(mat==Glass) {
            float reflection=.49f/(1+sq((nx+.52f)*10)+sq((ry+.68f)*8));
            col=(sky*.23f+ice*(.01f+.09f*fresnel)+silver*(reflection+.056f*key+.6f*edge))
                *(.5f+.5f*smooth(std::abs(fract(az*.5f)-.5f)*44));
        } else if(mat==Ports || mat==Rim) {
            bool rim=mat==Rim;
            float pane=fract(az*4);
            float light=smooth((cell-.13f)*25)*smooth((.82f-cell)*25)
                      *smooth((.4f-std::abs(u-.5f))*9);
            float part=fract(std::floor(az*4)*.382f);
            light*=smooth((pane-.08f)*14)*smooth((.94f-pane)*13)*(.6f+.54f*part);
            float flash=std::pow(sat(std::cos(6*phi+spin*13)),8);
            col=col*.26f+(rim ? ice:RGB{1,.73f,.42f})*(light*(rim?.37f+2.6f*flash:1.32f));
            if(rim && std::abs(fract(az/4)-.48f)<.029f) col=amber*(1.45f+.36f*pulse);
        } else if(mat==Vent) {
            float ribs=smooth((fract(az*6)-.72f)*7);
            col=col*(.25f+.4f*ribs)+ice*(.024f+.027f*ribs);
        } else if(mat==Thruster) {
            float a=std::abs(fract(az*.5f)-.5f);
            float p=smooth((.13f-a)*25);
            col=col*.5f+ice*(p*pulse*2.6f);
        } else if(mat==Coil) {
            float lines=.43f+.57f*smooth((fract(az*2)-.07f)*16);
            col=ice*(pulse*lines*(r<.4f?1.4f:r<.8f?.29f:.46f));
        } else if(mat==Core) {
            col=ice*((.29f+2*search)*(.72f+2*sq(sat(1-r/.185f)))*pulse);
        } else if(vertical>0) {
            col=col*(.6f+.24f*r)+ice*(.016f+.14f*sq(sat((.4f-r)*7)));
        }
        return col+sky*.075f;
    }

    Texel sample(float x, float y) const {
        float a=x*radius+.5f*(w-1), b=y*radius+.5f*(h-1);
        if(a<0 || b<0 || a>=w-1 || b>=h-1) return {};
        int i=int(a), j=int(b);
        float dx=a-i, dy=b-j;
        const auto* p=&data[j*w+i];
        auto blend=[](Texel a, Texel b, float k) {
            return Texel{a.color*(1-k)+b.color*k,a.alpha+(b.alpha-a.alpha)*k};
        };
        return blend(blend(p[0],p[1],dx),blend(p[w],p[w+1],dx),dy);
    }
};
} // namespace disc

inline void saucer(const Frame& f, float beam) {
    using namespace disc;
    float size=f.size*.5f, cs=std::cos(f.angle), sn=std::sin(f.angle);
    float reach=1.8f*size;
    float bx=beam>0 ? -sn*4.5f*size : 0;
    float by=beam>0 ? cs*4.5f*size : 0;
    int x0=std::max(0,int(f.origin.x+std::min(0.f,bx)-reach)), x1=std::min(f.w,int(f.origin.x+std::max(0.f,bx)+reach)+1);
    int y0=std::max(0,int(f.origin.y+std::min(0.f,by)-reach)), y1=std::min(f.h,int(f.origin.y+std::max(0.f,by)+reach)+1);
    if(x0>=x1 || y0>=y1) return;
    Hull body(f,beam);
    double t=f.t+f.seed*.031337;
    float scan=.149f*std::sin(1.3*t+.35*std::sin(2.55*t));
    float lamp=beam*body.pulse;
    float blur=.47f/f.size;
    for(int j=y0;j<y1;++j) for(int i=x0;i<x1;++i) {
        float dx=(i+.5f-f.origin.x)/size, dy=(j+.5f-f.origin.y)/size;
        float x=cs*dx+sn*dy, y=cs*dy-sn*dx;
        float yb=y-.243f;
        float d=x*x+yb*yb;
        if(d>=2.25f && (yb<=0 || yb>=4.25f || !beam)) continue;
        RGB glow{};
        if(beam>0 && yb>0 && yb<4.25f) {
            // Forward scatter through a widening, feathered column of mist.
            float spread=.111f+.24f*yb;
            float u=(x-scan*yb)/spread;
            if(std::abs(u)<1.9f) {
                float k=1/(1+sq(u*u)*1.75f);
                float rays=.92f+.05f*std::sin(27*u+3*t)+.03f*std::sin(53*u-1.3*t);
                float fog=.92f+.08f*std::sin(yb*6+u*1.3f+t);
                float trans=lamp*firelight::smooth((4.25f-yb)/2.8f)
                    *firelight::smooth((1.9f-std::abs(u))/.6f)/(1+1.7f*yb);
                glow=ice*(trans*k*rays*fog*1.48f);
            }
        }
        Texel sample;
        if(std::abs(y)<.62f && std::abs(x)<1.08f) {
            // Four subpixel taps keep the thin illuminated slots stable
            // while the ship banks or recedes.
            for(float a:{-blur,blur}) for(float b:{-blur,blur}) {
                auto tap=body.sample(x+a,y+b);
                sample.color=sample.color+tap.color*.25f;
                sample.alpha+=tap.alpha*.25f;
            }
            glow=glow*(1-sample.alpha);
            float arc=body.sn*std::sqrt(std::max(0.f,1-x*x));
            float rim=body.pulse/(1+sq(16*(y+arc))+sq(13*std::max(0.f,std::abs(x)-.97f)));
            float cabin=1/(1+sq(27*(y+.219f+.38f*arc))+sq(32*std::max(0.f,std::abs(x)-.35f)));
            glow=glow+ice*(rim*.11f)+amber*(cabin*.148f);
            for(auto point:body.lamps) {
                float dx=x-point.x, dy=y-point.y;
                if(std::abs(dx)>.19f || std::abs(dy)>.19f) continue;
                float dist=sq(dx)+sq(dy);
                float strength=sat((.089f-point.y)*29+.42f);
                float lens=.32f/(1+270*dist)+1.87f/(1+6050*dist)+.55f/(1+240*dx*dx+41800*dy*dy);
                glow=glow+ice*(lens*strength*sq(sat(1-dist*28))*body.pulse);
            }
        }
        if(d<2.25f) {
            float scatter=(.062f+.59f*lamp)/(1+9*d)+(.24f+1.8f*lamp)/(1+186*d);
            float flare=lamp*.46f/(1+3*x*x+4300*sq(yb-.031f));
            glow=glow+ice*((scatter+flare)*sq(1-d/2.25f));
        }
        if(glow.b<.001f && !sample.alpha) continue;
        auto& p=f.pixels[j*f.w+i];
        auto expose=[&](float base,float surface,float light) {
            float value=base/255*(1-sample.alpha)+std::min(sample.alpha,surface);
            float lit=value+(1-value)*light/(1+light);
            return uint8_t(std::clamp(base+f.opacity*(255*lit-base),0.f,255.f)+.5f);
        };
        p.r=expose(p.r,sample.color.r,glow.r);
        p.g=expose(p.g,sample.color.g,glow.g);
        p.b=expose(p.b,sample.color.b,glow.b);
    }
}
} // namespace sky
