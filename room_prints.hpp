// Wall prints, globes and charts. Match room_prints.py's borrowed QImage buffers.
struct PrintImage {
    const uint32_t* pixels;
    int w,h;

    static V rgb(uint32_t c) {
        return {float((c>>16)&255),float((c>>8)&255),float(c&255)};
    }

    V sample(float u,float v) const {
        float x=std::clamp(u*w-.5f,0.f,float(w-1)), y=std::clamp((1-v)*h-.5f,0.f,float(h-1));
        int ix=int(x), iy=int(y), next=std::min(ix+1,w-1);
        float tx=x-ix, ty=y-iy;
        auto row=[&](int j){return rgb(pixels[j*w+ix])*(1-tx)+rgb(pixels[j*w+next])*tx;};
        return row(iy)*(1-ty)+row(std::min(iy+1,h-1))*ty;
    }

    // Blend adjacent resolutions as the camera moves toward a print.
    V filtered(float u,float v,float footprint) const {
        float lod=footprint>1 ? std::min(8.f,.5f*std::log2(footprint)) : 0.f;
        int l=int(lod);
        V ink=this[l].sample(u,v);
        return lod>l ? ink*(1-(lod-l))+this[l+1].sample(u,v)*(lod-l) : ink;
    }
};
struct PrintSet {
    const PrintImage* landscape;
    const PrintImage* chart;
    const uint32_t* dyes;
    int count;
    const PrintImage* const* rugs;
    const PrintImage* mantel[4];  // rock, marble, oak, walnut
};

inline V print_color(const PrintSet* prints,const Triangle& tri,V pos,float pixel) {
    int kind=int(tri.material);
    const auto* levels=prints ? (kind==32 ? prints->landscape : prints->chart) : nullptr;
    if(!levels) return tri.rgb;

    // Reconstruct the two grid edges from the visible triangle. The position
    // has already been perspective-corrected by the depth buffer. This also
    // follows the globe's tilted axis and the atlas page camber under edits.
    int cols=tri.normals[2].pad;
    V a=tri.vertex[0], b=tri.vertex[1], c=tri.vertex[2];
    V x=cols>0?b-a:b-c, y=cols>0?c-b:c-a;
    V normal=x.cross(y);
    float area2=normal.dot(normal);
    if(area2<1.e-28f || !cols) return tri.rgb;
    float inv=1/area2;
    float s=std::clamp((pos-a).dot(y.cross(normal))*inv,0.f,1.f);
    float t=std::clamp((pos-a).dot(normal.cross(x))*inv,0.f,1.f);
    float du=(kind==32?.90f:kind==33?1.f:.5f)/std::abs(cols);
    float dv=kind==32?1.f/std::abs(cols):kind==33?2*du:1.f;
    float u=(kind==32?.05f:kind==35?.5f:0)+(tri.normals[0].pad+s)*du;
    float v=(tri.normals[1].pad+t)*dv;

    // The world footprint gives a stable mip level when moving towards the
    // print. Blend levels so the fine type and foliage fade continuously.
    float su=du*levels->w, sv=dv*levels->h;
    float footprint=pixel*pixel*inv*std::max(su*su*y.dot(y),sv*sv*x.dot(x));
    V ink=levels->filtered(u,v,footprint);
    if(kind==32 || (kind==33 && ink.x>=ink.y)) return ink;

    // Match the blue-green sea dye and the warmer paper in room_shading.
    int id=int(tri.id);
    uint32_t dye=(prints->dyes && id>=0 && id<prints->count) ? prints->dyes[id] : 0;
    V tint=PrintImage::rgb(kind==33 ? (dye?dye:0x547b7c) : 0xdfc692);
    float weight=kind==33?.52f:.18f;
    auto mix=[&](float a,float b){return std::sqrt(a*a*(1-weight)+b*b*weight);};
    return {mix(ink.x,tint.x),mix(ink.y,tint.y),mix(ink.z,tint.z)};
}

// Surface coordinates for a single volume, including lent and stacked books.
// The width filter integrates thin foil rules as they become subpixel.
inline V binding_color(const Triangle& tri,V p,float step,bool motion) {
    using std::abs;
    auto meta=tri.normals;
    int design=meta[0].pad, dye=meta[1].pad, facet=meta[2].pad;
    V a=tri.vertex[0],b=tri.vertex[1],c=tri.vertex[2];
    V x=facet>0?b-a:b-c, z=facet>0?c-b:c-a;
    float xx=x.dot(x),zz=z.dot(z);
    if(xx<1.e-12f || zz<1.e-12f) return tri.rgb;
    float u=(abs(facet)-1+(p-a).dot(x)/xx)/3, v=(p-a).dot(z)/zz;
    float pixel=std::max(.00025f,step/std::sqrt(zz));
    if(pixel>.17f) return tri.rgb;
    auto line=[&](float y,float width){
        return std::clamp(std::min(width,.5f*(pixel+width)-abs(v-y))/pixel,0.f,1.f);
    };
    float t=abs(u-.5f);
    V base=tri.rgb;
    float ink=0;
    if(design>=3) {
        if(t<.38f && v>.663f && v<.828f)
            base=tri.rgb.x<80?V{113,54,40}:V{53,35,30};
        if(t<.458f) for(float band:{.094f,.632f,.854f,.944f}) {
            ink+=line(band,.014f);
            if(!motion) ink+=line(band-.0165f,.005f);
        }
        if(design==3) {
            if(t<.26f) ink+=line(.764f,.012f);
            if(t<.17f) ink+=line(.725f,.009f);
        } else if(t<.23f) {
            ink+=line(.792f,.005f);
            for(int i=0;i<design-3;i++) {
                float delta=abs(u-.5f-.12f*(i-.5f*(design-4)));
                if(delta<.018f) ink+=line(.734f,.066f);
                else if(delta<.047f) ink+=line(.698f,.006f)+line(.770f,.006f);
            }
        }
    } else {
        if(t<.458f) {
            ink+=line(design==1?.096f:.146f,.014f);
            ink+=line(design==1?.922f:.81f,.014f);
        }
        if(t<.2f) ink+=line(design==1?.697f:.633f,(design==1?.15f:.1f)*(1-5*t));
    }
    if(!motion && pixel<.055f) {
        float centre=design>=3?.388f:.307f;
        if(t<.074f) ink+=line(centre,.035f)+line(centre-.054f,.024f)+line(centre+.054f,.024f);
        if(abs(t-.185f)<.085f) ink+=line(centre,.02f);
    }
    V foil=dye==1?V{83,53,44}:dye==2?V{241,219,166}:V{218,170,89};
    return base+(foil-base)*std::min(1.f,ink);
}
