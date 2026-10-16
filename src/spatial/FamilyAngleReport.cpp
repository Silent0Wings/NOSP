#include "nosp/spatial/FamilyAngleReport.hpp"

#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/FamilyDatasetSchema.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <cmath>
#include <cstdio>
#include <memory>
#include <sstream>
#include <vector>

namespace nosp::spatial {

bool ComputeFreeOrientedAngleStats(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                                   FamilyAngleStats& out, std::string& err) {
    out = FamilyAngleStats{};
    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    if (!DatasetFile::Read(dataset, hdr, recs, &err)) {
        if (err.empty()) err = "cannot read dataset " + dataset.string();
        return false;
    }
    DatasetProvenance prov;
    if (!ReadProvenance(ProvenancePathFor(dataset), prov, &err)) return false;
    if (prov.triangleCount != tris.size()) {
        err = "mesh has " + std::to_string(tris.size()) + " triangles, the dataset was collected on " +
              std::to_string(prov.triangleCount);
        return false;
    }
    std::vector<camera::OrbitPose> poses;
    if (!RegenerateCollectorPoses(prov, poses, err)) return false;
    if (poses.size() != recs.size()) {
        err = "regenerated " + std::to_string(poses.size()) + " poses for " + std::to_string(recs.size()) + " records";
        return false;
    }
    std::vector<FamilyDescriptorRecord> desc;
    std::vector<ViewFamilyRecord> views;
    const std::filesystem::path famPath(dataset.string() + ".nospfam");
    if (!FamilyDatasetFile::Read(famPath, desc, views, err)) {
        err = "split-family sidecar missing or unreadable: " + famPath.string() + " (" + err + ")";
        return false;
    }
    if (views.size() != recs.size()) {
        err = "sidecar has " + std::to_string(views.size()) + " views, dataset " + std::to_string(recs.size());
        return false;
    }
    std::size_t f = desc.size();
    for (std::size_t i = 0; i < desc.size(); ++i) {
        if (desc[i].familyId == kFamilyIdFreeOriented) f = i;
    }
    if (f == desc.size()) {
        err = famPath.string() + " has no free_oriented family (collect with nosp_datagen --families free_oriented)";
        return false;
    }
    const FreeOrientedFamily family; // the collector's default (level 1, 25 offsets)
    if (family.CandidateCount() != desc[f].candidateCount) {
        err = "free_oriented has " + std::to_string(desc[f].candidateCount) + " candidates in the sidecar, the "
              "default family " + std::to_string(family.CandidateCount());
        return false;
    }
    const std::span<const Vector3> normals = family.Normals();
    const std::uint32_t offsets = family.CandidateCount() / std::uint32_t(normals.size());
    const PcaFrame pca = ComputePcaFrame(tris);
    out.views = std::uint32_t(recs.size());
    out.normals = std::uint32_t(normals.size());
    out.pcaValid = pca.valid;

    std::array<double, 4> sum{};
    for (std::size_t v = 0; v < views.size(); ++v) {
        const FamilyViewSummary& s = views[v].entries[f].summary;
        if (!s.valid) continue;
        const std::uint32_t n = s.bestIndex / offsets;
        if (n >= normals.size() || s.bestParams[0] != float(n)) {
            err = "view " + std::to_string(v) + ": free_oriented bestIndex " + std::to_string(s.bestIndex) +
                  " disagrees with its normal index " + std::to_string(s.bestParams[0]);
            return false;
        }
        const std::array<float, 4> a =
            NormalAngleDiagnostics(normals[n], ComputeCameraBasis(poses[v].camera), &pca);
        ++out.validViews;
        for (std::size_t k = 0; k < 4; ++k) {
            const std::uint32_t bin = std::min<std::uint32_t>(kAngleBins - 1, std::uint32_t(a[k] / 10.0f));
            ++out.histogram[k][bin];
            sum[k] += double(a[k]);
            if (a[k] <= 5.0f) ++out.withinFiveDeg[k];
        }
    }
    for (std::size_t k = 0; k < 4; ++k) {
        out.meanDeg[k] = out.validViews > 0 ? sum[k] / double(out.validViews) : 0.0;
    }
    return true;
}

std::string FormatFamilyAngleMarkdown(const FamilyAngleStats& st) {
    static const char* kNames[4] = { "nearest world axis", "camera forward", "nearest camera right / up",
                                     "nearest PCA axis" };
    std::ostringstream os;
    char buf[160];
    os << "## Free-oriented best-normal angles\n\n";
    os << "Angle (degrees, |cos|, so a normal and its negation are the same plane) from each view's best "
          "free-oriented normal (" << st.normals << " normals) to the reference directions; "
       << st.validViews << " of " << st.views << " views have a finite best."
       << (st.pcaValid ? "" : " The PCA frame is invalid, so the PCA column is 90 by definition.") << "\n\n";
    os << "| bin (deg) |";
    for (const char* n : kNames) os << " " << n << " |";
    os << "\n|---|---:|---:|---:|---:|\n";
    for (std::uint32_t b = 0; b < kAngleBins; ++b) {
        std::snprintf(buf, sizeof(buf), "| %u-%u |", b * 10, b * 10 + 10);
        os << buf;
        for (std::size_t k = 0; k < 4; ++k) os << " " << st.histogram[k][b] << " |";
        os << "\n";
    }
    os << "| mean |";
    for (std::size_t k = 0; k < 4; ++k) {
        std::snprintf(buf, sizeof(buf), " %.2f |", st.meanDeg[k]);
        os << buf;
    }
    os << "\n| <= 5 deg |";
    for (std::size_t k = 0; k < 4; ++k) {
        const double pct = st.validViews > 0 ? 100.0 * double(st.withinFiveDeg[k]) / double(st.validViews) : 0.0;
        std::snprintf(buf, sizeof(buf), " %u (%.1f %%) |", st.withinFiveDeg[k], pct);
        os << buf;
    }
    os << "\n";
    return os.str();
}

} // namespace nosp::spatial
