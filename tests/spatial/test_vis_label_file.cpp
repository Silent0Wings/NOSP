// vis_label_file (plan_svm_curved_occlusion_split.md Stage 3 Item 2, C++ side).
// The Python mirror is cross-checked byte for byte by
// tools/training/tests/test_svm_surface.py.
//
//   round_trip    write -> read is field-identical; re-write is byte-identical
//   corruption    a flipped payload byte fails the CRC; a truncated file fails the size check
//   to_stats      centroidDepth / flags / pixels come out as stored
//   mismatch      inconsistent counts are refused on write

#include "SvmSurfaceTestUtil.hpp"

#include "nosp/spatial/VisibilityLabelFile.hpp"

#include <filesystem>
#include <fstream>
#include <iterator>

using namespace nosp::spatial;

namespace {

std::vector<char> Bytes(const std::filesystem::path& p) {
    std::ifstream in(p, std::ios::binary);
    return { std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>() };
}

} // namespace

int main() {
    const auto dir = std::filesystem::temp_directory_path() / "nosp_vis_label_file_test";
    std::filesystem::create_directories(dir);
    VisLabelData d;
    d.header.unitKind = VisUnitKind::Cluster;
    d.header.unitCount = 5;
    d.header.viewCount = 3;
    d.header.resolution = 128;
    d.header.trianglesPerCluster = 64;
    d.header.meshTriangleCount = 300;
    d.header.frameCenter = { 0.1f, 0.2f, 0.3f };
    d.header.frameRadius = 0.5f;
    d.header.fovyDeg = 45.0f;
    d.header.nearDist = 0.05f;
    d.header.farDist = 3.0f;
    d.header.seed = 1337;
    d.header.meshSha256 = "e4bfe098950c61c4";
    for (int u = 0; u < 5; ++u) {
        d.unitPoints.push_back({ float(u), float(2 * u), -float(u) });
        d.unitAreas.push_back(0.25f * float(u + 1));
    }
    for (std::uint32_t v = 0; v < 3; ++v) {
        VisLabelView lv;
        lv.pose = { 0.0f, 0.0f, 2.0f + float(v), 1.0f, 0.0f, 0.0f, 0.0f };
        lv.forward = { 0.0f, 0.0f, -1.0f };
        lv.viewIndex = v;
        for (std::uint32_t u = 0; u < 5; ++u) {
            lv.pixels.push_back(u * 10 + v);
            lv.flags.push_back(static_cast<std::uint8_t>((u + v) % 4));
            lv.coveredPixels += u * 10 + v;
        }
        d.views.push_back(lv);
    }
    const auto path = dir / "a.nospvis";
    std::string err;
    CHECK(VisibilityLabelFile::Write(path, d, &err));
    VisLabelData back;
    CHECK(VisibilityLabelFile::Read(path, back, &err));
    CHECK(back.header.unitKind == VisUnitKind::Cluster && back.header.unitCount == 5 && back.header.viewCount == 3);
    CHECK(back.header.meshSha256 == "e4bfe098950c61c4" && back.header.seed == 1337);
    CHECK(back.header.frameRadius == 0.5f && back.header.trianglesPerCluster == 64);
    CHECK(back.unitAreas == d.unitAreas);
    bool same = true;
    for (std::size_t v = 0; v < 3; ++v) {
        same = same && back.views[v].pixels == d.views[v].pixels && back.views[v].flags == d.views[v].flags &&
               back.views[v].pose == d.views[v].pose && back.views[v].coveredPixels == d.views[v].coveredPixels;
    }
    CHECK(same);
    const auto path2 = dir / "b.nospvis";
    CHECK(VisibilityLabelFile::Write(path2, back, &err));
    CHECK(Bytes(path) == Bytes(path2));
    CHECK(Bytes(path).size() == VisLabelHeader::kHeaderBytes + 16 * 5 + 3 * (VisLabelHeader::kRecordFixedBytes + 25));

    // to_stats
    std::vector<TriangleViewStats> st(5);
    VisibilityLabelFile::ToStats(back, 1, st);
    CHECK(std::abs(st[2].centroidDepth - (3.0f - (-2.0f))) < 1e-6f); // eye z = 3, point z = -2, forward -z
    CHECK(st[3].pixels == 31 && st[3].area == 1.0f);
    CHECK(st[2].frustumSurvivor && st[2].frontFacing);   // flags (2 + 1) % 4 = 3
    CHECK(!st[3].frustumSurvivor && !st[3].frontFacing); // (3 + 1) % 4 = 0

    // corruption
    {
        auto bytes = Bytes(path);
        bytes[VisLabelHeader::kHeaderBytes + 7] ^= 0x5A;
        const auto bad = dir / "bad.nospvis";
        std::ofstream(bad, std::ios::binary).write(bytes.data(), std::streamsize(bytes.size()));
        CHECK(!VisibilityLabelFile::Read(bad, back, &err));
        CHECK(err.find("CRC") != std::string::npos);
        bytes = Bytes(path);
        bytes.resize(bytes.size() - 3);
        std::ofstream(bad, std::ios::binary | std::ios::trunc).write(bytes.data(), std::streamsize(bytes.size()));
        CHECK(!VisibilityLabelFile::Read(bad, back, &err));
    }
    // mismatch
    {
        VisLabelData m = d;
        m.views[1].pixels.pop_back();
        CHECK(!VisibilityLabelFile::Write(dir / "m.nospvis", m, &err));
    }
    std::filesystem::remove_all(dir);
    return svmtest::Finish("vis_label_file");
}
