// The draft uses the same board sizes, dye placement and room coordinates as
// the Cycles materials. Filter the narrow joints and stitches in world units
// so a camera move doesn't turn them into moving dotted lines.
#pragma once

namespace room_surface {
float unit(float f) { return std::clamp(f,0.f,1.f); }

V mix(V a,V b,float t) { return a+(b-a)*t; }

unsigned hash(unsigned seed) {
    seed ^= seed>>16;
    seed *= 0x7feb352du;
    seed ^= seed>>15;
    return seed;
}

float noise(float x,float y) {
    float ix=std::floor(x),iy=std::floor(y);
    unsigned seed=unsigned(int(ix))+unsigned(int(iy))*65537u;
    float u=x-ix,v=y-iy;
    u*=u*(3-2*u);
    v*=v*(3-2*v);
    auto row=[&](unsigned i){return (1-u)*(hash(i)&255)+u*(hash(i+1)&255);};
    return ((1-v)*row(seed)+v*row(seed+65537u))/255.f-.5f;
}

// Fraction of a pixel covered by a stripe of the given width.
float stripe(float distance,float width,float pixel) {
    return unit(std::min(width,.5f*(width+pixel)-distance)/pixel);
}

V boards(V tint,int mat,float x,float y,float pixel,bool motion) {
    bool parquet=mat==43,aged=mat==42;
    float length=parquet?.48f:aged?2.35f:1.86f;
    float width=parquet?.12f:aged?.245f:.18f;
    if(parquet && ((int(std::floor(x/length))+int(std::floor(y/length)))&1))
        std::swap(x,y);
    float row=std::floor(y/width);
    if(!parquet) x+=row*(length*.37f);
    float col=std::floor(x/length);
    float u=x-col*length,v=y-row*width;
    float edge=std::min(std::min(u,length-u),std::min(v,width-v));
    float seam=stripe(edge,aged?.005f:.0031f,pixel);
    unsigned seed=hash(unsigned(int(row))*65537u+unsigned(int(col)));
    float phase=float(seed&255)*(1.f/255);
    float bend=std::sin(3*x+6*phase);
    float grain=v*56.f+.5f*bend+41*phase;
    float figure=.145f*noise(u*2.1f,grain)/(1+pixel*42);
    if(!motion && pixel<.025f) {
        figure+=.145f*noise(u*4,grain*2.7f)/(1+pixel*114);
        figure+=.107f*noise(u*19,grain*8.5f)/(1+pixel*478);
        float latewood=std::sin(grain*5.3f+12*figure+1.6f*bend);
        figure+=.057f*latewood/(1+pixel*106);
    }
    // Board-to-board variation and darker earlywood in the aged finish.
    float dye=(aged?.61f:.68f)+.21f*phase+figure;
    return tint*(dye*(1-.67f*seam));
}

V rug(V tint,const Frame& frame,V pos,float pixel,bool motion) {
    V p=pos-frame.origin;
    float x=(p.x*frame.c+p.y*frame.s)*frame.inverse.x;
    float y=(p.y*frame.c-p.x*frame.s)*frame.inverse.y;
    pixel*=.5f*(frame.inverse.x+frame.inverse.y);
    float fibre=motion?0:noise(x*251,y*251)/(1+pixel*155);
    float tuft=motion?0:.014f*noise(x*96,y*96)/(1+pixel*88);
    float nap=.86f+.087f*noise(x*7,y*28)+.14f*fibre;
    x=std::abs(x+tuft);
    y=std::abs(y-tuft);
    constexpr V cream{235,225,206},umber{99,62,43},clay{179,96,64};
    V dye=tint;
    auto band=[&](float field,float centre,float width,V pigment) {
        dye=mix(dye,pigment,stripe(std::abs(field-centre),width,pixel));
    };
    float edge=std::min(1.375f-x,.98f-y);
    if(edge<.16f+pixel) {
        band(edge,.022f,.018f,tint*.72f);
        band(edge,.062f,.027f,cream);
        band(edge,.110f,.014f,umber);
        band(edge,.148f,.010f,umber);
    }
    float dx=std::min(x,std::abs(x-.728f));
    float diamond=dx*.866f+y*.5f;
    if(diamond<.333f+pixel) {
        band(diamond,.315f,.026f,cream);
        band(diamond,.258f,.015f,umber);
        band(diamond,.102f,.024f,clay);
        if(std::abs(diamond-.189f)<.007f+pixel) {
            float stitch=unit(.5f+(std::sin(dx*146.f)-.06f)/(146.f*pixel));
            band(diamond,.189f,.013f,mix(dye,cream,stitch));
        }
        dye=mix(dye,umber,unit(.5f+(.052f-dx-y)/pixel));
    }
    if(x<1.13f && std::abs(y-.741f)<.034f+pixel) {
        int dot=int(x/.12f+.5f);
        float d=std::abs(x-dot*.12f)+std::abs(y-.741f);
        dye=mix(dye,dot&1?clay:cream,unit(.5f+(.033f-d)/pixel));
    }
    return mix(dye,cream,.10f)*nap;
}

V flagstone(V tint,float x,float y,float pixel,bool motion) {
    // Cellular stone with jittered slab centres. Keep the two nearest
    // sites to estimate distance to the grout line.
    float wobble=.048f*(.5f+noise(12*x,12*y));
    float u=(.87f*x+wobble)*1.62f,v=(1.32f*y+wobble)*1.62f;
    int ix=int(std::floor(u)),iy=int(std::floor(v));
    float nearest=10,second=10;
    unsigned cell=0;
    for(int j=iy-1;j<=iy+1;j++) for(int i=ix-1;i<=ix+1;i++) {
        unsigned seed=hash(unsigned(i)+unsigned(j)*65537u);
        float dx=i+(seed&255)*(.66f/255)-u,dy=j+((seed>>8)&255)*(.66f/255)-v;
        float dist=dx*dx+dy*dy;
        if(dist<nearest) {
            second=nearest;
            nearest=dist;
            cell=seed;
        } else second=std::min(second,dist);
    }
    float edge=.25f*(std::sqrt(second)-std::sqrt(nearest));
    float mortar=stripe(edge,.014f,.004f+pixel);
    float value=.67f+(cell>>24)*(.28f/255)+.17f*noise(4*x,4*y);
    if(!motion) value+=.09f*noise(137*x,137*y)/(1+pixel*112);
    return mix(tint*value,V{85,77,65},mortar)*(1-.22f*mortar);
}
} // namespace room_surface

V architecturalColor(const Triangle& tri,const Frame* frames,V pos,float pixel,bool motion) {
    using namespace room_surface;
    int mat=int(tri.material);
    float x=pos.x,y=pos.y,z=pos.z;
    V tint=tri.rgb;
    pixel=std::max(.0003f,pixel);
    if(mat<44) return boards(tint,mat,x,y,pixel,motion);
    if(mat==44) {
        float vein=noise(x*1.9f+y,y*1.9f-x)+.39f*noise(x*7,y*7)+.032f;
        if(!motion) vein+=.10f*noise(x*28-y*19,y*28+x*19);
        return tint*(.965f+vein*.19f-.33f*stripe(std::abs(vein),.023f,.011f+pixel*3));
    }
    if(mat==46) return flagstone(tint,x,y,pixel,motion);
    if(mat==47 && tri.id>=0) return rug(tint,frames[int(tri.id)],pos,pixel,motion);
    if(mat==45 || (mat==48 && !motion)) {
        float cloud=noise(3*x+1.2f*z+y,3*y+3*z-x);
        if(!motion) cloud+=.57f*noise(12*x+9*z,12*y-12*z)+.68f*noise(142*x+69*z,142*y+142*z)/(1+pixel*110);
        return tint*(1+cloud*(mat==45?.24f:.047f));
    }
    return tint;
}
