#pragma once

// Idea 150 (idea 109 with its live network on the GPU): the decision code that needs no GL, header-only, so the tool's
// draw mode, its --self-check and its --gpu-self-check run the very same functions.
// Plan: .ignore/implementation/plan_shadow_caster_gpu_network.md, section 3.
//
//   Frustum, MakeFrustum, BoxMeetsFrustum   idea 109's light frustum and its reference box test (copied from idea 146)
//   Planes, MakePlanes, BoxInside           the same six planes computed once per frame, then one test per box
//   PickFrustum, PickMask, RangesToMask     the CPU arms (the baseline's whole decision; the oracle's row), idea 146's
//   Net, ParseNet                           the weight file (layout below) of the keep network
//   LightFeatures, ForwardReference         the CPU reference of the compute shader's forward pass (checks only: the timed
//                                           path never calls it)
//   ReferenceKeep                           the keep rule on the CPU: keep_prob >= tau AND the box meets the frustum
//
// Weight file (little endian), written by scripts/gpu_net_core.py write_weights (idea 123's layout):
//   uint32 L (2 to 16), then L pairs uint32 (in, out), then float32 values: per layer W (out x in, row-major,
//   W[j * in + i]) followed by b (out). Layer 0 takes the 5 light features, the last layer's out is the group count.
//   Hidden layers use ReLU, the last layer a sigmoid; keep_prob of group g is the last layer's output g.
// Features (the shader computes the same): d = light - rig, dist = max(|d|, 1e-12), f = (d / dist, log(dist / unit), 1).

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

namespace nosp::x150 {

inline constexpr float kDegToRad = 0.017453292519943295f;

// ---- idea 109's frustum (copied unchanged: the reference the planes are checked against) -----------------------------

struct Frustum {
    float eye[3]{};
    float target[3]{};
    float worldUp[3]{};
    float right[3]{};
    float up[3]{};
    float fwd[3]{};
    float t = 1.0f; // tan(fovy / 2), aspect 1
    float nearD = 0.1f;
    float farD = 100.0f;
};

inline float Dot3(const float* a, const float* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

inline void Cross3(const float* a, const float* b, float* out) {
    out[0] = a[1] * b[2] - a[2] * b[1];
    out[1] = a[2] * b[0] - a[0] * b[2];
    out[2] = a[0] * b[1] - a[1] * b[0];
}

inline bool Normalise3(float* v) {
    const float len = std::sqrt(Dot3(v, v));
    if (!(len > 0.0f)) return false;
    v[0] /= len;
    v[1] /= len;
    v[2] /= len;
    return true;
}

// The frustum of a light at `eye` aimed at `target`. The reference up is world y, unless the aim is (nearly) vertical, then
// world z. False for a zero-length aim.
inline bool MakeFrustum(const float* eye, const float* target, float fovyDeg, float nearD, float farD, Frustum& out) {
    float fwd[3] = {target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]};
    if (!Normalise3(fwd)) return false;
    float ref[3] = {0.0f, 1.0f, 0.0f};
    if (std::fabs(fwd[1]) > 0.99f) {
        ref[0] = 0.0f;
        ref[1] = 0.0f;
        ref[2] = 1.0f;
    }
    float right[3];
    Cross3(fwd, ref, right);
    if (!Normalise3(right)) return false;
    float up[3];
    Cross3(right, fwd, up);
    for (int i = 0; i < 3; ++i) {
        out.eye[i] = eye[i];
        out.target[i] = target[i];
        out.worldUp[i] = ref[i];
        out.fwd[i] = fwd[i];
        out.right[i] = right[i];
        out.up[i] = up[i];
    }
    out.t = std::tan(0.5f * fovyDeg * kDegToRad);
    out.nearD = nearD;
    out.farD = farD;
    return true;
}

// Idea 109's test, unchanged: the box [lo, hi] meets the frustum when its positive vertex is inside each of the six planes.
inline bool BoxMeetsFrustum(const Frustum& f, const float* lo, const float* hi) {
    const float planes[6][4] = {
        {1.0f, 0.0f, f.t, 0.0f},  {-1.0f, 0.0f, f.t, 0.0f},     {0.0f, 1.0f, f.t, 0.0f},
        {0.0f, -1.0f, f.t, 0.0f}, {0.0f, 0.0f, 1.0f, -f.nearD}, {0.0f, 0.0f, -1.0f, f.farD},
    };
    for (const auto& p : planes) {
        float n[3];
        for (int i = 0; i < 3; ++i) n[i] = p[0] * f.right[i] + p[1] * f.up[i] + p[2] * f.fwd[i];
        const float d = p[3] - Dot3(n, f.eye);
        float pv[3];
        for (int i = 0; i < 3; ++i) pv[i] = n[i] >= 0.0f ? hi[i] : lo[i];
        if (Dot3(n, pv) + d < 0.0f) return false;
    }
    return true;
}

// ---- the same planes, computed once per frame -----------------------------------------------------------------------

struct Planes {
    float n[6][3]{};
    float d[6]{};
    std::uint8_t sel[6][3]{}; // index into a box's six floats (lo x y z, hi x y z) of the positive vertex, per axis
};

// The six world planes of a frustum, with the same float operations as BoxMeetsFrustum, so BoxInside agrees with it bit for bit.
inline void MakePlanes(const Frustum& f, Planes& out) {
    const float planes[6][4] = {
        {1.0f, 0.0f, f.t, 0.0f},  {-1.0f, 0.0f, f.t, 0.0f},     {0.0f, 1.0f, f.t, 0.0f},
        {0.0f, -1.0f, f.t, 0.0f}, {0.0f, 0.0f, 1.0f, -f.nearD}, {0.0f, 0.0f, -1.0f, f.farD},
    };
    for (int k = 0; k < 6; ++k) {
        const float* p = planes[k];
        for (int i = 0; i < 3; ++i) {
            out.n[k][i] = p[0] * f.right[i] + p[1] * f.up[i] + p[2] * f.fwd[i];
            out.sel[k][i] = static_cast<std::uint8_t>(out.n[k][i] >= 0.0f ? 3 + i : i);
        }
        out.d[k] = p[3] - Dot3(out.n[k], f.eye);
    }
}

// `box` is six floats: lo x y z, hi x y z.
inline bool BoxInside(const Planes& p, const float* box) {
    for (int k = 0; k < 6; ++k) {
        const float pv[3] = {box[p.sel[k][0]], box[p.sel[k][1]], box[p.sel[k][2]]};
        if (Dot3(p.n[k], pv) + p.d[k] < 0.0f) return false;
    }
    return true;
}

// ---- the scene one decision reads -------------------------------------------------------------------------------------

// The mesh as the draw sees it: one resident vertex buffer in group order, so group g is the vertex range
// [groupFirst[g], groupFirst[g] + groupCount[g]). `boxes` holds six floats per group.
struct Scene {
    int groups = 0;
    const float* boxes = nullptr;
    const int* groupFirst = nullptr;
    const int* groupCount = nullptr;
    float rig[3]{};
    float fovyDeg = 30.0f;
    float nearD = 0.1f;
    float farD = 100.0f;
};

// Appends group g to the range list, extending the last range when g follows the previous kept group.
inline void EmitGroup(const Scene& s, int g, int& prev, int* first, int* count, int& n) {
    if (n > 0 && g == prev + 1) {
        count[n - 1] += s.groupCount[g];
    } else {
        first[n] = s.groupFirst[g];
        count[n] = s.groupCount[g];
        ++n;
    }
    prev = g;
}

// The baseline's whole decision at one light position: the frustum, its planes, every group's box, the merged ranges.
// Returns the number of ranges (first/count need room for `groups` entries); 0 for a degenerate aim.
inline int PickFrustum(const Scene& s, const float* eye, int* first, int* count) {
    Frustum f;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return 0;
    Planes p;
    MakePlanes(f, p);
    int n = 0, prev = -2;
    for (int g = 0; g < s.groups; ++g) {
        if (BoxInside(p, s.boxes + 6 * g)) EmitGroup(s, g, prev, first, count, n);
    }
    return n;
}

// A precomputed row (one byte per group, non-zero = draw) merged into ranges: the oracle arm, no test of any kind.
inline int PickMask(const Scene& s, const std::uint8_t* row, int* first, int* count) {
    int n = 0, prev = -2;
    for (int g = 0; g < s.groups; ++g) {
        if (row[g]) EmitGroup(s, g, prev, first, count, n);
    }
    return n;
}

// The ranges back to one byte per group. False when a range does not start and end on group boundaries.
inline bool RangesToMask(const Scene& s, const int* first, const int* count, int n, std::uint8_t* keep) {
    for (int g = 0; g < s.groups; ++g) keep[g] = 0;
    int g = 0;
    for (int r = 0; r < n; ++r) {
        while (g < s.groups && s.groupFirst[g] != first[r]) ++g;
        int left = count[r];
        while (left > 0 && g < s.groups) {
            keep[g] = 1;
            left -= s.groupCount[g];
            ++g;
        }
        if (left != 0) return false;
    }
    return true;
}

// ---- the keep network (CPU side: the file and the reference forward pass) ---------------------------------------------

inline constexpr std::uint32_t kFeatureCount = 5;
inline constexpr std::uint32_t kMaxLayers = 16;

struct NetLayer {
    std::uint32_t in = 0;
    std::uint32_t out = 0;
    std::uint32_t wOff = 0;   // float index of W in Net::data
    std::uint32_t bOff = 0;   // float index of b in Net::data
    std::uint32_t dstOff = 0; // float index of this layer's outputs in the activation buffer
};

struct Net {
    std::vector<float> data; // every layer: W then b
    std::vector<NetLayer> layers;
    std::uint32_t groups = 0;    // outputs of the last layer
    std::uint32_t actFloats = 0; // size of the activation buffer (the sum of every layer's outputs)
    std::uint32_t keepOff = 0;   // float index of keep_prob in the activation buffer
};

// Reads the weight file layout above. False with `error` on a short or oversized file or layers that do not chain.
inline bool ParseNet(const std::vector<std::uint8_t>& bytes, Net& net, std::string& error) {
    net = Net{};
    auto u32 = [&](std::size_t at) {
        std::uint32_t v = 0;
        std::memcpy(&v, bytes.data() + at, 4);
        return v;
    };
    if (bytes.size() < 4) {
        error = "the weight file is shorter than its layer count";
        return false;
    }
    const std::uint32_t count = u32(0);
    if (count < 2 || count > kMaxLayers) {
        error = "the weight file needs 2 to 16 layers";
        return false;
    }
    const std::size_t header = 4 + 8 * static_cast<std::size_t>(count);
    if (bytes.size() < header) {
        error = "the weight file header is cut short";
        return false;
    }
    std::uint64_t floats = 0, acts = 0;
    net.layers.resize(count);
    for (std::uint32_t l = 0; l < count; ++l) {
        NetLayer& layer = net.layers[l];
        layer.in = u32(4 + 8 * static_cast<std::size_t>(l));
        layer.out = u32(8 + 8 * static_cast<std::size_t>(l));
        if (layer.in == 0 || layer.out == 0 || (l == 0 && layer.in != kFeatureCount) ||
            (l > 0 && layer.in != net.layers[l - 1].out)) {
            error = "layer " + std::to_string(l) + " has a zero size or does not chain (layer 0 takes 5 features)";
            return false;
        }
        layer.wOff = static_cast<std::uint32_t>(floats);
        layer.bOff = static_cast<std::uint32_t>(floats + static_cast<std::uint64_t>(layer.in) * layer.out);
        layer.dstOff = static_cast<std::uint32_t>(acts);
        floats += static_cast<std::uint64_t>(layer.in) * layer.out + layer.out;
        acts += layer.out;
        if (floats > (std::uint64_t{1} << 28)) {
            error = "the weight file is too large";
            return false;
        }
    }
    if (bytes.size() != header + 4 * floats) {
        error = "the weight file size does not match its header";
        return false;
    }
    net.data.resize(static_cast<std::size_t>(floats));
    std::memcpy(net.data.data(), bytes.data() + header, 4 * static_cast<std::size_t>(floats));
    net.groups = net.layers.back().out;
    net.actFloats = static_cast<std::uint32_t>(acts);
    net.keepOff = net.layers.back().dstOff;
    return true;
}

// The five features of a light position, as the shader computes them.
inline void LightFeatures(const float* eye, const float* rig, float unit, float* out) {
    const float d[3] = {eye[0] - rig[0], eye[1] - rig[1], eye[2] - rig[2]};
    const float dist = std::max(std::sqrt(Dot3(d, d)), 1e-12f);
    out[0] = d[0] / dist;
    out[1] = d[1] / dist;
    out[2] = d[2] / dist;
    out[3] = std::log(dist / unit);
    out[4] = 1.0f;
}

// The CPU reference of the forward pass: keep[g] = keep_prob of group g (net.groups values). Checks only.
inline void ForwardReference(const Net& net, const float* eye, const float* rig, float unit, float* keep) {
    float feat[kFeatureCount];
    LightFeatures(eye, rig, unit, feat);
    std::vector<float> x(feat, feat + kFeatureCount), y;
    for (std::size_t l = 0; l < net.layers.size(); ++l) {
        const NetLayer& layer = net.layers[l];
        const bool last = l + 1 == net.layers.size();
        y.assign(layer.out, 0.0f);
        for (std::uint32_t j = 0; j < layer.out; ++j) {
            float acc = net.data[layer.bOff + j];
            const float* row = net.data.data() + layer.wOff + static_cast<std::size_t>(j) * layer.in;
            for (std::uint32_t i = 0; i < layer.in; ++i) acc += row[i] * x[i];
            y[j] = last ? 1.0f / (1.0f + std::exp(-acc)) : std::max(acc, 0.0f);
        }
        x.swap(y);
    }
    std::copy(x.begin(), x.end(), keep);
}

// The keep rule on the CPU, one byte per group: keep_prob >= tau (a NaN drops the group) AND the box meets the frustum.
// `prob` null = the frustum alone (the GPU frustum arm's reference).
inline void ReferenceKeep(const Scene& s, const float* eye, const float* prob, float tau, std::uint8_t* keep) {
    Frustum f;
    for (int g = 0; g < s.groups; ++g) keep[g] = 0;
    if (!MakeFrustum(eye, s.rig, s.fovyDeg, s.nearD, s.farD, f)) return;
    Planes p;
    MakePlanes(f, p);
    for (int g = 0; g < s.groups; ++g) {
        const bool net = prob == nullptr || prob[g] >= tau;
        keep[g] = (net && BoxInside(p, s.boxes + 6 * g)) ? 1 : 0;
    }
}

} // namespace nosp::x150
