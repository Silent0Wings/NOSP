// Winners 09 (+ its confirmation 59) and 47 (+ its confirmation 61) as runnable scene features (batch 2, unit U1).
//
//   09: a shared node network predicts every node's (axis, t), level by level, and the depth-2 tree is built from
//       its own predictions (idea 09's autoregressive rule). Baseline: the longest-axis tree, depth 2, t = 0.5.
//   47: the root is one fixed plane (axis 1 = y, t = 0.44, the same for every view); the network chooses the
//       splits below it (idea 47's H1 arm). Baseline: the binned SAH tree, depth 2.
//
// Both are COUNTED winners: the panel shows the counted traversal cost of this view (RecursiveTreeCost, ct 1.0,
// ci 1.2, 64 x 64 rays) for the model's tree and for the baseline's, never a time as a result. The decision time
// (the network runs and the tree building) is timed with steady_clock. Model settings: the environment variable
// NOSP_NODEWISE_MODEL = 09 or 59 (feature 09), 47 or 61 (feature 47); the default is the first of each pair.
#pragma once

#include "nosp/features/SceneFeature.hpp"

#include <memory>
#include <string>

namespace nosp::features {

enum class NodeWiseMode { Node09, Hybrid47 };

/// The feature for one mode (the factories in Feature09NodeWise.cpp and Feature47HybridSplit.cpp).
[[nodiscard]] std::unique_ptr<SceneFeature> MakeNodeWiseCore(NodeWiseMode mode);

/// Same-answers check of winner 09 (seed 1337, the 60 held-out views of its run): per view, the depth-2 model tree's
/// counted cost, its depth-1 tree's counted cost and the depth-2 heuristic tree's counted cost, against the winner's
/// recorded per-view costs (05_eval/rows.json). Runs the model through ONNX Runtime; CPU only. False with \p report on
/// any difference beyond the file's printed precision.
[[nodiscard]] bool CheckNodeWise09AgainstWinner(std::string& report);

} // namespace nosp::features
