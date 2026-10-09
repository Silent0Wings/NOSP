#include "nosp/spatial/DepthPlaneDatasetFile.hpp"

#include <cstring>
#include <fstream>
#include <string>
#include <vector>

namespace nosp::spatial {
namespace {

/// Ancestor slot of slot `s`, or kDepthPlaneMaxNodes when `s` is the root.
[[nodiscard]] constexpr std::uint32_t ParentSlot(std::uint32_t s) noexcept {
    return s == 0u ? kDepthPlaneMaxNodes : (s - 1u) / 2u;
}

/// Build one record from a view, or return false with a reason.
///
/// Everything the reader will later re-check is validated HERE, before the file
/// is opened, so a rejected write leaves no half-written artifact behind.
[[nodiscard]] bool MakeRecord(const DepthPlaneExportView& view,
                              DepthPlaneRecord& out, std::string& reason) {
    const DepthPlaneLabel& label = view.label;
    out = DepthPlaneRecord{};
    out.pose = view.pose;

    if (!label.valid) {
        // An empty/invalid label is legal: it contributes a zero node table and
        // keeps the default cost vector, which is what "unlabelled" means. It is
        // NOT turned into a fabricated zero-cost split.
        out.nodeCount = 0;
        return true;
    }

    out.sahCost = label.sahCost;
    out.footprint = label.footprint;

    std::uint8_t presentCount = 0;
    for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
        const DepthPlaneNode& src = label.nodes[s];
        DepthPlaneNodeRecord& dst = out.nodes[s];

        dst.axis = static_cast<std::int8_t>(src.axis);
        dst.present = src.Present() ? 1u : 0u;
        dst.t = src.t;
        dst.cost = src.cost;
        dst.headroomPct = src.headroomPct;
        // Rejected candidates keep +infinity because the source array already
        // holds them; the copy is bit-for-bit with no arithmetic, which is what
        // lets +infinity round-trip through the file exactly.
        std::memcpy(dst.costVector, src.costVector.data(),
                    sizeof(float) * kCandidateCount);

        if (src.axis < -1 || src.axis > 2) {
            reason = "node " + std::to_string(s) + " has axis " + std::to_string(src.axis) +
                     " outside {-1, 0, 1, 2}; the labeler must never emit an out-of-range axis";
            return false;
        }
        if (dst.present != 0u) {
            ++presentCount;
            // Ancestor closure: a plane is only replayable if every ancestor was
            // forced too, because BuildWithSplitTree resolves a node-local
            // offset against that node's own tight box, and that box only
            // reproduces the labeler's when the ancestors were forced the same
            // way. Without this check a sparse label would silently force a
            // plane at a node reached down a DIFFERENT path.
            const std::uint32_t parent = ParentSlot(s);
            if (parent < kDepthPlaneMaxNodes && out.nodes[parent].present == 0u) {
                reason = "node " + std::to_string(s) + " is present but its parent slot " +
                         std::to_string(parent) + " is not; the node table must be ancestor-closed";
                return false;
            }
        }
    }

    if (presentCount != label.nodeCount) {
        reason = "nodeCount " + std::to_string(label.nodeCount) + " disagrees with the " +
                 std::to_string(presentCount) + " present slots actually written";
        return false;
    }
    out.nodeCount = presentCount;

    for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
        out.costByBudget[d] = label.costByBudget[d];
        out.planesByBudget[d] = static_cast<std::uint8_t>(PlaneCountForBudget(d));
        const std::uint8_t declared = label.planesByBudget[d];
        if (declared != out.planesByBudget[d]) {
            reason = "budget " + std::to_string(d) + " declares " + std::to_string(declared) +
                     " planes but the contract fixes " + std::to_string(out.planesByBudget[d]);
            return false;
        }
    }
    for (std::uint32_t i = 0; i < kDepthPlaneLambdaCount; ++i) {
        out.bestBudgetByLambda[i] = label.bestBudgetByLambda[i];
    }

    // C_SAH IS budget 0, by definition of the label. A writer that let the two
    // drift would silently corrupt every ratio in the audit and the eval, so the
    // mismatch is refused here rather than discovered downstream.
    if (std::memcmp(&out.costByBudget[0], &out.sahCost, sizeof(float)) != 0) {
        reason = "costByBudget[0] is not bit-identical to sahCost; budget 0 IS the SAH baseline";
        return false;
    }
    return true;
}

} // namespace

bool DepthPlaneDatasetFile::Write(const std::filesystem::path& path,
                                  std::span<const DepthPlaneExportView> views,
                                  float ct, float ci,
                                  std::string* outError) {
    auto setError = [&](const std::string& e) {
        if (outError) *outError = e;
    };

    // Validate and materialize EVERY record before touching the filesystem: a
    // rejected write must leave no file at all rather than a truncated one that a
    // later reader would report as a size corruption.
    std::vector<DepthPlaneRecord> records(views.size());
    for (std::size_t i = 0; i < views.size(); ++i) {
        std::string reason;
        if (!MakeRecord(views[i], records[i], reason)) {
            setError("view " + std::to_string(i) + ": " + reason);
            return false;
        }
    }

    DepthPlaneHeader header{};
    header.recordCount = static_cast<std::uint32_t>(records.size());
    header.recordSize = static_cast<std::uint32_t>(sizeof(DepthPlaneRecord));
    header.ct = ct;
    header.ci = ci;

    const std::size_t payloadBytes = PayloadBytes(records.size());
    header.payloadCrc32 = records.empty() ? 0u : ComputeCRC32(records.data(), payloadBytes);

    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    if (!out.is_open()) {
        setError("cannot open '" + path.string() + "' for writing");
        return false;
    }
    out.write(reinterpret_cast<const char*>(&header), sizeof(DepthPlaneHeader));
    if (!records.empty()) {
        out.write(reinterpret_cast<const char*>(records.data()),
                  static_cast<std::streamsize>(payloadBytes));
    }
    if (!out.good()) {
        setError("write failed for '" + path.string() + "'");
        return false;
    }
    return true;
}

bool DepthPlaneDatasetFile::Read(const std::filesystem::path& path,
                                 DepthPlaneHeader& outHeader,
                                 std::vector<DepthPlaneRecord>& outRecords,
                                 std::string* outError) {
    auto setError = [&](const std::string& e) {
        if (outError) *outError = e;
    };
    outRecords.clear();

    if (!std::filesystem::exists(path)) {
        setError("File does not exist: " + path.string());
        return false;
    }
    const auto fileSize = std::filesystem::file_size(path);
    if (fileSize < sizeof(DepthPlaneHeader)) {
        setError("File smaller than the 64-byte header (" + std::to_string(fileSize) + " bytes)");
        return false;
    }

    std::ifstream in(path, std::ios::binary);
    if (!in.is_open()) {
        setError("Failed to open file: " + path.string());
        return false;
    }

    DepthPlaneHeader header{};
    in.read(reinterpret_cast<char*>(&header), sizeof(DepthPlaneHeader));
    if (!in.good()) {
        setError("Failed to read header");
        return false;
    }

    const char expectedMagic[8] = { 'N', 'O', 'S', 'P', 'D', 'P', '\0', '\0' };
    if (std::memcmp(header.magic, expectedMagic, 8) != 0) {
        setError("Invalid magic identifier: not a NOSPDP depth-plane dataset");
        return false;
    }
    if (header.version != kDepthPlaneSchemaVersion) {
        setError("Unsupported .nospdp version " + std::to_string(header.version) + " (found) vs " +
                 std::to_string(kDepthPlaneSchemaVersion) +
                 " (expected by this build); the record layout changed, so regenerate the dataset "
                 "with the current collector instead of reinterpreting this file");
        return false;
    }
    if (header.recordSize != sizeof(DepthPlaneRecord)) {
        setError("Record size mismatch: header says " + std::to_string(header.recordSize) +
                 ", compiled record is " + std::to_string(sizeof(DepthPlaneRecord)));
        return false;
    }
    if (header.candidateCount != kCandidateCount) {
        setError("candidateCount " + std::to_string(header.candidateCount) +
                 " does not match the frozen axis sweep (" + std::to_string(kCandidateCount) +
                 "); the per-node cost vectors would be misaligned");
        return false;
    }
    if (header.maxNodes != kDepthPlaneMaxNodes) {
        setError("maxNodes " + std::to_string(header.maxNodes) + " does not match the contract (" +
                 std::to_string(kDepthPlaneMaxNodes) + ")");
        return false;
    }
    if (header.budgetMode != kDepthPlaneBudgetModeSymmetric) {
        setError("budgetMode " + std::to_string(header.budgetMode) +
                 " is not the symmetric mode (0) this build implements; per-side budgets are "
                 "reserved, not readable");
        return false;
    }

    const std::size_t expectedPayload = PayloadBytes(header.recordCount);
    if (fileSize != sizeof(DepthPlaneHeader) + expectedPayload) {
        setError("File size corruption: expected " +
                 std::to_string(sizeof(DepthPlaneHeader) + expectedPayload) + " bytes, got " +
                 std::to_string(fileSize));
        return false;
    }

    std::vector<DepthPlaneRecord> records(header.recordCount);
    if (header.recordCount > 0) {
        in.read(reinterpret_cast<char*>(records.data()),
                static_cast<std::streamsize>(expectedPayload));
        if (!in.good()) {
            setError("Failed to read records payload");
            return false;
        }
        const std::uint32_t actualCrc = ComputeCRC32(records.data(), expectedPayload);
        if (actualCrc != header.payloadCrc32) {
            setError("CRC32 checksum mismatch: header says " +
                     std::to_string(header.payloadCrc32) + ", calculated " +
                     std::to_string(actualCrc));
            return false;
        }
    }

    // Structural invariants, re-checked on read so a file written by a different
    // (or older) tool cannot smuggle an inconsistent node table into training.
    for (std::size_t i = 0; i < records.size(); ++i) {
        const DepthPlaneRecord& r = records[i];
        std::uint8_t presentCount = 0;
        for (std::uint32_t s = 0; s < kDepthPlaneMaxNodes; ++s) {
            const DepthPlaneNodeRecord& n = r.nodes[s];
            if (n.axis < -1 || n.axis > 2) {
                setError("record " + std::to_string(i) + " node " + std::to_string(s) +
                         " has axis " + std::to_string(n.axis) + " outside {-1, 0, 1, 2}");
                return false;
            }
            const bool isPresent = n.present != 0u;
            if (isPresent != (n.axis >= 0)) {
                setError("record " + std::to_string(i) + " node " + std::to_string(s) +
                         " is inconsistent: present=" + std::to_string(n.present) + " with axis=" +
                         std::to_string(n.axis));
                return false;
            }
            if (isPresent) {
                ++presentCount;
                const std::uint32_t parent = ParentSlot(s);
                if (parent < kDepthPlaneMaxNodes && r.nodes[parent].present == 0u) {
                    setError("record " + std::to_string(i) + " node " + std::to_string(s) +
                             " is present but its parent slot " + std::to_string(parent) +
                             " is not; the node table must be ancestor-closed");
                    return false;
                }
            }
        }
        if (presentCount != r.nodeCount) {
            setError("record " + std::to_string(i) + " declares nodeCount " +
                     std::to_string(r.nodeCount) + " but has " + std::to_string(presentCount) +
                     " present slots");
            return false;
        }
        for (std::uint32_t d = 0; d < kDepthPlaneBudgetCount; ++d) {
            const auto want = static_cast<std::uint8_t>(PlaneCountForBudget(d));
            if (r.planesByBudget[d] != want) {
                setError("record " + std::to_string(i) + " budget " + std::to_string(d) +
                         " declares " + std::to_string(r.planesByBudget[d]) +
                         " planes, contract fixes " + std::to_string(want));
                return false;
            }
        }
        for (std::uint32_t i2 = 0; i2 < kDepthPlaneLambdaCount; ++i2) {
            if (r.bestBudgetByLambda[i2] >= kDepthPlaneBudgetCount) {
                setError("record " + std::to_string(i) + " bestBudgetByLambda[" +
                         std::to_string(i2) + "] is " +
                         std::to_string(r.bestBudgetByLambda[i2]) + ", outside [0, 3]");
                return false;
            }
        }
    }

    outHeader = header;
    outRecords = std::move(records);
    return true;
}

} // namespace nosp::spatial
