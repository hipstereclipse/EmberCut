#pragma once
#include "frame.hpp"
#include <random>

namespace scenery {

// A stand of rooted, bending trees. The sky and distant terrain have a
// separate, stationary exposure underneath the moving needles.
class Canopy {
    // Locations on the 1672 x 941 plates, from leader to root collar.
    struct Tree {
        float x, top, base, radius, lean, compliance;
    };
    struct Mode {
        float delay, phase, resonance, compliance;
    };
    struct Pose {
        float bend, twist, lift, flutter;
    };
    struct Joint {
        int vertex, tree;
        float bend, rotate, shorten, depth, tip, needles;
    };
    int w, h, step, cols, rows;
    std::vector<Mode> modes;
    std::vector<Joint> joints;
    std::vector<Pixel> needles, backdrop;

    static float smooth(float x) {
        x = std::clamp(x,0.f,1.f);
        return x*x*(3-2*x);
    }

    // The warm backlit foliage of both stands can be separated from the
    // cooler light behind it. Estimate the local background through nearby
    // gaps and solve C = F + (1-alpha)B for premultiplied needle colours F.
    void separate(const Pixel* src, bool autumn) {
        auto key = [autumn](Pixel p) { return autumn ? int(p.b)-p.r*3/8 : int(p.b)-p.g/8; };
        const int cutoff = autumn ? 68 : 33;
        needles.resize(w*h);
        backdrop.resize(w*h);
        struct Sum {
            int r{},g{},b{},count{};
            void add(Pixel p, int a) {
                r+=p.r*a; g+=p.g*a; b+=p.b*a; count+=a;
            }
            void slide(Sum a, Sum z) {
                r+=a.r-z.r; g+=a.g-z.g; b+=a.b-z.b; count+=a.count-z.count;
            }
            Pixel average() const {
                return {uint8_t((r+count/2)/count),uint8_t((g+count/2)/count),uint8_t((b+count/2)/count),255};
            }
        };
        // Sliding sums over the exposed sky and rock. Favour cooler samples
        // to keep the colours of the needles out of the inferred background.
        int radius = std::min(50,step*2);
        std::vector<Sum> columns(w+2*radius+2);
        for (int y=-radius; y<h; ++y) {
            for (int x=0; x<w; ++x) {
                auto update = [&](int row,int sign) {
                    auto p = src[row*w+x];
                    int weight = std::clamp((key(p)-cutoff) * 3 / 10,0,24);
                    columns[x+radius+1].add(p,sign*weight*weight);
                };
                if (y+radius<h) update(y+radius,1);
                if (y>radius) update(y-radius-1,-1);
            }
            if (y<0) continue;
            Sum sky;
            for (int j=1; j<=2*radius; ++j) sky.slide(columns[j],{});
            for (int x=0; x<w; ++x) {
                sky.slide(columns[x+2*radius+1],columns[x]);
                int i = y*w+x;
                Pixel c = src[i];
                // The sunlit leader on the far right crosses a much darker,
                // blue ridge. Use its amber rim to resolve that overlap.
                bool ridge = !autumn && x*1672>w*1460 && y*941<h*450;
                if (ridge && c.r<=c.b+3) {
                    backdrop[i] = c;
                    continue;
                }
                if (sky.count<29) { // Solid interior of the crown
                    needles[i] = backdrop[i] = c;
                    continue;
                }
                int k = key(c);
                Pixel bg = sky.average();
                int high = std::max(cutoff,key(bg));
                if (k>cutoff && !ridge) {
                    // Keep mountain edges stationary and carry the thin
                    // backlit rim along with its neighbouring dark twig.
                    int low = std::min({key(src[y*w+std::max(x-1,0)]),
                                        key(src[y*w+std::min(x+1,w-1)]),
                                        key(src[std::max(y-1,0)*w+x]),
                                        key(src[std::min(y+1,h-1)*w+x])});
                    if (high>84 && x>=2 && x+2<w)
                        low=std::min({low,key(src[i-2]),key(src[i+2])});
                    if ((low>cutoff+8 && low>high/2) || (k>=high*9/10 && low>k*3/4)) {
                        backdrop[i] = c;
                        continue;
                    }
                }
                // Keep enough opacity to reproduce both dark bark and the
                // brightest gold highlights without negative RGB at the edges.
                int clear = std::clamp(255*(k-6)/(high-6),0,255);
                auto limit = [&](int a, int b) {
                    if (a < b) clear = std::min(clear,255*a/b);
                    if (a > b) clear = std::min(clear,255*(255-a)/(255-b));
                };
                limit(c.r,bg.r); limit(c.g,bg.g); limit(c.b,bg.b);
                auto foreground = [clear](int a, int b) { return uint8_t(a-(b*clear+127)/255); };
                needles[i] = {foreground(c.r,bg.r),foreground(c.g,bg.g),foreground(c.b,bg.b),
                              uint8_t(255-clear)};
                backdrop[i] = bg;
            }
        }
    }

    // Precompute the projected branch geometry on a fine lattice. The
    // deflection of a clamped stem under a crown load is u²(3-u)/2. Its
    // slope rotates the attached limbs. Integrating half the squared slope
    // gives the small loss of projected height as the trunk bends.
    void plant(Tree tree, bool autumn, std::minstd_rand& rng, std::vector<float>& weights) {
        std::uniform_real_distribution<float> phase(0,6.2831853f);
        int index = int(modes.size());
        modes.push_back({.0027f*tree.x + .0008f*tree.base + .06f*phase(rng),
                         phase(rng), 4+std::floor(.46f*phase(rng)), tree.compliance});
        const float sx = w/1672.f, sy = h/941.f;
        float length = tree.base-tree.top;
        for (int y=0; y<rows; ++y) {
            float fromTip = y*step/sy-tree.top;
            if (fromTip < -22 || fromTip > length) continue;
            float u = std::clamp(1-fromTip/length,0.f,1.f);
            float axis = tree.x+(1-u)*tree.lean;
            float width = tree.top < -130 ? tree.radius :
                          std::min(tree.radius,(autumn ? 24.f : 15.f)+.5f*std::max(fromTip,0.f));
            float feather = std::min(42.f,14.f+width*.15f);
            float weight = smooth((fromTip+22)/16)*smooth(u*4);
            float bend = length*u*u*(3-u)*.5f;
            float slope = 1.5f*u*(2-u);
            float shorten = length*u*u*u*(1.5f-1.125f*u+.225f*u*u);
            for (int x=0; x<cols; ++x) {
                float arm = x*step/sx-axis;
                float a = weight*smooth(1+(width-std::abs(arm))/feather);
                if (!a) continue;
                // Whorls of limbs spiral round the stem. As a bough turns
                // towards the viewer, projected travel depends on its depth.
                float branch = (fromTip+.19f*std::abs(arm)) / length;
                float azimuth = 68*branch + (arm<0 ? 2.4f : 0.f);
                float tip = arm*std::min(1.f,std::abs(arm)/width);
                float depth = tip*std::sin(azimuth);
                float flutter = tip*std::cos(165*branch+.027f*arm);
                int v = y*cols+x;
                weights[v] += a;
                joints.push_back({v,index,sx*a*bend,sy*a*slope*arm,sy*a*shorten,
                                  sx*a*depth,sy*a*tip,sy*a*flutter});
            }
        }
    }

    // Bilinear sampling of the premultiplied moving layer, followed by
    // compositing over the fixed exposure at the destination pixel.
    Pixel expose(int i, float px, float py) const {
        px = std::clamp(px,0.f,float(w-1));
        py = std::clamp(py,0.f,float(h-1));
        int x = std::min(int(px),w-2), y = std::min(int(py),h-2);
        int fx = int((px-x)*256), fy = int((py-y)*256);
        const Pixel* p = &needles[y*w+x];
        // Four independent 8.8 fixed-point channels in one machine word.
        constexpr uint64_t mask = 0x00ff00ff00ff00ffULL;
        auto lanes = [](Pixel c) {
            uint32_t rgba = c.r | (c.g<<8) | (c.b<<16) | (uint32_t(c.a)<<24);
            return (uint64_t(rgba)<<24 | rgba)&mask; // R B G A
        };
        constexpr uint64_t half = 0x0080008000800080ULL;
        auto lerp = [](uint64_t a,uint64_t b,int f) {
            return ((a*(256-f)+b*f+half)>>8)&mask;
        };
        auto top = lerp(lanes(p[0]),lanes(p[1]),fx);
        auto bottom = lerp(lanes(p[w]),lanes(p[w+1]),fx);
        auto out = lerp(top,bottom,fy);
        if ((out>>48)<255) {
            auto bg = lanes(backdrop[i])*(255-(out>>48))+half;
            out += ((bg+((bg>>8)&mask))>>8)&mask;
        }
        return {uint8_t(out),uint8_t(out>>32),uint8_t(out>>16),255};
    }

public:
    Canopy(const Pixel* src, int width, int height, int scene, int seed)
        : w(width), h(height), step(std::max(2,int(w/334.f+.5f))),
          cols((w+step-1)/step+1), rows((h+step-1)/step+1) {
        if ((scene!=8 && scene!=9) || w<2 || h<2) return;
        static constexpr Tree firs[] = {
            {23,310,617,56,5,.90f}, {57,347,653,75,7,1.1f},
            {265,121,746,175,10,1}, {420,582,729,34,2,1},
            {499,580,769,43,1,.9f}, {526,573,763,50,-3,1},
            {581,543,840,83,5,1.15f}, {716,383,862,151,9,1},
            {958,622,898,75,2,1}, {1018,610,908,65,1,1.1f},
            {1073,561,928,70,-4,1}, {1122,493,950,76,4,1.1f},
            {1179,516,970,113,6,1}, {1286,806,980,45,2,1},
            {1536,394,1040,226,6,.95f}
        };
        static constexpr Tree larches[] = {
            {260,-183,370,419,0,.32f}, {380,290,484,64,-2,1},
            {718,34,606,148,8,.96f}, {901,-72,659,207,15,1.02f},
            {1194,291,744,115,10,1}, {1330,411,772,90,4,1.2f},
            {1428,550,795,42,0,1}, {1465,502,814,83,6,1.22f},
            {1532,731,849,36,0,1}
        };
        std::minstd_rand rng(seed);
        std::vector<float> weights(cols*rows);
        if (scene==8) for (Tree tree : firs) plant(tree,false,rng,weights);
        else for (Tree tree : larches) plant(tree,true,rng,weights);
        for (auto& j : joints) {
            float scale = 1/std::max(1.f,weights[j.vertex]);
            j.bend *= scale; j.rotate *= scale; j.shorten *= scale;
            j.depth *= scale; j.tip *= scale; j.needles *= scale;
        }
        separate(src,scene==9);
    }

    void draw(const Pixel*, Pixel* dst, double t, float strength) const {
        if (strength<=0 || modes.empty()) return;
        float angle = float(std::fmod(t,16.)*6.28318530718/16.);
        std::vector<Pose> poses;
        for (auto tree : modes) {
            // A travelling gust excites the stems together, but each tree
            // rings at its own frequency. Integer modes close the 16 s loop.
            float a = angle-tree.delay;
            float force = .58f*std::sin(2*a)+.28f*std::sin(3*a+.45f)
                        + .14f*std::sin(5*a+1.15f);
            float ring = tree.resonance*angle+tree.phase;
            float gain = strength*tree.compliance;
            poses.push_back({gain*(.030f*force+.006f*std::sin(ring)),
                             gain*(.016f*force+.013f*std::cos(ring)),
                             gain*(.014f*std::sin(6*a)+.009f*std::cos(ring+a)),
                             gain*.006f*std::sin(13*a+tree.phase)});
        }
        std::vector<Point> mesh(cols*rows);
        for (const auto& j : joints) {
            auto p = poses[j.tree];
            Point& d = mesh[j.vertex];
            d.x += p.bend*j.bend + p.twist*j.depth;
            d.y += p.bend*(j.rotate+p.bend*j.shorten) + p.lift*j.tip + p.flutter*j.needles;
        }
        for (int y=0; y<h; ++y) {
            const Point* line = &mesh[(y/step)*cols];
            float v = float(y%step)/step;
            auto at = [&](int i) {
                Point a = line[i], b = line[i+cols];
                return Point{a.x+v*(b.x-a.x),a.y+v*(b.y-a.y)};
            };
            Point a = at(0);
            for (int start=0; start<w; start+=step) {
                Point b = at(start/step+1);
                if (a.x || a.y || b.x || b.y) {
                    float dx = (b.x-a.x)/step, dy = (b.y-a.y)/step;
                    for (int x=start; x<std::min(w,start+step); ++x)
                        dst[y*w+x] = expose(y*w+x,x-a.x-(x-start)*dx,y-a.y-(x-start)*dy);
                }
                a = b;
            }
        }
    }
};

} // namespace scenery
