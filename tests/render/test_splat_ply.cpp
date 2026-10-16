// Tests for nosp::render::ParseSplatPly / LoadSplatPly (plan
// plan_gaussian_splat_view_culling.md Stage 4 Item 1). PLY byte strings are
// built in memory. Self-contained harness.

#include "nosp/render/SplatPly.hpp"

#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <limits>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::render;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, tol)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double _va = (a), _vb = (b);                                           \
        if (std::abs(_va - _vb) > (tol)) {                                           \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

constexpr double kTol = 1e-5;

/// Standard 3DGS per-vertex properties before the SH rest block.
std::vector<std::string> BaseProps() {
    return { "x", "y", "z", "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3",
             "opacity", "f_dc_0", "f_dc_1", "f_dc_2" };
}

std::vector<std::string> RestProps(std::size_t count) {
    std::vector<std::string> out;
    for (std::size_t k = 0; k < count; ++k) {
        out.push_back("f_rest_" + std::to_string(k));
    }
    return out;
}

/// Header lines (without end_header) for one vertex element holding `props`.
std::vector<std::string> PlyLines(const std::vector<std::string>& props, std::size_t vertexCount,
                                  const std::string& format = "format binary_little_endian 1.0") {
    std::vector<std::string> lines = { "ply", format, "comment test",
                                       "element vertex " + std::to_string(vertexCount) };
    for (const std::string& p : props) {
        lines.push_back("property float " + p);
    }
    return lines;
}

std::string JoinHeader(const std::vector<std::string>& lines, const std::string& eol = "\n") {
    std::string s;
    for (const std::string& l : lines) {
        s += l;
        s += eol;
    }
    s += "end_header";
    s += eol;
    return s;
}

void AppendFloats(std::string& bytes, const std::vector<float>& values) {
    for (float v : values) {
        char b[4];
        std::memcpy(b, &v, 4);
        bytes.append(b, 4);
    }
}

/// Degree-0 file: props are the 14 base ones; `values` is row-major, 14 per splat.
std::string MakeDegree0Ply(std::size_t vertexCount, const std::vector<float>& values,
                           const std::string& eol = "\n") {
    std::string s = JoinHeader(PlyLines(BaseProps(), vertexCount), eol);
    AppendFloats(s, values);
    return s;
}

/// Degree 1/2/3 file. Base fields are simple; f_rest file index f = c * nb + k
/// holds the distinct value 1000*c + k + 0.1*i.
std::string MakeShPly(std::size_t degree, std::size_t vertexCount) {
    const std::size_t nb = degree == 1 ? 3 : (degree == 2 ? 8 : 15);
    auto props = BaseProps();
    const auto rest = RestProps(3 * nb);
    props.insert(props.end(), rest.begin(), rest.end());

    std::vector<float> values;
    for (std::size_t i = 0; i < vertexCount; ++i) {
        const float fi = static_cast<float>(i);
        // x, y, z, scale x3, rot (w=1), opacity, f_dc x3
        const std::vector<float> base = { fi, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
                                          1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f };
        values.insert(values.end(), base.begin(), base.end());
        for (std::size_t f = 0; f < 3 * nb; ++f) {
            const std::size_t c = f / nb;
            const std::size_t k = f % nb;
            values.push_back(1000.0f * static_cast<float>(c) + static_cast<float>(k) + 0.1f * fi);
        }
    }
    std::string s = JoinHeader(PlyLines(props, vertexCount));
    AppendFloats(s, values);
    return s;
}

bool Contains(const std::string& haystack, const char* needle) {
    return haystack.find(needle) != std::string::npos;
}

/// Expects a refusal whose message mentions `mustContain`.
void ExpectRefused(const char* label, const std::string& bytes, const char* mustContain) {
    const SplatLoadResult r = ParseSplatPly(bytes);
    if (r.Ok()) {
        std::fprintf(stderr, "FAIL: %s was accepted\n", label);
    }
    CHECK(!r.Ok());
    CHECK(!r.error.empty());
    CHECK(Contains(r.error, mustContain));
    if (!Contains(r.error, mustContain)) {
        std::fprintf(stderr, "  %s -> error: %s\n", label, r.error.c_str());
    }
}

// Test 1: degree 0, known values, activations and quaternion order.
void TestDegree0KnownValues() {
    const std::vector<float> v = {
        // x  y    z    s0                 s1                 s2                 w  x  y  z  op  dc0  dc1  dc2
        1.0f, 2.0f, 3.0f, std::log(0.5f), std::log(0.25f), std::log(2.0f), 2.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, -1.0f,
        -1.0f, 0.0f, 0.5f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 3.0f, 0.0f, 2.0f, 2.0f, 2.0f, 2.0f,
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f, 1.0f, 0.0f, -10.0f, 0.0f, 0.1f,
    };
    const SplatLoadResult r = ParseSplatPly(MakeDegree0Ply(3, v));
    if (!r.Ok()) {
        std::fprintf(stderr, "unexpected error: %s\n", r.error.c_str());
    }
    CHECK(r.Ok());
    CHECK(r.cloud.Size() == 3);
    CHECK(r.shDegree == 0);
    CHECK(r.shRest.empty());
    CHECK(r.repairedQuats == 0);
    CHECK(r.bytesPerSplat == 56);
    if (r.cloud.Size() != 3) {
        return;
    }

    // Means.
    CHECK_NEAR(r.cloud.mean[0].x, 1.0, kTol);
    CHECK_NEAR(r.cloud.mean[0].y, 2.0, kTol);
    CHECK_NEAR(r.cloud.mean[0].z, 3.0, kTol);
    CHECK_NEAR(r.cloud.mean[1].x, -1.0, kTol);
    CHECK_NEAR(r.cloud.mean[1].z, 0.5, kTol);

    // Scales are exp-activated.
    CHECK_NEAR(r.cloud.scale[0].x, 0.5, kTol);
    CHECK_NEAR(r.cloud.scale[0].y, 0.25, kTol);
    CHECK_NEAR(r.cloud.scale[0].z, 2.0, kTol);
    CHECK_NEAR(r.cloud.scale[1].x, 1.0, kTol);
    CHECK_NEAR(r.cloud.scale[1].z, 1.0, kTol);

    // Opacity is sigmoid-activated.
    CHECK_NEAR(r.cloud.opacity[0], 0.5, kTol);
    CHECK_NEAR(r.cloud.opacity[1], 1.0 / (1.0 + std::exp(-2.0)), kTol);

    // Quaternions: file (w, x, y, z) -> raylib (x, y, z, w), normalised.
    CHECK_NEAR(r.cloud.rotation[0].x, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[0].y, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[0].z, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[0].w, 1.0, kTol);
    CHECK_NEAR(r.cloud.rotation[1].x, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[1].y, 1.0, kTol);
    CHECK_NEAR(r.cloud.rotation[1].z, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[1].w, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[2].x, 0.5, kTol);
    CHECK_NEAR(r.cloud.rotation[2].y, 0.5, kTol);
    CHECK_NEAR(r.cloud.rotation[2].z, 0.5, kTol);
    CHECK_NEAR(r.cloud.rotation[2].w, 0.5, kTol);

    // DC colour: clamp(0.5 + C0 * f_dc, 0, 1).
    const double c0 = kShC0;
    CHECK_NEAR(r.cloud.rgb[0].x, 0.5, kTol);
    CHECK_NEAR(r.cloud.rgb[0].y, 0.5 + c0, kTol);
    CHECK_NEAR(r.cloud.rgb[0].z, 0.5 - c0, kTol);
    CHECK_NEAR(r.cloud.rgb[1].x, 1.0, kTol);
    CHECK_NEAR(r.cloud.rgb[1].y, 1.0, kTol);
    CHECK_NEAR(r.cloud.rgb[1].z, 1.0, kTol);
    CHECK_NEAR(r.cloud.rgb[2].x, 0.0, kTol);
    CHECK_NEAR(r.cloud.rgb[2].y, 0.5, kTol);
    CHECK_NEAR(r.cloud.rgb[2].z, 0.5 + 0.1 * c0, kTol);
}

// Test 2: channel-major file order is reordered to interleaved per-basis RGB.
void TestShReorderDegrees() {
    const std::size_t degrees[3] = { 1, 2, 3 };
    const std::size_t bases[3] = { 3, 8, 15 };
    const std::size_t n = 2;
    for (std::size_t d = 0; d < 3; ++d) {
        const std::size_t degree = degrees[d];
        const std::size_t nb = bases[d];
        const SplatLoadResult r = ParseSplatPly(MakeShPly(degree, n));
        if (!r.Ok()) {
            std::fprintf(stderr, "unexpected error (degree %zu): %s\n", degree, r.error.c_str());
        }
        CHECK(r.Ok());
        CHECK(r.shDegree == static_cast<int>(degree));
        CHECK(r.shRest.size() == n * nb * 3);
        CHECK(r.cloud.Size() == n);
        if (!r.Ok() || r.shRest.size() != n * nb * 3) {
            continue;
        }
        for (std::size_t i = 0; i < n; ++i) {
            for (std::size_t k = 0; k < nb; ++k) {
                for (std::size_t c = 0; c < 3; ++c) {
                    const double expected = 1000.0 * static_cast<double>(c) +
                                            static_cast<double>(k) + 0.1 * static_cast<double>(i);
                    CHECK_NEAR(r.shRest[(i * nb + k) * 3 + c], expected, 1e-2);
                }
            }
        }
    }
}

// Test 3: refusals, each with a named error.
void TestRefusals() {
    // ascii format.
    ExpectRefused("ascii", JoinHeader(PlyLines(BaseProps(), 1, "format ascii 1.0")),
                  "unsupported format: ascii");

    // binary_big_endian format.
    {
        std::string s = JoinHeader(PlyLines(BaseProps(), 1, "format binary_big_endian 1.0"));
        AppendFloats(s, std::vector<float>(14, 0.0f));
        ExpectRefused("binary_big_endian", s, "unsupported format: binary_big_endian");
    }

    // A double property.
    {
        auto lines = PlyLines(BaseProps(), 1);
        lines[4] = "property double x";
        std::string s = JoinHeader(lines);
        AppendFloats(s, std::vector<float>(14, 0.0f));
        ExpectRefused("double property", s, "double");
    }

    // A list property.
    {
        auto lines = PlyLines(BaseProps(), 1);
        lines.insert(lines.begin() + 4, "property list uchar int vertex_indices");
        std::string s = JoinHeader(lines);
        AppendFloats(s, std::vector<float>(14, 0.0f));
        ExpectRefused("list property", s, "list");
    }

    // A second element.
    {
        auto lines = PlyLines(BaseProps(), 1);
        lines.push_back("element face 0");
        std::string s = JoinHeader(lines);
        AppendFloats(s, std::vector<float>(14, 0.0f));
        ExpectRefused("second element", s, "element");
    }

    // Missing opacity.
    {
        std::vector<std::string> props = BaseProps();
        props.erase(props.begin() + 10); // "opacity"
        std::string s = JoinHeader(PlyLines(props, 1));
        AppendFloats(s, std::vector<float>(13, 0.0f));
        ExpectRefused("missing opacity", s, "opacity");
    }

    // f_rest count 10 (not 0, 9, 24 or 45).
    {
        auto props = BaseProps();
        const auto rest = RestProps(10);
        props.insert(props.end(), rest.begin(), rest.end());
        std::string s = JoinHeader(PlyLines(props, 1));
        AppendFloats(s, std::vector<float>(24, 0.0f));
        ExpectRefused("f_rest count 10", s, "f_rest");
    }

    // Truncated payload: 3 splats, last float cut by 4 bytes.
    {
        std::vector<float> v(3 * 14, 0.5f);
        std::string s = MakeDegree0Ply(3, v);
        s.resize(s.size() - 4);
        ExpectRefused("truncated payload", s, "truncated");
    }
}

// Test 4: a NaN quaternion becomes identity and is counted.
void TestNanQuaternionRepaired() {
    const float nan = std::numeric_limits<float>::quiet_NaN();
    const std::vector<float> v = {
        // x y z  s0 s1 s2  w   x   y   z   op  dc0 dc1 dc2
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, nan, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
        1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
    };
    const SplatLoadResult r = ParseSplatPly(MakeDegree0Ply(2, v));
    CHECK(r.Ok());
    CHECK(r.repairedQuats == 1);
    if (r.cloud.Size() != 2) {
        return;
    }
    CHECK_NEAR(r.cloud.rotation[0].x, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[0].y, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[0].z, 0.0, kTol);
    CHECK_NEAR(r.cloud.rotation[0].w, 1.0, kTol);
    CHECK_NEAR(r.cloud.rotation[1].w, 1.0, kTol);
}

// Test 5: CRLF line endings in the header are accepted.
void TestCrlfHeader() {
    const std::vector<float> v = {
        1.0f, 2.0f, 3.0f, 0.0f, 0.0f, 0.0f, 2.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
    };
    const SplatLoadResult r = ParseSplatPly(MakeDegree0Ply(1, v, "\r\n"));
    CHECK(r.Ok());
    CHECK(r.cloud.Size() == 1);
    if (r.cloud.Size() != 1) {
        return;
    }
    CHECK_NEAR(r.cloud.mean[0].x, 1.0, kTol);
    CHECK_NEAR(r.cloud.mean[0].y, 2.0, kTol);
    CHECK_NEAR(r.cloud.mean[0].z, 3.0, kTol);
    CHECK_NEAR(r.cloud.rotation[0].w, 1.0, kTol);
}

// Test 6: a nonexistent path is an error result, never a throw.
void TestLoadMissingFile() {
    const SplatLoadResult r = LoadSplatPly("this_file_does_not_exist_splat_ply_test.ply");
    CHECK(!r.Ok());
    CHECK(!r.error.empty());
    CHECK(Contains(r.error, "cannot open"));
}

// Test 7: in-memory footprint per splat for each degree.
void TestBytesPerSplat() {
    CHECK(ParseSplatPly(MakeShPly(1, 1)).bytesPerSplat == 92);
    CHECK(ParseSplatPly(MakeShPly(2, 1)).bytesPerSplat == 152);
    CHECK(ParseSplatPly(MakeShPly(3, 1)).bytesPerSplat == 236);
    CHECK(ParseSplatPly(MakeDegree0Ply(1, std::vector<float>(14, 0.0f))).bytesPerSplat == 56);
}

} // namespace

int main() {
    TestDegree0KnownValues();
    TestShReorderDegrees();
    TestRefusals();
    TestNanQuaternionRepaired();
    TestCrlfHeader();
    TestLoadMissingFile();
    TestBytesPerSplat();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    return g_failures == 0 ? 0 : 1;
}
