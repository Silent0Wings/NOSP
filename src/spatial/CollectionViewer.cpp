#include "nosp/spatial/CollectionViewer.hpp"

#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <cmath>
#include <cstring>
#include <limits>
#include <numeric>

namespace nosp::spatial {

DatasetVerifyStatus CollectionViewerModel::Load(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                                                std::string& err) {
    tris_ = tris;
    if (const DatasetVerifyStatus st = LoadDatasetForReplay(dataset, tris, data_, err); st != DatasetVerifyStatus::Ok) {
        return st;
    }
    descriptors_.clear();
    famViews_.clear();
    families_.clear();
    const std::filesystem::path fam(dataset.string() + ".nospfam");
    if (std::filesystem::exists(fam)) {
        if (!FamilyDatasetFile::Read(fam, descriptors_, famViews_, err)) return DatasetVerifyStatus::IoError;
        if (famViews_.size() != data_.records.size()) {
            err = "sidecar has " + std::to_string(famViews_.size()) + " views, dataset " +
                  std::to_string(data_.records.size());
            return DatasetVerifyStatus::IoError;
        }
        for (const FamilyDescriptorRecord& d : descriptors_) {
            auto f = MakeSplitFamilyAsCollected(d.familyId, data_.provenance.splitFamilies);
            if (!f || f->CandidateCount() != d.candidateCount) {
                err = "family " + std::to_string(d.familyId) + " cannot be rebuilt with " +
                      std::to_string(d.candidateCount) + " candidates";
                return DatasetVerifyStatus::IoError;
            }
            families_.push_back(std::move(f));
        }
    }
    pca_ = ComputePcaFrame(tris);
    // bestT is the evaluator grid's offset (GenerateCandidateGrid: t = i / steps),
    // so the labeler's cell is looked up on that grid. The PLANE drawn for the axis
    // best is AxisFamily's candidate (t = i * (1 / steps)), the one the cost was
    // scored at; the two t values can differ by one ulp (axis-grid-t-label-ulp).
    axisT_.clear();
    for (const CandidateSplit& k : OptimalSliceEvaluator::GenerateCandidateGrid(data_.provenance.gridSteps)) {
        axisT_.push_back(k.offset);
    }
    parity_.assign(data_.records.size(), ViewerParity::Unchecked);
    parityDiff_.assign(data_.records.size(), std::string());
    scratch_.arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    return DatasetVerifyStatus::Ok;
}

int CollectionViewerModel::LabelerAxisIndex(std::size_t i) const {
    const DatasetRecord& r = data_.records[i];
    const std::uint32_t per = static_cast<std::uint32_t>(kCandidateCount / 3);
    if (axisT_.size() != kCandidateCount || r.bestAxis > 2) return -1;
    for (std::uint32_t j = 0; j < per; ++j) {
        const std::uint32_t k = r.bestAxis * per + j;
        if (std::memcmp(&axisT_[k], &r.bestT, sizeof(float)) == 0) return int(k);
    }
    return -1;
}

std::vector<ViewerFamilyBest> CollectionViewerModel::FamilyBests(std::size_t i) const {
    std::vector<ViewerFamilyBest> out;
    const FamilyContext ctx{ data_.poses[i].camera, data_.provenance.sceneBounds, tris_, &pca_,
                             data_.provenance.minTriangleRatio };
    std::vector<FamilyCandidate> cand;
    std::vector<std::uint32_t> idx(tris_.size());
    auto fill = [&](const ISplitFamily& fam, ViewerFamilyBest& b) {
        cand.resize(fam.CandidateCount());
        fam.Generate(ctx, cand);
        b.plane = cand[b.index].plane;
        std::iota(idx.begin(), idx.end(), 0u);
        MeshSplitter::ClassifyTriangles(b.plane, tris_, idx, b.leftCount);
        b.rightCount = static_cast<std::uint32_t>(tris_.size()) - b.leftCount;
    };

    const AxisFamily axis(data_.provenance.gridSteps);
    ViewerFamilyBest a;
    a.familyId = kFamilyIdAxis;
    a.name = "axis";
    const int am = LabelerAxisIndex(i);
    if (am >= 0 && axis.CandidateCount() == kCandidateCount) {
        a.index = std::uint32_t(am);
        a.cost = data_.records[i].bestCost;
        a.valid = true;
        fill(axis, a);
    }
    out.push_back(a);
    for (std::size_t f = 0; f < descriptors_.size(); ++f) {
        ViewerFamilyBest b;
        b.familyId = descriptors_[f].familyId;
        b.name = families_[f]->Name();
        const FamilyViewSummary& s = famViews_[i].entries[f].summary;
        if (s.valid && s.bestIndex < descriptors_[f].candidateCount) {
            b.index = s.bestIndex;
            b.cost = s.bestCost;
            b.valid = true;
            fill(*families_[f], b);
        }
        out.push_back(b);
    }
    return out;
}

std::vector<float> CollectionViewerModel::SlideCurve(std::size_t i, std::vector<float>* distances) const {
    for (std::size_t f = 0; f < descriptors_.size(); ++f) {
        const auto* vd = dynamic_cast<const ViewDepthFamily*>(families_[f].get());
        if (vd == nullptr || vd->Range() != ViewDepthRange::CameraToFar) continue;
        if (distances != nullptr) {
            std::vector<FamilyCandidate> cand(vd->CandidateCount());
            vd->Generate(FamilyContext{ data_.poses[i].camera, data_.provenance.sceneBounds, tris_, nullptr,
                                        data_.provenance.minTriangleRatio },
                         cand);
            distances->clear();
            for (const auto& c : cand) distances->push_back(c.params[0]);
        }
        return famViews_[i].entries[f].costs;
    }
    if (distances != nullptr) distances->clear();
    return {};
}

bool CollectionViewerModel::CheckParity(std::size_t i, std::string& err) {
    if (parity_[i] != ViewerParity::Unchecked) return true;
    std::string diff;
    if (!VerifyDatasetRecord(data_, tris_, std::uint32_t(i), scratch_, diff, err)) return false;
    parity_[i] = diff.empty() ? ViewerParity::Match : ViewerParity::Mismatch;
    parityDiff_[i] = diff;
    return true;
}

} // namespace nosp::spatial
