// Idea 216: the host side of winner 183's field (idea 179's code, called by path, never copied or edited).
// Only x216_field_host.cpp includes idea 179's x179_field.hpp; it is built with /arch:AVX2 as idea 179's tool is.
// The main file sees this small interface, so its ray maths keeps the plain float code of ideas 182 and 197.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::x216 {

struct FieldInfo {
    std::uint32_t kind = 0, D = 0, K = 0, U = 0;
    float tau = 0.0f, radius = 1.0f, rhoMin = 0.0f, rhoMax = 0.0f;
    float centre[3] = { 0.0f, 0.0f, 0.0f };
    std::uint64_t unitsCrc = 0;
    bool uniformTheta = false;   ///< D is a multiple of 4 and at most 256: theta travels as one uniform array
    bool hostMaths = false;      ///< atlas or one set: the coefficients are closed form on the host (no network)
};

struct FieldHost;   ///< one model file, its scratch and (after SetCpuTable) its decoded table
struct StoredHost;  ///< one stored-mask file (idea 179's nearest-view mask)

/// Reads a model file (.x179f). Throws std::runtime_error on a bad file.
FieldHost* LoadField(const std::string& path);
void FreeField(FieldHost* h) noexcept;
const FieldInfo& InfoOf(const FieldHost* h) noexcept;
std::size_t ThetaSize(const FieldHost* h) noexcept;  ///< 4 + 2 D floats

/// crc32 of float32 centroids (x, y, z per unit): the value a model stores as its units hash.
std::uint32_t CentroidCrc(const float* xyz, std::size_t floats);

/// The table the scoring pass reads: per unit and feature one u32 (cos and sin as two halfs). U x D words.
std::vector<std::uint32_t> HalfTable(const FieldHost* h, const std::vector<float>& xn);
/// Keeps the decoded table for the CPU scorers (the untimed reference and the reported CPU scoring).
void SetCpuTable(FieldHost* h, const std::vector<std::uint32_t>& half);

/// Step 1 of the host maths of one light: view terms, the shell test, and the blend of the nearest anchors.
/// False when the light is outside the trained shells (the field keeps every cell there). No allocation.
bool HostWeights(FieldHost* h, float x, float y, float z) noexcept;
/// Step 2: the 4 + 2 D coefficients of the light of the last HostWeights call, in closed form. No allocation.
void HostCoefficients(FieldHost* h, float* theta) noexcept;
/// Both steps. False (theta untouched) outside the trained shells.
inline bool LightTheta(FieldHost* h, float x, float y, float z, float* theta) noexcept {
    if (!HostWeights(h, x, y, z)) return false;
    HostCoefficients(h, theta);
    return true;
}

/// The CPU scorers on the decoded table (SetCpuTable first): scores of every unit for one theta.
void ScoreCpuScalar(const FieldHost* h, const float* xn, std::size_t units, const float* theta, float* out);
void ScoreCpuAvx2(const FieldHost* h, const float* xn, std::size_t units, const float* theta, float* out);

/// Reads a stored-mask file (.x179m). Throws std::runtime_error on a bad file.
StoredHost* LoadStored(const std::string& path);
void FreeStored(StoredHost* s) noexcept;
std::uint32_t StoredRows(const StoredHost* s) noexcept;
std::uint32_t StoredUnits(const StoredHost* s) noexcept;
std::uint32_t StoredWords(const StoredHost* s) noexcept;
const std::vector<std::uint32_t>& StoredBits(const StoredHost* s) noexcept;  ///< rows x words
/// The row of the stored view nearest to a light position. No allocation.
std::uint32_t NearestStoredRow(const StoredHost* s, float x, float y, float z) noexcept;

}  // namespace nosp::x216
