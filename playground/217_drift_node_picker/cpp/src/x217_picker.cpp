// x217_picker - idea 217: loaders and the per-frame scorers (see x217_picker.hpp). One thread, no allocation in the scoring
// functions. Mirrors scripts/picker_core.py (gnn_forward, gnn_unpack, node_decision) and scripts/picker_models.py
// (write_forest). This file is compiled with /arch:AVX2 (GnnScoreAvx2 uses AVX2 and FMA intrinsics).
#include "x217_picker.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <immintrin.h>
#include <stdexcept>

namespace nosp::x217 {
namespace {

// Reads a whole binary file into a byte vector (loaders only; never in the timed loop).
std::vector<unsigned char> ReadAll(const std::string& path) {
    std::FILE* fh = std::fopen(path.c_str(), "rb");
    if (!fh) throw std::runtime_error("cannot open " + path);
    std::vector<unsigned char> bytes;
    unsigned char buf[1 << 16];
    std::size_t got = 0;
    while ((got = std::fread(buf, 1, sizeof buf, fh)) > 0) bytes.insert(bytes.end(), buf, buf + got);
    std::fclose(fh);
    return bytes;
}

template <typename T>
void Take(const std::vector<unsigned char>& bytes, std::size_t& pos, std::vector<T>& out, std::size_t count) {
    const std::size_t need = count * sizeof(T);
    if (need / sizeof(T) != count || pos + need > bytes.size()) throw std::runtime_error("short file");
    out.resize(count);
    if (count) std::memcpy(out.data(), bytes.data() + pos, need);
    pos += need;
}

std::size_t BodyCount(std::size_t hidden, std::size_t rounds) {
    return hidden * kFeatures + hidden + rounds * (3 * hidden * hidden + hidden) + hidden + 1;
}

}  // namespace

void CheckForest(const Forest& f) {
    const std::size_t nodes = f.feature.size();
    if (f.mode != kModeMean && f.mode != kModeSum) throw std::runtime_error("bad forest mode");
    if (f.threshold.size() != nodes || f.left.size() != nodes || f.right.size() != nodes || f.value.size() != nodes) {
        throw std::runtime_error("forest arrays differ in length");
    }
    if (f.roots.empty()) throw std::runtime_error("forest has no tree");
    for (const std::int32_t r : f.roots) {
        if (r < 0 || static_cast<std::size_t>(r) >= nodes) throw std::runtime_error("bad forest root");
    }
    for (std::size_t k = 0; k < nodes; ++k) {
        if (f.feature[k] < 0) continue;  // a leaf
        if (static_cast<std::size_t>(f.feature[k]) >= kFeatures) throw std::runtime_error("forest feature id of 12 or more");
        // A child must be a later node: every walk then ends (no cycle, no id outside the arrays).
        for (const std::int32_t c : { f.left[k], f.right[k] }) {
            if (c <= static_cast<std::int32_t>(k) || static_cast<std::size_t>(c) >= nodes) {
                throw std::runtime_error("forest child id out of order");
            }
        }
    }
}

void LoadForest(const std::string& path, Forest& out) {
    const std::vector<unsigned char> bytes = ReadAll(path);
    std::size_t pos = 0;
    std::vector<std::int32_t> header;
    Take(bytes, pos, header, 4);
    if (header[0] != kForestMagic) throw std::runtime_error("not a forest file: " + path);
    if (header[2] <= 0 || header[3] <= 0) throw std::runtime_error("empty forest file: " + path);
    const std::size_t trees = static_cast<std::size_t>(header[2]);
    const std::size_t nodes = static_cast<std::size_t>(header[3]);
    out.mode = header[1];
    Take(bytes, pos, out.roots, trees);
    Take(bytes, pos, out.feature, nodes);
    Take(bytes, pos, out.threshold, nodes);
    Take(bytes, pos, out.left, nodes);
    Take(bytes, pos, out.right, nodes);
    Take(bytes, pos, out.value, nodes);
    if (pos != bytes.size()) throw std::runtime_error("trailing bytes in " + path);
    try {
        CheckForest(out);
    } catch (const std::runtime_error& e) {
        throw std::runtime_error(std::string(e.what()) + " in " + path);
    }
}

float ForestScore(const Forest& f, const float* x) noexcept {
    float sum = 0.0f;
    const std::size_t trees = f.roots.size();
    const std::int32_t* feature = f.feature.data();
    const float* threshold = f.threshold.data();
    const std::int32_t* left = f.left.data();
    const std::int32_t* right = f.right.data();
    for (std::size_t t = 0; t < trees; ++t) {
        std::int32_t n = f.roots[t];
        std::int32_t ft = feature[n];
        while (ft >= 0) {
            n = x[ft] <= threshold[n] ? left[n] : right[n];
            ft = feature[n];
        }
        sum += f.value[static_cast<std::size_t>(n)];
    }
    if (f.mode == kModeMean && trees > 0) return sum / static_cast<float>(trees);
    return sum;
}

void FinishGnn(Gnn& g) {
    const std::size_t hidden = g.hidden;
    const std::size_t rounds = g.rounds;
    if (hidden == 0 || hidden > kMaxHidden) throw std::runtime_error("hidden width outside 1 to 16");
    if (g.body.size() != BodyCount(hidden, rounds)) throw std::runtime_error("graph network body of the wrong size");
    g.features = kFeatures;
    g.off_w_in = 0;
    g.off_b_in = hidden * kFeatures;
    g.off_rounds = g.off_b_in + hidden;
    g.off_w_out = g.off_rounds + rounds * (3 * hidden * hidden + hidden);
    g.off_b_out = g.off_w_out + hidden;
    // The AVX2 copy: columns padded with zeros to a multiple of 8.
    const std::size_t hp = (hidden + 7) / 8 * 8;
    g.padded = hp;
    g.cols.assign((kFeatures + 1 + rounds * (3 * hidden + 1) + 1) * hp, 0.0f);
    const float* body = g.body.data();
    float* dst = g.cols.data();
    for (std::size_t f = 0; f < kFeatures; ++f) {
        for (std::size_t j = 0; j < hidden; ++j) dst[f * hp + j] = body[g.off_w_in + j * kFeatures + f];
    }
    dst += kFeatures * hp;
    for (std::size_t j = 0; j < hidden; ++j) dst[j] = body[g.off_b_in + j];
    dst += hp;
    for (std::size_t r = 0; r < rounds; ++r) {
        const float* src = body + g.off_rounds + r * (3 * hidden * hidden + hidden);
        for (std::size_t m = 0; m < 3; ++m) {  // w_self, w_parent, w_child
            for (std::size_t k = 0; k < hidden; ++k) {
                for (std::size_t j = 0; j < hidden; ++j) dst[k * hp + j] = src[m * hidden * hidden + j * hidden + k];
            }
            dst += hidden * hp;
        }
        for (std::size_t j = 0; j < hidden; ++j) dst[j] = src[3 * hidden * hidden + j];
        dst += hp;
    }
    for (std::size_t j = 0; j < hidden; ++j) dst[j] = body[g.off_w_out + j];
}

void LoadGnn(const std::string& path, Gnn& out) {
    const std::vector<unsigned char> bytes = ReadAll(path);
    std::size_t pos = 0;
    std::vector<std::int32_t> header;
    Take(bytes, pos, header, 4);
    if (header[0] != kGnnMagic) throw std::runtime_error("not a graph network file: " + path);
    if (static_cast<std::size_t>(header[1]) != kFeatures) throw std::runtime_error("graph network width is not 12: " + path);
    if (header[2] <= 0 || static_cast<std::size_t>(header[2]) > kMaxHidden) {
        throw std::runtime_error("hidden width outside 1 to 16: " + path);
    }
    if (header[3] < 0 || header[3] > 8) throw std::runtime_error("round count outside 0 to 8: " + path);
    out.hidden = static_cast<std::size_t>(header[2]);
    out.rounds = static_cast<std::size_t>(header[3]);
    Take(bytes, pos, out.body, BodyCount(out.hidden, out.rounds));
    if (pos != bytes.size()) throw std::runtime_error("trailing bytes in " + path);
    FinishGnn(out);
}

void GnnScore(const Gnn& g, const float* x, float* out) noexcept {
    const std::size_t H = g.hidden;
    const float* body = g.body.data();
    float h[kTopNodes * kMaxHidden];
    float nh[kTopNodes * kMaxHidden];
    float hp[kMaxHidden];
    float hc[kMaxHidden];

    // input layer: h = relu(W_in x + b_in)
    for (std::size_t i = 0; i < kTopNodes; ++i) {
        for (std::size_t j = 0; j < H; ++j) {
            float s = body[g.off_b_in + j];
            for (std::size_t f = 0; f < kFeatures; ++f) s += body[g.off_w_in + j * kFeatures + f] * x[i * kFeatures + f];
            h[i * kMaxHidden + j] = s > 0.0f ? s : 0.0f;
        }
    }

    for (std::size_t r = 0; r < g.rounds; ++r) {
        const float* w_self = body + g.off_rounds + r * (3 * H * H + H);
        const float* w_parent = w_self + H * H;
        const float* w_child = w_parent + H * H;
        const float* b = w_child + H * H;
        for (std::size_t i = 0; i < kTopNodes; ++i) {
            // parent term: zero at the root
            if (i == 0) {
                for (std::size_t k = 0; k < H; ++k) hp[k] = 0.0f;
            } else {
                const std::size_t p = (i - 1) / 2;
                for (std::size_t k = 0; k < H; ++k) hp[k] = h[p * kMaxHidden + k];
            }
            // child term: mean over the children that exist, zero at a leaf
            std::size_t kids = 0;
            for (std::size_t k = 0; k < H; ++k) hc[k] = 0.0f;
            for (std::size_t c = 2 * i + 1; c <= 2 * i + 2 && c < kTopNodes; ++c) {
                ++kids;
                for (std::size_t k = 0; k < H; ++k) hc[k] += h[c * kMaxHidden + k];
            }
            if (kids) {
                for (std::size_t k = 0; k < H; ++k) hc[k] /= static_cast<float>(kids);
            }
            for (std::size_t j = 0; j < H; ++j) {
                float s = b[j];
                for (std::size_t k = 0; k < H; ++k) {
                    s += w_self[j * H + k] * h[i * kMaxHidden + k];
                    s += w_parent[j * H + k] * hp[k];
                    s += w_child[j * H + k] * hc[k];
                }
                nh[i * kMaxHidden + j] = s > 0.0f ? s : 0.0f;
            }
        }
        for (std::size_t i = 0; i < kTopNodes; ++i) {
            for (std::size_t j = 0; j < H; ++j) h[i * kMaxHidden + j] = nh[i * kMaxHidden + j];
        }
    }

    for (std::size_t i = 0; i < kTopNodes; ++i) {
        float s = body[g.off_b_out];
        for (std::size_t j = 0; j < H; ++j) s += body[g.off_w_out + j] * h[i * kMaxHidden + j];
        out[i] = s;
    }
}

void GnnScoreAvx2(const Gnn& g, const float* x, float* out) noexcept {
    // Every matrix is stored by column, so one fused multiply-add updates 8 hidden units at once: acc += column * input.
    const std::size_t H = g.hidden;
    const std::size_t hp = g.padded;             // 8 or 16
    const std::size_t vecs = hp / 8;             // 1 or 2
    const float* cols = g.cols.data();
    const float* w_in = cols;
    const float* b_in = w_in + kFeatures * hp;
    const float* round0 = b_in + hp;
    const std::size_t round_len = (3 * H + 1) * hp;
    const float* w_out = round0 + g.rounds * round_len;
    const __m256 zero = _mm256_setzero_ps();
    const __m256 half = _mm256_set1_ps(0.5f);
    alignas(32) float h[kTopNodes * kMaxHidden];
    alignas(32) float nh[kTopNodes * kMaxHidden];

    for (std::size_t i = 0; i < kTopNodes; ++i) {
        const float* xi = x + i * kFeatures;
        for (std::size_t v = 0; v < vecs; ++v) {
            __m256 acc = _mm256_loadu_ps(b_in + 8 * v);
            for (std::size_t f = 0; f < kFeatures; ++f) {
                acc = _mm256_fmadd_ps(_mm256_loadu_ps(w_in + f * hp + 8 * v), _mm256_broadcast_ss(xi + f), acc);
            }
            _mm256_store_ps(h + i * kMaxHidden + 8 * v, _mm256_max_ps(acc, zero));
        }
    }

    for (std::size_t r = 0; r < g.rounds; ++r) {
        const float* w_self = round0 + r * round_len;
        const float* w_parent = w_self + H * hp;
        const float* w_child = w_parent + H * hp;
        const float* b = w_child + H * hp;
        for (std::size_t i = 0; i < kTopNodes; ++i) {
            const float* hi = h + i * kMaxHidden;
            const float* hpar = i > 0 ? h + ((i - 1) / 2) * kMaxHidden : nullptr;
            const bool inner = 2 * i + 2 < kTopNodes;  // the top is full: an inner node has both children
            alignas(32) float hc[kMaxHidden];
            if (inner) {
                const float* c1 = h + (2 * i + 1) * kMaxHidden;
                const float* c2 = h + (2 * i + 2) * kMaxHidden;
                for (std::size_t v = 0; v < vecs; ++v) {
                    _mm256_store_ps(hc + 8 * v, _mm256_mul_ps(half, _mm256_add_ps(_mm256_load_ps(c1 + 8 * v),
                                                                                  _mm256_load_ps(c2 + 8 * v))));
                }
            }
            for (std::size_t v = 0; v < vecs; ++v) {
                __m256 acc_s = _mm256_loadu_ps(b + 8 * v);
                __m256 acc_p = zero;
                __m256 acc_c = zero;
                for (std::size_t k = 0; k < H; ++k) {
                    acc_s = _mm256_fmadd_ps(_mm256_loadu_ps(w_self + k * hp + 8 * v), _mm256_broadcast_ss(hi + k), acc_s);
                }
                if (hpar != nullptr) {
                    for (std::size_t k = 0; k < H; ++k) {
                        acc_p = _mm256_fmadd_ps(_mm256_loadu_ps(w_parent + k * hp + 8 * v), _mm256_broadcast_ss(hpar + k), acc_p);
                    }
                }
                if (inner) {
                    for (std::size_t k = 0; k < H; ++k) {
                        acc_c = _mm256_fmadd_ps(_mm256_loadu_ps(w_child + k * hp + 8 * v), _mm256_broadcast_ss(hc + k), acc_c);
                    }
                }
                const __m256 sum = _mm256_add_ps(acc_s, _mm256_add_ps(acc_p, acc_c));
                _mm256_store_ps(nh + i * kMaxHidden + 8 * v, _mm256_max_ps(sum, zero));
            }
        }
        std::memcpy(h, nh, sizeof h);
    }

    const float b_out = g.body[g.off_b_out];
    for (std::size_t i = 0; i < kTopNodes; ++i) {
        __m256 acc = zero;
        for (std::size_t v = 0; v < vecs; ++v) {
            acc = _mm256_fmadd_ps(_mm256_loadu_ps(w_out + 8 * v), _mm256_load_ps(h + i * kMaxHidden + 8 * v), acc);
        }
        const __m128 lo = _mm_add_ps(_mm256_castps256_ps128(acc), _mm256_extractf128_ps(acc, 1));
        const __m128 pair = _mm_add_ps(lo, _mm_movehl_ps(lo, lo));
        const __m128 one = _mm_add_ss(pair, _mm_shuffle_ps(pair, pair, 1));
        out[i] = _mm_cvtss_f32(one) + b_out;
    }
}

bool NodeDecision(float area_ratio, float score, float tau, float safety_ratio, float growth_tau, const char** reason) noexcept {
    if (area_ratio > safety_ratio) {
        if (reason) *reason = "safety";
        return true;
    }
    if (!std::isfinite(score)) {
        if (reason) *reason = "fallback_growth";
        return area_ratio > growth_tau;
    }
    if (reason) *reason = "picker";
    return score > tau;
}

}  // namespace nosp::x217
