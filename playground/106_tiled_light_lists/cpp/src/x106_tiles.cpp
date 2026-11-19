// Idea 106: tile frusta and the two culls (declarations in x106_tiles.hpp). Pure arithmetic: no allocation, no GL.

#include "x106_tiles.hpp"

#include <cmath>

namespace nosp::x106 {

namespace {

constexpr float kPi = 3.14159265358979323846f;

Vec3 Add(Vec3 a, Vec3 b) noexcept { return Vec3{ a.x + b.x, a.y + b.y, a.z + b.z }; }
Vec3 Sub(Vec3 a, Vec3 b) noexcept { return Vec3{ a.x - b.x, a.y - b.y, a.z - b.z }; }
Vec3 Scale(Vec3 a, float s) noexcept { return Vec3{ a.x * s, a.y * s, a.z * s }; }
float Dot(Vec3 a, Vec3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec3 Cross(Vec3 a, Vec3 b) noexcept {
    return Vec3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
Vec3 Normalize(Vec3 a) noexcept {
    const float len = std::sqrt(Dot(a, a));
    return len > 0.0f ? Scale(a, 1.0f / len) : a;
}

} // namespace

View MakeView(Vec3 eye, Vec3 target, float fovyDegrees, float aspect) {
    View v;
    v.eye = eye;
    v.forward = Normalize(Sub(target, eye));
    const Vec3 worldUp{ 0.0f, 1.0f, 0.0f };
    v.right = Normalize(Cross(v.forward, worldUp));
    v.up = Cross(v.right, v.forward);
    v.tanHalfY = std::tan(fovyDegrees * kPi / 360.0f);
    v.tanHalfX = v.tanHalfY * aspect;
    return v;
}

std::size_t TilesAcross(std::uint32_t width, std::uint32_t tile) noexcept { return width / tile; }
std::size_t TilesDown(std::uint32_t height, std::uint32_t tile) noexcept { return height / tile; }

void BuildFrusta(const View& view, std::uint32_t width, std::uint32_t height, std::uint32_t tile,
                 std::span<TileFrustum> out) noexcept {
    const std::size_t across = TilesAcross(width, tile);
    const std::size_t down = TilesDown(height, tile);
    // Ray through the image point with normalised device coordinates (ndcX, ndcY): image y grows downwards.
    const auto ray = [&view](float ndcX, float ndcY) {
        return Add(view.forward, Add(Scale(view.right, ndcX * view.tanHalfX), Scale(view.up, ndcY * view.tanHalfY)));
    };
    const auto ndcX = [width](float px) { return 2.0f * px / static_cast<float>(width) - 1.0f; };
    const auto ndcY = [height](float py) { return 1.0f - 2.0f * py / static_cast<float>(height); };
    const float t = static_cast<float>(tile);
    for (std::size_t j = 0; j < down; ++j) {
        for (std::size_t i = 0; i < across; ++i) {
            const float x0 = static_cast<float>(i) * t;
            const float x1 = x0 + t;
            const float y0 = static_cast<float>(j) * t;
            const float y1 = y0 + t;
            const Vec3 corner[4] = { ray(ndcX(x0), ndcY(y0)), ray(ndcX(x1), ndcY(y0)), ray(ndcX(x1), ndcY(y1)),
                                     ray(ndcX(x0), ndcY(y1)) };
            const Vec3 middle = ray(ndcX(0.5f * (x0 + x1)), ndcY(0.5f * (y0 + y1)));
            TileFrustum& f = out[j * across + i];
            for (std::size_t k = 0; k < 4; ++k) {
                Vec3 n = Normalize(Cross(corner[k], corner[(k + 1) % 4]));
                if (Dot(n, middle) < 0.0f) n = Scale(n, -1.0f); // inward: the tile's centre ray is on the positive side
                f.normal[k] = n;
            }
        }
    }
}

bool Inside(const TileFrustum& frustum, Vec3 eye, const Light& light) noexcept {
    const Vec3 d = Sub(light.centre, eye);
    for (const Vec3& n : frustum.normal) {
        if (Dot(n, d) < -light.radius) return false;
    }
    return true;
}

std::size_t CullBaseline(std::span<const TileFrustum> frusta, Vec3 eye, std::span<const Light> lights,
                         std::span<std::uint32_t> out, std::uint64_t& tests) noexcept {
    std::size_t kept = 0;
    const std::size_t count = lights.size();
    for (std::size_t t = 0; t < frusta.size(); ++t) {
        for (std::size_t l = 0; l < count; ++l) {
            ++tests;
            if (Inside(frusta[t], eye, lights[l])) out[kept++] = static_cast<std::uint32_t>(t * count + l);
        }
    }
    return kept;
}

std::size_t CullLearned(std::span<const TileFrustum> frusta, Vec3 eye, std::span<const Light> lights,
                        std::span<const float> probs, float tau, std::span<std::uint32_t> out,
                        std::uint64_t& tests) noexcept {
    std::size_t kept = 0;
    const std::size_t count = lights.size();
    for (std::size_t t = 0; t < frusta.size(); ++t) {
        const float* p = probs.data() + t * count;
        for (std::size_t l = 0; l < count; ++l) {
            if (p[l] < tau) continue; // the learned list skips this light for this tile
            ++tests;
            if (Inside(frusta[t], eye, lights[l])) out[kept++] = static_cast<std::uint32_t>(t * count + l);
        }
    }
    return kept;
}

void MarkPairs(std::span<const std::uint32_t> list, std::span<std::uint8_t> mask) noexcept {
    for (std::uint8_t& m : mask) m = 0;
    for (const std::uint32_t p : list) mask[p] = 1;
}

std::size_t LitTiles(std::span<const std::uint32_t> list, std::size_t lightCount) noexcept {
    std::size_t lit = 0;
    std::size_t last = 0;
    for (std::size_t i = 0; i < list.size(); ++i) {
        const std::size_t t = list[i] / lightCount;
        if (i == 0 || t != last) ++lit;
        last = t;
    }
    return lit;
}

std::uint64_t ListHash(std::span<const std::uint32_t> list) noexcept {
    std::uint64_t h = 1469598103934665603ULL;
    for (const std::uint32_t p : list) {
        for (int shift = 0; shift < 32; shift += 8) {
            h ^= static_cast<std::uint64_t>((p >> shift) & 0xFFu);
            h *= 1099511628211ULL;
        }
    }
    return h;
}

std::size_t CountHoles(std::span<const std::uint8_t> exact, std::span<const std::uint8_t> learned) noexcept {
    std::size_t holes = 0;
    for (std::size_t i = 0; i < exact.size(); ++i) {
        if (exact[i] != 0 && learned[i] == 0) ++holes;
    }
    return holes;
}

} // namespace nosp::x106
