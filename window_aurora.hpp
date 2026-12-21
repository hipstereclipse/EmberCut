#pragma once
#include <algorithm>
#include <cmath>
#include <vector>

// Light behind the glass, shared by Scene studio and the classic room composer.
// Project the folds of two luminous curtains onto one grid across all panes.
// Where a fold doubles back the line of sight crosses the sheet several times.
namespace northern {
// A built aurora. Up to four colours run left to right along the foreground
// curtain and four along the background curtain. The crown tints the high
// rays. Flow moves the colours along the sheets a whole number of times per
// loop. Encoded as 30 floats: the foreground count and 4 RGB triples, the
// background count and 4 triples, the crown RGB and flow. RGB is 0 to 1.
struct Palette {
    static constexpr int values=30, stops=4;
    int front=0, back=0, flow=0;
    float color[2*stops][3]{}, crown[3]{};

    static bool decode(const float* v, Palette& out) {
        if(!v) return false;
        for(int i=0;i<values;++i) if(!std::isfinite(v[i])) return false;
        Palette p;
        p.front=int(v[0]); p.back=int(v[13]); p.flow=int(v[29]);
        if(p.front<1 || p.front>stops || p.back<1 || p.back>stops || p.flow<0 || p.flow>3)
            return false;
        // Normalise each hue. Brightness has its own control. Black stays
        // dark, so a black crown or stop means no light there.
        auto load=[](const float* rgb, float* dst) {
            float peak=std::max({rgb[0],rgb[1],rgb[2]});
            for(int c=0;c<3;++c)
                dst[c]=peak>.04f ? std::clamp(rgb[c],0.f,1.f)/std::min(1.f,peak) : 0.f;
        };
        for(int i=0;i<stops;++i) {
            load(v+1+3*i,p.color[i]);
            load(v+14+3*i,p.color[stops+i]);
        }
        load(v+26,p.crown);
        out=p;
        return true;
    }
};

class Aurora {
    static constexpr int width=512, height=128;
    static constexpr float tau=6.28318530718f;
    // r, g and b accumulate the coloured emission of the lower rim.
    struct Light { float low=0, high=0, r=0, g=0, b=0; };
    struct Color { float r,g,b; };
    Color base, tips;
    Palette built;
    bool uniform=true, layered=false;
    std::vector<Light> rays;
    float power;

    // The colour at position s along one sheet, at loop time t.
    Color hue(float s, float t, bool far) const {
        int n=far?built.back:built.front;
        const float (*stop)[3]=built.color+(far?Palette::stops:0);
        auto at=[&](int i) { return Color{stop[i][0],stop[i][1],stop[i][2]}; };
        if(n==1) return at(0);
        float p;
        int i,j;
        if(!built.flow) {
            p=std::clamp(s,0.f,1.f)*(n-1);
            i=std::min(int(p),n-2); j=i+1;
            p-=i;
        } else {
            // Cyclic, so the colours wrap around as they travel.
            p=s*(n-1)-built.flow*n*t;
            p-=n*std::floor(p/n);
            i=std::min(int(p),n-1); j=(i+1)%n;
            p-=i;
        }
        float f=smooth(p);
        Color a=at(i), b=at(j);
        return {a.r+(b.r-a.r)*f, a.g+(b.g-a.g)*f, a.b+(b.b-a.b)*f};
    }

    static float smooth(float x) {
        x=std::clamp(x,0.f,1.f);
        return x*x*(3-2*x);
    }
    static float wave(float x) { return std::sin(tau*x); }
    void curtain(float t, float offset, bool far) {
        // Trace along the sheet rather than across screen space. Oversample
        // each fold and share its emission between neighbouring columns.
        constexpr int samples=width*3;
        for(int i=-samples/4;i<samples*5/4;++i) {
            float s=float(i)/samples, k=far?.47f:0.f;
            float u=s+.032f*wave(.82f*s+t+k)+.012f*wave(2.17f*s-2*t+k);
            float a=2.28f*u+.054f*wave(4.2f*u+t)+offset+k;
            float b=5.76f*u+.08f*wave(2.7f*s-t)+k;
            float x=s+.059f*wave(a)+.014f*wave(b)+.011f*wave(1.3f*s-t);
            float column=(x+.1f)*(width-1)/1.2f;
            if(column<0 || column>=width-1) continue;
            float edge=far ? .15f+.11f*s : .333f-.192f*s;
            edge+=.038f*wave(a+.20f)+.019f*wave(b+.24f)+.048f*wave(1.24f*s-t+k)
                 +.012f*wave(3.6f*u+t)+.006f*wave(11.8f*u-t);
            float scale=.098f+.021f*wave(1.87f*u+t)+.015f*wave(6.7f*u-t+k);
            float strands=1+.17f*wave(47*u+t)+.12f*wave(103*u-2*t)+.07f*wave(193*u+t);
            // A built palette lifts the background so its colours read.
            float flux=(far?(layered?.4f:.25f):1.f)*strands*(.8f+.26f*wave(1.4f*s+t+k)
                       +.17f*wave(3.76f*u-2*t)+.08f*wave(12*u+t))/3;
            int j=int(column);
            float right=column-j, left=1-right;
            Color tone=uniform ? base : hue(s,t,far);
            for(int y=0;y<height;++y) {
                float z=(edge-.54f*y/(height-1))/scale;
                if(z<-.64f) break;
                // A narrow, bright lower rim and softer high altitude rays.
                float low=flux*smooth((z+.47f)*1.52f)*smooth((1.88f-z)*.56f);
                float high=flux*smooth((z-.26f)*.77f)*smooth((3.25f-z)*.60f);
                auto *p=&rays[y*width+j];
                p[0].low+=low*left; p[1].low+=low*right;
                p[0].high+=high*left; p[1].high+=high*right;
                if(!uniform) {
                    float a=low*left, b=low*right;
                    p[0].r+=a*tone.r; p[0].g+=a*tone.g; p[0].b+=a*tone.b;
                    p[1].r+=b*tone.r; p[1].g+=b*tone.g; p[1].b+=b*tone.b;
                }
            }
        }
    }
public:
    Aurora(int palette, float strength, int seed, float phase, const float* colors=nullptr)
        : power(strength) {
        if(palette>0 && Palette::decode(colors,built)) {
            base={built.color[0][0],built.color[0][1],built.color[0][2]};
            tips={built.crown[0],built.crown[1],built.crown[2]};
            layered=true;
            // One colour on both sheets takes the original, faster path.
            uniform=built.front==1 && built.back==1;
            for(int c=0;c<3;++c) uniform=uniform && built.color[0][c]==built.color[Palette::stops][c];
        }
        else if(palette==1) { base={.29f,1.f,.56f}; tips={.51f,.22f,.82f}; }
        else if(palette==2) { base={.77f,.31f,1.f}; tips={.99f,.19f,.52f}; }
        else if(palette==3) { base={.13f,.76f,1.f}; tips={.24f,.24f,.95f}; }
        else return;
        if(power<=0) return;
        rays.resize(width*height);
        float t=phase+std::fmod(seed*.618034,1.);
        float offset=std::fmod(seed*.414214,1.);
        curtain(t,offset,false);
        curtain(t,offset,true);
        // Scatter the much brighter folds across neighbouring rays. The
        // vertical striations drift more slowly than the overall curtain.
        for(int y=0;y<height;++y) {
            auto row=rays.data()+y*width;
            for(int dir : {1,-1}) {
                int first=dir>0?0:width-1;
                for(int x=first+dir;x>=0 && x<width;x+=dir) {
                    row[x].low+=.68f*(row[x-dir].low-row[x].low);
                    row[x].high+=.74f*(row[x-dir].high-row[x].high);
                    if(!uniform) {
                        row[x].r+=.68f*(row[x-dir].r-row[x].r);
                        row[x].g+=.68f*(row[x-dir].g-row[x].g);
                        row[x].b+=.68f*(row[x-dir].b-row[x].b);
                    }
                }
            }
        }
        for(int x=0;x<width;++x) {
            float s=float(x)/width;
            float u=s+.012f*wave(3*s+t)+.013f*wave(1.73f*s-2*t);
            float flux=1+.09f*wave(61*u+t)+.065f*wave(129*u-2*t)+.06f*wave(28*u+3*t);
            for(int y=0;y<height;++y) {
                auto& p=rays[y*width+x];
                p.low*=flux; p.high*=flux;
                p.r*=flux; p.g*=flux; p.b*=flux;
            }
        }
    }

    bool active() const { return !rays.empty(); }

    // Local texture distinguishes a ridge or canopy from open sky. Measure
    // it before lighting, in the same tilted coordinates as the curtain.
    template<class Pixel>
    void mask(const Pixel* source, int stride, int w, int h) {
        std::vector<float> rough(width*height);
        float daylight=0;
        for(int j=0;j<height;++j) {
            float v=.54f*j/(height-1);
            int y=int(v*h), dy=std::max(1,h/250);
            for(int i=0;i<width;++i) {
                float u=(1.2f*i/(width-1)-.1f-.17f*(v-.25f))/(1-.22f*(v-.25f));
                int x=std::clamp(int(u*w),0,w-1), dx=std::max(1,w/300);
                int g=source[y*stride+x].g;
                int a=source[y*stride+std::min(w-1,x+dx)].g;
                int b=source[std::min(h-1,y+dy)*stride+x].g;
                rough[j*width+i]=smooth((std::max(std::abs(g-a),std::abs(g-b))-4)*.079f);
                if(j<height/3) daylight+=smooth((g-88)/100.f);
            }
        }
        // Smooth over pinpoint stars but attenuate clusters of detail.
        for(int step : {1,width}) {
            int n=step==1?width:height;
            for(int line=0;line<(step==1?height:width);++line) {
                auto p=rough.data()+(step==1?line*width:line);
                for(int i=step;i<n*step;i+=step) p[i]+=.78f*(p[i-step]-p[i]);
                for(int i=(n-2)*step;i>=0;i-=step) p[i]+=.78f*(p[i+step]-p[i]);
            }
        }
        daylight=smooth(daylight*6/(width*height));
        for(int i=0;i<width*height;++i) {
            float sky=1-.95f*smooth((rough[i]-.045f)*3.8f);
            auto& p=rays[i];
            p.low*=sky; p.high*=sky;
            p.r*=sky; p.g*=sky; p.b*=sky;
        }
        power*=1-.40f*daylight;
    }

    // u and v are local to the whole window, with the origin at its top left.
    // Input may be a classic RGB or an RGBA scene pixel. Preserve alpha.
    template<class Pixel>
    void illuminate(Pixel& pixel, float u, float v) const {
        if(v>=.54f) return;
        float x=(u+.1f+(.17f-.22f*u)*(v-.25f))*(width-1)/1.2f;
        float y=v*(height-1)/.54f;
        auto p=rays.data()+int(y)*width+int(x);
        float a=x-int(x), b=y-int(y);
        auto sample=[&](float Light::*channel) {
            return (1-b)*((1-a)*p[0].*channel+a*p[1].*channel)
                    +b*((1-a)*p[width].*channel+a*p[width+1].*channel);
        };
        float r=pixel.r, g=pixel.g, blue=pixel.b;
        // Favour clear sky over dark foreground branches and warm city lights.
        float sky=(.16f+.84f*smooth((blue-5)*.035f))*(1-.86f*smooth((r-blue+3)*.033f));
        float gain=power*sky*smooth((.54f-v)*7);
        float low=sample(&Light::low), high=sample(&Light::high);
        Color tint=base;
        if(!uniform && low>1e-6f) {
            // Brightness scaling is shared, so the ratio is the mean colour.
            tint={sample(&Light::r)/low, sample(&Light::g)/low, sample(&Light::b)/low};
        }
        low=gain*low/(.77f+.97f*low);
        high=.54f*gain*high/(1.f+.92f*high);
        auto channel=[&](float c,float tint,float upper) {
            float light=low*tint+high*upper;
            return std::clamp(c+(255-c)*light-c*(low+high)*.34f*(1-tint),0.f,255.f)+.5f;
        };
        pixel.r=channel(r,tint.r,tips.r);
        pixel.g=channel(g,tint.g,tips.g);
        pixel.b=channel(blue,tint.b,tips.b);
    }
};
} // namespace northern
