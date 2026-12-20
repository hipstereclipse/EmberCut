// Directions are unit vectors in the fixed room frame. Rotate only the
// celestial sphere. Terrain, atmospheric haze and weather remain local.
struct Firmament {
    float day,variant,count,brightness;
    V zenith,horizon,raX,raY,pole;
    float lightX,lightZ;
    struct Body { V axis; float radius; V color; } bodies[3];
    const float* stars;

    static float sat(float x) {return std::clamp(x,0.f,1.f);}
    static float ease(float x) {x=sat(x); return x*x*(3-2*x);}
    static V mix(V a,V b,float t) {return a*(1-t)+b*t;}
    static float fractal(V q) {
        // Five octaves in 3D so fine structure crosses the RA seam cleanly.
        return .47f*skyMist(q)+.25f*skyMist(q*2.13f)+.15f*skyMist(q*4.7f)
              +.09f*skyMist(q*9.6f)+.04f*skyMist(q*21.7f);
    }
    V catalog(V q) const {
        if(!stars || !brightness) return {};
        float x=std::atan2(q.y,q.x)*651.898647f+4095.5f;
        float y=std::clamp(1023.5f-651.898647f*std::asin(std::clamp(q.z,-1.f,1.f)),0.f,2047.f);
        int i=int(x),j=int(y);
        auto row=[&](int v){
            auto tap=[&](int u) {
                auto p=stars+3*(v*4096+(u&4095));
                return V{p[0],p[1],p[2]};
            };
            return mix(tap(i),tap(i+1),x-i);
        };
        return mix(row(j),row(std::min(j+1,2047)),y-j)*brightness;
    }
    V night(V d,V base,float pixel) const {
        V q{raX.dot(d),raY.dot(d),pole.dot(d)};
        // The Galactic plane is perpendicular to the J2000 north Galactic pole.
        float b=q.dot({-.867666f,-.198076f,.455984f});
        bool alien=variant!=0;
        float width=alien?.39f:.22f;
        float band=1/(1+square(b/width));
        float dust=fractal(q*9.f);
        float ripple=fractal(q*37.f+V{dust,dust,dust}*2.8f);
        float glow=band*sat(1.8f*dust+1.3f*ripple-1.05f);
        glow*=1-.78f/(1+square((b+.18f*(ripple-.48f))/.045f));
        V gas=alien ? mix(variant==1?V{.39f,.045f,.19f}:V{.018f,.25f,.23f},
                           V{.052f,.065f,.48f},ease(dust*4-1.6f)) : V{.048f,.05f,.058f};
        V points=catalog(q);
        // Integrate a larger footprint in the small navigation and gallery views.
        if(pixel>.0024f && stars && brightness) {
            float r=std::min(.002f,pixel*.31f);
            V a=V{-q.y,q.x,0}.unit()*r, c=q.cross(a);
            points=points*.32f+(catalog((q+a).unit())+catalog((q-a).unit())+
                               catalog((q+c).unit())+catalog((q-c).unit()))*.17f;
        }
        float visibility=.25f+.75f*ease((d.z+.08f)*4);
        return base+(points+gas*(glow*brightness))*visibility;
    }
    V disc(V color,V d,const Body& body,float pixel,bool ring) const {
        float facing=d.dot(body.axis);
        if(facing<.6f) return color;
        float r=body.radius;
        V delta=d-body.axis;
        float dist=std::sqrt(delta.dot(delta)), edge=std::max(pixel,.00004f);
        float discAlpha=sat(.5f+(r-dist)/edge)*std::min(1.f,2*r/edge);
        float offset=std::max(0.f,dist-r);
        float glow=ease((facing-.6f)*4);
        if(day) {
            // Broad forward scattering and a hotter inner aureole.
            color=color+body.color*glow*(.42f/(1+square(offset/(.048f+r)))+
                        2.1f/(1+square(offset/(.005f+r*.21f))));
            if(discAlpha>0) {
                float limb=std::sqrt(sat(1-square(dist/r)));
                color=mix(color,body.color*(3.5f+6*limb),discAlpha);
            }
            return color;
        }
        color=color+body.color*glow*(.105f/(1+square(offset/(r+.015f))));
        if(dist>r*(ring?2.6f:1.f)+edge) return color;
        V tangent=body.axis.cross(pole);
        V right=tangent.dot(tangent)<1.e-8f ? raX : tangent.unit(),up=right.cross(body.axis);
        float x=delta.dot(right)/r, y=delta.dot(up)/r;
        float u=.94f*x+.342f*y, v=.94f*y-.342f*x;
        if(discAlpha>0) {
            float z=std::sqrt(sat(1-x*x-y*y));
            float lit=sat(x*lightX+z*lightZ);
            V surface={u,v,z};
            float detail=fractal(surface*6.f);
            float albedo=.53f+.66f*ease((detail-.36f)*4.f);
            if(ring) {
                float latitude=v+.031f*detail+.014f*std::sin(9*u);
                albedo*=.92f+.12f*std::sin(46*latitude)+.17f*std::sin(23*latitude)
                         +.052f*std::cos(151*latitude);
            }
            V bodyColor=body.color*((.014f+lit*1.4f)*albedo);
            color=mix(color,bodyColor,discAlpha);
        }
        if(ring && (v<0 || dist>r)) {
            float radius=std::sqrt(u*u+square(v/.27f));
            float t=ease((radius-1.27f)*30)*ease((2.47f-radius)*40);
            t*=ease(std::abs(radius-1.93f)*42-1)*(.53f+.18f*std::sin(121*radius)
                                                  +.17f*std::sin(29*radius));
            color=mix(color,mix(body.color,V{1,1,1},.24f)*.72f,t);
        }
        return color;
    }
    V render(V d,V land,float coverage,float pixel) const {
        if(count==0) return land;
        if(coverage<=0) return land;
        float altitude=sat(d.z);
        float haze=std::exp(-altitude*(day?4.3f:6.7f));
        V color=mix(zenith,horizon,haze);
        if(day) {
            V p={d.x,d.y,d.z*4.4f};
            float veil=ease((fractal(p*4.2f)-.47f)*4);
            V light=mix(horizon,bodies[0].color,.55f);
            V cloud=mix(mix(color,light,.62f),V{1,.99f,.97f},.24f);
            color=mix(color,cloud,veil*.54f);
        } else color=night(d,color,pixel);
        for(int i=std::min(3,int(count))-1;i>=0;--i)
            color=disc(color,d,bodies[i],pixel,i==0 && variant==2);
        return mix(land,color,coverage);
    }
};
