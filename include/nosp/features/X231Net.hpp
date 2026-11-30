// App copy of winner 231's x231_net.hpp (winning_ideas/231_splat_single_onion_cache/cpp/src, sha256 0dec64a6a48e13d6...): only the include lines and the namespace differ.
// Used by the app features 231 and 232 (Feature232SplatCells.cpp). Do not edit the logic here: the record is the winner's file.
// x231_net - idea 231: the one small network of the onion cache (plan_231 sections 2.D and 3.3).
// One network with a shared body and two outputs: a logit per cell and the stop level (log10). It runs in plain scalar
// C++ on the CPU, where its answer is used. Loading allocates; Forward does not.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features::x231 {

inline constexpr std::int32_t kNetMagic = 2312;
inline constexpr int kNetInputs = 8;

/// One network file (net.bin, plan 3.3): standardised view inputs, two hidden ReLU layers, cell logits and a level.
class Net {
public:
    /// Reads and checks net.bin for a scene of cellCount cells. Returns false and sets err on a wrong magic, version,
    /// cell count, size, a std value not above 0, or a value that is not finite.
    [[nodiscard]] bool Load(const std::string& path, std::uint32_t cellCount, std::string& err);
    /// Forward pass at one view: writes Outputs() floats to out (out[cells] is the level, log10 of the stop level).
    void Forward(const float f[kNetInputs], float* out) const noexcept;
    /// Number of outputs: the cell count plus one.
    [[nodiscard]] int Outputs() const noexcept;
    /// Bytes held by the loaded network (weights, normalisation and scratch).
    [[nodiscard]] std::size_t Bytes() const noexcept;

private:
    int h1_ = 0, h2_ = 0, nOut_ = 0;
    float mean_[kNetInputs] = {}, std_[kNetInputs] = {};
    std::vector<float> w1_, b1_, w2_, b2_, w3_, b3_;
    mutable std::vector<float> s1_, s2_;  // scratch of the two hidden layers, sized at load
};

}  // namespace nosp::features::x231
