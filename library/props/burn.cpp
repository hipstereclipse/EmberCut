// One-way combustion states for retiming in the editor. Build with
// render-burn.sh. Input plates are 804 x 268 RGBA. Output 960 x 960 RGBA.
// The hot gases and sparks have their own independent clock and are not
// baked into these states. Geometry is sampled at twice display resolution.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
using namespace std;
constexpr int W = 804, H = 268, TW = 860, TH = 320, ox = 28;
struct Pixel {
    uint8_t r, g, b, a;
};
struct Color {
    float r = 0, g = 0, b = 0, a = 0;
    Color operator+(Color x) const { return {r + x.r, g + x.g, b + x.b, a + x.a}; }
    Color operator*(float x) const { return {r * x, g * x, b * x, a * x}; }
    Color over(Color bg) const { return *this + bg * (1 - a); }
};
float sat(float x) { return clamp(x, 0.f, 1.f); }
float sq(float x) { return x * x; }
float step(float a, float b, float x) {
    float f = sat((x - a) / (b - a));
    return f * f * (3 - 2 * f);
}
float mix(float a, float b, float u) { return a + (b - a) * u; }
float bell(float x, float y) { return expf(-x * x - y * y); }
Pixel straight(Color c) {
    if (c.a < .5f / 255)
        return {};
    auto byte = [](float f) { return uint8_t(clamp(f + .5f, 0.f, 255.f)); };
    return {byte(c.r / c.a), byte(c.g / c.a), byte(c.b / c.a), byte(c.a * 255)};
}
float grainHash(int x, int y) {
    uint32_t h = x * 0x9e3779b9U + y * 0x8da6b343U;
    h ^= h >> 16;
    h *= 0x7feb352dU;
    h ^= h >> 15;
    h *= 0x846ca68bU;
    h ^= h >> 16;
    return (h >> 8) * (1.f / 16777216.f);
}
float noise(float x, float y) {
    int i = int(floorf(x)), j = int(floorf(y));
    float u = step(0, 1, x - i), v = step(0, 1, y - j);
    return mix(mix(grainHash(i, j), grainHash(i + 1, j), u),
               mix(grainHash(i, j + 1), grainHash(i + 1, j + 1), u), v);
}
// Pairs of nearest grain cells give a stable graph of shrinkage cracks.
// The cells stretch along the grain, with smaller transverse fractures.
float fracture(float x, float y) {
    int i = int(floorf(x)), j = int(floorf(y));
    float a = 20, b = 20;
    for (int v = j - 1; v <= j + 1; v++)
        for (int u = i - 1; u <= i + 1; u++) {
            float d =
                sq(x - u - .08f - .84f * grainHash(u, v)) + sq(y - v - .08f - .84f * grainHash(v, u + 1));
            if (d < a) {
                b = a;
                a = d;
            } else if (d < b)
                b = d;
        }
    return sqrtf(b) - sqrtf(a);
}
enum Wood { Birch, Oak, Pine };
struct Point {
    float x, y;
};
template <size_t N> float edge(const Point (&p)[N], float x) {
    for (size_t i = 1; i < N; i++)
        if (x <= p[i].x)
            return mix(p[i - 1].y, p[i].y, sat((x - p[i - 1].x) / (p[i].x - p[i - 1].x)));
    return p[N - 1].y;
}
// Articulated pieces are separated on the actual end-grain and bark
// silhouettes. The deeper logs can settle behind the front sticks.
int indexOf(Wood type, float x, float y) {
    float rough = 2 * (noise(x * .19f, y * .3f) - .5f);
    if (type == Birch) {
        static constexpr Point top[] = {{166, 83},  {187, 116}, {270, 126}, {360, 131},
                                        {448, 150}, {496, 131}, {584, 122}, {666, 109}};
        if (x >= 177 && x < 665 && y < edge(top, x) + rough) {
            return x < 429 - .35f * y + rough * 4 ? 2 : 3;
        }
        static constexpr Point lower[] = {{0, 239},   {80, 241},  {136, 227}, {276, 202}, {382, 179},
                                          {408, 174}, {522, 223}, {691, 247}, {766, 239}};
        if (y < edge(lower, x) + rough)
            return x < 389 ? 0 : 1;
        return -1;
    }
    if (type == Oak) {
        static constexpr Point trunk[] = {{47, 122},  {96, 133},  {162, 125}, {216, 145}, {267, 158},
                                          {329, 142}, {367, 169}, {418, 173}, {493, 190}, {532, 179},
                                          {571, 148}, {635, 164}, {706, 159}};
        if (x > 51 && x < 708 && y < edge(trunk, x) + rough) {
            if (x < 241 - y * .17f + rough * 4)
                return 2;
            if (x < 538 - y * .42f + rough * 3)
                return 3;
            return 4;
        }
        if (x < 209 && y < 243)
            return 0;
        if (x > 546 && y < 211 + .12f * (x - 555))
            return 1;
        return -1;
    }
    if (x < 357 && y < 296 - .60f * x + rough && x < 383 - .63f * y)
        return 0;
    if (x > 437 && y < .61f * (x - 454) + 81 + rough && x < 736)
        return 1;
    if (x > 151 && x < 458 && y < 384 - .695f * x + rough && y < 212)
        return 2;
    if (x > 352 && x < 558 && y < 1.04f * (x - 342) + 87 && y > 1.08f * (x - 356) + 63 && y < 221)
        return 3;
    if (y < 215)
        return 4;
    return -1;
}
struct Joint {
    float x, y, grain, delay, dx, dy, spin;
};
constexpr Joint joints[][5] = {{{174, 168, -.17, 0, 18, 32, .08},
                                {552, 180, .08, .08f, -9, 33, -.09},
                                {288, 85, .11, .18f, -20, 79, -.26},
                                {512, 85, .10, .21f, 8, 91, .15},
                                {}},
                               {{94, 169, -.38, .02f, 18, 16, .12},
                                {627, 186, .3, .04f, -11, 27, -.08},
                                {142, 81, .15, .13f, -12, 88, -.29},
                                {346, 105, .17, .18f, -6, 68, .16},
                                {565, 113, .04, .25f, 12, 66, -.23}},
                               {{172, 119, -.57, .09f, 22, 44, .41},
                                {572, 148, .55, .14f, -28, 37, -.41},
                                {287, 113, -.81, .04f, 36, 63, .55},
                                {452, 149, .87, 0, 26, 33, -.53},
                                {472, 185, .04, .01f, -13, 19, .04}}};
struct Grain {
    Color original;
    float thickness, fissure, ash, phase, pore, heat;
    int id;
};
struct State {
    float frame, ignite, active, collapse, finale;
    State(float n)
        : frame(n), ignite(step(0, 17, n)), active(step(8, 44, n)), collapse(step(50, 136, n)),
          finale(step(116, 136, n)) {}
};
using Image = vector<Color>;
Color ember(Pixel p, float amount) {
    float hot = sat((p.r - 1.4f * p.g - 24) / 133);
    float c = .29f * (p.r + p.g + p.b);
    Color cold = {.36f * c, .30f * c, .26f * c, 1};
    Color live = {p.r + hot * 26, p.g + hot * 24, p.b + hot * 4, 1};
    return (cold * (1 - amount) + live * amount) * (p.a / 255.f);
}
struct Piece {
    Joint j;
    struct Texel {
        int x, y;
        Grain g;
    };
    vector<Texel> samples;
    Piece(Joint joint, int id, const vector<Grain> &g) : j(joint) {
        // Two sweeps of a chamfer transform measure fuel remaining below
        // the bark. Fracture sites burn through before intact wood.
        vector<float> depth(W * H);
        for (int k = 0; k < W * H; k++)
            depth[k] = (g[k].id == id && g[k].original.a > .12f) ? 1000 : 0;
        for (int dir : {1, -1}) {
            for (int k = W + 1; k < W * H - W - 1; k++) {
                int i = dir > 0 ? k : W * H - 1 - k;
                depth[i] = min({depth[i], depth[i - dir] + 1, depth[i - W * dir] + 1,
                                depth[i - W * dir - 1] + 1.41f, depth[i - W * dir + 1] + 1.41f});
            }
        }
        float radius = max(6.f, *max_element(depth.begin(), depth.end()));
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                int i = y * W + x;
                if (g[i].id != id || g[i].original.a < .005f)
                    continue;
                auto grain = g[i];
                grain.thickness = min(1.f, depth[i] / radius);
                samples.push_back({x, y, grain});
            }
    }
    void draw(const State &s, Image &dst, Image &buffer, int offset) const {
        float start = 50 + 39 * j.delay;
        float progress = sat((s.frame - start) / (136 - start));
        float settle = .49f * step(0, .86f, progress) + .51f * step(.17f, .74f, progress);
        float angle = j.spin * settle, c = cosf(angle), sn = sinf(angle);
        float px = j.x * W / 768, py = j.y * H / 256;
        float tx = ox + px - c * px + sn * py + j.dx * settle;
        float ty = offset + py - sn * px - c * py + j.dy * settle;
        fill(buffer.begin(), buffer.end(), Color{});
        for (auto &v : samples) {
            float x = v.x, y = v.y;
            auto &g = v.g;
            float u = c * x - sn * y + tx, w = sn * x + c * y + ty;
            if (u < 0 || w < 0 || u >= TW - 1 || w >= TH - 1)
                continue;
            float front =
                1.01f * powf(progress, 1.42f) +
                (.27f * g.phase + .14f * (g.pore - .5f) + .07f * step(.08f, 0, g.fissure)) * progress - .013f;
            float fuel = step(front - .038f, front + .024f, g.thickness + .035f * (1 - progress));
            fuel *= step(283, 261, w) * (1 - s.finale);
            if (fuel <= 0)
                continue;
            auto p = g.original;
            float charred =
                step(.09f, .87f, .31f * s.active + .72f * progress + .31f * g.phase + .19f * g.heat);
            float light = step(.12f * g.phase, 1, s.ignite);
            float luminance = .38f * p.r + .42f * p.g + .20f * p.b;
            float fine = g.pore;
            float dark = (20 + .15f * luminance) * (.44f + fine);
            float edge = step(.22f, .017f, g.thickness - front) * progress;
            float ash = step(.43f, .85f, progress + g.phase * .24f) * (.5f + .5f * fine);
            float crack = step(.14f, .045f, g.fissure);
            float coal = mix(dark, (114 + 53 * fine) * g.ash, ash) * (1 - .7f * crack);
            // The blackened bark separates, revealing brighter burning wood.
            float hotLine = step(.024f + .092f * progress, 0, g.fissure);
            float heat = (.38f + .6f * g.ash) * charred * (.47f + .53f * progress) * light;
            float fire = (hotLine + .14f * crack) * heat + edge * (.37f + .54f * fine);
            float under = light * (1 - .82f * progress);
            float base = (.31f + .56f * light) * (1 - .6f * g.heat * (1 - light));
            float r = mix(p.r * base, coal, charred) + under * (.21f * p.r + 18) + fire * 275;
            float green =
                mix(p.g * base * .89f, coal * .84f, charred) + under * (.086f * p.r + 7) + fire * 72;
            float b = mix(p.b * base * .76f, coal * .76f, charred) + under * 2 + fire * 8;
            Color lit = Color{min(r, 255.f), min(green, 255.f), min(b, 255.f), 1} * (p.a * fuel);
            int k = int(w) * TW + int(u);
            float fx = u - int(u), fy = w - int(w);
            buffer[k] = buffer[k] + lit * ((1 - fx) * (1 - fy));
            buffer[k + 1] = buffer[k + 1] + lit * (fx * (1 - fy));
            buffer[k + TW] = buffer[k + TW] + lit * ((1 - fx) * fy);
            buffer[k + TW + 1] = buffer[k + TW + 1] + lit * (fx * fy);
        }
        for (int i = 0; i < TW * TH; i++)
            if (buffer[i].a > 0) {
                auto c = buffer[i];
                if (c.a > 1)
                    c = c * (1.f / c.a);
                dst[i] = c.over(dst[i]);
            }
    }
};
vector<Grain> grainMap(Wood wood, const vector<Pixel> &src) {
    vector<Grain> g(W * H);
    for (int i = 0; i < W * H; ++i) {
        int x = i % W, y = i / W;
        Pixel p = src[i];
        float sx = x * 768.f / W, sy = y * 256.f / H;
        int id = indexOf(wood, sx, sy);
        float a = joints[wood][max(0, id)].grain;
        float u = (x * cosf(a) + y * sinf(a)), v = y * cosf(a) - x * sinf(a);
        float rough = noise(u / 8, v / 4);
        float phase = noise(u * .024f, v * .036f) - .5f;
        float fissure = fracture((u + 12 * phase + 3 * rough) / 42, (v + 7 * phase + 2 * rough) / 19);
        float ash = .21f + .53f * noise(x * .047f, y * .047f) + .26f * rough;
        float pore = .48f * grainHash(x, y) + .52f * rough;
        float heat = sat((p.r - 1.48f * p.g - 26) / 149);
        g[i] = {{float(p.r), float(p.g), float(p.b), p.a / 255.f}, 0, fissure, ash, phase, pore, heat, id};
    }
    return g;
}
int main(int argc, char **argv) {
    if (argc != 4 || (strcmp(argv[1], "birch") && strcmp(argv[1], "pine") && strcmp(argv[1], "oak"))) {
        fprintf(stderr, "burn birch|oak|pine wood.rgba embers.rgba > burn.rgba\n");
        return 2;
    }
    Wood type = !strcmp(argv[1], "birch") ? Birch : !strcmp(argv[1], "oak") ? Oak : Pine;
    int offset = type == Birch ? 0 : type == Oak ? 8 : 4;
    vector<Pixel> base(W * H), embers(W * H), out(960 * 960);
    auto read = [](const char *file, vector<Pixel> &data) {
        FILE *fp = fopen(file, "rb");
        if (!fp)
            return false;
        auto n = fread(data.data(), 4, data.size(), fp);
        fclose(fp);
        return n == data.size();
    };
    if (!read(argv[2], base) || !read(argv[3], embers))
        return 1;
    auto g = grainMap(type, base);
    vector<Piece> parts;
    for (int i = 0; i < (type == Birch ? 4 : 5); i++)
        parts.emplace_back(joints[type][i], i, g);
    Image canvas(TW * TH), temp(TW * TH);
    // Sample each interval eight times, including the final resting pose.
    // Generate the actual fuel geometry at each instant rather than mixing
    // two images of a falling log.
    constexpr int samples = 8;
    for (int n = 0; n <= 143 * samples; n++) {
        float t = float(n)/samples;
        State s(t);
        fill(canvas.begin(), canvas.end(), Color{});
        for (int i = 0; i < W * H; i++) {
            int x = i % W + ox, y = i / W;
            float strength = step(31, 95, t);
            float pocket = .5f + .5f * g[i].phase;
            float heat = 1.f - .33f * step(136 + pocket * 3, 143, t);
            auto red = ember(embers[i], s.ignite * heat);
            canvas[(y + 24) * TW + x] = red * strength;
        }
        for (int i = 0; i < W * H; i++)
            if (g[i].id < 0) {
                int k = (i / W + offset) * TW + i % W + ox;
                canvas[k] = (ember(base[i], s.ignite) * (1 - step(61, 105, t))).over(canvas[k]);
            }
        for (const auto &part : parts)
            part.draw(s, canvas, temp, offset);
        for (int y = 530; y < 830; y++)
            for (int x = 178; x < 782; x++) {
                float dx = x - 480.f;
                float shade =
                    clamp(.93f * bell(dx / 161, (y - 767) / 12.f) + .33f * bell(dx / 190, (y - 761) / 19.f),
                          0.f, 1.f);
                shade *= step(302, 231, std::abs(dx));
                float glint =
                    (36 * bell(dx / 172, (y - 713) / 54.f) + 24 * bell(dx / 149, (y - 799) / 18.f)) *
                    (1 - .39f * s.collapse) * s.ignite * (1 - shade) * step(830, 809, y) *
                    step(302, 231, std::abs(dx));
                Color result{glint, glint * .36f, glint * .066f, shade + (1 - shade) * glint / 255};
                int u = (x - 279) * 2 + ox, v = (y - 644) * 2;
                if (u >= 0 && v >= 0 && u < TW - 1 && v < TH - 1) {
                    int i = v * TW + u;
                    Color c = (canvas[i] + canvas[i + 1] + canvas[i + TW] + canvas[i + TW + 1]) * .25f;
                    result = c.over(result);
                }
                out[y * 960 + x] = straight(result);
            }
        if (fwrite(out.data(), 4, out.size(), stdout) != out.size())
            return 1;
    }
    return fflush(stdout) != 0;
}
