#pragma once
// Included inside namespace atelier. The anchors and radii are measured
// in the camera plane, before the user's rotation, scale or perspective.

// The compass sits flat, with a 3:4 camera rise. The apparent minor axis
// is therefore 3/5 of the radius. Draw both tapered halves over the face.
inline void compass_needle(const Plate& p, const std::string& s) {
    const float t=p.phase/tau;
    float a=.81f;
    if (s=="north") {
        // Damped return to magnetic north. A turn of the case at the end
        // of the cycle resets the needle for the next swing.
        a=2.24f*(std::exp(-7*t)*std::cos(24*t)*(1-smooth((t-.63f)*8))
                 +smooth((t-.78f)/.22f));
    } else if (s=="bearing") a=p.phase;
    else if (s=="wobble")
        a=.52f+.21f*std::sin(p.phase*3)+.096f*std::sin(p.phase*7)+.04f*std::sin(p.phase*11);
    const float r=p.r, dx=r*std::sin(a), dy=-.6f*r*std::cos(a);
    for (float side : {-1.f,1.f}) {
        const Pixel tint=side<0 ? Pixel{35,45,56,255} : Pixel{192,41,26,255};
        p.line(p.x,p.y+r*.04f,p.x+side*dx,p.y+r*.04f+side*dy,r*.029f,{37,21,12,255},.44f);
        for (int k=0;k<7;k++) {
            const float f=side*k/7, g=side*(k+1)/7;
            p.line(p.x+f*dx,p.y+f*dy,p.x+g*dx,p.y+g*dy,
                   std::max(.58f,r*(.073f-.009f*k)),tint);
        }
    }
    p.spot(p.x,p.y,.107f*r,.077f*r,{70,44,16,255},1,.16f);
    p.spot(p.x,p.y-.017f*r,.088f*r,.053f*r,gold,1,.31f);
    p.spot(p.x-.018f*r,p.y-.029f*r,.033f*r,.023f*r,ivory,.9f);
}

// Fourteen walnut spokes move between a fixed axle and the turned rim.
// The belt, stand and bobbin stay visible through the moving gaps.
inline void spinner(const Plate& p, const std::string& s) {
    const float phase=p.phase;
    float angle=0;
    if (s=="spin") angle=phase*2+.076f*(1-std::cos(phase));
    if (s=="unwind") angle=-phase+.18f*std::sin(phase)-.052f*(1-std::cos(phase));
    if (s=="treadle") angle=phase-.25f*std::sin(3*phase)+.031f*(1-std::cos(phase));
    const float radius=p.r, width=std::max(.64f,.042f*radius);
    for(int k=0;k<14;k++) {
        const float a=angle+tau*k/14, dx=radius*std::cos(a), dy=radius*std::sin(a);
        const float x=p.x+.204f*dx, y=p.y+.204f*dy;
        const float end_x=p.x+.90f*dx, end_y=p.y+.90f*dy;
        p.line(x,y,end_x,end_y,width,{83,39,19,255});
        p.line(x-.22f*width,y-.29f*width,end_x-.22f*width,end_y-.29f*width,
               .57f*width,{177,106,61,255},.84f);
        for (float d : {.265f,.832f}) {
            const float mid_x=p.x+d*dx, mid_y=p.y+d*dy;
            p.spot(mid_x,mid_y,width*1.42f,width*1.42f,{69,32,18,255},.98f,.17f);
            p.spot(mid_x-.32f*width,mid_y-.32f*width,width,width,{210,138,82,255},.87f);
        }
    }
}

// Rigid wheel, photographed square to the axle. Sample in premultiplied
// alpha so the polished handles keep a clean edge on any background.
inline void turn_helm(const Plate& p, const std::string& s) {
    const float t=p.phase/tau;
    const float travel=smooth(t*2.55f)-smooth((t-.55f)/.45f);
    const float angle=s=="steer" ? -2.39f*travel : s=="helm" ? 3.29f*travel :
        .254f*std::sin(p.phase*2)+.061f*std::sin(p.phase*5);
    if(std::abs(angle)<.00001f) return;
    const float cs=std::cos(angle),sn=std::sin(angle);
    std::vector<Pixel> source(p.pixels,p.pixels+size_t(p.w)*p.h);
    for(int y=0;y<p.h;y++) {
        const float dy=y+.5f-p.y;
        for(int x=0;x<p.w;x++) {
            const float dx=x+.5f-p.x;
            float u=p.x-.5f+cs*dx+sn*dy, v=p.y-.5f-sn*dx+cs*dy;
            int a=int(std::floor(u)),b=int(std::floor(v));
            float red=0,green=0,blue=0,alpha=0;
            for(int j=std::max(b,0);j<=std::min(b+1,p.h-1);j++) {
                for(int i=std::max(a,0);i<=std::min(a+1,p.w-1);i++) {
                    const auto& c=source[j*p.w+i];
                    const float weight=c.a*(1-std::abs(i-u))*(1-std::abs(j-v));
                    red+=weight*c.r;green+=weight*c.g;blue+=weight*c.b;alpha+=weight;
                }
            }
            p.at(x,y)=alpha>.01f ? Pixel{byte(red/alpha),byte(green/alpha),byte(blue/alpha),byte(alpha)} : Pixel{};
        }
    }
}

// Only the front of the played key travels appreciably. Its rear pivots
// under the fallboard. Darken the receding ivory and keep black keys fixed.
inline void piano(const Plate& p, const std::string& s) {
    const float key=p.r/21;
    // Strike slightly before the beat so the key is down on the beat.
    const int length=s=="scale" ? 24 : s=="chord" ? 8 : 16;
    const float beats=std::fmod(p.phase/tau*length+.16f,float(length));
    const int n=int(beats);
    const float t=fract(beats);
    auto play=[&](int k,float pressure) {
        if (pressure<.005f || k<0 || k>=42) return;
        const float x=p.x+(k-20.5f)*key;
        const int lo=p.left(x-.5f*key),hi=p.left(x+.5f*key);
        const float travel=pressure*key*.61f;
        for(int i=lo;i<hi;i++) {
            for(int y=p.top(p.y+2.32f*key);y>=p.top(p.y-2.49f*key);y--) {
                if(y>=p.h) continue;
                const float depth=smooth((y+.5f-p.y+2.52f*key)/(2.51f*key));
                const float src=std::max(0.f,y-travel*depth);
                const int b=int(src);
                const Pixel above=p.at(i,b),below=p.at(i,std::min(b+1,p.h-1));
                const auto& old=p.at(i,y);
                if(old.r<84 && y<p.y-.41f*key) continue;
                const float f=src-b, shade=1-pressure*(.35f-.22f*depth);
                auto mix=[&](uint8_t a,uint8_t b) {return byte((a+(b-a)*f)*shade);};
                p.at(i,y)={mix(above.r,below.r),mix(above.g,below.g),mix(above.b,below.b),old.a};
            }
        }
    };
    const float pressure=smooth(t*7)*(1-smooth((t-.64f)*2.78f));
    if(s=="chord") {
        constexpr int roots[]={13,16,11,15,12,14,15,13};
        const int root=roots[n%8];
        for(int off : {-7,0,2,4,7}) play(root+off,pressure);
    } else if(s=="arpeggio") {
        constexpr int pattern[]={0,2,4,7,9,11,14,11};
        play(11+pattern[n%8]+(n>=8 ? 3 : 0),pressure);
        play(6+4*((n/4)%2),smooth(fract(beats/4)*10)*(1-smooth((fract(beats/4)-.72f)*3.58f)));
    } else play(14+(n<12 ? n : 24-n),pressure);
}

inline void kinetic(const Plate& p, const std::string& s) {
    if(s=="north" || s=="bearing" || s=="wobble" || s=="compass_stop") compass_needle(p,s);
    else if(s=="spin" || s=="treadle" || s=="unwind" || s=="spindle_stop") spinner(p,s);
    else if(s=="steer" || s=="helm" || s=="driftwood") turn_helm(p,s);
    else if(s=="arpeggio" || s=="chord" || s=="scale") piano(p,s);
}

// The radio dial has twelve intervals spanning 0.92 pi. Move the dial
// pointer from the fixed spindle, with a small overshoot on each long turn.
inline void tuning(const Plate& p, bool moving=true) {
    float station=4;
    if(moving) {
        const float t=p.phase/tau;
        auto turn=[t](float start,float span) {return smooth((t-start)/span);};
        station+=5.18f*turn(0,.21f)-.18f*turn(.21f,.049f)
                +1.27f*turn(.32f,.103f)-8.46f*turn(.46f,.234f)
                +.19f*turn(.694f,.043f)+2.f*turn(.82f,.18f);
        const float signal=std::exp(-sq((station-9)*2.1f));
        p.light(p.x,p.y-.14f*p.r,1.32f*p.r,.94f+.59f*signal);
    }
    // Project the rotating hand through the same 0.235 rad camera angle
    // and 0.165 rise used to photograph the bezel, tick marks and pin.
    const float a=(station-6)*(.46f*tau/12);
    const float r=p.r, x=p.x, y=p.y+.1085f*r;
    const float dx=.895f*r*std::sin(a), dz=.895f*r*std::cos(a);
    const float tipX=x+.97251f*dx, tipY=y+.0379f*dx-.98666f*dz;
    const float w=std::max(.56f,.029f*r);
    p.line(x+w,y+w,tipX+w,tipY+w,w,{56,32,19,255},.53f);
    p.line(x,y,tipX,tipY,w,{152,32,14,255});
    p.line(x-w*.3f,y,tipX-w*.3f,tipY,w*.35f,{255,101,54,255},.84f);
    p.spot(x,y,.092f*r,.092f*r,{40,32,25,255},1,.18f);
    p.spot(x-.018f*r,y-.023f*r,.051f*r,.046f*r,gold,.88f);
}
