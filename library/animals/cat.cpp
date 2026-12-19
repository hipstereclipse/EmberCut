// Sleeping tabby. Build with render.sh. Coordinates are in the 1200x600
// reference plate. Each articulated surface has its own texture, normals,
// depth and occlusion. Reconstruct fur hidden by the ears and curled tail
// before moving them, so a raised edge can reveal the surface underneath.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
using namespace std;
constexpr int W = 1200, H = 600, GW = 1280, GH = 640, pitch = 6;
constexpr float tau = 6.28318530718f;
float sq(float a) { return a * a; }
float sat(float a) { return clamp(a, 0.f, 1.f); }
float step(float a, float b, float t) {
    float k = sat((t - a) / (b - a));
    return (3 - 2 * k) * k * k;
}
float bell(float x, float y) { return expf(-x * x - y * y); }
float hump(float t, float start, float peak, float end) { return step(start, peak, t) * step(end, peak, t); }
struct Vec {
    float x = 0, y = 0, z = 0;
    Vec operator+(Vec b) const { return {x + b.x, y + b.y, z + b.z}; }
    Vec operator-(Vec b) const { return {x - b.x, y - b.y, z - b.z}; }
    Vec operator*(float a) const { return {x * a, y * a, z * a}; }
    float dot(Vec b) const { return x * b.x + y * b.y + z * b.z; }
    Vec cross(Vec b) const { return {y * b.z - z * b.y, z * b.x - x * b.z, x * b.y - y * b.x}; }
    Vec normal() const { return (*this) * (1.f / sqrtf(dot(*this) + 1e-8f)); }
};
Vec turn(Vec v, Vec pivot, Vec axis, float a) {
    float c = cosf(a), s = sinf(a);
    Vec r = v - pivot;
    return pivot + r * c + axis.cross(r) * s + axis * (axis.dot(r) * (1 - c));
}
struct Color {
    float r = 0, g = 0, b = 0, a = 0;
    Color operator+(Color c) const { return {r + c.r, g + c.g, b + c.b, a + c.a}; }
    Color operator*(float k) const { return {r * k, g * k, b * k, a * k}; }
    Color lit(float k) const { return {r * k, g * k, b * k, a}; }
    Color over(Color bg) const { return *this + bg * (1 - a); }
};
struct Bytes {
    uint8_t r, g, b, a;
};
Bytes straight(Color c) {
    if (c.a < .5f / 255)
        return {};
    auto to = [](float x) { return uint8_t(clamp(x + .5f, 0.f, 255.f)); };
    return {to(c.r / c.a), to(c.g / c.a), to(c.b / c.a), to(c.a * 255)};
}
using Image = vector<Color>;
Color tex(const Image &im, float x, float y) {
    if (x < 0 || x >= W - 1 || y < 0 || y >= H - 1)
        return {};
    int i = int(y) * W + int(x);
    float u = x - int(x), v = y - int(y);
    return (im[i] * (1 - u) + im[i + 1] * u) * (1 - v) + (im[i + W] * (1 - u) + im[i + W + 1] * u) * v;
}
template <size_t N> float line(const Vec (&p)[N], float t) {
    for (unsigned i = 1; i < N; i++)
        if (t <= p[i].x)
            return p[i - 1].y + (p[i].y - p[i - 1].y) * sat((t - p[i - 1].x) / (p[i].x - p[i - 1].x));
    return p[N - 1].y;
}
template <size_t N> float shape(const Vec (&p)[N], float x, float y, float softness) {
    bool inside = false;
    float distance = 1e10f;
    Vec pos = {x, y};
    for (unsigned i = 0; i < N; ++i) {
        Vec a = p[i], b = p[(i + 1) % N], v = b - a;
        if ((a.y > y) != (b.y > y) && x < a.x + (y - a.y) * v.x / v.y)
            inside = !inside;
        Vec d = (pos - a) - v * sat((pos - a).dot(v) / v.dot(v));
        distance = min(distance, d.dot(d));
    }
    return step(-softness, softness, sqrtf(distance) * (inside ? 1 : -1));
}
enum Part { Back, Tail, Paw, Face, NearEar, FarEar };
constexpr Vec tailTop[] = {{160, 544}, {226, 521}, {271, 505}, {306, 498},  {363, 493},  {401, 484},
                           {425, 464}, {450, 435}, {475, 412}, {520, 399},  {570, 396},  {660, 404},
                           {795, 414}, {871, 404}, {942, 388}, {1037, 376}, {1115, 352}, {1199, 305}};
constexpr Vec nape[] = {{20, 182},  {90, 260},  {160, 341}, {212, 444}, {276, 512},
                        {325, 526}, {361, 506}, {415, 466}, {470, 414}, {531, 384}};
constexpr Vec leftEar[] = {{-2, 143},  {72, 182}, {107, 207}, {150, 232}, {192, 266},
                           {146, 317}, {90, 354}, {48, 275},  {0, 233}};
constexpr Vec rightEar[] = {{332, 166}, {365, 137}, {392, 94},  {429, 49},  {438, 53}, {443, 95},
                            {440, 138}, {442, 177}, {458, 218}, {410, 224}, {362, 210}};
constexpr Vec cheek[] = {{49, 264},  {76, 226},  {121, 202}, {179, 130}, {229, 104}, {277, 92},  {362, 92},
                         {402, 157}, {446, 212}, {504, 261}, {529, 304}, {521, 350}, {489, 386}, {456, 408},
                         {432, 437}, {415, 476}, {389, 491}, {361, 497}, {327, 496}, {299, 486}, {263, 465},
                         {208, 446}, {158, 437}, {111, 447}, {86, 492},  {26, 449}};
constexpr Vec toes[] = {{65, 446},  {103, 421}, {175, 421}, {235, 440}, {319, 493},
                        {266, 509}, {226, 522}, {196, 544}, {86, 550}};
Color plate(Part which, float x, float y, const Image &src) {
    float edge = line(tailTop, x), neck = line(nape, y);
    Color original = tex(src, x, y);
    if (which == NearEar) {
        float hinge = step(346, 255, y + max(0.f, x - 95) * .52f);
        return original * (shape(leftEar, x, y, 5) * hinge);
    }
    if (which == FarEar)
        return original * (shape(rightEar, x, y, 4) * step(225, 146, y));
    if (which == Tail) {
        float mask = step(-6, 5, y - edge) * step(166, 218, x) * step(1165, 1012, x);
        return original * mask;
    }
    if (which == Paw)
        return original * shape(toes, x, y, 3.5f);
    if (which == Face) {
        float mask = shape(cheek, x, y, 8);
        if (!mask)
            return {};
        // The pinnae conceal two small patches of temporal fur. Extend
        // the adjoining grain underneath the cartilage, below the hinge.
        float ear = shape(leftEar, x, y, 5) * step(320, 251, y);
        if (ear > 0) {
            auto c = tex(src, x + 88, y + 12);
            original = original * (1 - ear) + c.lit(.92f) * ear;
            mask *= step(55, 72, x) * step(192, 240, y);
        }
        float far = step(325, 369, x) * step(464, 435, x) * step(213, 154, y);
        if (far > 0)
            original = original * (1 - far) + tex(src, x - 80, y + 3).lit(.86f) * far;
        return original * mask;
    }
    // The ribcage curves behind the head. Continue the striped coat
    // down past the resting tail so the tail can swing independently.
    float mask = step(neck - 61, neck - 24, x) * step(edge + 89, edge + 34, y);
    mask = max(mask * step(502, 466, y), step(985, 1137, x));
    if (!mask)
        return {};
    float below = step(-6, 1, y - edge) * step(1086, 983, x) * step(518, 473, y);
    if (below > 0) {
        float sampleY = edge - 8 - std::abs(y - edge) * .55f;
        original = original * (1 - below) + tex(src, x, sampleY).lit(.72f) * below;
    }
    if (y < 229 && x > 312 && x < 477) {
        float far = step(316, 357, x) * step(472, 444, x) * step(222, 157, y);
        original =
            original * (1 - far) + tex(src, x + 150, y - 10 - max(0.f, 430 - x) * .16f).lit(.95f) * far;
    }
    if (y >= 206 && y < 438 && x < neck + 13) {
        float w = step(neck + 13, neck - 20, x);
        original = original * (1 - w) + tex(src, neck + 14 + std::abs(neck - x) * .49f, y).lit(.72f) * w;
    }
    return original * mask;
}
float dome(float u, float v) { return sqrtf(max(.012f, 1 - u * u - v * v)); }
Vec surface(Part p, float x, float y) {
    float depth = 0;
    if (p == Back) {
        depth = 115 * dome((x - 656) / 579, (y - 290) / 276) + 68 * dome((x - 870) / 330, (y - 332) / 260);
    } else if (p == Tail) {
        float edge = line(tailTop, x);
        float radius = max(14.f, (555 - edge) * .51f);
        depth = 206 + radius * dome((y - edge - radius) / radius, 0);
    } else if (p == Paw)
        depth = 244 + 68 * dome((x - 196) / 121, (y - 487) / 64);
    else if (p == Face)
        depth =
            176 + 139 * dome((x - 289) / 258, (y - 303) / 219) + 35 * bell((x - 369) / 70, (y - 424) / 63);
    else {
        bool near = p == NearEar;
        float u = (x - (near ? 112 : 403)) / (near ? 87 : 48);
        float v = (y - (near ? 265 : 152)) / (near ? 101 : 103);
        depth = (near ? 278 : 230) - 36 * dome(u, v) + 23 * v;
    }
    return {x, y, depth};
}
struct Motion {
    float t, inhale, breath, nest, roll, earA, earB;
    bool twitch;
    Motion(int state, int frame) {
        t = 6 * frame / 143.f;
        // Two quiet breaths. Expiration lasts longer than inspiration.
        float cycle = fmodf(t, 3.f);
        inhale = hump(cycle, 0, 1.19f, 3);
        breath = inhale * (t < 3 ? 1 : .87f);
        nest = roll = earA = earB = 0;
        twitch = state == 2;
        if (state == 1) {
            earA = hump(t, .97f, 1.12f, 1.46f) - .22f * hump(t, 1.37f, 1.5f, 1.8f) +
                   .43f * hump(t, 1.78f, 1.91f, 2.18f);
            earB = .23f * hump(t, 1.06f, 1.28f, 1.6f) + hump(t, 3.53f, 3.69f, 4.01f) -
                   .13f * hump(t, 3.93f, 4.1f, 4.29f);
        }
        if (state == 3) {
            nest = hump(t, .61f, 1.85f, 5.61f) + .2f * hump(t, 2.01f, 2.42f, 3.28f);
            roll = hump(t, .72f, 1.61f, 5.46f) - .34f * hump(t, 1.65f, 2.1f, 2.75f);
            earB = .22f * hump(t, 2.13f, 2.39f, 2.86f);
        }
    }
    Vec pose(Part p, Vec pos) const {
        float x = pos.x, y = pos.y;
        if (p == Back) {
            // Expand around the spine. The tucked hind leg receives a
            // smaller secondary displacement and the outer hip stays down.
            float ribs = breath * bell((x - 537) / 290, (y - 152) / 310);
            float hip = breath * bell((x - 874) / 209, (y - 188) / 201);
            return pos + Vec{2.9f * ribs + 1.1f * hip, -10.4f * ribs - 2.9f * hip, 14 * ribs + 3.2f * hip};
        }
        if (p == Tail) {
            float u = sat((1040 - x) / 758);
            float lag = .6f * u;
            float wave = twitch ? (hump(t, 1 + lag, 1.38f + lag, 2.02f + lag) +
                                   .53f * hump(t, 2.14f + lag, 2.4f + lag, 2.87f + lag) +
                                   .21f * hump(t, 3.55f + lag, 3.81f + lag, 4.38f + lag))
                                : 0;
            float lift = wave * step(1044, 770, x) * step(232, 502, x);
            float slip = wave * step(944, 341, x);
            float roll = lift * .15f;
            Vec center = {x, (555 + line(tailTop, x)) * .5f, 202};
            Vec spun = turn(pos, center, {1, 0, 0}, roll);
            return spun +
                   Vec{-11.8f * slip, -22 * lift - 7 * slip - 1.1f * breath * step(440, 705, x), 23 * lift};
        }
        if (p == Paw)
            return pos + Vec{nest * 1.7f, nest * 1.2f, 0} * bell((x - 252) / 91, (y - 433) / 71);
        Vec q = pos;
        if (p == NearEar || p == FarEar) {
            bool near = p == NearEar;
            Vec hinge = near ? Vec{127, 303, 268} : Vec{402, 193, 230};
            float bend = near ? earA : earB;
            float lever = step(0, 85, hinge.y - y);
            // First fold the thin pinna back along the line of cartilage,
            // then rotate at its root. The ear cup catches less direct light.
            Vec axis = near ? Vec{.79f, -.61f, 0} : Vec{.98f, .18f, 0};
            q = turn(q, hinge, axis.normal(), bend * lever * .49f);
            q = turn(q, hinge, {0, 0, 1}, bend * lever * (near ? -.18f : .26f));
        }
        Vec pivot = {296, 406, 215};
        q = turn(q, pivot, {0, 1, 0}, .058f * nest);
        q = turn(q, pivot, {0, 0, 1}, .042f * roll);
        float above = step(519, 392, y);
        q = q + Vec{nest * 4.8f, (nest * 8 - 1.6f * breath) * above, 2.6f * breath - 4 * nest};
        return q;
    }
};
struct Node {
    Vec rest, position, screen, normal;
    float shade;
};
struct Layer {
    Part part;
    int cols, rows;
    Image texture;
    vector<Node> grid;
    Layer(const Image &src, Part p, int ax, int ay, int bx, int by) : part(p), texture(W * H) {
        cols = (bx - ax) / pitch + 1;
        rows = (by - ay) / pitch + 1;
        grid.resize(cols * rows);
        for (int y = ay; y < by; ++y)
            for (int x = ax; x < bx; ++x)
                texture[y * W + x] = plate(part, x, y, src);
        for (int j = 0; j < rows; j++)
            for (int i = 0; i < cols; i++)
                grid[j * cols + i].rest = surface(part, ax + i * pitch, ay + j * pitch);
        for (int j = 0; j < rows; j++)
            for (int i = 0; i < cols; i++)
                grid[j * cols + i].normal = normal(i, j, true);
    }
    Vec normal(int i, int j, bool rest) const {
        auto pos = [&](int u, int v) {
            auto &n = grid[clamp(v, 0, rows - 1) * cols + clamp(u, 0, cols - 1)];
            return rest ? n.rest : n.position;
        };
        return (pos(i + 1, j) - pos(i - 1, j)).cross(pos(i, j + 1) - pos(i, j - 1)).normal();
    }
    static float cross(Vec a, Vec b) { return a.x * b.y - a.y * b.x; }
    void raster(Image &out, const Node &a, const Node &b, const Node &c) const {
        Vec s = a.screen, v = b.screen - s, w = c.screen - s;
        float det = cross(v, w);
        if (det < .02f)
            return;
        float inv = 1 / det;
        int x0 = max(0, int(ceilf(min({s.x, b.screen.x, c.screen.x}))));
        int x1 = min(GW - 1, int(max({s.x, b.screen.x, c.screen.x})));
        int y0 = max(0, int(ceilf(min({s.y, b.screen.y, c.screen.y}))));
        int y1 = min(GH - 1, int(max({s.y, b.screen.y, c.screen.y})));
        for (int y = y0; y <= y1; ++y)
            for (int x = x0; x <= x1; ++x) {
                Vec q = {x - s.x, y - s.y};
                float u = cross(q, w) * inv, vv = cross(v, q) * inv, ww = 1 - u - vv;
                if (min({u, vv, ww}) < -.0001f)
                    continue;
                Vec uv = a.rest * ww + b.rest * u + c.rest * vv;
                float brightness = a.shade * ww + b.shade * u + c.shade * vv;
                out[y * GW + x] = tex(texture, uv.x, uv.y).lit(brightness);
            }
    }
    void draw(Image &out, Image &work, const Motion &motion) {
        int l = GW, r = 0, t = GH, b = 0;
        for (Node &node : grid) {
            auto q = motion.pose(part, node.rest);
            node.position = q;
            float scale = 2380.f / (2380.f + node.rest.z - q.z);
            node.screen = {(q.x - 600) * scale + 640, (q.y - 300) * scale + 317, q.z};
            l = min(l, int(node.screen.x));
            t = min(t, int(node.screen.y));
            r = max(r, int(node.screen.x + 1));
            b = max(b, int(node.screen.y + 1));
        }
        l = max(0, l);
        r = min(GW, r + 1);
        t = max(0, t);
        b = min(GH, b + 1);
        for (int y = t; y < b; y++)
            fill_n(work.begin() + y * GW + l, r - l, Color{});
        Vec key = {-.62f, -.57f, .54f};
        for (int j = 0; j < rows; j++)
            for (int i = 0; i < cols; i++) {
                auto &n = grid[j * cols + i];
                auto delta = normal(i, j, false) - n.normal;
                n.shade = clamp(1 + .41f * delta.dot(key), .67f, 1.22f);
            }
        for (int j = 0; j < rows - 1; j++)
            for (int i = 0; i < cols - 1; i++) {
                const Node *p = &grid[j * cols + i];
                raster(work, *p, p[1], p[cols + 1]);
                raster(work, *p, p[cols + 1], p[cols]);
            }
        // Project a soft shadow onto only those surfaces behind the feature.
        int offset = part == Tail ? 13 : part == Face ? 6 : 3;
        for (int y = t; y < b; y++)
            for (int x = l; x < r; x++) {
                int k = y * GW + x;
                float shade = 1;
                if (part != Back && part != Paw && y >= t + offset + 3 && x >= l + 5 && y < b - 3 &&
                    x < r - 4) {
                    int i = k - offset * GW - 2;
                    float occlusion = (work[i].a + work[i - 3].a + work[i + 3].a + work[i - 3 * GW].a +
                                       work[i + 3 * GW].a) *
                                      .2f;
                    shade = 1 - .21f * occlusion;
                }
                if (work[k].a > 0 || shade != 1)
                    out[k] = work[k].over(out[k].lit(shade));
            }
    }
};
int main(int argc, char **argv) {
    const char *states[] = {"breathing", "ear-flick", "tail-flick", "nestle"};
    int state = 0;
    while (state < 4 && (argc < 2 || strcmp(states[state], argv[1])))
        state++;
    if (state == 4) {
        fprintf(stderr, "cat-rig breathing|ear-flick|tail-flick|nestle [frame] < plate.rgba > movie.rgba\n");
        return 2;
    }
    vector<Bytes> raw(W * H);
    if (fread(raw.data(), 4, raw.size(), stdin) != raw.size())
        return 1;
    Image src(W * H);
    for (int i = 0; i < W * H; i++) {
        auto p = raw[i];
        src[i] = Color{float(p.r), float(p.g), float(p.b), 1} * (p.a / 255.f);
    }
    vector<Layer> layers;
    layers.emplace_back(src, Back, 0, 0, W, H);
    layers.emplace_back(src, Tail, 138, 264, W, H);
    layers.emplace_back(src, Paw, 24, 390, 360, 588);
    layers.emplace_back(src, Face, 0, 36, 582, 558);
    layers.emplace_back(src, NearEar, 0, 120, 240, 372);
    layers.emplace_back(src, FarEar, 294, 0, 498, 246);
    Image floor(GW * GH), out(GW * GH), work(GW * GH);
    vector<Bytes> rgba(GW * GH / 4);
    for (int j = 0; j < GH; ++j)
        for (int i = 0; i < GW; ++i) {
            float x = i - 40, y = j - 17;
            float edge = step(0, 68, i) * step(GW - 1, GW - 70, i) * step(GH - 1, GH - 50, j);
            float shadow =
                .55f * bell((x - 633) / 479, (y - 548) / 31) + .48f * bell((x - 561) / 397, (y - 556) / 12) +
                .69f * bell((x - 177) / 102, (y - 537) / 18) + .44f * bell((x - 1010) / 112, (y - 528) / 21);
            floor[j * GW + i] = {0, 0, 0, min(.96f, shadow) * edge};
        }
    int first = argc > 2 ? atoi(argv[2]) : 0, last = argc > 2 ? first + 1 : 144;
    for (int frame = first; frame < last; frame++) {
        Motion m(state, frame);
        out = floor;
        for (auto &layer : layers)
            layer.draw(out, work, m);
        for (int j = 0; j < GH; j += 2)
            for (int i = 0; i < GW; i += 2) {
                int k = j * GW + i;
                rgba[(j / 2) * (GW / 2) + i / 2] =
                    straight((out[k] + out[k + 1] + out[k + GW] + out[k + GW + 1]) * .25f);
            }
        if (fwrite(rgba.data(), 4, rgba.size(), stdout) != rgba.size())
            return 1;
    }
    return fflush(stdout) != 0;
}
