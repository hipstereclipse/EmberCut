#pragma once
#include "media.hpp"
namespace glass {
constexpr float tau=6.283185307179586f;
inline float sq(float a){return a*a;}
inline float mix(float a,float b,float u){return a+(b-a)*u;}
inline float saturate(float a){return clamp(a,0.f,1.f);}
inline float ramp(float a,float b,float x){float t=saturate((x-a)/(b-a));return t*t*(3-2*t);}
inline float phase(float x){return x-floorf(x);}
inline float sine(float x){return sinf(tau*x);}
inline float cosine(float x){return cosf(tau*x);}
struct Color {
    float r=0,g=0,b=0;
    Color operator+(Color c)const{return {r+c.r,g+c.g,b+c.b};}
    Color operator-(Color c)const{return {r-c.r,g-c.g,b-c.b};}
    Color operator*(float a)const{return {r*a,g*a,b*a};}
    Color operator*(Color a)const{return {r*a.r,g*a.g,b*a.b};}
    float luma() const{return .23f*r+.68f*g+.09f*b;}
};
inline Color color(RGB c){return {float(c.r),float(c.g),float(c.b)};}
inline Color mix(Color a,Color b,float u){return a+(b-a)*u;}
inline RGB bytes(Color c){
    return {(unsigned char)clamp(c.r+.5f,0.f,255.f),(unsigned char)clamp(c.g+.5f,0.f,255.f),
            (unsigned char)clamp(c.b+.5f,0.f,255.f)};
}
struct Surface{
    float coverage=0,lead=0,bevel=0,reflection=0,shade=1,rim=0;

    Color composite(Color room,Color view,const Buffer& outside,Gate g,int x,int y)const{
        // Reflect broad areas of the new view in the original blue highlights
        // and the bevel of the lead. Sample before rain and snow to avoid
        // making individual drops and flakes flash on the trim.
        Color pane=view*shade+Color{10.7f,6.3f,3.4f}*reflection;
        if(rim>0 || lead>0){
            auto sample=[&](int u,int v){
                return color(outside[clamp(v,0,g.h-1)*g.w+clamp(u,0,g.w-1)]);
            };
            Color light=(sample(x-4,y)+sample(x+4,y)+sample(x,y-4)+sample(x,y+4))*.25f;
            float cold=ramp(5,35,room.b-room.r);
            Color reflected=(Color{66,64,64}+light*.65f)*(room.luma()/(128+.35f*light.luma()));
            room=mix(room,reflected,rim*cold);
            Color metal=Color{15,14,16}+Color{18,20,22}*bevel+light*(.025f+.11f*bevel);
            pane=mix(pane,metal,lead);
        }
        return mix(room,pane,coverage);
    }
};
struct Point{float x,y;};
struct Mask {
    Gate g;
    vector<Surface> panes;
    // The chamber photo already has lead in the upper left and middle
    // lancets. Use the dark strokes in that photo for weather occlusion.
    // Reapplying the replacement grid doubles the slightly irregular lines.
    float originalLead(const Buffer& room,int i,int x,int y)const{
        if(g.cabin || x>=415 || y<4 || y>=455)return 0;
        float sky=max(min(room[i-4].b,room[i+4].b),
                      min(room[i-4*W].b,room[i+4*W].b));
        return ramp(.15f,.78f,(sky-room[i].b)/max(sky,40.f))*ramp(455,335,y);
    }
    explicit Mask(Gate gate):g(gate),panes(g.w*g.h){
        if(g.cabin){
            // All coordinates are local to the 880 x 752 picture window.
            // The bottom-right contour follows the chair and folded blanket.
            aperture({{6,8},{873,9.5f},{873,501},{864,506},{849,504},{841,505},
                {831,508.5f},{821,506.5f},{791,507},{778,504},{766,504},
                {757,506},{748,510},{741,517},{731,533},{724,550},{683,550},
                {658,551},{643,554},{632,557},{623,562},{620,566},{616,578},
                {614,590},{613.5f,610},{613.5f,743},{5,743}});
        }else room();
        // Measure the open area around each pixel once. The matte needs a
        // much narrower feather than the shadow of the recessed frame.
        int stride=g.w+1;
        vector<int> integral(stride*(g.h+1));
        for(int y=0;y<g.h;y++){
            int row=0;
            for(int x=0;x<g.w;x++){
                row+=int(255*panes[y*g.w+x].coverage+.5f);
                integral[(y+1)*stride+x+1]=row+integral[y*stride+x+1];
            }
        }
        auto open=[&](int x,int y,int radius){
            int l=max(0,x-radius),r=min(g.w,x+radius+1);
            int t=max(0,y-radius),b=min(g.h,y+radius+1);
            int sum=integral[b*stride+r]-integral[b*stride+l]
                   -integral[t*stride+r]+integral[t*stride+l];
            return sum/(255.f*(r-l)*(b-t));
        };
        for(int y=0;y<g.h;y++)for(int x=0;x<g.w;x++){
            Surface& m=panes[y*g.w+x];
            // The chamber has a broad stone bevel below the lancets.
            float light=open(x,y,g.cabin?8:16);
            if(light==0)continue;
            float exposure=open(x,y,8);
            m.rim=ramp(0,.22f,light)*ramp(1,.55f,exposure);
            float local=open(x,y,1);
            m.coverage=mix(m.coverage,local,.58f);
            if(m.coverage==0)continue;
            m.shade=1-.35f*(1-local)-.19f*(1-ramp(.3f,1,exposure));
            float u=float(x)/g.w,v=float(y)/g.h;
            float glint=expf(-sq((u-.119f-.013f*v)*16))+ .55f*expf(-sq((u-.914f+.011f*v)*27));
            m.reflection=(.4f+.6f*v)*(.28f+.53f*glint+.16f*sine(1.9f*v+.61f*u));
            m.shade*=1-.052f*(sq(u-.5f)+sq(v-.54f));
        }
    }
    // Subpixel scan conversion of the traced glass edges. Rendering to
    // coverage avoids a hard pixel boundary along the carved stone.
    void aperture(const vector<Point>& polygon){
        int n=int(polygon.size());
        vector<float> cuts(n);
        for(int j=0;j<g.h*4;j++){
            float y=(j+.5f)*.25f;
            int count=0;
            for(int i=0;i<n;i++){
                Point a=polygon[i],b=polygon[(i+1)%n];
                if((a.y>y)==(b.y>y))continue;
                cuts[count++]=mix(a.x,b.x,(y-a.y)/(b.y-a.y));
            }
            sort(cuts.begin(),cuts.begin()+count);
            for(int k=0;k+1<count;k+=2){
                float a=cuts[k],b=cuts[k+1];
                for(int x=max(0,int(a));x<min(g.w,int(ceilf(b)));x++){
                    auto& m=panes[(j/4)*g.w+x];
                    m.coverage=saturate(m.coverage+.25f*(min(b,x+1.f)-max(a,float(x))));
                }
            }
        }
    }
    void line(Point a,Point b,float width,float gain,int left=0,int right=W){
        float dx=b.x-a.x,dy=b.y-a.y,inv=1.f/(sq(dx)+sq(dy));
        int l=max(left,int(min(a.x,b.x)-3)),r=min(min(right,g.w)-1,int(max(a.x,b.x)+3));
        int start=max(0,int(min(a.y,b.y)-3)),end=min(g.h-1,int(max(a.y,b.y)+3));
        for(int y=start;y<=end;y++)for(int x=l;x<=r;x++){
            auto& m=panes[y*g.w+x];
            if(m.coverage==0)continue;
            float u=x+.5f-a.x,v=y+.5f-a.y,t=saturate((u*dx+v*dy)*inv);
            float d=sqrtf(sq(u-t*dx)+sq(v-t*dy));
            float strength=ramp(width+.94f,width-.72f,d)*gain;
            if(strength>m.lead){
                m.lead=strength;
                m.bevel=ramp(-width,width,(v*dx-u*dy)*sqrtf(inv));
            }
        }
    }
    void room(){
        // Three Gothic lancets and the small stained-glass openings above.
        // Coordinates relative to (1080, 0) on the 1920 x 1080 room plate.
        aperture({{39.5f,662.5f},{39.5f,250},{44,251},{46,246},{46,238},
            {40,235},{42,218},{46,206},{52,196},{61,186},{69,182},{76,179},
            {71,173},{68,166},{68,158},{73,149},{82,141},{94,136},{105,135},
            {104,124},{106,115},{113,106},{127.5f,91},{140,103},{149,113},
            {153,127},{153,135},{164,136},{174,140},{182,149},{186,158},
            {185,169},{178,180},{189,184},{197,192},{203,204},{206,218},
            {206.3f,662.5f}});
        aperture({{236.8f,662.5f},{236,228},{238,209},{243,196},{251,185},
            {264,179},{256,172},{252,163},{253,152},{259,141},{269,134},
            {278,132},{273,122},{273,112},{279,103},{289,100},{288,93},
            {293,82},{306,68},{312,62},{322,73},{333,89},{335,101},{344,103},
            {349,111},{351,121},{345,132},{356,136},{366,143},{372,154},
            {373,164},{370,172},{362,179},{374,186},{382,199},{387,215},
            {387.2f,662.5f}});
        aperture({{419,662.5f},{418,221},{420,206},{426,191},{435,183},{444,179},
            {437,167},{436,156},{440,146},{449,139},{458,136},{467,135},
            {465,126},{469,113},{476,102},{488,90},{499,100},{508,112},
            {513,125},{511,135},{522,136},{532,141},{541,149},{546,158},
            {545,169},{537,180},{549,184},{559,194},{566,207},{570,222},
            {572,235},{566,238},{566,246},{569,251},{573,250},{573.7f,662.5f}});
        // Clip the lead to each lancet, not to the ends of the segments.
        // Draw the upper openings afterwards so no grid leaks into them.
        struct Row{float center,y,pitch;};
        auto grid=[&](const vector<Row>& rows,int left,int right){
            for(size_t i=1;i<rows.size();i++){
                auto a=rows[i-1],b=rows[i];
                for(int j=-3;j<=3;j++)for(int sign:{-1,1}){
                    float p=j+((i-1)%2)*.5f;
                    float x=a.center+p*a.pitch;
                    float other=b.center+(p+sign*.5f)*b.pitch;
                    float gain=.97f-.11f*ramp(350,600,a.y);
                    line({x,a.y},{other,b.y},.96f,gain,left,right);
                }
            }
        };
        grid({{128,91,48},{128,122,48},{128,155,48},{127,187,48},
              {127,219,49},{127,253,50},{127,287,51},{127,324,53},
              {128,361,53},{128,401,54},{128,440,54},{128,481,54},
              {128,523,54},{128,567,55},{128,611,55},{128,656,56},{128,701,56}},0,220);
        grid({{312,120,44},{312,151,43},{312,184,44},{312,217,45},
              {312,248,45},{312,280,45},{312,314,46},{312,351,48},
              {312,387,49},{312,425,49},{312,463,50},{312,501,51},
              {312,540,51},{312,580,51},{312,620,52},{312,663,52},{312,706,52}},220,402);
        line({284,79},{312,120},.84f,.91f);line({342,77},{312,120},.84f,.91f);

        aperture({{158,72},{170,67},{184,60},{196,56},{202,62},{206,54},
            {214,50},{225,51},{236,57},{236,46},{246,35},{255,29},
            {265,29},{275,38},{279,46},{276,54},{267,59},{257,60},
            {260,69},{257,80},{249,89},{232,96},{239,106},{236,118},
            {222,149},{219,149},{210,130},{199,112},{198,104},{203,96},
            {188,95},{181,92},{171,83}});
        aperture({{346,39},{349,31},{357,27},{366,29},{377,36},{384,47},
            {385,56},{397,52},{409,51},{418,56},{421,63},{427,56},
            {439,60},{451,66},{462,72},{452,83},{440,93},{421,96},
            {426,106},{423,116},{411,137},{406,149},{403,147},{394,131},
            {385,111},{385,102},{390,96},{377,89},{369,80},{364,70},
            {369,60},{357,59},{349,53},{346,46}});
        aperture({{261,26},{285,20},{278,32},{272,30}});
        aperture({{339,20},{356,26},{348,32}});
        for(float side:{0.f,1.f}){
            auto detail=[&](Point a,Point b){
                if(side){a.x=625-a.x;b.x=625-b.x;}
                line(a,b,.76f,.86f);
            };
            detail({190,49},{242,106});
            detail({192,106},{234,52});
            detail({230,36},{260,67});
            detail({257,23},{285,47});
        }
    }
};
}
