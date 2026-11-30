// App copy of winner 231's x231_onion.cpp (winning_ideas/231_splat_single_onion_cache/cpp/src, sha256 47605054d2f5dbc6...): only the include lines and the namespace differ.
// Used by the app features 231 and 232 (Feature232SplatCells.cpp). Do not edit the logic here: the record is the winner's file.
#if defined(_MSC_VER)
#pragma warning(disable : 4100) // unused parameter: the winner's tool is built without this warning; the copy keeps its code
#endif
// x231_onion - idea 231: loader, zone key, probes, miss models and the per-frame onion decision (see x231_onion.hpp;
// plan_231 sections 2.B and 3.4). Loading allocates and checks every value. The run-time functions do not allocate and
// are noexcept; the only buffers they touch were sized at load (the table, the written-slot list, netOut).
#include "nosp/features/X231Onion.hpp"

#include <algorithm>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>

namespace nosp::features::x231 {
namespace {

static_assert(std::endian::native == std::endian::little, "x231 onion file is little endian");
static_assert(kNetInputs == kViewFeatures, "the network reads the eight tree view features");

constexpr std::int32_t kVersion = 1;
constexpr std::size_t kHeadInts = 16;          // head[16]: magic, version, cells, words, ladder, entries, capacity, 4 flags,
                                               // probes_az, probes_el, probes_dist (3, 3, 2), two zeros (plan 3.4)
constexpr std::size_t kParFloats = 8;
constexpr std::size_t kLadderFloats = 8;
constexpr std::size_t kDomInts = 4;
constexpr std::size_t kExtraInts = 4;
constexpr std::size_t kFixedBytes = kHeadInts * 4 + kParFloats * 4 + kLadderFloats * 4 + kDomInts * 4 + kExtraInts * 4 +
                                    kMaskWords * 8;  // 672 bytes before the entries
constexpr std::size_t kEntryBytes = 4 + 4 + 4 + kMaskWords * 8;  // key, tag, rung, mask: 524 bytes
constexpr int kStoreLimit = 512;                 // a table with this many occupied slots refuses to store
constexpr int kProbesAz = 3, kProbesEl = 3, kProbesDist = 2;
constexpr int kLookBin = 8;                      // the centre look bin (ly == lp == 8)
constexpr double kAzStepDeg = 15.0, kElStepDeg = 10.0, kLookStepDeg = 5.0;
constexpr double kDistLogStep = 0.18232156;      // ln of the distance ratio per bin
constexpr float kBaseStop = 0.03f;               // the stop level of the baseline frame and of layer 2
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
V3 Vec(const double v[3]) noexcept { return V3{v[0], v[1], v[2]}; }

// Reads a whole file into bytes (loader only).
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

// True when two numbers differ by at most tol.
bool Near(double a, double b, double tol) noexcept { return std::fabs(a - b) <= tol; }

// Hash slot of a key in the table: (key * 2654435761) >> 22 for 1024 slots.
int HomeSlot(std::uint32_t key) noexcept {
    return static_cast<int>((key * 2654435761u) >> 22);
}

// Number of set bits of a cell mask.
std::uint32_t PopCount(const std::uint64_t* keep) noexcept {
    std::uint32_t n = 0;
    for (std::size_t w = 0; w < kMaskWords; ++w) n += static_cast<std::uint32_t>(std::popcount(keep[w]));
    return n;
}

// Copies a table entry into the decision: its mask, its rung and the route from its tag.
void TakeSlot(const OnionTable& table, int slot, Decision& out, OnionInfo& info) noexcept {
    const int tag = table.Tag(slot);
    info.route = tag == 0 ? Route::L0 : tag == 1 ? Route::L1 : Route::Written;
    out.rung = table.Rung(slot);
    std::copy_n(table.Mask(slot), kMaskWords, out.keep);
    out.useCells = true;
    out.cellsKept = PopCount(out.keep);
    out.stopT = table.Level(out.rung);
    out.hit = 1;
}

}  // namespace

bool OnionTable::Load(const std::string& path, std::uint32_t cellCount, bool dropLayer1, std::string& err) {
    std::vector<unsigned char> bytes;
    if (!ReadFile(path, bytes, err)) return false;
    if (bytes.size() < kFixedBytes) {
        err = "short onion file: " + path;
        return false;
    }
    std::int32_t head[kHeadInts];
    std::memcpy(head, bytes.data(), sizeof head);
    if (head[0] != kOnionMagic) {
        err = "not an onion file: " + path;
        return false;
    }
    if (head[1] != kVersion) {
        err = "onion file version is not 1: " + path;
        return false;
    }
    if (head[2] != static_cast<std::int32_t>(cellCount)) {
        err = "onion file cell count differs from the scene: " + path;
        return false;
    }
    if (head[3] != static_cast<std::int32_t>(kMaskWords)) {
        err = "onion file mask width is not 64 words: " + path;
        return false;
    }
    if (head[4] < 1 || head[4] > kMaxLadder || head[5] < 0 || head[5] > kStoreLimit) {
        err = "onion file ladder or entry count out of range: " + path;
        return false;
    }
    if (head[6] != kTableCapacity) {
        err = "onion file capacity is not 1024: " + path;
        return false;
    }
    for (int k = 7; k <= 10; ++k) {
        if (head[k] != 0 && head[k] != 1) {
            err = "onion file flag is not 0 or 1: " + path;
            return false;
        }
    }
    if (head[11] != kProbesAz || head[12] != kProbesEl || head[13] != kProbesDist) {
        err = "onion file probe layout is not 3, 3, 2: " + path;
        return false;
    }

    std::size_t pos = kHeadInts * 4;
    float par[kParFloats], ladder[kLadderFloats];
    std::memcpy(par, bytes.data() + pos, sizeof par);
    pos += sizeof par;
    std::memcpy(ladder, bytes.data() + pos, sizeof ladder);
    pos += sizeof ladder;
    std::int32_t dom[kDomInts], extra[kExtraInts];
    std::memcpy(dom, bytes.data() + pos, sizeof dom);
    pos += sizeof dom;
    std::memcpy(extra, bytes.data() + pos, sizeof extra);
    pos += sizeof extra;
    std::uint64_t l2[kMaskWords];
    std::memcpy(l2, bytes.data() + pos, sizeof l2);
    pos += sizeof l2;

    if (!Near(par[0], kAzStepDeg, 1e-4) || !Near(par[1], kElStepDeg, 1e-4) || !Near(par[3], kLookStepDeg, 1e-4) ||
        !Near(par[2], kDistLogStep, 1e-6)) {
        err = "onion file steps differ from the code's bins: " + path;
        return false;
    }
    if (!std::isfinite(par[4]) || !std::isfinite(par[5])) {
        err = "onion file net threshold or margin is not finite: " + path;
        return false;
    }
    if (dom[0] < 0 || dom[0] > dom[1] || dom[1] > 255 || dom[2] < 0 || dom[2] > dom[3] || dom[3] > 255) {
        err = "onion file domain out of range: " + path;
        return false;
    }
    for (std::size_t k = 0; k < kExtraInts; ++k) {
        if (extra[k] < 0) {
            err = "onion file extra rung below 0: " + path;
            return false;
        }
    }
    const int ladderN = head[4];
    for (int k = 0; k < ladderN; ++k) {
        if (!(ladder[k] > 0.0f) || !std::isfinite(ladder[k]) || (k > 0 && !(ladder[k] > ladder[k - 1]))) {
            err = "onion file ladder is not positive and ascending: " + path;
            return false;
        }
    }

    const std::uint64_t n = static_cast<std::uint64_t>(head[5]);
    if (bytes.size() != kFixedBytes + n * kEntryBytes) {
        err = "onion file size does not match its entry count: " + path;
        return false;
    }
    std::vector<std::uint32_t> keys;
    std::vector<std::int32_t> tags, rungs;
    std::vector<std::uint64_t> masks;
    TakeArray(bytes, pos, n, keys);
    TakeArray(bytes, pos, n, tags);
    TakeArray(bytes, pos, n, rungs);
    TakeArray(bytes, pos, n * kMaskWords, masks);
    for (std::size_t i = 0; i < keys.size(); ++i) {
        if (keys[i] == kEmptyKey || (i > 0 && keys[i] <= keys[i - 1])) {
            err = "onion file keys not ascending or reserved: " + path;
            return false;
        }
        if (tags[i] != 0 && tags[i] != 1) {
            err = "onion file tag is not 0 or 1: " + path;
            return false;
        }
        if (rungs[i] < 0 || rungs[i] >= ladderN) {
            err = "onion file rung outside the ladder: " + path;
            return false;
        }
    }

    cells_ = cellCount;
    ladderN_ = ladderN;
    for (std::size_t k = 0; k < kLadderFloats; ++k) ladder_[k] = ladder[k];
    for (int k = 0; k < ladderN_; ++k) ladderLog_[k] = std::log10(static_cast<double>(ladder_[k]));
    for (std::size_t k = 0; k < kDomInts; ++k) dom_[k] = dom[k];
    for (std::size_t k = 0; k < kExtraInts; ++k) extra_[k] = extra[k];
    std::copy_n(l2, kMaskWords, l2_);
    modelOk_ = head[7];
    netOk_ = head[8];
    l2All_ = head[10];
    netTau_ = par[4];
    netLevelMargin_ = par[5];

    key_.assign(kTableCapacity, kEmptyKey);
    tag_.assign(kTableCapacity, 0);
    rung_.assign(kTableCapacity, 0);
    mask_.assign(static_cast<std::size_t>(kTableCapacity) * kMaskWords, 0);
    written_.assign(kStoreLimit, 0);
    used_ = 0;
    writtenN_ = 0;
    for (std::size_t i = 0; i < keys.size(); ++i) {
        if (dropLayer1 && tags[i] == 1) continue;
        int slot = HomeSlot(keys[i]);
        while (key_[static_cast<std::size_t>(slot)] != kEmptyKey) slot = (slot + 1) & (kTableCapacity - 1);
        const std::size_t s = static_cast<std::size_t>(slot);
        key_[s] = keys[i];
        tag_[s] = tags[i];
        rung_[s] = rungs[i];
        std::copy_n(masks.data() + i * kMaskWords, kMaskWords, mask_.data() + s * kMaskWords);
        ++used_;
    }
    return true;
}

std::uint32_t OnionTable::ZoneKey(const ViewPose& pose, const OrbitFrame& orbit) const noexcept {
    const int az = std::clamp(static_cast<int>(std::floor(pose.azDeg / kAzStepDeg)), 0, 23);
    const int el = std::clamp(static_cast<int>(std::floor((pose.elDeg + 90.0) / kElStepDeg)), 0, 255);
    const int di = std::clamp(static_cast<int>(std::lround(std::log(pose.distRatio) / kDistLogStep)) + 128, 0, 255);

    // Look bins: the camera's forward against the centre direction f0, its right r0 and up u0 (orbit up).
    const V3 pos = Vec(pose.pos);
    const V3 f = Vec(pose.f);
    const V3 f0 = Unit(Sub(Vec(orbit.lookAt), pos));
    const V3 up = Vec(orbit.up);
    const V3 r0 = Unit(Cross(f0, up));
    const V3 u0 = Cross(r0, f0);
    const double yaw = std::atan2(Dot(f, r0), Dot(f, f0)) * kRadToDeg;
    const double pitch = std::asin(std::clamp(Dot(f, u0), -1.0, 1.0)) * kRadToDeg;
    const int ly = std::clamp(static_cast<int>(std::lround(yaw / kLookStepDeg)) + kLookBin, 0, 15);
    const int lp = std::clamp(static_cast<int>(std::lround(pitch / kLookStepDeg)) + kLookBin, 0, 15);

    return static_cast<std::uint32_t>(az) | (static_cast<std::uint32_t>(el) << 8) | (static_cast<std::uint32_t>(di) << 16) |
           (static_cast<std::uint32_t>(ly) << 24) | (static_cast<std::uint32_t>(lp) << 28);
}

bool OnionTable::InDomain(std::uint32_t zkey) const noexcept {
    const int el = static_cast<int>((zkey >> 8) & 0xFFu);
    const int di = static_cast<int>((zkey >> 16) & 0xFFu);
    const int ly = static_cast<int>((zkey >> 24) & 0xFu);
    const int lp = static_cast<int>((zkey >> 28) & 0xFu);
    return ly == kLookBin && lp == kLookBin && el >= dom_[0] && el <= dom_[1] && di >= dom_[2] && di <= dom_[3];
}

int OnionTable::Find(std::uint32_t zkey) const noexcept {
    int slot = HomeSlot(zkey);
    for (int n = 0; n < kTableCapacity; ++n) {
        const std::uint32_t k = key_[static_cast<std::size_t>(slot)];
        if (k == kEmptyKey) return -1;
        if (k == zkey) return slot;
        slot = (slot + 1) & (kTableCapacity - 1);
    }
    return -1;
}

bool OnionTable::Store(std::uint32_t zkey, int rung, const std::uint64_t* mask) noexcept {
    if (used_ >= kStoreLimit || rung < 0 || rung >= ladderN_) return false;
    int slot = HomeSlot(zkey);
    while (key_[static_cast<std::size_t>(slot)] != kEmptyKey) {
        if (key_[static_cast<std::size_t>(slot)] == zkey) return false;
        slot = (slot + 1) & (kTableCapacity - 1);
    }
    const std::size_t s = static_cast<std::size_t>(slot);
    key_[s] = zkey;
    tag_[s] = 3;
    rung_[s] = rung;
    std::copy_n(mask, kMaskWords, mask_.data() + s * kMaskWords);
    written_[static_cast<std::size_t>(writtenN_)] = static_cast<std::uint16_t>(slot);
    ++writtenN_;
    ++used_;
    return true;
}

void OnionTable::ResetWritten() noexcept {
    for (int i = 0; i < writtenN_; ++i) {
        const std::size_t s = written_[static_cast<std::size_t>(i)];
        key_[s] = kEmptyKey;
        tag_[s] = 0;
        rung_[s] = 0;
    }
    used_ -= writtenN_;
    writtenN_ = 0;
}

int OnionTable::Tag(int slot) const noexcept { return tag_[static_cast<std::size_t>(slot)]; }

int OnionTable::Rung(int slot) const noexcept { return rung_[static_cast<std::size_t>(slot)]; }

const std::uint64_t* OnionTable::Mask(int slot) const noexcept {
    return mask_.data() + static_cast<std::size_t>(slot) * kMaskWords;
}

const std::uint64_t* OnionTable::Layer2Mask() const noexcept { return l2_; }

bool OnionTable::ModelOk() const noexcept { return modelOk_ == 1; }

bool OnionTable::NetOk() const noexcept { return netOk_ == 1; }

bool OnionTable::Layer2All() const noexcept { return l2All_ == 1; }

int OnionTable::Probes() const noexcept { return kProbesAz * kProbesEl * kProbesDist; }

int OnionTable::Extra(int which) const noexcept { return extra_[which]; }

int OnionTable::RungOfNet(float levelPred) const noexcept {
    const double target = static_cast<double>(levelPred) - static_cast<double>(netLevelMargin_);
    int best = 0;
    for (int r = 0; r < ladderN_; ++r) {
        if (ladderLog_[r] <= target) best = r;
    }
    return best;
}

float OnionTable::NetTau() const noexcept { return netTau_; }

float OnionTable::Level(int rung) const noexcept { return ladder_[std::clamp(rung, 0, ladderN_ - 1)]; }

std::size_t OnionTable::Used() const noexcept { return static_cast<std::size_t>(used_); }

std::size_t OnionTable::Bytes() const noexcept { return static_cast<std::size_t>(kTableCapacity) * kEntryBytes; }

ViewPose ProbePose(const OnionTable&, const OrbitFrame& orbit, std::uint32_t zkey, int probe) noexcept {
    const int ia = probe % kProbesAz;
    const int ie = (probe / kProbesAz) % kProbesEl;
    const int id = probe / (kProbesAz * kProbesEl);
    const double az = static_cast<double>(zkey & 0xFFu);
    const double el = static_cast<double>((zkey >> 8) & 0xFFu);
    const double di = static_cast<double>((zkey >> 16) & 0xFFu);

    const double azDeg = (az + ia / 2.0) * kAzStepDeg;          // low, middle, high edge of the azimuth bin
    const double elDeg = (el + ie / 2.0) * kElStepDeg - 90.0;   // low, middle, high edge of the elevation bin
    const double lnDist = (di - 128.0 + id - 0.5) * kDistLogStep;  // low or high edge of the distance bin
    const double a = azDeg * kDegToRad, e = elDeg * kDegToRad;

    const V3 e1 = Vec(orbit.e1), e2 = Vec(orbit.e2), up = Vec(orbit.up), look = Vec(orbit.lookAt);
    const double ca = std::cos(a), sa = std::sin(a), ce = std::cos(e), se = std::sin(e);
    const V3 d{ce * ca * e1.x + ce * sa * e2.x + se * up.x, ce * ca * e1.y + ce * sa * e2.y + se * up.y,
               ce * ca * e1.z + ce * sa * e2.z + se * up.z};  // from the centre to the camera
    const double dist = std::exp(lnDist);
    const V3 pos{look.x + dist * orbit.demoDist * d.x, look.y + dist * orbit.demoDist * d.y,
                 look.z + dist * orbit.demoDist * d.z};
    const V3 f{-d.x, -d.y, -d.z};
    const V3 r = Unit(Cross(f, up));
    const V3 u = Cross(r, f);

    ViewPose p{};
    p.azDeg = azDeg;
    p.elDeg = elDeg;
    p.distRatio = dist;
    p.offAxisDeg = 0.0;
    p.fwd[0] = Dot(f, e1);
    p.fwd[1] = Dot(f, e2);
    p.fwd[2] = Dot(f, up);
    p.pos[0] = pos.x; p.pos[1] = pos.y; p.pos[2] = pos.z;
    p.r[0] = r.x; p.r[1] = r.y; p.r[2] = r.z;
    p.u[0] = u.x; p.u[1] = u.y; p.u[2] = u.z;
    p.f[0] = f.x; p.f[1] = f.y; p.f[2] = f.z;
    return p;
}

void ZoneTrees(const OnionRuntime& rt, const OrbitFrame& orbit, const Cells& cells, std::uint32_t zkey,
               std::uint64_t* mask, float& levelMin) noexcept {
    std::fill_n(mask, kMaskWords, std::uint64_t{0});
    levelMin = std::numeric_limits<float>::infinity();
    // The boosted model reads every cell (all bits set below the cell count); the forest reads none.
    std::uint64_t all[kMaskWords] = {};
    if (rt.model->MaskModel() == 1) {
        for (std::uint32_t c = 0; c < cells.count; ++c) all[c / 64] |= std::uint64_t{1} << (c % 64);
    }
    for (int p = 0; p < kMaxProbes; ++p) {
        const ViewPose pose = ProbePose(rt.table, orbit, zkey, p);
        float f[kViewFeatures];
        ViewFeatures(pose, f);
        std::uint64_t keep[kMaskWords];
        if (rt.model->MaskModel() == 0) {
            rt.model->MaskRf(f, keep);
        } else {
            rt.model->MaskGbt(pose, orbit, cells, f, all, keep);
        }
        for (std::size_t w = 0; w < kMaskWords; ++w) mask[w] |= keep[w];
        levelMin = std::min(levelMin, rt.model->LevelPred(f));
    }
}

void ZoneNet(OnionRuntime& rt, const OrbitFrame& orbit, std::uint32_t zkey, std::uint64_t* mask, float& levelMin) noexcept {
    std::fill_n(mask, kMaskWords, std::uint64_t{0});
    levelMin = std::numeric_limits<float>::infinity();
    const int cells = rt.net->Outputs() - 1;
    const float tau = rt.table.NetTau();
    for (int p = 0; p < kMaxProbes; ++p) {
        const ViewPose pose = ProbePose(rt.table, orbit, zkey, p);
        float f[kViewFeatures];
        ViewFeatures(pose, f);
        rt.net->Forward(f, rt.netOut.data());
        const float* out = rt.netOut.data();
        for (int c = 0; c < cells; ++c) {
            if (out[c] >= tau) mask[static_cast<std::size_t>(c) / 64] |= std::uint64_t{1} << (c % 64);
        }
        levelMin = std::min(levelMin, out[cells]);
    }
}

void OnionDecide(ArmKind kind, OnionRuntime& rt, const Cells& cells, const OrbitFrame& orbit, const ::Camera3D& cam,
                 int forceRoute, Decision& out, OnionInfo& info) noexcept {
    const bool treeArm = kind == ArmKind::Onion || kind == ArmKind::OnionCold || kind == ArmKind::NoLayers;
    const bool netArm = kind == ArmKind::OnionNet;
    const ViewPose pose = MakeViewPose(orbit, cam);
    const std::uint32_t zkey = rt.table.ZoneKey(pose, orbit);
    info = OnionInfo{};
    info.zkey = zkey;
    out.useCells = false;
    out.stopT = kBaseStop;
    out.rung = -1;
    out.hit = 0;
    out.cellsKept = 0;

    // Step 1: outside the domain of the train views the frame is the baseline frame.
    if (!rt.table.InDomain(zkey)) {
        info.route = Route::Outside;
        return;
    }

    // Step 2: a stored entry answers (forced routes 0 and 1 use it only when its tag matches).
    if (forceRoute == -1 || forceRoute == 0 || forceRoute == 1) {
        const int slot = rt.table.Find(zkey);
        if (slot >= 0) {
            const int tag = rt.table.Tag(slot);
            if (forceRoute == -1 || (forceRoute == 0 && tag == 0) || (forceRoute == 1 && tag == 1)) {
                TakeSlot(rt.table, slot, out, info);
                return;
            }
        }
        if (forceRoute != -1) {
            info.route = Route::Outside;
            return;
        }
    }

    // Step 3: a miss with a usable model answers for the zone; the answer is written back (never for forced route 4).
    const bool usableModel = treeArm ? (rt.table.ModelOk() && rt.model != nullptr)
                                     : netArm && rt.table.NetOk() && rt.net != nullptr &&
                                           rt.netOut.size() >= static_cast<std::size_t>(rt.net->Outputs());
    if (usableModel && (forceRoute == -1 || forceRoute == 4)) {
        std::uint64_t mask[kMaskWords];
        float levelMin = 0.0f;
        int rung = 0;
        const auto t0 = std::chrono::steady_clock::now();
        if (treeArm) {
            ZoneTrees(rt, orbit, cells, zkey, mask, levelMin);
            rung = std::max(0, rt.model->RungOf(levelMin) - rt.table.Extra(2));
        } else {
            ZoneNet(rt, orbit, zkey, mask, levelMin);
            rung = std::max(0, rt.table.RungOfNet(levelMin) - rt.table.Extra(3));
        }
        if (forceRoute == -1) {
            const bool stored = rt.table.Used() < static_cast<std::size_t>(kStoreLimit) && rt.table.Store(zkey, rung, mask);
            if (!stored) ++rt.storeFull;
        }
        const auto t1 = std::chrono::steady_clock::now();
        info.modelNs = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(t1 - t0).count());
        std::copy_n(mask, kMaskWords, out.keep);
        out.useCells = true;
        out.cellsKept = PopCount(out.keep);
        out.rung = rung;
        out.stopT = rt.table.Level(rung);
        info.route = Route::Model;
        info.probes = rt.table.Probes();
        return;
    }

    // Step 4: no usable model. The no-layers arm draws the baseline frame; the others use layer 2.
    if (kind == ArmKind::NoLayers) {
        info.route = Route::Outside;
        return;
    }
    if (!rt.table.Layer2All()) {
        std::copy_n(rt.table.Layer2Mask(), kMaskWords, out.keep);
        out.useCells = true;
        out.cellsKept = PopCount(out.keep);
    }
    out.stopT = kBaseStop;
    out.rung = 0;
    out.hit = 0;
    info.route = Route::L2;
}

}  // namespace nosp::features::x231
