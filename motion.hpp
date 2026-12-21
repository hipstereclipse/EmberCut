#pragma once
#include <algorithm>
#include <vector>
#include <istream>

namespace animation {
struct Anchor {
    double time, value, first, second;
};

// Clip-phase curves shared by lights, cast shadows and airborne objects.
struct Transform {
    std::vector<Anchor> curves[5];

    float sample(int channel, double t, float initial) const {
        const auto& points=curves[channel];
        if (points.empty()) return initial;
        auto next=std::upper_bound(points.begin(),points.end(),t,
            [](double t, const Anchor& key) { return t<key.time; });
        if (next==points.begin()) return next->value;
        const Anchor& key=*(next-1);
        if (next==points.end() || key.first<0) return key.value;
        double u=(t-key.time)/(next->time-key.time), v=1-u;
        double blend=3*v*v*u*key.first+3*v*u*u*key.second+u*u*u;
        return key.value+blend*(next->value-key.value);
    }

    bool append(int index, double time, double value, std::istream& in) {
        Anchor key{time,value,0,0};
        if (index < -5 || index >= 0 || !(in >> key.first >> key.second)) return false;
        curves[-index-1].push_back(key);
        return true;
    }
};
}
