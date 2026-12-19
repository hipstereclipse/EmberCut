// Both preview and export draw the same instant from an unmodified RGBA still.
#include "frame.hpp"
#include "panes.hpp"
#include "scenes.hpp"
#include <cstring>
#include <fstream>
#include <memory>
#include <new>
#include <sstream>
#include <string>

using scenery::SceneMotion;

namespace {
struct Aperture {
    int left, top, width, height;
};

// All visible panes share one projection, including a bay with several
// sashes. The narrow border leaves room for subpixel coverage at the edges.
Aperture bounds(int scene, int w, int h) {
    int left=w, top=h, right=0, bottom=0;
    for (int y=0; y<h; ++y) for (int x=0; x<w; ++x) {
        if (!scenery::glass(scene,(x+.5f)/w,(y+.5f)/h)) continue;
        left=std::min(x,left); top=std::min(y,top);
        right=std::max(x+1,right); bottom=std::max(y+1,bottom);
    }
    if (left>=right) return {};
    left=std::max(0,left-1); top=std::max(0,top-1);
    return {left,top,std::min(w,right+1)-left,std::min(h,bottom+1)-top};
}

// An optional second outdoor scene plays behind the glass. The camera,
// precipitation and indoor light all see the combined exposure.
struct Composite {
    SceneMotion renderer;
    std::unique_ptr<SceneMotion> exterior;
    std::vector<Pixel> room, plate, frame;
    std::vector<uint8_t> transmission;
    Aperture box{};
    int w=0, stride=0, origin=0;
    float strength=0, atmosphere=0;

    Composite(const Pixel* src, int width, int height, int scene, int seed)
        : renderer(src,width,height,scene,seed), w(width) {}

    bool attach(const Pixel* src, int h, int scene, int seed, const Pixel* photo,
                int ew, int eh, int id, float sway, float air) {
        box=bounds(scene,w,h);
        if (!box.width || ew<box.width || eh<box.height || ew>16384 || eh>16384 ||
            id<0 || id>14 || id==4 || id==6) return false;
        room.assign(src,src+w*h);
        plate.assign(photo,photo+ew*eh);
        stride=ew;
        origin=(eh-box.height)/2*ew+(ew-box.width)/2;
        if (id) {
            exterior=std::make_unique<SceneMotion>(plate.data(),ew,eh,id,seed);
            frame.resize(ew*eh);
            strength=sway;
            atmosphere=air;
        }
        transmission.reserve(box.width*box.height);
        for (int y=box.top; y<box.top+box.height; ++y)
            for (int x=box.left; x<box.left+box.width; ++x) {
                float u=(x+.5f)/w, v=(y+.5f)/h;
                float a=0;
                for (float j : {-.25f,.25f}) for (float i : {-.25f,.25f})
                    if (scenery::glass(scene,u+i/w,v+j/h)) a+=.24f;
                if (a) {
                    // A soft penumbra beside the wood, and a small portion
                    // of the room's original reflected light on the glass.
                    float dx=1.f/1600, dy=1.f/900;
                    if (!scenery::glass(scene,u-dx,v) || !scenery::glass(scene,u+dx,v) ||
                        !scenery::glass(scene,u,v-dy) || !scenery::glass(scene,u,v+dy)) a*=.88f;
                    if (!scenery::glassDetail(scene,u,v,src[y*w+x])) a=0;
                }
                transmission.push_back(uint8_t(255*a+.5f));
            }
        if (!exterior) composite(src,plate);
        return true;
    }

    void composite(const Pixel* src, const std::vector<Pixel>& outside) {
        for (int y=0; y<box.height; ++y) for (int x=0; x<box.width; ++x) {
            int a=transmission[y*box.width+x];
            if (!a) continue;
            Pixel b=outside[origin+y*stride+x];
            a=(a*b.a+127)/255;
            int i=(box.top+y)*w+box.left+x;
            auto mix=[a](int c,int d){return uint8_t(((255-a)*c+a*d+127)/255);};
            room[i]={mix(src[i].r,b.r),mix(src[i].g,b.g),mix(src[i].b,b.b),src[i].a};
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
    if (!src || w < 2 || h < 2 || scene < 1 || scene > 48 || seed < 1 || seed > 65535) return nullptr;
    try {
        auto motion=std::make_unique<Composite>(src,w,h,scene,seed);
        if (view && !motion->attach(src,h,scene,seed,view,ew,eh,id,sway,air)) return nullptr;
        return motion.release();
    } catch (...) {
        return nullptr;
    }
}

void scene_destroy(Composite *motion) { delete motion; }

int scene_frame(Composite *motion, const Pixel *src, Pixel *dst, double t,
                float strength, float atmosphere, int mode, int weather, float intensity) {
    if (!motion || !src || !dst || !std::isfinite(t) || !std::isfinite(strength)
        || !std::isfinite(atmosphere) || !std::isfinite(intensity)) return 0;
    try {
        t = std::fmod(t, 16.);
        if (t<0) t+=16.;
        motion->renderer.render(motion->background(src,t), dst, t, std::clamp(strength, 0.f, 1.f),
                       std::clamp(atmosphere, 0.f, 1.f), std::clamp(mode, 0, 2),
                       std::clamp(weather, 0, 5), std::clamp(intensity, 0.f, 1.f));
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
    int scene = 0, seed = 0, mode = 0, weather = 0, slot = -1;
    float strength = 0, atmosphere = 0, intensity = 0;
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
                                     filter.weather, filter.intensity)) {
        std::memcpy(out, in, sizeof(Pixel) * filter.w * filter.h);
    }
}
}
