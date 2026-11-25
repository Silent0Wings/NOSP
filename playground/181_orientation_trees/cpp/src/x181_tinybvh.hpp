// Idea 181: baseline B1, tinybvh's spatial-split tree (BVH::BuildHQ), converted to this idea's node layout so the one
// counted walk (x181_trace.hpp) traces it. Only x181_tinybvh.cpp includes tiny_bvh.h.
#pragma once

#include "x181_builder.hpp"

namespace nosp::x181 {

/// tinybvh's BuildHQ over the whole mesh (SAH with spatial splits; its own cost constants, 1 and 1), built on the
/// calling thread. `bins` is tinybvh's hqbvhbins (its default is 8).
Tree BuildTinyBvhHQ(const Mesh& mesh, int bins);

} // namespace nosp::x181
