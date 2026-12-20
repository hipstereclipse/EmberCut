// Small CPU z-buffer for the placement view. Blender owns the final image.
// The same visibility buffer drives pointer hits, outlines and contact shading.
#include <algorithm>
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
template<class Emit> void spans(V a,V b,V c,int w,int h,Emit emit) {
    if(a.y>b.y) std::swap(a,b);
    if(a.y>c.y) std::swap(a,c);
    if(b.y>c.y) std::swap(b,c);
    if(c.y-a.y<1.e-6f) return;
    auto bound=[](float f,int end){return int(std::clamp(f+.5f,0.f,float(end)));};
    int y0=bound(a.y,h), ym=bound(b.y,h), y1=bound(c.y,h);
    float slope=(c.x-a.x)/(c.y-a.y);
    for(int half=0;half<2;half++){
        int first=half?ym:y0,last=half?y1:ym;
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
        if(count<=0 || triangles[0].id!=-2 || view.front.z<-.99999f) return;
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
        if(count<=0 || triangles[0].id!=-2 || view.power<=0 || view.front.z<-.99999f) return;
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
            if(tri.glow>0) continue;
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

    float visible(V p,V normal,float cosine) const {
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
        return total;
    }
};

struct Light {V pos; float soft; V tint; float energy;};
static_assert(sizeof(Light)==8*sizeof(float));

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

// Broad skylight and local sources in the same frame as the furnished room.
// Evaluate only on visible pixels so a dense shelf pays once per pixel.
V lighting(const View& s,const Triangle& tri,V p,V n,V eye,const SunMap& sunMap,
           const Light* lights,int lightCount) {
    if(n.dot(eye)<0) n=n*(-1);
    int mat=int(tri.material);
    float facing=saturate(n.dot(eye));
    V refl=n*(2*facing)-eye;
    float sheen=square(1-facing);
    float key=saturate(refl.dot(V{-.718f,-.496f,.488f}));
    float lobe=square(square(square(key)));
    float sky=saturate(.5f+2.8f*refl.z);
    float band=saturate(1-std::abs(refl.x+.4f*refl.y-.15f)*6);
    float fill=(.608f+.167f*n.z-.043f*n.y+.024f*n.x)*s.ambient;
    float cosine=saturate(n.dot(s.sun));
    float sun=0;
    if(cosine>0 && s.power>0) {
        float open=sunMap.visible(p,n,cosine);
        sun=s.power*cosine*(.22f+1.13f*open);
    }
    V light=V{fill,fill,fill}+s.tint*sun;
    float gloss=mat==11?1.f:mat==12?.67f:mat==13?.32f:mat==9?.21f:
                mat==15?.17f:mat>=4 && mat<=6?.12f:0;
    V reflections{};
    for(int i=0;i<lightCount;i++) {
        const Light& source=lights[i];
        V d=source.pos-p;
        float dist2=d.dot(d)+source.soft;
        if(dist2>source.energy*250) continue;
        V ray=d*(1/std::sqrt(dist2));
        float incidence=saturate(n.dot(ray));
        float power=source.energy/dist2;
        float bounce=.15f+.85f*incidence;
        light=light+source.tint*(bounce*power/(1+.72f*power));
        if(gloss>0){
            float shine=saturate(refl.dot(ray));
            shine=square(square(square(shine)));
            reflections=reflections+source.tint*(gloss*190*shine*shine*power/(.17f+power));
        }
    }
    V color={tri.rgb.x*light.x,tri.rgb.y*light.y,tri.rgb.z*light.z};
    float gleam=0;
    if(mat==11 || mat==14) {
        float edge=.30f*sheen+.46f*lobe*lobe;
        float factor=(.25f+.62f*sky+edge+band*.31f);
        color=color*factor;
        gleam=42*lobe*lobe+15*band;
    } else if(mat==12 || mat==13) {
        gleam=(mat==12 ? 93.f:37.f)*lobe*lobe*lobe+30*sheen;
    } else if(mat==9 || mat==15) {
        gleam=(mat==15?19:36)*lobe+17*sheen;
    } else if(mat==7 || mat==8 || mat==10) {
        gleam=(mat==8 ? 47.f:13.f)*sheen;
        if(mat==8) color=color*(.81f+.23f*(1-facing));
    } else if(mat==19) {
        gleam=20*lobe+24*sheen;
    } else if(mat>=4 && mat<=6) {
        gleam=9*lobe+10*sheen;
    }
    color=color+V{.95f,.97f,1}*(gleam*s.ambient)+reflections;
    return (color+tri.rgb*tri.glow)*s.exposure;
}

float texture(V pos,const Frame& frame,int material,float pixel) {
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
    float freq=material==10 ? 470.f:1000.f;
    unsigned seed=uint32_t(int(x*freq))*73856093u ^ uint32_t(int(y*freq))*19349663u ^
                  uint32_t(int(z*freq))*83492791u;
    seed^=seed>>16; seed*=0x7feb352du; seed^=seed>>15;
    float amplitude=material==10?.087f:material==7 || material==17?.052f:.028f;
    float result=1+amplitude*((seed&255)/127.5f-1)/(1+pixel*140);
    if(material==13) {
        float a=x+y*.39f-z*.64f;
        float f=a*8+.68f*std::sin(9*z+5*y+2*x)+.17f*std::sin(32*x-15*z+13*y);
        float vein=std::sin(f+.12f*std::sin(5*f+13*z));
        result*=1-.13f/(1+85*vein*vein)+.033f*std::sin(1.4f*f);
    }
    if(material==18) result+=.064f*std::sin(31*z+std::sin(3*x))+.054f*std::sin(112*z+5*x);
    return result;
}

int channel(float value) {
    // Keep light shades, gilding and sunlit linen from clipping to flat white.
    if(value>205) value=255-2500/(value-155);
    return int(std::clamp(value+.5f,0.f,255.f));
}

void raster(const View& s,int w,int h,int count,const Triangle* triangles,int frameCount,
            const Frame* frames,Pixel* pix,const Pixel* mask=nullptr,int mirror=-1) {
    for(int t=0;t<count;t++) {
        auto &tri=triangles[t];
        if(mask && tri.id==mirror) continue;
        V local[3], clipped[4];
        for(int i=0;i<3;i++) {
            V v=tri.vertex[i]-s.eye;
            local[i]={s.right.dot(v),s.up.dot(v),s.front.dot(v)};
        }
        // Reject whole rows of volumes, ornaments and fittings outside the
        // camera frustum before transforming normals or clipping edges.
        int outside=15;
        for(V p:local) {
            float extent=(s.perspective?p.z:1.f)*.5f/s.scale;
            outside&=(p.x < -w*extent) | ((p.x > w*extent)<<1) |
                     ((p.y < -h*extent)<<2) | ((p.y > h*extent)<<3);
        }
        if(outside) continue;
        int n=0;
        constexpr float nearPlane=.025f;
        for(int i=0;i<3;i++) {
            V a=local[i], b=local[(i+1)%3];
            if(a.z>=nearPlane) clipped[n++]=a;
            if((a.z<nearPlane)!=(b.z<nearPlane))
                clipped[n++]=a+(b-a)*((nearPlane-a.z)/(b.z-a.z));
        }
        if(n<3) continue;
        V normal=(tri.vertex[1]-tri.vertex[0]).cross(tri.vertex[2]-tri.vertex[0]).unit();
        int id=int(tri.id);
        auto first=tri.normals[0];
        bool smooth=(first.x || first.y || first.z) && id>=0 && id<frameCount &&
                    local[0].z>=nearPlane && local[1].z>=nearPlane && local[2].z>=nearPlane;
        V normals[3];
        if(smooth) {
            for(int j=0;j<3;j++){
                normals[j]=frames[id].normal(tri.normals[j]);
                if(s.perspective) normals[j]=normals[j]*(1/local[j].z);
            }
        }
        PackedNormal packed=encode(normal);
        for(int i=0;i<n;i++){
            V& p=clipped[i];
            if(s.perspective) p.z=1/p.z;
            float f=s.scale*(s.perspective?p.z:1.f);
            p.x=w*.5f+f*p.x;
            p.y=h*.5f-f*p.y;
        }
        for(int i=1;i<n-1;i++) {
            V a=clipped[0], b=clipped[i], c=clipped[i+1];
            float det=(b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y);
            if(std::abs(det)<.00001f) continue;
            uint16_t surface=uint16_t(tri.material);
            if(std::abs(normal.z)>.99f && tri.vertex[0].z<.055f) {
                if(tri.id==-2 && tri.vertex[0].z==0)
                    surface=tri.rgb.x-tri.rgb.z>32?2:3;
                else if(tri.id>=0) surface=1;
            }
            float dzdx=((c.y-a.y)*(b.z-a.z)-(b.y-a.y)*(c.z-a.z))/det;
            float dzdy=((b.x-a.x)*(c.z-a.z)-(c.x-a.x)*(b.z-a.z))/det;
            V dndx{},dndy{};
            if(smooth){
                V db=normals[1]-normals[0], dc=normals[2]-normals[0];
                dndx=(db*(c.y-a.y)-dc*(b.y-a.y))*(1/det);
                dndy=(dc*(b.x-a.x)-db*(c.x-a.x))*(1/det);
            }
            spans(a,b,c,w,h,[&](int y,int left,int right){
                float start=a.z+(y+.5f-a.y)*dzdy;
                for(int x=left;x<right;x++){
                    float z=start+(x+.5f-a.x)*dzdx;
                    if(s.perspective) z=1/std::max(z,1.e-8f);
                    if(mask) {
                        const Pixel& front=mask[y*w+x];
                        if(front.id!=mirror || front.surface!=14 || z<front.depth) continue;
                    }
                    Pixel& p=pix[y*w+x];
                    if(z<p.depth) {
                        if(smooth) packed=encode((normals[0]+dndx*(x+.5f-a.x)+dndy*(y+.5f-a.y)).unit());
                        p={z,t,int16_t(tri.id),surface,packed};
                    }
                }
            });
        }
    }
}

V position(const View& s,int w,int h,int x,int y,float depth) {
    float step=(s.perspective?depth:1.f)/s.scale;
    return s.eye+s.front*depth+s.right*((x+.5f-w*.5f)*step)+s.up*((h*.5f-y-.5f)*step);
}

// Horizon samples measured in the receiving surface's tangent frame.
// A desk and the books on it occlude one another, even on the same object.
float occlusion(const View& s,const Pixel* pix,int w,int h,int x,int y,V normal,float step) {
    if(s.front.z<-.99999f) return 1;
    const Pixel* center=pix+y*w+x;
    float nx=normal.dot(s.right), ny=-normal.dot(s.up), nz=normal.dot(s.front);
    if(s.perspective) nz+=((x+.5f-w*.5f)*nx+(y+.5f-h*.5f)*ny)/s.scale;
    float ao=0;
    // Rotate and vary the rings of taps to break up duplicate silhouettes.
    unsigned hash=uint32_t(x)*73856093u ^ uint32_t(y)*19349663u;
    hash^=hash>>16; hash*=0x7feb352du; hash^=hash>>15;
    float stride=std::clamp(.026f/step,3.f,19.f)*(.64f+.72f*(hash&255)/255);
    for(int k=0;k<3;k++) {
        int r=k==0?2:k==1?int(stride):int(stride*2.6f);
        if(x<r || x+r>=w || y<r || y+r>=h) continue;
        int u=r,v=int((hash>>(8+k*8))&255)*r/128-r;
        float radius=step*std::sqrt(float(u*u+v*v));
        for(int j=0;j<4;j++) {
            float depth=pix[(y+v)*w+x+u].depth;
            float dz=depth-center->depth;
            if(std::abs(dz)<.37f) {
                float above=(u*nx+v*ny)*(s.perspective?depth/s.scale:step)+dz*nz;
                if(above>.09f*radius) {
                    float dist=std::sqrt(dz*dz+radius*radius);
                    ao+=saturate(above/dist-.09f)*saturate(1-dist*2.7f);
                }
            }
            int next=-v; v=u; u=next;
        }
    }
    return 1-std::min(.52f,.081f*ao);
}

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

    V shade(const View& s,const Pixel* pix,int x,int y) const {
        const Pixel& p=pix[y*w+x];
        if(p.triangle==-1) return {195,210,226};
        V pos=position(s,w,h,x,y,p.depth);
        V n=V{float(p.normal.x),float(p.normal.y),float(p.normal.z)}.unit();
        V eye=s.perspective?(s.eye-pos).unit():s.front*(-1);
        if(n.dot(eye)<0) n=n*(-1);
        float step=(s.perspective?p.depth:1.f)/s.scale;
        float factor=occlusion(s,pix,w,h,x,y,n,step);
        if(p.id>=0 && p.id<frameCount && n.z>.86f && s.front.z>-.999f) {
            for(const Foot& foot:contacts[p.id]) factor*=foot.shade(pos);
        }
        if(std::abs(pos.x)<1024 && std::abs(pos.y)<1024 && std::abs(pos.z)<1024) {
            if(p.surface>=1 && p.surface<=3) {
                factor*=floor.factor(pos.x,pos.y)*finish(pos.x,pos.y,p.surface,step);
            } else if(p.surface>=4 && p.id>=0 && p.id<frameCount) {
                factor*=texture(pos,frames[p.id],p.surface,step);
            } else if(p.id==-2 && s.front.z>-.999f) {
                // Plaster receives less bounced light at the skirting.
                factor*=.84f+.16f*saturate(pos.z*1.7f);
            }
        }
        return lighting(s,triangles[p.triangle],pos,n,eye,sun,lights,lightCount)*factor;
    }
};
}

extern "C" void room_draw_scene(int w,int h,const View* view,int count,const Triangle* triangles,
        int selected,uint32_t* image,int32_t* ids,int frameCount,const Frame* frames,
        int lightCount,const Light* lights) {
    if(w<1 || h<1 || w>16384 || h>16384 || view->scale<=0) return;
    const View& s=*view;
    std::vector<Pixel> pix(w*h);
    raster(s,w,h,count,triangles,frameCount,frames,pix.data());
    Shadows floor(s,count,triangles);
    SunMap sun(s,count,triangles);
    Contacts contacts=footprints(count,triangles,frameCount,frames);
    Scene scene{w,h,triangles,frameCount,frames,lights,lightCount,floor,sun,contacts};

    // One planar reflection pass for the largest visible mirror. The first
    // pass remains the authority on picking, occlusion and the bevel outline.
    std::vector<int> areas(frameCount);
    int mirror=-1,best=24,at=0;
    for(int i=0;i<w*h;i++) {
        const auto& p=pix[i];
        if(p.surface==14 && p.id>=0 && p.id<frameCount && ++areas[p.id]>best) {
            best=areas[p.id]; mirror=p.id; at=i;
        }
    }
    View reflected=s;
    std::vector<Pixel> reflection;
    if(mirror>=0 && s.front.z>-.999f) {
        V point=position(s,w,h,at%w,at/w,pix[at].depth);
        V n={frames[mirror].s,-frames[mirror].c,0};
        auto flip=[&](V a){return a-n*(2*n.dot(a));};
        reflected.eye=point+flip(s.eye-point);
        reflected.front=flip(s.front); reflected.right=flip(s.right); reflected.up=flip(s.up);
        reflection.resize(w*h);
        raster(reflected,w,h,count,triangles,frameCount,frames,reflection.data(),pix.data(),mirror);
    }
    auto shade=[&](int first,int last) {
        for(int y=first;y<last;y++) for(int x=0;x<w;x++){
            int idx=y*w+x;
            const Pixel& p=pix[idx];
            ids[idx]=p.id;
            if(p.id==-1) continue;
            if(selected>=0 && p.id!=selected && x>=2 && x+2<w && y>=2 && y+2<h &&
               (pix[idx-2].id==selected || pix[idx+2].id==selected ||
                pix[idx-2*w].id==selected || pix[idx+2*w].id==selected)) {
                image[idx]=0xffff965e;
                continue;
            }
            V rgb=scene.shade(s,pix.data(),x,y);
            if(!reflection.empty() && p.id==mirror && p.surface==14) {
                rgb=rgb*.09f+scene.shade(reflected,reflection.data(),x,y)*.88f;
            }
            if(selected>=0 && p.id==selected) rgb=rgb*.84f+V{255,150,94}*.16f;
            image[idx]=0xff000000u | (channel(rgb.x)<<16) | (channel(rgb.y)<<8) | channel(rgb.z);
        }
    };
    // Only the read-only lighting pass is parallel. A small gallery icon
    // shouldn't need a pool of threads, even when the room has many lights.
    int workers=std::min(4,1+w*h/150000);
    std::vector<std::thread> tasks;
    tasks.reserve(workers-1);
    for(int i=1;i<workers;i++) {
        try {
            tasks.emplace_back(shade,h*i/workers,h*(i+1)/workers);
        } catch(const std::system_error&) {
            shade(h*i/workers,h);
            break;
        }
    }
    shade(0,h/workers);
    for(auto& task:tasks) task.join();
}

namespace {
// Mirror the camera-ray mapping of room_shading.outside. Sampling one shared
// field ensures the landscape and the weather line up across all windows.
struct Sky {float settings[13]; uint32_t* cache;};

V skySample(const uint32_t* pixels, int w, int h, V d) {
    float u=.28f+std::atan2(d.y,d.x)*.63661977237f;
    u=1-std::abs(u-2*std::floor(u*.5f)-1);
    float v=.52f-.38f*std::atan(2.9f*d.z);
    float x=std::clamp(u*w-.5f,0.f,float(w-1)), y=std::clamp(v*h-.5f,0.f,float(h-1));
    int ix=int(x), iy=int(y), next=std::min(ix+1,w-1);
    float tx=x-ix, ty=y-iy;
    auto rgb=[](uint32_t c){return V{float((c>>16)&255),float((c>>8)&255),float(c&255)};};
    auto row=[&](int j){return rgb(pixels[j*w+ix])*(1-tx)+rgb(pixels[j*w+next])*tx;};
    V s=row(iy)*(1-ty)+row(std::min(iy+1,h-1))*ty;
    return V{s.x*s.x,s.y*s.y,s.z*s.z}*(1.f/65025.f);
}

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

extern "C" void room_sky(int w,int h,uint32_t* image,const int32_t* ids,const Sky* sky,
                         int sw,int sh,const uint32_t* source) {
    if(w<1 || h<1 || w>16384 || h>16384 || sw<1 || sh<1 || sw>16384 || sh>16384) return;
    auto settings=sky->settings;
    V front{settings[0],settings[1],settings[2]};
    V right{settings[3],settings[4],settings[5]}, up{settings[6],settings[7],settings[8]};
    float pixel=1/settings[9], amount=settings[11], strength=settings[12];
    int kind=int(settings[10]);
    auto display=[&](float x){
        // Approximate the highlight roll-off of the final AgX camera.
        float value=1.28f*strength*x;
        return uint32_t(255*std::sqrt(value/(1+value))+.5f);
    };
    for(int y=0;y<h;y++){
        V row=front+up*((h*.5f-y-.5f)*pixel);
        for(int x=0;x<w;x++){
            int i=y*w+x;
            if(ids[i]!=-1) continue;
            if(sky->cache && sky->cache[i]){
                image[i]=sky->cache[i];
                continue;
            }
            V d=(row+right*((x+.5f-w*.5f)*pixel)).unit();
            V color=skySample(source,sw,sh,d);
            if(kind>0 && kind<=4 && amount>0) color=skyWeather(color,d,kind,amount,pixel);
            image[i]=0xff000000u | (display(color.x)<<16) | (display(color.y)<<8) | display(color.z);
            if(sky->cache) sky->cache[i]=image[i];
        }
    }
}
