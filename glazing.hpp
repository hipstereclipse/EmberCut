#pragma once
#include "panes.hpp"

namespace scenery {

struct Aperture {
    int left,top,width,height;
};

// All visible panes share a projection. Use geometry alone for the crop
// so the image staged by Python and the native compositor agree exactly.
inline Aperture bounds(int scene,int w,int h) {
    int left=w,top=h,right=0,bottom=0;
    for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
        if(!glass(scene,(x+.5f)/w,(y+.5f)/h)) continue;
        left=std::min(x,left); top=std::min(y,top);
        right=std::max(x+1,right); bottom=std::max(y+1,bottom);
    }
    if(left>=right) return {};
    int pad=std::max(1,int(std::ceil(w/1200.f)));
    left=std::max(0,left-pad); top=std::max(0,top-pad);
    return {left,top,std::min(w,right+pad)-left,std::min(h,bottom+pad)-top};
}

// Symmetric exponential falloff. Clamping at the image boundary keeps a
// window cropped by the camera from acquiring a shadow on that side.
inline void diffuse(std::vector<float>& values,int w,int h,float decay) {
    auto line=[decay](float *p,int n,int step) {
        for(int i=step;i<n*step;i+=step) p[i]+=decay*(p[i-step]-p[i]);
        for(int i=(n-2)*step;i>=0;i-=step) p[i]+=decay*(p[i+step]-p[i]);
    };
    for(int y=0;y<h;++y) line(values.data()+y*w,w,1);
    for(int x=0;x<w;++x) line(values.data()+x,h,w);
}

// Original glass, weather and replacement views use one matte. Sample the
// sloped woodwork below pixel scale, then feather cut-outs in the photo
// (tracery, leaves, chair fabric) as well as the geometric edges.
inline void glassMask(std::vector<uint8_t>& mask,Aperture box,const Pixel *src,int w,int h,int scene) {
    mask.resize(w*h);
    if(!box.width) return;
    std::vector<float> soft(box.width*box.height);
    for(int y=0;y<box.height;++y) for(int x=0;x<box.width;++x) {
        int i=(box.top+y)*w+box.left+x;
        float u=(box.left+x+.5f)/w, v=(box.top+y+.5f)/h;
        int count=0;
        for(float j : {-.25f,.25f}) for(float k : {-.25f,.25f})
            count+=glass(scene,u+k/w,v+j/h);
        if(count && !glassDetail(scene,u,v,src[i])) count=0;
        soft[y*box.width+x]=count*.25f;
        mask[i]=uint8_t((count*255+2)/4);
    }
    float radius=std::max(.52f,.7f*w/1600.f);
    diffuse(soft,box.width,box.height,std::exp(-1/radius));
    for(int y=0;y<box.height;++y) for(int x=0;x<box.width;++x) {
        int i=(box.top+y)*w+box.left+x;
        float a=mask[i]/255.f;
        float alpha=.24f*a+.76f*soft[y*box.width+x];
        // Give the in-focus rail a solid core even at preview resolution.
        mask[i]=uint8_t(255*std::clamp((alpha-.04f)/.92f,0.f,1.f)+.5f);
    }
}

// A camera pixel on a frame edge may already contain some of the old
// landscape. Estimate that fraction from the nearest solid samples on
// either side. Only trust it if their colours explain the observed pixel.
inline Pixel edgeColor(const Pixel *src,const uint8_t *mask,int x,int y,int w,int h,
                       int stride,float& coverage) {
    int i=y*stride+x, front=i, back=i;
    int step=std::max(1,int(std::round(1.7f*stride/1600)));
    for(int dy : {-step,0,step}) for(int dx : {-step,0,step}) {
        int j=std::clamp(y+dy,0,h-1)*stride+std::clamp(x+dx,0,w-1);
        if(mask[j]<mask[front]) front=j;
        if(mask[j]>mask[back]) back=j;
    }
    Pixel p=src[i], fg=src[front], bg=src[back];
    if(mask[front]>48 || mask[back]<207) return p;
    float r=bg.r-fg.r,g=bg.g-fg.g,b=bg.b-fg.b;
    float dr=p.r-fg.r,dg=p.g-fg.g,db=p.b-fg.b;
    float range=r*r+g*g+b*b;
    if(range<900) return p;
    float fraction=std::clamp((r*dr+g*dg+b*db)/range,0.f,1.f);
    auto sq=[](float t){return t*t;};
    float error=sq(dr-r*fraction)+sq(dg-g*fraction)+sq(db-b*fraction);
    float trust=.74f*firelight::smooth((range-900)/5200)*firelight::smooth(1-error/2200);
    coverage+=trust*(fraction-coverage);
    auto clean=[&](float c,float d){ return uint8_t(c-d*fraction*trust+.5f); };
    return {clean(p.r,dr),clean(p.g,dg),clean(p.b,db),p.a};
}

struct Glazing {
    uint8_t r,g,b,transmit;
    Pixel blend(Pixel inside,Pixel outside) const {
        auto channel=[&](int original,int frame,int view) {
            int lit=frame+(view*transmit+127)/255;
            return uint8_t(((255-outside.a)*original+outside.a*std::min(255,lit)+127)/255);
        };
        return {channel(inside.r,r,outside.r),channel(inside.g,g,outside.g),
                channel(inside.b,b,outside.b),inside.a};
    }
};

// Cache optical depth near each rail and a broader shadow from the reveal.
// The glass reflects a little warm room light, never the previous landscape.
inline std::vector<Glazing> glaze(const Pixel* src,const std::vector<uint8_t>& mask,Aperture box,int stride) {
    int w=box.width,h=box.height;
    std::vector<float> contact(w*h);
    for(int y=0;y<h;++y) for(int x=0;x<w;++x)
        contact[y*w+x]=mask[(box.top+y)*stride+box.left+x]/255.f;
    auto reveal=contact;
    diffuse(contact,w,h,std::exp(-1600.f/(stride*2.4f)));
    diffuse(reveal,w,h,std::exp(-1600.f/(stride*12.f)));
    std::vector<Glazing> surface(w*h);
    auto glint=[](float d){ return 1/(1+d*d); };
    int origin=box.top*stride+box.left;
    for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
        int i=y*w+x;
        float a=mask[origin+y*stride+x]/255.f;
        if(a==0) continue;
        Pixel fg=a<1 ? edgeColor(src+origin,mask.data()+origin,x,y,w,h,stride,a) : Pixel{};
        float u=(x+.5f)/w,v=(y+.5f)/h;
        float shade=.96f-.40f*(1-contact[i])-.18f*(1-reveal[i]);
        float sheen=glint((u-.12f-.025f*v)*20)+.64f*glint((u-.91f+.018f*v)*29);
        float light=1.2f+v*(1.7f+7*sheen)+5.f*(1-reveal[i]);
        auto frame=[a](float c,float glow){ return uint8_t(c*(1-a)+a*glow+.5f); };
        surface[i]={frame(fg.r,light),frame(fg.g,.80f*light),frame(fg.b,.60f*light+1),
                    uint8_t(a*shade*255+.5f)};
    }
    return surface;
}
} // namespace scenery
