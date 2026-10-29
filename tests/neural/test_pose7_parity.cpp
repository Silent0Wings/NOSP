// runtime_matches_training_normalization / runtime-encoder-parity-m3:
// PoseTensorEncoder::EncodePose7 on 100 multi-distance bunny cameras equals the
// Python training normalization (dataset_preprocessor.normalize_poses) to 1e-6.
// The expected vectors are the committed fixture
// tests/neural/fixtures/pose7_parity_multidist.txt, written by
// tools/training/make_pose7_parity_fixture.py (fixed seed). Run with the repo
// root as the working directory (or pass the fixture path as argv[1]).

#include "nosp/neural/PoseTensorEncoder.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>

using namespace nosp::neural;

int main(int argc, char** argv) {
    const std::string path = argc > 1 ? argv[1] : "tests/neural/fixtures/pose7_parity_multidist.txt";
    std::ifstream in(path);
    if (!in) { std::fprintf(stderr, "FAIL: cannot open %s\n", path.c_str()); return 1; }

    std::array<double, 3> center{};
    double radius = 0.0;
    int n = 0, bad = 0;
    double maxDiff = 0.0;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ss(line);
        if (line.rfind("stats", 0) == 0) {
            std::string tag;
            ss >> tag >> center[0] >> center[1] >> center[2] >> radius;
            continue;
        }
        int idx = 0;
        float p[3], t[3], e[7];
        std::string bar;
        ss >> idx >> p[0] >> p[1] >> p[2] >> t[0] >> t[1] >> t[2] >> bar;
        for (float& v : e) ss >> v;
        if (!ss || bar != "|") { std::fprintf(stderr, "FAIL: malformed line: %s\n", line.c_str()); return 1; }
        Camera3D cam{};
        cam.position = { p[0], p[1], p[2] };
        cam.target = { t[0], t[1], t[2] };
        cam.up = { 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        float got[PoseTensorEncoder::kPose7FeatureDim];
        PoseTensorEncoder::EncodePose7(cam, center, radius, std::span<float>(got, PoseTensorEncoder::kPose7FeatureDim));
        for (int k = 0; k < 7; ++k) {
            const double d = std::fabs(double(got[k]) - double(e[k]));
            maxDiff = std::max(maxDiff, d);
            if (!(d <= 1e-6)) { ++bad; std::fprintf(stderr, "FAIL pose %d comp %d: got %.9g expected %.9g\n", idx, k, got[k], e[k]); }
        }
        ++n;
    }
    if (n != 100 || !(radius > 0.0)) { std::fprintf(stderr, "FAIL: %d poses, radius %g\n", n, radius); return 1; }
    std::printf("pose7_parity: %d poses, max |C++ - Python| = %.3g, %d components over 1e-6\n", n, maxDiff, bad);
    return bad == 0 ? 0 : 1;
}
