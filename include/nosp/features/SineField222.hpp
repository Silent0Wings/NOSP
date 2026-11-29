// Idea 222 (the small sine field: idea 218's 2 x 32 sine network in winner 183's frame) as a runnable part of the scene
// features. This file is the core: it reads the network file, checks it, and gives the flat GPU layout, the CPU reference
// and the GLSL source of the scoring pass. It needs no window and no GPU; the feature (Feature222SineField.cpp) and
// CurvedField179 use it.
//
// The file is idea 218's "X218SIN2" version 2 model (playground/218_sine_field_timed/scripts/export_sine.py writes it,
// read only). The recorded files the app reads are the seed 1337 models of the two statues in winner 183's app features:
// playground/_output/218_sine_field_timed/full/08_export_small/models/<mesh>_seed1337.sine.x218 (5448 bytes each).
//
// The network (idea 204's form, two hidden layers of H units, H = 32 here, sine activation, one linear output):
//   inputs   x~ (3, the unit's normalised centroid), omega (3, the camera direction), rho - ln 6 (1)
//   layer 1  h1_j = sin(w0 (W0_j . inputs + b0_j))
//   layer 2  h2_j = sin(w0 (W1_j . h1 + B1_j))
//   output   o    = W2 . h2 + B2
//   field    f    = a (omega . x~) + b0 - o        drawn when f >= tau
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features {

/// One sine network file as read: the header's numbers and the float32 arrays (W0 H x 7, B0 H, W1 H x H, B1 H, W2 H, B2 1).
struct SineFile222 {
    std::string path;                   ///< the file it was read from
    std::uint32_t hidden = 0;           ///< H, the width of the two hidden layers (32 or 64)
    std::uint32_t units = 0;            ///< the number of cells the network was trained for
    std::uint32_t unitsCrc = 0;         ///< crc32 of the cell centres as float32 (checked by the caller against its own mesh)
    float w0 = 0.0f, tau = 0.0f, a = 0.0f, b0 = 0.0f; ///< the sine frequency, the threshold, the planar scalars a and b0
    float rhoMin = 0.0f, rhoMax = 0.0f; ///< the trained range of the log distance (in radii)
    float centre[3] = { 0.0f, 0.0f, 0.0f }; ///< the frame's centre the network was trained for
    float radius = 1.0f;               ///< the frame's radius the network was trained for
    std::vector<float> W0, B0, W1, B1, W2; ///< the layers, row-major (out x in); W0 is H x 7
    float B2 = 0.0f;                    ///< the output bias
};

/// The size of a file of width \p hidden in bytes (the 68-byte header and the 4-byte floats): 5448 for width 32.
[[nodiscard]] std::size_t SineFileBytes222(std::uint32_t hidden) noexcept;

/// Reads and checks a sine network file: magic, version 2, width 32 or 64, 7 inputs, exact size, finite values, a
/// non-empty distance range and a positive radius. False with \p error (the reason, with the path) on any fault.
[[nodiscard]] bool ReadSineField222(const std::string& path, SineFile222& out, std::string& error);

/// False with \p error when the network was trained for other units or another frame than the given ones (the caller's
/// mesh: its unit count, its frame centre and radius; the centroid hash is the caller's, as it holds the centroids).
[[nodiscard]] bool SineMatchesFrame222(const SineFile222& f, std::uint32_t units, const float centre[3], float radius,
                                       std::string& error);

/// The flat GPU copy for the scoring pass: vec4 floats in sine_score.comp's order (Wx, W1 rows, b1, W2, b2), 4 * vec4s floats.
[[nodiscard]] std::vector<float> SineGpuNet222(const SineFile222& f);

/// The number of vec4 of the GPU copy of a width (305 for 32, 1121 for 64).
[[nodiscard]] std::size_t SineGpuVec4Count222(std::uint32_t hidden) noexcept;

/// The host part of a camera's layer 1: c_j = B0_j + W0_j[3:7] . [omega, rho - ln 6] as float, H values into \p c (the uniform
/// array of the scoring pass).
void SineCameraPart222(const SineFile222& f, const double omega[3], double rho, float* c) noexcept;

/// The CPU reference: f (the field of idea 204, planar term included) at one unit centroid \p xn, camera direction \p omega
/// and log distance \p rho, in double, from the file's plain arrays.
[[nodiscard]] double SineEvaluate222(const SineFile222& f, const float xn[3], const double omega[3], double rho) noexcept;

/// The same f read from the flat GPU copy \p net with the shader's indexing (the camera part is the host's, as on the GPU).
/// The self-check compares the two: a packing fault in SineGpuNet222 shows here.
[[nodiscard]] double SineEvaluateGpuLayout222(const SineFile222& f, const std::vector<float>& net, const float xn[3],
                                              const double omega[3], double rho) noexcept;

/// The load-time self-check: at three probe points (the trained range's ends and middle) the GPU-layout value must equal
/// the reference value. False with \p error when they differ. The file holds no test vector, so this checks the layout only.
[[nodiscard]] bool SineSelfCheck222(const SineFile222& f, std::string& error);

/// The GLSL of the scoring pass: the arithmetic of playground/218_sine_field_timed/cpp/shaders/sine_score.comp, as a compute
/// shader (one thread per unit, its thread index instead of gl_VertexID) with a counts buffer like score.comp. The caller
/// inserts "#define HIDDEN 32" (or 64) after the #version line, and sets its uniforms and buffers as the shader declares them.
[[nodiscard]] const char* SineScoreShader222() noexcept;

} // namespace nosp::features
