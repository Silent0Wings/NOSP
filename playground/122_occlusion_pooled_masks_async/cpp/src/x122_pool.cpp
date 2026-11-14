// Idea 122: the CPU-only pieces of the pooled-masks tool (tree file, walk, region pool, merge, single-slot handoff).
// Declarations and the contract: x122_pool.hpp. Plan: .ignore/implementation/plan_occlusion_pooled_masks_async.md, sections 3, 4.

#include "x122_pool.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <thread>

namespace nosp::x122 {

namespace {

constexpr std::size_t kCentreBytes = 4 * sizeof(float);

std::int32_t ReadI32(std::string_view bytes, std::size_t offset) noexcept {
    std::int32_t v = 0;
    std::memcpy(&v, bytes.data() + offset, sizeof v); // little endian host (x64 Windows)
    return v;
}

float ReadF32(std::string_view bytes, std::size_t offset) noexcept {
    float v = 0.0f;
    std::memcpy(&v, bytes.data() + offset, sizeof v);
    return v;
}

} // namespace

bool ParseTreeBytes(std::string_view bytes, std::size_t groupCount, NetTree& out, std::string& err) {
    if (bytes.size() < sizeof(std::int32_t)) {
        err = "tree image is shorter than its node count";
        return false;
    }
    const std::int32_t nodes = ReadI32(bytes, 0);
    if (nodes <= 0) {
        err = "tree has no nodes";
        return false;
    }
    const auto n = static_cast<std::size_t>(nodes);
    if (bytes.size() != 4 + 36 * n) {
        err = "tree image has " + std::to_string(bytes.size()) + " bytes, expected " + std::to_string(4 + 36 * n);
        return false;
    }
    out.left.assign(n, 0);
    out.right.assign(n, 0);
    out.group.assign(n, 0);
    out.boxMin.assign(3 * n, 0.0f);
    out.boxMax.assign(3 * n, 0.0f);
    std::size_t at = 4;
    for (std::size_t i = 0; i < n; ++i, at += 4) out.left[i] = ReadI32(bytes, at);
    for (std::size_t i = 0; i < n; ++i, at += 4) out.right[i] = ReadI32(bytes, at);
    for (std::size_t i = 0; i < n; ++i, at += 4) out.group[i] = ReadI32(bytes, at);
    for (std::size_t i = 0; i < 3 * n; ++i, at += 4) out.boxMin[i] = ReadF32(bytes, at);
    for (std::size_t i = 0; i < 3 * n; ++i, at += 4) out.boxMax[i] = ReadF32(bytes, at);

    for (std::size_t i = 0; i < n; ++i) {
        const bool leafL = out.left[i] < 0;
        const bool leafR = out.right[i] < 0;
        if (leafL != leafR) {
            err = "tree node " + std::to_string(i) + " has one child and no other";
            return false;
        }
        if (leafL) {
            const std::int32_t g = out.group[i];
            if (g < 0 || static_cast<std::size_t>(g) >= groupCount) {
                err = "tree leaf " + std::to_string(i) + " names group " + std::to_string(g) + " outside 0.." +
                      std::to_string(groupCount);
                return false;
            }
            continue;
        }
        if (out.left[i] >= nodes || out.right[i] >= nodes) {
            err = "tree node " + std::to_string(i) + " names a child outside the tree";
            return false;
        }
        if (out.group[i] != -1) {
            err = "tree inner node " + std::to_string(i) + " carries a group";
            return false;
        }
    }
    return true;
}

std::uint64_t TreeBytes(const NetTree& tree) noexcept {
    return static_cast<std::uint64_t>(4 + 36 * tree.Nodes());
}

std::size_t WalkKeep(const NetTree& tree, std::span<const float> keepProb, float tau, std::span<std::uint8_t> keep,
                     std::span<std::int32_t> stack) noexcept {
    std::fill(keep.begin(), keep.end(), std::uint8_t{ 0 });
    const std::size_t n = tree.Nodes();
    if (n == 0 || keepProb.size() < n || stack.size() < n) return 0;

    std::size_t top = 0;
    std::size_t tested = 0;
    stack[top++] = 0; // the root is always tested; each node is pushed at most once, so N entries suffice
    while (top > 0) {
        const auto node = static_cast<std::size_t>(stack[--top]);
        ++tested;
        if (!(keepProb[node] >= tau)) continue; // below tau (or NaN): the subtree is dropped
        if (tree.left[node] < 0) {
            const auto g = static_cast<std::size_t>(tree.group[node]);
            if (g < keep.size()) keep[g] = 1;
            continue;
        }
        stack[top++] = tree.right[node];
        stack[top++] = tree.left[node];
    }
    return tested;
}

void ForceNonRemovable(std::span<const std::uint8_t> removable, std::span<std::uint8_t> keep) noexcept {
    const std::size_t n = std::min(removable.size(), keep.size());
    for (std::size_t g = 0; g < n; ++g) {
        if (removable[g] == 0) keep[g] = 1;
    }
}

std::uint64_t MaskId(std::span<const std::uint8_t> mask) noexcept {
    std::uint64_t h = 1469598103934665603ULL; // FNV-1a offset basis
    for (const std::uint8_t b : mask) {
        h ^= b;
        h *= 1099511628211ULL; // FNV prime
    }
    return h >> 1;
}

std::size_t CountKept(std::span<const std::uint8_t> mask) noexcept {
    std::size_t n = 0;
    for (const std::uint8_t b : mask) n += (b != 0) ? 1 : 0;
    return n;
}

std::size_t CountDiffering(std::span<const std::uint8_t> a, std::span<const std::uint8_t> b) noexcept {
    const std::size_t n = std::min(a.size(), b.size());
    std::size_t differ = 0;
    for (std::size_t g = 0; g < n; ++g) differ += (a[g] != b[g]) ? 1 : 0;
    return differ;
}

void DistanceBudgetKeep(std::span<const float> centroids, std::span<const std::uint8_t> removable, Vector3 camera,
                        std::size_t budget, std::span<std::uint32_t> scratch, std::span<float> dist2,
                        std::span<std::uint8_t> keep) noexcept {
    const std::size_t n = std::min({ removable.size(), keep.size(), dist2.size(), centroids.size() / 3 });
    std::size_t m = 0;
    for (std::size_t g = 0; g < n; ++g) {
        if (removable[g] == 0) {
            keep[g] = 1;
            continue;
        }
        keep[g] = 0;
        const double dx = static_cast<double>(centroids[3 * g + 0]) - static_cast<double>(camera.x);
        const double dy = static_cast<double>(centroids[3 * g + 1]) - static_cast<double>(camera.y);
        const double dz = static_cast<double>(centroids[3 * g + 2]) - static_cast<double>(camera.z);
        dist2[g] = static_cast<float>(dx * dx + dy * dy + dz * dz);
        if (m < scratch.size()) scratch[m++] = static_cast<std::uint32_t>(g);
    }
    const std::size_t k = std::min(budget, m);
    if (k > 0 && k < m) {
        std::nth_element(scratch.begin(), scratch.begin() + static_cast<std::ptrdiff_t>(k), scratch.begin() + static_cast<std::ptrdiff_t>(m),
                         [&dist2](std::uint32_t a, std::uint32_t b) { return dist2[a] < dist2[b]; });
    }
    for (std::size_t i = 0; i < k; ++i) keep[scratch[i]] = 1;
}

bool ParsePool(std::string_view maskBytes, std::string_view centreBytes, std::size_t groupCount, RegionPool& out,
               std::string& err) {
    if (groupCount == 0) {
        err = "pool needs at least one group";
        return false;
    }
    if (centreBytes.empty() || centreBytes.size() % kCentreBytes != 0) {
        err = "pool centres must be a non-empty float32 P x 4 image";
        return false;
    }
    const std::size_t p = centreBytes.size() / kCentreBytes;
    if (maskBytes.size() != p * groupCount) {
        err = "pool masks have " + std::to_string(maskBytes.size()) + " bytes, expected " +
              std::to_string(p * groupCount) + " (P x G)";
        return false;
    }
    for (std::size_t i = 0; i < maskBytes.size(); ++i) {
        const auto v = static_cast<std::uint8_t>(maskBytes[i]);
        if (v > 1) {
            err = "pool mask byte " + std::to_string(i) + " is not 0 or 1";
            return false;
        }
    }
    out.centres = p;
    out.groups = groupCount;
    out.masks.assign(maskBytes.size(), 0);
    std::memcpy(out.masks.data(), maskBytes.data(), maskBytes.size());
    out.centre.assign(4 * p, 0.0f);
    for (std::size_t i = 0; i < 4 * p; ++i) out.centre[i] = ReadF32(centreBytes, sizeof(float) * i);
    for (std::size_t c = 0; c < p; ++c) {
        const float* q = out.centre.data() + 4 * c;
        if (!(std::isfinite(q[0]) && std::isfinite(q[1]) && std::isfinite(q[2]) && std::isfinite(q[3]) && q[3] >= 0.0f)) {
            err = "pool centre " + std::to_string(c) + " is not finite with a radius >= 0";
            return false;
        }
    }
    return true;
}

std::uint64_t PoolBytes(const RegionPool& pool) noexcept {
    return static_cast<std::uint64_t>(pool.masks.size() + pool.centre.size() * sizeof(float));
}

std::int32_t PoolLookup(const RegionPool& pool, Vector3 camera, bool& contains) noexcept {
    contains = false;
    std::int32_t best = -1;
    double bestD2 = std::numeric_limits<double>::infinity();
    std::int32_t nearest = 0;
    double nearestD2 = std::numeric_limits<double>::infinity();
    for (std::size_t c = 0; c < pool.centres; ++c) {
        const float* q = pool.centre.data() + 4 * c;
        const double dx = static_cast<double>(camera.x) - static_cast<double>(q[0]);
        const double dy = static_cast<double>(camera.y) - static_cast<double>(q[1]);
        const double dz = static_cast<double>(camera.z) - static_cast<double>(q[2]);
        const double d2 = dx * dx + dy * dy + dz * dz;
        const double r = static_cast<double>(q[3]);
        // Strict comparisons keep the lowest index on a tie.
        if (d2 <= r * r && d2 < bestD2) {
            bestD2 = d2;
            best = static_cast<std::int32_t>(c);
        }
        if (d2 < nearestD2) {
            nearestD2 = d2;
            nearest = static_cast<std::int32_t>(c);
        }
    }
    if (best >= 0) {
        contains = true;
        return best;
    }
    return nearest;
}

HandoffSlot::HandoffSlot(std::size_t groups) : mask_(groups, std::uint8_t{ 0 }) {}

void HandoffSlot::Publish(std::uint32_t frame, std::uint64_t busyNs, std::span<const std::uint8_t> mask) noexcept {
    // Wait only for a reader that is copying right now, then claim the slot for writing.
    std::uint32_t s = state_.load(std::memory_order_acquire);
    for (;;) {
        if (s == kReading || s == kWriting) {
            std::this_thread::yield();
            s = state_.load(std::memory_order_acquire);
            continue;
        }
        if (state_.compare_exchange_weak(s, kWriting, std::memory_order_acq_rel, std::memory_order_acquire)) break;
    }
    const std::size_t n = std::min(mask.size(), mask_.size());
    std::copy_n(mask.data(), n, mask_.data());
    frame_ = frame;
    busy_ = busyNs;
    state_.store(kReady, std::memory_order_release);
}

bool HandoffSlot::TryTake(std::span<std::uint8_t> out, std::uint32_t& frame, std::uint64_t& busyNs) noexcept {
    std::uint32_t s = kReady;
    if (!state_.compare_exchange_strong(s, kReading, std::memory_order_acq_rel, std::memory_order_acquire)) return false;
    const std::size_t n = std::min(out.size(), mask_.size());
    std::copy_n(mask_.data(), n, out.data());
    frame = frame_;
    busyNs = busy_;
    state_.store(kEmpty, std::memory_order_release);
    return true;
}

int PoolSelfCheck(const char* tag) {
    int failures = 0;
    const auto expect = [&failures, tag](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", tag, what);
    };

    // The walk on a five-node tree: root 0 (children 1 and 2), leaf 1 = group 0, inner 2 (children 3 and 4), leaf 3 =
    // group 1, leaf 4 = group 2.
    NetTree t;
    t.left = { 1, -1, 3, -1, -1 };
    t.right = { 2, -1, 4, -1, -1 };
    t.group = { -1, 0, -1, 1, 2 };
    t.boxMin.assign(15, 0.0f);
    t.boxMax.assign(15, 0.0f);
    std::vector<std::int32_t> stack(t.Nodes());
    std::vector<std::uint8_t> keep(3, 0);
    const std::vector<float> probs = { 0.9f, 0.2f, 0.8f, 0.6f, 0.1f };
    std::size_t tested = WalkKeep(t, probs, 0.5f, keep, stack);
    expect(keep == std::vector<std::uint8_t>({ 0, 1, 0 }), "tau 0.5 keeps only the leaf 3 group (group 1)");
    expect(tested == 5, "tau 0.5 tests all five nodes");
    const std::vector<float> probsB = { 0.9f, 0.2f, 0.8f, 0.6f, 0.1f };
    tested = WalkKeep(t, probsB, 0.85f, keep, stack);
    expect(keep == std::vector<std::uint8_t>({ 0, 0, 0 }) && tested == 3,
           "tau 0.85 drops the subtree of node 2 (0.8) and keeps nothing");
    const std::vector<float> probsNan = { 0.9f, 0.9f, std::nanf(""), 0.9f, 0.9f };
    WalkKeep(t, probsNan, 0.5f, keep, stack);
    expect(keep == std::vector<std::uint8_t>({ 1, 0, 0 }), "a NaN keep_prob drops its subtree (group 1 and 2 not kept)");

    // Non-removable groups are always drawn: removable (1, 1, 0) forces group 2 on.
    const std::vector<std::uint8_t> removable = { 1, 1, 0 };
    WalkKeep(t, probs, 0.5f, keep, stack);
    ForceNonRemovable(removable, keep);
    expect(keep == std::vector<std::uint8_t>({ 0, 1, 1 }), "a non-removable group is kept whatever the walk says");

    // Pool lookup on three region balls: (0,0,0) r1, (10,0,0) r1, (0,10,0) r0.5.
    RegionPool pool;
    pool.centres = 3;
    pool.groups = 3;
    pool.centre = { 0.0f, 0.0f, 0.0f, 1.0f, 10.0f, 0.0f, 0.0f, 1.0f, 0.0f, 10.0f, 0.0f, 0.5f };
    pool.masks = { 1, 0, 0, 0, 1, 0, 0, 0, 1 };
    bool contains = false;
    std::int32_t hit = PoolLookup(pool, Vector3{ 0.5f, 0.0f, 0.0f }, contains);
    expect(hit == 0 && contains, "a camera inside region 0 gets region 0");
    hit = PoolLookup(pool, Vector3{ 5.0f, 0.0f, 0.0f }, contains);
    expect(hit == 0 && !contains, "a camera in no region gets the nearest centre, lowest index on a tie");
    hit = PoolLookup(pool, Vector3{ 9.5f, 0.0f, 0.0f }, contains);
    expect(hit == 1 && contains, "a camera inside region 1 gets region 1");
    hit = PoolLookup(pool, Vector3{ 0.0f, 9.0f, 0.0f }, contains);
    expect(hit == 2 && !contains, "a camera outside every ball gets the nearest centre (region 2)");

    // Mask id, kept count and differing count of the per-frame record.
    const std::vector<std::uint8_t> ma = { 1, 0, 1 };
    const std::vector<std::uint8_t> mb = { 0, 1, 1 };
    expect(MaskId(ma) == MaskId(std::vector<std::uint8_t>{ 1, 0, 1 }) && MaskId(ma) != MaskId(mb) &&
               (MaskId(ma) >> 63) == 0,
           "the mask id is stable, tells two masks apart and fits 63 bits");
    expect(CountKept(ma) == 2 && CountDiffering(ma, mb) == 2 && CountDiffering(ma, ma) == 0,
           "kept and differing counts of two masks");

    // The budget-matched distance rule: three removable groups at x = 1, 2, 5 and one non-removable at x = 9. Budget 2 keeps
    // the two nearest removable groups (0 and 1) and the non-removable one; budget 0 keeps only the non-removable one.
    const std::vector<float> cen = { 1.0f, 0.0f, 0.0f, 2.0f, 0.0f, 0.0f, 5.0f, 0.0f, 0.0f, 9.0f, 0.0f, 0.0f };
    const std::vector<std::uint8_t> rem = { 1, 1, 1, 0 };
    std::vector<std::uint32_t> scratch(4);
    std::vector<float> d2(4, 0.0f);
    std::vector<std::uint8_t> kept(4, 0);
    DistanceBudgetKeep(cen, rem, Vector3{ 0.0f, 0.0f, 0.0f }, 2, scratch, d2, kept);
    expect(kept == std::vector<std::uint8_t>({ 1, 1, 0, 1 }), "the distance rule keeps the budget's nearest removable groups");
    DistanceBudgetKeep(cen, rem, Vector3{ 0.0f, 0.0f, 0.0f }, 0, scratch, d2, kept);
    expect(kept == std::vector<std::uint8_t>({ 0, 0, 0, 1 }), "a zero budget keeps only the non-removable groups");

    // The pool file parser: P is the centre bytes over 16; the mask image must hold P x G bytes of 0 or 1.
    {
        const std::vector<float> cen2 = { 0.0f, 0.0f, 0.0f, 1.0f, 5.0f, 0.0f, 0.0f, 1.0f };
        const std::string cb(reinterpret_cast<const char*>(cen2.data()), cen2.size() * sizeof(float));
        const std::string mb("\x01\x00\x00\x01", 4);
        RegionPool rp;
        std::string perr;
        // PoolBytes: P x G = 4 mask bytes (one byte each) + 8 float32 centre values (main session fix 2026-11-14: was 4 * 4).
        expect(ParsePool(mb, cb, 2, rp, perr) && rp.centres == 2 && rp.groups == 2 && PoolBytes(rp) == 4 + 8 * 4,
               "a 2 x 2 pool parses with P = centre bytes / 16");
        expect(!ParsePool(mb.substr(0, 3), cb, 2, rp, perr), "a short pool mask image is rejected");
        bool hit = false;
        expect(PoolLookup(rp, Vector3{ 0.5f, 0.0f, 0.0f }, hit) == 0 && hit, "the lookup takes the containing ball");
        expect(PoolLookup(rp, Vector3{ 3.0f, 0.0f, 0.0f }, hit) == 1 && !hit, "outside every ball, the nearest centre");
    }

    if (failures == 0) std::fprintf(stderr, "%s pool self-check ok\n", tag);
    return failures;
}

} // namespace nosp::x122
