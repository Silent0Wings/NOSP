// x217_picker - idea 217 (a learned per-node rebuild picker for drifting motion): the native scorers the tool calls per frame.
// Flat float32 arrays, read once from files written by scripts/picker_models.py (write_forest) and scripts/picker_core.py
// (gnn_pack). The per-frame scorers do no allocation: the scratch is fixed-size and lives on the caller's stack.
// The forest scorer is scalar C++. The network has two paths: GnnScore (scalar, the reference for the check) and
// GnnScoreAvx2 (AVX2 with FMA, the one the tool times). A missing or bad file is reported by the loaders (they throw); the
// tool then runs the growth rule at 2.5. Plan: .ignore/implementation/plan_217_drift_node_picker.md, section 6.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::x217 {

inline constexpr std::int32_t kForestMagic = 2171;
inline constexpr std::int32_t kGnnMagic = 217;
inline constexpr std::size_t kTopNodes = 31;      // the fixed top of the tree: depth 0 to 4
inline constexpr std::size_t kFeatures = 12;      // per-node inputs
inline constexpr std::size_t kMaxHidden = 16;     // the largest hidden width the file may hold (H in {8, 16})
inline constexpr std::int32_t kModeMean = 0;      // random forest: mean of the leaves
inline constexpr std::int32_t kModeSum = 1;       // boosted trees: sum of the leaves (raw score)

/// Flat forest: roots[t] is the first node of tree t; a node with feature < 0 is a leaf whose value is `value`.
/// Children are global node ids (left when x[feature] <= threshold).
struct Forest {
    std::int32_t mode = kModeMean;
    std::vector<std::int32_t> roots;
    std::vector<std::int32_t> feature;
    std::vector<float> threshold;
    std::vector<std::int32_t> left;
    std::vector<std::int32_t> right;
    std::vector<float> value;
};

/// Reads the forest file: int32 header [magic, mode, trees, nodes], then int32 roots[trees], int32 feature[nodes],
/// float32 threshold[nodes], int32 left[nodes], int32 right[nodes], float32 value[nodes]. Throws std::runtime_error on a
/// short file, a wrong magic, a feature id of 12 or more, or a child id that is not a later node of the file.
void LoadForest(const std::string& path, Forest& out);

/// Checks the arrays of a forest built in memory (the same checks as LoadForest). Throws std::runtime_error.
void CheckForest(const Forest& f);

/// Score of one row of 12 features (scalar, no allocation). Mean or sum of the trees' leaves by the file's mode.
float ForestScore(const Forest& f, const float* x) noexcept;

/// Graph network: w_in (H x 12), b_in (H), per round w_self, w_parent, w_child (H x H each) and b (H), then w_out (H) and
/// b_out. Stored as one float32 body after the int32 header [magic, features, hidden, rounds]. Zero rounds is a per-node
/// network (12-H-1): no neighbour is read.
struct Gnn {
    std::size_t features = kFeatures;
    std::size_t hidden = 0;
    std::size_t rounds = 0;
    std::vector<float> body;
    // Offsets into body, set by FinishGnn.
    std::size_t off_w_in = 0, off_b_in = 0, off_rounds = 0, off_w_out = 0, off_b_out = 0;
    // The AVX2 copy, set by FinishGnn: every matrix stored by column (one column of `padded` floats per input), padded
    // with zeros to a multiple of 8. Order: w_in (12 columns), b_in, per round w_self, w_parent, w_child (hidden columns
    // each) and b, then w_out.
    std::size_t padded = 0;
    std::vector<float> cols;
};

/// Reads the network file. Throws std::runtime_error on a wrong magic, a width other than 12, a hidden width above
/// kMaxHidden, or a body of the wrong size.
void LoadGnn(const std::string& path, Gnn& out);

/// Sets the offsets and the AVX2 copy from hidden, rounds and body (a network built in memory calls it once).
/// Throws std::runtime_error when the body size does not match.
void FinishGnn(Gnn& g);

/// Scores the 31 nodes of the fixed top (x: 31 rows of 12 floats, row-major; out: 31 floats). Scalar, no allocation: the
/// hidden states live in fixed arrays. Parents and children are the breadth-first neighbours (children of i: 2i+1, 2i+2).
void GnnScore(const Gnn& g, const float* x, float* out) noexcept;

/// The same scores with AVX2 and FMA (equal to GnnScore within float rounding; the tool's self-check compares them).
void GnnScoreAvx2(const Gnn& g, const float* x, float* out) noexcept;

/// The tool's rule for one candidate node (matches picker_core.node_decision). Returns true to rebuild. `reason`
/// receives "safety", "fallback_growth" or "picker".
bool NodeDecision(float area_ratio, float score, float tau, float safety_ratio, float growth_tau, const char** reason) noexcept;

}  // namespace nosp::x217
