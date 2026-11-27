// Idea 205 (the growth rule on small meshes, 5 % quality limit) as a runnable CPU method of the app
// (.ignore/implementation/plan_app_ports_180_183_205_212.md, section 205; owner's answer: "prepare and report", so nothing is
// trained and no network is used). The winner, read only: winning_ideas/205_growth_rule_five_percent/. Its tree code is
// idea 184's x184 tree (playground/184_refit_or_rebuild_reset/cpp/src), copied into GrowthRule205.cpp, never linked.
//
// Per frame, on the CPU, both rules see the same group boxes of one mesh:
//   engine rule: refit every box; when the tree's SAH sum has grown past 1.2 times its value after the last rebuild, rebuild
//                the whole tree, refit, and record that value;
//   growth rule: refit every box; a candidate (an inner node at depth 0 to 4: the top five levels) whose box area is above
//                2.5 times its area at its last rebuild is a rebuild root when no ancestor candidate is one (the top-most).
//                The subtrees of the roots are re-split (median split along the longest centroid axis), their triangle sums
//                refreshed, the boxes refit, and the covered candidates take the new area as their reference.
// Both updates are timed with steady_clock (the update alone). The two updates alternate which one runs first, frame by frame,
// so neither always pays the cold cache. The two SAH sums are read after each frame, outside both timers.
//
// Inputs (read only; a missing or wrong file is an error in Load, never a stand-in):
//   Session (the owner's own mesh, when dataroot::ActiveFor("205")): 03_tree/<mesh>/tree.bin and 04_motion/<mesh>/motion.bin
//       in the session folder, written by tools/sessions_sandbox/ideas/x205.py, in the formats below (96 paths, full layout).
//   Recorded tree: winning_ideas/_output/205_growth_rule_five_percent/full/04_tree/F1_T100k_1/tree.bin (idea 184's tree file).
//   Recorded motion, in order of preference:
//     tools/package/replay_data/205/F1_T100k_1_motion_paths64_95.bin   the cut: paths 64 to 95 only (about 36 MB)
//     playground/_output/205_growth_rule_five_percent/full/05_motion/F1_T100k_1/motion.bin   the full file (96 paths, 109 MB;
//       the motion is not copied into winning_ideas/; the winner's run wrote it here)
//
// Motion layouts (all little endian; G = groups, F = frames per path, 32; a box is 6 float32: min xyz, max xyz):
//   full (96 paths, ids 0 to 95):
//     bytes 0..11     int32 paths (96), int32 frames (F), int32 groups (G)
//     path p starts at byte 12 + p * F * G * 24; frame f of it at + f * G * 24; group g's box at + g * 24
//     total bytes: 12 + 96 * F * G * 24
//   cut (paths 64 to 95 only, written from the full file by the small Python writer in the port report):
//     bytes 0..15     int32 first path id (64), int32 paths in the file (32), int32 frames (F), int32 groups (G)
//     path 64 + k (k = 0 to 31) starts at byte 16 + k * F * G * 24; frame, group offsets as in the full layout
//     total bytes: 16 + 32 * F * G * 24
// Load tells the two apart by their size and header. Paths 64 to 95 (the record's test paths) are played in order, 32 frames
// each, then again. All of them are read into memory once at Load (about 36 MB for the recorded mesh).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features {

class GrowthRule205 {
public:
    static constexpr double kTau = 2.5;              ///< the growth rule's area ratio (the record's frozen setting)
    static constexpr double kSahFactor = 1.2;        ///< the engine rule's rebuild factor (SAH sum past 1.2 times its last value)
    static constexpr std::int32_t kMaxRootDepth = 4; ///< candidate roots: inner nodes at depth 0 to 4 (the top five levels)
    static constexpr std::size_t kFirstPath = 64;    ///< the record's test paths: ids 64 to 95
    static constexpr std::size_t kLastPath = 95;
    static constexpr std::size_t kPathCount = kLastPath - kFirstPath + 1; ///< 32 paths
    static constexpr std::size_t kBoxFloats = 6;     ///< min xyz, max xyz

    /// The tree as the rules update it (idea 184's layout: breadth-first nodes, a child id is larger than its parent's). A leaf
    /// has left == right == -1 and one group; an inner node has group == -1. Boxes: 3 floats per node in boxMin and boxMax.
    struct Tree {
        std::vector<std::int32_t> left;
        std::vector<std::int32_t> right;
        std::vector<std::int32_t> group;
        std::vector<float> boxMin;
        std::vector<float> boxMax;
        std::vector<std::int32_t> groupTri; ///< triangles of each group
        std::vector<std::int32_t> tri;      ///< triangles below each node (kept current for the rebuilt subtrees)
    };

    /// The candidates: inner nodes at depth at most kMaxRootDepth, in ascending node id. parent is the index of the parent
    /// candidate (-1 for the root), so a parent is decided before its children.
    struct Shape {
        std::vector<std::int32_t> cand;
        std::vector<std::int32_t> parent;
    };

    /// Scratch sized once at Load (reserved, then cleared without releasing capacity), so no frame allocates.
    struct Scratch {
        std::vector<std::int32_t> ids;     ///< the groups under a rebuilt root
        std::vector<std::int32_t> stack;   ///< the walk that collects those groups or nodes
        std::vector<std::int32_t> nodes;   ///< the nodes under a root, for the triangle refresh
        std::vector<std::int32_t> roots;   ///< the growth rule's rebuild roots (node ids) of the last frame
        std::vector<std::uint8_t> covered; ///< per candidate: under a chosen root (the root included)
        std::vector<float> keep;           ///< per candidate: the growth rule's keep value (below 0.5 marks a grown candidate)
    };

    /// One frame of both rules: the update time of each (the update alone), what the growth rule re-split, what the engine
    /// rule rebuilt, and the SAH sum of each tree after the frame (untimed).
    struct FrameUpdate {
        std::size_t path = 0;          ///< the motion path id of the frame
        std::size_t frame = 0;         ///< the frame index within the path
        double growthUs = 0.0;
        double engineUs = 0.0;
        std::size_t growthRoots = 0;   ///< subtrees the growth rule re-split this frame
        std::size_t growthNodes = 0;   ///< nodes in those subtrees
        std::size_t engineRebuilds = 0; ///< 1 when the engine rule rebuilt the whole tree this frame, else 0
        std::size_t engineNodes = 0;   ///< nodes the engine rule re-split (0 when it did not rebuild)
        double growthSah = 0.0;
        double engineSah = 0.0;
    };

    GrowthRule205() = default;
    ~GrowthRule205() = default;
    GrowthRule205(const GrowthRule205&) = delete;
    GrowthRule205& operator=(const GrowthRule205&) = delete;

    /// Reads the tree and the motion of paths 64 to 95 (either layout above; checked against the tree's group count and the
    /// file size) into memory, and resets both rules to the first path's frame 0. False with \p error naming the first bad input.
    [[nodiscard]] bool Load(const std::string& treePath, const std::string& motionPath, std::string& error);
    void Unload();
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }

    /// Plays the next frame with both rules. The path changes after its last frame. False when not loaded.
    [[nodiscard]] bool Advance(FrameUpdate& out);

    /// The boxes of the last frame played (6 floats per group: min xyz, max xyz, in group order); nullptr before the first frame.
    [[nodiscard]] const float* GroupBoxes() const noexcept { return shown_; }
    /// A box of the growth tree after the last frame (6 floats: min xyz, max xyz).
    [[nodiscard]] std::array<float, kBoxFloats> GrowthNodeBox(std::int32_t node) const noexcept;
    /// The whole scene's box: the root's box of the last frame, or of the tree file before the first frame.
    [[nodiscard]] std::array<float, kBoxFloats> RootBox() const noexcept;
    /// The subtree roots the growth rule re-split on the last frame (node ids; valid until the next Advance).
    [[nodiscard]] const std::vector<std::int32_t>& GrowthRoots() const noexcept { return scratch_.roots; }

    [[nodiscard]] std::size_t Groups() const noexcept { return groups_; }
    [[nodiscard]] std::size_t Nodes() const noexcept { return initial_.left.size(); }
    [[nodiscard]] std::size_t Candidates() const noexcept { return shape_.cand.size(); }
    [[nodiscard]] std::size_t Frames() const noexcept { return frames_; }
    [[nodiscard]] std::size_t PathId() const noexcept { return path_; }

    /// The growth rule's tree SAH sum over the engine rule's, over the last complete path (32 frames). Before the first complete
    /// path: over the frames played so far (1 before a frame).
    [[nodiscard]] double LastPathSahRatio() const noexcept;
    /// Mean update time per frame (microseconds, the update alone) over the last complete path, for each rule. Before the first
    /// complete path: the mean of the frames played so far (0 before a frame).
    [[nodiscard]] double LastPathGrowthUs() const noexcept;
    [[nodiscard]] double LastPathEngineUs() const noexcept;
    /// True once a whole path (Frames() frames) has been played since Load.
    [[nodiscard]] bool LastPathComplete() const noexcept { return havePath_; }
    /// Rebuilds since Load: the growth rule's subtrees re-split, and the engine rule's whole-tree rebuilds.
    [[nodiscard]] std::size_t GrowthRebuilds() const noexcept { return growthRebuilds_; }
    [[nodiscard]] std::size_t EngineRebuilds() const noexcept { return engineRebuilds_; }

    /// The bytes kept beyond the caller's own data: trees, shape, scratch, the motion of the test paths.
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

private:
    void StartPath();                       ///< begins the next path (its frame 0 is already in memory) and resets both rules
    void ResetArms(const float* frame0);
    void UpdateGrowth(const float* gb, FrameUpdate& out);
    void UpdateEngine(const float* gb, FrameUpdate& out);

    bool loaded_ = false;
    bool needStart_ = true;          ///< the next Advance begins a path
    std::size_t groups_ = 0;
    std::size_t frames_ = 0;
    std::size_t path_ = 0;           ///< the current path id
    std::size_t frame_ = 0;          ///< the next frame index within the current path
    std::size_t pathsStarted_ = 0;   ///< paths begun since Load (the path id cycles through kFirstPath..kLastPath)
    std::size_t played_ = 0;         ///< frames played since Load (orders the two updates)
    std::size_t pathFramesPlayed_ = 0;
    double pathGrowthSah_ = 0.0;     ///< sums over the current path's frames
    double pathEngineSah_ = 0.0;
    double pathGrowthUs_ = 0.0;
    double pathEngineUs_ = 0.0;
    bool havePath_ = false;          ///< a whole path has been played since Load
    double lastGrowthUs_ = 0.0;      ///< per-frame means of the last complete path
    double lastEngineUs_ = 0.0;
    double lastSahRatio_ = 1.0;
    std::size_t growthRebuilds_ = 0;
    std::size_t engineRebuilds_ = 0;
    double engineSahAtRebuild_ = 0.0;

    Tree initial_;                   ///< the tree as the file holds it
    Tree growthTree_;
    Tree engineTree_;
    Shape shape_;
    Scratch scratch_;
    std::vector<double> refArea_;    ///< per candidate: the growth rule's reference area (its box area at its last rebuild)
    std::vector<float> block_;       ///< paths 64 to 95, in order: kPathCount * frames * groups * 6 floats
    const float* shown_ = nullptr;   ///< the last frame played (inside block_)
};

} // namespace nosp::features
