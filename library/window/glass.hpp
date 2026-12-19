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
    float coverage=0,lead=0,bevel=0,reflection=0,shade=1;
};
struct Point{float x,y;};
struct Mask {
    Gate g;
    vector<Surface> panes;
    explicit Mask(Gate gate):g(gate),panes(g.w*g.h){
        if(g.cabin){
            // All coordinates are local to the 880 x 752 picture window.
            // The bottom-right contour follows the chair and folded blanket.
            aperture({{6,8},{873,9},{873,498},{852,506},{838,508},{808,506},
                {783,504},{760,506},{749,512},{741,522},{735,530},{728,541},
                {725,550},{681,550},{643,553},{626,559},{620,565},{616,574},
                {613,590},{613,744},{5,744}});
        }else room();
        // The glass softens toward its lead and stone edges. Keep the
        // surrounding furniture and dark mullions untouched.
        auto copy=panes;
        for(int j=2;j<g.h-2;j++)for(int x=2;x<g.w-2;x++){
            int i=j*g.w+x;
            float sum=0;
            for(int v=-1;v<=1;v++)for(int u=-1;u<=1;u++){
                sum+=copy[i+v*g.w+u].coverage*(u==0?2:1)*(v==0?2:1);
            }
            panes[i].coverage=sum*.0625f;
            float avg=0;
            for(int v=-2;v<=2;v++)for(int u=-2;u<=2;u++)
                avg+=copy[i+v*g.w+u].coverage;
            panes[i].shade=.54f+.46f*(avg/25);
        }
        for(int y=0;y<g.h;y++)for(int x=0;x<g.w;x++){
            Surface& m=panes[y*g.w+x];
            if(m.coverage==0)continue;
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
    void line(Point a,Point b,float width,float gain){
        float dx=b.x-a.x,dy=b.y-a.y,inv=1.f/(sq(dx)+sq(dy));
        int l=max(0,int(min(a.x,b.x)-3)),r=min(g.w-1,int(max(a.x,b.x)+3));
        int start=max(0,int(min(a.y,b.y)-3)),end=min(g.h-1,int(max(a.y,b.y)+3));
        for(int y=start;y<=end;y++)for(int x=l;x<=r;x++){
            auto& m=panes[y*g.w+x];
            if(m.coverage==0)continue;
            float u=x+.5f-a.x,v=y+.5f-a.y,t=saturate((u*dx+v*dy)*inv);
            float d=sqrtf(sq(u-t*dx)+sq(v-t*dy));
            float strength=ramp(width+.56f,width-.5f,d)*gain;
            if(strength>m.lead){
                m.lead=strength;
                m.bevel=ramp(-.1f,width+.37f,(v*dx-u*dy)*sqrtf(inv));
            }
        }
    }
    void room(){
        // Three Gothic lancets and the small stained-glass openings above.
        // Coordinates relative to (1080, 0) on the 1920 x 1080 room plate.
        aperture({{39,664},{39,248},{45,248},{46,238},{39,235},{41,215},
            {46,200},{53,190},{64,182},{76,179},{70,171},{69,160},
            {74,149},{84,140},{95,135},{105,135},{104,124},{110,109},
            {120,97},{128,91},{139,101},{149,118},{153,135},{163,135},
            {173,139},{181,147},{186,157},{186,167},{179,180},{189,183},
            {197,190},{203,203},{206,215},{207,234},{207,665}});
        aperture({{236,665},{235,228},{236,209},{239,197},{246,187},{254,182},
            {265,179},{255,173},{252,161},{253,149},{259,140},{269,134},
            {278,132},{273,122},{273,112},{278,103},{287,100},{287,94},
            {295,81},{306,67},{312,62},{322,72},{333,88},{335,99},{344,102},
            {349,110},{351,119},{345,132},{356,134},{367,140},{373,149},
            {374,160},{371,170},{362,179},{374,182},{382,192},{387,205},
            {389,227},{387,665}});
        aperture({{419,665},{417,221},{419,207},{425,193},{431,185},{444,179},
            {437,168},{436,156},{440,146},{449,139},{458,135},{467,135},
            {465,127},{469,115},{476,102},{488,90},{499,98},{508,110},
            {514,125},{511,135},{522,135},{532,139},{541,147},{546,157},
            {545,169},{537,180},{551,184},{560,193},{567,207},{571,222},
            {573,235},{566,238},{567,249},{574,247},{574,665}});
        aperture({{158,72},{170,67},{184,60},{197,57},{202,63},{206,53},
            {216,50},{226,51},{236,57},{238,46},{246,36},{257,29},
            {269,28},{277,35},{280,46},{277,54},{267,59},{258,60},
            {260,69},{257,80},{250,88},{237,95},{240,108},{236,120},
            {223,149},{217,149},{211,133},{199,112},{198,104},{203,96},
            {188,95},{181,92},{171,83}});
        aperture({{345,39},{349,30},{356,27},{366,28},{377,35},{384,45},
            {386,55},{396,51},{408,51},{418,56},{421,63},{427,56},
            {439,60},{451,66},{462,72},{452,83},{440,93},{424,96},
            {427,106},{424,116},{411,137},{406,149},{402,147},{394,131},
            {385,111},{385,102},{389,96},{377,89},{369,80},{364,70},
            {368,59},{358,59},{349,53},{346,46}});
        aperture({{260,26},{284,20},{278,30},{272,28}});
        aperture({{340,21},{359,26},{352,28},{348,33}});
        // Match lead cames to their measured crossing points. Spacing varies
        // along each pane, particularly near the curved tops of the arches.
        struct Row{float center,y,pitch;};
        auto grid=[&](const vector<Row>& rows){
            for(size_t i=1;i<rows.size();i++){
                auto a=rows[i-1],b=rows[i];
                for(int j=-3;j<=3;j++)for(int sign:{-1,1}){
                    float p=j+((i-1)%2)*.5f;
                    float x=a.center+p*a.pitch;
                    float other=b.center+(p+sign*.5f)*b.pitch;
                    if(x<215&&other>225)continue;
                    if(x>223&&other<220)continue;
                    if(a.center<200&&max(x,other)>239)continue;
                    if(a.center>200&&(min(x,other)<206||max(x,other)>424))continue;
                    float gain=.94f-.33f*ramp(350,550,a.y);
                    line({x,a.y},{other,b.y},.94f,gain);
                }
            }
        };
        grid({{128,91,48},{128,122,48},{128,155,48},{127,187,48},
              {127,219,49},{127,253,50},{127,287,51},{127,324,53},
              {128,361,53},{128,401,54},{128,440,54},{128,481,54},
              {128,523,54},{128,567,55},{128,611,55},{128,656,56},{128,701,56}});
        grid({{312,120,44},{312,151,43},{312,184,44},{312,217,45},
              {312,248,45},{312,280,45},{312,314,46},{312,351,48},
              {312,387,49},{312,425,49},{312,463,50},{312,501,51},
              {312,540,51},{312,580,51},{312,620,52},{312,663,52},{312,706,52}});
        line({284,79},{312,120},.84f,.91f);line({342,77},{312,120},.84f,.91f);
        for(float side:{0.f,1.f}){
            auto detail=[&](Point a,Point b){
                if(side){a.x=465-a.x;b.x=465-b.x;}
                a.x+=80;b.x+=80;
                line(a,b,.76f,.86f);
            };
            detail({111,52},{159,102});detail({135,79},{111,108});
            detail({156,42},{175,63});detail({132,77},{165,111});
            detail({135,79},{156,52});detail({108,161},{173,78});detail({124,96},{157,145});detail({168,27},{192,59});
        }
    }
};
}
