// Both preview and export draw the same instant from an unmodified RGBA still.
#include "frame.hpp"
#include "glazing.hpp"
#include "scenes.hpp"
#include <array>
#include <cstring>
#include <fstream>
#include <memory>
#include <new>
#include <sstream>
#include <string>

using scenery::SceneMotion;
using scenery::Aperture;
using scenery::bounds;

namespace {
// An optional second outdoor scene plays behind the glass. The camera,
// precipitation and indoor light all see the combined exposure.
struct Composite {
    SceneMotion renderer;
    std::unique_ptr<SceneMotion> exterior;
    std::vector<Pixel> room, plate, frame;
    std::vector<scenery::Glazing> surface;
    Aperture box{};
    int w=0, stride=0, rows=0, origin=0;
    float strength=0, atmosphere=0;

    Composite(const Pixel* src, int width, int height, int scene, int seed)
        : renderer(src,width,height,scene,seed), w(width) {}

    bool attach(const Pixel* src, int h, int seed, const Pixel* photo,
                int ew, int eh, int id, float sway, float air) {
        box=renderer.aperture();
        if (!box.width || ew<box.width || eh<box.height || ew>16384 || eh>16384 ||
            id<0 || id>scenery::lastScene || id==6 || scenery::hasWindows(id)) return false;
        room.assign(src,src+w*h);
        plate.assign(photo,photo+ew*eh);
        stride=ew;
        rows=eh;
        int top=(eh-box.height)/2;
        // A panoramic row of windows can otherwise crop out every moving
        // wave. Leave at least a quarter of the opening below the shore.
        if (id==12 || id==53 || id==54) {
            int water=int(std::ceil(eh*scenery::shoreline(id)-.75f*box.height));
            top=std::clamp(water,top,eh-box.height);
        }
        origin=top*ew+(ew-box.width)/2;
        if (id) {
            exterior=std::make_unique<SceneMotion>(plate.data(),ew,eh,id,seed);
            frame.resize(ew*eh);
            strength=sway;
            atmosphere=air;
        }
        surface=scenery::glaze(src,renderer.glassMask(),box,w);
        if (!exterior) composite(src,plate);
        return true;
    }

    Pixel sample(const Pixel* outside, float x, float y) const {
        using namespace scenery::air;
        x=std::clamp(x,0.f,float(stride-1));
        y=std::clamp(y,0.f,float(rows-1));
        int i=int(x), j=int(y), next=std::min(i+1,stride-1);
        const Pixel* a=outside+j*stride;
        const Pixel* b=outside+std::min(j+1,rows-1)*stride;
        auto channel=[&](uint8_t Pixel::*c) {
            return byte(mix(mix(a[i].*c,a[next].*c,x-i),mix(b[i].*c,b[next].*c,x-i),y-j));
        };
        return {channel(&Pixel::r),channel(&Pixel::g),channel(&Pixel::b),channel(&Pixel::a)};
    }

    void composite(const Pixel* src, const std::vector<Pixel>& outside,
                   float zoom=1, float panX=0, float panY=0) {
        // Move the sampling rectangle over the completed animation, preserving
        // the original shore-aware crop at neutral and the glass at every zoom.
        const bool neutral=zoom==1 && !panX && !panY;
        float step=1/zoom;
        auto start=[&](int full, int window, int initial, float pan) {
            float middle=initial+.5f*window*(1-step);
            float edge=pan>0 ? 0.f : full-window*step;
            return scenery::air::mix(middle,edge,std::abs(pan))+.5f*(step-1);
        };
        float left=start(stride,box.width,origin%stride,panX);
        float top=start(rows,box.height,origin/stride,panY);
        const auto& mask=renderer.glassMask();
        for (int y=0; y<box.height; ++y) for (int x=0; x<box.width; ++x) {
            int i=(box.top+y)*w+box.left+x;
            if (!mask[i]) continue;
            auto b=neutral ? outside[origin+y*stride+x]
                           : sample(outside.data(),left+x*step,top+y*step);
            room[i]=surface[y*box.width+x].blend(src[i],b);
        }
    }

    const Pixel* background(const Pixel* src, double t, float zoom, float x, float y) {
        if (room.empty()) return src;
        if (exterior) {
            exterior->render(plate.data(),frame.data(),t,strength,atmosphere,0,nullptr,0);
            composite(src,frame,zoom,x,y);
        }
        return room.data();
    }
};
}

extern "C" {
// Qt preview interface. Do not allow C++ exceptions to cross either C ABI.
int scene_view_size(int scene, int w, int h, int* size) {
    auto box=bounds(scene,w,h);
    size[0]=box.width; size[1]=box.height;
    return box.width>0;
}

Composite *scene_create(const Pixel *src, int w, int h, int scene, int seed, const Pixel* view,
                        int ew, int eh, int id, float sway, float air) {
    if (!src || w < 2 || h < 2 || scene < 1 || scene > scenery::lastScene || seed < 1 || seed > 65535) return nullptr;
    try {
        auto motion=std::make_unique<Composite>(src,w,h,scene,seed);
        if (view && !motion->attach(src,h,seed,view,ew,eh,id,sway,air)) return nullptr;
        return motion.release();
    } catch (...) {
        return nullptr;
    }
}

void scene_destroy(Composite *motion) { delete motion; }

int scene_frame(Composite *motion, const Pixel *src, Pixel *dst, double t,
                float strength, float atmosphere, int mode, int weather, float intensity,
                int aurora, float brightness, float zoom, float x, float y,
                int finish, int tint, int style, float steam, float reflection, double cooling,
                const float* colors, const float* layers, int count, const uint8_t* fg) {
    if (!motion || !src || !dst || !std::isfinite(t) || !std::isfinite(strength)
        || !std::isfinite(atmosphere) || !std::isfinite(intensity) || !std::isfinite(brightness)
        || !std::isfinite(cooling) || !std::isfinite(steam) || !std::isfinite(reflection)
        || !(zoom>=1 && zoom<=4 && std::abs(x)<=1 && std::abs(y)<=1)) return 0;
    try {
        // Only steam cools on the unwrapped clock. A bath's strength
        // controls the water, independently of its vapor layer.
        if (cooling>0) {
            float heat=firelight::smooth(4*(1-t/cooling));
            if (motion->renderer.kitchen()) strength*=heat;
            else steam*=heat;
        }
        t = std::fmod(t, 16.);
        if (t<0) t+=16.;
        // Four numbers a layer: kind, amount, depth and wind. The first
        // layer takes its kind and amount from weather and intensity, which
        // timeline cues may animate.
        std::array<scenery::air::Layer, 8> sky{};
        int n = std::clamp(layers ? count : 0, 0, int(sky.size()));
        for (int k=0; k<n; ++k) {
            const float* v = layers+4*k;
            if (!std::isfinite(v[0]) || !std::isfinite(v[1]) || !std::isfinite(v[2]) || !std::isfinite(v[3])) return 0;
            sky[k] = {std::clamp(int(v[0]),0,scenery::air::Kinds-1), std::clamp(v[1],0.f,1.f),
                      std::clamp(int(v[2]),0,2), std::clamp(v[3],-1.f,1.f)};
        }
        n = std::max(n, 1);
        sky[0].kind = std::clamp(weather, 0, scenery::air::Kinds-1);
        sky[0].amount = std::clamp(intensity, 0.f, 1.f);
        motion->renderer.render(motion->background(src,t,zoom,x,y), dst, t, std::clamp(strength, 0.f, motion->renderer.kitchen()?1.5f:1.f),
                       std::clamp(atmosphere, 0.f, 1.f), std::clamp(mode, 0, 2),
                       sky.data(), n,
                       std::clamp(aurora, 0, colors ? 255 : 3), std::clamp(brightness, 0.f, 1.f),
                       {std::clamp(finish,0,3), std::clamp(tint,0,3), std::clamp(style,0,2),
                        std::clamp(steam,0.f,1.5f), std::clamp(reflection,0.f,1.f)}, colors, fg);
        return 1;
    } catch (...) {
        return 0;
    }
}
}

namespace {
struct Filter {
    unsigned w, h;
    std::unique_ptr<Composite> motion;
    std::string params;
    int scene = 0, seed = 0, mode = 0, weather = 0, slot = -1, aurora = 0;
    float strength = 0, atmosphere = 0, intensity = 0, brightness = 0;
    float zoom = 1, panX = 0, panY = 0;
    scenery::estate::Bath bath{};
    double offset = 0, speed = 1, cooling = 0;
    double cueStart = 0, cueLength = 0;
    std::array<float, northern::Palette::values> palette{};
    bool built = false;
    int initialWeather = 0, finalWeather = 0;
    float initialLevel = 0, finalLevel = 0, variation = 0;
    bool ready = false;
    // Optional weather layers after "_W_": count, four numbers a layer, and
    // the slot of a foreground mask file or -1.
    std::vector<float> layers;
    int maskSlot = -1;
    std::vector<uint8_t> foreground;

    Filter(unsigned width, unsigned height) : w(width), h(height) {}

    // Numeric parameters come from scenery_native.filter_expression.
    void configure(const char *values) {
        motion.reset();
        params = values ? values : "";
        std::string fields = params, sky;
        layers.clear();
        maskSlot = -1;
        foreground.clear();
        if (auto at = fields.find("_W_"); at != std::string::npos) {
            sky = fields.substr(at+3);
            fields.resize(at);
            std::replace(sky.begin(), sky.end(), '_', ' ');
            std::istringstream weather(sky);
            int count = 0;
            if (weather >> count && count >= 1 && count <= 8) {
                layers.resize(4*count);
                for (auto& v : layers)
                    if (!(weather >> v)) { layers.clear(); break; }
                if (!(weather >> maskSlot)) maskSlot = -1;
            }
        }
        std::replace(fields.begin(), fields.end(), '_', ' ');
        std::istringstream in(fields);
        ready = (in >> scene >> seed >> strength >> atmosphere >> mode >> weather >> intensity
                    >> offset >> speed)
                && speed >= .5 && speed <= 2;
        if (!(in >> slot)) slot=-1;
        if (!(in >> aurora >> brightness)) aurora=0;
        if (!(in >> zoom >> panX >> panY)) { zoom=1; panX=panY=0; }
        if (!(in >> cueStart >> cueLength >> initialWeather >> initialLevel
                 >> finalWeather >> finalLevel >> variation)) cueLength=0;
        if (!(in >> bath.finish >> bath.tint >> bath.style >> bath.steam >> bath.reflection)) bath={};
        if (!(in >> cooling)) cooling=0;
        built = true;
        for (auto& v : palette) built = built && bool(in >> v);
    }

    void updateWeather(double t) {
        if (!(cueLength>0)) return;
        // Use the timeline clock, even while the scenery source loops.
        double elapsed=t+cueStart;
        double u=std::clamp(elapsed/cueLength,0.,1.);
        float mix=static_cast<float>(u*u*(3-2*u));
        if (initialWeather==finalWeather) {
            weather=initialWeather;
            intensity=initialLevel+(finalLevel-initialLevel)*mix;
        } else if (!initialWeather || (!finalWeather && mix>=1)) {
            weather=finalWeather;
            intensity=finalLevel*mix;
        } else if (!finalWeather) {
            weather=initialWeather;
            intensity=initialLevel*(1-mix);
        } else {
            // Fade through clear air instead of switching particle types abruptly.
            weather=mix<.5f ? initialWeather : finalWeather;
            intensity=mix<.5f ? initialLevel*(1-2*mix) : finalLevel*(2*mix-1);
        }
        double gust=.15*std::sin(elapsed*.43+seed)+.08*std::sin(elapsed*1.18+seed*.31);
        intensity*=static_cast<float>(1+gust*variation);
    }

    void prepare(const Pixel* src) {
        if (maskSlot >= 0) {
            // A frame-sized 8-bit coverage written next to the view plate.
            std::ifstream file("weather-"+std::to_string(maskSlot)+".mask",std::ios::binary);
            unsigned mw=0, mh=0;
            if (file >> mw >> mh && file.get()=='\n' && mw==w && mh==h) {
                foreground.resize(size_t(w)*h);
                if (!file.read(reinterpret_cast<char*>(foreground.data()),foreground.size()))
                    foreground.clear();
            }
        }
        std::vector<Pixel> pixels;
        int ew=0,eh=0,id=0;
        float sway=0,air=0;
        if (slot>=0) {
            std::ifstream file("view-"+std::to_string(slot)+".rgba",std::ios::binary);
            if (!(file>>ew>>eh>>id>>sway>>air) || file.get()!='\n' ||
                ew<=0 || eh<=0 || ew>16384 || eh>16384) return;
            pixels.resize(ew*eh);
            if (!file.read(reinterpret_cast<char*>(pixels.data()),pixels.size()*sizeof(Pixel))) return;
        }
        motion.reset(scene_create(src,w,h,scene,seed,pixels.empty()?nullptr:pixels.data(),
                                  ew,eh,id,sway,air));
    }
};
}

// Minimal frei0r v1 filter ABI, as in firelight.cpp.
extern "C" {
struct PluginInfo {
    const char *name, *author;
    int type, model, api, major, minor, count;
    const char *description;
};
struct ParamInfo { const char *name; int type; const char *description; };
int f0r_init() { return 1; }
void f0r_deinit() {}
void f0r_get_plugin_info(PluginInfo *info) {
    *info = {"Scenery", "Embercut", 0, 1, 1, 1, 0, 1, "Animated photographic scenes"};
}
void f0r_get_param_info(ParamInfo *info, int) { *info = {"Scene", 4, "Scene motion controls"}; }
void *f0r_construct(unsigned w, unsigned h) { return new (std::nothrow) Filter{w, h}; }
void f0r_destruct(void *ptr) { delete static_cast<Filter*>(ptr); }
void f0r_set_param_value(void *ptr, void *param, int) {
    auto &filter = *static_cast<Filter*>(ptr);
    try {
        filter.configure(*static_cast<char**>(param));
    } catch (...) {
        filter.ready = false;
    }
}
void f0r_get_param_value(void *ptr, void *param, int) {
    *static_cast<char**>(param) = static_cast<Filter*>(ptr)->params.data();
}
void f0r_update(void *ptr, double t, const uint32_t *in, uint32_t *out) {
    auto &filter = *static_cast<Filter*>(ptr);
    auto src = reinterpret_cast<const Pixel*>(in);
    auto dst = reinterpret_cast<Pixel*>(out);
    // The filter runs just after looping the source frame, before camera moves.
    // Every input is therefore the same still and needs analysis only once.
    if (filter.ready && !filter.motion) {
        try { filter.prepare(src); } catch (...) { filter.ready=false; }
        filter.ready = bool(filter.motion);
    }
    filter.updateWeather(t);
    if (!filter.ready || !scene_frame(filter.motion.get(), src, dst, filter.offset + t * filter.speed,
                                     filter.strength, filter.atmosphere, filter.mode,
                                     filter.weather, filter.intensity, filter.aurora, filter.brightness,
                                     filter.zoom, filter.panX, filter.panY,
                                     filter.bath.finish, filter.bath.tint, filter.bath.style,
                                     filter.bath.steam, filter.bath.reflection, filter.cooling,
                                     filter.built ? filter.palette.data() : nullptr,
                                     filter.layers.empty() ? nullptr : filter.layers.data(),
                                     int(filter.layers.size()/4),
                                     filter.foreground.empty() ? nullptr : filter.foreground.data())) {
        std::memcpy(out, in, sizeof(Pixel) * filter.w * filter.h);
    }
}
}
