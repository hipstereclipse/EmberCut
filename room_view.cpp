// Small CPU z-buffer for the placement view. Blender owns the final image.
// The same visibility buffer drives pointer hits, outlines and contact shading.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <vector>
#include <thread>
#include <system_error>

namespace {
struct V {
    float x, y, z;
    V operator+(V b) const {return {x+b.x,y+b.y,z+b.z};}
    V operator-(V b) const {return {x-b.x,y-b.y,z-b.z};}
    V operator*(float f) const {return {x*f,y*f,z*f};}
    float dot(V b) const {return x*b.x+y*b.y+z*b.z;}
    V cross(V b) const {return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    V unit() const {return *this * (1.f/std::sqrt(std::max(1.e-16f,dot(*this))));}
};
struct PackedNormal {int8_t x,y,z,pad;};
struct Triangle {V vertex[3], rgb; float id, glow, material; PackedNormal normals[3];};
static_assert(sizeof(Triangle)==18*sizeof(float));
struct Frame {
    V origin;
    float c,s;
    V inverse;
    float support;
    V normal(PackedNormal n) const {
        float x=n.x*inverse.x, y=n.y*inverse.y;
        return V{x*c-y*s,x*s+y*c,n.z*inverse.z}.unit();
    }
};
static_assert(sizeof(Frame)==9*sizeof(float));
#include "room_prints.hpp"
#include "room_surfaces_draft.hpp"

struct View {
    V eye, right, up, front;
    float scale, perspective, ambient, exposure;
    V sun;
    float power;
    V tint;
};
// A compact visibility buffer lets all materials, including small curved
// fittings, evaluate their highlights at the actual visible surface.
struct Pixel {
    float depth=1.e8f;
    int triangle=-1;
    int16_t id=-1;
    uint16_t surface=0;
    PackedNormal normal{};
};
PackedNormal encode(V n) {
    auto component=[](float v){return int8_t(std::clamp(v*127.f,-127.f,127.f));};
    return {component(n.x),component(n.y),component(n.z),0};
}
// Scan only covered spans. Clipping in float before conversion also keeps
// very large offscreen triangles out of the integer arithmetic.
template<class Emit> void spans(V a,V b,V c,int w,int h,Emit emit,int top=0) {
    if(a.y>b.y) std::swap(a,b);
    if(a.y>c.y) std::swap(a,c);
    if(b.y>c.y) std::swap(b,c);
    if(c.y-a.y<1.e-6f) return;
    auto bound=[](float f,int end){return int(std::clamp(f+.5f,0.f,float(end)));};
    int y0=bound(a.y,h), ym=bound(b.y,h), y1=bound(c.y,h);
    float slope=(c.x-a.x)/(c.y-a.y);
    for(int half=0;half<2;half++){
        int first=std::max(top,half?ym:y0),last=half?y1:ym;
        if(first>=last) continue;
        V p=half?b:a, q=half?c:b;
        float step=(q.x-p.x)/std::max(1.e-12f,q.y-p.y);
        for(int y=first;y<last;y++){
            float x=a.x+(y+.5f-a.y)*slope, u=p.x+(y+.5f-p.y)*step;
            if(x>u) std::swap(x,u);
            int left=bound(x,w),right=bound(u,w);
            if(left<right) emit(y,left,right);
        }
    }
}

// Orthographic projection straight down anchors feet on the floor and rugs.
struct Shadows {
    static constexpr int n=320;
    float left=0,bottom=0,scale=0;
    std::vector<uint8_t> contact;
    Shadows(const View& view,int count,const Triangle* triangles) {
        if(count<=0 || triangles[0].id!=-2 || (!view.perspective && view.front.z<-.99999f)) return;
        float right=-1.e5f,top=-1.e5f;
        left=bottom=1.e5f;
        for(int t=0;t<count && triangles[t].id==-2;t++){
            const auto &tri=triangles[t];
            if(tri.vertex[0].z || tri.vertex[1].z || tri.vertex[2].z) break;
            for(V v:tri.vertex){
                left=std::min(left,v.x); right=std::max(right,v.x);
                bottom=std::min(bottom,v.y); top=std::max(top,v.y);
            }
        }
        float extent=std::max(right-left,top-bottom);
        if(extent<=0) return;
        scale=(n-16)/extent;
        left-=8/scale; bottom-=8/scale;
        contact.resize(n*n);
        auto project=[&](V p){return V{(p.x-left)*scale,(p.y-bottom)*scale,0};};
        for(int t=0;t<count;t++){
            const auto &tri=triangles[t];
            auto v=tri.vertex;
            float low=std::min({v[0].z,v[1].z,v[2].z});
            float high=std::max({v[0].z,v[1].z,v[2].z});
            if(high<.055f || (tri.id==-2 && high==low && low>1.7f)) continue;
            if(low<.55f){
                uint8_t weight=uint8_t(std::clamp(255.f-400.f*low,0.f,255.f));
                spans(project(v[0]),project(v[1]),project(v[2]),n,n,[&](int y,int a,int b){
                    for(int x=a;x<b;x++) contact[y*n+x]=std::max(contact[y*n+x],weight);
                });
            }
        }
        std::vector<uint8_t> tmp(n*n);
        // Separable rolling sums. Two passes approximate a soft penumbra.
        auto blur=[&](std::vector<uint8_t>& map,int radius){
            for(int pass=0;pass<2;pass++){
                int dx=pass?n:1,dy=pass?1:n;
                for(int y=0;y<n;y++){
                    int sum=0;
                    for(int x=-radius;x<n;x++){
                        int i=y*dy+x*dx;
                        if(x+radius<n) sum+=map[i+radius*dx];
                        if(x>radius) sum-=map[i-(radius+1)*dx];
                        if(x>=0) tmp[i]=uint8_t(sum/(2*radius+1));
                    }
                }
                map.swap(tmp);
            }
        };
        blur(contact,6);
        blur(contact,3);
    }

    float factor(float x,float y) const {
        if(scale==0) return 1;
        float a=std::clamp((x-left)*scale-.5f,0.f,float(n-2));
        float b=std::clamp((y-bottom)*scale-.5f,0.f,float(n-2));
        int i=int(b)*n+int(a);
        float u=a-int(a),v=b-int(b);
        auto filter=[&](const std::vector<uint8_t>& map){
            return (1-v)*((1-u)*map[i]+u*map[i+1])+v*((1-u)*map[i+n]+u*map[i+n+1]);
        };
        return 1-.44f/255*filter(contact);
    }
};

// Project into a sun-aligned plane. Unlike a single floor shadow this can
// receive a book's shadow on a desk and a frame's shadow on plaster.
struct SunMap {
    static constexpr int n=1024;
    V across, up, axis;
    float scale=0, left=0, bottom=0;
    std::vector<float> depth;

    SunMap(const View& view,int count,const Triangle* triangles) {
        if(count<=0 || triangles[0].id!=-2 || view.power<=0 || (!view.perspective && view.front.z<-.99999f)) return;
        axis=view.sun;
        across=V{-axis.y,axis.x,0}.unit();
        up=axis.cross(across);
        left=bottom=1.e6f;
        float right=-1.e6f,top=-1.e6f;
        for(int t=0;t<count && triangles[t].id==-2;t++) {
            for(V p:triangles[t].vertex) {
                left=std::min(left,p.dot(across)); right=std::max(right,p.dot(across));
                bottom=std::min(bottom,p.dot(up)); top=std::max(top,p.dot(up));
            }
        }
        scale=(n-8)/std::max(.1f,std::max(right-left,top-bottom));
        left-=4/scale; bottom-=4/scale;
        depth.resize(n*n,-1.e6f);
        auto project=[&](V p){return V{(p.dot(across)-left)*scale,
                                        (p.dot(up)-bottom)*scale,p.dot(axis)};};
        for(int t=0;t<count;t++) {
            auto &tri=triangles[t];
            if(tri.glow>0 || tri.material==24) continue;
            V a=project(tri.vertex[0]), b=project(tri.vertex[1]), c=project(tri.vertex[2]);
            V normal=(b-a).cross(c-a);
            if(std::abs(normal.z)<1.e-5f) continue;
            float dx=-normal.x/normal.z,dy=-normal.y/normal.z;
            spans(a,b,c,n,n,[&](int y,int x0,int x1) {
                float z=a.z+(.5f-a.x)*dx+(y+.5f-a.y)*dy;
                for(int x=x0;x<x1;x++) {
                    float& p=depth[y*n+x];
                    p=std::max(p,z+x*dx);
                }
            });
        }
    }

    float visible(V p,V normal,float cosine,bool motion) const {
        if(!scale) return 1;
        float x=(p.dot(across)-left)*scale-.5f, y=(p.dot(up)-bottom)*scale-.5f;
        if(x<1 || x>=n-2 || y<1 || y>=n-2) return 1;
        float z=p.dot(axis)+.33f/scale+.0006f;
        // Compare against the depth of the receiving plane at each tap.
        float d=-1/(scale*std::max(.09f,cosine));
        float dx=d*normal.dot(across),dy=d*normal.dot(up);
        int ix=int(x),iy=int(y);
        float u=x-ix,v=y-iy;
        float total=0;
        for(int j=0;j<2;j++) {
            const float* row=&depth[(iy+j)*n+ix];
            float test=z+dy*(j-v)-u*dx;
            total+=(j?v:1-v)*((1-u)*(row[0]<=test)+u*(row[1]<=test+dx));
        }
        if(motion) return total;
        // A wider penumbra for blockers farther from the receiving surface.
        float delta=std::min(1000.f,depth[(iy+int(v+.5f))*n+ix+int(u+.5f)]-z);
        int r=std::clamp(int(std::max(0.f,delta)*scale*.012f)+1,1,5);
        if(ix<r || iy<r || ix+r>=n || iy+r>=n) return total;
        float wide=0;
        for(int j=-r;j<=r;j+=r) {
            const float* row=&depth[(iy+j)*n+ix];
            float test=z+dy*(j-v)-u*dx+.001f;
            wide+=float(row[-r]<=test-r*dx)+float(row[r]<=test+r*dx);
            if(j) wide+=float(row[0]<=test);
        }
        return .32f*total+.085f*wide;
    }
};

struct Light {V pos; float soft; V tint; float energy,c,s,width,height;};
static_assert(sizeof(Light)==12*sizeof(float));

// Measure the foot of a supported object in its rotated local frame. This
// shadow stays attached even when the supporting board is viewed edge-on.
struct Foot {
    V center;
    float c,s,rx,ry;
    float shade(V point) const {
        V q=point-center;
        if(std::abs(q.z)>.012f) return 1;
        float x=std::max(0.f,std::abs(q.x*c+q.y*s)-rx*.69f);
        float y=std::max(0.f,std::abs(q.y*c-q.x*s)-ry*.69f);
        float r=.014f+.28f*std::min(rx,ry);
        float weight=1/(1+(x*x+y*y)/(r*r));
        return 1-.48f*weight*weight;
    }
};
using Contacts=std::vector<std::vector<Foot>>;
Contacts footprints(int count,const Triangle* triangles,int frameCount,const Frame* frames) {
    Contacts result(frameCount);
    for(int t=0;t<count;) {
        int id=int(triangles[t].id), start=t++;
        while(t<count && triangles[t].id==id) t++;
        if(id<0 || id>=frameCount) continue;
        const Frame& f=frames[id];
        int support=int(f.support);
        if(support<0 || support>=frameCount) continue;
        float left=1.e5f,right=-1.e5f,low=left,high=right;
        for(int j=start;j<t;j++) for(V v:triangles[j].vertex) {
            V q=v-f.origin;
            if(std::abs(q.z)>.009f) continue;
            float x=q.x*f.c+q.y*f.s, y=q.y*f.c-q.x*f.s;
            left=std::min(left,x); right=std::max(right,x);
            low=std::min(low,y); high=std::max(high,y);
        }
        if(left>=right || low>=high) continue;
        float x=(left+right)*.5f, y=(low+high)*.5f;
        V p=f.origin+V{x*f.c-y*f.s,x*f.s+y*f.c,0};
        result[support].push_back({p,f.c,f.s,(right-left)*.5f,(high-low)*.5f});
    }
    return result;
}

float finish(float x,float y,int surface,float pixel) {
    if(surface==1) return 1; // rug
    auto fract=[](float v){return v-std::floor(v);};
    auto hash=[](unsigned x){x^=x>>16; x*=0x7feb352du; x^=x>>15; return (x&255)/255.f-.5f;};
    if(surface==3) { // stone
        return 1+.032f*hash(unsigned(int(x*200))+unsigned(int(y*200))*65537u);
    }
    float v=y/.18f,row=std::floor(v),u=x/1.86f+row*.37f;
    float t=fract(v),s=fract(u);
    float edge=std::min(std::min(s,1-s)*1.86f,std::min(t,1-t)*.18f);
    float seam=std::max(0.f,1-edge/(.002f+pixel));
    unsigned seed=unsigned(int(row))*65537u+unsigned(int(std::floor(u)));
    float grain=hash(unsigned(int(t*41+s*1.3f))+seed*211u);
    return 1+.14f*hash(seed)+.045f*grain-.16f*seam;
}

float square(float x) {return x*x;}
float saturate(float x) {return std::clamp(x,0.f,1.f);}

// Approximate the large light sources visible to glossy materials. Use the
// actual opening dimensions and orientation so the highlight tracks the eye.
float windowReflection(const Light& window,V d,V r,float blur) {
    float a=window.s*r.x-window.c*r.y;
    float distance=window.s*d.x-window.c*d.y;
    if(a*distance<=0 || std::abs(a)<.008f) return 0;
    float t=std::abs(distance/a);
    V q=d-r*t;
    float u=std::abs(q.x*window.c+q.y*window.s);
    float v=std::abs(q.z);
    float radius=.004f+blur*t;
    float x=saturate(.5f+(.5f*window.width-u)/(2*radius));
    float y=saturate(.5f+(.5f*window.height-v)/(2*radius));
    float area=window.width*window.height;
    return x*y*std::min(1.f,area/(area+radius*radius))*
           std::min(2.f,window.energy/(.215f*area));
}

V lighting(const View& s,const Triangle& tri,V p,V n,V eye,const SunMap& sunMap,
           const Light* lights,int lightCount,float ao,bool motion) {
    int mat=int(tri.material);
    bool metal=mat==11 || mat==14 || mat==63 || mat==76;
    bool wood=(mat>=4 && mat<=6) || (mat>=70 && mat<=72) || (mat>=77 && mat<=79);
    bool board=mat>=40 && mat<=44, fabric=mat==7 || mat==8 || mat==10 || mat==47 || (mat>=58 && mat<=60);
    const bool corneal=mat==54 || mat==55 || mat==57;
    float gloss=corneal?.78f:mat==56?.24f:metal?.98f:mat==12?.66f:mat==13?.32f:mat==9?.36f:mat==33?.32f:
                mat==15?.19f:mat==16?.14f:wood?.23f:board?.24f:mat==19?.17f:0;
    if(mat==47 && int((tri.material-47)*4)==2) gloss=.18f; // silk rug
    if(mat==59) gloss=.33f; // satin
    if(mat==61) gloss=.49f; // enamel over wood
    if(mat==62 || mat==64) gloss=.26f;
    // Rubbed bronze, fired glazes and honed stone reflect broad, soft
    // highlights. Soot-darkened firebrick absorbs most of the fire's glare.
    if(mat==76) gloss=.52f;
    if(mat==75) gloss=.29f;
    if(mat==73) gloss=.49f;
    if(mat==68 || mat==67 || mat==74) gloss=.085f;
    if(wood && mat>=70) gloss=.14f;
    float facing=saturate(n.dot(eye));
    V refl=n*(2*facing)-eye;
    float sheen=square(1-facing);
    float up=saturate(n.z), down=saturate(-n.z);
    // Warm ceiling fill and a smaller contribution bounced up from the floor.
    float indirect=square(s.ambient)*(.39f+.37f*up-.16f*down);
    float bounce=s.power*s.ambient*(.083f+.085f*up);
    V light=V{1.11f,.86f,.76f}*indirect+s.tint*bounce;
    if(mat==48) light=light*(.79f+.16f*saturate(p.z*.5f));
    float cosine=saturate(n.dot(s.sun));
    if(cosine>0 && s.power>0) {
        float open=sunMap.visible(p,n,cosine,motion);
        light=light+s.tint*(cosine*s.power*(.018f+open*2.3f));
    }
    float sky=saturate(.52f+2.8f*refl.z);
    float window=0;
    V spec{};
    for(int i=0;i<lightCount;i++) {
        const Light& src=lights[i];
        V d=src.pos-p;
        float dist2=d.dot(d)+src.soft;
        if(dist2>src.energy*400) continue;
        float inv=1/std::sqrt(dist2);
        float incidence=saturate(n.dot(d)*inv);
        float power=src.energy*inv*inv;
        if(src.width>0) {
            // Soft wrap across the projected solid angle of the window.
            float projected=std::abs(src.s*d.x-src.c*d.y)*inv;
            float span=.28f+1.66f*projected;
            light=light+src.tint*(power*(.2f+2.25f*incidence)*span);
            if(wood || mat==16 || mat==32) {
                float wrap=saturate(incidence+.15f);
                spec=spec+src.tint*(power*wrap*(mat==16?.087f:.026f));
            }
            if(mat==33 || mat==32 || mat==34 || mat==35) {
                spec=spec+src.tint*(power*.018f);
            }
            if(gloss>0) window+=windowReflection(src,d,refl,corneal?.014f:metal?.042f:mat==12?.09f:.21f);
        } else {
            bool fire=src.width==-2;
            float level=power/(1+.095f*power);
            float cone=fire?1.f:.24f+1.78f*std::abs(d.z)*inv;
            // Diffuse falloff uses the emitter's physical radius. The
            // reflected lobe widens as a lamp gets closer to the surface.
            light=light+src.tint*((fire?7.f:4.2f)*level*cone*(.095f+.905f*incidence));
            if(gloss>0 || mat==48 || fire) {
                float l=std::max(0.f,refl.dot(d));
                float r2=std::max(0.f,d.dot(d)-l*l);
                float spot=src.height*src.height+(corneal?.0015f:metal?.011f:mat==12?.022f:.047f)*dist2;
                float shine=spot/(spot+r2);
                float rim=(mat==48?.026f:gloss)*shine*shine*power*(metal?1.45f:4.5f);
                float glow=(fire?(mat==69?.021f:.104f):.022f)*level*incidence;
                spec=spec+src.tint*(rim+glow);
                if(fire && (wood || board || mat==9))
                    spec=spec+V{1,.36f,.1f}*(.18f*level*incidence);
                if(!fire && (wood || board || mat==9 || mat==48)) {
                    float hot=level*incidence*(.19f+.33f*shine);
                    spec=spec+V{1,.45f,.138f}*hot;
                }
            }
        }
    }
    if(mat==63) {
        // Clear reflections over silvering, with a soft horizon at the equator.
        float view=saturate(refl.dot((eye+V{-.38f,0,.41f}).unit()));
        float glint=std::pow(view,145.f);
        spec=spec+V{1,.96f,.88f}*((1.47f*glint+.17f*sheen+.17f*window)*s.ambient);
    }
    if(mat==59) spec=spec+V{1,.89f,.72f}*((.19f*sheen+.05f*up)*s.ambient);
    if(mat==16) spec=spec+V{.85f,.95f,1}*(.014f*s.ambient);
    if(mat>=32 && mat<=35) light=light*1.26f;
    if(mat==50) light=light+V{.78f,.65f,.59f}*s.ambient;
    if(mat==20 && tri.glow>0)
        light=light+V{5.88f,5.66f,5.48f}*(tri.glow*(.78f+.22f*facing));
    V albedo=tri.rgb;
    if(mat==21 && tri.glow>0) {
        float curl=room_surface::noise(p.x*48+p.y*13,p.z*16);
        float ribbon=room_surface::noise(p.x*118+3*curl,p.z*23+p.y*47);
        float heat=saturate((albedo.y-30)*.005f+.62f*curl+.33f*ribbon);
        V flame{238+210*heat,76+256*heat,17+213*heat*heat};
        return flame*(std::sqrt(tri.glow)*s.exposure*(.79f+.21f*facing));
    }
    if(metal) {
        float horizon=saturate(1-std::abs(refl.z-.14f)*4);
        light=light*(.12f+.67f*sky+.36f*sheen+.31f*horizon)+V{1,1,1}*(window*1.86f);
    } else if(wood || board) {
        albedo=albedo*(wood?.91f:.87f);
    } else if(mat==8) albedo=albedo*.86f;
    else if(mat==47) albedo=albedo*.88f;
    else if(mat==7 || mat==10) albedo=albedo*.93f;
    else if(mat==19) albedo=albedo*.90f;
    else if(mat==18) albedo=albedo*.75f;
    // Blend a warm specular floor bounce with reflected sky and lamp lobes.
    float fresnel=metal?.19f:.30f+sheen*.93f;
    float lobe=saturate(refl.dot(V{-.718f,-.496f,.488f}));
    lobe=square(square(square(lobe)));
    float fill=gloss*(.016f*sky+.39f*lobe*lobe)*s.ambient;
    spec=spec+V{.89f,.943f,1.f}*(fresnel*(window*gloss*1.48f+fill));
    if(corneal) {
        // Reflection follows the view and the local sky, windows and lamps.
        V right=V{0,0,1}.cross(eye).unit();
        V skylight=(eye+V{0,0,.46f}-right*.31f).unit();
        float glint=saturate(refl.dot(skylight));
        float highlight=(mat==54 ? 0.f : tri.glow)+.42f*std::pow(glint,121.f);
        spec=spec+V{.87f,.952f,1.f}*((.79f*highlight+.039f*std::pow(glint,14.f)
                                   +.008f*sky+.023f*sheen)*s.ambient);
    }
    if((wood || board) && up>.9f)
        spec=spec+V{1,.73f,.46f}*(sheen*s.ambient*.09f);
    if(fabric) spec=spec+V{1,.94f,.87f}*(sheen*(mat==8?.081f:.029f)*s.ambient);
    if(mat==9) spec=spec+V{1,.83f,.69f}*(.012f*sheen+.012f*lobe)*s.ambient;
    if(mat==19) spec=spec+V{1,.69f,.45f}*((.023f+.095f*sheen)*s.ambient);
    auto diffuse=[](float pigment,float energy,float shine) {
        return std::sqrt(std::max(0.f,square(pigment)*energy+65025*shine));
    };
    V color={diffuse(albedo.x,light.x,spec.x),diffuse(albedo.y,light.y,spec.y),
             diffuse(albedo.z,light.z,spec.z)};
    // Subtle chroma compression keeps intensely lit cloth and painted
    // surfaces from retaining a flat swatch colour in the highlights.
    float luma=color.dot({.25f,.63f,.12f});
    float desaturate=.06f+.28f*saturate((luma-123)/120);
    color=color+(V{luma,luma,luma}-color)*desaturate;
    return color*(ao*s.exposure);
}

// Use room-local coordinates, keeping the physical grain size and axis
// stable as the user moves the hearth. Match the albedo in room_shading.
float mantelTexture(float x,float y,float z,int material,float pixel,const PrintSet* prints) {
    using room_surface::noise;
    const bool walnut=material>=77;
    const bool wood=walnut || (material>=70 && material<=72);
    const bool marble=material==75;
    const int slot=walnut?3:wood?2:marble?1:0;
    const PrintImage* map=prints?prints->mantel[slot]:nullptr;
    float scan=0;
    if(map && material!=73 && material!=76) {
        const bool across=material==70 || material==77;
        float u=wood ? (across?z:x)+y : x+.77f*y;
        float v=wood ? (across?x:z) : z-.63f*y;
        float scale=wood?1.8f:marble?1.4f:.96f;
        auto mirror=[&](float t) {return std::abs(std::remainder(t/scale,2.f));};
        auto color=map->filtered(mirror(u+.53f),mirror(v+.32f),square(pixel*map->w/scale));
        float average=walnut?112.f:wood?128.f:marble?206.f:106.f;
        scan=std::clamp(color.dot({.25f,.56f,.19f})/average-1.f,-.66f,.66f);
    }
    if(wood) {
        float fibre=material==70 || material==77?z+y:x+y;
        float pore=noise(26*(x+z),fibre*455);
        return .99f+(walnut?1.43f:1.08f)*scan+.132f*pore/(1+pixel*281);
    }
    float u=x+.59f*y, v=z+.27f*y;
    float cloud=noise(u*5,v*6)+.34f*noise(u*19,v*16);
    float grain=noise(u*193+v*39,v*196-u*29)/(1+pixel*128);
    float dust=noise(u*473,v*457)/(1+pixel*337);
    if(material==69 || material==66) {
        float rough=noise(27*u+4*cloud,42*v+cloud)/(1+pixel*27);
        float fleck=std::max(0.f,-.19f-grain);
        return .99f+.146f*cloud+(material==66?.18f:.1f)*rough+.164f*grain+.185f*dust
               -.22f*fleck+(material==66?.67f:.39f)*scan;
    }
    if(material==67) return .997f+.08f*cloud+.12f*grain+.15f*dust+.21f*scan;
    if(material==73) return 1+.123f*cloud+.14f*grain+.096f*dust;
    if(material==76) return .98f+.085f*cloud+.09f*grain+.135f*dust;
    if(marble) return 1+.025f*grain+.91f*scan;
    float bed=z+.024f*cloud+.002f*grain;
    float layers=noise(u*3,bed*70)+.54f*noise(u*19,bed*174)/(1+pixel*86);
    float pits=std::max(0.f,-.24f-noise(u*110,v*156));
    return 1+.26f*scan+(material==68?.21f:.27f)*layers+.114f*cloud+.14f*dust
           -(material==68?1.15f:.39f)*pits/(1+pixel*131);
}

float texture(V pos,const Frame& frame,int material,float pixel,const PrintSet* prints) {
    V q=pos-frame.origin;
    float x=q.x*frame.c+q.y*frame.s, y=q.y*frame.c-q.x*frame.s, z=q.z;
    // The ring field follows each board. Band-limit the latewood and pores
    // separately so they don't resolve into stripes across distant shelves.
    if(material<=6){
        float u=material==4?x:material==5?y:z;
        float v=material==4?y:x;
        float w=material==6?y:z;
        float ring=std::sqrt(square(v+.15f)+square(w-.28f));
        float grain=ring*390+1.8f*std::sin(6*u+23*v)+1.1f*std::sin(51*ring+9*u);
        float strength=1/(1+square(160*pixel));
        return .971f+strength*(.051f*std::sin(grain)+.033f*std::sin(grain*2.2f))+
               .053f*std::sin(grain*.22f+u)/(1+square(65*pixel));
    }
    using room_surface::noise;
    if(material>=66 && material<=79)
        return mantelTexture(x*frame.inverse.x,y*frame.inverse.y,z*frame.inverse.z,material,pixel,prints);
    if(material>=58 && material<=65) {
        x*=frame.inverse.x;
        y*=frame.inverse.y;
        z*=frame.inverse.z;
        float u=x+.61f*y,v=z+.38f*y;
        float grain=noise(u*424,v*424)/(1+pixel*340);
        float nap=noise(u*42,v*37)/(1+pixel*45);
        if(material==58) {
            float leg=std::abs(std::sin((u+.0009f*nap)*523.599f));
            float course=std::cos((z+.0009f*nap)*1365.91f-4.1f*leg);
            float stitch=std::sin(3.14159f*leg)*(.67f+.33f*course);
            return 1+.13f*grain+.1f*nap+.45f*(stitch-.33f)/(1+square(357*pixel));
        }
        if(material==62) {
            float a=noise((x+.37f*y)*81+z*7,(y-.51f*x)*77-z*9);
            float cork=std::max(0.f,noise(u*150,z*150)-.29f);
            return .99f+.17f*nap+.34f*a/(1+pixel*75)-.77f*cork/(1+pixel*150)+.21f*grain;
        }
        if(material==61) return .985f+.12f*noise(u*197,z*16)/(1+pixel*170)+.046f*nap;
        if(material==60) return .99f+.31f*grain+.15f*nap;
        if(material==59) return 1+.15f*noise(u*38,v*730)/(1+pixel*435)+.08f*nap;
        return 1+.062f*nap+(material==65?.26f:.077f)*grain;
    }
    float freq=material==10 ? 470.f:1000.f;
    unsigned seed=uint32_t(int(x*freq))*73856093u ^ uint32_t(int(y*freq))*19349663u ^
                  uint32_t(int(z*freq))*83492791u;
    seed^=seed>>16; seed*=0x7feb352du; seed^=seed>>15;
    float amplitude=material==10?.087f:material==7 || material==17?.052f:.028f;
    float result=1+amplitude*((seed&255)/127.5f-1)/(1+pixel*140);
    if(material==7 || material==8 || material==10) {
        float u=x+.42f*y,v=z+.74f*y;
        float tufts=noise(u*129,v*138)/(1+pixel*140);
        float slub=noise(u*16,v*97)/(1+pixel*85);
        result+=.082f*slub+(material==10?.38f:.135f)*tufts;
        if(material==7 && pixel<.004f)
            result+=.091f*std::cos(u*2631)*std::sin(v*2318)/(1+square(643*pixel));
    }
    if(material==15) {
        result+=.25f*noise(25*x+12*y,22*z-y*9)+.13f*noise(87*x-y*37,93*z+43*y)/(1+pixel*94);
    }
    if(material==13) {
        float a=x+y*.39f-z*.64f;
        float stone=noise(7*x+5*y,7*z)+.35f*noise(31*x-9*y,23*z)+.07f*noise(95*x,94*z+33*y);
        float f=a*8+.68f*std::sin(9*z+5*y+2*x)+1.22f*stone;
        float vein=std::sin(f+.12f*std::sin(5*f+13*z));
        result*=1-.18f/(1+171*vein*vein)+.033f*std::sin(1.4f*f)+.093f*stone;
    }
    if(material==18) result+=.064f*std::sin(31*z+std::sin(3*x))+.054f*std::sin(112*z+5*x);
    return result;
}

int channel(float value) {
    // Keep light shades, gilding and sunlit linen from clipping to flat white.
    if(value<55) value=5+.76f*value;
    else if(value>175) value=255-5900/(value-101);
    else value=1.07f*value-12;
    return int(std::clamp(value+.5f,0.f,255.f));
}

// Use small jobs so an empty band of ceiling doesn't leave one worker with
// an entire library to draw. The caller handles one share of the work.
template<class F> void parallel(int jobs,int workers,F run) {
    static const int capacity=std::clamp(int(std::thread::hardware_concurrency()),1,10);
    workers=std::min({jobs,workers,capacity});
    if(workers<=1) {
        for(int i=0;i<jobs;++i) run(i);
        return;
    }
    std::atomic<int> index{0};
    auto process=[&]{
        for(int i=index++; i<jobs; i=index++) run(i);
    };
    std::vector<std::thread> threads;
    threads.reserve(workers-1);
    for(int i=1;i<workers;i++) {
        try {threads.emplace_back(process);}
        catch(const std::system_error&) {break;}
    }
    process();
    for(auto& task:threads) task.join();
}

// Adjacent triangles usually describe a single fitting, book or cushion.
// Bounds let the next camera view reject a batch with three projected extents.
struct Batch {
    V center, radius;
    int first,last,item;
    float extent(V d) const {
        return radius.x*std::abs(d.x)+radius.y*std::abs(d.y)+radius.z*std::abs(d.z);
    }
};
struct Prepared {
    std::atomic<unsigned> generation{0};
    Shadows floor;
    SunMap sun;
    Contacts contacts;
    room_surface::RugCuts cuts;
    std::vector<Batch> batches;
    bool glass=false, mirror=false;
    Prepared(const View& s,int count,const Triangle* triangles,int frameCount,const Frame* frames,const int* ends):
        floor(s,count,triangles),sun(s,count,triangles),
        contacts(footprints(count,triangles,frameCount,frames)) {
        cuts.resize(frameCount);
        batches.reserve(count/32+1);
        for(int first=0,item=0; first<count; ) {
            while(first>=ends[item]) ++item;
            int last=first;
            V lo=triangles[first].vertex[0], hi=lo;
            while(last<ends[item] && last-first<32) {
                const auto& tri=triangles[last];
                if(int(tri.material)==47 && (int((tri.material-47)*128)&2) &&
                   tri.id>=0 && tri.id<frameCount)
                    room_surface::addCut(tri,frames[int(tri.id)],cuts[int(tri.id)]);
                if(triangles[last].material==24) glass=true;
                if(triangles[last].material==14) mirror=true;
                for(auto v:triangles[last++].vertex) {
                    lo={std::min(lo.x,v.x),std::min(lo.y,v.y),std::min(lo.z,v.z)};
                    hi={std::max(hi.x,v.x),std::max(hi.y,v.y),std::max(hi.z,v.z)};
                }
            }
            batches.push_back({(lo+hi)*.5f,(hi-lo)*.5f,first,last,item});
            first=last;
        }
    }
};

void raster(const View& s,int w,int h,const Prepared& geometry,const Triangle* triangles,
            int frameCount,const Frame* frames,Pixel* pix,int workers,const uint8_t* shown,Pixel* glass,
            const Pixel* mask=nullptr,int mirror=-1) {
    // Disjoint bands own their pixels, preserving draw order even at coplanar
    // joins. Broad triangles are clipped at the band edges, never copied.
    int rows=std::max(1,(h+workers*2-1)/(workers*2));
    int bands=(h+rows-1)/rows;
    std::vector<std::vector<const Batch*>> visible(bands);
    for(auto& batch:geometry.batches) {
        if(shown && !shown[batch.item]) continue;
        if(mask && triangles[batch.first].id==mirror) continue;
        V v=batch.center-s.eye;
        float z=s.front.dot(v), dz=batch.extent(s.front);
        if(z+dz<.024f) continue;
        float nearScale=s.perspective?s.scale/std::max(.025f,z-dz):s.scale;
        float farScale=s.perspective?s.scale/std::max(.025f,z+dz):s.scale;
        if((std::abs(s.right.dot(v))-batch.extent(s.right))*farScale>w*.5f+1) continue;
        float y=-s.up.dot(v),dy=batch.extent(s.up);
        float y0=h*.5f+(y-dy)*(y<dy?nearScale:farScale)-1;
        float y1=h*.5f+(y+dy)*(y<-dy?farScale:nearScale)+1;
        if(y1<=0 || y0>=h) continue;
        int first=int(std::max(y0,0.f))/rows, last=int(std::min(y1,h-1.f))/rows;
        for(int i=first;i<=last;i++) visible[i].push_back(&batch);
    }
    parallel(bands,workers,[&](int band){
        int top=band*rows, bottom=std::min(h,top+rows);
        if(mask) {
            bool any=false;
            for(int i=top*w;i<bottom*w && !any;i++)
                any=mask[i].id==mirror && mask[i].surface==14;
            if(!any) return;
        }
        float xbound=.5f*w/s.scale, y0=(h*.5f-top)/s.scale,y1=(h*.5f-bottom)/s.scale;
        for(auto batch:visible[band]) for(int t=batch->first;t<batch->last;t++) {
            auto &tri=triangles[t];
            bool clear=tri.material==24;
            if(clear && !glass) continue;
            V local[3], clipped[4];
            int outside=15;
            for(int i=0;i<3;i++) {
                V v=tri.vertex[i]-s.eye;
                V p={s.right.dot(v),s.up.dot(v),s.front.dot(v)};
                local[i]=p;
                float f=s.perspective?p.z:1.f;
                outside&=(p.x < -xbound*f) | ((p.x > xbound*f)<<1) |
                         ((p.y < y1*f)<<2) | ((p.y > y0*f)<<3);
            }
            if(outside) continue;
            int n=0;
            constexpr float nearPlane=.025f;
            bool inside=std::min({local[0].z,local[1].z,local[2].z})>=nearPlane;
            if(inside) {
                std::copy_n(local,3,clipped);
                n=3;
            } else {
                for(int i=0;i<3;i++) {
                    V a=local[i], b=local[(i+1)%3];
                    if(a.z>=nearPlane) clipped[n++]=a;
                    if((a.z<nearPlane)!=(b.z<nearPlane))
                        clipped[n++]=a+(b-a)*((nearPlane-a.z)/(b.z-a.z));
                }
                if(n<3) continue;
            }
            for(int i=0;i<n;i++){
                V& p=clipped[i];
                if(s.perspective) p.z=1/p.z;
                float f=s.scale*(s.perspective?p.z:1.f);
                p.x=w*.5f+f*p.x;
                p.y=h*.5f-f*p.y;
            }
            int id=int(tri.id);
            auto first=tri.normals[0];
            bool smooth=(first.x || first.y || first.z) && id>=0 && id<frameCount && inside;
            for(int i=1;i<n-1;i++) {
                V a=clipped[0], b=clipped[i], c=clipped[i+1];
                // Defer normal transforms until a triangle covers a pixel centre.
                bool setup=false;
                float dzdx=0,dzdy=0;
                V normal{},dndx{},dndy{};
                uint16_t surface=uint16_t(tri.material);
                PackedNormal packed{};
                spans(a,b,c,w,bottom,[&](int y,int left,int right){
                    if(!setup) {
                        float det=(b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y);
                        if(std::abs(det)<.00001f) return;
                        float inv=1/det;
                        dzdx=((c.y-a.y)*(b.z-a.z)-(b.y-a.y)*(c.z-a.z))*inv;
                        dzdy=((b.x-a.x)*(c.z-a.z)-(c.x-a.x)*(b.z-a.z))*inv;
                        if(smooth) {
                            V nb=frames[id].normal(tri.normals[1]), nc=frames[id].normal(tri.normals[2]);
                            normal=frames[id].normal(first);
                            if(s.perspective) {
                                normal=normal*a.z; nb=nb*b.z; nc=nc*c.z;
                            }
                            V db=nb-normal, dc=nc-normal;
                            dndx=(db*(c.y-a.y)-dc*(b.y-a.y))*inv;
                            dndy=(dc*(b.x-a.x)-db*(c.x-a.x))*inv;
                        } else {
                            normal=(tri.vertex[1]-tri.vertex[0]).cross(tri.vertex[2]-tri.vertex[0]).unit();
                            packed=encode(normal);
                            if(surface<32 && std::abs(normal.z)>.99f && tri.vertex[0].z<.055f) {
                                if(id==-2 && tri.vertex[0].z==0) surface=tri.rgb.x-tri.rgb.z>32?2:3;
                                else if(id>=0) surface=1;
                            }
                        }
                        setup=true;
                    }
                    float start=a.z+(y+.5f-a.y)*dzdy;
                    for(int x=left;x<right;x++){
                        float z=start+(x+.5f-a.x)*dzdx;
                        if(s.perspective) z=1/std::max(z,1.e-8f);
                        if(mask) {
                            const Pixel& front=mask[y*w+x];
                            if(front.id!=mirror || front.surface!=14 || z<front.depth) continue;
                        }
                        Pixel& p=(clear?glass:pix)[y*w+x];
                        if(z<p.depth) {
                            if(smooth) packed=encode((normal+dndx*(x+.5f-a.x)+dndy*(y+.5f-a.y)).unit());
                            p={z,t,int16_t(id),surface,packed};
                        }
                    }
                },top);
            }
        }
    });
}

V position(const View& s,int w,int h,int x,int y,float depth) {
    float step=(s.perspective?depth:1.f)/s.scale;
    return s.eye+s.front*depth+s.right*((x+.5f-w*.5f)*step)+s.up*((h*.5f-y-.5f)*step);
}

// Horizon samples measured in the receiving surface's tangent frame.
// A desk and the books on it occlude one another, even on the same object.
float occlusion(const View& s,const Pixel* pix,int w,int h,int x,int y,V normal,float step,bool motion) {
    if(!s.perspective && s.front.z<-.99999f) return 1;
    const Pixel* center=pix+y*w+x;
    float nx=normal.dot(s.right), ny=-normal.dot(s.up), nz=normal.dot(s.front);
    if(s.perspective) nz+=((x+.5f-w*.5f)*nx+(y+.5f-h*.5f)*ny)/s.scale;
    float ao=0;
    // Rotate and vary the rings of taps to break up duplicate silhouettes.
    unsigned hash=uint32_t(x)*73856093u ^ uint32_t(y)*19349663u;
    hash^=hash>>16; hash*=0x7feb352du; hash^=hash>>15;
    float stride=std::clamp(.058f/step,3.f,47.f)*(motion?1.f:.72f+.55f*(hash&255)/255);
    for(int k=0;k<(motion?2:4);k++) {
        int r=k==0?2:k==1?int(stride):k==2?int(stride*3.4f):int(stride*.43f);
        if(x<r || x+r>=w || y<r || y+r>=h) continue;
        int u=r,v=motion?(k?r/2:0):int((hash>>(k*8))&255)*r/128-r;
        float radius=step*std::sqrt(float(u*u+v*v));
        for(int j=0;j<4;j++) {
            float depth=pix[(y+v)*w+x+u].depth;
            float dz=depth-center->depth;
            if(std::abs(dz)<.57f) {
                float above=(u*nx+v*ny)*(s.perspective?depth/s.scale:step)+dz*nz;
                if(above>.09f*radius) {
                    float dist=std::sqrt(dz*dz+radius*radius);
                    ao+=saturate(above/dist-.09f)*saturate(1-dist*1.84f);
                }
            }
            int next=-v; v=u; u=next;
        }
    }
    return 1-std::min(.53f,(motion?.168f:.097f)*ao);
}

// Gather only luminous surfaces visible in this frame. A low-resolution
// separable blur keeps light around a flame or a shade soft at any zoom.
struct Glow {
    int w=0, h=0, cell=0;
    std::vector<float> field;
    Glow(int width,int height,const Pixel* pixels,const Triangle* triangles,float exposure) {
        cell=std::max(4,width/160);
        w=(width+cell-1)/cell+2;
        h=(height+cell-1)/cell+2;
        field.resize(w*h);
        float scale=std::min(2.f,exposure)/(cell*cell);
        bool any=false;
        for(int y=0;y<height;++y) for(int x=0;x<width;++x) {
            auto& p=pixels[y*width+x];
            if(p.surface!=21 && p.surface!=20) continue;
            float energy=triangles[p.triangle].glow;
            if(energy<=0) continue;
            field[(1+y/cell)*w+1+x/cell]+=scale*std::min(2.f,energy)*(p.surface==21?148:65);
            any=true;
        }
        if(!any) {field.clear(); return;}
        std::vector<float> temp(w*h);
        for(int stride:{1,w,1,w}) {
            int step=stride==1?w:1, n=stride==1?w:h;
            for(int i=0;i<(stride==1?h:w);++i) {
                float sum=0;
                for(int j=-2;j<n;++j) {
                    int a=i*step+j*stride;
                    if(j+2<n) sum+=field[a+2*stride];
                    if(j>2) sum-=field[a-3*stride];
                    if(j>=0) temp[a]=sum*.2f;
                }
            }
            field.swap(temp);
        }
    }
    float sample(int x,int y) const {
        float u=(x+.5f)/cell+.5f, v=(y+.5f)/cell+.5f;
        int i=int(v)*w+int(u);
        u-=int(u); v-=int(v);
        return (1-v)*((1-u)*field[i]+u*field[i+1])+v*((1-u)*field[i+w]+u*field[i+w+1]);
    }
};

struct Scene {
    int w,h;
    const Triangle* triangles;
    int frameCount;
    const Frame* frames;
    const Light* lights;
    int lightCount;
    const Shadows& floor;
    const SunMap& sun;
    const Contacts& contacts;
    const room_surface::RugCuts& cuts;
    const PrintSet* prints;
    bool motion;

    V transmit(const View& s,const Pixel& glass,int x,int y,V background) const {
        V pos=position(s,w,h,x,y,glass.depth);
        V n=V{float(glass.normal.x),float(glass.normal.y),float(glass.normal.z)}.unit();
        V eye=s.perspective?(s.eye-pos).unit():s.front*(-1);
        float incidence=n.dot(eye);
        V r=n*(2*incidence)-eye;
        float edge=square(square(1-saturate(std::abs(incidence))));
        float fresnel=.035f+.82f*edge;
        float light=.14f+.73f*saturate(.5f+3*r.z);
        for(int i=0;i<lightCount;i++) {
            const Light& source=lights[i];
            V d=source.pos-pos;
            if(source.width>0) light+=3.8f*windowReflection(source,d,r,.025f);
            else {
                float l=std::max(0.f,d.dot(r));
                light+=source.energy*1.6f/(.003f+std::max(0.f,d.dot(d)-l*l));
            }
        }
        return background*(.96f-fresnel)+V{224,242,252}*(s.exposure*fresnel*light);
    }

    V shade(const View& s,const Pixel* pix,int x,int y) const {
        const Pixel& p=pix[y*w+x];
        if(p.triangle==-1) return V{255,260,266}*(1.52f*s.exposure);
        V pos=position(s,w,h,x,y,p.depth);
        V n=V{float(p.normal.x),float(p.normal.y),float(p.normal.z)}.unit();
        V eye=s.perspective?(s.eye-pos).unit():s.front*(-1);
        if(n.dot(eye)<0) n=n*(-1);
        float step=(s.perspective?p.depth:1.f)/s.scale;
        float factor=occlusion(s,pix,w,h,x,y,n,step,motion);
        if(p.id>=0 && p.id<frameCount && n.z>.86f && (s.perspective || s.front.z>-.999f)) {
            for(const Foot& foot:contacts[p.id]) factor*=foot.shade(pos);
        }
        Triangle tri=triangles[p.triangle];
        if(std::abs(pos.x)<1024 && std::abs(pos.y)<1024 && std::abs(pos.z)<1024) {
            if((p.surface==51 || p.surface==55 || p.surface==57) && p.id>=0 && p.id<frameCount) {
                // Interpolate in 3D for perspective-correct coat markings.
                V e=tri.vertex[1]-tri.vertex[0], f=tri.vertex[2]-tri.vertex[0];
                V d=pos-tri.vertex[0], plane=e.cross(f);
                float inv=1/std::max(1.e-26f,plane.dot(plane));
                float u=saturate(d.cross(f).dot(plane)*inv);
                float v=std::min(1.f-u,saturate(e.cross(d).dot(plane)*inv));
                float a=tri.normals[0].pad, b=tri.normals[1].pad, c=tri.normals[2].pad;
                if(p.surface!=51) {
                    auto coords=[](float value) {
                        unsigned t=unsigned(value);
                        return V{float(t>>12)/1024-2,float(t&4095)/1024-2,0};
                    };
                    V uv=coords(tri.rgb.x)*(1-u-v)+coords(tri.rgb.y)*u+coords(tri.rgb.z)*v;
                    float r=std::sqrt(uv.dot(uv));
                    float theta=std::atan2(uv.y,uv.x);
                    float flecks=room_surface::noise(theta*37,r*7);
                    float fibres=room_surface::noise(theta*93,r*4);
                    float edge=.36f+.64f*saturate((1-r)*11)*saturate((r-.38f)*5);
                    float iris=2.12f*edge*(1+.56f*flecks+.34f*fibres);
                    tri.rgb=V{a,b,c}*(p.surface==57?1.08f:iris);
                    // A broad sky reflected in the convex tear film. The iris
                    // itself is much flatter, especially in the draft mesh.
                    V across=V{0,0,1}.cross(eye).unit(), up=eye.cross(across);
                    float dx=uv.x+.196f+.29f*n.dot(across);
                    float dy=uv.y-.178f+.24f*n.dot(up);
                    float radius=square(dx*8.4f)+square(dy*11.3f);
                    tri.glow=(.94f*saturate(1.28f-radius)+.124f/(1+.43f*radius))
                             *saturate(2.f*n.dot(eye));
                } else {
                    auto unpack=[](float value) {
                        unsigned c=unsigned(value);
                        return V{float(c>>16),float((c>>8)&255),float(c&255)};
                    };
                    tri.rgb=unpack(tri.rgb.x)*(1-u-v)+unpack(tri.rgb.y)*u+unpack(tri.rgb.z)*v;
                    float i=(int(a)>>3)*(1-u-v)+(int(b)>>3)*u+(int(c)>>3)*v;
                    float j=(int(a)&7)*(1-u-v)+(int(b)&7)*u+(int(c)&7)*v;
                    float grain=room_surface::noise(i*7+j*2,j*5-i);
                    float stripe=room_surface::noise(i*2+j*.3f,j*3-i*.47f);
                    factor*=1+.28f*grain/(1+step*968)+.18f*stripe/(1+step*338);
                    tri.material=8;
                }
            } else if(p.surface==56) {
                float grain=room_surface::noise(pos.x*2270+pos.y*802,pos.z*1950);
                factor*=1+.48f*grain/(1+step*1705);
            } else if(p.surface==53) {
                float wide=room_surface::noise(pos.x*2,pos.y*2);
                float fine=room_surface::noise(pos.x*122,pos.y*122);
                factor*=.93f+.26f*wide+.45f*fine/(1+step*140)
                          +.21f*room_surface::noise(pos.x*27,pos.y*27)/(1+step*32);
            } else if(p.surface==52) {
                float x=pos.x+.81f*pos.y;
                factor*=1+.59f*room_surface::noise(x*73,pos.z*11)/(1+step*46)
                         +.38f*room_surface::noise(x*360,pos.z*117)/(1+step*293);
            } else if(p.surface>=40 && p.surface<=50) {
                if(p.surface<=47) factor*=floor.factor(pos.x,pos.y);
                if(p.surface==48 || p.surface==49) factor*=.84f+.16f*saturate(pos.z*1.7f);
                float footprint=p.surface<=47?step/std::max(.2f,std::abs(eye.z)):step;
                tri.rgb=architecturalColor(tri,frames,pos,footprint,motion,prints,cuts,n);
            } else if(p.surface==36) {
                tri.rgb=binding_color(tri,pos,step,motion);
                tri.material=9;
            } else if(p.surface>=32 && p.surface<=35) {
                tri.rgb=print_color(prints,tri,pos,step);
            } else if(p.surface>=1 && p.surface<=3) {
                factor*=floor.factor(pos.x,pos.y)*finish(pos.x,pos.y,p.surface,step);
            } else if(p.surface>=4 && p.id>=0 && p.id<frameCount) {
                if(!motion) factor*=texture(pos,frames[p.id],p.surface,step,prints);
                if(tri.material==7.5f) {
                    // Darken the underside of each cord and catch light on
                    // twisted yarn. Rotate the twist with the rug.
                    const Frame& frame=frames[p.id];
                    V q=pos-frame.origin;
                    float u=q.x*frame.c+q.y*frame.s, v=q.y*frame.c-q.x*frame.s;
                    float ply=std::sin(1700*u+1020*v+820*q.z);
                    factor*=.76f+.17f*saturate(n.z)+.08f*saturate(q.z*216)
                            +.15f*room_surface::noise(33*u,341*v)/(1+step*228)
                            +.065f*ply/(1+square(643*step));
                }
            } else if(p.id==-2 && (s.perspective || s.front.z>-.999f)) {
                // Plaster receives less bounced light at the skirting.
                factor*=.84f+.16f*saturate(pos.z*1.7f);
            }
        }
        return lighting(s,tri,pos,n,eye,sun,lights,lightCount,factor,motion);
    }
};
}

extern "C" Prepared* room_prepare(const View* view,int count,const Triangle* triangles,
        int frameCount,const Frame* frames,const int* ends) {
    try {return new Prepared(*view,count,triangles,frameCount,frames,ends);}
    catch(...) {return nullptr;}
}
extern "C" void room_release(Prepared* p) {delete p;}
extern "C" void room_interrupt(Prepared* p) {++p->generation;}

extern "C" int room_draw_interactive(int w,int h,const View* view,int count,const Triangle* triangles,
        int selected,uint32_t* image,int32_t* ids,int frameCount,const Frame* frames,
        int lightCount,const Light* lights,const Prepared* data,const PrintSet* prints,int quality,const uint8_t* shown) try {
    if(w<1 || h<1 || w>16384 || h>16384 || view->scale<=0) return 0;
    const bool motion=quality>0;
    const unsigned start=data->generation.load();
    auto canceled=[&]{return quality<0 && data->generation.load()!=start;};
    const View& s=*view;
    std::vector<Pixel> pix(w*h);
    int workers=std::min(10,1+w*h/20500+count/50000);
    // A first-surface transparency pass for blown glass and cabinet panes.
    std::vector<Pixel> glass(data->glass?w*h:0);
    raster(s,w,h,*data,triangles,frameCount,frames,pix.data(),workers,shown,glass.data());
    if(canceled()) return -1;
    Scene scene{w,h,triangles,frameCount,frames,lights,lightCount,
                data->floor,data->sun,data->contacts,data->cuts,prints,motion!=0};

    // One planar reflection pass for the largest visible mirror. The first
    // pass remains the authority on picking, occlusion and the bevel outline.
    std::vector<int> areas(frameCount);
    int mirror=-1,best=24,at=0;
    if(data->mirror) for(int i=0;i<w*h;i++) {
        const auto& p=pix[i];
        if(p.surface==14 && p.id>=0 && p.id<frameCount && ++areas[p.id]>best) {
            best=areas[p.id]; mirror=p.id; at=i;
        }
    }
    View reflected=s;
    std::vector<Pixel> reflection;
    if(mirror>=0 && (s.perspective || s.front.z>-.999f)) {
        V point=position(s,w,h,at%w,at/w,pix[at].depth);
        V n={frames[mirror].s,-frames[mirror].c,0};
        auto flip=[&](V a){return a-n*(2*n.dot(a));};
        reflected.eye=point+flip(s.eye-point);
        reflected.front=flip(s.front); reflected.right=flip(s.right); reflected.up=flip(s.up);
        reflection.resize(w*h);
        raster(reflected,w,h,*data,triangles,frameCount,frames,reflection.data(),workers,shown,nullptr,pix.data(),mirror);
    }
    if(canceled()) return -1;
    Glow halo(w,h,pix.data(),triangles,s.exposure);
    auto shade=[&](int first,int last) {
        for(int y=first;y<last;y++) {
            // Sample smooth interiors at half horizontal rate in motion.
            // Edges, materials, geometry, selection and picking stay exact.
            int previous=-1;
            for(int x=0;x<w;x++){
                int idx=y*w+x;
                const Pixel& p=pix[idx];
                bool clear=!glass.empty() && glass[idx].depth<p.depth;
                ids[idx]=clear?glass[idx].id:p.id;
                if(ids[idx]==-1) continue;
                if(selected>=0 && p.id!=selected && x>=2 && x+2<w && y>=2 && y+2<h &&
                   (pix[idx-2].id==selected || pix[idx+2].id==selected ||
                    pix[idx-2*w].id==selected || pix[idx+2*w].id==selected)) {
                    image[idx]=0xffff965e;
                    continue;
                }
                if(motion && selected<0 && !clear && p.surface!=14 &&
                        (p.surface<32 || p.surface>=48) && ((x+y)&1) && x>0 && x+1<w &&
                        pix[idx-1].triangle==p.triangle && pix[idx+1].triangle==p.triangle &&
                        (glass.empty() || (glass[idx-1].triangle<0 && glass[idx+1].triangle<0))) {
                    previous=idx;
                    continue;
                }
                V rgb=scene.shade(s,pix.data(),x,y);
                if(!reflection.empty() && p.id==mirror && p.surface==14) {
                    rgb=rgb*.09f+scene.shade(reflected,reflection.data(),x,y)*.88f;
                }
                if(!halo.field.empty()) rgb=rgb+V{1,.52f,.20f}*halo.sample(x,y);
                if(clear) rgb=scene.transmit(s,glass[idx],x,y,rgb);
                if(selected>=0 && ids[idx]==selected) rgb=rgb*.84f+V{255,150,94}*.16f;
                image[idx]=0xff000000u | (channel(rgb.x)<<16) | (channel(rgb.y)<<8) | channel(rgb.z);
                if(previous==idx-1 && x>=2) {
                    uint32_t a=image[idx-2],b=image[idx];
                    image[idx-1]=(a&b)+(((a^b)&0xfefefefeu)>>1);
                }
            }
        }
    };
    parallel((h+15)/16, workers, [&](int i){
        if(!canceled()) shade(i*16,std::min(h,i*16+16));
    });
    return canceled()?-1:1;
} catch(...) {
    // Keep an allocation failure on a large frame inside the native ABI.
    return 0;
}

namespace {
// Mirror the camera-ray mapping of room_shading.outside. Sampling one shared
// field ensures the landscape and the weather line up across all windows.
uint32_t skySeed(int i,int j,int k) {
    uint32_t x=uint32_t(i)*73856093u ^ uint32_t(j)*19349663u ^ uint32_t(k)*83492791u;
    x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; return x^(x>>16);
}

float skyMist(V p) {
    int x=int(std::floor(p.x)),y=int(std::floor(p.y)),z=int(std::floor(p.z));
    auto smooth=[](float t){return t*t*(3-2*t);};
    float a=smooth(p.x-x), b=smooth(p.y-y), c=smooth(p.z-z);
    auto row=[&](int j,int k){return (1-a)*(skySeed(x,j,k)&255)+a*(skySeed(x+1,j,k)&255);};
    auto layer=[&](int k){return (1-b)*row(y,k)+b*row(y+1,k);};
    return ((1-c)*layer(z)+c*layer(z+1))/255.f;
}

#include "room_sky.hpp"

struct Sky {
    float settings[13]; uint32_t* cache;
    const uint32_t* field;
    int size;
    Firmament sky;

    // One tile spans 120 degrees of azimuth. Unlike the mirrored landscape,
    // particles keep travelling in the same direction past every tile edge.
    V weather(V color,V d,float pixel) const {
        float x=std::atan2(d.y,d.x)*.47746482928f;
        x=(x-std::floor(x))*size-.5f;
        float y=std::clamp((.5f-.5f*d.z)*size-.5f,0.f,float(size-1));
        V rgb{};
        float alpha=0;
        auto sample=[&](float u,float v,float weight) {
            int ix=int(std::floor(u)), iy=int(v);
            float tx=u-ix, ty=v-iy;
            ix=(ix+size)%size;
            auto row=[&](int j,float w){
                auto tap=[&](int i,float f){
                    uint32_t c=field[j*size+i];
                    alpha+=float(c>>24)*f;
                    rgb=rgb+V{float((c>>16)&255),float((c>>8)&255),float(c&255)}*f;
                };
                tap(ix,w*(1-tx)); tap((ix+1)%size,w*tx);
            };
            row(iy,weight*(1-ty)); row(std::min(iy+1,size-1),weight*ty);
        };
        float footprint=pixel*size*.5f;
        if(footprint>1.6f) {
            float r=std::min(footprint*.23f,2.f);
            for(float dv:{-r,r}) for(float du:{-r,r})
                sample(x+du,std::clamp(y+dv,0.f,float(size-1)),.25f);
        } else sample(x,y,1.f);
        if(alpha<.5f) return color;
        // Interpolate premultiplied samples first to avoid dark particle fringes.
        return color*(1-alpha/255.f)+V{rgb.x*rgb.x,rgb.y*rgb.y,rgb.z*rgb.z}*(1/(255*alpha));
    }
};

V skySample(const uint32_t* pixels, int w, int h, V d, const Firmament& sky, float pixel) {
    float u=.28f+std::atan2(d.y,d.x)*.63661977237f;
    u=1-std::abs(u-2*std::floor(u*.5f)-1);
    float v=.52f-.38f*std::atan(2.9f*d.z);
    float x=std::clamp(u*w-.5f,0.f,float(w-1)), y=std::clamp(v*h-.5f,0.f,float(h-1));
    int ix=int(x), iy=int(y), next=std::min(ix+1,w-1);
    float tx=x-ix, ty=y-iy;
    auto rgb=[](uint32_t c){return V{float((c>>16)&255),float((c>>8)&255),float(c&255)};};
    auto row=[&](int j){return rgb(pixels[j*w+ix])*(1-tx)+rgb(pixels[j*w+next])*tx;};
    V s=row(iy)*(1-ty)+row(std::min(iy+1,h-1))*ty;
    V land=V{s.x*s.x,s.y*s.y,s.z*s.z}*(1.f/65025.f);
    if(!sky.count) return land;
    auto mask=[&](int j){return (pixels[j*w+ix]>>24)*(1-tx)+(pixels[j*w+next]>>24)*tx;};
    float coverage=(mask(iy)*(1-ty)+mask(std::min(iy+1,h-1))*ty)/255.f;
    return sky.render(d,land,coverage,pixel);
}

// Only cells intersecting the projected particle's support can contribute.
// The cylinder has no seam when looking west through adjacent openings.
float skyDrops(V p,float radius,float pixel) {
    float outer=radius+std::min(radius,pixel*.38f), inner=.39f*radius;
    float closest=outer*outer;
    int x0=int(std::floor(p.x-outer)), x1=int(std::floor(p.x+outer));
    int y0=int(std::floor(p.y-outer)), y1=int(std::floor(p.y+outer));
    int z0=int(std::floor(p.z-outer)), z1=int(std::floor(p.z+outer));
    for(int k=z0;k<=z1;k++) for(int j=y0;j<=y1;j++) for(int i=x0;i<=x1;i++){
        uint32_t seed=skySeed(i,j,k);
        auto jitter=[](uint32_t value){return float(value&1023)/1024.f;};
        V delta=V{i+jitter(seed),j+jitter(seed>>10),k+jitter(seed>>20)}-p;
        closest=std::min(closest,delta.dot(delta));
    }
    if(closest>=outer*outer) return 0;
    float u=std::min(1.f,(outer-std::sqrt(closest))/(outer-inner));
    return u*u*(3-2*u)*std::min(1.f,1.6f*radius/pixel);
}

V skyWeather(V color,V d,int kind,float amount,float pixel) {
    constexpr V haze[]={{},{.387f,.468f,.590f},{.680f,.753f,.863f},
                       {.694f,.738f,.823f},{.138f,.175f,.266f}};
    constexpr float opacity[]={0,.26f,.41f,.92f,.51f};
    float noise=.65f*skyMist(d*4.5f)+.25f*skyMist(d*9.f)+.1f*skyMist(d*18.f);
    float veil=std::min(1.f,amount*opacity[kind]*(.68f+.64f*noise));
    color=color*(1-veil)+haze[kind]*veil;
    if(kind==3) return color;
    bool snow=kind==2;
    V wind=snow?V{0,0,1}:kind==4?V{.38f,-.14f,.065f}:V{.11f,.08f,.09f};
    V field=V{d.x,d.y,0}.unit()+wind*d.z;
    float scale=snow?1.f:2.15f, radius=snow?1.f:.71f;
    auto layer=[&](float frequency,float size,float strength) {
        float alpha=amount*strength*skyDrops(field*(scale*frequency),size*radius,pixel*scale*frequency);
        color=color*(1-alpha)+V{.855f,.930f,1.f}*((snow?2.1f:1.f)*alpha);
    };
    layer(34,.133f,.97f);
    layer(87,.114f,.65f);
    return color;
}
}

// In camera space the desired ray is (x - dx, y - dy, zoom).
// Scaling the correction by forward depth extends it to the full sphere
// for glossy reflections, without moving the weather or the garden plate.
struct SkyFrame { V front, correction; float zoom; };
static_assert(sizeof(SkyFrame)==7*sizeof(float));

extern "C" void room_sky_v4(int w,int h,uint32_t* image,const int32_t* ids,const Sky* sky,
                            int sw,int sh,const uint32_t* source,const uint32_t* garden,
                            const SkyFrame* frame) {
    if(w<1 || h<1 || w>16384 || h>16384 || sw<1 || sh<1 || sw>16384 || sh>16384) return;
    auto settings=sky->settings;
    V front{settings[0],settings[1],settings[2]};
    V right{settings[3],settings[4],settings[5]}, up{settings[6],settings[7],settings[8]};
    float pixel=1/settings[9], amount=settings[11], strength=settings[12];
    int kind=int(settings[10]);
    auto display=[&](float x){
        // Approximate the highlight roll-off of the final AgX camera.
        float value=1.62f*strength*x;
        return uint32_t(255*std::sqrt(value/(1+value))+.5f);
    };
    parallel((h+15)/16,1+w*h/42000,[&](int block){
        for(int y=block*16;y<std::min(h,block*16+16);y++){
            V row=front+up*((h*.5f-y-.5f)*pixel);
            for(int x=0;x<w;x++){
                int i=y*w+x;
                if(ids && ids[i]!=-1) continue;
                if(sky->cache && sky->cache[i]){
                    image[i]=sky->cache[i];
                    continue;
                }
                V d;
                if(ids) d=(row+right*((x+.5f-w*.5f)*pixel)).unit();
                else {
                    // Low-cost environment map for bounced and reflected rays in Cycles.
                    float a=((x+.5f)/w-.5f)*6.2831853f, b=(.5f-(y+.5f)/h)*3.1415927f;
                    d={std::cos(a)*std::cos(b),std::sin(a)*std::cos(b),std::sin(b)};
                }
                V background=frame ? (d+frame->correction*d.dot(frame->front)).unit() : d;
                V color=skySample(source,sw,sh,background,sky->sky,frame ? pixel/frame->zoom : pixel);
                // Garden is a premultiplied ARGB32 plate. Convert its coverage
                // to linear light before applying mist, particles and exposure.
                if(garden && (garden[i]>>24)) {
                    uint32_t c=garden[i];
                    float a=float(c>>24);
                    V rgb{float((c>>16)&255),float((c>>8)&255),float(c&255)};
                    color=color*(1-a/255.f)+V{rgb.x*rgb.x,rgb.y*rgb.y,rgb.z*rgb.z}*(1/(255*a));
                }
                if(kind>0 && kind<=4 && amount>0) color=skyWeather(color,d,kind,amount,pixel);
                if(kind>4 && amount>0 && sky->field && sky->size>0 && sky->size<=8192)
                    color=sky->weather(color,d,pixel);
                if(!ids) {
                    auto encode=[](float v){return uint32_t(255*std::sqrt(std::clamp(v,0.f,1.f))+.5f);};
                    image[i]=0xff000000u | (encode(color.x)<<16) | (encode(color.y)<<8) | encode(color.z);
                    continue;
                }
                float level=color.dot({.23f,.67f,.10f});
                color=color+(V{level,level,level}-color)*.11f;
                image[i]=0xff000000u | (display(color.x)<<16) | (display(color.y)<<8) | display(color.z);
                if(sky->cache) sky->cache[i]=image[i];
            }
        }
    });
}

extern "C" void room_sky_v3(int w,int h,uint32_t* image,const int32_t* ids,const Sky* sky,
                            int sw,int sh,const uint32_t* source,const uint32_t* garden) {
    room_sky_v4(w,h,image,ids,sky,sw,sh,source,garden,nullptr);
}

extern "C" void room_sky_v2(int w,int h,uint32_t* image,const int32_t* ids,const Sky* sky,
                            int sw,int sh,const uint32_t* source) {
    room_sky_v3(w,h,image,ids,sky,sw,sh,source,nullptr);
}

// Match room_look.grade's tone curve and vignette on a live RGB32 frame.
extern "C" void room_grade(int w,int h,uint32_t* image,const float* stock) {
    float contrast=stock[0], saturation=stock[1], black=stock[5], edge=stock[6], strength=stock[7];
    parallel((h+15)/16,1+w*h/48000,[&](int block){
        for(int y=block*16;y<std::min(h,block*16+16);y++) {
            float v=square(2.f*y/std::max(1,h-1)-1);
            for(int x=0;x<w;x++) {
                auto& pixel=image[w*y+x];
                V c=PrintImage::rgb(pixel);
                float l=c.dot({.23f,.68f,.09f}),f=l/255;
                float fall=1-edge*square(.5f*(v+square(2.f*x/std::max(1,w-1)-1)));
                float base=(l-112)*contrast+112+black*square(1-f)-11*f*square(square(f));
                float tone=(1.5f*f-.54f)*4*f*(1-f);
                auto value=[&](float a,float tint) {
                    float b=((a-l)*saturation+base+tint*tone)*fall;
                    return uint32_t(std::clamp(a+strength*(b-a)+.5f,0.f,255.f));
                };
                pixel=0xff000000u|(value(c.x,stock[2])<<16)|(value(c.y,stock[3])<<8)|value(c.z,stock[4]);
            }
        }
    });
}

// Presence advertises support for three packed corner colors in a triangle.
extern "C" int room_mantels() {return 1;}
extern "C" int room_optics() {return 1;}
extern "C" int room_coats() {return 1;}
