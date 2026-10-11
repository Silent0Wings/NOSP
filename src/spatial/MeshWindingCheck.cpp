#include "nosp/spatial/MeshWindingCheck.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cstring>
#include <queue>
#include <unordered_map>

namespace nosp::spatial {

namespace {

struct PosKey {
    std::uint32_t x, y, z;
    bool operator==(const PosKey& o) const noexcept { return x == o.x && y == o.y && z == o.z; }
};

struct PosKeyHash {
    std::size_t operator()(const PosKey& k) const noexcept {
        std::uint64_t h = 1469598103934665603ull;
        for (std::uint32_t v : { k.x, k.y, k.z }) {
            h ^= v;
            h *= 1099511628211ull;
        }
        return static_cast<std::size_t>(h);
    }
};

[[nodiscard]] PosKey KeyOf(const Vector3& v) noexcept {
    // +0.0 and -0.0 weld together; any other bit difference is a different vertex.
    const auto bits = [](float f) { return std::bit_cast<std::uint32_t>(f == 0.0f ? 0.0f : f); };
    return { bits(v.x), bits(v.y), bits(v.z) };
}

struct EdgeUse {
    std::uint64_t key;    ///< (min vertex << 32) | max vertex
    std::uint32_t face;
    std::uint8_t forward; ///< 1 when the face traverses min -> max
};

[[nodiscard]] double SignedVolumeTerm(const Triangle& t, const Vector3& o, bool flipped) noexcept {
    const double ax = double(t.v0.x) - o.x, ay = double(t.v0.y) - o.y, az = double(t.v0.z) - o.z;
    double bx = double(t.v1.x) - o.x, by = double(t.v1.y) - o.y, bz = double(t.v1.z) - o.z;
    double cx = double(t.v2.x) - o.x, cy = double(t.v2.y) - o.y, cz = double(t.v2.z) - o.z;
    if (flipped) {
        std::swap(bx, cx);
        std::swap(by, cy);
        std::swap(bz, cz);
    }
    return (ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)) / 6.0;
}

} // namespace

WindingReport MeshWindingCheck::CheckAndRepair(std::span<const Triangle> tris,
                                               std::vector<Triangle>& repaired) {
    WindingReport rep;
    const std::size_t nf = tris.size();
    repaired.assign(tris.begin(), tris.end());
    if (nf == 0) {
        rep.consistent = true;
        rep.outward = true;
        return rep;
    }

    // 1. Weld by exact position.
    std::unordered_map<PosKey, std::uint32_t, PosKeyHash> weld;
    weld.reserve(nf * 2);
    std::vector<std::array<std::uint32_t, 3>> face(nf);
    double cx = 0.0, cy = 0.0, cz = 0.0;
    for (std::size_t f = 0; f < nf; ++f) {
        const Vector3* v[3] = { &tris[f].v0, &tris[f].v1, &tris[f].v2 };
        for (int i = 0; i < 3; ++i) {
            const auto [it, inserted] =
                weld.try_emplace(KeyOf(*v[i]), static_cast<std::uint32_t>(weld.size()));
            (void)inserted;
            face[f][i] = it->second;
            cx += v[i]->x;
            cy += v[i]->y;
            cz += v[i]->z;
        }
    }
    const Vector3 centroid{ float(cx / (3.0 * nf)), float(cy / (3.0 * nf)), float(cz / (3.0 * nf)) };

    // 2. Directed edge uses, grouped by undirected edge.
    std::vector<std::uint8_t> degenerate(nf, 0);
    std::vector<EdgeUse> uses;
    uses.reserve(nf * 3);
    for (std::size_t f = 0; f < nf; ++f) {
        const auto& F = face[f];
        if (F[0] == F[1] || F[1] == F[2] || F[0] == F[2]) {
            degenerate[f] = 1;
            ++rep.degenerateFaces;
            continue;
        }
        for (int i = 0; i < 3; ++i) {
            const std::uint32_t a = F[i], b = F[(i + 1) % 3];
            const std::uint32_t lo = std::min(a, b), hi = std::max(a, b);
            uses.push_back({ (std::uint64_t(lo) << 32) | hi, static_cast<std::uint32_t>(f),
                             static_cast<std::uint8_t>(a < b ? 1 : 0) });
        }
    }
    std::sort(uses.begin(), uses.end(), [](const EdgeUse& a, const EdgeUse& b) {
        return a.key < b.key || (a.key == b.key && a.face < b.face);
    });

    // adjacency: (neighbour, relative flip needed)
    std::vector<std::vector<std::pair<std::uint32_t, std::uint8_t>>> adj(nf);
    bool consistent = true;
    for (std::size_t i = 0; i < uses.size();) {
        std::size_t j = i;
        while (j < uses.size() && uses[j].key == uses[i].key) ++j;
        const std::size_t count = j - i;
        if (count == 1) {
            ++rep.boundaryEdges;
        } else if (count == 2) {
            const EdgeUse& a = uses[i];
            const EdgeUse& b = uses[i + 1];
            const std::uint8_t rel = a.forward == b.forward ? 1 : 0;
            if (rel) consistent = false;
            if (a.face != b.face) {
                adj[a.face].push_back({ b.face, rel });
                adj[b.face].push_back({ a.face, rel });
            }
        } else {
            ++rep.nonManifoldEdges;
        }
        i = j;
    }
    rep.consistent = consistent;

    // 3. BFS orientation per component, then outward by signed volume.
    std::vector<int> comp(nf, -1);
    std::vector<std::uint8_t> flip(nf, 0);
    std::vector<double> compVolume;
    std::queue<std::uint32_t> q;
    for (std::size_t s = 0; s < nf; ++s) {
        if (comp[s] >= 0 || degenerate[s]) continue;
        const int c = static_cast<int>(compVolume.size());
        compVolume.push_back(0.0);
        comp[s] = c;
        flip[s] = 0;
        q.push(static_cast<std::uint32_t>(s));
        while (!q.empty()) {
            const std::uint32_t f = q.front();
            q.pop();
            for (const auto& [g, rel] : adj[f]) {
                if (comp[g] >= 0) continue; // already oriented (a conflict = non-orientable, ignored)
                comp[g] = c;
                flip[g] = static_cast<std::uint8_t>(flip[f] ^ rel);
                q.push(g);
            }
        }
    }
    for (std::size_t f = 0; f < nf; ++f) {
        if (comp[f] >= 0) compVolume[std::size_t(comp[f])] += SignedVolumeTerm(tris[f], centroid, flip[f] != 0);
    }
    rep.components = static_cast<std::uint32_t>(compVolume.size());
    double total = 0.0;
    for (std::size_t f = 0; f < nf; ++f) {
        if (comp[f] < 0) continue;
        if (compVolume[std::size_t(comp[f])] < 0.0) flip[f] ^= 1;
    }
    for (std::size_t f = 0; f < nf; ++f) {
        if (comp[f] < 0) continue;
        if (flip[f]) {
            std::swap(repaired[f].v1, repaired[f].v2);
            ++rep.flippedCount;
        }
        total += SignedVolumeTerm(repaired[f], centroid, false);
    }
    rep.signedVolume = total;
    rep.outward = total >= 0.0;
    return rep;
}

} // namespace nosp::spatial
