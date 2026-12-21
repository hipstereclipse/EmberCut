#pragma once
#include "weather_scene.hpp"

// Coordinates in the 1672 x 941 reference plates. The bath and cup effects
// share the clock, seed and working colour space of the outdoor animation.
namespace scenery::estate {
using namespace air;

struct Bath {
    int finish, tint, style;
    float steam, reflection;
};

struct Span { float x, back, front; };
struct Profile {
    const Span *points;
    int count;
    template<int N> constexpr Profile(const Span (&s)[N]):points(s),count(N) {}
    float left() const { return points[0].x; }
    float right() const { return points[count-1].x; }
    Span at(float x) const {
        int k=1;
        while(k<count-1 && x>points[k].x) ++k;
        auto a=points[k-1], b=points[k];
        float u=std::clamp((x-a.x)/(b.x-a.x),0.f,1.f);
        return {x,mix(a.back,b.back,u),mix(a.front,b.front,u)};
    }
};

// Trace the waterline separately from the apron. Keep the porcelain lips,
// the claw feet, the wooden step, and the pedestal outside the finish mask.
inline constexpr Span comoWater[]={
    {380,561,561},{404,550,565},{456,539,572},{526,530,578},{620,523,583},
    {725,519,586},{829,518,587},{975,519,586},{1080,524,582},{1150,530,578},
    {1211,540,572},{1252,550,566},{1275,560,560}};
inline constexpr Span comoBody[]={
    {325,590,590},{336,596,661},{355,601,716},{384,606,765},{425,611,807},
    {460,614,821},{535,619,834},{640,624,841},{800,627,845},{950,626,844},
    {1100,621,838},{1184,616,830},{1224,612,812},{1261,607,767},{1290,602,716},
    {1314,597,657},{1330,589,589}};
inline constexpr Span alpsWater[]={
    {518,544,544},{569,539,554},{628,534,562},{699,529,570},{797,524,575},
    {916,518,572},{994,516,565},{1060,517,556},{1120,520,543},{1155,527,527}};
inline constexpr Span alpsBody[]={
    {395,519,519},{421,530,600},{455,539,684},{482,546,739},{506,551,775},
    {529,556,789},{565,563,797},{617,572,801},{682,579,798},{757,582,790},
    {862,582,776},{980,574,757},{1084,559,740},{1116,553,727},{1144,545,680},
    {1170,536,613},{1200,521,521}};
inline constexpr Span surWater[]={
    {415,631,631},{451,619,647},{496,611,663},{559,606,679},{633,604,691},
    {732,605,697},{855,608,694},{981,611,685},{1092,617,672},{1158,628,658},
    {1193,644,644}};
inline constexpr Span surBody[]={
    {361,618,618},{370,628,709},{388,640,771},{408,651,812},{434,663,839},
    {472,676,860},{518,688,874},{584,700,882},{662,706,884},{743,707,879},
    {846,703,870},{953,693,857},{1045,682,838},{1103,674,815},{1150,663,778},
    {1195,652,725},{1224,641,679},{1236,636,636}};
inline constexpr Span kyotoWater[]={
    {544,525,525},{566,513,537},{615,497,551},{691,484,564},{793,476,575},
    {918,471,582},{1018,472,580},{1120,480,573},{1202,492,565},
    {1270,504,551},{1308,517,538},{1324,529,529}};
inline constexpr Span kyotoBody[]={
    {508,519,519},{511,525,601},{517,530,725},{532,539,761},{559,548,787},
    {605,561,817},{681,575,841},{783,587,861},{910,592,872},{994,592,872},
    {1102,587,866},{1104,587,769},{1234,571,743},{1292,557,730},
    {1356,534,715},{1364,525,578},{1365,520,520}};
inline constexpr Span parisWater[]={
    {514,538,538},{548,534,547},{606,532,556},{701,534,561},{823,539,565},
    {941,542,568},{1047,546,568},{1115,551,565},{1171,559,559}};
inline constexpr Span parisBody[]={
    {397,512,512},{422,527,593},{450,538,675},{470,545,709},{494,551,731},
    {527,559,748},{547,563,754},{562,565,731},{581,568,722},{600,571,734},
    {617,573,763},{695,578,772},{789,583,781},{880,587,789},{934,589,792},
    {958,590,758},{978,590,747},{1000,590,742},{1020,590,749},{1042,590,773},
    {1050,590,794},{1091,588,791},{1121,586,775},{1145,584,744},
    {1160,582,681},{1177,577,634},{1192,575,575}};

struct Tub {
    Profile water, body;
    // Horizontal range of the reflected window, then the bottom and top
    // of its view in scene coordinates. The near edge sees the upper sky.
    float left, right, sill, sky, back, front;
};
inline constexpr Tub tubs[]={
    {comoWater,comoBody,430,1300,455,80,518,587},
    {alpsWater,alpsBody,371,1184,444,91,520,575},
    {surWater,surBody,264,1312,549,137,605,697},
    {kyotoWater,kyotoBody,437,1252,423,91,471,582},
    {parisWater,parisBody,773,1450,485,69,535,568}
};

struct Cup { float x, y, diameter; };
inline constexpr Cup cups[]={{619,596,64},{470,517,90},{1260,666,84},{194,634,118},{1096,647,70}};

// Narrow, rising filaments. Independent phases keep the threads from
// pulsing together. Integer frequencies join the ends of a 16 s cycle.
inline void vapour(Pixel* dst,int w,int h,float t,float amount,Cup cup,
                   const Particle* seed) {
    if(amount<=0) return;
    float scale=w/1672.f, height=cup.diameter*1.85f;
    int first=std::max(0,int((cup.y-height)*h/941));
    for(int y=first;y<h && y<cup.y*h/941;++y) {
        float a=(cup.y-(y+.5f)*941/h)/height;
        float fade=ease(a*15)*ease((1-a)*1.45f);
        for(int j=0;j<4;++j) {
            float phase=tau*(seed[j].phase+t*(4+j)-a*(.86f+.17f*j));
            float curl=std::sin(phase)+.45f*std::sin(phase*2+4*a+.3f*j);
            float bias=(j-1.5f)*.101f;
            float x=scale*(cup.x+cup.diameter*(bias+a*(.22f*curl+.17f*std::sin(tau*t*2-5*a))));
            float r=std::max(.7f,scale*cup.diameter*.044f*(.87f+2.1f*a+.27f*std::cos(phase)));
            float power=amount*fade*.18f*(.6f+.4f*std::sin(tau*(t*(j+3)-1.67f*a)+j));
            for(int i=std::max(0,int(x-2*r));i<w && i<x+2*r;++i) {
                float q=(i+.5f-x)/r;
                tint(dst[y*w+i],power*std::exp(-q*q),247,245,241);
            }
        }
    }
}

// Tint only the front face. Preserve grain, hammered dimples, deep shadows,
// and the existing specular highlights rather than painting a solid swatch.
inline void finish(Pixel* dst,int w,int h,const Profile& body,int choice) {
    if(!choice) return;
    const float scale=w/1672.f;
    for(int x=int(body.left()*scale);x<w && x<body.right()*scale;++x) {
        auto edge=body.at((x+.5f)/scale);
        for(int y=int(edge.back*h/941);y<h && y<edge.front*h/941;++y) {
            float v=(y+.5f)*941/h;
            float coverage=ease((v-edge.back)*.33f)*ease((edge.front-v)*.33f);
            auto& p=dst[y*w+x];
            float l=(.29f*p.r+.6f*p.g+.11f*p.b)/255.f;
            float shine=ease((l-.72f)*3.6f);
            if(choice==1) {
                float a=254.f*std::sqrt(l);
                tint(p,coverage*.89f,a,a*.984f,a*.962f);
            } else if(choice==2) {
                float a=l*(82+125*shine);
                tint(p,coverage*.94f,a*.94f,a,a*1.04f);
            } else {
                float a=l*(218+42*shine);
                tint(p,coverage*.94f,a,a*(.557f+.33f*shine),a*(.28f+.52f*shine));
            }
        }
    }
}

inline Pixel sample(const Pixel* src,int w,int h,float x,float y) {
    float fx=std::clamp(x*w/1672.f-.5f,0.f,w-1.f);
    float fy=std::clamp(y*h/941.f-.5f,0.f,h-1.f);
    int i=std::min(w-2,int(fx)), j=std::min(h-2,int(fy));
    const Pixel* p=src+j*w+i;
    auto channel=[&](uint8_t Pixel::*c) {
        return byte(mix(mix(p[0].*c,p[1].*c,fx-i),mix(p[w].*c,p[w+1].*c,fx-i),fy-j));
    };
    return {channel(&Pixel::r),channel(&Pixel::g),channel(&Pixel::b),255};
}

inline void surface(const Pixel* src, Pixel* dst, int w,int h,const Tub& tub,
                    float t,float amplitude,float bubbles,Bath bath,const Particle* seed) {
    if(!amplitude && !bath.tint && !bath.reflection && !(bubbles && bath.style==2)) return;
    const auto& water=tub.water;
    const float scale=w/1672.f, width=water.right()-water.left();
    const float span=tub.front-tub.back;
    for(int x=int(water.left()*scale);x<w && x<water.right()*scale;++x) {
        auto edge=water.at((x+.5f)/scale);
        float u=(edge.x-water.left())/width;
        float side=ease(12*u)*ease(12-12*u);
        for(int y=int(edge.back*h/941);y<h && y<edge.front*h/941;++y) {
            float line=(y+.5f)*941/h;
            float mask=ease((line-edge.back)*.4f)*ease((edge.front-line)*.4f)*ease(95*std::min(u,1-u));
            if(mask<=0) continue;
            // Project several travelling wave trains on the foreshortened
            // water plane. The shorter waves ride on the longer swells.
            float v=(line-tub.back)/span, z=v*(1.21f-.21f*v);
            float a=std::sin(27*u+33*z+tau*(seed[0].phase-3*t));
            float b=std::sin(51*u-28*z+tau*(seed[1].phase+4*t));
            float c=std::sin(93*u+62*z+tau*(seed[2].phase-6*t)+.73f*b);
            float d=std::sin(39*u-106*z+tau*(seed[3].phase+8*t)+a);
            float dx=amplitude*(.54f*a+.29f*b+.19f*c+.12f*d);
            float dy=amplitude*(.55f*a-.38f*b+.25f*c-.19f*d);
            if(bath.style==2 && bubbles>0) {
                for(float center : {.27f,.71f}) {
                    float radius=std::sqrt(sq(u-center)+sq((v-.5f)*.52f));
                    dy+=bubbles*.75f*std::sin(radius*128-tau*10*t)*ease(1-radius*3);
                }
            }
            Pixel p=sample(src,w,h,edge.x+dx*4,
                           std::clamp(line+dy*span*.043f,edge.back,edge.front));
            if(bath.tint) {
                const Pixel tones[]={{},{42,158,184,255},{99,174,144,255},{224,143,160,255}};
                auto hue=tones[bath.tint];
                float light=.39f+(p.r+p.g+p.b)*.00125f;
                tint(p,.61f,hue.r*light,hue.g*light,hue.b*light);
            }
            if(bath.reflection>0) {
                // Read the rendered window, above this row, not the original
                // image. The time, pan, zoom, weather and aurora all match.
                float rx=mix(tub.left,tub.right,u)+dx*18;
                float ry=mix(tub.sill,tub.sky,std::clamp(v+.165f*dy,0.f,1.f));
                Pixel sky=sample(dst,w,h,rx,ry);
                Pixel soft=sample(dst,w,h,rx+1.7f,ry+3.2f);
                float reflect=bath.reflection*(.66f-.13f*v)*(.58f+.42f*side);
                tint(p,reflect,.6f*sky.r+.4f*soft.r,.6f*sky.g+.4f*soft.g,.6f*sky.b+.4f*soft.b);
            }
            // Narrow highlights catch a passing crest; preserve the room's
            // warm/cool colour contrast at lower wave angles.
            float gleam=67*sq(std::max(0.f,dy+.43f*dx-.46f))+7*dy+3*dx;
            tint(dst[y*w+x],mask,p.r+gleam,p.g+gleam,p.b+gleam*.93f);
        }
    }
}

// Surface bubbles travel with small eddies. A bright, narrow meniscus,
// reflected pin light and shaded underside read at close zoom. A particle
// always disappears before it wraps to the start of its next lifetime.
inline void lather(const Pixel* src,Pixel* dst,int w,int h,const Tub& tub,float t,float amount,int style,
                   const std::vector<Particle>& particles) {
    auto& water=tub.water;
    bool foam=style==1, jets=style==2;
    int count=int((foam?5200:jets?1900:490)*amount);
    float scale=w/1672.f, height=tub.front-tub.back;
    for(int k=0;k<count;++k) {
        auto p=particles[k];
        float cycles=foam?1+int(2*p.speed):jets?9+int(9*p.speed):3+int(5*p.speed);
        float age=cycle(p.phase+cycles*t);
        float life=ease(age*6)*ease((1-age)*9);
        float u=p.x, v=p.y;
        if(foam) {
            // Soft rafts gather near the far edge and slowly move apart.
            const Particle& island=particles[5300+k%42];
            float lobe=tau*island.phase+tau*t;
            u=.07f+.86f*island.x+.043f*std::cos(lobe)+.11f*(p.x-.5f);
            v=.07f+.86f*sq(island.y)+.08f*std::sin(lobe)+.36f*(p.y-.5f);
        } else if(jets) {
            float theta=tau*p.x, r=std::sqrt(p.y)*(.36f+age);
            u=(k%2?.27f:.71f)+.085f*r*std::cos(theta);
            v=.5f+.31f*r*std::sin(theta);
        } else {
            u+=.019f*std::sin(tau*(2*t+p.phase));
            v+=.055f*std::sin(tau*(t+p.x))-.105f*age;
        }
        if(u<=.012f || u>=.988f || v<0 || v>1 || life<.01f) continue;
        float x=mix(water.left(),water.right(),u);
        auto edge=water.at(x);
        float y=mix(edge.back,edge.front,v);
        float r=std::min(height*.094f,(foam?1.95f:1.3f)+(foam?4.f:jets?3.1f:3.f)*p.z);
        float rx=std::max(.67f,r*scale*(.73f+.27f*life)), ry=rx*(foam?.79f:jets?.64f:.59f);
        float cx=x*scale, cy=y*h/941;
        float power=life*(foam?.82f:jets?.74f:.63f);
        // White foam sits in the same pool of light as its surroundings.
        // Sample the plate once per bubble so that many overlapping cells
        // cannot accumulate to paper white in a dark room.
        auto light=sample(src,w,h,x,y);
        float ambient=foam?118.f:jets?133.f:179.f;
        float specular=foam?.28f:jets?.24f:.20f;
        for(int i=std::max(0,int(cx-rx));i<w && i<=cx+rx;++i) {
            auto bounds=water.at((i+.5f)/scale);
            for(int j=std::max(0,int(cy-ry));j<h && j<=cy+ry;++j) {
                float line=(j+.5f)*941/h;
                if(line<=bounds.back+.7f || line>=bounds.front-.7f) continue;
                float a=(i+.5f-cx)/rx, b=(j+.5f-cy)/ry, d=sq(a)+sq(b);
                if(d>=1) continue;
                auto& color=dst[j*w+i];
                float weight=power*ease((1-d)*6);
                float rim=ease(3*d-.75f);
                float highlight=ease(1-6*(sq(a+.32f)+sq(b+.4f)));
                float body=foam?.66f:jets?.36f:.085f;
                float shade=ambient+(foam?39.f:18.f)*p.size+54*highlight-25*b-10*d;
                tint(color,weight*rim*(b+.98f)*.33f,49,58,63);
                tint(color,weight*std::min(1.f,body+rim*(.46f-.3f*b)+highlight),
                     shade+light.r*specular,shade+light.g*specular,shade+light.b*specular);
            }
        }
    }
}

// Back-to-front integration of vapor rising at different depths of the bowl.
// The maximum depth and the two intersections of each column with the
// waterline determine the width, density and foot of the mist. Let it
// disperse in the air, but never draw over the apron or the near lip.
inline void bathSteam(Pixel* dst,int w,int h,const Tub& tub,float t,float amount,
                      const std::vector<Particle>& noise) {
    if(amount<=0) return;
    const auto& water=tub.water;
    float depth=tub.front-tub.back;
    float scale=w/1672.f, lift=(91+.93f*depth)*(1+.34f*std::max(0.f,amount-1));
    int x0=int(water.left()*scale), x1=std::min(w,int(std::ceil(water.right()*scale)));
    int y0=std::max(0,int((tub.back-lift-12)*h/941));
    int y1=std::min(h,int(std::ceil(tub.front*h/941)));
    auto field=[&](float x,float y) {
        // A periodic flow field. Both octaves move upwards by a whole
        // number of noise tiles during the loop, even at fractional seeks.
        int i=int(std::floor(x)), j=int(std::floor(y));
        float a=ease(x-i), b=ease(y-j);
        auto n=[&](int u,int v) { return noise[(u&63)+64*(v&15)].x; };
        return mix(mix(n(i,j),n(i+1,j),a),mix(n(i,j+1),n(i+1,j+1),a),b);
    };
    auto fog=[&](int i,int j) {
        float x=(i+.5f)/scale, y=(j+.5f)*941/h;
        auto edge=water.at(x);
        float d=std::max(0.f,edge.front-edge.back);
        float column=std::sqrt(d/depth);
        float z=(mix(edge.back,edge.front,.72f)-y)/lift;
        float falloff=ease((1-z)*1.16f)*ease(1.9f*column);
        if(!falloff) return 0.f;
        // Warmer pockets rise out of the center. Narrow filaments roll
        // through a broader haze, with an independent, slower cross draft.
        float u=x/63, v=y/62+16*t;
        float draft=field(u*.46f,v+5)-.5f;
        u+=draft*(.5f+z)+.22f*std::sin(tau*2*t+z*5);
        float body=field(u,v);
        float detail=field(u*2.7f+body*1.8f,v*2+draft);
        float wisps=field(u*5+detail,v*3+body);
        float density=.04f+.74f*sq(.55f*body+.29f*detail+.16f*wisps);
        return amount*falloff*(.35f+.65f*column)*density;
    };
    // Interpolate the volume on a coarse grid, apply the silhouette at
    // full resolution to avoid steam crossing the rim in close-ups.
    int step=std::max(1,int(4*scale)), columns=(x1-x0+step-1)/step;
    std::vector<float> row(columns+1), next(columns+1);
    std::vector<Span> edges(x1-x0);
    for(int i=x0;i<x1;++i) edges[i-x0]=water.at((i+.5f)/scale);
    for(int k=0;k<=columns;++k) row[k]=fog(x0+k*step,y0);
    for(int j=y0;j<y1;j+=step) {
        for(int k=0;k<=columns;++k) next[k]=fog(x0+k*step,j+step);
        for(int y=j;y<std::min(j+step,y1);++y) {
            float v=float(y-j)/step, line=(y+.5f)*941/h;
            for(int x=x0;x<x1;++x) {
                auto edge=edges[x-x0];
                if(line>=edge.front) continue;
                float clip=ease((edge.front-line)/std::max(4.f,.69f*(edge.front-edge.back)));
                int k=(x-x0)/step;
                float a=float((x-x0)%step)/step;
                float opacity=clip*mix(mix(row[k],row[k+1],a),mix(next[k],next[k+1],a),v);
                if(opacity>.001f) tint(dst[y*w+x],std::min(opacity,.89f),241,240,235);
            }
        }
        row.swap(next);
    }
}

inline void draw(const Pixel* src, Pixel* dst,int w,int h,int id,float t,float strength,
                 float bubbles,Bath bath,const std::vector<Particle>& particles) {
    int index=(id-67)/2;
    if(id%2) {
        vapour(dst,w,h,t,strength,cups[index],particles.data());
        return;
    }
    const Tub& tub=tubs[index];
    finish(dst,w,h,tub.body,bath.finish);
    surface(src,dst,w,h,tub,t,strength,bubbles,bath,particles.data());
    if(bubbles>0) lather(src,dst,w,h,tub,t,bubbles,bath.style,particles);
    bathSteam(dst,w,h,tub,t,bath.steam,particles);
}
} // namespace scenery::estate
