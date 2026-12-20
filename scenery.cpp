// Both preview and export draw the same instant from an unmodified RGBA still.
#include "frame.hpp"
#include "glazing.hpp"
#include "scenes.hpp"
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
    int w=0, stride=0, origin=0;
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

    void composite(const Pixel* src, const std::vector<Pixel>& outside) {
        const auto& mask=renderer.glassMask();
        for (int y=0; y<box.height; ++y) for (int x=0; x<box.width; ++x) {
            int i=(box.top+y)*w+box.left+x;
            if (!mask[i]) continue;
            auto b=outside[origin+y*stride+x];
            room[i]=surface[y*box.width+x].blend(src[i],b);
        }
    }

    const Pixel* background(const Pixel* src, double t) {
        if (room.empty()) return src;
        if (exterior) {
            exterior->render(plate.data(),frame.data(),t,strength,atmosphere,0,0,0.f);
            composite(src,frame);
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
                int aurora, float brightness) {
    if (!motion || !src || !dst || !std::isfinite(t) || !std::isfinite(strength)
        || !std::isfinite(atmosphere) || !std::isfinite(intensity) || !std::isfinite(brightness)) return 0;
    try {
        t = std::fmod(t, 16.);
        if (t<0) t+=16.;
        motion->renderer.render(motion->background(src,t), dst, t, std::clamp(strength, 0.f, 1.f),
                       std::clamp(atmosphere, 0.f, 1.f), std::clamp(mode, 0, 2),
                       std::clamp(weather, 0, 5), std::clamp(intensity, 0.f, 1.f),
                       std::clamp(aurora, 0, 3), std::clamp(brightness, 0.f, 1.f));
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
    double offset = 0, speed = 1;
    bool ready = false;

    Filter(unsigned width, unsigned height) : w(width), h(height) {}

    // Numeric parameters come from scenery_native.filter_expression.
    void configure(const char *values) {
        motion.reset();
        params = values ? values : "";
        std::string fields = params;
        std::replace(fields.begin(), fields.end(), '_', ' ');
        std::istringstream in(fields);
        ready = (in >> scene >> seed >> strength >> atmosphere >> mode >> weather >> intensity
                    >> offset >> speed)
                && speed >= .5 && speed <= 2;
        if (!(in >> slot)) slot=-1;
        if (!(in >> aurora >> brightness)) aurora=0;
    }

    void prepare(const Pixel* src) {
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
    if (!filter.ready || !scene_frame(filter.motion.get(), src, dst, filter.offset + t * filter.speed,
                                     filter.strength, filter.atmosphere, filter.mode,
                                     filter.weather, filter.intensity, filter.aurora, filter.brightness)) {
        std::memcpy(out, in, sizeof(Pixel) * filter.w * filter.h);
    }
}
}
