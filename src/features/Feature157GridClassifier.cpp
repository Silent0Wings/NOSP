// Winner 157 as a runnable feature (batch 2, owner 2026-11-21; plan_app_runnable_winners.md, batch-2 brief).
// An OWN SCENE: the bunny alone, looked at along the winner's 600 held-out views (its test views, in order).
//   Decide (CPU, timed as decideUs): the 30 view features from the camera, the offset-bins network (AVX2 when the CPU
//     has it), the picked normal and bin, and the plane d = lo + t (hi - lo) of that normal's sweep (lo / hi: the
//     bunny's triangle-centroid projection range along the normal, cached once at Load, as the family sweeps it).
//   Counted cost (NOT timed, NOT fps): the traversal cost of the view's 64 x 64 rays, as the winner's tool counts it
//     (OptimalSliceEvaluator::ScoreFixedPlane for the chosen root plane, ScoreDefaultSah for the AA-SAH tree).
//   Submit (GPU): the bunny (one draw of its triangles) and the two planes as translucent quads (chosen: orange,
//     AA-SAH root: cyan).
// Same decisions as the winner's native tool: tests/features/same_answers_157.cpp.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/GridClassifier157.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/spatial/BinnedSAHSplitter.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <limits>
#include <memory>

namespace nosp::features {

namespace {

using spatial::SplitPlane;

// The winner's inputs, read from its run folder (read only, never copied into the engine).
constexpr const char* kWeightsRelative157 =
    "winning_ideas/_output/157_grid_classifier_offset_bins/full/08_export_onnx/offset_bins.x157w";
constexpr const char* kWeightsSha157 = "f73004dbb588ce749da034a4bd6fa8d9d85e9169d4266d8a9a55fc8fac6c75e0";
constexpr const char* kSceneRelative157 = "winning_ideas/_output/157_grid_classifier_offset_bins/full/10_latency/scene.f64";
constexpr const char* kViewsRelative157 = "winning_ideas/_output/157_grid_classifier_offset_bins/full/10_latency/test_views.f32";

// The same files inside a session folder (tools/sessions/ideas/x157.py).
constexpr const char* kSessionWeights157 = "04_export/offset_bins.x157w";
constexpr const char* kSessionScene157 = "03_scene/scene.f64";
constexpr const char* kSessionViews157 = "03_scene/test_views.f32";

constexpr int kNormalLevel157 = 1;    // the family-3 icosphere: 21 normals
constexpr std::uint32_t kOffsets157 = 25;

// The family's offset sweep (SplitFamily.cpp: kFamilyTMin .. kFamilyTMax); the winner's decode grid is the same range.
constexpr float kFamilyTMin = 0.02f;
constexpr float kFamilyTMax = 0.98f;

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
out vec3 vWorld;
void main() {
    vWorld = aPos;
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
uniform vec3 uEye;
uniform vec3 uTint;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(uTint * (0.22 + 0.78 * d), 1.0);
}
)";

Vector3 Sub(const Vector3& a, const Vector3& b) { return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z }; }

double Dot(const Vector3& a, const Vector3& b) { return double(a.x) * b.x + double(a.y) * b.y + double(a.z) * b.z; }

// The centroid projection range of the triangles along n (SplitFamily.cpp's ProjectionRange, the same loop).
bool ProjectionRange157(const std::vector<spatial::Triangle>& tris, const Vector3& n, double& lo, double& hi) {
    lo = std::numeric_limits<double>::infinity();
    hi = -std::numeric_limits<double>::infinity();
    for (const spatial::Triangle& t : tris) {
        const double cx = (double(t.v0.x) + t.v1.x + t.v2.x) / 3.0;
        const double cy = (double(t.v0.y) + t.v1.y + t.v2.y) / 3.0;
        const double cz = (double(t.v0.z) + t.v1.z + t.v2.z) / 3.0;
        const double p = cx * n.x + cy * n.y + cz * n.z;
        if (!std::isfinite(p)) continue;
        lo = std::min(lo, p);
        hi = std::max(hi, p);
    }
    return hi - lo > 1e-9;
}

// A unit vector perpendicular to n, and the second one.
void Basis157(const Vector3& n, Vector3& u, Vector3& v) {
    const Vector3 helper = std::fabs(n.y) < 0.9f ? Vector3{ 0.0f, 1.0f, 0.0f } : Vector3{ 1.0f, 0.0f, 0.0f };
    u = Vector3Normalize(Vector3CrossProduct(helper, n));
    v = Vector3CrossProduct(n, u);
}

// Draws a translucent square of half-size r centred on the plane, at the point nearest \p nearPoint.
void DrawPlaneSquare157(const SplitPlane& p, const Vector3& nearPoint, float r, unsigned char red, unsigned char green,
                        unsigned char blue) {
    Vector3 u{}, v{};
    Basis157(p.normal, u, v);
    const float offset = float(Dot(p.normal, nearPoint) - p.d);
    const Vector3 c = Sub(nearPoint, Vector3Scale(p.normal, offset));
    const Vector3 a = Vector3Add(c, Vector3Add(Vector3Scale(u, -r), Vector3Scale(v, -r)));
    const Vector3 b = Vector3Add(c, Vector3Add(Vector3Scale(u, r), Vector3Scale(v, -r)));
    const Vector3 d = Vector3Add(c, Vector3Add(Vector3Scale(u, r), Vector3Scale(v, r)));
    const Vector3 e = Vector3Add(c, Vector3Add(Vector3Scale(u, -r), Vector3Scale(v, r)));
    rlBegin(RL_TRIANGLES);
    rlColor4ub(red, green, blue, 110);
    for (const Vector3* q : { &a, &b, &d, &a, &d, &e }) rlVertex3f(q->x, q->y, q->z);
    rlEnd();
}

class GridClassifierFeature157 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "157"; }
    const char* Title() const noexcept override { return "157 grid classifier, offset bins"; }
    const char* Summary() const noexcept override {
        return "A small network picks one split plane for the bunny's root from 21 directions and 25 offsets.";
    }
    const char* Limit() const noexcept override {
        return "Its gain is a counted cost, not time: 0.9 % below the best axis-aligned SAH and 3.9 % below PCA on "
               "held-out views; the decision takes about 1.5 us on the CPU.";
    }
    const char* OwnBaselineName() const noexcept override { return "AA-SAH"; }
    const FrameStats* OwnBaselineStats() const noexcept override { return &baselineStats_; }
    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return views_.size() / 4; }

    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        if (frame >= views_.size() / 4) return false;
        const float* v = views_.data() + 4 * frame;
        out = Camera3D{};
        out.position = Vector3{ v[0], v[1], v[2] };
        out.target = Vector3{ float(scene_.target[0]), float(scene_.target[1]), float(scene_.target[2]) };
        out.up = Vector3{ 0.0f, 1.0f, 0.0f };
        out.fovy = v[3];
        out.projection = CAMERA_PERSPECTIVE;
        return true;
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        // With a session active, the same files are read from the session folder (the network trained on its mesh, its
        // scene constants and held-out views), and the weights' sha256 is the one the session wrote beside them.
        const bool session = dataroot::ActiveFor("157");
        if (progress) progress("157: the winner's weights (sha256 checked)", 0.0f);
        const std::string weightsRel = dataroot::ResolveIdeaPath("157", kSessionWeights157, kWeightsRelative157);
        const std::string weightsPath = render::ResolveAssetPath(weightsRel);
        if (weightsPath.empty()) {
            error = std::string("missing input: ") + weightsRel;
            return false;
        }
        std::string weightsSha = kWeightsSha157;
        if (session) {
            std::ifstream shaIn(weightsPath + ".sha256");
            if (!(shaIn >> weightsSha) || weightsSha.size() != 64) {
                error = "your session has no readable weights sha256 beside " + weightsPath;
                return false;
            }
        }
        grid157::Weights weights;
        if (!grid157::LoadWeights(weightsPath, weightsSha, weights, error)) return false;
        if (weights.bins != kOffsets157) {
            error = "the weights file has " + std::to_string(weights.bins) + " bins, expected 25";
            return false;
        }

        if (progress) progress("157: the scene descriptors and the views", 0.2f);
        const std::string sceneRel = dataroot::ResolveIdeaPath("157", kSessionScene157, kSceneRelative157);
        const std::string scenePath = render::ResolveAssetPath(sceneRel);
        if (scenePath.empty() || !grid157::LoadSceneDescriptor(scenePath, scene_, error)) {
            if (error.empty()) error = "missing input: " + sceneRel;
            return false;
        }
        const std::string viewsRel = dataroot::ResolveIdeaPath("157", kSessionViews157, kViewsRelative157);
        const std::string viewsPath = render::ResolveAssetPath(viewsRel);
        if (viewsPath.empty()) {
            error = "missing input: " + viewsRel;
            return false;
        }
        if (!ReadViews(viewsPath, error)) return false;

        if (progress) progress("157: the bunny", 0.4f);
        const std::string meshPath = session ? dataroot::ActiveSession().meshPath : render::ResolveBunnyAssetPath();
        if (session) {
            // The recorded run's bunny is the canonical one; a session's mesh is checked against its session.json hash.
            std::string sha, shaErr;
            const std::string want = dataroot::ExpectedMeshSha256("157", "");
            if (!spatial::ComputeFileSha256Hex(meshPath, sha, &shaErr) || (!want.empty() && sha != want)) {
                error = "your session's mesh does not match its session.json hash: " + meshPath;
                return false;
            }
        }
        const render::MeshLoadResult mesh = render::LoadObjMesh(meshPath);
        if (!mesh.ok || mesh.mesh.triangles.empty()) {
            error = session ? "your session's mesh is missing or empty: " + meshPath
                            : "missing or empty bunny asset: " + std::string(render::kBunnyAssetRelativePath);
            return false;
        }
        tris_ = mesh.mesh.triangles;

        // The family's 21 normals, in the family's own order (the winner's class index), and each normal's sweep range.
        const spatial::FreeOrientedFamily family(kNormalLevel157, kOffsets157);
        const auto normals = family.Normals();
        if (normals.size() != static_cast<std::size_t>(grid157::kClasses)) {
            error = "the family-3 normals are not 21 (the engine's icosphere changed)";
            return false;
        }
        normals_.assign(normals.begin(), normals.end());
        lo_.assign(normals_.size(), 0.0);
        hi_.assign(normals_.size(), 0.0);
        valid_.assign(normals_.size(), 0);
        for (std::size_t i = 0; i < normals_.size(); ++i) {
            valid_[i] = ProjectionRange157(tris_, normals_[i], lo_[i], hi_[i]) ? 1 : 0;
        }

        if (progress) progress("157: the AA-SAH root (binned, counted)", 0.6f);
        if (!BuildAaRoot(error)) return false;

        if (progress) progress("157: the network", 0.8f);
        net_ = std::make_unique<grid157::Network>(std::move(weights), false);

        if (progress) progress("157: GPU buffers", 0.9f);
        if (!BuildGpu(error)) {
            Unload();
            return false;
        }
        arena_ = spatial::BuildArena{};
        idx_.assign(tris_.size(), 0u);
        stats_ = FrameStats{};
        stats_.objectsTotal = 1;
        baselineStats_ = FrameStats{};
        baselineStats_.objectsTotal = 1;
        if (progress) progress("157: ready", 1.0f);
        loaded_ = true;
        return true;
    }

    void Unload() override {
        if (vbo_ != 0) rlUnloadVertexBuffer(vbo_);
        if (vao_ != 0) rlUnloadVertexArray(vao_);
        if (program_ != 0) rlUnloadShaderProgram(program_);
        vbo_ = vao_ = program_ = 0;
        net_.reset();
        views_.clear();
        normals_.clear();
        lo_.clear();
        hi_.clear();
        valid_.clear();
        tris_.clear();
        rays_.clear();
        hits_.clear();
        idx_.clear();
        loaded_ = false;
    }

    /// The winner's weights, the scene descriptors, the views, the bunny triangles and their GPU copy, the padded
    /// network copy, and the per-view ray and hit buffers the counted cost keeps.
    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = 0;
        if (net_) {
            const grid157::Weights& w = net_->weights();
            bytes += (w.w1.size() + w.b1.size() + w.w2.size() + w.b2.size() + w.wl.size() + w.bl.size() +
                      w.wb.size() + w.bb.size()) * sizeof(float);
            bytes += net_->ExtraBytes();
        }
        bytes += views_.capacity() * sizeof(float);
        bytes += tris_.capacity() * sizeof(spatial::Triangle);
        bytes += tris_.size() * 9 * sizeof(float); // the GPU copy of the positions
        bytes += rays_.capacity() * sizeof(Ray) + hits_.capacity() * sizeof(spatial::RayHit);
        bytes += idx_.capacity() * sizeof(std::uint32_t);
        return bytes;
    }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        const auto t0 = std::chrono::steady_clock::now();
        float f[grid157::kFeatures];
        grid157::BuildFeatures(scene_, camera.position.x, camera.position.y, camera.position.z, camera.fovy, f);
        net_->Forward(f, out_);
        const int cls = out_.cls;
        const int bin = out_.bin;
        const float t = grid157::OffsetGrid(net_->weights(), bin);
        const auto c = static_cast<std::size_t>(cls);
        choice_.valid = valid_[c] != 0;
        choice_.cls = cls;
        choice_.bin = bin;
        choice_.t = t;
        if (choice_.valid) {
            const double d = lo_[c] + double(t) * (hi_[c] - lo_[c]);
            choice_.plane = SplitPlane::Oriented(normals_[c], static_cast<float>(d));
        }
        camera_ = camera;
        aspect_ = aspect;
        eye_ = camera.position;
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = 1;
        stats_.objectsTotal = 1;
        stats_.groupsDrawn = 0;
        stats_.trianglesDrawn = tris_.size();

        // Counted costs of this view (outside the timed decision): the winner's root-mode scoring.
        CountCosts(camera);
        stats_.countedCost = chosenCost_;
        stats_.countedCostName = "split cost (counted, 64 x 64 rays)";
        baselineStats_.countedCost = baseCost_;
        baselineStats_.countedCostName = "AA-SAH tree (counted, 64 x 64 rays)";
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        viewProj_ = PlainPipeline::ViewProjection(camera_, aspect_); // not part of the decision: drawing only
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        timer_.Begin();
        rlEnableDepthTest();
        rlDisableBackfaceCulling(); // the bunny's file has no consistent winding: draw both faces
        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        const float tint[3] = { 0.90f, 0.62f, 0.40f };
        rlSetUniform(tintLoc_, tint, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao_);
        rlDrawVertexArray(0, static_cast<int>(tris_.size() * 3));
        rlDisableVertexArray();
        rlDisableShader();

        // The planes go through raylib's default shader: its matrices are set to this view's, then restored.
        rlDrawRenderBatchActive();
        const Matrix savedProjection = rlGetMatrixProjection();
        const Matrix savedModelview = rlGetMatrixModelview();
        rlSetMatrixProjection(MatrixIdentity());
        rlSetMatrixModelview(viewProj_);
        rlEnableColorBlend();
        rlDisableDepthMask();
        rlDisableDepthTest(); // the planes cut through the bunny: draw them over it, translucent
        const Vector3 centre{ float(scene_.centroid[0]), float(scene_.centroid[1]), float(scene_.centroid[2]) };
        if (choice_.valid) DrawPlaneSquare157(choice_.plane, centre, radius_, 255, 150, 40);
        if (baseValid_) DrawPlaneSquare157(aaPlane_, centre, radius_, 60, 200, 255);
        rlEnableDepthMask();
        rlDrawRenderBatchActive();
        rlSetMatrixProjection(savedProjection);
        rlSetMatrixModelview(savedModelview);
        rlEnableDepthTest(); // raylib's default
        rlEnableBackfaceCulling(); // raylib's default state: the planes were drawn double-sided, restore it
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

private:
    bool ReadViews(const std::string& path, std::string& error) {
        std::FILE* f = std::fopen(path.c_str(), "rb");
        if (f == nullptr) {
            error = "cannot open " + path;
            return false;
        }
        std::fseek(f, 0, SEEK_END);
        const long bytes = std::ftell(f);
        std::fseek(f, 0, SEEK_SET);
        if (bytes <= 0 || bytes % static_cast<long>(4 * sizeof(float)) != 0) {
            std::fclose(f);
            error = "the views file must hold rows of 4 float32 (position, fov): " + path;
            return false;
        }
        views_.resize(static_cast<std::size_t>(bytes) / sizeof(float));
        const std::size_t got = std::fread(views_.data(), sizeof(float), views_.size(), f);
        std::fclose(f);
        if (got != views_.size()) {
            error = "cannot read " + path;
            return false;
        }
        return true;
    }

    // The AA-SAH root plane: the binned SAH's best axis-aligned split over the triangles' boxes (the builder's own
    // binned evaluator; the SAH tree itself is built and counted by ScoreDefaultSah).
    bool BuildAaRoot(std::string& error) {
        std::vector<BoundingBox> boxes(tris_.size());
        for (std::size_t i = 0; i < tris_.size(); ++i) {
            const spatial::Triangle& t = tris_[i];
            BoundingBox b{};
            b.min = Vector3{ std::min({ t.v0.x, t.v1.x, t.v2.x }), std::min({ t.v0.y, t.v1.y, t.v2.y }),
                             std::min({ t.v0.z, t.v1.z, t.v2.z }) };
            b.max = Vector3{ std::max({ t.v0.x, t.v1.x, t.v2.x }), std::max({ t.v0.y, t.v1.y, t.v2.y }),
                             std::max({ t.v0.z, t.v1.z, t.v2.z }) };
            boxes[i] = b;
        }
        spatial::BinnedSAHSplitter::Config cfg{};
        cfg.binCount = 16;
        cfg.leafSize = 4;
        cfg.traversalCost = 1.0f;
        cfg.intersectionCost = 1.2f;
        const spatial::BinnedSAHSplitter::Candidate cand = spatial::BinnedSAHSplitter::Evaluate(boxes, cfg);
        if (!cand.valid()) {
            error = "no axis-aligned SAH root for the bunny";
            return false;
        }
        Vector3 axis{ 0.0f, 0.0f, 0.0f };
        (cand.axis == 0 ? axis.x : cand.axis == 1 ? axis.y : axis.z) = 1.0f;
        aaPlane_ = SplitPlane::Oriented(axis, cand.plane);
        baseValid_ = true;
        return true;
    }

    // The counted cost of the chosen root plane (rebuild below it + trace) and of the AA-SAH tree, on the view's rays.
    void CountCosts(const Camera3D& camera) {
        rays_.clear();
        ::nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, cfg_.rayGridResolution, cfg_.aspectRatio, rays_, 0);
        hits_.assign(rays_.size(), spatial::RayHit{});
        baseCost_ = static_cast<double>(spatial::OptimalSliceEvaluator::ScoreDefaultSah(tris_, rays_, hits_, arena_, cfg_));
        chosenCost_ = baseCost_; // a degenerate plane falls back to the SAH tree, as the winner's tool does
        if (choice_.valid) {
            hits_.assign(rays_.size(), spatial::RayHit{});
            const auto fs = spatial::OptimalSliceEvaluator::ScoreFixedPlane(tris_, choice_.plane, rays_, hits_, idx_, arena_, cfg_);
            if (fs.valid) chosenCost_ = fs.composite;
        }
    }

    bool BuildGpu(std::string& error) {
        std::vector<float> positions;
        positions.reserve(tris_.size() * 9);
        for (const spatial::Triangle& t : tris_) {
            for (const Vector3* v : { &t.v0, &t.v1, &t.v2 }) {
                positions.push_back(v->x);
                positions.push_back(v->y);
                positions.push_back(v->z);
            }
        }
        Vector3 lo{ std::numeric_limits<float>::max(), std::numeric_limits<float>::max(), std::numeric_limits<float>::max() };
        Vector3 hi{ -lo.x, -lo.y, -lo.z };
        for (std::size_t i = 0; i < positions.size(); i += 3) {
            lo.x = std::min(lo.x, positions[i]), hi.x = std::max(hi.x, positions[i]);
            lo.y = std::min(lo.y, positions[i + 1]), hi.y = std::max(hi.y, positions[i + 1]);
            lo.z = std::min(lo.z, positions[i + 2]), hi.z = std::max(hi.z, positions[i + 2]);
        }
        radius_ = 0.5f * Vector3Length(Vector3Subtract(hi, lo)) * 1.1f;

        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
            program_ = 0;
            error = "the 157 shader failed to build (see the log above)";
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        eyeLoc_ = rlGetLocationUniform(program_, "uEye");
        tintLoc_ = rlGetLocationUniform(program_, "uTint");

        vao_ = rlLoadVertexArray();
        rlEnableVertexArray(vao_);
        vbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();
        if (vao_ == 0 || vbo_ == 0) {
            error = "GPU buffer creation failed";
            return false;
        }
        return true;
    }

    /// The chosen plane of the last Decide: its normal index, offset bin and grid offset.
    struct Choice {
        bool valid = false;
        int cls = 0;
        int bin = 0;
        float t = 0.0f;
        SplitPlane plane{};
    };

    grid157::SceneDescriptor scene_{};
    std::vector<float> views_;                 ///< rows of (camera x, y, z, fov degrees)
    std::vector<spatial::Triangle> tris_;      ///< the bunny
    std::vector<Vector3> normals_;             ///< the 21 family-3 normals, the winner's class order
    std::vector<double> lo_, hi_;              ///< each normal's centroid projection range
    std::vector<std::uint8_t> valid_;          ///< 1 when that normal's range is not empty
    std::unique_ptr<grid157::Network> net_;
    grid157::Output out_{};
    Choice choice_{};
    SplitPlane aaPlane_{};
    bool baseValid_ = false;
    float radius_ = 0.25f;                     ///< half-size of the drawn planes (the bunny's)

    spatial::EvaluatorConfig cfg_{};           ///< the winner's tool defaults: 64 x 64 rays, Ct 1, Ci 1.2
    spatial::BuildArena arena_{};
    std::vector<Ray> rays_;
    std::vector<spatial::RayHit> hits_;
    std::vector<std::uint32_t> idx_;
    double chosenCost_ = -1.0;
    double baseCost_ = -1.0;

    FrameStats stats_{};
    FrameStats baselineStats_{};
    Camera3D camera_{};
    float aspect_ = 1.0f;
    Matrix viewProj_{};
    Vector3 eye_{};
    render::gl::GpuTimer timer_;

    unsigned int program_ = 0, vao_ = 0, vbo_ = 0;
    int vpLoc_ = -1, eyeLoc_ = -1, tintLoc_ = -1;
    bool loaded_ = false;
};

} // namespace

std::unique_ptr<SceneFeature> MakeGridClassifier157() { return std::make_unique<GridClassifierFeature157>(); }

} // namespace nosp::features
