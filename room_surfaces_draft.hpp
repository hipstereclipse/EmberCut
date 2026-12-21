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

// room_view.prototype encodes the two sRGB dyes as whole and fractional
// channels. The material fraction selects the pattern and the pile.
struct RugEdge {
    float x,y,dx,dy,inverse;
    bool fringe;
    float distance2(float u,float v) const {
        float a=u-x,b=v-y,t=unit((a*dx+b*dy)*inverse);
        a-=t*dx; b-=t*dy;
        return a*a+b*b;
    }
};
using RugCuts = std::vector<std::vector<RugEdge>>;

// Use the original lozenge coordinates for Berber, physical metres for repeats.
void addCut(const Triangle& tri,const Frame& frame,std::vector<RugEdge>& cuts) {
    int code=int((tri.material-47)*128);
    bool berber=((code>>2)&7)==0;
    auto local=[&](V p) {
        p=p-frame.origin;
        return V{(p.x*frame.c+p.y*frame.s)*(berber?frame.inverse.x:1.f),
                 (p.y*frame.c-p.x*frame.s)*(berber?frame.inverse.y:1.f),0};
    };
    V a=local(tri.vertex[0]),d=local(tri.vertex[1])-a;
    cuts.push_back({a.x,a.y,d.x,d.y,1.f/std::max(1.e-16f,d.dot(d)),
                    (code&1) && std::abs(d.y)>=std::abs(d.x)});
}

V rug(V dyes,int style,const Frame& frame,V pos,float pixel,bool motion,
      const PrintImage* levels,const std::vector<RugEdge>& cuts,V& normal,bool finish=true) {
    const int pattern=style&7,fibre=style>>3;
    V tint{std::floor(dyes.x),std::floor(dyes.y),std::floor(dyes.z)};
    V trim=(dyes-tint)*256;
    V p=pos-frame.origin;
    float u=p.x*frame.c+p.y*frame.s;
    float v=p.y*frame.c-p.x*frame.s;
    float knots=motion?0:noise(u*96,v*96)/(1+pixel*88);
    float yarn=motion?0:noise(u*251,v*251)/(1+pixel*155);
    float nap=.86f+.087f*noise(u*7,v*28)+.14f*yarn;
    if(fibre==1) { // flatweave
        float thread=std::sin(1970*u)*std::sin(1740*v)/(1+680*pixel);
        nap=.94f+.1f*noise(u*5,v*74)+.13f*thread;
    } else if(fibre==2) { // silk
        nap=.81f+.17f*noise(u*24,v*3)+.08f*yarn;
    } else if(fibre==3) { // looped pile
        nap=.92f+.53f*knots+.18f*yarn+.12f*noise(u*17,v*17);
    }
    const float originalU=u,originalV=v,spacing=pixel;
    const float signedU=u+.014f*knots,signedV=v-.014f*knots;
    u=std::abs(signedU);
    v=std::abs(signedV);
    float x=u*frame.inverse.x, y=v*frame.inverse.y;
    constexpr V cream{235,225,206},umber{99,62,43},clay{179,96,64};
    V dye=tint;
    auto band=[&](float field,float centre,float width,V pigment) {
        dye=mix(dye,pigment,stripe(std::abs(field-centre),width,pixel));
    };
    // The original three lozenges fit the whole field. New repeats stay at
    // a constant physical pitch even on a long runner or narrow bedside mat.
    float edge=std::min(1.375f/frame.inverse.x-u,.98f/frame.inverse.y-v);
    if(pattern==0) {
        pixel*=.5f*(frame.inverse.x+frame.inverse.y);
        edge=std::min(1.375f-x,.98f-y);
    }
    bool fringe=false,vertical=false;
    if(!cuts.empty()) {
        float a=pattern?signedU:signedU*frame.inverse.x;
        float b=pattern?signedV:signedV*frame.inverse.y;
        float nearest=1.e8f;
        for(const auto& segment:cuts) {
            float d=segment.distance2(a,b);
            if(d<nearest) {
                nearest=d;
                fringe=segment.fringe;
                vertical=std::abs(segment.dy)>=std::abs(segment.dx);
            }
        }
        edge=std::sqrt(nearest);
        if(fringe) edge-=.037f;
    }
    // Bindings follow the rolled mesh in model coordinates, but each wrap
    // and tuft is measured in metres, even on a stretched runner.
    float dx=1.375f-std::abs(originalU*frame.inverse.x), dy=.98f-std::abs(originalV*frame.inverse.y);
    float hem=std::min(dx,dy), width=spacing*(dx<dy ? frame.inverse.x : frame.inverse.y);
    if(cuts.empty()) vertical=dx<dy;
    else { hem=edge; width=pixel; }
    float relief=1/(1+spacing*spacing*290000);
    float du=0,dv=0;
    if(finish && !motion && spacing<.014f) {
        float thread=noise(613*originalU+67*originalV,453*originalV-89*originalU);
        float tuft=noise(originalU*209+yarn,originalV*139);
        float loft=fibre==2?.42f:fibre==1?.62f:fibre==3?1.24f:1.f;
        float weave=std::sin(1550*originalU+3*knots)*std::sin(1730*originalV+2*yarn);
        nap+=loft*((.47f*thread+.12f*weave)*relief+.26f*tuft/(1+spacing*130));
        du=loft*relief*(.52f*thread+.18f*knots);
        dv=loft*relief*(.40f*yarn+.28f*tuft);
    }
    if(finish && hem>=0 && hem<.024f+width) {
        float cord=unit(.5f+(.012f-hem)/width);
        float seam=stripe(std::abs(hem-.0135f),.0034f,width);
        float along=vertical?originalV:originalU;
        float turn=1610*(along+.24f*hem+.18f*p.z)+.75f*knots;
        float wrap=motion?0:relief*std::sin(turn);
        nap*=1-.32f*seam+cord*(.23f*wrap-.09f);
        if(vertical) dv+=.46f*cord*wrap;
        else du+=.46f*cord*wrap;
    }
    if(finish && !motion && spacing<.014f)
        normal=(normal+V{du*frame.c-dv*frame.s,du*frame.s+dv*frame.c,0}).unit();
    if(levels) {
        // Texture coordinates match the complete local cloth bounds in Cycles.
        float sx=frame.inverse.x/(cuts.empty()?2.75f:2.85f), sy=frame.inverse.y/1.96f;
        float step=pixel*std::max(levels->w*sx,levels->h*sy);
        V ink=levels->filtered(.5f+originalU*sx,.5f+originalV*sy,step*step);
        if(fringe && edge<0) return trim*(nap*(.83f+.16f*std::sin(v*493.f+knots)/(1+pixel*100)));
        return V{ink.x*tint.x,ink.y*tint.y,ink.z*tint.z}*(nap/255.f);
    }
    if(pattern!=5 && edge<.16f+pixel) {
        band(edge,.022f,.018f,tint*.72f);
        band(edge,.062f,.027f,trim);
        band(edge,.110f,.014f,pattern==0?umber:trim);
        band(edge,.148f,.010f,tint*.53f);
    }
    if(pattern==0 && (cuts.empty() || edge>.15f)) {
        float dx=std::min(x,std::abs(x-.728f));
        float diamond=dx*.866f+y*.5f;
        if(diamond<.333f+pixel) {
            band(diamond,.315f,.026f,trim);
            band(diamond,.258f,.015f,umber);
            band(diamond,.102f,.024f,clay);
            if(std::abs(diamond-.189f)<.007f+pixel) {
                float stitch=unit(.5f+(std::sin(dx*146.f)-.06f)/(146.f*pixel));
                band(diamond,.189f,.013f,mix(dye,trim,stitch));
            }
            dye=mix(dye,umber,unit(.5f+(.052f-dx-y)/pixel));
        }
        if(x<1.13f && std::abs(y-.741f)<.034f+pixel) {
            int dot=int(x/.12f+.5f);
            float d=std::abs(x-dot*.12f)+std::abs(y-.741f);
            dye=mix(dye,dot&1?clay:trim,unit(.5f+(.033f-d)/pixel));
        }
    } else if(edge>.15f && pattern==1) {
        float a=std::abs(std::remainder(u,.57f));
        float b=std::abs(std::remainder(v,.41f));
        float diamond=a+.285f/.205f*b;
        dye=mix(dye,tint*.65f,unit(.5f+(.231f-diamond)/pixel));
        band(diamond,.228f,.039f,trim);
        band(diamond,.139f,.019f,clay);
        band(diamond,.068f,.06f,trim);
        band(b,.0f,.01f,trim);
    } else if(edge>.15f && pattern==2) {
        float a=std::abs(std::remainder(u+v,.38f));
        float b=std::abs(std::remainder(u-v,.38f));
        band(std::min(a,b),.024f,.012f,trim);
        dye=mix(dye,trim,unit(.5f+(.06f-a-b)/pixel));
    } else if(edge>.15f && pattern==3) {
        float x=std::abs(std::remainder(u,.23f));
        band(x,0,.037f,trim);
        band(x,.045f,.007f,trim);
    }
    if(fringe && edge<0) {
        float strand=.83f+.16f*std::sin(v*493.f+knots)/(1+pixel*100);
        dye=trim*strand;
    }
    return mix(dye,cream,fibre==2?.05f:.10f)*nap;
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

V architecturalColor(const Triangle& tri,const Frame* frames,V pos,float pixel,bool motion,
                     const PrintSet* prints,const room_surface::RugCuts& cuts,V& normal) {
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
    if(mat==47 && tri.id>=0 && tri.id<cuts.size()) {
        int id=int(tri.id);
        auto levels=prints && prints->rugs && id<prints->count ? prints->rugs[id] : nullptr;
        return rug(tint,int((tri.material-47)*32),frames[id],pos,pixel,motion,levels,cuts[id],normal);
    }
    if(mat==45 || (mat==48 && !motion)) {
        float cloud=noise(3*x+1.2f*z+y,3*y+3*z-x);
        if(!motion) cloud+=.57f*noise(12*x+9*z,12*y-12*z)+.68f*noise(142*x+69*z,142*y+142*z)/(1+pixel*110);
        return tint*(1+cloud*(mat==45?.24f:.047f));
    }
    return tint;
}
