// Embercut's RGBA video pass. All particle, lighting and wind clocks are
// evaluated from presentation time, so a seek never needs a warm-up render.
#include "frame.hpp"
#include "flame.hpp"
#include "hearth.hpp"
#include "smoke.hpp"
#include "flight.hpp"
#include "motion.hpp"
#include "atelier.hpp"
#include <cstring>
#ifdef _WIN32
#include "windows/keep_filter.hpp"
#endif
#include <fstream>
#include <sstream>
#include <string>
#include <filesystem>

namespace firelight {
inline float sq(float v) { return v*v; }

struct Pose {
    Point center;
    float width, height, cs, sn, opacity;
    Point map(float x, float y) const {
        return {center.x+cs*x-sn*y, center.y+sn*x+cs*y};
    }
};

struct Layer : animation::Transform {
    float x, y, width, angle, opacity;
    double start, duration, phase, span, fade, offset, speed;

    bool read(std::istream& in, Score& score) {
        int count;
        if (!(in >> x >> y >> width >> angle >> opacity >> start >> duration >> phase
                 >> span >> fade >> offset >> speed >> count) || !count || count < -12 || count>12) return false;
        for (auto& curve:curves) curve.clear();
        if (count<0) {
            count=-count;
            int total,index;
            double time,value;
            if (!(in >> total) || total<0 || total>640) return false;
            for (int i=0; i<total; i++) {
                if (!(in >> index >> time >> value) || !append(index,time,value,in)) return false;
            }
        }
        score.cues.resize(count);
        for (auto &cue : score.cues) {
            if (!(in >> cue.end >> cue.state >> cue.motion >> cue.amount)) return false;
        }
        return score.cues.back().end>0 && width>=0 && width<=32 && speed>=.5 && speed<=2;
    }

    double clock(double time) const { return offset + (time-start)*speed; }

    Pose pose(int w, int h, float aspect, double time, const Cue &cue) const {
        float ew = std::round(w*width), eh = std::round(w*width*aspect);
        double u = phase+time-start;
        float a = opacity*sample(4,u,1);
        if (time+1e-8<start || time+1e-8>=start+duration) a = 0;
        else if (fade>0) a *= std::clamp(std::min(u,span-u)/fade,0.,1.);
        double p = pi*clock(time)/6;
        Point center{w*sample(0,u,x),h*sample(1,u,y)};
        if (cue.motion==2 || cue.motion==3) center.x += ew*.08*cue.amount*std::sin(2*p);
        if (cue.motion==1 || cue.motion==3 || cue.motion==4)
            center.y -= eh*(cue.motion==4?.26:.07)*cue.amount*sq(std::sin(p));
        float scale=sample(2,u,1);
        float turn=sample(3,u,angle);
        return {center,ew*scale,eh*scale,std::cos(turn),std::sin(turn),a};
    }
};

// A soft projected silhouette. The bottom of the occupied alpha mask is
// the point of contact with a local horizontal receiving plane.
struct Shadow {
    Layer layer;
    Score score;
    float aspect, bottom=0;
    float mask[48][48]{};
    bool read(std::istream& in) {
        std::string hex;
        if (!(in >> aspect >> hex) || hex.size()!=48*48*2 || !layer.read(in,score)) return false;
        auto digit=[](char c){return c<='9'?c-'0':c-'a'+10;};
        for (int y=0;y<48;y++) for (int x=0;x<48;x++) {
            int i=(y*48+x)*2;
            float a=(16*digit(hex[i])+digit(hex[i+1]))/255.f;
            mask[y][x]=smooth((a-.16f)/.65f);
            if (a>.42f) bottom=(y+1)/48.f;
        }
        return true;
    }
    float sample(float x, float y) const {
        if (x<0 || y<0 || x>=47 || y>=47) return 0;
        int i=int(x), j=int(y);
        float a=x-i, b=y-j;
        return ((1-a)*mask[j][i]+a*mask[j][i+1])*(1-b)
              +((1-a)*mask[j+1][i]+a*mask[j+1][i+1])*b;
    }
    void cast(const Frame& f, Point lamp, float range, float strength) const {
        auto pose=layer.pose(f.w,f.h,aspect,f.seconds,score.action(layer.clock(f.seconds)));
        if (!pose.opacity || !bottom || pose.width<1 || pose.height<1) return;
        auto foot=pose.map(0,(bottom-.5f)*pose.height);
        float dx=foot.x-lamp.x, dy=foot.y-lamp.y;
        float distance=std::sqrt(dx*dx+dy*dy);
        if (distance>=range || dy<=0) return;
        // Spread grows as the emitter approaches the casting object.
        float length=std::min(pose.height*1.6f, std::abs(dx)*.68f+pose.height*.39f);
        float shear=length*dx/std::max(1.f, distance*.71f);
        float depth=length*(.17f+.19f*dy/std::max(1.f,distance));
        float gain=strength*pose.opacity*smooth(1-distance/range)*.84f;
        int left=std::max(0,int(foot.x-std::abs(shear)-pose.width*.62f));
        int right=std::min(f.w,int(foot.x+std::abs(shear)+pose.width*.62f)+1);
        int top=std::max(0,int(foot.y-depth*.12f));
        int base=std::min(f.h,int(foot.y+depth)+1);
        for (int y=top;y<base;y++) {
            float h=(y+.5f-foot.y)/depth;
            float v=(bottom-h)*48;
            float blur=.6f+3.f*h;
            float scale=48/(pose.width*(1+.28f*h));
            float amount=gain*(1-.54f*h);
            for (int x=left;x<right;x++) {
                float u=24+(x+.5f-foot.x-shear*h)*scale;
                if (u<-blur || u>48+blur) continue;
                float shade=amount*(.36f*sample(u,v)+.16f*(sample(u-blur,v)+sample(u+blur,v)
                           +sample(u,v+blur)+sample(u,v-blur)));
                auto &p=f.pixels[y*f.w+x];
                p.r=uint8_t(p.r*(1-shade)+.5f);
                p.g=uint8_t(p.g*(1-shade*.94f)+.5f);
                p.b=uint8_t(p.b*(1-shade*.82f)+.5f);
            }
        }
    }
};

struct Light {
    float light=0, radius=1, shadows=0;
    // Integrate energy and centroid of hot pixels so even the filmed grate
    // drives its own highlights and moving shadows.
    Point meter(Frame& f, const Pose& pose, double phase) const {
        float drift=f.wind(f.t), sway=f.flicker*std::sin(phase*8.27);
        if (f.candle) {
            float shift=f.size*(.048f*drift+.014f*sway);
            return {f.origin.x+shift+pose.sn*f.size*.08f, f.origin.y-pose.cs*f.size*.08f};
        }
        float sum=0, mx=0, my=0;
        for (int j=0;j<24;j++) for (int i=-16;i<=16;i++) {
            Point p=pose.map(i*.011f*f.size,(.205f-j*.01f)*f.size);
            if (p.x<0 || p.y<0 || p.x>=f.w || p.y>=f.h) continue;
            auto pixel=f.pixels[int(p.y)*f.w+int(p.x)];
            float k=std::max(0,pixel.r-120)*float(pixel.g)/31000.f;
            sum+=k; mx+=i*k; my+=j*k;
        }
        f.heat*=1+f.flicker*std::clamp((sum-74)*.0027f,-.18f,.26f);
        return pose.map(f.size*(.011f*mx/(sum+24)+.009f*sway+.018f*drift),
                        f.size*(.205f-.01f*(my+180)/(sum+24)));
    }

    void illuminate(const Frame& f, const Pose& pose, Point lamp,
                    const std::vector<Shadow>& casters) const {
        const float reach=f.size*radius*(f.candle?1.83f:1.07f);
        const float strength=light*f.heat*f.opacity;
        if (strength<.001f || reach<1) return;
        const auto tint=f.palette.bounce(.47f,.12f);
        int left=std::max(0,int(lamp.x-reach)), top=std::max(0,int(lamp.y-reach));
        int end=std::min(f.h,int(lamp.y+reach)+1), right=std::min(f.w,int(lamp.x+reach)+1);
        const float inv=1/reach;
        const float dx=(lamp.x-pose.center.x)/f.size;
        // Compute irradiance on a coarse grid, then bilinearly shade the
        // full resolution texture. Penumbra width follows the emitter size.
        int step=std::clamp(int(f.size/55),2,12);
        struct Tap { float gain, shadow; };
        auto at=[&](float x, float y)->Tap {
            float d2=(sq(x-lamp.x)+sq(y-lamp.y))*inv*inv;
            if (d2>=1) return {};
            float u=(x-pose.center.x)/f.size, v=(y-pose.center.y)/f.size;
            float a=pose.cs*u+pose.sn*v, b=pose.cs*v-pose.sn*u;
            float fall=sq(1-d2)/(1+(f.candle?14:8)*d2);
            float occlusion=0, bounce=1;
            if (f.candle) {
                float bottom=f.taper?.635f:.60f;
                float desk=std::exp(-sq((b-bottom)/.27f));
                float contact=std::exp(-sq(a/(f.taper?.165f:.245f))-sq((b-bottom)/.038f));
                float cast=std::exp(-sq((a-.13f+dx*1.6f)/.37f)-sq((b-bottom-.035f)/.082f));
                occlusion=std::min(1.f,.92f*contact+.68f*cast);
                float wax=std::exp(-sq((a-(f.taper?0:-.025f))/(f.taper?.052f:.135f))
                                   -sq((b-(f.taper?-.34f:.008f))/.096f));
                float air=std::exp(-sq((x-lamp.x)/(.18f*f.size))-sq((y-lamp.y)/(.20f*f.size)));
                bounce=.54f+desk*2.15f+wax*3.2f+air*1.37f;
            } else {
                // Recessed field: the hearth jambs block the direct beam,
                // leaving a softer indirect wash above and to either side.
                float floor=smooth((b-.287f)/.125f);
                float shelf=std::exp(-sq((b-.342f)/.065f)-sq(a/.31f));
                float edge=std::abs(a)-.223f-(b-.26f)*(.6f+dx*std::copysign(3.f,a));
                occlusion=.8f*smooth((edge+.06f)/.13f)*smooth((.31f-edge)/.28f);
                occlusion*=smooth((b-.12f)/.23f);
                bounce=.48f+1.48f*floor+1.22f*shelf;
            }
            return {fall*bounce*strength, fall*occlusion*shadows*std::min(1.f,strength)};
        };
        for(int y=top;y<end;y+=step) {
            auto a=at(left,y), b=at(left,y+step);
            for(int x=left;x<right;x+=step) {
                auto c=at(x+step,y), d=at(x+step,y+step);
                if (a.gain+b.gain+c.gain+d.gain>.001f) {
                    for(int j=0;j<std::min(step,end-y);++j) {
                        float h=(j+.5f)/step;
                        float k=a.gain+(b.gain-a.gain)*h, s=a.shadow+(b.shadow-a.shadow)*h;
                        float dk=(c.gain+(d.gain-c.gain)*h-k)/step;
                        float ds=(c.shadow+(d.shadow-c.shadow)*h-s)/step;
                        auto p=f.pixels+(y+j)*f.w+x;
                        for(int i=0;i<std::min(step,right-x);++i,++p,k+=dk,s+=ds) {
                            // Material-dependent reflection with a soft
                            // shoulder: preserve highlights and local detail.
                            float e=std::min(1.7f,k)*(.074f+.00158f*p->r);
                            float shade=1-.66f*s;
                            p->r=uint8_t((p->r+(255-p->r)*e*tint.r)*shade+.5f);
                            p->g=uint8_t((p->g+(255-p->g)*e*tint.g)*shade+.5f);
                            p->b=uint8_t((p->b+(255-p->b)*e*tint.b)*(1-.55f*s)+.5f);
                        }
                    }
                }
                a=c; b=d;
            }
        }
        if (shadows>0) for (auto &caster:casters)
            caster.cast(f,lamp,reach,shadows*std::min(1.f,strength));
    }
};

struct Effect {
    Frame defaults;
    sky::Flight flight;
    bool airborne=false, object=false, opacity=false;
    atelier::Animation animation;
    Score score;
    Layer layer;
    Light lighting;
    // Texture slots follow behavior.FUEL. Several stacks share a joint
    // layout, but must keep separate pixels even within a single sequence.
    static constexpr std::array shapes{hearth::Oak, hearth::Birch, hearth::Pine, hearth::Embers,
                                       hearth::Oak, hearth::Birch, hearth::Pine};
    std::array<hearth::Material,shapes.size()> materials;
    bool simulated=false;
    std::vector<Shadow> casters;
    std::string name, path;
    double start=0;
    float intensity=1;
    bool live=false, ready=false;
    std::filesystem::file_time_type modified{};

    Effect(int width, int height) { defaults.w=width; defaults.h=height; }

    bool controls() {
        std::error_code ec;
        auto stamp=std::filesystem::last_write_time(path,ec);
        if (ec) return false;
        if (ready && stamp==modified) return true;
        std::ifstream in(path);
        if (!readControls(in)) return false;
        modified=stamp;
        return true;
    }

    bool readControls(std::istream& in) {
        int count;
        auto &f=defaults;
        if (!(in >> f.power >> f.flicker >> lighting.light >> lighting.radius >> lighting.shadows
                 >> f.density >> f.linger >> f.turbulence >> f.sparks >> score.cut >> f.seed >> f.emberGlow
                 >> score.strength >> score.gust >> score.period >> count)) return false;
        if (count<0 || count>32 || score.period<.5f || f.linger<.5f || f.linger>12) return false;
        score.keys.resize(count);
        for (auto &key:score.keys)
            if (!(in >> key.time >> key.strength)) return false;
        return true;
    }

    bool setup(const char *param) {
        name=param;
        airborne=!name.empty() && name.front()=='s';
        object=!name.empty() && name.front()=='a';
        opacity=!name.empty() && name.front()=='p';
        const size_t prefix=airborne || object || opacity;
        if (name.size()<=prefix || name.size()>10 ||
            name.find_first_not_of("0123456789",prefix)!=std::string::npos) return false;
        if (opacity) {
            std::ifstream in("opacity-"+name.substr(1)+".scene");
            layer.curves[4].clear();
            int count,channel;
            double time,value;
            if (!(in >> start >> count) || count<1 || count>128) return false;
            for (int i=0; i<count; i++) {
                if (!(in >> channel >> time >> value) || channel!=-5 ||
                    !layer.append(channel,time,value,in)) return false;
            }
            return true;
        }
        if (object) {
            std::ifstream in("object-"+name.substr(1)+".scene");
            return animation.read(in);
        }
        if (airborne) {
            std::ifstream in("sky-"+name.substr(1)+".scene");
            return flight.read(in);
        }
        std::string stem="light-"+name;
        std::ifstream in(stem+".scene");
        if (!readScene(in)) return false;
        casters.clear();
        Shadow shadow;
        while (shadow.read(in)) casters.push_back(shadow);
        path=stem+".controls";
        return controls();
    }

    bool readScene(std::istream& in, const Pixel *logs=nullptr, const Pixel *coals=nullptr) {
        int type;
        if (!(in >> start >> type >> live) || !layer.read(in,score)) return false;
        auto &f=defaults;
        f.candle=type<2; f.taper=type==1; f.gothic=type==3; f.lodge=type==4;
        // The timber arch, marble slip and glazed tile have different
        // openings and reflect different amounts of grazing light.
        if(type==6) f.surround={381,261,.28f};
        if(type==7) f.surround={377,254,1.f};
        if(type==8) f.surround={394,253,.83f};
        // Registered to the opening of each 960-unit plate in SOURCES order.
        if(type==9)  f.surround={369,251,.78f};  // Verdigris and enamel
        if(type==10) f.surround={344,261,.95f};  // Rococo marble
        if(type==11) f.surround={355,264,.33f};  // Carved oak
        if(type==12) f.surround={371,257,.87f};  // Black marble and brass
        if(type==13) f.surround={399,246,.90f};  // Delft porcelain
        if(type==14) f.surround={372,240,.67f};  // Scalloped stone and tile
        f.angle=layer.angle; f.speed=layer.speed; f.score=&score;
        for (auto &t:score.burn) if (!(in >> t)) return false;
        int size;
        if (!(in >> score.cold >> intensity >> size >> f.skew >> f.smokeStyle >> simulated >> f.playback)) return false;
        unsigned edge,core;
        int count;
        if (!(in >> f.palette.enabled >> f.palette.aurora >> edge >> core >> f.palette.strength >> score.smolder >> count)
            || count<0 || count>5 || score.smolder<0 || (score.smolder && score.smolder>=score.burn[0])) return false;
        f.palette.edge=RGB::unpack(edge);
        f.palette.core=RGB::unpack(core);
        f.palette.enabled &= f.palette.strength>0;
        score.breaks.resize(count);
        for (auto &event:score.breaks)
            if (!(in >> event.time >> event.piece >> event.force) || event.piece<1 || event.piece>5) return false;
        if (size) {
            if (size<3 || size>2172 || size%3) return false;
            auto prepare=[&](int texture) {
                if (texture<0) return true;
                if (texture>=int(shapes.size())) return false;
                int wood=shapes[texture];
                if (!logs) return materials[texture].load(texture,size,wood);
                materials[texture].build(wood,size,wood==hearth::Embers?coals:logs);
                return true;
            };
            for (auto& cue:score.cues) if (!prepare(hearth::species(cue.state))) return false;
            if (score.burn[1]>0 && !prepare(hearth::Embers)) return false;
        }
        return true;
    }

    void apply(Pixel *pixels, double time) {
        if (!ready || (live && !controls())) return;
        Frame f=defaults;
        f.pixels=pixels;
        if (opacity) {
            // Evaluate the cubic once per frame, independent of resolution.
            unsigned gain=std::lround(std::clamp(layer.sample(4,start+time,1),0.f,1.f)*65536.f);
            for (int i=0; i<f.w*f.h; ++i) pixels[i].a=(pixels[i].a*gain+32768u)>>16;
            return;
        }
        if (object) {
            animation.draw(pixels,f.w,f.h,time);
            return;
        }
        if (airborne) {
            flight.apply(f,time);
            return;
        }
        f.seconds=start+time;
        f.t=std::max(0.,layer.clock(f.seconds));
        auto &cue=score.action(f.t);
        auto pose=layer.pose(f.w,f.h,f.candle?720.f/512:1.f,f.seconds,cue);
        if (pose.opacity<=0 || pose.width<1) return;
        f.opacity=pose.opacity;
        f.size=pose.width;
        f.angle=layer.sample(3,layer.phase+f.seconds-layer.start,layer.angle);
        f.tavern=cue.state==3;
        f.origin=f.candle ? pose.map(f.taper?0:-13*f.size/512,(f.taper?-201:-24)*f.size/512)
                          : pose.map(0,210*f.size/960);
        // Hold the candle's flame on a still cue. Airborne particles keep moving.
        Frame source=f;
        if (cue.state==4) {
            source.flicker=0;
            source.t=0;
            source.seconds=0;
        }
        double phase=source.t+(f.seed%10007)*.2017;
        float pulse=1+source.flicker*(.24*std::sin(5.31*phase)+.14*std::sin(13.07*phase)
                                   +.10*std::sin(17.5*phase+.62*std::sin(4.2*phase)));
        float level=f.power*intensity;
        if (cue.motion==5) level*=1-.43f*cue.amount*sq(std::sin(pi*f.t/6));
        source.heat=f.fuel(f.t)*level*pulse;
        int texture=hearth::species(cue.state);
        if (texture>=0 && texture<int(shapes.size()) && materials[texture].width) {
            int wood=shapes[texture];
            Score still;
            if (!simulated) {
                f.sparks=wood==hearth::Pine?.60f:wood==hearth::Embers?.14f:.40f;
                // A preset side draft is local to the smoke.
                still=score;
                still.keys.clear();
                still.strength=still.gust=0;
                source.score=&still;
            }
            source.palette.light(source.t);
            f.palette=source.palette;
            hearth::Firebox box(source,wood,materials[texture],materials[hearth::Embers],level);
            f.heat=std::min(2.f,source.heat*(.80f+.20f*box.spill));
            auto lamp=pose.map((box.center-480)*f.size/960,(.263f-.105f*box.stack.burn.flame)*f.size);
            lighting.illuminate(f,pose,lamp,casters);
            box.draw(pose.center,f.skew);
        } else if (simulated) {
            Point lamp=lighting.meter(source,pose,phase);
            f.heat=source.heat;
            lighting.illuminate(f,pose,lamp,casters);
            flame::render(source);
        } else {
            f.sparks=0;
            f.heat=source.heat;
        }
        plume::render(f);
    }
};
} // namespace firelight

// Minimal frei0r v1 filter ABI (https://frei0r.dyne.org/). FFmpeg supplies
// tightly packed RGBA and presentation timestamps in seconds.
extern "C" {
// The editor supplies its premultiplied square directly, without a second
// FFmpeg process or any temporary files on the UI thread.
bool object_frame(const char *score, Pixel *pixels, int w, int h) {
    std::istringstream in(score);
    atelier::Animation animation;
    if (!animation.read(in)) return false;
    animation.draw(pixels,w,h,0);
    return true;
}

bool hearth_poster(Pixel *out, int width, const Pixel *logs, const Pixel *coals, const char *settings) {
    std::istringstream in(settings);
    firelight::Effect fx(width,width);
    if (!fx.readScene(in,logs,coals) || !fx.readControls(in)) return false;
    fx.ready=true;
    fx.apply(out,0);
    return true;
}

struct PluginInfo {
    const char *name, *author;
    int type, model, api, major, minor, count;
    const char *description;
};
struct ParamInfo { const char *name; int type; const char *description; };
int f0r_init() {
#ifdef _WIN32
    return keep_filter_loaded();
#else
    return 1;
#endif
}
void f0r_deinit() {}
void f0r_get_plugin_info(PluginInfo *info) {
    *info={"Firelight","Embercut",0,1,1,1,0,1,"Fire, wind and particle compositor"};
}
void f0r_get_param_info(ParamInfo *info, int) { *info={"Layer",4,"Numeric scene layer index"}; }
void *f0r_construct(unsigned w, unsigned h) { return new firelight::Effect(w,h); }
void f0r_destruct(void *ptr) { delete static_cast<firelight::Effect*>(ptr); }
void f0r_set_param_value(void *ptr, void *param, int) {
    auto &fx=*static_cast<firelight::Effect*>(ptr);
    fx.ready=fx.setup(*static_cast<char**>(param));
}
void f0r_get_param_value(void *ptr, void *param, int) {
    *static_cast<char**>(param)=static_cast<firelight::Effect*>(ptr)->name.data();
}
void f0r_update(void *ptr, double t, const uint32_t *in, uint32_t *out) {
    auto &fx=*static_cast<firelight::Effect*>(ptr);
    std::memcpy(out,in,sizeof(Pixel)*fx.defaults.w*fx.defaults.h);
    fx.apply(reinterpret_cast<Pixel*>(out),t);
}
}
