// Idea 212's batched shared hide-mask cache as a runnable scene feature (plan_app_ports_180_183_205_212.md, section 212).
// Covers the winners 209 (one shared cache per mesh), 211 (its answers in one batched GPU call) and 212 (the batch on
// fresh camera paths, judged on mean frame time). The rule and its sources are described in SharedBatchCache212.cpp.
//
// The scene: one mesh with 160 or 640 copies. The recorded scenes are idea 209's S160_single and S640_single (read only,
// sha256-pinned). In interactive mode with a session active for 212, the session's own scene/ files are read instead
// (S160 and S640 as the session wrote them), with the session's manifest in place of the built-in pins.
// The camera path is the scene's mix_1 walk-through. Inputs are checked at Load; a missing or different file is an error,
// never a stand-in.
#pragma once

#include "nosp/Core.hpp"
#include "nosp/features/SceneFeature.hpp" // ProgressFn
#include "nosp/render/gl/GlApi.hpp"
#include "nosp/scene/WinnerScene.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::features {

/// A point or direction in the object's frame (plain floats, the winner's V3).
struct Point212 {
    float x = 0.0f, y = 0.0f, z = 0.0f;
};

/// The distance-aware zone of the shared rule (the winner's SharedZone; configs/many_copies_timed.json "zone").
struct SharedZone212 {
    double z0 = 2.0, d0 = 2.0, p = 1.0, zmax = 32.0, spo = 2.0, scale = 1.0;
};

/// The key of an object-frame eye: its distance shell, band and cell, the zone of the shell, and the distance in units.
struct SharedKeyInfo212 {
    std::uint64_t key = 0;
    float zone = 0.0f;
    double distU = 0.0;
};

/// The key of \p eyeObj about \p rig (object frame) for a mesh of unit radius \p unit (the winner's SharedKeyOf).
[[nodiscard]] SharedKeyInfo212 SharedKeyOf212(Point212 eyeObj, Point212 rig, float unit, const SharedZone212& z);
/// True when \p e lies in the validity ball of an entry at \p s with zone \p zone (the winner's SharedInside).
[[nodiscard]] bool SharedInside212(Point212 e, Point212 s, Point212 rig, float zone, const SharedZone212& z);
/// The zone (degrees) of a distance shell (the winner's SharedZoneOfShell).
[[nodiscard]] double SharedZoneOfShell212(std::int64_t shell, const SharedZone212& z);

/// The answer order of the distinct keys of one frame: screen size largest first, ties by the smaller copy index. Writes
/// the candidate indices of the first \p budget answers, in rank order (the winner's ranking).
void RankAnswers212(const std::vector<double>& screen, const std::vector<std::uint32_t>& copy, std::size_t budget,
                    std::vector<std::size_t>& ranked);

/// The cache: the per-object frustum test, the shared cache of the mesh's copies, and their draws. See the .cpp file comment.
class SharedBatchCache212 {
public:
    static constexpr std::uint32_t kBudget = 16;            ///< answers per frame (the winner's kBatchMax)
    static constexpr std::size_t kStoreBytes = std::size_t{ 64 } << 20; ///< command store of the answers (about)
    static constexpr std::size_t kMinSlots = 32;
    static constexpr std::size_t kMaxSlots = 2048;
    static constexpr std::size_t kTableSize = 8192;         ///< open-addressing table of the keys (a power of two)
    static constexpr std::uint32_t kRing = 4;               ///< frames of counts kept on the GPU
    static constexpr std::uint64_t kFrameLag = 3;           ///< ReadBackLagged reads the frame this many submits back

    /// Mode of the frame: the batched cache, or the per-object frustum baseline (every kept copy drawn whole).
    enum class Mode : std::uint8_t { Cache, Frustum };

    /// One frame's decisions (the winner's BatchCounts, with `served` = copies served by an answer and `answers` = the
    /// answers issued, one per distinct key).
    struct Counts {
        std::uint64_t kept = 0, hits = 0, heldHits = 0, misses = 0, answers = 0, served = 0, whole = 0;
        bool reset = false; ///< the store was emptied at the start of this frame
    };

    /// Draw counts: groups and triangles (of the copies drawn whole and of the lists drawn).
    struct Live {
        std::uint64_t groups = 0, triangles = 0;
    };

    SharedBatchCache212();
    ~SharedBatchCache212();
    SharedBatchCache212(const SharedBatchCache212&) = delete;
    SharedBatchCache212& operator=(const SharedBatchCache212&) = delete;

    /// Reads the scene (\p sceneName contains "640": 640 copies, otherwise 160), its mesh, its network and its path, and
    /// uploads them. With a session active for 212, the session's files are read (see the .cpp). Needs a window and
    /// render::gl::Load. False with \p error naming the first bad input.
    [[nodiscard]] bool Load(const std::string& sceneName, std::string& error, const ProgressFn& progress);

    /// One set of copies of one mesh (idea 213's mixed scenes hold nine such sets, one per mesh). Its files are checked as Load checks its own.
    struct CopySet212 {
        std::string name;                        ///< the set's name, for the messages (the mesh's name)
        std::vector<scene::SceneObject> objects; ///< the copies (their transforms); each object's mesh index is not read
        std::string meshPath;                    ///< the mesh's OBJ, repo-relative or absolute (render::ResolveAssetPath)
        std::string meshSha256;                  ///< the mesh's sha256 (the scene's pin)
        std::string poolKey;                     ///< the mesh's entry in idea 166's scene manifest (rig centre, unit radius, sha256)
        std::string manifestPath;                ///< the scene manifest holding poolKey, repo-relative or absolute; "" = idea 166's recorded manifest
        std::string networkPath;                 ///< the mesh's X149NET1 network, repo-relative or absolute
        std::string networkSha256;               ///< the network's sha256 pin
        std::size_t storeBytes = kStoreBytes;    ///< the byte budget of this set's answer store (a mixed scene shares one budget)
    };
    /// Uploads one set of copies of one mesh, with the same checks, GPU setup and counters as Load. Needs a window and
    /// render::gl::Load. False with \p error naming the first bad input (a missing file is named by its path).
    [[nodiscard]] bool LoadCopySet(const CopySet212& set, std::string& error, const ProgressFn& progress);
    void Unload();

    void SetMode(Mode m) noexcept { mode_ = m; }
    [[nodiscard]] Mode GetMode() const noexcept { return mode_; }

    /// CPU part: the frustum test, then (cache mode) each kept copy's lookup and the frame's ranked answers.
    void Decide(const Camera3D& camera, float aspect);
    /// GPU part: the frame's batched dispatch (cache mode), the draws, the counts copy, then the cache's update.
    void Submit();
    /// The baseline arm: every copy kept by the last Decide drawn whole, with no cache and no counts. Uses the last
    /// Decide's camera; the caller times it. Returns the groups and triangles drawn.
    [[nodiscard]] Live SubmitWhole();
    /// The counts of the frame read back kFrameLag frames ago (the GPU has finished it; no wait on the frame).
    [[nodiscard]] Live ReadBackLagged();

    /// The recorded camera path of the scene (mix_1): one frame per entry.
    [[nodiscard]] const std::vector<scene::PathFrame>& Path() const noexcept { return path_; }
    [[nodiscard]] const Counts& LastCounts() const noexcept { return counts_; }
    [[nodiscard]] const std::vector<std::uint32_t>& Kept() const noexcept { return kept_; }
    [[nodiscard]] std::size_t ObjectCount() const noexcept { return placed_.size(); }
    [[nodiscard]] std::size_t PartCount() const noexcept { return parts_; }
    [[nodiscard]] std::size_t SlotCount() const noexcept { return slots_; }
    [[nodiscard]] std::size_t SlotsUsed() const noexcept { return slots_ - freeSlots_.size(); }
    [[nodiscard]] std::uint64_t Resets() const noexcept { return resets_; }
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    /// CPU time of the frustum test (KeepObjects) in the last Decide, in microseconds.
    [[nodiscard]] double KeepUs() const noexcept { return keepUs_; }
    /// Bytes kept beyond the scene: the command store, the counts and their ring, the network and the part table.
    [[nodiscard]] std::size_t ExtraBytes() const noexcept;

    /// The view-projection of the last Decide (for the picture only).
    [[nodiscard]] const Matrix& ViewProjection() const noexcept { return viewProj_; }

    /// Test access (the same-answers check): one answer's fields, by slot, as of its Decide.
    struct AnswerView {
        Point212 eye{}, fwd{};
        float zone = 0.0f;
        std::uint64_t key = 0;
    };
    [[nodiscard]] AnswerView AnswerAt(std::uint32_t slot) const noexcept;
    [[nodiscard]] std::uint64_t KeyHashOfAnswers() const noexcept { return lastAnswerHash_; }

private:
    struct Entry {
        Point212 eye{}, fwd{};
        float zone = 0.0f;
        std::uint64_t key = 0;
    };
    struct Work {
        std::uint32_t copy = 0;
        Point212 eye{}, fwd{};
        std::uint64_t key = 0;
        double distU = 0.0;
        std::int32_t pair = -1; ///< its distinct key this frame (a miss)
        std::int32_t use = -1;  ///< the store slot it draws (held, table or this frame's answer); -1: drawn whole
    };
    struct Pair {
        std::uint64_t key = 0;
        std::uint32_t copy = 0; ///< the best asker (largest screen, ties the smaller copy)
        double screen = 0.0;
        float zone = 0.0f;
        Point212 eye{}, fwd{};
        std::int32_t fresh = -1; ///< its answer's slot this frame, -1 when not answered
    };

    bool TableFind(std::uint64_t key, std::int32_t& value) const noexcept;
    void TableSet(std::uint64_t key, std::uint32_t value) noexcept;
    /// The inputs of UploadCopies: the copies and the files the upload reads (Load fills them from the recorded run or a session).
    struct Upload {
        std::string label;                       ///< the mesh's name, for the progress text
        std::vector<scene::SceneObject> objects; ///< the copies (moved into the cache)
        std::string meshPath;                    ///< the mesh's path, resolved by render::ResolveAssetPath
        std::string meshLabel;                   ///< the mesh as the scene names it (for the messages)
        std::string meshNote;                    ///< text after the mesh's name in its missing-file error
        std::string meshSha256;                  ///< the pin of the mesh
        std::string poolKey;                     ///< the mesh's entry in the scene manifest
        std::string manifestRel;                 ///< the scene manifest, repo-relative
        std::string networkRel;                  ///< the network, repo-relative (empty for a session: read from the manifest)
        std::string networkSha256;               ///< the network's pin (empty for a session: read from the manifest)
        std::string networkNote;                 ///< text after the network's name in its missing-file error
        bool session = false;                    ///< a session's network: its path and pin come from the session
        std::size_t storeBytes = kStoreBytes;    ///< the byte budget of the answer store (Load always uses kStoreBytes)
    };
    /// The body shared by Load and LoadCopySet: reads the mesh, its manifest entry and its network, uploads the GPU
    /// buffers and sets up the store. Throws std::runtime_error with the first bad input.
    void UploadCopies(Upload& in, const ProgressFn& progress);
    void ResetCaches();
    void ReleaseGl();

    // Scene and inputs (host).
    std::string name_;
    std::vector<scene::PathFrame> path_;
    std::vector<scene::SceneObject> placed_;
    std::vector<std::array<float, 12>> tfs_; ///< per copy: rotation rows (row-major 3 x 3) and translation
    std::vector<std::uint32_t> kept_;
    Point212 rig_{};
    float unit_ = 1.0f;
    float zcut_ = 0.0f;
    std::uint32_t parts_ = 0;
    std::uint32_t tris_ = 0;
    std::uint32_t netIn_ = 0, netH1_ = 0, netH2_ = 0, netEmb_ = 0;
    SharedZone212 zone_;
    Mode mode_ = Mode::Cache;
    double keepUs_ = 0.0;

    // The store (GPU) and its tables (host).
    std::size_t slots_ = 0;
    std::vector<Entry> entries_;
    std::vector<std::uint32_t> freeSlots_;
    std::vector<std::int32_t> held_;             ///< per copy: the slot it last used
    std::vector<std::uint64_t> tableKeys_;       ///< open addressing, empty = ~0
    std::vector<std::uint32_t> tableVals_;

    // Per frame (reused: no allocation once the first frame has run).
    std::vector<Work> work_;
    std::vector<Pair> pairs_;
    std::vector<std::size_t> ranked_;
    std::vector<std::size_t> answered_;          ///< pair indices answered this frame, in rank order
    std::vector<double> screenOfPair_;
    std::vector<std::uint32_t> copyOfPair_;
    std::vector<std::uint32_t> listsOfRing_[kRing];
    std::uint64_t groupsWholeOfRing_[kRing] = {};
    std::uint64_t trisWholeOfRing_[kRing] = {};
    std::vector<std::uint32_t> readWords_;
    std::array<float, 8 * kBudget> poseWords_{};
    std::array<std::uint32_t, kBudget> slotWords_{};
    Counts counts_;
    std::uint64_t submitted_ = 0;
    std::uint64_t resets_ = 0;
    std::uint64_t lastAnswerHash_ = 0;
    Matrix viewProj_{};
    Vector3 eye_{};

    // GPU objects.
    unsigned int batchProgram_ = 0, copyProgram_ = 0, drawProgram_ = 0, clearProgram_ = 0;
    int batchPartCount_ = -1, batchTriBase_ = -1, batchRig_ = -1, batchUnit_ = -1, batchZcut_ = -1, copyWords_ = -1;
    int clearAnswers_ = -1, clearTriBase_ = -1;
    int drawVp_ = -1, drawModel_ = -1, drawTint_ = -1, drawEye_ = -1;
    unsigned int partTable_ = 0, weights_ = 0, embeddings_ = 0, vao_ = 0, positions_ = 0, indices_ = 0;
    unsigned int commandBuffer_ = 0, counterBuffer_ = 0, poseBuffer_ = 0, slotBuffer_ = 0;
    unsigned int statBuffers_[kRing] = {};
    std::size_t commandBytes_ = 0, counterBytes_ = 0;
    std::size_t extraBytes_ = 0;
    bool loaded_ = false;
};

} // namespace nosp::features
