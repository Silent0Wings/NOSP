#include "nosp/spatial/HierarchicalDatasetExporter.hpp"

#include <cstring>
#include <fstream>
#include <limits>

namespace nosp::spatial {
namespace {

constexpr std::uint32_t kExpectedCandidateCount = 153; // stepCount 50 -> 3 * 51
constexpr std::size_t kHeaderSize = sizeof(HierarchicalDatasetHeader);   // 64
constexpr std::size_t kViewSize   = sizeof(HierarchicalViewRecord);      // 52
constexpr std::size_t kNodeSize   = sizeof(HierarchicalNodeRecord);      // 684 (v1)
constexpr std::size_t kNodeSizeV2 = sizeof(HierarchicalNodeRecordV2);    // 724 (v2)

[[nodiscard]] std::size_t NodeSizeFor(std::uint16_t version) {
    return version == kHierDatasetVersionV2 ? kNodeSizeV2 : kNodeSize;
}

/// File size implied by a validated header: header + views + nodes. Fixed
/// record sizes make exact-size validation possible BEFORE parsing, the
/// same corruption check DatasetFile::Read performs on the flat format.
[[nodiscard]] std::uintmax_t ExpectedFileSize(const HierarchicalDatasetHeader& h) {
    return static_cast<std::uintmax_t>(kHeaderSize) +
           static_cast<std::uintmax_t>(h.viewCount) * kViewSize +
           static_cast<std::uintmax_t>(h.nodeCount) * NodeSizeFor(h.version);
}

/// Read n bytes from an open stream into a POD array.
template <typename T>
bool ReadPod(std::ifstream& in, T& out) {
    in.read(reinterpret_cast<char*>(&out), sizeof(T));
    return in.good();
}

} // namespace

bool HierarchicalDatasetFile::Write(const std::filesystem::path& path,
                                    std::span<const HierarchicalExportView> views,
                                    float ct, float ci,
                                    std::string* outError,
                                    std::uint16_t version) {
    if (outError) outError->clear();
    auto fail = [&](const std::string& msg) -> bool {
        if (outError) *outError = msg;
        return false;
    };
    if (version != kHierDatasetVersion && version != kHierDatasetVersionV2) {
        return fail("Unsupported hierarchical dataset version " + std::to_string(version) +
                    " requested (1 or 2)");
    }
    const bool v2 = version == kHierDatasetVersionV2;
    const std::size_t nodeSize = NodeSizeFor(version);

    // --- Phase 1: validate EVERYTHING before the file is touched -----------
    std::uint64_t totalNodes = 0;
    std::size_t vIdx = 0;
    for (const HierarchicalExportView& view : views) {
        std::size_t nIdx = 0;
        for (const LabelNode& node : view.label.nodes) {
            if (!v2 && (node.familyId != 0 || node.axis > 2)) {
                return fail("View " + std::to_string(vIdx) + " node " + std::to_string(nIdx) +
                            " carries a non-axis family (id " + std::to_string(node.familyId) +
                            "); version 1 cannot represent it, write version 2");
            }
            if (node.axis >= 0) {
                if (node.costVector.size() != kExpectedCandidateCount) {
                    return fail("View " + std::to_string(vIdx) + " node " + std::to_string(nIdx) +
                                " costVector size mismatch (expected " + std::to_string(kExpectedCandidateCount) +
                                ", got " + std::to_string(node.costVector.size()) + ")");
                }
            } else if (!node.costVector.empty()) {
                return fail("View " + std::to_string(vIdx) + " node " + std::to_string(nIdx) +
                            " is unlabelled but carries a non-empty costVector");
            }
            ++nIdx;
        }
        totalNodes += view.label.nodes.size();
        ++vIdx;
    }
    if (totalNodes > std::numeric_limits<std::uint32_t>::max()) {
        return fail("Total node count (" + std::to_string(totalNodes) + ") exceeds maximum uint32 capacity");
    }

    // --- Phase 2: serialize the payload (deterministic, bit-for-bit) -------
    std::string payload;
    payload.reserve(static_cast<std::size_t>(views.size()) * kViewSize +
                    static_cast<std::size_t>(totalNodes) * nodeSize);

    std::uint32_t runningNode = 0;
    for (const HierarchicalExportView& view : views) {
        HierarchicalViewRecord rec{};
        rec.pose = view.pose; // trivially copyable: bits, not arithmetic
        rec.nodeCount = static_cast<std::uint32_t>(view.label.nodes.size());
        rec.firstNodeIndex = runningNode;
        rec.appliedDepth = view.label.appliedDepth;
        rec.footprint = view.label.footprint;
        payload.append(reinterpret_cast<const char*>(&rec), sizeof(rec));
        runningNode += rec.nodeCount;
    }

    std::uint32_t viewIndex = 0;
    for (const HierarchicalExportView& view : views) {
        std::uint32_t nodeIndex = 0;
        for (const LabelNode& node : view.label.nodes) {
            HierarchicalNodeRecord rec{};
            rec.boxMin[0] = node.bounds.min.x;
            rec.boxMin[1] = node.bounds.min.y;
            rec.boxMin[2] = node.bounds.min.z;
            rec.boxMax[0] = node.bounds.max.x;
            rec.boxMax[1] = node.bounds.max.y;
            rec.boxMax[2] = node.bounds.max.z;
            rec.viewIndex = viewIndex;
            rec.nodeIndex = nodeIndex;
            rec.depth = node.depth;
            rec.parent = node.parent;
            rec.axis = node.axis;
            rec.t = node.t;
            rec.cost = node.cost;
            rec.sahCost = node.sahCost;
            rec.headroomPct = node.headroomPct;
            rec.nearTie = node.nearTie ? 1u : 0u;
            rec.isLeaf = node.isLeaf ? 1u : 0u;
            rec.triCount = node.triCount;
            rec.rayCount = node.rayCount;
            if (node.axis >= 0) {
                // Validated to exactly 153 above; copy, never recompute.
                std::memcpy(rec.costVector, node.costVector.data(),
                            kExpectedCandidateCount * sizeof(float));
            }
            if (v2) {
                HierarchicalNodeRecordV2 r2{};
                r2.base = rec;
                r2.familyId = node.familyId;
                for (int k = 0; k < 4; ++k) r2.params[k] = node.params[k];
                for (int k = 0; k < 5; ++k) r2.perFamilyBestCost[k] = node.perFamilyBestCost[k];
                payload.append(reinterpret_cast<const char*>(&r2), sizeof(r2));
            } else {
                payload.append(reinterpret_cast<const char*>(&rec), sizeof(rec));
            }
            ++nodeIndex;
        }
        ++viewIndex;
    }

    // --- Phase 3: header + CRC over exactly the payload bytes --------------
    HierarchicalDatasetHeader header{};
    header.version = version;
    header.viewCount = static_cast<std::uint32_t>(views.size());
    header.nodeCount = static_cast<std::uint32_t>(totalNodes);
    header.candidateCount = kExpectedCandidateCount;
    header.nodeRecordSize = static_cast<std::uint32_t>(nodeSize);
    header.ct = ct;
    header.ci = ci;
    header.payloadCrc32 = payload.empty()
        ? 0u
        : ComputeCRC32(payload.data(), payload.size());

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out.is_open()) return fail("Failed to open file for writing: " + path.string());
    out.write(reinterpret_cast<const char*>(&header), kHeaderSize);
    if (!payload.empty()) out.write(payload.data(), static_cast<std::streamsize>(payload.size()));
    if (!out.good()) return fail("Write I/O failure for file: " + path.string());
    return true;
}

bool HierarchicalDatasetFile::Read(const std::filesystem::path& path,
                                   HierarchicalDatasetHeader& outHeader,
                                   std::vector<HierarchicalExportView>& outViews,
                                   std::string* outError) {
    // Failure contract mirrors DatasetFile::Read: one actionable sentence,
    // outViews left EMPTY, outHeader untouched (assigned only on success).
    auto fail = [&](const std::string& message) -> bool {
        if (outError) *outError = message;
        outViews.clear();
        return false;
    };

    outViews.clear();

    if (!std::filesystem::exists(path)) {
        return fail("File does not exist: " + path.string());
    }
    const std::uintmax_t fileSize = std::filesystem::file_size(path);
    if (fileSize < kHeaderSize) {
        return fail("File size smaller than header (" + std::to_string(fileSize) + " bytes)");
    }

    std::ifstream in(path, std::ios::binary);
    if (!in.is_open()) {
        return fail("Failed to open file: " + path.string());
    }

    HierarchicalDatasetHeader header{};
    if (!ReadPod(in, header)) {
        return fail("Failed to read header");
    }

    // --- Header validation (magic -> version -> layouts -> size -> CRC) ----
    const char expectedMagic[8] = { 'N','O','S','P','H','I','E','\0' };
    if (std::memcmp(header.magic, expectedMagic, 8) != 0) {
        return fail("Invalid magic identifier (expected NOSPHIE hierarchical dataset)");
    }
    if (header.version != kHierDatasetVersion && header.version != kHierDatasetVersionV2) {
        // Same refusal stance as the flat reader: a layout difference is
        // not recoverable by guessing, so say what to do instead.
        return fail("Unsupported hierarchical dataset version " +
                    std::to_string(header.version) + " (found) vs 1 or 2"
                    " (supported by this build); regenerate the dataset with the "
                    "current exporter instead of reinterpreting this file");
    }
    const bool v2 = header.version == kHierDatasetVersionV2;
    const std::size_t nodeSize = NodeSizeFor(header.version);
    if (header.nodeRecordSize != nodeSize) {
        return fail("Node record size mismatch: header says " +
                    std::to_string(header.nodeRecordSize) + ", compiled record is " +
                    std::to_string(nodeSize) + " for version " + std::to_string(header.version));
    }
    if (header.candidateCount != kExpectedCandidateCount) {
        return fail("Unsupported candidate count " + std::to_string(header.candidateCount) +
                    " (found) vs " + std::to_string(kExpectedCandidateCount) +
                    " (expected); the per-node cost vector layout is pinned to the "
                    "frozen 153-candidate sweep");
    }
    if (fileSize != ExpectedFileSize(header)) {
        return fail("File size corruption: expected " +
                    std::to_string(ExpectedFileSize(header)) + " bytes, got " +
                    std::to_string(fileSize));
    }

    const std::uint64_t payloadBytes =
        static_cast<std::uint64_t>(header.viewCount) * kViewSize +
        static_cast<std::uint64_t>(header.nodeCount) * nodeSize;
    std::string payload(static_cast<std::size_t>(payloadBytes), '\0');
    if (payloadBytes > 0) {
        in.read(payload.data(), static_cast<std::streamsize>(payloadBytes));
        if (!in.good()) return fail("Failed to read records payload");
    }

    const std::uint32_t actualCrc =
        payload.empty() ? 0u : ComputeCRC32(payload.data(), payload.size());
    if (actualCrc != header.payloadCrc32) {
        return fail("CRC32 checksum mismatch: header says " +
                    std::to_string(header.payloadCrc32) + ", calculated " +
                    std::to_string(actualCrc));
    }

    // --- Structural validation (CRC has already passed) --------------------
    // Decode first into locals; outViews is assigned only after EVERY check
    // passes, so no failure can leak a half-built result.
    std::vector<HierarchicalViewRecord> viewRecs(header.viewCount);
    std::vector<HierarchicalNodeRecordV2> nodeRecs(header.nodeCount); // v1 files: extension stays default
    std::size_t offset = 0;
    for (HierarchicalViewRecord& vr : viewRecs) {
        std::memcpy(&vr, payload.data() + offset, kViewSize);
        offset += kViewSize;
    }
    for (HierarchicalNodeRecordV2& nr : nodeRecs) {
        std::memcpy(&nr, payload.data() + offset, nodeSize);
        offset += nodeSize;
    }

    std::uint32_t running = 0;
    for (std::uint32_t i = 0; i < header.viewCount; ++i) {
        const HierarchicalViewRecord& vr = viewRecs[i];
        if (vr.firstNodeIndex != running) {
            return fail("Structural validation failed: view " + std::to_string(i) +
                        " firstNodeIndex is " + std::to_string(vr.firstNodeIndex) +
                        ", expected " + std::to_string(running));
        }
        if (vr.nodeCount > header.nodeCount - running) {
            return fail("Structural validation failed: view " + std::to_string(i) +
                        " nodeCount overruns the payload");
        }
        running += vr.nodeCount;
    }
    if (running != header.nodeCount) {
        return fail("Structural validation failed: view node counts sum to " +
                    std::to_string(running) + ", header says " +
                    std::to_string(header.nodeCount));
    }

    for (std::uint32_t i = 0; i < header.viewCount; ++i) {
        const HierarchicalViewRecord& vr = viewRecs[i];
        // Binary-tree arity: count children PER PARENT across the whole
        // preorder (a run-based counter would miss a third child whose
        // siblings are interrupted by another parent's subtree).
        std::vector<std::uint8_t> childCount(vr.nodeCount, 0);
        for (std::uint32_t j = 0; j < vr.nodeCount; ++j) {
            const HierarchicalNodeRecordV2& n2 = nodeRecs[vr.firstNodeIndex + j];
            const HierarchicalNodeRecord& nr = n2.base;
            if (nr.axis > (v2 ? 3 : 2) || (v2 && n2.familyId > 4)) {
                return fail("Structural validation failed: node " + std::to_string(j) + " of view " +
                            std::to_string(i) + " has axis " + std::to_string(nr.axis) + " / familyId " +
                            std::to_string(n2.familyId) + " outside version " + std::to_string(header.version));
            }
            if (v2 && nr.axis >= 0 && ((nr.axis == 3) != (n2.familyId != 0))) {
                return fail("Structural validation failed: node " + std::to_string(j) + " of view " +
                            std::to_string(i) + " axis " + std::to_string(nr.axis) +
                            " disagrees with familyId " + std::to_string(n2.familyId) +
                            " (axis 3 iff a non-axis family)");
            }
            if (nr.viewIndex != i) {
                return fail("Structural validation failed: node " + std::to_string(j) +
                            " of view " + std::to_string(i) + " carries viewIndex " +
                            std::to_string(nr.viewIndex));
            }
            if (nr.nodeIndex != j) {
                return fail("Structural validation failed: nodeIndex " +
                            std::to_string(nr.nodeIndex) + " out of preorder position " +
                            std::to_string(j) + " in view " + std::to_string(i));
            }
            if (nr.depth > vr.appliedDepth) {
                return fail("Structural validation failed: node depth " +
                            std::to_string(nr.depth) + " exceeds view appliedDepth " +
                            std::to_string(vr.appliedDepth));
            }
            if ((nr.isLeaf != 0) != (nr.axis < 0)) {
                return fail("Structural validation failed: node " + std::to_string(j) +
                            " isLeaf/axis disagree (isLeaf=" +
                            std::to_string(nr.isLeaf) + ", axis=" +
                            std::to_string(nr.axis) + ")");
            }
            if (j == 0) {
                if (nr.parent != kInvalidLabelNode) {
                    return fail("Structural validation failed: root node of view " +
                                std::to_string(i) + " must have an invalid parent");
                }
            } else {
                if (nr.parent == kInvalidLabelNode) {
                    return fail("Structural validation failed: non-root node " +
                                std::to_string(j) + " of view " + std::to_string(i) +
                                " has no parent");
                }
                if (nr.parent >= j) {
                    return fail("Structural validation failed: node " + std::to_string(j) +
                                " parent " + std::to_string(nr.parent) +
                                " is not below it in preorder (parent must precede child)");
                }
                if (++childCount[nr.parent] > 2) {
                    return fail("Structural validation failed: node " +
                                std::to_string(nr.parent) + " has more than two children");
                }
            }
        }
    }

    // --- Reconstruction: children are DERIVED from parent links ------------
    // The on-disk format stores parent indices only (smaller, and the child
    // slot order is implied by preorder: the first child encountered under a
    // parent is always the left / h >= 0 one). Rebuild child[] in preorder to
    // recover exactly what the labeler held in memory.
    std::vector<HierarchicalExportView> built(header.viewCount);
    for (std::uint32_t i = 0; i < header.viewCount; ++i) {
        const HierarchicalViewRecord& vr = viewRecs[i];
        HierarchicalExportView& view = built[i];
        view.pose = vr.pose;
        HierarchicalLabel& label = view.label;
        label.valid = vr.nodeCount > 0;
        label.appliedDepth = vr.appliedDepth;
        label.footprint = vr.footprint;
        label.nodes.reserve(vr.nodeCount);
        for (std::uint32_t j = 0; j < vr.nodeCount; ++j) {
            const HierarchicalNodeRecordV2& n2 = nodeRecs[vr.firstNodeIndex + j];
            const HierarchicalNodeRecord& nr = n2.base;
            LabelNode node{};
            node.bounds.min = { nr.boxMin[0], nr.boxMin[1], nr.boxMin[2] };
            node.bounds.max = { nr.boxMax[0], nr.boxMax[1], nr.boxMax[2] };
            node.depth = nr.depth;
            node.parent = nr.parent;
            node.axis = nr.axis;
            node.t = nr.t;
            node.cost = nr.cost;
            node.sahCost = nr.sahCost;
            node.headroomPct = nr.headroomPct;
            node.nearTie = nr.nearTie != 0;
            node.triCount = nr.triCount;
            node.rayCount = nr.rayCount;
            node.isLeaf = nr.isLeaf != 0;
            if (nr.axis >= 0) {
                node.costVector.assign(nr.costVector,
                                       nr.costVector + kExpectedCandidateCount);
            }
            if (v2) {
                node.familyId = n2.familyId;
                for (int k = 0; k < 4; ++k) node.params[k] = n2.params[k];
                for (int k = 0; k < 5; ++k) node.perFamilyBestCost[k] = n2.perFamilyBestCost[k];
            } else if (nr.axis >= 0) {
                // v1 holds axis labels only: the same fields the labeler sets.
                node.params = { static_cast<float>(nr.axis), nr.t, 0.0f, 0.0f };
                node.perFamilyBestCost[0] = nr.cost;
            }
            label.nodes.push_back(std::move(node));
        }
        // Wire children: iterate in preorder, first free slot wins.
        for (std::uint32_t j = 1; j < vr.nodeCount; ++j) {
            LabelNode& child = label.nodes[j];
            LabelNode& parent = label.nodes[child.parent];
            if (parent.child[0] == kInvalidLabelNode) {
                parent.child[0] = j;
            } else {
                parent.child[1] = j;
            }
        }
    }

    outHeader = header;
    outViews = std::move(built);
    if (outError) outError->clear();
    return true;
}

} // namespace nosp::spatial
