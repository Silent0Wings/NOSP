// test_camera_quaternion.cpp -- the camera module's two quaternion conventions
// in ONE implementation (orbit-generator-reconciliation `stage2-one-quaternion`).
//
//  goldens                    : bytes captured from the PRE-refactor code (the
//                               four MakePoseRecord copies and
//                               TrajectorySample::FromCamera) are reproduced.
//  basis_vs_legacy_relation   : on 1,000 relaxed orbit directions (|el| < 85 deg),
//                               measure whether q_basis = k (x) q_legacy or
//                               q_basis = q_legacy (x) k with a constant k.
//  quaternion_carries_roll    : two cameras differing only by roll get the SAME
//                               legacy quaternion (the aliasing) and DIFFERENT
//                               basis quaternions.

#include "nosp/camera/CameraPathScript.hpp"
#include "nosp/camera/CameraQuaternion.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/TrajectorySmoother.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

using nosp::camera::BasisQuatFromLookAt;
using nosp::camera::DirectionYawPitchQuat;
using nosp::camera::MakePoseRecordWith;
using nosp::camera::PoseQuatConvention;
using nosp::camera::QuatWXYZ;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

std::uint32_t Bits(float f) {
    std::uint32_t u;
    std::memcpy(&u, &f, 4);
    return u;
}

float FloatFromBits(std::uint32_t u) {
    float f;
    std::memcpy(&f, &u, 4);
    return f;
}

// Zero tolerance for components that are mathematically zero. Camera 4's legacy
// rotW is exactly 0 in theory, but the libm sin/cos residue is toolchain-dependent:
// MSVC and g++ 16.1 give 6.12323426e-17 (0x248D3132), MinGW g++ 14.2 gives
// 6.12303177e-17 (0x248D3000). Bit-exact comparison of such a component is therefore
// meaningless across toolchains. 1e-12 is far above any residue and far below the
// smallest nonzero golden component (about 1.7e-2), so it cannot hide a real
// difference: every nonzero golden component is still compared bit for bit.
constexpr float kZeroTol = 1e-12f;

// One float component. Two values pass when both are mathematically zero
// (|x| <= kZeroTol; the sign of a zero is not compared); otherwise the bit
// patterns must be identical.
bool SameComponent(float got, float expected) {
    if (std::fabs(got) <= kZeroTol && std::fabs(expected) <= kZeroTol) return true;
    return Bits(got) == Bits(expected);
}

// A golden component, given as its captured bit pattern.
bool GoldenMatches(float got, std::uint32_t goldenBits) {
    return SameComponent(got, FloatFromBits(goldenBits));
}

// Whole pose record: position, fov and id bit-exact; the quaternion components
// by SameComponent (zero-valued components by tolerance).
bool SameRecord(const nosp::CameraPoseRecord& a, const nosp::CameraPoseRecord& b) {
    return Bits(a.posX) == Bits(b.posX) && Bits(a.posY) == Bits(b.posY) &&
           Bits(a.posZ) == Bits(b.posZ) && SameComponent(a.rotW, b.rotW) &&
           SameComponent(a.rotX, b.rotX) && SameComponent(a.rotY, b.rotY) &&
           SameComponent(a.rotZ, b.rotZ) && Bits(a.fov) == Bits(b.fov) &&
           a.viewpointId == b.viewpointId;
}

// Captured 2026-10-15 from the pre-refactor code (FromCamera's own QuatFromBasis
// and CameraPathScript's MakePoseRecord), same compiler and flags.
const Camera3D kCams[6] = {
    { { 3.0f, 2.0f, 5.0f }, { 0.0f, 0.0f, 0.0f }, { 0.0f, 1.0f, 0.0f }, 45.0f, 0 },
    { { -4.0f, 1.0f, -2.0f }, { 0.5f, 0.2f, 0.1f }, { 0.0f, 1.0f, 0.0f }, 60.0f, 0 },
    { { 0.0f, 9.0f, 0.001f }, { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, -1.0f }, 30.0f, 0 },
    { { 1.0f, -6.0f, 2.0f }, { 0.0f, 0.0f, 0.0f }, { 0.0f, 1.0f, 0.0f }, 45.0f, 0 },
    { { 7.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.70710678f, 0.70710678f }, 45.0f, 0 },
    { { 2.0f, 3.0f, -8.0f }, { 2.0f, 3.0f, -8.0f }, { 0.0f, 1.0f, 0.0f }, 45.0f, 0 },
};
const std::uint32_t kGolden[6][8] = {
    { 0x3F735A0Au, 0xBE224C12u, 0x3E86CF1Cu, 0x3D33D097u, 0x3EF8D3B0u, 0xBDA5F2DDu, 0xBF5BBCE3u, 0xBE128C6Au },
    { 0x3F09141Cu, 0xBD2F88CDu, 0xBF573D80u, 0xBD89CFCCu, 0x3F792083u, 0xBD9F8224u, 0x3E5D131Cu, 0x3C8D8C1Cu },
    { 0x3F350786u, 0xBF350260u, 0x80000000u, 0x00000000u, 0x3F0001D2u, 0xBEFFFC5Cu, 0xBF0001D2u, 0xBEFFFC5Cu },
    { 0x3F4CA3B8u, 0x3F0E1FC4u, 0x3E413C41u, 0xBE06342Bu, 0x3EDD15C2u, 0x3E998BACu, 0xBF32DC8Cu, 0x3EF87126u },
    { 0x3F273D75u, 0x3E8A8BD4u, 0x3F273D74u, 0x3E8A8BD4u, 0x248D3132u, 0x00000000u, 0x3F800000u, 0x80000000u },
    { 0x3F800000u, 0x00000000u, 0x80000000u, 0x80000000u, 0x3F3504F3u, 0x00000000u, 0xBF3504F3u, 0x00000000u },
};

void TestGoldens() {
    int mismatches = 0;
    for (int i = 0; i < 6; ++i) {
        const auto s = nosp::camera::TrajectorySample::FromCamera(kCams[i]);
        const auto r = nosp::camera::MakePoseRecord(kCams[i], 7u);
        const auto w = MakePoseRecordWith(kCams[i], 7u, PoseQuatConvention::DirectionYawPitch);
        const float got[8] = { s.rotW, s.rotX, s.rotY, s.rotZ, r.rotW, r.rotX, r.rotY, r.rotZ };
        for (int k = 0; k < 8; ++k) {
            if (!GoldenMatches(got[k], kGolden[i][k])) ++mismatches;
        }
        if (!SameRecord(r, w)) ++mismatches;
    }
    CHECK(mismatches == 0);
    std::printf("goldens: FromCamera + legacy MakePoseRecord bytes on 6 cameras (incl. degenerate): "
                "%d mismatches\n", mismatches);
}

QuatWXYZ Mul(const QuatWXYZ& a, const QuatWXYZ& b) {
    return { a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
             a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
             a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
             a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0] };
}
QuatWXYZ Conj(const QuatWXYZ& q) { return { q[0], -q[1], -q[2], -q[3] }; }
QuatWXYZ Canon(QuatWXYZ q) {
    if (q[0] < 0.0f || (q[0] == 0.0f && q[1] < 0.0f)) q = { -q[0], -q[1], -q[2], -q[3] };
    return q;
}
double MaxAbsDiff(const QuatWXYZ& a, const QuatWXYZ& b) {
    double m = 0.0;
    for (int k = 0; k < 4; ++k) m = std::max(m, std::fabs(double(a[k]) - double(b[k])));
    return m;
}

void TestBasisVsLegacyRelation() {
    nosp::camera::OrbitParams op;
    op.count = 1000;
    op.elevMinDeg = -85.0f;
    op.elevMaxDeg = 85.0f;
    const BoundingBox bounds{ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } };
    const auto poses = nosp::camera::OrbitRig::Generate(bounds, op);
    CHECK(poses.size() == 1000);
    // k_L = q_b (x) conj(q_l)   (q_b = k_L (x) q_l)
    // k_R = conj(q_l) (x) q_b   (q_b = q_l (x) k_R)
    QuatWXYZ kL0{};
    QuatWXYZ kR0{};
    double spreadL = 0.0;
    double spreadR = 0.0;
    for (std::size_t i = 0; i < poses.size(); ++i) {
        const auto& c = poses[i].camera;
        const QuatWXYZ ql = DirectionYawPitchQuat(c.position, c.target);
        const QuatWXYZ qb = BasisQuatFromLookAt(c.position, c.target, c.up);
        const QuatWXYZ kL = Canon(Mul(qb, Conj(ql)));
        const QuatWXYZ kR = Canon(Mul(Conj(ql), qb));
        if (i == 0) {
            kL0 = kL;
            kR0 = kR;
        }
        spreadL = std::max(spreadL, MaxAbsDiff(kL, kL0));
        spreadR = std::max(spreadR, MaxAbsDiff(kR, kR0));
    }
    // Third form, q_b = kL (x) conj(q_l) (x) kR, has two unknowns, so test its
    // conjugation invariant instead (a necessary condition): for every pair,
    //   q_b_i (x) conj(q_b_j) = kL (x) [conj(q_l_i) (x) q_l_j] (x) conj(kL),
    // and conjugation preserves the rotation angle, i.e. |w|. The same
    // invariant is computed for the two one-sided forms as a control.
    double invL = 0.0;
    double invR = 0.0;
    double inv3 = 0.0;
    for (std::size_t i = 0; i + 1 < poses.size(); i += 3) {
        const std::size_t j = (i * 7 + 13) % poses.size();
        const auto& ci = poses[i].camera;
        const auto& cj = poses[j].camera;
        const QuatWXYZ li = DirectionYawPitchQuat(ci.position, ci.target);
        const QuatWXYZ lj = DirectionYawPitchQuat(cj.position, cj.target);
        const QuatWXYZ bi = BasisQuatFromLookAt(ci.position, ci.target, ci.up);
        const QuatWXYZ bj = BasisQuatFromLookAt(cj.position, cj.target, cj.up);
        const double wBB = std::fabs(Mul(bi, Conj(bj))[0]);
        const double wBBr = std::fabs(Mul(Conj(bi), bj)[0]);
        invL = std::max(invL, std::fabs(wBB - std::fabs(Mul(li, Conj(lj))[0])));
        invR = std::max(invR, std::fabs(wBBr - std::fabs(Mul(Conj(li), lj)[0])));
        inv3 = std::max(inv3, std::fabs(wBB - std::fabs(Mul(Conj(li), lj)[0])));
    }
    // The angle invariant cannot tell the forms apart (it holds for all three),
    // so SOLVE instead. General form searched: q_b = kL (x) M(q_l) (x) kR, where
    // M flips the signs of a subset of (x, y, z) -- the identity, conj() and the
    // mirror conjugations a reflected yaw convention would need. For each of the
    // 8 patterns: A_ij = q_b_i (x) conj(q_b_j) must equal kL B_ij conj(kL) with
    // B_ij = M(q_l_i) (x) conj(M(q_l_j)); Horn's absolute-orientation quaternion
    // (dominant eigenvector of the 4x4 profile matrix, power iteration on a
    // positive shift) gives kL, then kR_i = conj(M(q_l_i)) (x) conj(kL) (x) q_b_i
    // must be the same for every pose.
    auto applyM = [](const QuatWXYZ& q, int m) -> QuatWXYZ {
        return { q[0], (m & 1) ? -q[1] : q[1], (m & 2) ? -q[2] : q[2], (m & 4) ? -q[3] : q[3] };
    };
    int foundPattern = -1;
    int holdingPatterns = 0;
    QuatWXYZ foundKL{};
    QuatWXYZ foundKR{};
    double bestSpread = 1e9;
    for (int m = 0; m < 8; ++m) {
        double S[3][3] = {};
        for (std::size_t i = 0; i + 1 < poses.size(); i += 3) {
            const std::size_t j = (i * 7 + 13) % poses.size();
            const auto& ci = poses[i].camera;
            const auto& cj = poses[j].camera;
            QuatWXYZ A = Mul(BasisQuatFromLookAt(ci.position, ci.target, ci.up),
                             Conj(BasisQuatFromLookAt(cj.position, cj.target, cj.up)));
            QuatWXYZ B = Mul(applyM(DirectionYawPitchQuat(ci.position, ci.target), m),
                             Conj(applyM(DirectionYawPitchQuat(cj.position, cj.target), m)));
            if (A[0] < 0.0f) A = { -A[0], -A[1], -A[2], -A[3] };
            if (B[0] < 0.0f) B = { -B[0], -B[1], -B[2], -B[3] };
            for (int r = 0; r < 3; ++r)
                for (int c = 0; c < 3; ++c) S[r][c] += double(B[1 + r]) * double(A[1 + c]);
        }
        const double N[4][4] = {
            { S[0][0] + S[1][1] + S[2][2], S[1][2] - S[2][1], S[2][0] - S[0][2], S[0][1] - S[1][0] },
            { S[1][2] - S[2][1], S[0][0] - S[1][1] - S[2][2], S[0][1] + S[1][0], S[2][0] + S[0][2] },
            { S[2][0] - S[0][2], S[0][1] + S[1][0], -S[0][0] + S[1][1] - S[2][2], S[1][2] + S[2][1] },
            { S[0][1] - S[1][0], S[2][0] + S[0][2], S[1][2] + S[2][1], -S[0][0] - S[1][1] + S[2][2] },
        };
        double shift = 0.0;
        for (const auto& row : N) for (const double v : row) shift += std::fabs(v);
        double v4[4] = { 1.0, 0.3, 0.2, 0.1 };
        for (int it = 0; it < 4000; ++it) {
            double nv[4] = {};
            for (int r = 0; r < 4; ++r) {
                nv[r] = shift * v4[r];
                for (int c = 0; c < 4; ++c) nv[r] += N[r][c] * v4[c];
            }
            const double len = std::sqrt(nv[0] * nv[0] + nv[1] * nv[1] + nv[2] * nv[2] + nv[3] * nv[3]);
            for (int r = 0; r < 4; ++r) v4[r] = nv[r] / len;
        }
        const QuatWXYZ kL{ float(v4[0]), float(v4[1]), float(v4[2]), float(v4[3]) };
        QuatWXYZ kR0b{};
        double spread = 0.0;
        for (std::size_t i = 0; i < poses.size(); ++i) {
            const auto& c = poses[i].camera;
            const QuatWXYZ kR = Canon(Mul(Mul(Conj(applyM(DirectionYawPitchQuat(c.position, c.target), m)),
                                              Conj(kL)),
                                          BasisQuatFromLookAt(c.position, c.target, c.up)));
            if (i == 0) kR0b = kR;
            spread = std::max(spread, MaxAbsDiff(kR, kR0b));
        }
        std::printf("  M = flip%s%s%s%s: kR spread %.3e\n", (m & 1) ? " x" : "", (m & 2) ? " y" : "",
                    (m & 4) ? " z" : "", m == 0 ? " none" : "", spread);
        if (spread < 1e-4) ++holdingPatterns;
        if (spread < bestSpread) {
            bestSpread = spread;
            foundPattern = m;
            foundKL = kL;
            foundKR = kR0b;
        }
    }
    const bool leftConst = spreadL < 1e-5;
    const bool rightConst = spreadR < 1e-5;
    if (foundPattern >= 0) {
        std::printf("  best: M = flip mask %d, kL = (%.6f, %.6f, %.6f, %.6f), kR = (%.6f, %.6f, %.6f, "
                    "%.6f), kR spread %.3e\n",
                    foundPattern, double(foundKL[0]), double(foundKL[1]), double(foundKL[2]),
                    double(foundKL[3]), double(foundKR[0]), double(foundKR[1]), double(foundKR[2]),
                    double(foundKR[3]), bestSpread);
    }
    const bool thirdInvariant = holdingPatterns >= 1;
    CHECK(holdingPatterns == 1);
    CHECK(foundPattern == 6); // flip y z

    // Pinned closed form of the measured relation (first measured 2026-10-15):
    // flipping y,z of a quaternion is conjugation by Rx(180), so the relation
    // is the TWO-SIDED constant form the plan did not list:
    //   q_basis = kL (x) q_legacy (x) kR,  kL = Ry(-90) (x) Rx(180),  kR = Rx(180)^-1.
    const float h = 0.70710678f;
    const QuatWXYZ ryM90{ h, 0.0f, -h, 0.0f };
    const QuatWXYZ rx180{ 0.0f, 1.0f, 0.0f, 0.0f };
    const QuatWXYZ kLc = Mul(ryM90, rx180);
    const QuatWXYZ kRc = Conj(rx180);
    double closedGap = 0.0;
    for (const auto& pose : poses) {
        const auto& c = pose.camera;
        const QuatWXYZ pred =
            Canon(Mul(Mul(kLc, DirectionYawPitchQuat(c.position, c.target)), kRc));
        closedGap = std::max(closedGap, MaxAbsDiff(pred, Canon(BasisQuatFromLookAt(c.position, c.target, c.up))));
    }
    CHECK(closedGap < 1e-5);
    std::printf("  pinned: q_basis = [Ry(-90) Rx(180)] q_legacy [Rx(180)]^-1, max gap %.3e over %zu poses\n",
                closedGap, poses.size());
    std::printf("basis_vs_legacy_relation (1000 dirs, |el| <= 85):\n"
                "  q_b = k (x) q_l              : k spread %.3e, angle-invariant gap %.3e\n"
                "  q_b = q_l (x) k              : k spread %.3e, angle-invariant gap %.3e\n"
                "  q_b = kL (x) conj(q_l) (x) kR : angle-invariant gap %.3e\n",
                spreadL, invL, spreadR, invR, inv3);
    CHECK(int(leftConst) + int(rightConst) + int(thirdInvariant) == 1); // exactly one form
    (void)kL0;
    (void)kR0;
}

void TestQuaternionCarriesRoll() {
    // Same position/target, up rolled by 90 degrees about the view axis.
    const Camera3D a{ { 0.0f, 0.0f, 10.0f }, { 0.0f, 0.0f, 0.0f }, { 0.0f, 1.0f, 0.0f }, 45.0f, 0 };
    Camera3D b = a;
    b.up = { 1.0f, 0.0f, 0.0f };
    const auto la = MakePoseRecordWith(a, 0, PoseQuatConvention::DirectionYawPitch);
    const auto lb = MakePoseRecordWith(b, 0, PoseQuatConvention::DirectionYawPitch);
    const auto ba = MakePoseRecordWith(a, 0, PoseQuatConvention::Basis);
    const auto bb = MakePoseRecordWith(b, 0, PoseQuatConvention::Basis);
    const bool legacyAliased = SameRecord(la, lb);
    const bool basisSeparates = !SameRecord(ba, bb);
    CHECK(legacyAliased);  // documents WHY a roll sweep needs the basis convention
    CHECK(basisSeparates);
    CHECK(ba.rotW >= 0.0f && bb.rotW >= 0.0f); // R5: canonical records
    const float n = std::sqrt(bb.rotW * bb.rotW + bb.rotX * bb.rotX + bb.rotY * bb.rotY +
                              bb.rotZ * bb.rotZ);
    CHECK(std::fabs(n - 1.0f) < 1e-6f);
    std::printf("quaternion_carries_roll: legacy aliases a 90-deg roll (%s), basis separates it (%s)\n",
                legacyAliased ? "yes" : "no", basisSeparates ? "yes" : "no");
}

} // namespace

int main() {
    TestGoldens();
    TestBasisVsLegacyRelation();
    TestQuaternionCarriesRoll();
    std::printf("camera_quaternion: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
