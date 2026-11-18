// Idea 153: the CPU references (declarations and layouts in x153_lists.hpp). BuildPlanes, MaterialiseFrusta and the bit-set
// rule are idea 148's (x148_binned.cpp), copied and kept scalar; no FMA (fp_contract off), so the sums are idea 106's.

#include "x153_lists.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

#if defined(_MSC_VER)
#pragma fp_contract(off)
#endif

namespace nosp::x153 {

namespace {

constexpr double kPiD = 3.14159265358979323846;
constexpr char kMagic[4] = { 'X', '1', '5', '3' };

Vec3 Sub(Vec3 a, Vec3 b) noexcept { return Vec3{ a.x - b.x, a.y - b.y, a.z - b.z }; }
Vec3 Scale(Vec3 a, float s) noexcept { return Vec3{ a.x * s, a.y * s, a.z * s }; }
float Dot(Vec3 a, Vec3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 Normalize(Vec3 a) noexcept {
    const float len = std::sqrt(Dot(a, a));
    return len > 0.0f ? Scale(a, 1.0f / len) : a;
}

template <typename T>
void Put(std::vector<std::uint8_t>& out, const T& value) {
    const auto* p = reinterpret_cast<const std::uint8_t*>(&value);
    out.insert(out.end(), p, p + sizeof(T));
}

void PutFloats(std::vector<std::uint8_t>& out, const std::vector<float>& v) {
    const auto* p = reinterpret_cast<const std::uint8_t*>(v.data());
    out.insert(out.end(), p, p + v.size() * sizeof(float));
}

bool TakeFloats(std::span<const std::uint8_t> bytes, std::size_t& at, std::size_t count, std::vector<float>& out) {
    if (at + count * sizeof(float) > bytes.size()) return false;
    out.resize(count);
    std::memcpy(out.data(), bytes.data() + at, count * sizeof(float));
    at += count * sizeof(float);
    return true;
}

// The kept set of every slab between consecutive planes, one byte per (slab, light).
void SlabSets(const std::vector<float>& n, std::size_t slabs, Vec3 eye, std::span<const Light> lights, const float offset[3],
              std::vector<std::uint8_t>& out) {
    const std::size_t count = lights.size();
    std::vector<std::uint8_t> ge((slabs + 1) * count), le((slabs + 1) * count);
    for (std::size_t p = 0; p <= slabs; ++p) {
        const float nx = n[4 * p], ny = n[4 * p + 1], nz = n[4 * p + 2];
        for (std::size_t l = 0; l < count; ++l) {
            const Light& light = lights[l];
            const float dx = (light.centre.x + offset[0]) - eye.x;
            const float dy = (light.centre.y + offset[1]) - eye.y;
            const float dz = (light.centre.z + offset[2]) - eye.z;
            const float sum = (nx * dx + ny * dy) + nz * dz;
            ge[p * count + l] = sum >= -light.radius ? 1 : 0;
            le[p * count + l] = sum <= light.radius ? 1 : 0;
        }
    }
    out.assign(slabs * count, 0);
    for (std::size_t i = 0; i < slabs; ++i) {
        for (std::size_t l = 0; l < count; ++l) out[i * count + l] = ge[i * count + l] & le[(i + 1) * count + l];
    }
}

} // namespace

void BuildPlanes(const View& view, std::uint32_t width, std::uint32_t height, std::uint32_t tile, Planes& out) {
    out.across = width / tile;
    out.down = height / tile;
    out.x.assign(4 * (out.across + 1), 0.0f);
    out.y.assign(4 * (out.down + 1), 0.0f);
    const float t = static_cast<float>(tile);
    for (std::size_t i = 0; i <= out.across; ++i) {
        const float ndc = 2.0f * (static_cast<float>(i) * t) / static_cast<float>(width) - 1.0f;
        const Vec3 n = Normalize(Sub(view.right, Scale(view.forward, ndc * view.tanHalfX)));
        out.x[4 * i] = n.x;
        out.x[4 * i + 1] = n.y;
        out.x[4 * i + 2] = n.z;
    }
    for (std::size_t j = 0; j <= out.down; ++j) {
        const float ndc = 1.0f - 2.0f * (static_cast<float>(j) * t) / static_cast<float>(height);
        const Vec3 n = Normalize(Sub(Scale(view.forward, ndc * view.tanHalfY), view.up));
        out.y[4 * j] = n.x;
        out.y[4 * j + 1] = n.y;
        out.y[4 * j + 2] = n.z;
    }
}

void MaterialiseFrusta(const Planes& p, std::span<TileFrustum> out) noexcept {
    const auto x = [&p](std::size_t i, float s) { return Vec3{ s * p.x[4 * i], s * p.x[4 * i + 1], s * p.x[4 * i + 2] }; };
    const auto y = [&p](std::size_t j, float s) { return Vec3{ s * p.y[4 * j], s * p.y[4 * j + 1], s * p.y[4 * j + 2] }; };
    for (std::size_t j = 0; j < p.down; ++j) {
        for (std::size_t i = 0; i < p.across; ++i) {
            TileFrustum& f = out[j * p.across + i];
            f.normal[0] = y(j, 1.0f);
            f.normal[1] = x(i + 1, -1.0f);
            f.normal[2] = y(j + 1, -1.0f);
            f.normal[3] = x(i, 1.0f);
        }
    }
}

void FillFrame(const Planes& planes, const float offset[3], Vec3 eye, const float viewInputs[kViewInputs],
               std::span<float> out) noexcept {
    float* f = out.data();
    f[0] = offset[0], f[1] = offset[1], f[2] = offset[2], f[3] = 0.0f;
    f[4] = eye.x, f[5] = eye.y, f[6] = eye.z, f[7] = 0.0f;
    for (std::size_t i = 0; i < kViewInputs; ++i) f[8 + i] = viewInputs[i];
    f[14] = 0.0f, f[15] = 0.0f;
    std::memcpy(f + 4 * kFrameHead, planes.x.data(), planes.x.size() * sizeof(float));
    std::memcpy(f + 4 * kFrameHead + planes.x.size(), planes.y.data(), planes.y.size() * sizeof(float));
}

void BinnedPairs(const Planes& planes, Vec3 eye, std::span<const Light> lights, const float offset[3],
                 std::vector<std::uint32_t>& pairs) {
    std::vector<std::uint8_t> col, row;
    SlabSets(planes.x, planes.across, eye, lights, offset, col);
    SlabSets(planes.y, planes.down, eye, lights, offset, row);
    const std::size_t count = lights.size();
    pairs.clear();
    for (std::size_t j = 0; j < planes.down; ++j) {
        for (std::size_t i = 0; i < planes.across; ++i) {
            const std::size_t t = j * planes.across + i;
            for (std::size_t l = 0; l < count; ++l) {
                if (col[i * count + l] & row[j * count + l]) pairs.push_back(static_cast<std::uint32_t>(t * count + l));
            }
        }
    }
}

void MovedLights(std::span<const Light> lights, const float offset[3], std::vector<Light>& out) {
    out.assign(lights.begin(), lights.end());
    for (Light& l : out) {
        l.centre.x += offset[0];
        l.centre.y += offset[1];
        l.centre.z += offset[2];
    }
}

bool ViewInputs(const double eye[3], const double target[3], const double ball[3], double radius, double fovyDegrees,
                double aspect, float out[kViewInputs]) noexcept {
    if (!(radius > 0.0)) return false;
    const double d[3] = { eye[0] - ball[0], eye[1] - ball[1], eye[2] - ball[2] };
    const double r = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    if (!(r > 0.0)) return false;
    double f[3] = { target[0] - eye[0], target[1] - eye[1], target[2] - eye[2] };
    const double fn = std::sqrt(f[0] * f[0] + f[1] * f[1] + f[2] * f[2]);
    if (!(fn > 0.0)) return false;
    for (double& c : f) c /= fn;
    // right = unit(f x worldUp), up = right x f (idea 106's MakeView, world up (0, 1, 0)).
    double right[3] = { -f[2], 0.0, f[0] };
    const double rn = std::sqrt(right[0] * right[0] + right[2] * right[2]);
    if (!(rn > 0.0)) return false;
    right[0] /= rn;
    right[2] /= rn;
    const double up[3] = { right[1] * f[2] - right[2] * f[1], right[2] * f[0] - right[0] * f[2],
                           right[0] * f[1] - right[1] * f[0] };
    const double tanY = std::tan(fovyDegrees * kPiD / 360.0);
    const double tanX = tanY * aspect;
    const double bx = -(d[0] * right[0] + d[1] * right[1] + d[2] * right[2]);
    const double by = -(d[0] * up[0] + d[1] * up[1] + d[2] * up[2]);
    const double bz = std::max(-(d[0] * f[0] + d[1] * f[1] + d[2] * f[2]), 1e-6 * r);
    const auto clamp = [](double v) { return std::min(std::max(v, -8.0), 8.0); };
    out[0] = static_cast<float>(d[0] / r);
    out[1] = static_cast<float>(d[1] / r);
    out[2] = static_cast<float>(d[2] / r);
    out[3] = static_cast<float>(std::log(r / radius));
    out[4] = static_cast<float>(clamp(bx / (bz * tanX)));
    out[5] = static_cast<float>(clamp(by / (bz * tanY)));
    return true;
}

std::vector<float> TileUV(std::uint32_t width, std::uint32_t height, std::uint32_t tile) {
    const std::size_t across = width / tile, down = height / tile;
    std::vector<float> uv(across * down * 2);
    for (std::size_t j = 0; j < down; ++j) {
        for (std::size_t i = 0; i < across; ++i) {
            uv[2 * (j * across + i)] = static_cast<float>((static_cast<double>(i) + 0.5) * tile / width);
            uv[2 * (j * across + i) + 1] = static_cast<float>((static_cast<double>(j) + 0.5) * tile / height);
        }
    }
    return uv;
}

bool ParseNet(std::span<const std::uint8_t> bytes, Net& net, std::string& err) {
    std::int32_t head[5] = {};
    if (bytes.size() < 4 + sizeof head || std::memcmp(bytes.data(), kMagic, 4) != 0) {
        err = "not an X153 network file";
        return false;
    }
    std::memcpy(head, bytes.data() + 4, sizeof head);
    if (head[0] != 1 || head[1] != static_cast<std::int32_t>(kViewInputs) || head[2] != static_cast<std::int32_t>(kTileInputs) ||
        head[3] < 1 || head[3] > 1024 || head[4] < 1 || head[4] > 65535) {
        err = "bad X153 header (version, inputs, hidden or outputs)";
        return false;
    }
    net.hidden = static_cast<std::size_t>(head[3]);
    net.outputs = static_cast<std::size_t>(head[4]);
    std::size_t at = 4 + sizeof head;
    if (!TakeFloats(bytes, at, net.hidden * kInputs, net.w0) || !TakeFloats(bytes, at, net.hidden, net.b0) ||
        !TakeFloats(bytes, at, net.outputs * net.hidden, net.w1) || !TakeFloats(bytes, at, net.outputs, net.b1) ||
        at != bytes.size()) {
        err = "the X153 file size does not match its header";
        return false;
    }
    for (const std::vector<float>* v : { &net.w0, &net.b0, &net.w1, &net.b1 }) {
        for (const float x : *v) {
            if (!std::isfinite(x)) {
                err = "a weight is not finite";
                return false;
            }
        }
    }
    return true;
}

bool ReadNet(const std::string& path, Net& net, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    const std::vector<std::uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    if (!ParseNet(bytes, net, err)) {
        err = path + ": " + err;
        return false;
    }
    return true;
}

std::vector<std::uint8_t> SerialiseNet(const Net& net) {
    std::vector<std::uint8_t> out(kMagic, kMagic + 4);
    for (const std::int32_t v : { 1, static_cast<std::int32_t>(kViewInputs), static_cast<std::int32_t>(kTileInputs),
                                  static_cast<std::int32_t>(net.hidden), static_cast<std::int32_t>(net.outputs) }) {
        Put(out, v);
    }
    PutFloats(out, net.w0);
    PutFloats(out, net.b0);
    PutFloats(out, net.w1);
    PutFloats(out, net.b1);
    return out;
}

PackedNet PackNet(const Net& net, std::span<const float> tileUV) {
    PackedNet p;
    p.tiles = tileUV.size() / 2;
    p.hidden = net.hidden;
    p.outputs = net.outputs;
    p.offW0v = p.tiles * p.hidden;
    p.offW1 = p.offW0v + p.hidden * kViewInputs;
    p.offB1 = p.offW1 + p.outputs * p.hidden;
    p.data.assign(p.offB1 + p.outputs, 0.0f);
    for (std::size_t t = 0; t < p.tiles; ++t) {
        for (std::size_t k = 0; k < p.hidden; ++k) {
            const float* w = net.w0.data() + k * kInputs;
            p.data[t * p.hidden + k] = (net.b0[k] + w[kViewInputs] * tileUV[2 * t]) + w[kViewInputs + 1] * tileUV[2 * t + 1];
        }
    }
    for (std::size_t k = 0; k < p.hidden; ++k) {
        for (std::size_t i = 0; i < kViewInputs; ++i) p.data[p.offW0v + k * kViewInputs + i] = net.w0[k * kInputs + i];
    }
    std::copy(net.w1.begin(), net.w1.end(), p.data.begin() + static_cast<std::ptrdiff_t>(p.offW1));
    std::copy(net.b1.begin(), net.b1.end(), p.data.begin() + static_cast<std::ptrdiff_t>(p.offB1));
    return p;
}

void ReferenceLogits(const PackedNet& net, std::size_t tile, const float viewInputs[kViewInputs], std::span<float> logits) {
    std::vector<float> h(net.hidden);
    for (std::size_t k = 0; k < net.hidden; ++k) {
        float acc = net.data[tile * net.hidden + k];
        for (std::size_t i = 0; i < kViewInputs; ++i) acc += net.data[net.offW0v + k * kViewInputs + i] * viewInputs[i];
        h[k] = acc > 0.0f ? acc : 0.0f;
    }
    for (std::size_t l = 0; l < net.outputs; ++l) {
        float acc = net.data[net.offB1 + l];
        const float* w = net.data.data() + net.offW1 + l * net.hidden;
        for (std::size_t k = 0; k < net.hidden; ++k) acc += w[k] * h[k];
        logits[l] = acc;
    }
}

void LearnedPairs(const PackedNet& net, const float viewInputs[kViewInputs], float z, std::span<const std::uint32_t> exact,
                  float margin, std::vector<std::uint32_t>& learned, std::vector<std::uint32_t>& unsure) {
    learned.clear();
    unsure.clear();
    std::vector<float> logits(net.outputs);
    std::size_t have = static_cast<std::size_t>(-1);
    for (const std::uint32_t p : exact) {
        const std::size_t t = p / net.outputs, l = p % net.outputs;
        if (t != have) {
            ReferenceLogits(net, t, viewInputs, logits);
            have = t;
        }
        if (logits[l] >= z) learned.push_back(p);
        if (margin > 0.0f && std::fabs(logits[l] - z) <= margin) unsure.push_back(p);
    }
}

} // namespace nosp::x153
