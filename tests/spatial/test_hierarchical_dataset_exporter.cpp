// Tests for nosp::spatial::HierarchicalDatasetFile — sub-task
// `hierarchical-dataset-exporter` of `hierarchical-split-recursion`,
// plan_hierarchical_split_recursion.md §6 rows 9-11 (round-trip,
// byte-determinism, CRC/size/version rejection) plus structural-validation
// cases proven AFTER a correct CRC (the header's documented validation
// order: magic -> version -> recordSize -> candidateCount -> size -> CRC ->
// structure).
//
// Harness style: tests/spatial/test_mesh_splitter.cpp (self-contained
// CHECK macro, own main, no raylib function calls). Trees are hand-built —
// this suite must link WITHOUT HierarchicalLabeler.cpp, proving the
// exporter's dependency on the labeler is header-only (types), so the two
// halves of the entry can be tested independently. All test files are
// written under out/ and deleted in main()'s epilogue.

#include "nosp/spatial/HierarchicalDatasetExporter.hpp"

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <string>
#include <system_error>
#include <vector>

using nosp::spatial::HierarchicalDatasetFile;
using nosp::spatial::HierarchicalDatasetHeader;
using nosp::spatial::HierarchicalExportView;
using nosp::spatial::HierarchicalLabel;
using nosp::spatial::kInvalidLabelNode;
using nosp::spatial::LabelNode;
using nosp::spatial::Triangle; // not used, but pins the namespace include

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

const std::filesystem::path kDir = "out";
const std::filesystem::path kRoundtrip = "out/test_hier_export_roundtrip.hier";
const std::filesystem::path kDeterminismA = "out/test_hier_export_det_a.hier";
const std::filesystem::path kDeterminismB = "out/test_hier_export_det_b.hier";
const std::filesystem::path kCorrupt = "out/test_hier_export_corrupt.hier";
const std::filesystem::path kPatch = "out/test_hier_export_patch.hier";
const std::filesystem::path kEmpty = "out/test_hier_export_empty.hier";

std::vector<std::filesystem::path> g_cleanup;

std::filesystem::path Track(const std::filesystem::path& p) {
    g_cleanup.push_back(p);
    return p;
}

float Inf() { return std::numeric_limits<float>::infinity(); }

/// Mixed finite/+inf vector: +inf marks rejected candidates in the real
/// pipeline, so the round-trip must preserve infinity bits exactly.
std::vector<float> MakeCostVector(unsigned stride) {
    std::vector<float> cv(153);
    for (unsigned k = 0; k < 153; ++k) {
        cv[k] = (k % stride == 0) ? Inf() : static_cast<float>(k) * 0.5f;
    }
    return cv;
}

LabelNode MakeLeaf(std::uint32_t depth, std::uint32_t parent,
                   std::uint32_t tri, std::uint32_t rays) {
    LabelNode n{};
    n.bounds = { { -0.1f * static_cast<float>(depth), -0.2f, -0.3f },
                 { 0.1f * static_cast<float>(depth), 0.2f, 0.3f } };
    n.depth = depth;
    n.parent = parent;
    n.axis = -1;
    n.t = 0.5f;
    n.cost = Inf(); // unmeasured leaf: +inf is the EXPECTED cost
    n.triCount = tri;
    n.rayCount = rays;
    n.isLeaf = true;
    return n; // costVector stays empty
}

LabelNode MakeInternal(std::uint32_t depth, std::uint32_t parent,
                       int axis, float t, float cost,
                       std::uint32_t tri, std::uint32_t rays, unsigned stride) {
    LabelNode n{};
    n.bounds = { { -1.5f, -0.5f, -0.5f }, { 1.5f, 0.5f, 0.5f } };
    n.depth = depth;
    n.parent = parent;
    n.axis = axis;
    n.t = t;
    n.cost = cost;
    n.sahCost = cost * 1.6f;
    n.headroomPct = 37.5f;
    n.nearTie = (axis == 0);
    n.triCount = tri;
    n.rayCount = rays;
    n.isLeaf = false;
    n.costVector = MakeCostVector(stride);
    return n;
}

/// 7-node preorder tree: root{left{ll,lr}, right{rl,rr}} — exercises child
/// reconstruction at two levels, mixed labelled/unlabelled nodes, and the
/// "children always follow their parent in preorder" invariant.
HierarchicalExportView MakeFullView() {
    HierarchicalExportView v{};
    v.pose.posX = 0.0f; v.pose.posY = 1.5f; v.pose.posZ = 6.0f;
    v.pose.rotW = 1.0f; v.pose.fov = 45.0f; v.pose.viewpointId = 1;

    HierarchicalLabel& label = v.label;
    label.valid = true;
    label.appliedDepth = 3;
    label.footprint = 0.4234f;

    LabelNode root = MakeInternal(0, kInvalidLabelNode, 0, 0.42f, 1234.5f, 1500, 4096, 7);
    root.child[0] = 1; root.child[1] = 4;
    root.sahCost = 2000.0f; root.headroomPct = 38.275f;
    label.nodes.push_back(root);

    LabelNode left = MakeInternal(1, 0, 1, 0.36f, 555.25f, 750, 2100, 5);
    left.child[0] = 2; left.child[1] = 3;
    label.nodes.push_back(left);

    label.nodes.push_back(MakeLeaf(2, 1, 375, 1050));
    label.nodes.push_back(MakeLeaf(2, 1, 375, 1048));

    LabelNode right = MakeInternal(1, 0, 2, 0.61f, 890.5f, 750, 2096, 3);
    right.child[0] = 5; right.child[1] = 6;
    label.nodes.push_back(right);

    label.nodes.push_back(MakeLeaf(2, 4, 380, 1030));
    label.nodes.push_back(MakeLeaf(2, 4, 370, 1066));
    return v;
}

/// Degenerate-root shape: a valid label with a single unlabelled leaf.
HierarchicalExportView MakeSingleLeafView() {
    HierarchicalExportView v{};
    v.pose.posX = 1.25f; v.pose.rotW = 1.0f; v.pose.fov = 45.0f;
    v.pose.viewpointId = 7;
    v.label.valid = true;
    v.label.appliedDepth = 1;
    v.label.footprint = 0.0489f;
    v.label.nodes.push_back(MakeLeaf(0, kInvalidLabelNode, 12, 0));
    return v;
}

/// The labeler's empty-scene result: invalid label, zero nodes.
HierarchicalExportView MakeEmptyView() {
    HierarchicalExportView v{};
    v.pose.viewpointId = 99;
    v.pose.rotW = 1.0f;
    return v;
}

void CheckViewsEqual(const HierarchicalExportView& a, const HierarchicalExportView& b) {
    CHECK(std::memcmp(&a.pose, &b.pose, sizeof(nosp::CameraPoseRecord)) == 0);
    CHECK(a.label.valid == b.label.valid);
    CHECK(a.label.appliedDepth == b.label.appliedDepth);
    CHECK(a.label.footprint == b.label.footprint);
    CHECK(a.label.nodes.size() == b.label.nodes.size());
    if (a.label.nodes.size() != b.label.nodes.size()) return;

    for (std::size_t i = 0; i < a.label.nodes.size(); ++i) {
        const LabelNode& x = a.label.nodes[i];
        const LabelNode& y = b.label.nodes[i];
        CHECK(x.bounds.min.x == y.bounds.min.x && x.bounds.min.y == y.bounds.min.y &&
              x.bounds.min.z == y.bounds.min.z);
        CHECK(x.bounds.max.x == y.bounds.max.x && x.bounds.max.y == y.bounds.max.y &&
              x.bounds.max.z == y.bounds.max.z);
        CHECK(x.depth == y.depth);
        CHECK(x.parent == y.parent);
        CHECK(x.child[0] == y.child[0] && x.child[1] == y.child[1]); // rebuilt, must match
        CHECK(x.axis == y.axis);
        CHECK(x.t == y.t);
        CHECK(x.cost == y.cost);       // +inf survives bit-for-bit
        CHECK(x.sahCost == y.sahCost);
        CHECK(x.headroomPct == y.headroomPct);
        CHECK(x.nearTie == y.nearTie);
        CHECK(x.triCount == y.triCount);
        CHECK(x.rayCount == y.rayCount);
        CHECK(x.isLeaf == y.isLeaf);
        CHECK(x.costVector.size() == y.costVector.size());
        if (x.costVector.size() == y.costVector.size()) {
            for (std::size_t k = 0; k < x.costVector.size(); ++k) {
                CHECK(x.costVector[k] == y.costVector[k]); // inf == inf
            }
        }
    }
}

bool ReadFileBytes(const std::filesystem::path& p, std::string& out) {
    std::ifstream in(p, std::ios::binary);
    if (!in.is_open()) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

bool WriteFileBytes(const std::filesystem::path& p, const std::string& bytes) {
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    if (!out.is_open()) return false;
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    return out.good();
}

// --- cases -----------------------------------------------------------------

void TestRoundTrip() {
    const std::vector<HierarchicalExportView> views =
        { MakeFullView(), MakeSingleLeafView(), MakeEmptyView() };
    CHECK(HierarchicalDatasetFile::Write(Track(kRoundtrip), views, 1.0f, 1.2f));

    HierarchicalDatasetHeader header{};
    std::vector<HierarchicalExportView> read;
    std::string err;
    CHECK(HierarchicalDatasetFile::Read(kRoundtrip, header, read, &err));
    CHECK(err.empty());
    CHECK(header.viewCount == 3u);
    CHECK(header.nodeCount == 8u); // 7 + 1 + 0
    CHECK(header.candidateCount == 153u);
    CHECK(header.nodeRecordSize == 684u);
    CHECK(header.ct == 1.0f && header.ci == 1.2f);
    CHECK(header.version == 1u);
    CHECK(read.size() == views.size());
    if (read.size() == views.size()) {
        for (std::size_t i = 0; i < views.size(); ++i) {
            CheckViewsEqual(views[i], read[i]);
        }
    }

    // Empty input is legal: zero-view file, zero error.
    CHECK(HierarchicalDatasetFile::Write(Track(kEmpty), {}));
    HierarchicalDatasetHeader emptyHeader{};
    std::vector<HierarchicalExportView> emptyRead;
    std::string emptyErr;
    CHECK(HierarchicalDatasetFile::Read(kEmpty, emptyHeader, emptyRead, &emptyErr));
    CHECK(emptyHeader.viewCount == 0u && emptyHeader.nodeCount == 0u);
    CHECK(emptyRead.empty());

    std::printf("round-trip: 3 views / 8 nodes field-exact (child[] rebuilt), "
                "empty file OK\n");
}

void TestByteDeterminism() {
    const std::vector<HierarchicalExportView> views =
        { MakeFullView(), MakeSingleLeafView(), MakeEmptyView() };
    CHECK(HierarchicalDatasetFile::Write(Track(kDeterminismA), views, 1.0f, 1.2f));
    CHECK(HierarchicalDatasetFile::Write(Track(kDeterminismB), views, 1.0f, 1.2f));

    std::string a, b;
    CHECK(ReadFileBytes(kDeterminismA, a));
    CHECK(ReadFileBytes(kDeterminismB, b));
    CHECK(a.size() == b.size());
    CHECK(a == b);
    CHECK(a.size() == 64u + 3u * 52u + 8u * 684u); // exact documented layout

    std::printf("determinism: two writes byte-identical (%zu bytes) OK\n", a.size());
}

void TestWriteValidation() {
    // A scored node with a wrong-size cost vector must be rejected BEFORE
    // any file is created (validate-fully-then-open contract).
    std::vector<HierarchicalExportView> views = { MakeFullView() };
    views[0].label.nodes[0].costVector.resize(42);
    const auto bad = Track("out/test_hier_export_badcv.hier");
    CHECK(!HierarchicalDatasetFile::Write(bad, views, 1.0f, 1.2f));
    CHECK(!std::filesystem::exists(bad));

    // An UNlabelled node carrying a vector is likewise refused.
    views = { MakeSingleLeafView() };
    views[0].label.nodes[0].costVector.resize(153);
    const auto bad2 = Track("out/test_hier_export_badleaf.hier");
    CHECK(!HierarchicalDatasetFile::Write(bad2, views, 1.0f, 1.2f));
    CHECK(!std::filesystem::exists(bad2));

    std::printf("write-validation: bad cost vectors refused, no partial files OK\n");
}

void TestCorruptionRejections() {
    const std::vector<HierarchicalExportView> views =
        { MakeFullView(), MakeSingleLeafView(), MakeEmptyView() };
    CHECK(HierarchicalDatasetFile::Write(kRoundtrip, views, 1.0f, 1.2f));

    auto tryRead = [](const std::filesystem::path& p) {
        HierarchicalDatasetHeader h{};
        std::vector<HierarchicalExportView> v;
        std::string err;
        const bool ok = HierarchicalDatasetFile::Read(p, h, v, &err);
        CHECK(!ok);
        CHECK(v.empty()); // never a half-built result
        return err;
    };

    // 1. Payload bit-flip -> CRC rejection (offsets: header 64 + one byte).
    std::string bytes;
    CHECK(ReadFileBytes(kRoundtrip, bytes));
    std::string flipped = bytes;
    flipped[64 + 100] = static_cast<char>(flipped[64 + 100] ^ 0x5A);
    CHECK(WriteFileBytes(Track(kCorrupt), flipped));
    const std::string crcErr = tryRead(kCorrupt);
    CHECK(crcErr.find("CRC32") != std::string::npos ||
          crcErr.find("checksum") != std::string::npos);

    // 2. Magic rejection.
    std::string bad = bytes;
    bad[0] = 'X';
    CHECK(WriteFileBytes(Track(kPatch), bad));
    CHECK(tryRead(kPatch).find("magic") != std::string::npos);

    // 3. Version rejection (little-endian uint16 at offset 8).
    bad = bytes;
    bad[8] = static_cast<char>(9);
    CHECK(WriteFileBytes(kPatch, bad));
    const std::string verErr = tryRead(kPatch);
    CHECK(verErr.find("version") != std::string::npos);

    // 4. Node record size rejection (uint32 at offset 24).
    bad = bytes;
    bad[24] = static_cast<char>(0xFF);
    CHECK(WriteFileBytes(kPatch, bad));
    CHECK(tryRead(kPatch).find("record size") != std::string::npos);

    // 5. Candidate count rejection (uint32 at offset 20; 153 -> 176).
    bad = bytes;
    bad[20] = static_cast<char>(176);
    CHECK(WriteFileBytes(kPatch, bad));
    CHECK(tryRead(kPatch).find("candidate count") != std::string::npos);

    // 6. Truncation -> exact-size rejection.
    bad = bytes.substr(0, bytes.size() - 10);
    CHECK(WriteFileBytes(kPatch, bad));
    CHECK(tryRead(kPatch).find("size") != std::string::npos);

    std::printf("rejections: CRC, magic, version, recordSize, candidateCount, "
                "truncation all refused with outViews empty OK\n");
}

void TestStructuralRejections() {
    auto expectStructuralFailure = [](const std::filesystem::path& p,
                                      std::vector<HierarchicalExportView> views,
                                      const char* needle) {
        // Write SUCCEEDS (structural rules are the reader's job), so the
        // file carries a CORRECT CRC — proving the structure check itself
        // fires, downstream of checksum validation.
        CHECK(HierarchicalDatasetFile::Write(Track(p), views, 1.0f, 1.2f));
        HierarchicalDatasetHeader h{};
        std::vector<HierarchicalExportView> read;
        std::string err;
        CHECK(!HierarchicalDatasetFile::Read(p, h, read, &err));
        CHECK(read.empty());
        CHECK(err.find("Structural validation failed") != std::string::npos);
        if (needle != nullptr) {
            CHECK(err.find(needle) != std::string::npos);
        }
    };

    // (a) Non-root node with a parent index that is not below it in preorder.
    {
        std::vector<HierarchicalExportView> views = { MakeSingleLeafView() };
        HierarchicalExportView& v = views[0];
        v.label.nodes.push_back(MakeLeaf(1, 0, 6, 3));
        v.label.nodes[0].axis = 0;              // becomes internal
        v.label.nodes[0].isLeaf = false;
        v.label.nodes[0].costVector = MakeCostVector(7);
        v.label.nodes[1].parent = 0xFFFFFFFEu;  // != kInvalid, but >= nodeIndex
        expectStructuralFailure(Track("out/test_hier_export_badparent.hier"),
                                views, "preorder");
    }

    // (b) isLeaf / axis disagreement.
    {
        std::vector<HierarchicalExportView> views = { MakeSingleLeafView() };
        views[0].label.nodes[0].axis = 0;       // labelled ...
        views[0].label.nodes[0].isLeaf = true;  // ... but marked leaf
        views[0].label.nodes[0].costVector = MakeCostVector(7);
        expectStructuralFailure(Track("out/test_hier_export_badleafflag.hier"),
                                views, "isLeaf");
    }

    // (c) A third child under one parent (binary tree arity).
    {
        std::vector<HierarchicalExportView> views = { MakeSingleLeafView() };
        HierarchicalExportView& v = views[0];
        v.label.nodes[0].axis = 1;
        v.label.nodes[0].isLeaf = false;
        v.label.nodes[0].costVector = MakeCostVector(5);
        v.label.nodes.push_back(MakeLeaf(1, 0, 4, 2));
        v.label.nodes.push_back(MakeLeaf(1, 0, 4, 2));
        v.label.nodes.push_back(MakeLeaf(1, 0, 4, 2));
        expectStructuralFailure(Track("out/test_hier_export_arity.hier"),
                                views, "more than two children");
    }

    // (d) Node depth beyond the view's applied depth.
    {
        std::vector<HierarchicalExportView> views = { MakeSingleLeafView() };
        views[0].label.appliedDepth = 1;
        HierarchicalExportView& v = views[0];
        v.label.nodes.push_back(MakeLeaf(2, 0, 4, 2)); // depth 2 > applied 1
        expectStructuralFailure(Track("out/test_hier_export_depth.hier"),
                                views, "appliedDepth");
    }

    std::printf("structure: bad-parent, isLeaf/axis, arity, depth violations "
                "rejected with valid CRC OK\n");
}

} // namespace

/// Version 2 (multi-level-mixed-family-labels): mixed-family fields round-trip;
/// version 1 refuses them; a v1 read fills the axis-family fields the labeler
/// would have set.
void TestVersion2() {
    HierarchicalExportView v = MakeFullView();
    constexpr float inf = std::numeric_limits<float>::infinity();
    // root: camera_frame wins (axis 3), left child: axis, right child: pca (axis 3)
    v.label.nodes[0].axis = 3;
    v.label.nodes[0].familyId = 2;
    v.label.nodes[0].params = { 1.0f, 0.38f, -0.25f, 0.0f };
    v.label.nodes[0].perFamilyBestCost = { 1300.0f, inf, 1234.5f, 1250.0f, 1400.0f };
    v.label.nodes[1].familyId = 0;
    v.label.nodes[1].params = { 1.0f, 0.36f, 0.0f, 0.0f };
    v.label.nodes[1].perFamilyBestCost = { 555.25f, 600.0f, inf, 560.0f, 570.0f };
    v.label.nodes[4].axis = 3;
    v.label.nodes[4].familyId = 4;
    v.label.nodes[4].params = { 2.0f, 0.62f, 0.1f, 0.17f };
    v.label.nodes[4].perFamilyBestCost = { 900.0f, inf, inf, 895.0f, 890.5f };
    const std::vector<HierarchicalExportView> views = { v, MakeSingleLeafView() };

    const std::filesystem::path p2 = kDir / "hier_v2.nosphie";
    std::string err;
    CHECK(HierarchicalDatasetFile::Write(Track(p2), views, 1.0f, 1.2f, &err, nosp::spatial::kHierDatasetVersionV2));
    HierarchicalDatasetHeader header{};
    std::vector<HierarchicalExportView> read;
    CHECK(HierarchicalDatasetFile::Read(p2, header, read, &err));
    CHECK(header.version == 2u && header.nodeRecordSize == 724u);
    CHECK(std::filesystem::file_size(p2) == 64u + 2u * 52u + 8u * 724u);
    CHECK(read.size() == 2);
    if (read.size() == 2) {
        CheckViewsEqual(views[0], read[0]);
        for (std::size_t i = 0; i < views[0].label.nodes.size(); ++i) {
            const LabelNode& a = views[0].label.nodes[i];
            const LabelNode& b = read[0].label.nodes[i];
            CHECK(a.familyId == b.familyId);
            CHECK(a.params == b.params);
            CHECK(std::memcmp(a.perFamilyBestCost.data(), b.perFamilyBestCost.data(), 5 * sizeof(float)) == 0);
        }
    }

    // v1 cannot carry the mixed tree, and writes nothing
    const std::filesystem::path p1 = kDir / "hier_v2_as_v1.nosphie";
    std::error_code ec;
    std::filesystem::remove(p1, ec);
    CHECK(!HierarchicalDatasetFile::Write(p1, views, 1.0f, 1.2f, &err));
    CHECK(err.find("version 2") != std::string::npos);
    CHECK(!std::filesystem::exists(p1));
    CHECK(!HierarchicalDatasetFile::Write(p1, views, 1.0f, 1.2f, &err, 7));

    // a v1 read reports the axis family for every labelled node
    const std::filesystem::path pv1 = kDir / "hier_v1_fields.nosphie";
    const std::vector<HierarchicalExportView> one = { MakeFullView() };
    CHECK(HierarchicalDatasetFile::Write(Track(pv1), one, 1.0f, 1.2f));
    CHECK(HierarchicalDatasetFile::Read(pv1, header, read, &err));
    if (!read.empty()) {
        for (const LabelNode& n : read[0].label.nodes) {
            CHECK(n.familyId == 0);
            if (n.axis >= 0) CHECK(n.params[0] == float(n.axis) && n.params[1] == n.t && n.perFamilyBestCost[0] == n.cost);
        }
    }
    std::printf("v2: mixed-family fields round-trip (724-byte records); v1 refuses them; v1 reads fill the axis fields\n");
}

int main() {
    std::filesystem::create_directories(kDir);
    TestVersion2();

    TestRoundTrip();
    TestByteDeterminism();
    TestWriteValidation();
    TestCorruptionRejections();
    TestStructuralRejections();

    // Epilogue: no test artifacts left behind.
    std::error_code ec;
    for (const auto& p : g_cleanup) {
        std::filesystem::remove(p, ec);
    }

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}
