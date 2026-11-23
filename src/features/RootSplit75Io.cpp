// Winner 75's inputs, kNN pick and root-split trees (see RootSplit75Io.hpp). The build is the winner's
// nosp_x75_root_bvh.cpp (BuildJoined, JoinSubtrees, AxisCandidates), ported: the same planes, the same split, the same
// join, the same bucket, bins and weights. The inputs are read with plain file code (CSV and the uncompressed .npz
// that numpy writes); no zip library is needed.
#include "nosp/features/RootSplit75Io.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <numeric>
#include <sstream>

namespace nosp::features::root75 {

namespace {

using namespace nosp::spatial;

constexpr double kEps = 1e-9; ///< idea 76's EPS: added to every distance before it is inverted

// ---- files ------------------------------------------------------------------------------------

bool ReadBytes(const std::string& relativePath, std::vector<unsigned char>& out, std::string& error) {
    const std::string path = render::ResolveAssetPath(relativePath);
    if (path.empty()) {
        error = "missing input: " + relativePath;
        return false;
    }
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        error = "cannot open " + path;
        return false;
    }
    const std::streamsize size = in.tellg();
    in.seekg(0, std::ios::beg);
    out.resize(static_cast<std::size_t>(size));
    if (size > 0 && !in.read(reinterpret_cast<char*>(out.data()), size)) {
        error = "cannot read " + path;
        return false;
    }
    return true;
}

std::uint32_t U32(const unsigned char* p) {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) | (static_cast<std::uint32_t>(p[3]) << 24);
}

std::uint16_t U16(const unsigned char* p) {
    return static_cast<std::uint16_t>(p[0] | (p[1] << 8));
}

/// One member of an uncompressed .npz (a zip of .npy files), as its dtype string, element count and payload bytes.
bool ReadNpzMember(const std::string& relativePath, const std::string& member, std::string& descr,
                   std::size_t& count, std::vector<unsigned char>& payload, std::string& error) {
    std::vector<unsigned char> raw;
    if (!ReadBytes(relativePath, raw, error)) return false;
    const std::string want = member + ".npy";
    std::size_t p = 0;
    while (p + 30 <= raw.size() && U32(&raw[p]) == 0x04034b50u) { // zip local file header
        const std::uint16_t flags = U16(&raw[p + 6]);
        const std::uint16_t method = U16(&raw[p + 8]);
        const std::uint32_t csize = U32(&raw[p + 18]);
        const std::uint16_t nlen = U16(&raw[p + 26]);
        const std::uint16_t elen = U16(&raw[p + 28]);
        const std::size_t start = p + 30 + nlen + elen;
        if (start + csize > raw.size()) break;
        const std::string name(reinterpret_cast<const char*>(&raw[p + 30]), nlen);
        if ((flags & 8u) != 0u || method != 0u) {
            error = relativePath + ": compressed or streamed .npz members are not read here";
            return false;
        }
        if (name == want) {
            const unsigned char* npy = &raw[start];
            const std::size_t n = csize;
            if (n < 10 || std::memcmp(npy, "\x93NUMPY", 6) != 0) {
                error = relativePath + ": " + member + " is not a .npy array";
                return false;
            }
            const std::size_t hlen = npy[6] == 1 ? U16(npy + 8) : U32(npy + 8);
            const std::size_t hstart = npy[6] == 1 ? 10 : 12;
            if (hstart + hlen > n) {
                error = relativePath + ": bad .npy header in " + member;
                return false;
            }
            const std::string header(reinterpret_cast<const char*>(npy + hstart), hlen);
            const auto valueAfter = [&](const char* key) -> std::string {
                const std::size_t at = header.find(key);
                if (at == std::string::npos) return {};
                return header.substr(at + std::strlen(key));
            };
            const std::string d = valueAfter("'descr': '");
            descr = d.substr(0, d.find('\''));
            if (valueAfter("'fortran_order': ").rfind("False", 0) != 0) {
                error = relativePath + ": " + member + " is Fortran-ordered";
                return false;
            }
            count = 1;
            const std::string shape = valueAfter("'shape': (");
            std::stringstream ss(shape.substr(0, shape.find(')')));
            std::string tok;
            bool any = false;
            while (std::getline(ss, tok, ',')) {
                if (tok.find_first_of("0123456789") == std::string::npos) continue;
                count *= static_cast<std::size_t>(std::stoull(tok));
                any = true;
            }
            if (!any) count = 1;
            payload.assign(npy + hstart + hlen, npy + n);
            return true;
        }
        p = start + csize;
    }
    error = relativePath + ": no member " + want;
    return false;
}

bool ToDoubles(const std::string& relativePath, const std::string& member, std::size_t expected,
               std::vector<double>& out, std::string& error) {
    std::string descr;
    std::size_t count = 0;
    std::vector<unsigned char> payload;
    if (!ReadNpzMember(relativePath, member, descr, count, payload, error)) return false;
    if (descr != "<f8" || count != expected || payload.size() != count * 8) {
        error = relativePath + ": " + member + " must be " + std::to_string(expected) + " float64 values";
        return false;
    }
    out.resize(count);
    std::memcpy(out.data(), payload.data(), payload.size());
    return true;
}

bool ToInt64s(const std::string& relativePath, const std::string& member, std::vector<std::int64_t>& out,
              std::string& error) {
    std::string descr;
    std::size_t count = 0;
    std::vector<unsigned char> payload;
    if (!ReadNpzMember(relativePath, member, descr, count, payload, error)) return false;
    if (descr != "<i8" || payload.size() != count * 8) {
        error = relativePath + ": " + member + " must be int64";
        return false;
    }
    out.resize(count);
    std::memcpy(out.data(), payload.data(), payload.size());
    return true;
}

/// The rows of a CSV file (comment lines starting with '#' skipped), split at commas.
bool ReadCsvRows(const std::string& relativePath, std::vector<std::vector<std::string>>& rows, std::string& error) {
    std::vector<unsigned char> raw;
    if (!ReadBytes(relativePath, raw, error)) return false;
    std::istringstream in(std::string(raw.begin(), raw.end()));
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> cells;
        std::stringstream ls(line);
        std::string cell;
        while (std::getline(ls, cell, ',')) cells.push_back(cell);
        rows.push_back(std::move(cells));
    }
    return !rows.empty();
}

// ---- keys -------------------------------------------------------------------------------------

/// Unit vector as idea 73 and idea 76 normalise (numpy: divide by the Euclidean norm).
void Unit3(double v[3]) {
    const double n = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    v[0] /= n;
    v[1] /= n;
    v[2] /= n;
}

// ---- joined trees (the winner's BuildJoined and JoinSubtrees) ---------------------------------

enum class PlaneResult { Ok, Rejected, Failed };

bool BuildBvhIndexOver(std::span<const Triangle> tris, std::span<const BoundingBox> boxes,
                       std::span<const std::uint32_t> ids, CountedTree& out, std::string& why) {
    std::vector<BoundingBox> sub;
    sub.reserve(ids.size());
    for (const std::uint32_t id : ids) sub.push_back(boxes[id]);
    ExportInputs in{};
    in.triangles = tris; // BuildCountedBvhIndex reads only the boxes
    in.objectBoxes = sub;
    in.bucketSize = kBucket;
    in.maxDepth = kMaxDepth;
    in.binCount = kBins;
    in.traversalCost = kCt;
    in.intersectionCost = kCi;
    const ExportResult r = BuildCountedBvhIndex(in, out);
    if (!r.ok()) {
        why = "BuildCountedBvhIndex: " + r.reason;
        return false;
    }
    return true;
}

BoundingBox UnionBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    BoundingBox o = a;
    o.min.x = std::min(a.min.x, b.min.x);
    o.min.y = std::min(a.min.y, b.min.y);
    o.min.z = std::min(a.min.z, b.min.z);
    o.max.x = std::max(a.max.x, b.max.x);
    o.max.y = std::max(a.max.y, b.max.y);
    o.max.z = std::max(a.max.z, b.max.z);
    return o;
}

/// Join \p low (first child) and \p high (second child) under a new root on \p axis (constant-offset merge).
bool JoinSubtrees(const CountedTree& low, std::span<const std::uint32_t> lowIds, const CountedTree& high,
                  std::span<const std::uint32_t> highIds, int axis, CountedTree& out, std::string& why) {
    if (low.nodes.empty() || high.nodes.empty()) {
        why = "a subtree is empty";
        return false;
    }
    const std::size_t na = low.nodes.size();
    const std::size_t nb = high.nodes.size();
    const std::uint32_t offA = 2;                                  // A node j >= 1 -> j + 2
    const std::uint32_t offB = static_cast<std::uint32_t>(na) + 1; // B node j >= 1 -> |A| + 1 + j
    const std::uint32_t primShiftB = static_cast<std::uint32_t>(low.primIndices.size());

    out.nodes.assign(1 + na + nb, CountedNode{});
    out.primIndices.clear();
    out.primIndices.reserve(low.primIndices.size() + high.primIndices.size());
    for (const std::uint32_t p : low.primIndices) {
        if (p >= lowIds.size()) { why = "low subtree primitive id out of range"; return false; }
        out.primIndices.push_back(lowIds[p]);
    }
    for (const std::uint32_t p : high.primIndices) {
        if (p >= highIds.size()) { why = "high subtree primitive id out of range"; return false; }
        out.primIndices.push_back(highIds[p]);
    }

    const auto place = [&](const CountedTree& sub, std::uint32_t slotOfRoot, std::uint32_t offset,
                           std::uint32_t primShift) {
        for (std::size_t j = 0; j < sub.nodes.size(); ++j) {
            CountedNode n = sub.nodes[j];
            if (n.childCount > 0) n.firstChild += offset;
            else n.firstPrim += primShift;
            const std::size_t slot = (j == 0) ? slotOfRoot : j + offset;
            out.nodes[slot] = n;
        }
    };
    place(low, 1u, offA, 0u);
    place(high, 2u, offB, primShiftB);

    CountedNode& root = out.nodes[0];
    root.box = UnionBox(out.nodes[1].box, out.nodes[2].box);
    root.firstChild = 1;
    root.childCount = 2;
    root.axis = static_cast<std::uint8_t>(axis);
    out.maxChildren = 2;
    out.maxDepth = 1u + std::max(low.maxDepth, high.maxDepth);
    return true;
}

/// Classify with the plane, build both sides with bvh-index, join and validate. Rejected planes leave \p out alone.
PlaneResult BuildJoined(std::span<const Triangle> tris, std::span<const BoundingBox> boxes,
                        const FamilyCandidate& cand, CountedTree& out, std::string& why) {
    const int axis = static_cast<int>(cand.params[0]);
    std::vector<std::uint32_t> idx(tris.size());
    std::iota(idx.begin(), idx.end(), 0u);
    std::uint32_t leftCount = 0; // the h >= 0 (high-coordinate) side
    MeshSplitter::ClassifyTriangles(cand.plane, tris, idx, leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(tris.size()) - leftCount;
    if (MeshSplitter::ValidateSplit(leftCount, rightCount) != SplitReject::None) return PlaneResult::Rejected;

    std::vector<std::uint32_t> highIds(idx.begin(), idx.begin() + leftCount);
    std::vector<std::uint32_t> lowIds(idx.begin() + leftCount, idx.end());
    std::sort(highIds.begin(), highIds.end());
    std::sort(lowIds.begin(), lowIds.end());

    CountedTree low, high;
    if (!BuildBvhIndexOver(tris, boxes, lowIds, low, why) || !BuildBvhIndexOver(tris, boxes, highIds, high, why)) {
        return PlaneResult::Failed;
    }
    // The low-coordinate child is first, as the winner joins it.
    if (!JoinSubtrees(low, lowIds, high, highIds, axis, out, why)) return PlaneResult::Failed;
    std::string vwhy;
    if (!ValidateCountedTree(out, tris.size(), &vwhy)) {
        why = "ValidateCountedTree: " + vwhy;
        return PlaneResult::Failed;
    }
    return PlaneResult::Ok;
}

std::vector<FamilyCandidate> AxisCandidates(std::span<const Triangle> tris) {
    const AxisFamily family(50);
    std::vector<FamilyCandidate> cands(family.CandidateCount());
    Camera3D camera{}; // the axis family reads no camera
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const FamilyContext ctx{ camera, bounds, tris, nullptr, MeshSplitter::kDefaultMinTriangleRatio };
    family.Generate(ctx, cands);
    return cands;
}

std::size_t TreeBytes(const CountedTree& t) {
    return t.nodes.size() * sizeof(CountedNode) + t.primIndices.size() * sizeof(std::uint32_t);
}

void EnsureReserved(CountedScratch& scratch, const CountedTree& tree) {
    if (!scratch.IsReservedFor(tree)) scratch.Reserve(tree);
}

} // namespace

// ---- inputs -----------------------------------------------------------------------------------

bool LoadInputs(Inputs& out, std::string& error) {
    // The recorded run's files, or the active session's (same layout under the session folder, mesh name in place of bunny).
    const std::string meshDir = dataroot::ActiveFor("75") ? dataroot::ActiveSession().meshName : std::string("bunny");
    const std::string kPoses = dataroot::ResolveIdeaPath(
        "75", "02_measure/" + meshDir + "/poses.csv", "playground/_output/72_baseline_panel/full/02_measure/bunny/poses.csv");
    const std::string kPanel = dataroot::ResolveIdeaPath(
        "75", "02_measure/" + meshDir + "/costs.npz", "playground/_output/72_baseline_panel/full/02_measure/bunny/costs.npz");
    const std::string kCosts = dataroot::ResolveIdeaPath("75", "02_measure/" + meshDir + "/x75_costs.bin");
    const std::string kPlain = dataroot::ResolveIdeaPath("75", "02_measure/" + meshDir + "/x75_plain.csv");
    const std::string kPicks = dataroot::ResolveIdeaPath(
        "75", "03_picks/" + meshDir + "/picks.npz", "playground/_output/80_root_bvh_retime/full/02_picks/bunny/picks.npz");

    // A session's view count and directions per shell come from its session.json; the recorded run is 240 x 6 = 1440.
    const std::size_t views = dataroot::ExpectedViewCount("75", kViews);
    const std::size_t directions = dataroot::ExpectedDirections("75", 240);
    if (directions == 0 || views % directions != 0 || views / directions <= 2) {
        error = "75: the view count " + std::to_string(views) + " does not fit " + std::to_string(directions) +
                " directions on at least 3 shells";
        return false;
    }

    // Cameras (the winner's ReadPosesCsv) and keys (the winner's key_poses: unit(eye - target), and the log radius
    // over the same direction's radius on shell 2).
    const std::string posePath = render::ResolveAssetPath(kPoses);
    if (posePath.empty()) { error = std::string("missing input: ") + kPoses; return false; }
    std::string posErr;
    if (!ReadPosesCsv(posePath, out.poses, posErr) || out.poses.size() != views) {
        error = std::string(kPoses) + ": expected " + std::to_string(views) + " poses" + (posErr.empty() ? "" : ": " + posErr);
        return false;
    }
    std::vector<std::vector<std::string>> rows;
    if (!ReadCsvRows(kPoses, rows, error)) return false;
    const std::vector<std::string>& head = rows.front();
    const auto column = [&](const char* name) -> std::size_t {
        for (std::size_t c = 0; c < head.size(); ++c) if (head[c] == name) return c;
        return static_cast<std::size_t>(-1);
    };
    const std::size_t cpx = column("px"), cpy = column("py"), cpz = column("pz");
    const std::size_t ctx = column("tx"), cty = column("ty"), ctz = column("tz"), crad = column("radius");
    if (cpx == static_cast<std::size_t>(-1) || ctx == static_cast<std::size_t>(-1) ||
        crad == static_cast<std::size_t>(-1)) {
        error = std::string(kPoses) + ": columns px, tx and radius are required";
        return false;
    }
    // rows.front() is the header; the data rows follow in view order.
    if (rows.size() != views + 1) {
        error = std::string(kPoses) + ": expected " + std::to_string(views) + " data rows";
        return false;
    }
    std::vector<double> radius(views);
    out.keyDirection.assign(views * 3, 0.0);
    for (std::size_t v = 0; v < views; ++v) {
        const std::vector<std::string>& r = rows[v + 1];
        const double eye[3] = { std::stod(r[cpx]), std::stod(r[cpy]), std::stod(r[cpz]) };
        const double tgt[3] = { std::stod(r[ctx]), std::stod(r[cty]), std::stod(r[ctz]) };
        double d[3] = { eye[0] - tgt[0], eye[1] - tgt[1], eye[2] - tgt[2] };
        Unit3(d);
        for (int k = 0; k < 3; ++k) out.keyDirection[v * 3 + k] = d[k];
        radius[v] = std::stod(r[crad]);
    }
    out.keyLogRadius.assign(views, 0.0);
    for (std::size_t v = 0; v < views; ++v) {
        const std::size_t base = 2 * directions + v % directions; // shell 2 (radius scale 1.0) of the same direction
        out.keyLogRadius[v] = std::log(radius[v]) - std::log(radius[base]);
    }

    if (!ToDoubles(kPanel, "dataset_sah", views, out.sah, error)) return false;

    // Costs of the 153 joined trees (NaN where rejected), and the plain bvh-index cost of every view.
    std::vector<unsigned char> raw;
    if (!ReadBytes(kCosts, raw, error)) return false;
    if (raw.size() != views * kPlanes * sizeof(double)) {
        error = std::string(kCosts) + ": expected " + std::to_string(views * kPlanes) + " doubles";
        return false;
    }
    out.costs.resize(views * kPlanes);
    std::memcpy(out.costs.data(), raw.data(), raw.size());

    std::vector<std::vector<std::string>> plainRows;
    if (!ReadCsvRows(kPlain, plainRows, error)) return false;
    if (plainRows.size() != views + 1) {
        error = std::string(kPlain) + ": expected " + std::to_string(views) + " rows";
        return false;
    }
    out.plain.assign(views, 0.0);
    for (std::size_t v = 0; v < views; ++v) out.plain[v] = std::stod(plainRows[v + 1][1]);

    // The held-out path (cap) and the fit rows (everything else), with idea 80's recorded picks for the path.
    std::vector<std::int64_t> cap, picks;
    if (!ToInt64s(kPicks, "cap", cap, error) || !ToInt64s(kPicks, "picks", picks, error)) return false;
    if (cap.size() != picks.size() || cap.empty()) {
        error = std::string(kPicks) + ": cap and picks must have one value per path view";
        return false;
    }
    std::vector<bool> held(views, false);
    out.path.clear();
    out.recordedPicks.clear();
    for (std::size_t i = 0; i < cap.size(); ++i) {
        if (cap[i] < 0 || static_cast<std::size_t>(cap[i]) >= views || held[static_cast<std::size_t>(cap[i])]) {
            error = std::string(kPicks) + ": cap rows must be distinct views below the view count";
            return false;
        }
        held[static_cast<std::size_t>(cap[i])] = true;
        out.path.push_back(static_cast<std::uint32_t>(cap[i]));
        out.recordedPicks.push_back(static_cast<std::int32_t>(picks[i]));
    }
    out.fit.clear();
    for (std::size_t v = 0; v < views; ++v) if (!held[v]) out.fit.push_back(static_cast<std::uint32_t>(v));
    return true;
}

// ---- kNN pick ---------------------------------------------------------------------------------

void Picker::Build(const Inputs& in) {
    const std::size_t fit = in.fit.size();
    fitDir_.assign(fit * 3, 0.0);
    fitLogR_.assign(fit, 0.0);
    ratio_.assign(fit * kPlanes, 0.0);
    constant_.assign(kPlanes, 0.0);
    std::vector<double> num(kPlanes, 0.0);
    double den = 0.0;
    for (std::size_t j = 0; j < fit; ++j) {
        const std::size_t v = in.fit[j];
        double d[3] = { in.keyDirection[v * 3], in.keyDirection[v * 3 + 1], in.keyDirection[v * 3 + 2] };
        Unit3(d); // the winner normalises the keys again inside its kNN
        for (int k = 0; k < 3; ++k) fitDir_[j * 3 + k] = d[k];
        fitLogR_[j] = in.keyLogRadius[v];
        const double s = in.sah[v];
        den += s;
        for (std::size_t c = 0; c < kPlanes; ++c) {
            const double cost = in.costs[v * kPlanes + c];
            const double priced = std::isfinite(cost) ? cost : in.plain[v]; // a rejected cell costs plain
            ratio_[j * kPlanes + c] = priced / s;
            num[c] += priced;
        }
    }
    for (std::size_t c = 0; c < kPlanes; ++c) constant_[c] = num[c] / den;
}

std::size_t Picker::Bytes() const noexcept {
    return (fitDir_.capacity() + fitLogR_.capacity() + ratio_.capacity() + constant_.capacity()) * sizeof(double);
}

std::uint32_t Picker::Pick(const double direction[3], double logRadius) const {
    double q[3] = { direction[0], direction[1], direction[2] };
    Unit3(q);
    const std::size_t fit = fitLogR_.size();
    // The nearest fit row by the key distance (ties to the lowest row, as the stable argsort of the winner).
    std::size_t best = 0;
    double bestD2 = std::numeric_limits<double>::infinity();
    for (std::size_t j = 0; j < fit; ++j) {
        const double a = q[0] - fitDir_[j * 3], b = q[1] - fitDir_[j * 3 + 1], c = q[2] - fitDir_[j * 3 + 2];
        double d2 = (a * a + b * b) + c * c;
        const double dl = logRadius - fitLogR_[j];
        d2 = d2 + (kBeta * kBeta) * (dl * dl);
        if (d2 < bestD2) {
            bestD2 = d2;
            best = j;
        }
    }
    const double w = 1.0 / (std::sqrt(bestD2) + kEps);
    // value(c) = (w r_c + lam * const_c) / (w + lam); the argmin, ties to the lowest plane.
    std::uint32_t pick = 0;
    double bestValue = std::numeric_limits<double>::infinity();
    for (std::size_t c = 0; c < kPlanes; ++c) {
        const double value = (w * ratio_[best * kPlanes + c] + kLambda * constant_[c]) / (w + kLambda);
        if (value < bestValue) {
            bestValue = value;
            pick = static_cast<std::uint32_t>(c);
        }
    }
    return pick;
}

// ---- trees ------------------------------------------------------------------------------------

bool BuildTrees(std::span<const Triangle> tris, Trees& out, std::string& error,
                const std::function<void(std::size_t, std::size_t)>& progress) {
    const auto t0 = std::chrono::steady_clock::now();
    std::vector<BoundingBox> boxes;
    ComputeTriangleBounds(tris, boxes);
    const std::vector<FamilyCandidate> cands = AxisCandidates(tris);
    if (cands.size() != kPlanes) {
        error = "the axis family has " + std::to_string(cands.size()) + " planes, expected " + std::to_string(kPlanes);
        return false;
    }
    out.planes.assign(kPlanes, CountedTree{});
    out.rejected.assign(kPlanes, 0);
    for (std::size_t p = 0; p < kPlanes; ++p) {
        CountedTree joined;
        std::string why;
        const PlaneResult r = BuildJoined(tris, boxes, cands[p], joined, why);
        if (r == PlaneResult::Failed) {
            error = "plane " + std::to_string(p) + ": " + why;
            return false;
        }
        if (r == PlaneResult::Rejected) out.rejected[p] = 1;
        else out.planes[p] = std::move(joined);
        if (progress) progress(p + 1, kPlanes);
    }

    std::vector<std::uint32_t> all(tris.size());
    std::iota(all.begin(), all.end(), 0u);
    std::string why, vwhy;
    if (!BuildBvhIndexOver(tris, boxes, all, out.plain, why) || !ValidateCountedTree(out.plain, tris.size(), &vwhy)) {
        error = "plain bvh-index: " + (why.empty() ? vwhy : why);
        return false;
    }

    ExportInputs in{};
    in.triangles = tris;
    in.objectBoxes = boxes;
    in.bucketSize = kBucket;
    in.maxDepth = kMaxDepth;
    in.binCount = kBins;
    in.traversalCost = kCt;
    in.intersectionCost = kCi;
    const ExportResult sr = BuildCountedSahTree(in, out.sah);
    if (!sr.ok() || !ValidateCountedTree(out.sah, tris.size(), &vwhy)) {
        error = "default SAH tree: " + (sr.ok() ? vwhy : sr.reason);
        return false;
    }

    out.bytes = TreeBytes(out.plain) + TreeBytes(out.sah);
    for (const CountedTree& t : out.planes) out.bytes += TreeBytes(t);
    out.buildSeconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    return true;
}

double CountedCost(const CountedTree& tree, std::span<const Triangle> tris, std::span<const Ray> rays,
                   CountedScratch& scratch) {
    EnsureReserved(scratch, tree);
    TraversalStats st{};
    for (const Ray& ray : rays) (void)TraverseCountedTree<true>(tree, tris, ray, scratch, &st);
    return CompositeTraversalCost(st, kCt, kCi);
}

} // namespace nosp::features::root75
