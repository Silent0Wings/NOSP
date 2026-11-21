// The two passes' numbers of feature 175's last submitted frame, separately (plan_app_runnable_winners.md, step 6).
// Stats() of the feature is the sum of both passes; the same-answers check (tests/features/same_answers_175.cpp) reads
// the parts: the sun pass's casters against 169, the camera pass's kept objects and parts against 171.
#pragma once

#include "nosp/features/SceneFeature.hpp"

#include <cstddef>
#include <cstdint>

namespace nosp::features {

struct CombinedParts175 {
    std::size_t sunGroups = 0;        ///< groups the sun pass draws (its casters, last Decide)
    std::uint64_t sunTriangles = 0;   ///< triangles of those casters
    std::size_t camKept = 0;          ///< objects the camera pass keeps (last Decide)
    std::uint64_t camGroups = 0;      ///< parts the camera pass's cache lists drew (last Submit)
    std::uint64_t camTriangles = 0;   ///< triangles of those parts
};

/// The parts of \p feature when it is feature 175 (after a Decide and a Submit); false for any other feature.
[[nodiscard]] bool CombinedPartsOf(const SceneFeature& feature, CombinedParts175& out);

} // namespace nosp::features
