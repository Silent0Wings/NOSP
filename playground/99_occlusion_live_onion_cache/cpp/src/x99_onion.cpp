// nosp_x99 onion - idea 99 (occlusion live onion cache): the cell function, the reuse test and the LRU slot pool of the
// live cache. Plan: .ignore/implementation/plan_occlusion_live_onion_cache.md, section 3.2.

#include "x99_onion.hpp"

#include "x79_contract.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <limits>
#include <numbers>
#include <stdexcept>

namespace nosp::x99 {

namespace {

constexpr std::int32_t kNoShell = std::numeric_limits<std::int32_t>::min();
constexpr double kShellLimit = 1.0e9; // clamp of the shell index before the int32 cast

}  // namespace

OnionCache::OnionCache(Vector3 rigCentre, double unitRadius, double shellRatio, std::uint32_t cacheDirections,
                       double reuseAngleRad, std::uint32_t slots, std::uint32_t maxIndicesPerSlot)
    : rig_(rigCentre), unit_(unitRadius), maxIndices_(maxIndicesPerSlot) {
    if (!(unitRadius > 0.0) || !std::isfinite(unitRadius)) throw std::invalid_argument("x99: unit radius must be > 0");
    if (!(shellRatio > 1.0) || !std::isfinite(shellRatio)) throw std::invalid_argument("x99: shell ratio must be > 1");
    if (cacheDirections == 0) throw std::invalid_argument("x99: cache directions must be > 0");
    if (!(reuseAngleRad >= 0.0 && reuseAngleRad <= std::numbers::pi)) {
        throw std::invalid_argument("x99: reuse angle must be in [0, pi]");
    }
    if (slots == 0) throw std::invalid_argument("x99: slots must be > 0");
    if (maxIndicesPerSlot == 0) throw std::invalid_argument("x99: max indices per slot must be > 0");

    logRatio_ = std::log(shellRatio);
    cosReuse_ = std::cos(reuseAngleRad);

    // The cache directions: idea 79's Fibonacci lattice, normalised in double.
    directions_.reserve(cacheDirections);
    for (std::uint32_t i = 0; i < cacheDirections; ++i) {
        const Vector3 f = nosp::x79::FibonacciDirection(i, cacheDirections);
        const double x = static_cast<double>(f.x);
        const double y = static_cast<double>(f.y);
        const double z = static_cast<double>(f.z);
        const double len = std::sqrt(x * x + y * y + z * z);
        directions_.push_back(OnionDir{ x / len, y / len, z / len });
    }

    slots_.resize(slots);
}

bool OnionCache::DirOf(Vector3 camera, OnionDir& out) const noexcept {
    const double dx = static_cast<double>(camera.x) - static_cast<double>(rig_.x);
    const double dy = static_cast<double>(camera.y) - static_cast<double>(rig_.y);
    const double dz = static_cast<double>(camera.z) - static_cast<double>(rig_.z);
    const double dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(dist > 0.0) || !std::isfinite(dist)) {
        out = OnionDir{};
        return false;
    }
    out = OnionDir{ dx / dist, dy / dist, dz / dist };
    return true;
}

CellKey OnionCache::Cell(Vector3 camera) const noexcept {
    OnionDir d{};
    if (!DirOf(camera, d)) return CellKey{ kNoShell, -1 };

    const double dx = static_cast<double>(camera.x) - static_cast<double>(rig_.x);
    const double dy = static_cast<double>(camera.y) - static_cast<double>(rig_.y);
    const double dz = static_cast<double>(camera.z) - static_cast<double>(rig_.z);
    const double dist = std::sqrt(dx * dx + dy * dy + dz * dz);
    const double shell = std::floor(std::log(dist / unit_) / logRatio_);

    // Nearest direction by largest dot product; the lower index wins a tie.
    std::int32_t best = 0;
    double bestDot = -std::numeric_limits<double>::infinity();
    for (std::size_t i = 0; i < directions_.size(); ++i) {
        const OnionDir& c = directions_[i];
        const double dot = c.x * d.x + c.y * d.y + c.z * d.z;
        if (dot > bestDot) {
            bestDot = dot;
            best = static_cast<std::int32_t>(i);
        }
    }
    return CellKey{ static_cast<std::int32_t>(std::clamp(shell, -kShellLimit, kShellLimit)), best };
}

std::int32_t OnionCache::Find(CellKey key, Vector3 camera) const noexcept {
    OnionDir d{};
    if (!DirOf(camera, d)) return -1;
    for (std::size_t i = 0; i < slots_.size(); ++i) {
        const Slot& s = slots_[i];
        if (!s.used || !(s.key == key)) continue;
        const double dx = static_cast<double>(camera.x) - static_cast<double>(s.centre.x);
        const double dy = static_cast<double>(camera.y) - static_cast<double>(s.centre.y);
        const double dz = static_cast<double>(camera.z) - static_cast<double>(s.centre.z);
        const double r = static_cast<double>(s.radius);
        if (dx * dx + dy * dy + dz * dz <= r * r) return static_cast<std::int32_t>(i);
    }
    return -1;
}

std::int32_t OnionCache::Insert(CellKey key, Vector3 camera, float radius) noexcept {
    // First unused slot, else the least recently used one.
    std::size_t pick = 0;
    for (std::size_t i = 0; i < slots_.size(); ++i) {
        if (!slots_[i].used) {
            pick = i;
            break;
        }
        if (slots_[i].lastUse < slots_[pick].lastUse) pick = i;
    }
    Slot& s = slots_[pick];
    s.key = key;
    s.used = true;
    s.lastUse = ++clock_;
    if (!DirOf(camera, s.dir)) s.dir = OnionDir{};
    s.centre = camera;
    s.radius = radius;
    return static_cast<std::int32_t>(pick);
}

void OnionCache::Touch(std::int32_t slot) noexcept {
    if (slot < 0 || static_cast<std::size_t>(slot) >= slots_.size()) return;
    Slot& s = slots_[static_cast<std::size_t>(slot)];
    if (s.used) s.lastUse = ++clock_;
}

bool OnionSelfCheck(std::string& err) {
    bool ok = true;
    const auto expect = [&ok, &err](bool cond, const char* what) {
        if (cond) return;
        ok = false;
        err += what;
        err += "\n";
    };

    // Rig at the origin, unit 1, shell ratio 1.25, 256 directions, reuse 0.1 rad, 2 slots, 3 indices per slot.
    OnionCache cache(Vector3{ 0.0f, 0.0f, 0.0f }, 1.0, 1.25, 256, 0.1, 2, 3);

    // A point on +x at distance 1.25^2.5: log(dist) / log(1.25) = 2.5, so shell 2.
    const double r = std::pow(1.25, 2.5);
    const Vector3 a{ static_cast<float>(r), 0.0f, 0.0f };
    const CellKey keyA = cache.Cell(a);
    expect(keyA.shell == 2, "a point at unit * 1.25^2.5 is in shell 2");

    // Insert, then the same camera hits the slot.
    const std::int32_t slotA = cache.Insert(keyA, a, 0.2f);
    expect(cache.Find(keyA, a) == slotA, "a camera with the inserted direction hits its slot");

    // A camera 0.5 rad away in the same shell is outside reuse (0.1 rad): a miss.
    const Vector3 far{ static_cast<float>(r * std::cos(0.5)), static_cast<float>(r * std::sin(0.5)), 0.0f };
    expect(cache.Find(keyA, far) == -1, "a camera 0.5 rad from the stored one misses (outside its 0.2 ball)");

    // LRU with two slots: insert B (+y) and C (+z), touch the slot of B, so C is the oldest and is evicted by D (-x).
    const Vector3 b{ 0.0f, static_cast<float>(r), 0.0f };
    const Vector3 c{ 0.0f, 0.0f, static_cast<float>(r) };
    const Vector3 d{ static_cast<float>(-r), 0.0f, 0.0f };
    const std::int32_t slotB = cache.Insert(cache.Cell(b), b, 0.2f);
    const std::int32_t slotC = cache.Insert(cache.Cell(c), c, 0.2f);
    expect(slotB != slotC, "two inserts into two slots use different slots");
    cache.Touch(slotB);
    const std::int32_t slotD = cache.Insert(cache.Cell(d), d, 0.2f);
    expect(slotD == slotC, "with two slots, the least recently used slot (C) is evicted");
    expect(cache.Find(cache.Cell(c), c) == -1, "the evicted cell C misses");
    expect(cache.Find(cache.Cell(b), b) == slotB, "the touched cell B still hits");
    expect(cache.Find(cache.Cell(d), d) == slotD, "the new cell D hits its slot");

    return ok;
}

} // namespace nosp::x99
