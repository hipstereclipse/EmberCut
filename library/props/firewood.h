#pragma once
// These overlays use exactly the same 960 x 960 local coordinates as
// the fireplace surrounds. The front edge of each fuel bed is at y=774.
class Firewood {
    bool birch, oak, embers, pine;
    struct Tongue {
        float x, y, w, h;
    };
    std::array<Tongue, 5> jets;
    vector<float> glints;
    static float pulse(float phase, float x, float y) {
        return .22f * sinf(phase * 3 + x * .04f - y * .13f) + .15f * cosf(phase * 7 - y * .2f) +
               .10f * sinf(phase * 11 + x * .17f + y * .05f);
    }

  public:
    bool enabled;
    Firewood(const char *name, Shape &s) {
        birch = !strcmp(name, "birch");
        oak = !strcmp(name, "oak");
        pine = !strcmp(name, "pine");
        embers = !strcmp(name, "embers");
        enabled = birch || oak || pine || embers;
        if (!enabled)
            return;
        s.scaleW = birch ? 420 : pine ? 426 : 464;
        s.scaleH = embers ? 330 : birch ? 330 : pine ? 389 : 362;
        s.fx = (960 - s.scaleW) / 2;
        s.fy = (embers ? 754 : birch ? 724 : pine ? 751 : 720) - s.scaleH;
        if (birch)
            jets = {{{396, 753, 25, 77},
                     {467, 750, 23, 57},
                     {594, 709, 29, 72},
                     {556, 756, 16, 39},
                     {426, 710, 18, 70}}};
        if (oak)
            jets = {{{365, 733, 28, 90},
                     {439, 748, 23, 121},
                     {490, 747, 27, 75},
                     {547, 743, 21, 78},
                     {614, 728, 19, 72}}};
        if (pine)
            jets = {{{398, 744, 32, 107},
                     {491, 750, 38, 116},
                     {556, 752, 18, 65},
                     {458, 700, 28, 93},
                     {599, 736, 20, 85}}};
        if (embers)
            jets = {{{374, 754, 14, 32},
                     {427, 753, 24, 61},
                     {488, 769, 23, 49},
                     {563, 757, 12, 48},
                     {605, 743, 15, 40}}};
        glints.resize(s.w * s.h);
    }
    // The light comes from the flame's own measured energy. The faint
    // spill at the sides reaches the stone jambs and the ledge below.
    void prepare(Material &m, int i, float x, float y, float alpha) {
        float dx = x - 480, ax = std::abs(dx);
        float edge = fade(395, 273, ax);
        float shadow = (.89f * bell(dx / 215, (y - 771) / 9) + .60f * bell(dx / 186, (y - 753) / 26)) * edge;
        m.alpha = alpha + (1 - alpha) * clamp01(shadow);
        float fadeY = fade(936, 885, y);
        float haze = 36 * bell(dx / 159, (y - 608) / 112);
        float spread =
            72 * bell((ax - 214) / 32, (y - 638) / 116) + 20 * bell((ax - 202) / 60, (y - 586) / 153);
        float shelf = 64 * bell(dx / 158, (y - 803) / 19) + 28 * bell(dx / 177, (y - 810) / 9) +
                      30 * bell(dx / 222, (y - 875) / 64);
        float coals = 69 * bell(dx / 154, (y - 731) / 33);
        m.spill = (haze + spread + shelf + coals) * fadeY * edge * (1 - m.alpha) *
                  (embers  ? .48f
                   : birch ? .83f
                           : 1.f);
        m.visible = 1 - alpha;
        if (!alpha)
            return;
        auto c = m.base;
        // Deepen the shadow side of the split logs, keep the glowing
        // cracks alive and vary them independently of the larger flames.
        float hot = clamp01((c.r - c.g * 1.26f - 29 * alpha) / 120);
        glints[i] = hot;
        float sky = fade(772, 656, y);
        float body = (birch ? .59f : .76f) + .15f * sky;
        float cool = 1 - .6f * hot;
        m.base = Light{c.r * (body + hot * .07f), c.g * (body - .15f), c.b * (body - .23f)};
        float reflected = (alpha * 19 + c.r * .28f) * sky * cool;
        m.bounce = Light{1, .55f, .24f} * reflected + Light{59, 26, 3} * hot;
    }
    Light burning(Light flame, Material &m, const Shape &s, const RGBA *front, int i, float x, float y,
                  float phase) const {
        if (y < 602 || y >= 780 || x < 278 || x >= 683)
            return flame;
        // Separate smaller jets rise from real gaps between the front logs.
        // Their reaction zones bend and vanish independently of the back fire.
        if (m.visible < .999f) {
            float hot = glints[i];
            if (hot > 0) {
                float factor = pulse(phase, x, y) * hot * (embers ? 1.8f : 1.f);
                m.base = m.base + Light{72, 60, 8} * factor;
            }
            float aperture = 0;
            for (const auto &j : jets) {
                float u = (j.y - y) / j.h;
                if (u <= 0 || u > 1.2f)
                    continue;
                float offset =
                    (x - j.x + 7 * sinf(phase * 4 + j.x + u * 9) + 4 * sinf(phase * 13 + u * 19)) / j.w;
                float slender = 1 - .46f * u;
                aperture = max(aperture, fade(0, .14f, u) * fade(1.2f, .59f, u) *
                                             fade(slender, .51f * slender, std::abs(offset)));
            }
            float behind = m.visible;
            flame = flame * behind;
            if (aperture > .001f) {
                int ax = int(660 - (x - 300) * 1.04f);
                int ay = int(s.fy + s.scaleH - (775 - y) * s.scaleH / 171.f);
                Light f = s.sample(front, ax, ay);
                float power = aperture * (1 - behind) * (oak ? .79f : 1.f);
                flame = flame + Light{f.r * power, f.g * power * power * .91f, f.b * power * .49f};
            }
            m.visible = 1;
        }
        return flame;
    }
};
