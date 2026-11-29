// Idea 183 (curved occlusion field on large statues) as a runnable own-scene feature (plan_app_ports_180_183_205_212.md,
// section 2, "183"). Two meshes, the winner's dragon_res1 and armadillo (seed 1337), each with the held-out views of its
// timed run as the camera path (64 frames per view, the path turned 4 degrees out and back); a training session replaces
// them with its own mesh. The logic is in CurvedField179 (src/features/CurvedField179.cpp, copied from idea 179's tool,
// read only); this file times the two parts and draws the picture.
//   M: next mode (whole mesh, the curved field, the stored mask widened to the same error)   N: next mesh
// The baseline is the whole mesh (one draw), timed on its own in the same frame. Numbers are live and illustrative; the
// recorded result is in the feature's limit and in the decisions file.
#include "nosp/features/SceneFeature.hpp"

#include "nosp/features/CurvedField179.hpp"
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/render/gl/GlApi.hpp"

#include "raylib.h"
#include "raymath.h"
#include "rlgl.h"

#include <chrono>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

namespace nosp::features {

namespace {

constexpr double kMiB = 1024.0 * 1024.0;
constexpr Color kBackground{ 18, 20, 24, 255 }; ///< the GUI's background colour (GuiRunning.cpp)

constexpr float kWholeTint[3] = { 0.75f, 0.75f, 0.72f };
constexpr float kFieldTint[3] = { 0.90f, 0.62f, 0.40f };
constexpr float kMaskTint[3] = { 0.55f, 0.75f, 0.95f };

class CurvedFieldFeature183 final : public SceneFeature {
public:
    const char* Id() const noexcept override { return "183"; }
    const char* Title() const noexcept override { return title_.c_str(); }
    const char* Summary() const noexcept override {
        return "Each 64-triangle unit of the mesh is scored from the camera's direction and distance by a curved field on the "
               "GPU, and the units it finds hidden are not drawn. M switches to a stored mask widened to the same error, or "
               "to the whole mesh.";
    }
    /// The recorded limit is on the decisions line (RecordedFor("183")); this line is the port's own note.
    const char* Limit() const noexcept override {
        return "Outside the trained distance range the whole mesh is drawn. "
               "Port note: a compute pass scores here; the recorded run used a vertex pass (same arithmetic).";
    }

    bool Load(const scene::WinnerScene& /*scene*/, std::string& error, const ProgressFn& progress) override {
        Unload();
        if (!render::gl::api.loaded) {
            error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
            return false;
        }
        const std::vector<CurvedInputs183> all = CurvedRecordedInputs183();
        for (std::size_t k = 0; k < all.size(); ++k) {
            if (progress) progress("183 " + all[k].name, 0.5f * static_cast<float>(k) / static_cast<float>(all.size()));
            auto mesh = std::make_unique<CurvedField179>();
            std::string err;
            if (mesh->Load(all[k], err, ProgressFn{})) {
                meshes_.push_back(std::move(mesh));
            } else {
                // A mesh that fails is skipped; the others stay. The reason goes to the mode line and the console.
                if (!skipped_.empty()) skipped_ += "; ";
                skipped_ += all[k].name + " (" + err + ")";
                std::printf("[NOSP] 183 %s skipped: %s\n", all[k].name.c_str(), err.c_str());
            }
        }
        if (meshes_.empty()) {
            error = "no mesh loads: " + skipped_;
            Unload();
            return false;
        }
        mesh_ = 0;
        mode_ = CurvedArm183::Field;
        stats_ = FrameStats{};
        stats_.objectsTotal = 1;
        baseStats_ = FrameStats{};
        loaded_ = true;
        UpdateTitle();
        std::printf("[NOSP] 183 extra memory: %.1f MB\n", static_cast<double>(ExtraMemoryBytes()) / kMiB);
        if (progress) progress("183 ready", 1.0f);
        return true;
    }

    void Unload() override {
        meshes_.clear();
        skipped_.clear();
        loaded_ = false;
    }

    std::size_t ExtraMemoryBytes() const noexcept override {
        std::size_t bytes = 0;
        for (const std::unique_ptr<CurvedField179>& m : meshes_) {
            if (m) bytes += m->ExtraBytes();
        }
        return bytes;
    }

    void Decide(const Camera3D& camera, float aspect) override {
        if (!loaded_) return;
        if (IsKeyPressed(KEY_M)) {
            mode_ = static_cast<CurvedArm183>((static_cast<int>(mode_) + 1) % 3);
            ResetLiveCounts();
            UpdateTitle();
        }
        if (IsKeyPressed(KEY_N)) {
            mesh_ = (mesh_ + 1) % meshes_.size();
            ResetLiveCounts();
            UpdateTitle();
        }
        view_.viewProj = PlainPipeline::ViewProjection(camera, aspect);
        view_.eye = camera.position;
        const auto t0 = std::chrono::steady_clock::now();
        Current().Decide(mode_, camera.position);
        stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
        stats_.objectsKept = 1;
        stats_.objectsTotal = 1;
    }

    void Submit() override {
        if (!loaded_) return;
        CurvedField179& field = Current();
        rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written

        // The baseline: the whole mesh, one draw, timed on its own.
        CurvedDraw183 whole = view_;
        std::memcpy(whole.tint, kWholeTint, sizeof whole.tint);
        baseTimer_.Begin();
        field.DrawWhole(whole);
        baseTimer_.End();
        baseStats_ = FrameStats{};
        baseStats_.objectsKept = 1;
        baseStats_.objectsTotal = 1;
        baseStats_.groupsDrawn = field.Units();
        baseStats_.trianglesDrawn = field.Triangles();
        baseStats_.gpuUs = baseTimer_.LastMicroseconds();

        // The chosen arm draws into a cleared target, so only its picture shows.
        ClearBackground(kBackground);
        CurvedDraw183 chosen = view_;
        const float* tint = mode_ == CurvedArm183::Field ? kFieldTint : mode_ == CurvedArm183::WidenedMask ? kMaskTint : kWholeTint;
        std::memcpy(chosen.tint, tint, sizeof chosen.tint);
        timer_.Begin();
        field.DrawArm(mode_, chosen); // the scoring pass (on a rescoring frame) is inside this figure
        timer_.End();
        field.CopyCounts(mode_); // untimed: records the counts only when the drawn list changed
        stats_.gpuUs = timer_.LastMicroseconds();
        const CurvedCounts183 counts = field.ReadBackLagged();
        stats_.groupsDrawn = static_cast<std::size_t>(counts.units);
        stats_.trianglesDrawn = counts.triangles;
        const bool fallback = field.LastFallback();
        if (fallback != lastFallback_) { // the title text is rebuilt only when it changes, never every frame
            lastFallback_ = fallback;
            UpdateTitle();
        }
    }

    const FrameStats& Stats() const noexcept override { return stats_; }

    const char* KeysHelp() const noexcept override { return "M: next mode   N: next mesh"; }

    bool OwnScene() const noexcept override { return true; }
    std::size_t OwnPathLength() const noexcept override {
        const CurvedField179* m = Mesh();
        return m == nullptr ? 0 : m->Views().size() * static_cast<std::size_t>(kCurvedPathFrames183);
    }
    bool CameraAt(std::size_t frame, Camera3D& out) const noexcept override {
        const CurvedField179* m = Mesh();
        if (m == nullptr) return false;
        const std::vector<HeldView183>& views = m->Views();
        const std::size_t view = frame / static_cast<std::size_t>(kCurvedPathFrames183);
        if (view >= views.size()) return false;
        out = CurvedPathCamera183(views[view], static_cast<int>(frame % static_cast<std::size_t>(kCurvedPathFrames183)));
        return true;
    }
    const FrameStats* OwnBaselineStats() const noexcept override { return loaded_ ? &baseStats_ : nullptr; }
    const char* OwnBaselineName() const noexcept override { return "the whole mesh (one draw, back faces culled)"; }

    /// The live counts since the start, as panel rows (shown, not recorded in the winner's record), for the arm on show.
    void LiveRows(std::vector<std::string>& rows) const override {
        const CurvedField179* m = Mesh();
        if (m == nullptr || mode_ == CurvedArm183::Whole) return;
        if (!m->Usable(mode_)) {
            rows.push_back("this mode is not available: " + m->WhyNot(mode_));
            return;
        }
        rows.push_back("rescorings: " + std::to_string(m->Rescorings(mode_)) + " of " + std::to_string(m->Frames(mode_)) +
                       " frames; frames drawn whole (outside the trained range): " + std::to_string(m->Fallbacks(mode_)));
        // No counted triangles yet (the first frames after load, or after N or M): the share would read 100 %.
        if (stats_.trianglesDrawn == 0) {
            rows.push_back("triangles skipped: counting...");
            return;
        }
        const double total = static_cast<double>(m->Triangles());
        const double skipped = total > 0.0 ? 100.0 * (1.0 - static_cast<double>(stats_.trianglesDrawn) / total) : 0.0;
        rows.push_back("triangles skipped: " + std::to_string(static_cast<int>(skipped + 0.5)) + " %");
    }

private:
    CurvedField179& Current() const { return *meshes_[mesh_]; }

    /// On N or M: the shown mesh's lagged count read starts again, and the panel's counts are cleared.
    void ResetLiveCounts() {
        if (mesh_ < meshes_.size() && meshes_[mesh_]) meshes_[mesh_]->ResetCounts();
        stats_.trianglesDrawn = 0;
        stats_.groupsDrawn = 0;
    }
    const CurvedField179* Mesh() const noexcept { return loaded_ && mesh_ < meshes_.size() ? meshes_[mesh_].get() : nullptr; }

    /// The title: "183 curved field: <mesh>, <mode>", plus the fallback note while a fallback frame is drawn. The live
    /// counts are in LiveRows.
    void UpdateTitle() {
        const CurvedField179* m = Mesh();
        std::string text = "183 curved field: ";
        text += m != nullptr ? m->Name() : std::string("(not loaded)");
        text += ", ";
        switch (mode_) {
        case CurvedArm183::Whole: text += "whole mesh"; break;
        case CurvedArm183::Field: text += "curved field"; break;
        case CurvedArm183::WidenedMask: text += "widened stored mask"; break;
        }
        if (m != nullptr && mode_ != CurvedArm183::Whole && m->LastFallback()) {
            text += ", whole mesh drawn (outside the trained range)";
        }
        title_ = text;
    }

    std::vector<std::unique_ptr<CurvedField179>> meshes_; ///< the meshes that loaded
    std::string skipped_;                                 ///< the meshes that did not load, with their reasons
    CurvedDraw183 view_{};
    CurvedArm183 mode_ = CurvedArm183::Field;
    std::size_t mesh_ = 0;
    bool loaded_ = false;
    bool lastFallback_ = false;      ///< the fallback state the title was last built for
    std::string title_ = "183 curved field";
    FrameStats stats_{};
    FrameStats baseStats_{};
    render::gl::GpuTimer baseTimer_;
    render::gl::GpuTimer timer_;
};

} // namespace

std::unique_ptr<SceneFeature> MakeCurvedField183() { return std::make_unique<CurvedFieldFeature183>(); }

} // namespace nosp::features
