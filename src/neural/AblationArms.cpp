#include "nosp/neural/AblationArms.hpp"

#include "nosp/spatial/OptimalSliceEvaluator.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <sstream>

namespace nosp::neural {
namespace {

constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

std::uint64_t Mix(std::uint64_t x) noexcept {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

double Quantile(std::vector<double>& sorted, double q) {
    if (sorted.empty()) return kNaN;
    const double pos = q * double(sorted.size() - 1);
    const std::size_t lo = std::size_t(pos), hi = std::min(sorted.size() - 1, lo + 1);
    return sorted[lo] + (pos - double(lo)) * (sorted[hi] - sorted[lo]);
}

/// "%.9g" with stable nan / inf spelling (CSV).
std::string Num(double v) {
    if (std::isnan(v)) return "nan";
    if (std::isinf(v)) return v > 0 ? "inf" : "-inf";
    char b[40];
    std::snprintf(b, sizeof b, "%.9g", v);
    return b;
}

std::string Pct(double f) {
    char b[32];
    std::snprintf(b, sizeof b, "%.2f%%", 100.0 * f);
    return b;
}

/// "mean [lo, hi]" with `digits` decimals; "n/a" when empty.
std::string Ci(const MeanCi& c, int digits = 4) {
    if (c.n == 0) return "n/a";
    char b[96];
    std::snprintf(b, sizeof b, "%.*f [%.*f, %.*f]", digits, c.mean, digits, c.lo, digits, c.hi);
    return b;
}

} // namespace

MeanCi BootstrapMeanCi(std::span<const double> v, std::uint32_t resamples, std::uint64_t seed) {
    std::vector<double> x;
    x.reserve(v.size());
    for (const double d : v) {
        if (std::isfinite(d)) x.push_back(d);
    }
    MeanCi out;
    out.n = x.size();
    if (x.empty()) return out;
    double sum = 0.0;
    for (const double d : x) sum += d;
    out.mean = sum / double(x.size());
    if (x.size() == 1 || resamples == 0) {
        out.lo = out.hi = out.mean;
        return out;
    }
    std::vector<double> means;
    means.reserve(resamples);
    std::uint64_t state = seed;
    for (std::uint32_t r = 0; r < resamples; ++r) {
        double s = 0.0;
        for (std::size_t i = 0; i < x.size(); ++i) {
            state = Mix(state);
            s += x[std::size_t(state % x.size())];
        }
        means.push_back(s / double(x.size()));
    }
    std::sort(means.begin(), means.end());
    out.lo = Quantile(means, 0.025);
    out.hi = Quantile(means, 0.975);
    return out;
}

std::vector<Camera3D> AblationPoses(const BoundingBox& bounds, std::span<const ReplayPath> paths,
                                    std::uint32_t frames, std::uint32_t stride, std::uint64_t seed) {
    std::vector<Camera3D> poses;
    if (stride == 0) stride = 1;
    for (const ReplayPath p : paths) {
        ReplayConfig cfg;
        cfg.path = p;
        cfg.frames = frames;
        cfg.seed = seed;
        for (std::uint32_t i = 0; i < frames; i += stride) poses.push_back(ReplayCamera(bounds, cfg, i));
    }
    return poses;
}

// ===== ray-grid-sensitivity =================================================================

RayGridRun RunRayGridSensitivity(std::span<const nosp::spatial::Triangle> tris, std::span<const Camera3D> poses,
                                 const RayGridOptions& options) {
    using nosp::spatial::EvaluationResult;
    using nosp::spatial::EvaluatorConfig;
    using nosp::spatial::OptimalSliceEvaluator;
    RayGridRun run;
    run.options = options;
    const std::size_t G = options.grids.size();
    if (G == 0 || tris.empty()) return run;
    const std::uint32_t perAxis = options.stepCount + 1;

    EvaluatorConfig base;
    base.stepCount = options.stepCount;
    base.viewDepthSteps = 0; // the frozen axis family only
    run.rows.reserve(poses.size());
    std::vector<std::vector<float>> refCosts(poses.size());

    for (std::size_t p = 0; p < poses.size(); ++p) {
        RayGridPoseRow row;
        row.pose = std::uint32_t(p);
        row.labels.resize(G);
        for (std::size_t g = 0; g < G; ++g) {
            EvaluatorConfig cfg = base;
            cfg.rayGridResolution = options.grids[g];
            const EvaluationResult r = OptimalSliceEvaluator::EvaluateViewpoint(tris, poses[p], cfg);
            RayGridLabel& l = row.labels[g];
            l.valid = r.bestSplit.valid && std::isfinite(r.bestSplit.cost);
            if (l.valid) {
                l.axis = r.bestSplit.axis;
                l.offset = r.bestSplit.offset;
                l.candidate = std::uint32_t(l.axis) * perAxis + std::uint32_t(std::lround(l.offset * float(options.stepCount)));
                l.nearTie = r.nearTie;
                l.cost = r.bestSplit.cost;
            }
            if (g + 1 == G) refCosts[p] = r.costVector;
        }
        run.rows.push_back(std::move(row));
    }

    // Regret of every grid's pick under the reference grid's cost vector.
    for (std::size_t p = 0; p < run.rows.size(); ++p) {
        RayGridPoseRow& row = run.rows[p];
        row.regret.assign(G, kNaN);
        const RayGridLabel& ref = row.labels[G - 1];
        if (!ref.valid || ref.candidate >= refCosts[p].size()) continue;
        const double cRef = double(refCosts[p][ref.candidate]);
        if (!(cRef > 0.0)) continue;
        for (std::size_t g = 0; g < G; ++g) {
            const RayGridLabel& l = row.labels[g];
            if (!l.valid || l.candidate >= refCosts[p].size()) continue;
            const double c = double(refCosts[p][l.candidate]);
            if (!std::isfinite(c)) continue;
            row.regret[g] = (c - cRef) / cRef;
        }
    }

    for (std::size_t g = 0; g < G; ++g) {
        RayGridGridStat s;
        s.grid = options.grids[g];
        std::vector<double> regrets;
        double offsetDeltaSum = 0.0;
        for (const RayGridPoseRow& row : run.rows) {
            const RayGridLabel& l = row.labels[g];
            const RayGridLabel& ref = row.labels[G - 1];
            if (!l.valid || !ref.valid) continue;
            ++s.poses;
            const bool exact = l.candidate == ref.candidate;
            s.exactAgree += exact ? 1u : 0u;
            s.axisAgree += (l.axis == ref.axis) ? 1u : 0u;
            offsetDeltaSum += std::fabs(double(l.offset) - double(ref.offset));
            if (ref.nearTie) {
                ++s.nearTiePoses;
            } else {
                ++s.nonTiePoses;
                s.exactAgreeNonTie += exact ? 1u : 0u;
            }
            const double rg = row.regret[g];
            if (std::isfinite(rg)) regrets.push_back(rg); else ++s.refRejected;
        }
        s.meanAbsOffsetDelta = s.poses ? offsetDeltaSum / double(s.poses) : 0.0;
        s.regret = BootstrapMeanCi(regrets, options.resamples);
        std::sort(regrets.begin(), regrets.end());
        s.regretP95 = regrets.empty() ? 0.0 : Quantile(regrets, 0.95);
        s.regretMax = regrets.empty() ? 0.0 : regrets.back();
        run.stats.push_back(s);
    }

    run.pairExactAgreement.assign(G, std::vector<double>(G, kNaN));
    for (std::size_t a = 0; a < G; ++a) {
        for (std::size_t b = 0; b < G; ++b) {
            std::size_t n = 0, agree = 0;
            for (const RayGridPoseRow& row : run.rows) {
                if (!row.labels[a].valid || !row.labels[b].valid) continue;
                ++n;
                agree += row.labels[a].candidate == row.labels[b].candidate ? 1u : 0u;
            }
            if (n) run.pairExactAgreement[a][b] = double(agree) / double(n);
        }
    }
    return run;
}

std::string RayGridCsv(const RayGridRun& run) {
    std::ostringstream os;
    os << "pose,grid,valid,axis,offset,candidate,near_tie,cost,regret_vs_ref\n";
    for (const RayGridPoseRow& row : run.rows) {
        for (std::size_t g = 0; g < row.labels.size(); ++g) {
            const RayGridLabel& l = row.labels[g];
            os << row.pose << ',' << run.options.grids[g] << ',' << int(l.valid) << ',' << l.axis << ',' << Num(l.offset)
               << ',' << l.candidate << ',' << int(l.nearTie) << ',' << Num(l.cost) << ',' << Num(row.regret[g]) << '\n';
        }
    }
    return os.str();
}

std::string RayGridMarkdown(const RayGridRun& run, const std::string& meshLabel) {
    std::ostringstream os;
    const std::uint32_t ref = run.options.grids.empty() ? 0 : run.options.grids.back();
    os << "# Ray-grid sensitivity (`ray-grid-sensitivity`)\n\n"
       << "Mesh: " << meshLabel << ". Poses: " << run.rows.size() << ". Axis family only (3 x " << (run.options.stepCount + 1)
       << " candidates, argmin of OptimalSliceEvaluator at each grid). Reference grid = M " << ref << ". "
       << "Regret = (cost of this grid's pick - cost of the reference pick) / cost of the reference pick, both read from the "
          "REFERENCE grid's cost vector; the CI is a percentile bootstrap over poses (95%). `near-tie` = the reference "
          "label's second best is within 1% of its best (a different argmin there is expected, not a defect).\n\n"
       << "| grid M | poses | exact argmin agree | axis agree | exact agree (non-tie refs) | near-tie refs | mean abs offset delta | "
          "regret mean [95% CI] | regret p95 | regret max | excluded (ref +inf) |\n"
       << "|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|\n";
    char buf[512];
    for (const RayGridGridStat& s : run.stats) {
        const double exact = s.poses ? double(s.exactAgree) / double(s.poses) : 0.0;
        const double axis = s.poses ? double(s.axisAgree) / double(s.poses) : 0.0;
        const std::string nt = s.nonTiePoses ? Pct(double(s.exactAgreeNonTie) / double(s.nonTiePoses)) : std::string("n/a");
        std::snprintf(buf, sizeof buf, "| %u | %zu | %s | %s | %s | %zu | %.4f | %s | %.4f | %.4f | %zu |\n", s.grid, s.poses,
                      Pct(exact).c_str(), Pct(axis).c_str(), nt.c_str(), s.nearTiePoses, s.meanAbsOffsetDelta,
                      Ci(s.regret, 5).c_str(), s.regretP95, s.regretMax, s.refRejected);
        os << buf;
    }
    os << "\nPairwise exact-argmin agreement (rows x columns):\n\n| M |";
    for (const std::uint32_t g : run.options.grids) os << ' ' << g << " |";
    os << "\n|---:|";
    for (std::size_t i = 0; i < run.options.grids.size(); ++i) os << "---:|";
    os << '\n';
    for (std::size_t a = 0; a < run.options.grids.size(); ++a) {
        os << "| " << run.options.grids[a] << " |";
        for (std::size_t b = 0; b < run.options.grids.size(); ++b) os << ' ' << Pct(run.pairExactAgreement[a][b]) << " |";
        os << '\n';
    }
    os << "\nConclusion (fill after the RUN): the label is stable if the exact agreement of the smaller grids with M " << ref
       << " is high or its disagreements are near-ties with regret close to 0; a large regret at M 16 means the 16-ray "
          "label is not safe to train on.\n";
    return os.str();
}

// ===== orientation-ablation =================================================================

namespace {

/// Cyclic Jacobi on a symmetric 3x3; returns the eigenvector of the largest eigenvalue.
Vector3 PrincipalAxis(double a[3][3]) {
    double v[3][3] = { { 1, 0, 0 }, { 0, 1, 0 }, { 0, 0, 1 } };
    for (int sweep = 0; sweep < 32; ++sweep) {
        const double off = std::fabs(a[0][1]) + std::fabs(a[0][2]) + std::fabs(a[1][2]);
        if (off < 1e-18) break;
        for (int p = 0; p < 2; ++p) {
            for (int q = p + 1; q < 3; ++q) {
                if (std::fabs(a[p][q]) < 1e-30) continue;
                const double theta = (a[q][q] - a[p][p]) / (2.0 * a[p][q]);
                const double t = (theta >= 0 ? 1.0 : -1.0) / (std::fabs(theta) + std::sqrt(theta * theta + 1.0));
                const double c = 1.0 / std::sqrt(t * t + 1.0), s = t * c;
                for (int k = 0; k < 3; ++k) {
                    const double akp = a[k][p], akq = a[k][q];
                    a[k][p] = c * akp - s * akq;
                    a[k][q] = s * akp + c * akq;
                }
                for (int k = 0; k < 3; ++k) {
                    const double apk = a[p][k], aqk = a[q][k];
                    a[p][k] = c * apk - s * aqk;
                    a[q][k] = s * apk + c * aqk;
                }
                for (int k = 0; k < 3; ++k) {
                    const double vkp = v[k][p], vkq = v[k][q];
                    v[k][p] = c * vkp - s * vkq;
                    v[k][q] = s * vkp + c * vkq;
                }
            }
        }
    }
    int best = 0;
    for (int i = 1; i < 3; ++i) {
        if (a[i][i] > a[best][best]) best = i;
    }
    Vector3 n{ float(v[0][best]), float(v[1][best]), float(v[2][best]) };
    const float len = std::sqrt(n.x * n.x + n.y * n.y + n.z * n.z);
    if (len > 0.0f) { n.x /= len; n.y /= len; n.z /= len; }
    // Deterministic sign: the largest-magnitude component is positive.
    const float ax = std::fabs(n.x), ay = std::fabs(n.y), az = std::fabs(n.z);
    const float big = ax >= ay && ax >= az ? n.x : (ay >= az ? n.y : n.z);
    if (big < 0.0f) { n.x = -n.x; n.y = -n.y; n.z = -n.z; }
    return n;
}

Vector3 Centroid(const nosp::spatial::Triangle& t) {
    return { (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f, (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
}

} // namespace

bool PcaMedianPlane(std::span<const nosp::spatial::Triangle> tris, nosp::spatial::SplitPlane& out) {
    if (tris.size() < 2) return false;
    double mean[3] = { 0, 0, 0 };
    std::vector<Vector3> cs;
    cs.reserve(tris.size());
    for (const auto& t : tris) {
        const Vector3 c = Centroid(t);
        cs.push_back(c);
        mean[0] += c.x; mean[1] += c.y; mean[2] += c.z;
    }
    for (double& m : mean) m /= double(tris.size());
    double cov[3][3] = {};
    for (const Vector3& c : cs) {
        const double d[3] = { c.x - mean[0], c.y - mean[1], c.z - mean[2] };
        for (int i = 0; i < 3; ++i) {
            for (int j = 0; j < 3; ++j) cov[i][j] += d[i] * d[j];
        }
    }
    for (auto& row : cov) {
        for (double& e : row) e /= double(tris.size());
    }
    const Vector3 n = PrincipalAxis(cov);
    std::vector<float> proj;
    proj.reserve(cs.size());
    for (const Vector3& c : cs) proj.push_back(n.x * c.x + n.y * c.y + n.z * c.z);
    const std::size_t mid = proj.size() / 2;
    std::nth_element(proj.begin(), proj.begin() + std::ptrdiff_t(mid), proj.end());
    out = nosp::spatial::SplitPlane::Oriented(n, proj[mid]);
    return true;
}

OrientationRun RunOrientationAblation(const nosp::spatial::PlaneRetentionProbe& probe,
                                      std::span<const nosp::spatial::Triangle> tris, std::span<const Camera3D> poses,
                                      std::uint32_t resamples) {
    using namespace nosp::spatial;
    OrientationRun run;
    PoseScoreScratch scratch;
    FlatBVH pcaBvh;
    SplitPlane pcaPlane{};
    bool pcaBuilt = false;
    if (PcaMedianPlane(tris, pcaPlane)) {
        run.pcaNormal = pcaPlane.normal;
        run.pcaD = pcaPlane.d;
        pcaBuilt = probe.BuildHeldTree(pcaPlane, pcaBvh, scratch);
    }
    run.pcaBuilt = pcaBuilt;
    run.rows.reserve(poses.size());
    for (std::size_t p = 0; p < poses.size(); ++p) {
        OrientationRow r;
        r.pose = std::uint32_t(p);
        const PoseScore s = probe.ScorePose(poses[p], scratch);
        r.cSah = s.cSah;
        if (s.bestAxis.valid && std::isfinite(s.bestAxis.cost)) r.cAxis = double(s.bestAxis.cost);
        if (s.viewDepthValid && std::isfinite(s.viewDepthBestCost)) r.cDepth = double(s.viewDepthBestCost);
        if (pcaBuilt) {
            const double c = probe.TraceHeld(pcaBvh, scratch.rays, scratch.hits);
            if (std::isfinite(c)) r.cPca = c;
        }
        run.rows.push_back(r);
    }

    const char* names[4] = { "sah", "axis", "pca", "depth_oracle" };
    for (int a = 0; a < 4; ++a) {
        OrientationArmStat st;
        st.name = names[a];
        std::vector<double> ratio, delta;
        for (const OrientationRow& r : run.rows) {
            const double c = a == 0 ? r.cSah : (a == 1 ? r.cAxis : (a == 2 ? r.cPca : r.cDepth));
            if (!std::isfinite(c) || !(r.cSah > 0.0)) continue;
            ++st.poses;
            ratio.push_back(c / r.cSah);
            if (std::isfinite(r.cAxis)) delta.push_back((c - r.cAxis) / r.cSah);
            if (a >= 1) {
                const double cs[3] = { r.cAxis, r.cPca, r.cDepth };
                bool strict = true;
                for (int o = 0; o < 3; ++o) {
                    if (o != a - 1 && std::isfinite(cs[o]) && cs[o] <= c) strict = false;
                }
                if (strict) ++st.wins;
            }
        }
        st.costRatio = BootstrapMeanCi(ratio, resamples, 1337 + std::uint64_t(a));
        st.deltaVsAxis = BootstrapMeanCi(delta, resamples, 4242 + std::uint64_t(a));
        run.arms.push_back(st);
    }
    return run;
}

std::string OrientationCsv(const OrientationRun& run) {
    std::ostringstream os;
    os << "pose,c_sah,c_axis,c_pca,c_depth_oracle\n";
    for (const OrientationRow& r : run.rows) {
        os << r.pose << ',' << Num(r.cSah) << ',' << Num(r.cAxis) << ',' << Num(r.cPca) << ',' << Num(r.cDepth) << '\n';
    }
    return os.str();
}

std::string OrientationMarkdown(const OrientationRun& run, const std::string& meshLabel, std::uint32_t rayGrid,
                                std::size_t posesCount) {
    std::ostringstream os;
    char buf[400];
    os << "# Orientation ablation (`orientation-ablation`)\n\n"
       << "Mesh: " << meshLabel << ". Poses: " << posesCount << ". Ray grid M " << rayGrid
       << " (PlaneRetentionProbe, jitter seed 0). Every arm is a ONE-LEVEL root split followed by SAH, traced on the same rays "
          "with the composite cost Ct*boxTests + Ci*triTests.\n\n"
       << "* `axis`: the best of the 153 axis-aligned candidates at that pose (oracle).\n"
       << "* `pca`: one pose-independent plane, normal = principal axis of the triangle-centroid covariance, offset at the "
          "median centroid projection ";
    if (run.pcaBuilt) {
        std::snprintf(buf, sizeof buf, "(normal %.4f %.4f %.4f, d %.5f).\n", double(run.pcaNormal.x), double(run.pcaNormal.y),
                      double(run.pcaNormal.z), double(run.pcaD));
        os << buf;
    } else {
        os << "(NOT built: fewer than two triangles or the plane was rejected as degenerate; the arm is empty).\n";
    }
    os << "* `depth_oracle`: the best view-aligned depth plane at that pose (oracle). This is the CEILING of a neural-oriented "
          "split (Model 3 predicts this slider); a trained model's plane can only cost more. A trained-model arm is not wired.\n\n"
       << "Cost ratio = cost / C_SAH (lower is better). `delta vs axis` = paired mean of (cost - axis cost) / C_SAH, "
          "negative = better than axis-aligned. CIs are percentile bootstraps over poses (95%). `wins` = poses where the arm is "
          "strictly cheapest of axis / pca / depth_oracle.\n\n"
       << "| arm | poses | cost / C_SAH [95% CI] | delta vs axis [95% CI] | wins |\n|---|---:|---|---|---:|\n";
    for (const OrientationArmStat& a : run.arms) {
        os << "| " << a.name << " | " << a.poses << " | " << Ci(a.costRatio) << " | " << Ci(a.deltaVsAxis, 5) << " | "
           << (a.name == "sah" ? std::string("-") : std::to_string(a.wins)) << " |\n";
    }
    os << "\nConclusion (fill after the RUN): oriented splits are worth their cost only if `delta vs axis` of `pca` and "
          "`depth_oracle` has a CI entirely below 0; a PCA CI that straddles 0 means the principal axis adds nothing over the "
          "axis-aligned oracle on this mesh.\n";
    return os.str();
}

// ===== stabilizer-ablation ==================================================================

StabilizerAblationRun RunStabilizerAblation(const nosp::spatial::PlaneRetentionProbe& probe, const BoundingBox& bounds,
                                            const ReplayConfig& cfg, const StabilizerAblationOptions& options) {
    using namespace nosp::spatial;
    StabilizerAblationRun run;
    run.path = std::string(ReplayPathName(cfg.path));
    run.hz = cfg.hz;
    SplitStabilizer stab(options.stabilizer);
    PoseScoreScratch scratch;
    FlatBVH bvhOn, bvhOff;
    bool hasOn = false, hasOff = false;
    SpatialSplit curOff{};
    int prevRawAxis = -1;
    std::uint32_t offAxisSwitches = 0;
    std::vector<double> ratioOn, ratioOff, regOn, regOff, delta;

    for (std::uint32_t i = 0; i < cfg.frames; ++i) {
        ReplayRow base;
        base.frame = i;
        const Camera3D cam = ReplayCamera(bounds, cfg, i, &base.azimuthDeg, &base.elevationDeg);
        const PoseScore s = probe.ScorePose(cam, scratch);
        base.gate = true;
        base.inferenceRan = true;
        base.costSah = float(s.cSah);
        ReplayRow on = base, off = base;
        on.stabilizerAccepted = false;
        const bool haveRaw = s.bestAxis.valid;
        if (haveRaw) {
            const SpatialSplit raw{ s.bestAxis.axis, s.bestAxis.offset };
            if (prevRawAxis >= 0 && raw.axis != prevRawAxis) ++offAxisSwitches;
            prevRawAxis = raw.axis;

            SpatialSplit stable{};
            if (stab.Filter(raw, 1.0f, cfg.hz > 0.0f ? double(i) / double(cfg.hz) : 0.0, stable)) {
                (void)probe.BuildHeldTree(SplitPlane::AxisAligned(stable.axis, bounds, stable.offset), bvhOn, scratch);
                hasOn = true;
                on.rebuildRan = true;
                on.stabilizerAccepted = true;
                on.axis = stable.axis;
                on.offset = stable.offset;
                ++run.on.rebuilds;
            }
            if (!hasOff || raw.axis != curOff.axis || raw.offset != curOff.offset) {
                (void)probe.BuildHeldTree(SplitPlane::AxisAligned(raw.axis, bounds, raw.offset), bvhOff, scratch);
                hasOff = true;
                curOff = raw;
                off.rebuildRan = true;
                off.stabilizerAccepted = true;
                off.axis = raw.axis;
                off.offset = raw.offset;
                ++run.off.rebuilds;
            }
        }
        const double cSah = s.cSah;
        auto held = [&](bool has, const FlatBVH& bvh) {
            if (!has) return cSah;
            const double c = probe.TraceHeld(bvh, scratch.rays, scratch.hits);
            return std::isfinite(c) ? c : cSah; // a degenerate held plane falls back to SAH (counted as the rebuild above)
        };
        const double cOn = held(hasOn, bvhOn), cOff = held(hasOff, bvhOff);
        on.costTree = float(cOn);
        off.costTree = float(cOff);
        if (cSah > 0.0) {
            ratioOn.push_back(cOn / cSah);
            ratioOff.push_back(cOff / cSah);
            delta.push_back((cOn - cOff) / cSah);
        }
        if (haveRaw && s.bestAxis.cost > 0.0f) {
            regOn.push_back(cOn / double(s.bestAxis.cost) - 1.0);
            regOff.push_back(cOff / double(s.bestAxis.cost) - 1.0);
        }
        run.rowsOn.push_back(on);
        run.rowsOff.push_back(off);
    }

    const double seconds = (cfg.hz > 0.0f && cfg.frames) ? double(cfg.frames) / double(cfg.hz) : 0.0;
    run.on.frames = run.off.frames = cfg.frames;
    run.on.suppressed = std::uint32_t(stab.GetTelemetry().suppressedRebuildCount);
    run.on.axisSwitches = std::uint32_t(stab.GetTelemetry().axisSwitches);
    run.off.suppressed = 0;
    run.off.axisSwitches = offAxisSwitches;
    run.on.rebuildsPerSec = seconds > 0.0 ? double(run.on.rebuilds) / seconds : 0.0;
    run.off.rebuildsPerSec = seconds > 0.0 ? double(run.off.rebuilds) / seconds : 0.0;
    run.on.costRatio = BootstrapMeanCi(ratioOn, options.resamples, 11);
    run.off.costRatio = BootstrapMeanCi(ratioOff, options.resamples, 12);
    run.on.regretVsOracle = BootstrapMeanCi(regOn, options.resamples, 13);
    run.off.regretVsOracle = BootstrapMeanCi(regOff, options.resamples, 14);
    run.deltaOnMinusOff = BootstrapMeanCi(delta, options.resamples, 15);
    return run;
}

std::string StabilizerAblationCsv(const StabilizerAblationRun& run) {
    std::ostringstream os;
    os << "arm,frame,rebuild_ran,axis,offset,cost_tree,cost_sah\n";
    auto emit = [&](const char* arm, const std::vector<ReplayRow>& rows) {
        for (const ReplayRow& r : rows) {
            os << arm << ',' << r.frame << ',' << int(r.rebuildRan) << ',' << r.axis << ',' << Num(r.offset) << ','
               << Num(r.costTree) << ',' << Num(r.costSah) << '\n';
        }
    };
    emit("on", run.rowsOn);
    emit("off", run.rowsOff);
    return os.str();
}

std::string StabilizerAblationMarkdown(std::span<const StabilizerAblationRun> runs, const StabilizerAblationOptions& o,
                                       const std::string& meshLabel, std::uint32_t rayGrid) {
    std::ostringstream os;
    char buf[640];
    os << "# Stabilizer ablation (`stabilizer-ablation`)\n\n"
       << "Mesh: " << meshLabel << ". Ray grid M " << rayGrid << ". Predictor = the oracle best axis-aligned split of each "
       << "frame (PlaneRetentionProbe::ScorePose), fed to SplitStabilizer at confidence 1.0 (as DynamicPartitionController does). "
       << "`on` = SplitStabilizer (K " << o.stabilizer.consecutiveFrameThreshold << ", margin " << o.stabilizer.minConfidenceMargin
       << ", EMA alpha " << o.stabilizer.offsetEmaAlpha << ", deadband " << o.stabilizer.offsetDeadband << ", max "
       << o.stabilizer.maxRebuildsPerSec << " rebuilds/s); `off` = rebuild whenever the raw (axis, offset) changes. "
       << "Cost = the held tree traced on the frame's rays, / C_SAH (lower is better). Regret = cost / oracle axis-winner cost - 1 "
       << "(the oracle rebuilds every frame for free). delta = paired mean of (on - off) / C_SAH, positive = the stabilizer "
       << "costs ray-traversal quality. CIs: percentile bootstrap over frames (frames are autocorrelated: optimistic).\n\n"
       << "| path | arm | frames | rebuilds | rebuilds/s | suppressed | axis switches | cost / C_SAH [95% CI] | regret vs oracle [95% CI] |\n"
       << "|---|---|---:|---:|---:|---:|---:|---|---|\n";
    for (const StabilizerAblationRun& r : runs) {
        for (int arm = 0; arm < 2; ++arm) {
            const StabilizerArmStat& a = arm == 0 ? r.on : r.off;
            std::snprintf(buf, sizeof buf, "| %s | %s | %u | %u | %.2f | %u | %u | %s | %s |\n", r.path.c_str(),
                          arm == 0 ? "on" : "off", a.frames, a.rebuilds, a.rebuildsPerSec, a.suppressed, a.axisSwitches,
                          Ci(a.costRatio).c_str(), Ci(a.regretVsOracle).c_str());
            os << buf;
        }
    }
    os << "\n| path | delta (on - off) / C_SAH [95% CI] | rebuilds saved |\n|---|---|---:|\n";
    for (const StabilizerAblationRun& r : runs) {
        os << "| " << r.path << " | " << Ci(r.deltaOnMinusOff, 5) << " | "
           << (long long)(r.off.rebuilds) - (long long)(r.on.rebuilds) << " |\n";
    }
    os << "\nConclusion (fill after the RUN): the hysteresis earns its place if `rebuilds saved` is large while the delta CI "
          "stays near 0; a positive delta CI means it pays for fewer rebuilds with worse traversal cost.\n";
    return os.str();
}

} // namespace nosp::neural
