// App copy of winner 231's x231_policy.cpp (winning_ideas/231_splat_single_onion_cache/cpp/src, sha256 31458326df6bf446...): only the include lines and the namespace differ.
// Used by the app features 231 and 232 (Feature232SplatCells.cpp). Do not edit the logic here: the record is the winner's file.
#if defined(_MSC_VER)
#pragma warning(disable : 4100) // unused parameter: the winner's tool is built without this warning; the copy keeps its code
#endif
// x231_policy - idea 231: loaders and the per-view decision (see x231_policy.hpp). Copy of idea 230's policy. Mirrors plan_230 sections 2.3, 2.4 and
// 3.4. Loaders allocate and check every id; the run-time functions do not allocate and are noexcept. Files are little
// endian and are read with memcpy (the static_assert below guards the host).
#include "nosp/features/X231Policy.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>

namespace nosp::features::x231 {
namespace {

static_assert(std::endian::native == std::endian::little, "x231 policy and oracle files are little endian");

constexpr std::int32_t kPolicyMagic = 2301;
constexpr std::int32_t kOracleMagic = 2302;
constexpr std::size_t kHeadInts = 16;
constexpr std::size_t kParFloats = 8;
constexpr double kPi = 3.14159265358979323846;
constexpr double kRadToDeg = 180.0 / kPi;
constexpr double kDegToRad = kPi / 180.0;

// A three-vector in double (pose maths only).
struct V3 {
    double x, y, z;
};

V3 Sub(V3 a, V3 b) noexcept { return V3{a.x - b.x, a.y - b.y, a.z - b.z}; }
double Dot(V3 a, V3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
V3 Cross(V3 a, V3 b) noexcept { return V3{a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
double Norm(V3 a) noexcept { return std::sqrt(Dot(a, a)); }
V3 Unit(V3 a) noexcept {
    const double n = Norm(a);
    return V3{a.x / n, a.y / n, a.z / n};
}

// Reads a whole file into bytes (loaders only).
bool ReadFile(const std::string& path, std::vector<unsigned char>& bytes, std::string& err) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

// Copies count values of T from the byte buffer at pos and advances pos (the caller checked the size first).
template <typename T>
void TakeArray(const std::vector<unsigned char>& bytes, std::size_t& pos, std::size_t count, std::vector<T>& out) {
    out.resize(count);
    if (count) std::memcpy(out.data(), bytes.data() + pos, count * sizeof(T));
    pos += count * sizeof(T);
}

// Checks the roots, the split features and the child ids of one flat forest: a child id must be a later node of the
// same file, so every walk ends.
bool CheckTrees(const std::vector<std::int32_t>& roots, const std::vector<std::int32_t>& feature,
                const std::vector<std::int32_t>& left, const std::vector<std::int32_t>& right, int featureCount,
                const std::string& what, std::string& err) {
    const std::size_t nodes = feature.size();
    for (const std::int32_t r : roots) {
        if (r < 0 || static_cast<std::size_t>(r) >= nodes) {
            err = "bad root in " + what;
            return false;
        }
    }
    for (std::size_t k = 0; k < nodes; ++k) {
        const std::int32_t ft = feature[k];
        if (ft == -1) continue;  // a leaf
        if (ft < 0 || ft >= featureCount) {
            err = "feature id out of range in " + what;
            return false;
        }
        for (const std::int32_t c : {left[k], right[k]}) {
            if (c <= static_cast<std::int32_t>(k) || static_cast<std::size_t>(c) >= nodes) {
                err = "child id out of order in " + what;
                return false;
            }
        }
    }
    return true;
}

// Walks one flat tree from its root to a leaf and returns the leaf's node id (x[feature] <= threshold goes left).
// Load checked every id, so the walk stays inside the arrays and ends.
std::int32_t WalkTree(const std::int32_t* feature, const float* thr, const std::int32_t* left, const std::int32_t* right,
                      std::int32_t node, const float* x) noexcept {
    std::int32_t ft = feature[node];
    while (ft >= 0) {
        node = x[ft] <= thr[node] ? left[node] : right[node];
        ft = feature[node];
    }
    return node;
}

// Number of set bits of a cell mask.
std::uint32_t PopCount(const std::uint64_t* keep) noexcept {
    std::uint32_t n = 0;
    for (std::size_t w = 0; w < kMaskWords; ++w) n += static_cast<std::uint32_t>(std::popcount(keep[w]));
    return n;
}

// Mask with the first count cells set (the fallback when the oracle has no row for a view).
void SetAllCells(std::uint64_t* keep, std::uint32_t count) noexcept {
    std::fill_n(keep, kMaskWords, std::uint64_t{0});
    for (std::uint32_t c = 0; c < count; ++c) keep[c / 64] |= std::uint64_t{1} << (c % 64);
}

// The masked and level arms (Cells, Level, Both, BothModel). The cache is read first; features and the models run only
// on a miss.
void DecidePolicy(ArmKind kind, float fixedStop, const Policy& policy, const Cells* cells, const OrbitFrame& orbit,
                  const nosp::math::Frustum& fr, const ::Camera3D& cam, Decision& out) noexcept {
    const bool wantsMask = kind == ArmKind::Cells || kind == ArmKind::Both || kind == ArmKind::BothModel;
    const bool wantsLevel = kind == ArmKind::Level || kind == ArmKind::Both || kind == ArmKind::BothModel;
    if (wantsMask && (cells == nullptr || cells->count != policy.CellCount())) return;

    const ViewPose pose = MakeViewPose(orbit, cam);
    const int idx = kind == ArmKind::BothModel ? -1 : policy.FindKey(policy.Key(pose));
    out.hit = idx >= 0 ? 1 : 0;
    float f[kViewFeatures] = {};
    if (idx < 0) ViewFeatures(pose, f);

    if (wantsMask) {
        std::uint64_t inFr[kMaskWords];
        std::uint64_t mask[kMaskWords];
        FrustumCells(fr, *cells, inFr);
        if (idx >= 0) {
            std::copy_n(policy.CacheMask(idx), kMaskWords, mask);
        } else if (policy.MaskModel() == 0) {
            policy.MaskRf(f, mask);
        } else {
            policy.MaskGbt(pose, orbit, *cells, f, inFr, mask);
        }
        for (std::size_t w = 0; w < kMaskWords; ++w) out.keep[w] = mask[w] & inFr[w];
        out.useCells = true;
        out.cellsKept = PopCount(out.keep);
    }

    if (wantsLevel) {
        int rung = idx >= 0 ? policy.CacheRung(idx) : policy.RungOf(policy.LevelPred(f));
        if (kind == ArmKind::Both || kind == ArmKind::BothModel) rung = std::max(0, rung - policy.BothExtraRungs());
        out.rung = rung;
        out.stopT = policy.Level(rung);
    }
}

// The oracle arm: the view's own measured mask and loosest rung (all cells and rung 0 when the view is not in the file).
void DecideOracle(float fixedStop, const Policy* policy, const Oracle& oracle, const Cells* cells, long long viewId,
                  Decision& out) noexcept {
    if (cells == nullptr) return;
    out.useCells = true;
    const int row = oracle.Find(viewId);
    if (row >= 0) {
        const std::uint64_t* src = oracle.mask.data() + static_cast<std::size_t>(row) * kMaskWords;
        std::copy_n(src, kMaskWords, out.keep);
        out.rung = oracle.rung[static_cast<std::size_t>(row)];
    } else {
        SetAllCells(out.keep, cells->count);
        out.rung = 0;
    }
    out.stopT = policy != nullptr ? policy->Level(out.rung) : fixedStop;
    out.cellsKept = PopCount(out.keep);
}

}  // namespace

ViewPose MakeViewPose(const OrbitFrame& o, const ::Camera3D& cam) noexcept {
    const V3 pos{cam.position.x, cam.position.y, cam.position.z};
    const V3 tgt{cam.target.x, cam.target.y, cam.target.z};
    const V3 camUp{cam.up.x, cam.up.y, cam.up.z};
    const V3 look{o.lookAt[0], o.lookAt[1], o.lookAt[2]};
    const V3 up{o.up[0], o.up[1], o.up[2]};
    const V3 e1{o.e1[0], o.e1[1], o.e1[2]};
    const V3 e2{o.e2[0], o.e2[1], o.e2[2]};

    const V3 d = Sub(pos, look);  // from the look-at point to the camera
    const double dn = Norm(d);
    ViewPose p{};
    p.distRatio = dn / o.demoDist;
    if (dn > 0.0) {
        p.elDeg = std::asin(std::clamp(Dot(d, up) / dn, -1.0, 1.0)) * kRadToDeg;
        p.offAxisDeg = std::acos(std::clamp(-Dot(Unit(Sub(tgt, pos)), d) / dn, -1.0, 1.0)) * kRadToDeg;
    }
    double az = std::atan2(Dot(d, e2), Dot(d, e1)) * kRadToDeg;
    if (az < 0.0) az += 360.0;
    if (az >= 360.0) az -= 360.0;
    p.azDeg = az;

    const V3 f = Unit(Sub(tgt, pos));
    const V3 r = Unit(Cross(f, camUp));
    const V3 u = Cross(r, f);
    p.fwd[0] = Dot(f, e1);
    p.fwd[1] = Dot(f, e2);
    p.fwd[2] = Dot(f, up);
    p.pos[0] = pos.x; p.pos[1] = pos.y; p.pos[2] = pos.z;
    p.r[0] = r.x; p.r[1] = r.y; p.r[2] = r.z;
    p.u[0] = u.x; p.u[1] = u.y; p.u[2] = u.z;
    p.f[0] = f.x; p.f[1] = f.y; p.f[2] = f.z;
    return p;
}

void ViewFeatures(const ViewPose& p, float out[kViewFeatures]) noexcept {
    const double az = p.azDeg * kDegToRad;
    out[0] = static_cast<float>(std::sin(az));
    out[1] = static_cast<float>(std::cos(az));
    out[2] = static_cast<float>(p.elDeg / 90.0);
    out[3] = static_cast<float>(std::log(p.distRatio));
    out[4] = static_cast<float>(p.fwd[0]);
    out[5] = static_cast<float>(p.fwd[1]);
    out[6] = static_cast<float>(p.fwd[2]);
    out[7] = static_cast<float>(p.offAxisDeg / 45.0);
}

void CellFeatures(const ViewPose& p, const OrbitFrame& o, const Cells& cells, std::uint32_t cell,
                  float out[kCellFeatures]) noexcept {
    const float* c = cells.centre.data() + static_cast<std::size_t>(cell) * 3;
    const double rad = cells.radius[cell];
    const double px = c[0] - p.pos[0], py = c[1] - p.pos[1], pz = c[2] - p.pos[2];
    const double x = px * p.r[0] + py * p.r[1] + pz * p.r[2];
    const double y = px * p.u[0] + py * p.u[1] + pz * p.u[2];
    const double z = px * p.f[0] + py * p.f[1] + pz * p.f[2];
    double m = std::max(std::fabs(z), rad);
    if (!(m > 0.0)) m = 1e-12;  // a degenerate cell at the camera: keeps the numbers finite
    const double lx = c[0] - o.lookAt[0], ly = c[1] - o.lookAt[1], lz = c[2] - o.lookAt[2];
    out[0] = static_cast<float>(x / m);
    out[1] = static_cast<float>(y / m);
    out[2] = static_cast<float>(std::log(std::max(z, 1e-6 * o.demoDist) / o.demoDist));
    out[3] = static_cast<float>(rad / m);
    out[4] = static_cast<float>(std::sqrt(lx * lx + ly * ly + lz * lz) / o.demoDist);
}

bool Oracle::Load(const std::string& path, std::string& err) {
    std::vector<unsigned char> bytes;
    if (!ReadFile(path, bytes, err)) return false;
    if (bytes.size() < 16) {
        err = "short oracle file: " + path;
        return false;
    }
    std::int32_t head[4];
    std::memcpy(head, bytes.data(), sizeof head);
    if (head[0] != kOracleMagic) {
        err = "not an oracle file: " + path;
        return false;
    }
    if (head[1] < 0 || head[2] != static_cast<std::int32_t>(kMaskWords)) {
        err = "bad oracle header: " + path;
        return false;
    }
    const std::size_t n = static_cast<std::size_t>(head[1]);
    const std::uint64_t expect = 16u + std::uint64_t{n} * 8u + std::uint64_t{n} * 4u + std::uint64_t{n} * kMaskWords * 8u;
    if (expect != bytes.size()) {
        err = "oracle file size does not match: " + path;
        return false;
    }
    std::size_t pos = 16;
    TakeArray(bytes, pos, n, viewId);
    TakeArray(bytes, pos, n, rung);
    TakeArray(bytes, pos, n * kMaskWords, mask);
    for (std::size_t i = 0; i < n; ++i) {
        if (i > 0 && viewId[i] <= viewId[i - 1]) {
            err = "oracle view ids not ascending: " + path;
            return false;
        }
        if (rung[i] < 0) {
            err = "oracle rung below 0: " + path;
            return false;
        }
    }
    return true;
}

int Oracle::Find(long long id) const noexcept {
    const std::int64_t key = static_cast<std::int64_t>(id);
    const auto it = std::lower_bound(viewId.begin(), viewId.end(), key);
    if (it == viewId.end() || *it != key) return -1;
    return static_cast<int>(it - viewId.begin());
}

bool Policy::Load(const std::string& path, std::uint32_t cellCount, std::string& err) {
    std::vector<unsigned char> bytes;
    if (!ReadFile(path, bytes, err)) return false;
    if (bytes.size() < kHeadInts * 4) {
        err = "short policy file: " + path;
        return false;
    }
    std::int32_t head[kHeadInts];
    std::memcpy(head, bytes.data(), sizeof head);
    if (head[0] != kPolicyMagic) {
        err = "not a policy file: " + path;
        return false;
    }
    if (head[1] != 1) {
        err = "policy file version is not 1: " + path;
        return false;
    }
    if (static_cast<std::int64_t>(head[2]) != static_cast<std::int64_t>(cellCount)) {
        err = "policy file cell count differs from the scene: " + path;
        return false;
    }
    if (head[3] != static_cast<std::int32_t>(kMaskWords)) {
        err = "policy file mask width is not 64 words: " + path;
        return false;
    }
    if (head[4] < 1 || head[4] > kMaxLadder || head[5] < 0) {
        err = "policy file ladder or cache size out of range: " + path;
        return false;
    }
    if ((head[6] != 0 && head[6] != 1) || (head[12] != 0 && head[12] != 1)) {
        err = "policy file mask or level mode unknown: " + path;
        return false;
    }
    if (head[7] < 1 || head[8] < 1 || head[9] < 1 || head[10] < 1 || head[11] < 1 || head[13] < 1 || head[14] < 1) {
        err = "policy file has an empty tree family: " + path;
        return false;
    }
    if (head[15] < 0) {
        err = "policy file both extra rungs below 0: " + path;
        return false;
    }

    // Expected size from the counts (every count is below 2^31, so 64-bit sums cannot overflow).
    const std::uint64_t cacheN = static_cast<std::uint64_t>(head[5]);
    const std::uint64_t rfT = static_cast<std::uint64_t>(head[7]), rfN = static_cast<std::uint64_t>(head[8]);
    const std::uint64_t rfL = static_cast<std::uint64_t>(head[9]);
    const std::uint64_t gbT = static_cast<std::uint64_t>(head[10]), gbN = static_cast<std::uint64_t>(head[11]);
    const std::uint64_t lvT = static_cast<std::uint64_t>(head[13]), lvN = static_cast<std::uint64_t>(head[14]);
    const std::uint64_t cells = cellCount;
    const std::uint64_t expect = 64u + 32u + 32u                          // head, par, ladder
                               + cacheN * (4u + 4u + kMaskWords * 8u)      // key, rung, mask
                               + rfT * 4u + rfN * 20u + rfL * kMaskWords * 8u  // rf: roots; 5 node arrays; leaf masks
                               + gbT * 4u + gbN * 20u + cells * 4u         // gbt: roots; 5 node arrays; prior
                               + lvT * 4u + lvN * 20u;                     // lvl: roots; 5 node arrays
    if (expect != bytes.size()) {
        err = "policy file size does not match its counts: " + path;
        return false;
    }

    std::size_t pos = kHeadInts * 4;
    float par[kParFloats];
    std::memcpy(par, bytes.data() + pos, sizeof par);
    pos += sizeof par;
    float ladder[kMaxLadder];
    std::memcpy(ladder, bytes.data() + pos, sizeof ladder);
    pos += sizeof ladder;

    cells_ = cellCount;
    ladderN_ = head[4];
    cacheN_ = head[5];
    maskModel_ = head[6];
    lvlMode_ = head[12];
    bothExtra_ = head[15];
    azStep_ = par[0];
    elStep_ = par[1];
    distLogStep_ = par[2];
    offAxisDeg_ = par[3];
    levelMargin_ = par[4];
    gbtTau_ = par[5];
    if (!(azStep_ > 0.0f && elStep_ > 0.0f && distLogStep_ > 0.0f && offAxisDeg_ >= 0.0f) ||
        !std::isfinite(levelMargin_) || !std::isfinite(gbtTau_)) {
        err = "policy file parameters out of range: " + path;
        return false;
    }
    azBins_ = static_cast<int>(std::lround(360.0 / static_cast<double>(azStep_)));
    if (azBins_ < 1 || azBins_ > 255) {
        err = "policy file azimuth step gives no bins: " + path;
        return false;
    }
    for (int k = 0; k < kMaxLadder; ++k) ladder_[k] = ladder[k];
    for (int k = 0; k < ladderN_; ++k) {
        if (!(ladder_[k] > 0.0f) || (k > 0 && !(ladder_[k] > ladder_[k - 1]))) {
            err = "policy file ladder is not positive and ascending: " + path;
            return false;
        }
        ladderLog_[k] = std::log10(static_cast<double>(ladder_[k]));
    }

    TakeArray(bytes, pos, cacheN, key_);
    TakeArray(bytes, pos, cacheN, cacheRung_);
    TakeArray(bytes, pos, cacheN * kMaskWords, cacheMask_);
    for (std::size_t i = 0; i < key_.size(); ++i) {
        if (i > 0 && key_[i] <= key_[i - 1]) {
            err = "policy file cache keys not ascending: " + path;
            return false;
        }
        if (cacheRung_[i] < 0 || cacheRung_[i] >= ladderN_) {
            err = "policy file cache rung outside the ladder: " + path;
            return false;
        }
    }

    TakeArray(bytes, pos, rfT, rfRoots_);
    TakeArray(bytes, pos, rfN, rfFeature_);
    TakeArray(bytes, pos, rfN, rfThr_);
    TakeArray(bytes, pos, rfN, rfLeft_);
    TakeArray(bytes, pos, rfN, rfRight_);
    TakeArray(bytes, pos, rfN, rfLeafRow_);
    TakeArray(bytes, pos, rfL * kMaskWords, rfLeafMask_);

    TakeArray(bytes, pos, gbT, gbtRoots_);
    TakeArray(bytes, pos, gbN, gbtFeature_);
    TakeArray(bytes, pos, gbN, gbtThr_);
    TakeArray(bytes, pos, gbN, gbtLeft_);
    TakeArray(bytes, pos, gbN, gbtRight_);
    TakeArray(bytes, pos, gbN, gbtValue_);
    TakeArray(bytes, pos, cells, prior_);

    TakeArray(bytes, pos, lvT, lvlRoots_);
    TakeArray(bytes, pos, lvN, lvlFeature_);
    TakeArray(bytes, pos, lvN, lvlThr_);
    TakeArray(bytes, pos, lvN, lvlLeft_);
    TakeArray(bytes, pos, lvN, lvlRight_);
    TakeArray(bytes, pos, lvN, lvlValue_);

    if (!CheckTrees(rfRoots_, rfFeature_, rfLeft_, rfRight_, kViewFeatures, "rf", err) ||
        !CheckTrees(gbtRoots_, gbtFeature_, gbtLeft_, gbtRight_, kMaskInputs, "gbt", err) ||
        !CheckTrees(lvlRoots_, lvlFeature_, lvlLeft_, lvlRight_, kViewFeatures, "lvl", err)) {
        err += ": " + path;
        return false;
    }
    // rf leaves name a row of the leaf-mask table; a split has no row.
    for (std::size_t k = 0; k < rfFeature_.size(); ++k) {
        const bool leaf = rfFeature_[k] == -1;
        const std::int32_t row = rfLeafRow_[k];
        if ((leaf && (row < 0 || static_cast<std::uint64_t>(row) >= rfL)) || (!leaf && row != -1)) {
            err = "policy file rf leaf row out of range: " + path;
            return false;
        }
    }
    return true;
}

std::uint32_t Policy::Key(const ViewPose& p) const noexcept {
    const int az = std::clamp(static_cast<int>(std::floor(p.azDeg / static_cast<double>(azStep_))), 0, azBins_ - 1);
    const int el = std::clamp(static_cast<int>(std::floor((p.elDeg + 90.0) / static_cast<double>(elStep_))), 0, 255);
    const double f3 = std::log(p.distRatio);
    const int di = std::clamp(static_cast<int>(std::lround(f3 / static_cast<double>(distLogStep_))) + 128, 0, 255);
    const std::uint32_t dir = p.offAxisDeg < static_cast<double>(offAxisDeg_)
                                  ? 0u
                                  : 1u + (p.fwd[0] >= 0.0 ? 1u : 0u) + (p.fwd[1] >= 0.0 ? 2u : 0u) +
                                        (p.fwd[2] >= 0.0 ? 4u : 0u);
    return static_cast<std::uint32_t>(az) | (static_cast<std::uint32_t>(el) << 8) |
           (static_cast<std::uint32_t>(di) << 16) | (dir << 24);
}

int Policy::FindKey(std::uint32_t key) const noexcept {
    const auto it = std::lower_bound(key_.begin(), key_.end(), key);
    if (it == key_.end() || *it != key) return -1;
    return static_cast<int>(it - key_.begin());
}

void Policy::MaskRf(const float f[kViewFeatures], std::uint64_t* keep) const noexcept {
    std::fill_n(keep, kMaskWords, std::uint64_t{0});
    for (const std::int32_t root : rfRoots_) {
        const std::int32_t leaf = WalkTree(rfFeature_.data(), rfThr_.data(), rfLeft_.data(), rfRight_.data(), root, f);
        const std::uint64_t* row = rfLeafMask_.data() + static_cast<std::size_t>(rfLeafRow_[leaf]) * kMaskWords;
        for (std::size_t w = 0; w < kMaskWords; ++w) keep[w] |= row[w];
    }
}

float Policy::ScoreGbt(const ViewPose& pose, const OrbitFrame& orbit, const Cells& cells, const float f[kViewFeatures],
                       std::uint32_t cell) const noexcept {
    float x[kMaskInputs];
    for (int k = 0; k < kViewFeatures; ++k) x[k] = f[k];
    float cf[kCellFeatures];
    CellFeatures(pose, orbit, cells, cell, cf);
    for (int k = 0; k < kCellFeatures; ++k) x[kViewFeatures + k] = cf[k];
    x[kMaskInputs - 1] = prior_[cell];
    float score = 0.0f;
    for (const std::int32_t root : gbtRoots_) {
        const std::int32_t leaf = WalkTree(gbtFeature_.data(), gbtThr_.data(), gbtLeft_.data(), gbtRight_.data(), root, x);
        score += gbtValue_[static_cast<std::size_t>(leaf)];
    }
    return score;
}

void Policy::MaskGbt(const ViewPose& pose, const OrbitFrame& orbit, const Cells& cells, const float f[kViewFeatures],
                     const std::uint64_t* inFrustum, std::uint64_t* keep) const noexcept {
    std::fill_n(keep, kMaskWords, std::uint64_t{0});
    float x[kMaskInputs];
    for (int k = 0; k < kViewFeatures; ++k) x[k] = f[k];
    for (std::size_t w = 0; w < kMaskWords; ++w) {
        std::uint64_t bits = inFrustum[w];
        while (bits != 0) {
            const int b = std::countr_zero(bits);
            bits &= bits - 1;
            const std::uint32_t c = static_cast<std::uint32_t>(w * 64 + static_cast<std::size_t>(b));
            float cf[kCellFeatures];
            CellFeatures(pose, orbit, cells, c, cf);
            for (int k = 0; k < kCellFeatures; ++k) x[kViewFeatures + k] = cf[k];
            x[kMaskInputs - 1] = prior_[c];
            float score = 0.0f;
            for (const std::int32_t root : gbtRoots_) {
                const std::int32_t leaf = WalkTree(gbtFeature_.data(), gbtThr_.data(), gbtLeft_.data(), gbtRight_.data(), root, x);
                score += gbtValue_[static_cast<std::size_t>(leaf)];
            }
            if (score >= gbtTau_) keep[w] |= std::uint64_t{1} << b;
        }
    }
}

float Policy::LevelPred(const float f[kViewFeatures]) const noexcept {
    float sum = 0.0f;
    for (const std::int32_t root : lvlRoots_) {
        const std::int32_t leaf = WalkTree(lvlFeature_.data(), lvlThr_.data(), lvlLeft_.data(), lvlRight_.data(), root, f);
        sum += lvlValue_[static_cast<std::size_t>(leaf)];
    }
    if (lvlMode_ == 0) return sum / static_cast<float>(lvlRoots_.size());
    return sum;
}

int Policy::RungOf(float pred) const noexcept {
    const double target = static_cast<double>(pred) - static_cast<double>(levelMargin_);
    int best = 0;
    for (int r = 0; r < ladderN_; ++r) {
        if (ladderLog_[r] <= target) best = r;
    }
    return best;
}

float Policy::Level(int rung) const noexcept { return ladder_[std::clamp(rung, 0, ladderN_ - 1)]; }

std::uint32_t Policy::CellCount() const noexcept { return cells_; }

int Policy::MaskModel() const noexcept { return maskModel_; }

int Policy::BothExtraRungs() const noexcept { return bothExtra_; }

int Policy::CacheRung(int entry) const noexcept { return cacheRung_[static_cast<std::size_t>(entry)]; }

const std::uint64_t* Policy::CacheMask(int entry) const noexcept {
    return cacheMask_.data() + static_cast<std::size_t>(entry) * kMaskWords;
}

void FrustumCells(const nosp::math::Frustum& fr, const Cells& cells, std::uint64_t* keep) noexcept {
    std::fill_n(keep, kMaskWords, std::uint64_t{0});
    for (std::uint32_t c = 0; c < cells.count; ++c) {
        const float* b = cells.box.data() + static_cast<std::size_t>(c) * 6;
        ::BoundingBox box{};
        box.min = Vector3{b[0], b[1], b[2]};
        box.max = Vector3{b[3], b[4], b[5]};
        if (fr.Intersects(box)) keep[c / 64] |= std::uint64_t{1} << (c % 64);
    }
}

void Decide(ArmKind kind, float fixedStop, const Policy* policy, const Oracle* oracle, const Cells* cells,
            const OrbitFrame* orbit, const nosp::math::Frustum& fr, const ::Camera3D& cam, long long viewId,
            Decision& out) noexcept {
    out.useCells = false;
    out.stopT = fixedStop;
    out.rung = -1;
    out.hit = -1;
    out.cellsKept = 0;
    switch (kind) {
        case ArmKind::Fixed:
        case ArmKind::Onion:      // decided by OnionDecide (x231_onion), not here: no cells, fixed level
        case ArmKind::OnionCold:  // as Onion
        case ArmKind::OnionNet:   // as Onion
        case ArmKind::NoLayers:   // as Onion
            return;
        case ArmKind::Frustum:
            if (cells == nullptr) return;
            FrustumCells(fr, *cells, out.keep);
            out.useCells = true;
            out.cellsKept = PopCount(out.keep);
            return;
        case ArmKind::OracleBoth:
            if (oracle == nullptr) return;
            DecideOracle(fixedStop, policy, *oracle, cells, viewId, out);
            return;
        case ArmKind::Level:
        case ArmKind::Cells:
        case ArmKind::Both:
        case ArmKind::BothModel:
            if (policy == nullptr || orbit == nullptr) return;
            DecidePolicy(kind, fixedStop, *policy, cells, *orbit, fr, cam, out);
            return;
    }
}

}  // namespace nosp::features::x231
