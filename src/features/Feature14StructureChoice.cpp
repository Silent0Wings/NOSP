// Winner 14 as a runnable feature (batch 2, owner 2026-11-21): the per-view structure choice, own scene (the bunny).
//   Decide (CPU): the view's 64 x 64 ray grid through every counted structure (StructureChoice14, the winner's kernel);
//     the cheapest is the pick. The counted cost of the pick and of tinybvh alone (the best single structure) is FrameStats.
//   Submit (GPU): the bunny, drawn with the plain shading. The picture does not change with the choice: the choice is a
//     count of work, not a speed, so the timer covers only the bunny's draw.
//   Overlay (in the scene's texture, bottom right): the counted cost of every structure for this view, as a bar list
//     (percent of tinybvh alone), the pick, and the gain. The GUI panel does not show counted costs yet.
// The record (owner_decisions items 133, 138): the counted gain is in-sample and timed checks found no time gain.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/DataRoot.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/StructureChoice14.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include "raylib.h"
#include "rlgl.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <deque>
#include <filesystem>
#include <fstream>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

namespace nosp::features {

namespace {

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uVp;
out vec3 vWorld;
void main() {
    vWorld = aPos;
    gl_Position = uVp * vec4(aPos, 1.0);
}
)";

// The plain pipeline's shading (lambert, flat normals from screen derivatives), one tint: the bunny.
constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
uniform vec3 uEye;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(vec3(0.90, 0.62, 0.40) * (0.22 + 0.78 * d), 1.0);
}
)";

// The overlay's colours (the app's panel colours).
const Color kPickColor{ 255, 165, 0, 255 };   // ORANGE
const Color kBaseColor{ 140, 140, 140, 255 }; // gray
const Color kRowColor{ 200, 200, 200, 255 };  // light gray
const Color kBarColor{ 100, 160, 220, 255 };  // blue

constexpr double kBarCapPercent = 300.0; ///< bars stop at three times tinybvh's cost (bruteforce is far above)

class StructureChoiceFeature14 final : public SceneFeature {
public:
    ~StructureChoiceFeature14() override { StopWorker(); }
    const char* Id() const noexcept override { return "14"; }
    const char* Title() const noexcept override { return "14 per-view structure choice"; }
    const char* Summary() const noexcept override {
        return "Each view traces its ray grid through every structure with one counted kernel and keeps the cheapest; "
               "the picture is the bunny, the choice is a count of work, not a speed.";
    }
    const char* Limit() const noexcept override {
        return "Counted, not timed, and in-sample: the 5.7 % gain over tinybvh alone is chosen and scored on the same grid, "
               "and timed checks found no time gain.";
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        if (progress) progress("structure choice: reading the bunny and the recorded poses", 0.0f);
        std::vector<spatial::Triangle> tris;
        if (!LoadBunnyTriangles14(tris, error)) return false;
        if (!LoadRecordedPoses14(poses_, error)) return false;
        stored_.clear();
        storedFile_.clear();
        if (dataroot::ActiveFor("14")) {
            // An interactive session: the rays its tool traced, and the picks its tool stored (shown beside the live count).
            const dataroot::Session& ses = dataroot::ActiveSession();
            core_.SetRays(ses.rays > 0 ? static_cast<std::uint32_t>(ses.rays) : kRays14);
            LoadStoredPicks((std::filesystem::path(ses.root) / "03_picks" / "picks.csv").string());
        }

        if (progress) progress("structure choice: building the structures (once)", 0.3f);
        if (!core_.Build(tris, error)) return false;

        if (progress) progress("structure choice: GPU buffers", 0.9f);
        std::vector<float> positions;
        positions.reserve(tris.size() * 9);
        for (const spatial::Triangle& t : tris) {
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                positions.push_back(v.x);
                positions.push_back(v.y);
                positions.push_back(v.z);
            }
        }
        program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
        if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
            program_ = 0;
            error = "the bunny shader failed to build (see the log above)";
            Unload();
            return false;
        }
        vpLoc_ = rlGetLocationUniform(program_, "uVp");
        eyeLoc_ = rlGetLocationUniform(program_, "uEye");

        vao_ = rlLoadVertexArray();
        rlEnableVertexArray(vao_);
        positionVbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
        rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
        rlEnableVertexAttribute(0);
        rlDisableVertexArray();
        vertexCount_ = static_cast<int>(tris.size() * 3);
        positionBytes_ = positions.size() * sizeof(float);
        triangleCount_ = tris.size();
        if (vao_ == 0 || positionVbo_ == 0) {
            error = "GPU buffer creation failed";
            Unload();
            return false;
        }
        stats_ = FrameStats{};
        baseline_ = FrameStats{};
        stats_.objectsTotal = baseline_.objectsTotal = 1;
        for (std::size_t i = 0; i < OwnPathLength(); ++i) pathKeys_.push_back(KeyOf(PathCamera(i)));
        memoryBytes_ = core_.MemoryUsage() + positionBytes_;
        if (progress) progress("structure choice: ready", 1.0f);
        loaded_ = true;
        worker_ = std::thread([this] { WorkerLoop(); }); // counting runs here, off the render thread
        std::printf("[NOSP] 14 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / (1024.0 * 1024.0));
        return true;
    }

    void Unload() override {
        if (positionVbo_ != 0) rlUnloadVertexBuffer(positionVbo_);
        if (vao_ != 0) rlUnloadVertexArray(vao_);
        if (program_ != 0) rlUnloadShaderProgram(program_);
        positionVbo_ = vao_ = program_ = 0;
        StopWorker();
        core_ = StructureChoice14{};
        {
            std::lock_guard<std::mutex> lock(mu_);
            cache_.clear();
            queued_.clear();
            jobs_.clear();
        }
        pathKeys_.clear();
        shown_ = spatial::StructureViewResult{};
        status_.clear();
        started_ = false;
        cursor_ = 0;
        nextIndex_ = -1;
        poses_.clear();
        positionBytes_ = 0;
        memoryBytes_ = 0;
        triangleCount_ = 0;
        loaded_ = false;
    }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override { return poses_.size() / kPathStride14; }
    /// The frame index is not used: the shown view moves on only when the next view's count is ready, so each shown
    /// view has its counts. The first view is counted before the first frame (at load).
    bool CameraAt(std::size_t /*frame*/, Camera3D& out) const noexcept override {
        if (!loaded_ || pathKeys_.empty()) return false;
        const std::size_t n = pathKeys_.size();
        if (!started_) {
            started_ = true;
            cursor_ = 0;
            Request(pathKeys_[0], PathCamera(0), 0);
            std::unique_lock<std::mutex> lock(mu_);
            done_.wait(lock, [this] { return cache_.count(pathKeys_[0]) != 0; });
        }
        const std::size_t next = (cursor_ + 1) % n;
        Request(pathKeys_[next], PathCamera(next), static_cast<long>(next));
        nextIndex_ = static_cast<long>(next);
        Entry ready;
        if (Find(pathKeys_[next], ready)) cursor_ = next;
        out = PathCamera(cursor_);
        return true;
    }

    const FrameStats* OwnBaselineStats() const noexcept override { return loaded_ ? &baseline_ : nullptr; }
    const char* OwnBaselineName() const noexcept override { return "tinybvh alone"; }

    /// The bytes this feature keeps beyond the scene: the exported structures, the ray grid and scratch (CPU), and the
    /// bunny's vertex buffer (GPU). The plain pipeline keeps none of these.
    std::size_t ExtraMemoryBytes() const noexcept override { return memoryBytes_; }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        const auto t0 = std::chrono::steady_clock::now();
        viewProj_ = PlainPipeline::ViewProjection(camera, aspect);
        eye_ = camera.position;
        // Lookup only: the worker does the counting. A view not yet counted shows the last counted one.
        const CameraKey key = KeyOf(camera);
        Entry found;
        const bool ready = Find(key, found);
        if (ready) {
            shown_ = found.result;
            shownCountUs_ = found.countUs;
            shownIndex_ = found.pathIndex;
        } else {
            Request(key, camera, -1); // a free camera's view; path views are requested by CameraAt
        }
        // decideUs is the lookup on this (render) thread; the counting time of the shown view is shown separately.
        const double decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();

        const spatial::StructureViewResult& r = shown_;
        const spatial::EntrantCost& pick = r.costs[r.winner];
        const spatial::EntrantCost& base = r.costs[kBaselineId14];
        const bool counted = pick.status == spatial::ExportStatus::Ok && base.status == spatial::ExportStatus::Ok;
        for (FrameStats* s : { &stats_, &baseline_ }) {
            s->decideUs = decideUs;
            s->objectsKept = 1;
            s->objectsTotal = 1;
            s->groupsDrawn = 1;
            s->trianglesDrawn = triangleCount_;
        }
        stats_.countedCost = counted ? pick.composite : -1.0;
        baseline_.countedCost = counted ? base.composite : -1.0;
        const std::size_t n = pathKeys_.size();
        Entry nextEntry;
        const bool nextWaiting = nextIndex_ >= 0 && !Find(pathKeys_[static_cast<std::size_t>(nextIndex_)], nextEntry);
        if (shownIndex_ >= 0) {
            std::snprintf(nameBuf_, sizeof(nameBuf_),
                          "traversal cost (counted, %u x %u rays, the chosen structure; view %ld of %zu, counted in %.0f ms)",
                          core_.Rays(), core_.Rays(), shownIndex_ + 1, n, shownCountUs_ / 1000.0);
            std::snprintf(baseNameBuf_, sizeof(baseNameBuf_),
                          "traversal cost (counted, %u x %u rays, tinybvh alone; view %ld of %zu)", core_.Rays(), core_.Rays(),
                          shownIndex_ + 1, n);
            const std::string shownText = "Showing view " + std::to_string(shownIndex_ + 1) + " of " + std::to_string(n);
            status_ = nextWaiting ? shownText + "; counting view " + std::to_string(nextIndex_ + 1) + "..."
                                  : shownText + ", counted in " + std::to_string(static_cast<long>(shownCountUs_ / 1000.0)) + " ms";
        } else {
            std::snprintf(nameBuf_, sizeof(nameBuf_), "traversal cost (counted, %u x %u rays, the chosen structure; free view)",
                          core_.Rays(), core_.Rays());
            std::snprintf(baseNameBuf_, sizeof(baseNameBuf_), "traversal cost (counted, %u x %u rays, tinybvh alone; free view)",
                          core_.Rays(), core_.Rays());
            status_ = ready ? "Free camera: this view counted in " + std::to_string(static_cast<long>(found.countUs / 1000.0)) + " ms"
                            : std::string("Free camera: counting this view...");
        }
        stats_.countedCostName = nameBuf_;
        baseline_.countedCostName = baseNameBuf_;
    }

    void Submit() override {
        if (!loaded_) return;
        using namespace render::gl;
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
        timer_.Begin();
        // Raylib's own state is restored after the draw: depth test stays on (its default), culling is off again.
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao_);
        rlDrawVertexArray(0, vertexCount_);
        rlDisableVertexArray();
        rlDisableShader();
        timer_.End();
        stats_.gpuUs = timer_.LastMicroseconds();

        // The overlay goes into this texture after the bunny (2D, raylib's batch; the texture is flipped by the GUI).
        // Its quads are flushed with depth test off, then the state is put back as raylib left it.
        rlDisableDepthTest();
        rlDisableBackfaceCulling();
        DrawOverlay();
        rlDrawRenderBatchActive();
        rlDisableDepthTest(); // 2D (the panel is drawn after this) is not depth-tested; culling off again
        rlDisableBackfaceCulling();
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

private:
    /// The per-structure bar list and the pick, in the bottom-right corner of the texture being drawn.
    void DrawOverlay() const {
        const spatial::StructureViewResult& r = shown_;
        const spatial::EntrantCost& base = r.costs[kBaselineId14];
        if (base.status != spatial::ExportStatus::Ok || base.composite <= 0.0) return;
        const int texW = rlGetFramebufferWidth(); // the texture being drawn (BeginTextureMode sets it)
        const int texH = rlGetFramebufferHeight();

        std::vector<std::uint16_t> ids;
        for (std::uint16_t id = 0; id < static_cast<std::uint16_t>(spatial::kEntrantCount); ++id) {
            if (r.costs[id].status == spatial::ExportStatus::Ok) ids.push_back(id);
        }
        const int rowH = 22;
        const int boxW = 460;
        const bool storedRow = !stored_.empty();
        const int boxH = 30 + rowH * static_cast<int>(ids.size()) + 74 + (storedRow ? 22 : 0);
        const int x0 = std::max(10, texW - boxW - 20);
        const int y0 = std::max(10, texH - boxH - 20);
        DrawRectangle(x0, y0, std::min(boxW, texW - x0 - 10), boxH, Color{ 0, 0, 0, 170 });

        int y = y0 + 8;
        DrawText("Counted cost per structure, this view (work, not time)", x0 + 10, y, 16, RAYWHITE);
        y += 26;
        const int nameX = x0 + 10, barX = x0 + 150, barW = 170, valueX = x0 + 335;
        for (std::uint16_t id : ids) {
            const spatial::EntrantCost& c = r.costs[id];
            const double percent = 100.0 * c.composite / base.composite;
            const double fill = std::min(percent, kBarCapPercent) / kBarCapPercent;
            const bool isPick = id == r.winner;
            const Color textColor = isPick ? kPickColor : (id == kBaselineId14 ? kBaseColor : kRowColor);
            DrawText(std::string(spatial::EntrantName(id)).c_str(), nameX, y + 2, 15, textColor);
            DrawRectangle(barX, y + 4, barW, 12, Color{ 60, 60, 60, 255 });
            DrawRectangle(barX, y + 4, static_cast<int>(barW * fill), 12, isPick ? kPickColor : kBarColor);
            DrawText(TextFormat("%.0f %%", percent), valueX, y + 2, 15, textColor);
            y += rowH;
        }
        y += 4;
        // Every structure at the same cost: no ray of the grid meets a triangle (the bunny is smaller than the ray spacing
        // from far away), so the pick is the lowest id by the tie rule. Said plainly, not as a gain.
        bool allSame = true;
        for (std::uint16_t id : ids) allSame = allSame && r.costs[id].composite == base.composite;
        if (allSame) {
            DrawText("Tie: every structure costs the same here (no ray meets the mesh).", x0 + 10, y, 16, kPickColor);
        } else {
            const double gain = 100.0 * (1.0 - r.costs[r.winner].composite / base.composite);
            DrawText(TextFormat("Picked: %s, %.2f %% below tinybvh alone", std::string(spatial::EntrantName(r.winner)).c_str(), gain),
                     x0 + 10, y, 16, kPickColor);
        }
        y += 22;
        if (storedRow) {
            // the session tool's own result for this pose (stored when the session was made), against the live count above
            const std::size_t pose = shownIndex_ >= 0 ? static_cast<std::size_t>(shownIndex_) * kPathStride14 : stored_.size();
            if (pose < stored_.size() && stored_[pose] >= 0) {
                const bool same = stored_[pose] == static_cast<int>(r.winner);
                DrawText(TextFormat("Session tool: %s (%s)",
                                    std::string(spatial::EntrantName(static_cast<std::uint16_t>(stored_[pose]))).c_str(),
                                    same ? "agrees" : "differs"),
                         x0 + 10, y, 15, same ? GREEN : kPickColor);
            } else {
                DrawText("Stored picks cover the session's own views, not a free camera.", x0 + 10, y, 15, kRowColor);
            }
            y += 22;
        }
        DrawText("In-sample on the winner's views. Bars are capped at 300 %.", x0 + 10, y, 14, kRowColor);
        y += 18;
        DrawText(status_.c_str(), x0 + 10, y, 14, kRowColor);
    }

    /// The session tool's picks (03_picks/picks.csv: view, winner id, ...) by pose index; -1 where a row is missing.
    void LoadStoredPicks(const std::string& file) {
        std::ifstream in(file);
        std::string line;
        std::getline(in, line); // header
        while (std::getline(in, line)) {
            const std::size_t a = line.find(',');
            const std::size_t b = a == std::string::npos ? a : line.find(',', a + 1);
            if (b == std::string::npos) continue;
            try {
                const std::size_t view = static_cast<std::size_t>(std::stoul(line.substr(0, a)));
                const int id = std::stoi(line.substr(a + 1, b - a - 1));
                if (view >= stored_.size()) stored_.resize(view + 1, -1);
                stored_[view] = id;
            } catch (...) {
            }
        }
        storedFile_ = file;
    }

    /// Camera -> counted result: each view is counted once (seven structures, 4096 rays each), by the worker.
    using CameraKey = std::array<float, 10>;
    static constexpr std::size_t kCacheLimit = 4096;
    static CameraKey KeyOf(const Camera3D& c) {
        return CameraKey{ c.position.x, c.position.y, c.position.z, c.target.x, c.target.y, c.target.z,
                          c.up.x, c.up.y, c.up.z, c.fovy };
    }
    struct Entry {
        spatial::StructureViewResult result{};
        double countUs = 0.0; ///< the counting time of this view (on the worker)
        long pathIndex = -1;  ///< index on the path, -1 for a free camera
    };
    struct Job {
        CameraKey key{};
        Camera3D camera{};
        long pathIndex = -1;
    };
    Camera3D PathCamera(std::size_t i) const { return poses_[i * kPathStride14].camera; }

    /// Queue a view to be counted (no-op when counted or queued). Called on the render thread.
    void Request(const CameraKey& key, const Camera3D& camera, long pathIndex) const {
        std::lock_guard<std::mutex> lock(mu_);
        if (cache_.size() >= kCacheLimit || cache_.count(key) != 0 || queued_.count(key) != 0) return;
        queued_.insert(key);
        jobs_.push_back(Job{ key, camera, pathIndex });
        cv_.notify_one();
    }
    bool Find(const CameraKey& key, Entry& out) const {
        std::lock_guard<std::mutex> lock(mu_);
        const auto it = cache_.find(key);
        if (it == cache_.end()) return false;
        out = it->second;
        return true;
    }
    /// The worker: counts the queued views one at a time on its own thread (no GL calls here).
    void WorkerLoop() {
        std::unique_lock<std::mutex> lock(mu_);
        for (;;) {
            cv_.wait(lock, [this] { return stop_ || !jobs_.empty(); });
            if (stop_) return;
            const Job job = jobs_.front();
            jobs_.pop_front();
            lock.unlock();
            const auto t0 = std::chrono::steady_clock::now();
            core_.Evaluate(job.camera);
            Entry e;
            e.result = core_.Result();
            e.countUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
            e.pathIndex = job.pathIndex;
            lock.lock();
            if (cache_.size() < kCacheLimit) cache_.emplace(job.key, e);
            queued_.erase(job.key);
            done_.notify_all();
        }
    }
    void StopWorker() {
        {
            std::lock_guard<std::mutex> lock(mu_);
            stop_ = true;
        }
        cv_.notify_all();
        if (worker_.joinable()) worker_.join();
        std::lock_guard<std::mutex> lock(mu_);
        stop_ = false;
    }

    StructureChoice14 core_;                ///< used by the worker only (built at load, before the worker starts)
    spatial::StructureViewResult shown_{};  ///< the view on screen: the last counted one
    double shownCountUs_ = 0.0;
    long shownIndex_ = -1;
    std::vector<int> stored_;     ///< a session: the tool's stored winner id per pose (empty for the recorded run)
    std::string storedFile_;
    mutable long nextIndex_ = -1;                   ///< the next path view being counted
    mutable std::mutex mu_;
    mutable std::condition_variable cv_;    ///< wakes the worker
    mutable std::condition_variable done_;  ///< wakes CameraAt while the first view is counted
    mutable std::deque<Job> jobs_;
    mutable std::set<CameraKey> queued_;
    mutable std::map<CameraKey, Entry> cache_;
    bool stop_ = false;                     ///< guarded by mu_
    std::thread worker_;
    std::vector<CameraKey> pathKeys_;
    mutable bool started_ = false;          ///< CameraAt state (render thread)
    mutable std::size_t cursor_ = 0;        ///< the path view shown (render thread)
    std::string status_;
    char nameBuf_[200] = {};
    char baseNameBuf_[200] = {};
    std::vector<camera::OrbitPose> poses_;
    FrameStats stats_{};
    FrameStats baseline_{};
    Matrix viewProj_{};
    Vector3 eye_{};
    render::gl::GpuTimer timer_;
    std::size_t memoryBytes_ = 0;

    unsigned int program_ = 0, vao_ = 0, positionVbo_ = 0;
    int vpLoc_ = -1, eyeLoc_ = -1;
    int vertexCount_ = 0;
    std::size_t positionBytes_ = 0;
    std::size_t triangleCount_ = 0;
    bool loaded_ = false;
};

} // namespace

std::unique_ptr<SceneFeature> MakeStructureChoice14() { return std::make_unique<StructureChoiceFeature14>(); }

} // namespace nosp::features
