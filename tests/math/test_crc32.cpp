// Tests for nosp::math::Crc32 / Crc32Update (include/nosp/math/Crc32.hpp).
//
// The seven CRC-32 (reflected 0xEDB88320) implementations that predate the
// shared utility are reproduced VERBATIM from HEAD in namespace `ref::`, with the
// source file and line cited. Each one is compared bit-exactly against the shared
// utility it now forwards to, on 2000 seeded random buffers of length 0..4096.
//
//  - PoseSerializer::Crc32      (src/camera/PoseSerializer.cpp, HEAD 20-34, 109-115)
//      -> ref::pose::Crc32 vs math::Crc32(span<const uint8_t>)
//  - StructCrc32                (src/spatial/StructureDatasetFile.cpp, HEAD 29-42, 125-131)
//      -> ref::structfile::StructCrc32 vs math::Crc32(span<const uint8_t>)
//  - FlatBvhCrc32               (src/spatial/FlatBvhSerialize.cpp, HEAD 53-66, 198-205)
//      -> ref::flatbvh::FlatBvhCrc32 vs math::Crc32(span<const std::byte>)
//  - EnvelopeCrc32              (src/spatial/DirectionalVisibilityEnvelope.cpp, HEAD 387-394,
//                                file-local)  -> ref::envelope vs math::Crc32(span<const uint8_t>)
//  - Crc32 (ValidityRadiusMap)  (src/neural/ValidityRadiusMap.cpp, HEAD 24-33, file-local)
//      -> ref::validity::Crc32 vs math::Crc32(span<const uint8_t>)
//  - Crc32 (PartitionerGradient)(src/tools/PartitionerGradientMain.cpp, HEAD 128-139, file-local)
//      -> ref::partitioner::Crc32 vs math::Crc32(const void*, size)
//  - spatial::ComputeCRC32      (include/nosp/spatial/DatasetSchema.hpp, HEAD 21-32, INCREMENTAL:
//                                initialCrc is the previous final CRC)
//      -> ref::dataset::ComputeCRC32 vs spatial::ComputeCRC32 (the real header-inline public
//         function), including chained calls.
//
// The file-local originals are not reachable from a test without linking tool and
// engine translation units, so their parity is checked through the shared utility
// they forward to. The public wrappers (PoseSerializer::Crc32, StructCrc32,
// FlatBvhCrc32) are one-line forwarders, and they are not linked here.
//
// Known-answer cases pin the zlib value ("123456789" -> 0xCBF43926) and the empty
// input (-> 0). A compile-time static_assert repeats the check.

#include "nosp/math/Crc32.hpp"
#include "nosp/spatial/DatasetSchema.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <random>
#include <span>
#include <utility>
#include <vector>

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

constexpr int kTrials = 2000;
constexpr std::size_t kMaxLen = 4096;
constexpr std::uint32_t kSeed = 0xC0FFEE32u;

using Bytes = std::vector<std::uint8_t>;

Bytes RandomBytes(std::mt19937& rng) {
    std::uniform_int_distribution<std::size_t> len(0, kMaxLen);
    std::uniform_int_distribution<int> byte(0, 255);
    Bytes b(len(rng));
    for (auto& x : b) {
        x = static_cast<std::uint8_t>(byte(rng));
    }
    return b;
}

// --- Compile-time known answer ----------------------------------------------

constexpr std::array<std::uint8_t, 9> kCheckBytes{ 0x31, 0x32, 0x33, 0x34, 0x35,
                                                   0x36, 0x37, 0x38, 0x39 }; // "123456789"
static_assert(nosp::math::Crc32(std::span<const std::uint8_t>(kCheckBytes)) == 0xCBF43926u,
              "CRC-32 of \"123456789\" must be 0xCBF43926");
static_assert(nosp::math::Crc32(std::span<const std::uint8_t>{}) == 0u,
              "CRC-32 of the empty input must be 0");
static_assert(nosp::math::Crc32(std::span<const std::byte>{}) == 0u,
              "CRC-32 of the empty std::byte input must be 0");

// --- Verbatim reference copies of the seven pre-migration implementations ----

namespace ref {

// src/camera/PoseSerializer.cpp HEAD:20-34 (table) and HEAD:109-115 (body).
// Was PoseSerializer::Crc32; file-local table kCrc32Table.
namespace pose {

constexpr std::array<std::uint32_t, 256> BuildCrc32Table() {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < 256; ++i) {
        std::uint32_t c = i;
        for (int bit = 0; bit < 8; ++bit) {
            c = (c & 1u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        }
        table[i] = c;
    }
    return table;
}

constexpr std::array<std::uint32_t, 256> kCrc32Table = BuildCrc32Table();

std::uint32_t Crc32(std::span<const std::uint8_t> data) {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (std::uint8_t byte : data) {
        crc = kCrc32Table[(crc ^ byte) & 0xFFu] ^ (crc >> 8);
    }
    return ~crc;
}

} // namespace pose

// src/spatial/StructureDatasetFile.cpp HEAD:29-42 (table) and HEAD:125-131 (body).
namespace structfile {

[[nodiscard]] constexpr std::array<std::uint32_t, 256> MakeCrcTable() noexcept {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t n = 0; n < 256; ++n) {
        std::uint32_t c = n;
        for (int k = 0; k < 8; ++k) {
            c = ((c & 1u) != 0u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        }
        table[n] = c;
    }
    return table;
}

constexpr std::array<std::uint32_t, 256> kCrcTable = MakeCrcTable();

std::uint32_t StructCrc32(std::span<const std::uint8_t> bytes) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::uint8_t byte : bytes) {
        crc = kCrcTable[(crc ^ byte) & 0xFFu] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

} // namespace structfile

// src/spatial/FlatBvhSerialize.cpp HEAD:53-66 (table) and HEAD:198-205 (body).
namespace flatbvh {

[[nodiscard]] constexpr std::array<std::uint32_t, 256> MakeCrcTable() noexcept {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < 256; ++i) {
        std::uint32_t c = i;
        for (int bit = 0; bit < 8; ++bit) {
            c = (c & 1u) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        }
        table[i] = c;
    }
    return table;
}

inline constexpr std::array<std::uint32_t, 256> kCrcTable = MakeCrcTable();

std::uint32_t FlatBvhCrc32(std::span<const std::byte> data) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::byte b : data) {
        const auto index = (crc ^ std::to_integer<std::uint32_t>(b)) & 0xFFu;
        crc = kCrcTable[index] ^ (crc >> 8);
    }
    return crc ^ 0xFFFFFFFFu;
}

} // namespace flatbvh

// src/spatial/DirectionalVisibilityEnvelope.cpp HEAD:387-394 (file-local, no table).
namespace envelope {

std::uint32_t EnvelopeCrc32(std::span<const std::uint8_t> data) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::uint8_t b : data) {
        crc ^= b;
        for (int k = 0; k < 8; ++k) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return crc ^ 0xFFFFFFFFu;
}

} // namespace envelope

// src/neural/ValidityRadiusMap.cpp HEAD:24-33 (file-local, no table).
namespace validity {

std::uint32_t Crc32(std::span<const std::uint8_t> bytes) noexcept {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (const std::uint8_t b : bytes) {
        crc ^= b;
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}

} // namespace validity

// src/tools/PartitionerGradientMain.cpp HEAD:128-139 (file-local, no table).
namespace partitioner {

[[nodiscard]] std::uint32_t Crc32(const void* data, std::size_t size) {
    const auto* bytes = static_cast<const unsigned char*>(data);
    std::uint32_t crc = 0xFFFFFFFFu;
    for (std::size_t i = 0; i < size; ++i) {
        crc ^= bytes[i];
        for (int bit = 0; bit < 8; ++bit) {
            const std::uint32_t mask = (crc & 1u) ? 0xEDB88320u : 0u;
            crc = (crc >> 1) ^ mask;
        }
    }
    return ~crc;
}

} // namespace partitioner

// include/nosp/spatial/DatasetSchema.hpp HEAD:21-32 (inline, INCREMENTAL).
namespace dataset {

/// IEEE 802.3 CRC32 calculation matching Python zlib.crc32.
inline std::uint32_t ComputeCRC32(const void* data, std::size_t size, std::uint32_t initialCrc = 0) {
    std::uint32_t crc = ~initialCrc;
    const auto* p = static_cast<const std::uint8_t*>(data);
    for (std::size_t i = 0; i < size; ++i) {
        crc ^= p[i];
        for (int k = 0; k < 8; ++k) {
            crc = (crc >> 1) ^ (0xEDB88320u * (crc & 1));
        }
    }
    return ~crc;
}

} // namespace dataset

} // namespace ref

// --- Known answers -----------------------------------------------------------

void TestKnownAnswers() {
    const char kCheckStr[] = "123456789";
    CHECK(nosp::math::Crc32(kCheckStr, 9) == 0xCBF43926u);
    CHECK(nosp::math::Crc32(std::span<const std::uint8_t>(kCheckBytes)) == 0xCBF43926u);
    CHECK(nosp::math::Crc32(nullptr, 0) == 0u);
    CHECK(nosp::math::Crc32(std::span<const std::uint8_t>{}) == 0u);
    CHECK(nosp::spatial::ComputeCRC32(kCheckStr, 9) == 0xCBF43926u);
    CHECK(nosp::spatial::ComputeCRC32(nullptr, 0) == 0u);
    // Raw-state form: start 0xFFFFFFFF, finalize with complement.
    CHECK((nosp::math::Crc32Update(0xFFFFFFFFu, kCheckStr, 9) ^ 0xFFFFFFFFu) == 0xCBF43926u);
    // Raw-state form with no bytes is the identity.
    CHECK(nosp::math::Crc32Update(0x12345678u, nullptr, 0) == 0x12345678u);
}

// --- Parity against the seven pre-migration implementations ------------------

void TestPoseParity() {
    std::mt19937 rng(kSeed + 1);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const std::span<const std::uint8_t> s(b);
        const std::uint32_t expected = ref::pose::Crc32(s);
        CHECK(nosp::math::Crc32(s) == expected);
        CHECK(nosp::math::Crc32(b.data(), b.size()) == expected);
    }
}

void TestStructFileParity() {
    std::mt19937 rng(kSeed + 2);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const std::span<const std::uint8_t> s(b);
        CHECK(nosp::math::Crc32(s) == ref::structfile::StructCrc32(s));
    }
}

void TestFlatBvhParity() {
    std::mt19937 rng(kSeed + 3);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const std::span<const std::byte> s(reinterpret_cast<const std::byte*>(b.data()), b.size());
        CHECK(nosp::math::Crc32(s) == ref::flatbvh::FlatBvhCrc32(s));
    }
}

void TestEnvelopeParity() {
    std::mt19937 rng(kSeed + 4);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const std::span<const std::uint8_t> s(b);
        CHECK(nosp::math::Crc32(s) == ref::envelope::EnvelopeCrc32(s));
    }
}

void TestValidityParity() {
    std::mt19937 rng(kSeed + 5);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const std::span<const std::uint8_t> s(b);
        CHECK(nosp::math::Crc32(s) == ref::validity::Crc32(s));
    }
}

void TestPartitionerParity() {
    std::mt19937 rng(kSeed + 6);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        CHECK(nosp::math::Crc32(b.data(), b.size()) == ref::partitioner::Crc32(b.data(), b.size()));
    }
}

// spatial::ComputeCRC32 is incremental: initialCrc is the previous final CRC.
// Checks the single-call form with a nonzero seed, and the chained form over a
// random split, against the verbatim old body and against the one-shot result.
void TestComputeCrc32Parity() {
    std::mt19937 rng(kSeed + 7);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const auto seed = static_cast<std::uint32_t>(rng());
        const std::size_t n = b.size();

        CHECK(nosp::spatial::ComputeCRC32(b.data(), n, seed) == ref::dataset::ComputeCRC32(b.data(), n, seed));
        CHECK(nosp::spatial::ComputeCRC32(b.data(), n) == ref::dataset::ComputeCRC32(b.data(), n));

        std::uniform_int_distribution<std::size_t> cutDist(0, n);
        const std::size_t cut = cutDist(rng);
        const std::uint32_t refFirst = ref::dataset::ComputeCRC32(b.data(), cut, seed);
        const std::uint32_t refChained = ref::dataset::ComputeCRC32(b.data() + cut, n - cut, refFirst);
        const std::uint32_t newFirst = nosp::spatial::ComputeCRC32(b.data(), cut, seed);
        const std::uint32_t newChained = nosp::spatial::ComputeCRC32(b.data() + cut, n - cut, newFirst);
        CHECK(newFirst == refFirst);
        CHECK(newChained == refChained);
        CHECK(newChained == nosp::spatial::ComputeCRC32(b.data(), n, seed));
    }
}

// --- Crc32Update chunking invariance -----------------------------------------

// Random two-cut split, mixing the span, pointer and std::byte overloads.
void TestCrc32UpdateChunking() {
    std::mt19937 rng(kSeed + 8);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const std::size_t n = b.size();
        const std::uint32_t whole = nosp::math::Crc32(std::span<const std::uint8_t>(b));
        CHECK((nosp::math::Crc32Update(0xFFFFFFFFu, std::span<const std::uint8_t>(b)) ^ 0xFFFFFFFFu) == whole);

        std::uniform_int_distribution<std::size_t> cutDist(0, n);
        std::size_t c1 = cutDist(rng);
        std::size_t c2 = cutDist(rng);
        if (c2 < c1) {
            std::swap(c1, c2);
        }

        const auto* raw = reinterpret_cast<const std::byte*>(b.data());
        std::uint32_t state = nosp::math::Crc32Update(0xFFFFFFFFu, std::span<const std::uint8_t>(b).first(c1));
        state = nosp::math::Crc32Update(state, b.data() + c1, c2 - c1);
        state = nosp::math::Crc32Update(state, std::span<const std::byte>(raw + c2, n - c2));
        CHECK((state ^ 0xFFFFFFFFu) == whole);
    }
}

// Every split point of every buffer up to 64 bytes.
void TestCrc32UpdateAllSplits() {
    std::mt19937 rng(kSeed + 9);
    for (std::size_t n = 0; n <= 64; ++n) {
        Bytes b(n);
        for (auto& x : b) {
            x = static_cast<std::uint8_t>(rng() & 0xFFu);
        }
        const std::uint32_t whole = nosp::math::Crc32(std::span<const std::uint8_t>(b));
        for (std::size_t cut = 0; cut <= n; ++cut) {
            std::uint32_t s = nosp::math::Crc32Update(0xFFFFFFFFu, b.data(), cut);
            s = nosp::math::Crc32Update(s, b.data() + cut, n - cut);
            CHECK((s ^ 0xFFFFFFFFu) == whole);
        }
    }
}

// The three Crc32Update overloads agree on identical bytes.
void TestCrc32UpdateOverloadsAgree() {
    std::mt19937 rng(kSeed + 10);
    for (int t = 0; t < kTrials; ++t) {
        const Bytes b = RandomBytes(rng);
        const std::span<const std::uint8_t> s8(b);
        const std::span<const std::byte> sb(reinterpret_cast<const std::byte*>(b.data()), b.size());
        const auto state = static_cast<std::uint32_t>(rng());
        const std::uint32_t viaSpan = nosp::math::Crc32Update(state, s8);
        CHECK(nosp::math::Crc32Update(state, sb) == viaSpan);
        CHECK(nosp::math::Crc32Update(state, b.data(), b.size()) == viaSpan);
    }
}

} // namespace

int main() {
    TestKnownAnswers();
    TestPoseParity();
    TestStructFileParity();
    TestFlatBvhParity();
    TestEnvelopeParity();
    TestValidityParity();
    TestPartitionerParity();
    TestComputeCrc32Parity();
    TestCrc32UpdateChunking();
    TestCrc32UpdateAllSplits();
    TestCrc32UpdateOverloadsAgree();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
