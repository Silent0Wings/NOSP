// Idea 205's growth rule (see GrowthRule205.hpp). The tree functions are idea 184's x184_tree (refit, SAH sum, subtree rebuild
// with the same split rule as idea 100's build_tree, candidate roots, triangle refresh) and the two update loops are
// nosp_x184_refit_reset.cpp's BaselineUpdate (engine rule) and GrowthUpdate (growth rule), copied and cleaned. Single thread;
// no allocation and no file read per frame once Load has reserved the scratch and read the test paths.

#include "nosp/features/GrowthRule205.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>
#include <stdexcept>
#include <utility>

namespace nosp::features {

namespace {

using Tree = GrowthRule205::Tree;
using Shape = GrowthRule205::Shape;
using Scratch = GrowthRule205::Scratch;

constexpr std::size_t kBoxFloats = GrowthRule205::kBoxFloats;
constexpr std::size_t kPathCount = GrowthRule205::kPathCount;
constexpr std::size_t kFullHeaderBytes = 3 * sizeof(std::int32_t); // paths, frames, groups
constexpr std::size_t kCutHeaderBytes = 4 * sizeof(std::int32_t);  // first path, paths, frames, groups

/// Reads exactly \p bytes bytes; false on a short read.
bool ReadBytes(std::istream& in, void* dst, std::size_t bytes) {
    in.read(static_cast<char*>(dst), static_cast<std::streamsize>(bytes));
    return static_cast<std::size_t>(in.gcount()) == bytes;
}

/// Reads the tree file of idea 184 (plan 3.6): int32 N, left[N], right[N], group[N], float32 box_min[3N], box_max[3N], then
/// int32 triangles[G] of each group, G the number of leaves. Throws std::runtime_error on a short or inconsistent file.
void LoadTree(const std::string& path, Tree& out, std::size_t& groups) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open tree file " + path);
    std::int32_t n = 0;
    if (!ReadBytes(in, &n, sizeof n) || n <= 0) throw std::runtime_error("tree file " + path + " has no node count");
    const auto nn = static_cast<std::size_t>(n);
    out.left.resize(nn);
    out.right.resize(nn);
    out.group.resize(nn);
    out.boxMin.resize(3 * nn);
    out.boxMax.resize(3 * nn);
    const bool ok = ReadBytes(in, out.left.data(), nn * sizeof(std::int32_t)) &&
                    ReadBytes(in, out.right.data(), nn * sizeof(std::int32_t)) &&
                    ReadBytes(in, out.group.data(), nn * sizeof(std::int32_t)) &&
                    ReadBytes(in, out.boxMin.data(), 3 * nn * sizeof(float)) &&
                    ReadBytes(in, out.boxMax.data(), 3 * nn * sizeof(float));
    if (!ok) throw std::runtime_error("tree file " + path + " is short");
    groups = 0;
    for (std::size_t k = 0; k < nn; ++k) {
        const bool leaf = out.left[k] < 0;
        if (leaf != (out.right[k] < 0)) throw std::runtime_error("tree node " + std::to_string(k) + " has one child");
        if (leaf) {
            if (out.group[k] < 0) throw std::runtime_error("tree leaf " + std::to_string(k) + " has no group");
            ++groups;
        } else {
            const auto ki = static_cast<std::int32_t>(k);
            if (out.left[k] <= ki || out.right[k] <= ki || out.left[k] >= n || out.right[k] >= n) {
                throw std::runtime_error("tree node " + std::to_string(k) + " has a child id out of order");
            }
        }
    }
    out.groupTri.resize(groups);
    if (!ReadBytes(in, out.groupTri.data(), groups * sizeof(std::int32_t))) {
        throw std::runtime_error("tree file " + path + " has no triangle count per group");
    }
    for (std::size_t k = 0; k < nn; ++k) {
        if (out.left[k] < 0 && static_cast<std::size_t>(out.group[k]) >= groups) {
            throw std::runtime_error("tree leaf " + std::to_string(k) + " names a group out of range");
        }
    }
    for (const std::int32_t v : out.groupTri) {
        if (v < 0) throw std::runtime_error("tree file " + path + " has a negative triangle count");
    }
    out.tri.assign(nn, 0);
}

/// The candidates of \p t for a depth cap, ascending node id (idea 184's MakeShape without the features it does not use).
void MakeShape(const Tree& t, std::int32_t maxRootDepth, Shape& s) {
    const std::size_t n = t.left.size();
    std::vector<std::int32_t> depth(n, 0);
    std::vector<std::int32_t> parentNode(n, -1);
    for (std::size_t k = 0; k < n; ++k) {
        if (t.left[k] >= 0) {
            const auto l = static_cast<std::size_t>(t.left[k]);
            const auto r = static_cast<std::size_t>(t.right[k]);
            depth[l] = depth[k] + 1;
            depth[r] = depth[k] + 1;
            parentNode[l] = static_cast<std::int32_t>(k);
            parentNode[r] = static_cast<std::int32_t>(k);
        }
    }
    std::vector<std::int32_t> candIndex(n, -1);
    s.cand.clear();
    s.parent.clear();
    for (std::size_t k = 0; k < n; ++k) {
        if (t.left[k] >= 0 && depth[k] <= maxRootDepth) {
            candIndex[k] = static_cast<std::int32_t>(s.cand.size());
            s.cand.push_back(static_cast<std::int32_t>(k));
        }
    }
    for (const std::int32_t k : s.cand) {
        const std::int32_t p = parentNode[static_cast<std::size_t>(k)];
        // A candidate's parent is shallower, hence a candidate too (depth at most the cap), except for the root.
        s.parent.push_back(p >= 0 ? candIndex[static_cast<std::size_t>(p)] : -1);
    }
}

void CopyTree(const Tree& from, Tree& to) {
    to.left = from.left;
    to.right = from.right;
    to.group = from.group;
    to.boxMin = from.boxMin;
    to.boxMax = from.boxMax;
    to.groupTri = from.groupTri;
    to.tri = from.tri;
}

/// The surface area of node k's box.
double BoxSah(const Tree& t, std::size_t k) {
    const double dx = std::max(0.0f, t.boxMax[3 * k] - t.boxMin[3 * k]);
    const double dy = std::max(0.0f, t.boxMax[3 * k + 1] - t.boxMin[3 * k + 1]);
    const double dz = std::max(0.0f, t.boxMax[3 * k + 2] - t.boxMin[3 * k + 2]);
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

/// The SAH sum: the summed surface area of the inner nodes' boxes.
double SahSum(const Tree& t) {
    double sum = 0.0;
    const std::size_t n = t.left.size();
    for (std::size_t k = 0; k < n; ++k) {
        if (t.left[k] >= 0) sum += BoxSah(t, k);
    }
    return sum;
}

/// Refit: every leaf takes its group's box, every inner node the union of its children (children have larger ids, so one
/// reverse pass).
void RefitAll(Tree& t, const float* gb) {
    const std::size_t n = t.left.size();
    for (std::size_t k = n; k-- > 0;) {
        if (t.left[k] < 0) {
            const std::size_t base = static_cast<std::size_t>(t.group[k]) * kBoxFloats;
            for (std::size_t a = 0; a < 3; ++a) {
                t.boxMin[3 * k + a] = gb[base + a];
                t.boxMax[3 * k + a] = gb[base + 3 + a];
            }
        } else {
            const auto l = static_cast<std::size_t>(t.left[k]);
            const auto r = static_cast<std::size_t>(t.right[k]);
            for (std::size_t a = 0; a < 3; ++a) {
                t.boxMin[3 * k + a] = std::min(t.boxMin[3 * l + a], t.boxMin[3 * r + a]);
                t.boxMax[3 * k + a] = std::max(t.boxMax[3 * l + a], t.boxMax[3 * r + a]);
            }
        }
    }
}

/// The triangle sum of every node from its groups (one reverse pass), used at reset.
void SumTriangles(Tree& t) {
    const std::size_t n = t.left.size();
    for (std::size_t k = n; k-- > 0;) {
        if (t.left[k] < 0) {
            t.tri[k] = t.groupTri[static_cast<std::size_t>(t.group[k])];
        } else {
            t.tri[k] = t.tri[static_cast<std::size_t>(t.left[k])] + t.tri[static_cast<std::size_t>(t.right[k])];
        }
    }
}

/// The triangle sums under \p root only (the subtree whose groups a rebuild moved; ancestors keep their groups).
void RefreshTriangles(Tree& t, std::int32_t root, Scratch& s) {
    s.nodes.clear();
    s.stack.clear();
    s.stack.push_back(root);
    while (!s.stack.empty()) {
        const auto k = static_cast<std::size_t>(s.stack.back());
        s.stack.pop_back();
        s.nodes.push_back(static_cast<std::int32_t>(k));
        if (t.left[k] >= 0) {
            s.stack.push_back(t.left[k]);
            s.stack.push_back(t.right[k]);
        }
    }
    // Preorder collection: a parent precedes its children, so walking the list backwards visits children first.
    for (std::size_t i = s.nodes.size(); i-- > 0;) {
        const auto k = static_cast<std::size_t>(s.nodes[i]);
        if (t.left[k] < 0) {
            t.tri[k] = t.groupTri[static_cast<std::size_t>(t.group[k])];
        } else {
            t.tri[k] = t.tri[static_cast<std::size_t>(t.left[k])] + t.tri[static_cast<std::size_t>(t.right[k])];
        }
    }
}

inline float CentreOf(const float* gb, std::int32_t g, int axis) {
    const std::size_t base = static_cast<std::size_t>(g) * kBoxFloats;
    return 0.5f * (gb[base + static_cast<std::size_t>(axis)] + gb[base + 3 + static_cast<std::size_t>(axis)]);
}

/// Re-splits the groups ids[0..n) into the subtree of \p node, in place: the longest axis of the centroid box (the lowest axis
/// on a tie), the sort key (centroid, group id), the left child takes the first n / 2 groups. A leaf takes its one group.
void AssignSubtree(Tree& t, const float* gb, std::int32_t node, std::int32_t* ids, std::size_t n) {
    const auto k = static_cast<std::size_t>(node);
    if (t.left[k] < 0) {
        t.group[k] = ids[0];
        return;
    }
    float lo[3] = { CentreOf(gb, ids[0], 0), CentreOf(gb, ids[0], 1), CentreOf(gb, ids[0], 2) };
    float hi[3] = { lo[0], lo[1], lo[2] };
    for (std::size_t i = 1; i < n; ++i) {
        for (int a = 0; a < 3; ++a) {
            const float c = CentreOf(gb, ids[i], a);
            lo[a] = std::min(lo[a], c);
            hi[a] = std::max(hi[a], c);
        }
    }
    int axis = 0;
    for (int a = 1; a < 3; ++a) {
        if (hi[a] - lo[a] > hi[axis] - lo[axis]) axis = a;
    }
    std::sort(ids, ids + n, [&](std::int32_t a, std::int32_t b) {
        const float ca = CentreOf(gb, a, axis);
        const float cb = CentreOf(gb, b, axis);
        if (ca != cb) return ca < cb;
        return a < b;
    });
    const std::size_t half = n / 2;
    AssignSubtree(t, gb, t.left[k], ids, half);
    AssignSubtree(t, gb, t.right[k], ids + half, n - half);
}

/// Rebuilds the subtree under \p root from the groups' current centroids; returns its node count (0 for a leaf root).
std::size_t RebuildSubtree(Tree& t, const float* gb, std::int32_t root, Scratch& s) {
    if (t.left[static_cast<std::size_t>(root)] < 0) return 0;
    s.ids.clear();
    s.stack.clear();
    s.stack.push_back(root);
    std::size_t nodes = 0;
    while (!s.stack.empty()) {
        const auto k = static_cast<std::size_t>(s.stack.back());
        s.stack.pop_back();
        ++nodes;
        if (t.left[k] < 0) {
            s.ids.push_back(t.group[k]);
        } else {
            s.stack.push_back(t.left[k]);
            s.stack.push_back(t.right[k]);
        }
    }
    AssignSubtree(t, gb, root, s.ids.data(), s.ids.size());
    return nodes;
}

/// The rebuild roots of one frame: the top-most candidates whose keep value is below tau (a candidate under a chosen root is
/// skipped). Fills s.roots (node ids) and s.covered (per candidate: under a chosen root, the root included).
void ChooseRoots(const Shape& shape, const float* keep, float tau, Scratch& s) {
    const std::size_t c_count = shape.cand.size();
    s.covered.assign(c_count, 0);
    s.roots.clear();
    for (std::size_t c = 0; c < c_count; ++c) {
        const std::int32_t p = shape.parent[c];
        if (p >= 0 && s.covered[static_cast<std::size_t>(p)]) {
            s.covered[c] = 1;
            continue;
        }
        if (keep[c] < tau) {
            s.roots.push_back(shape.cand[c]);
            s.covered[c] = 1;
        }
    }
}

std::array<float, GrowthRule205::kBoxFloats> BoxOf(const Tree& t, std::size_t k) {
    return { t.boxMin[3 * k], t.boxMin[3 * k + 1], t.boxMin[3 * k + 2], t.boxMax[3 * k], t.boxMax[3 * k + 1],
             t.boxMax[3 * k + 2] };
}

} // namespace

bool GrowthRule205::Load(const std::string& treePath, const std::string& motionPath, std::string& error) {
    Unload();
    try {
        std::size_t groups = 0;
        Tree initial;
        LoadTree(treePath, initial, groups);

        std::ifstream motion(motionPath, std::ios::binary);
        if (!motion) throw std::runtime_error("cannot open motion file " + motionPath);
        motion.seekg(0, std::ios::end);
        const auto size = static_cast<std::int64_t>(motion.tellg());
        motion.seekg(0, std::ios::beg);
        if (size < static_cast<std::int64_t>(kFullHeaderBytes)) throw std::runtime_error("motion file " + motionPath + " has no header");

        // The two layouts (GrowthRule205.hpp): the full file (3 int32 header, paths from 0) and the cut (4 int32 header, paths 64 to 95).
        std::int32_t head[3] = { 0, 0, 0 };
        if (!ReadBytes(motion, head, kFullHeaderBytes)) throw std::runtime_error("motion file " + motionPath + " has no header");
        const auto g = static_cast<std::int64_t>(groups);
        const std::int64_t perFrame = g * static_cast<std::int64_t>(kBoxFloats * sizeof(float)); // bytes per frame
        const std::int64_t p0 = head[0];
        const std::int64_t p1 = head[1];
        const std::int64_t p2 = head[2];
        std::size_t first = 0; // the first path id the file holds
        std::size_t frames = 0;
        std::size_t header = kFullHeaderBytes;
        if (p2 == g && p1 > 0 && p0 > static_cast<std::int64_t>(GrowthRule205::kLastPath) &&
            size == static_cast<std::int64_t>(kFullHeaderBytes) + p0 * p1 * perFrame) {
            frames = static_cast<std::size_t>(p1);
        } else {
            // The cut: its fourth int32 (the groups) completes the header; it holds exactly the test paths.
            std::int32_t extra = 0;
            const bool read = ReadBytes(motion, &extra, sizeof extra);
            const std::int64_t cutFrames = p2;
            const bool cut = read && p0 == static_cast<std::int64_t>(GrowthRule205::kFirstPath) &&
                             p1 == static_cast<std::int64_t>(kPathCount) && cutFrames > 0 && extra == g &&
                             size == static_cast<std::int64_t>(kCutHeaderBytes) + p1 * cutFrames * perFrame;
            if (!cut) {
                throw std::runtime_error("motion file " + motionPath + " is neither the full motion (paths 0 to " +
                                         std::to_string(GrowthRule205::kLastPath) + ") nor the cut (paths " +
                                         std::to_string(GrowthRule205::kFirstPath) + " to " +
                                         std::to_string(GrowthRule205::kLastPath) + ") of this tree (" +
                                         std::to_string(groups) + " groups)");
            }
            first = GrowthRule205::kFirstPath;
            frames = static_cast<std::size_t>(cutFrames);
            header = kCutHeaderBytes;
        }

        // Every test path is read once, here (no read on the frame path).
        const std::size_t floatsPerPath = frames * groups * kBoxFloats;
        block_.assign(kPathCount * floatsPerPath, 0.0f);
        for (std::size_t k = 0; k < kPathCount; ++k) {
            const std::size_t index = GrowthRule205::kFirstPath + k - first;
            const auto at = static_cast<std::streamoff>(header + index * floatsPerPath * sizeof(float));
            motion.clear();
            motion.seekg(at, std::ios::beg);
            if (!motion || !ReadBytes(motion, block_.data() + k * floatsPerPath, floatsPerPath * sizeof(float))) {
                throw std::runtime_error("motion file " + motionPath + " cannot be read for path " +
                                         std::to_string(GrowthRule205::kFirstPath + k));
            }
        }

        initial_ = std::move(initial);
        MakeShape(initial_, kMaxRootDepth, shape_);
        const std::size_t nodes = initial_.left.size();
        const std::size_t c_count = shape_.cand.size();
        scratch_.ids.reserve(groups);
        scratch_.stack.reserve(nodes);
        scratch_.nodes.reserve(nodes);
        scratch_.roots.reserve(nodes);
        scratch_.covered.reserve(nodes);
        scratch_.keep.assign(c_count, 1.0f);
        refArea_.assign(c_count, 0.0);
        growthTree_ = Tree{};
        engineTree_ = Tree{};
        groups_ = groups;
        frames_ = frames;
        loaded_ = true;
        needStart_ = true;
        shown_ = nullptr;
        played_ = 0;
        growthRebuilds_ = 0;
        engineRebuilds_ = 0;
        havePath_ = false;
        StartPath(); // path 64's frame 0: both rules reset to it
        needStart_ = false;
        return true;
    } catch (const std::exception& e) {
        error = e.what();
        Unload();
        return false;
    }
}

void GrowthRule205::Unload() {
    loaded_ = false;
    needStart_ = true;
    groups_ = 0;
    frames_ = 0;
    path_ = 0;
    frame_ = 0;
    pathsStarted_ = 0;
    played_ = 0;
    pathFramesPlayed_ = 0;
    pathGrowthSah_ = 0.0;
    pathEngineSah_ = 0.0;
    pathGrowthUs_ = 0.0;
    pathEngineUs_ = 0.0;
    havePath_ = false;
    lastGrowthUs_ = 0.0;
    lastEngineUs_ = 0.0;
    lastSahRatio_ = 1.0;
    growthRebuilds_ = 0;
    engineRebuilds_ = 0;
    engineSahAtRebuild_ = 0.0;
    shown_ = nullptr;
    initial_ = Tree{};
    growthTree_ = Tree{};
    engineTree_ = Tree{};
    shape_ = Shape{};
    scratch_ = Scratch{};
    refArea_ = std::vector<double>{};
    block_ = std::vector<float>{};
}

void GrowthRule205::StartPath() {
    const std::size_t slot = pathsStarted_ % kPathCount;
    const std::size_t floatsPerPath = frames_ * groups_ * kBoxFloats;
    path_ = GrowthRule205::kFirstPath + slot;
    ++pathsStarted_;
    pathFramesPlayed_ = 0;
    pathGrowthSah_ = 0.0;
    pathEngineSah_ = 0.0;
    pathGrowthUs_ = 0.0;
    pathEngineUs_ = 0.0;
    // The path's frame 0 (as idea 184's ResetArm: refit, triangle sums, the references at frame 0).
    ResetArms(block_.data() + slot * floatsPerPath);
}

void GrowthRule205::ResetArms(const float* frame0) {
    CopyTree(initial_, growthTree_);
    RefitAll(growthTree_, frame0);
    SumTriangles(growthTree_);
    const std::size_t c_count = shape_.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        refArea_[c] = BoxSah(growthTree_, static_cast<std::size_t>(shape_.cand[c]));
    }
    CopyTree(initial_, engineTree_);
    RefitAll(engineTree_, frame0);
    SumTriangles(engineTree_);
    engineSahAtRebuild_ = SahSum(engineTree_);
}

void GrowthRule205::UpdateGrowth(const float* gb, FrameUpdate& out) {
    RefitAll(growthTree_, gb);
    const std::size_t c_count = shape_.cand.size();
    for (std::size_t c = 0; c < c_count; ++c) {
        const auto k = static_cast<std::size_t>(shape_.cand[c]);
        const bool grown = BoxSah(growthTree_, k) > kTau * refArea_[c];
        scratch_.keep[c] = grown ? 0.0f : 1.0f; // ChooseRoots takes the candidates with keep below 0.5
    }
    ChooseRoots(shape_, scratch_.keep.data(), 0.5f, scratch_);
    out.growthRoots = scratch_.roots.size();
    if (scratch_.roots.empty()) return;
    for (const std::int32_t root : scratch_.roots) out.growthNodes += RebuildSubtree(growthTree_, gb, root, scratch_);
    for (const std::int32_t root : scratch_.roots) RefreshTriangles(growthTree_, root, scratch_);
    RefitAll(growthTree_, gb);
    // The covered candidates take their new area as the reference (the growth rule's reset; the frame and diagonal are not kept).
    for (std::size_t c = 0; c < c_count; ++c) {
        if (scratch_.covered[c]) refArea_[c] = BoxSah(growthTree_, static_cast<std::size_t>(shape_.cand[c]));
    }
}

void GrowthRule205::UpdateEngine(const float* gb, FrameUpdate& out) {
    RefitAll(engineTree_, gb);
    const double sah = SahSum(engineTree_);
    if (sah > kSahFactor * engineSahAtRebuild_) {
        const std::size_t nodes = RebuildSubtree(engineTree_, gb, 0, scratch_);
        out.engineRebuilds = nodes > 0 ? 1 : 0;
        out.engineNodes = nodes;
        RefitAll(engineTree_, gb);
        engineSahAtRebuild_ = SahSum(engineTree_);
    }
}

bool GrowthRule205::Advance(FrameUpdate& out) {
    if (!loaded_) return false;
    if (needStart_) {
        StartPath();
        needStart_ = false;
    }
    out = FrameUpdate{};
    out.path = path_;
    out.frame = frame_;
    const std::size_t floatsPerPath = frames_ * groups_ * kBoxFloats;
    const float* gb = block_.data() + (path_ - GrowthRule205::kFirstPath) * floatsPerPath + frame_ * groups_ * kBoxFloats;

    using Clock = std::chrono::steady_clock;
    const auto timed = [](auto&& work) {
        const Clock::time_point t0 = Clock::now();
        work();
        return std::chrono::duration<double, std::micro>(Clock::now() - t0).count();
    };
    // Which update runs first alternates frame by frame. The two trees are independent, so the answers do not depend on the order.
    if ((played_ & 1u) != 0) {
        out.engineUs = timed([&] { UpdateEngine(gb, out); });
        out.growthUs = timed([&] { UpdateGrowth(gb, out); });
    } else {
        out.growthUs = timed([&] { UpdateGrowth(gb, out); });
        out.engineUs = timed([&] { UpdateEngine(gb, out); });
    }

    // Outside both timers: the two SAH sums, the path's sums and the rebuild counts.
    out.growthSah = SahSum(growthTree_);
    out.engineSah = SahSum(engineTree_);
    pathGrowthSah_ += out.growthSah;
    pathEngineSah_ += out.engineSah;
    pathGrowthUs_ += out.growthUs;
    pathEngineUs_ += out.engineUs;
    growthRebuilds_ += out.growthRoots;
    engineRebuilds_ += out.engineRebuilds;
    ++pathFramesPlayed_;
    ++played_;
    shown_ = gb;
    ++frame_;
    if (frame_ >= frames_) {
        const auto n = static_cast<double>(frames_);
        lastGrowthUs_ = pathGrowthUs_ / n;
        lastEngineUs_ = pathEngineUs_ / n;
        lastSahRatio_ = pathEngineSah_ > 0.0 ? pathGrowthSah_ / pathEngineSah_ : 1.0;
        havePath_ = true;
        frame_ = 0;
        needStart_ = true;
    }
    return true;
}

std::array<float, GrowthRule205::kBoxFloats> GrowthRule205::GrowthNodeBox(std::int32_t node) const noexcept {
    return BoxOf(growthTree_, static_cast<std::size_t>(node));
}

std::array<float, GrowthRule205::kBoxFloats> GrowthRule205::RootBox() const noexcept {
    const Tree& t = shown_ != nullptr ? growthTree_ : initial_;
    if (t.left.empty()) return {};
    return BoxOf(t, 0);
}

double GrowthRule205::LastPathSahRatio() const noexcept {
    if (havePath_) return lastSahRatio_;
    return pathEngineSah_ > 0.0 ? pathGrowthSah_ / pathEngineSah_ : 1.0;
}

double GrowthRule205::LastPathGrowthUs() const noexcept {
    if (havePath_) return lastGrowthUs_;
    return pathFramesPlayed_ > 0 ? pathGrowthUs_ / static_cast<double>(pathFramesPlayed_) : 0.0;
}

double GrowthRule205::LastPathEngineUs() const noexcept {
    if (havePath_) return lastEngineUs_;
    return pathFramesPlayed_ > 0 ? pathEngineUs_ / static_cast<double>(pathFramesPlayed_) : 0.0;
}

std::size_t GrowthRule205::ExtraBytes() const noexcept {
    const auto treeBytes = [](const Tree& t) {
        return t.left.capacity() * sizeof(std::int32_t) + t.right.capacity() * sizeof(std::int32_t) +
               t.group.capacity() * sizeof(std::int32_t) + t.boxMin.capacity() * sizeof(float) +
               t.boxMax.capacity() * sizeof(float) + t.groupTri.capacity() * sizeof(std::int32_t) +
               t.tri.capacity() * sizeof(std::int32_t);
    };
    return treeBytes(initial_) + treeBytes(growthTree_) + treeBytes(engineTree_) +
           shape_.cand.capacity() * sizeof(std::int32_t) + shape_.parent.capacity() * sizeof(std::int32_t) +
           scratch_.ids.capacity() * sizeof(std::int32_t) + scratch_.stack.capacity() * sizeof(std::int32_t) +
           scratch_.nodes.capacity() * sizeof(std::int32_t) + scratch_.roots.capacity() * sizeof(std::int32_t) +
           scratch_.covered.capacity() + scratch_.keep.capacity() * sizeof(float) +
           refArea_.capacity() * sizeof(double) + block_.capacity() * sizeof(float);
}

} // namespace nosp::features
