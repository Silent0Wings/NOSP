#include "nosp/spatial/VendoredExporters.hpp"

// Entrant dispatch with the vendored backends wired in. The exports themselves
// live in each adapter's .cpp (the only place its vendored state is visible).

namespace nosp::spatial {

ExportResult BuildCountedEntrantWithVendored(std::uint16_t entrantId,
                                             const ExportInputs& in,
                                             CountedTree& out) {
    switch (static_cast<EntrantId>(entrantId)) {
        case EntrantId::BvhIndex: return BuildCountedBvhIndex(in, out);
        case EntrantId::TinyBvh:  return BuildCountedTinyBvh(in, out);
        case EntrantId::RTree:    return BuildCountedRTree(in, out);
        default:                  return BuildCountedEntrant(entrantId, in, out);
    }
}

} // namespace nosp::spatial
