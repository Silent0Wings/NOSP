#pragma once

// Idea 126 (free-view predictive cell masks): the pure CPU core of the timing tool. Vectors and poses, cells with their
// bounding sphere and back-face normal cone, the range builder over tree-ordered cells, the bucket table and its nearest
// lookup, motion extrapolation and the tolerance rule, the lock-free triple slot that hands values between two threads, and
// the readers of the flow's tables. Plan: .ignore/implementation/plan_free_view_predictive_masks.md, sections 3 and 4.
//
// Table formats (written by the flow, read here; little-endian, no header beyond what is listed):
//   bucket_centres.csv  columns bucket,x,y,z,dx,dy,dz (bucket space: (position - rig) / unit radius, unit view direction).
//   buckets.bin         K x groups bytes (the flow's masks, group order): checked for its size only.
//   bucket_ranges.bin   per bucket: uint32 n, then n x (uint32 begin, uint32 end): spans of TREE POSITIONS, [begin, end).
//                       Read by ReadSpanTable.
//   constant.bin        one byte per group (group order), 1 = draw; the tool maps it to tree positions.
//   tri_order.bin       uint32 per triangle: the mesh triangle id at each draw position (tree order); a permutation.
//   CSV tables          '#' lines are comments; the first other line is the column header, matched by name.

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::x126 {

constexpr float kPi = 3.14159265358979f;

/// Monotonic clock in nanoseconds (steady_clock).
[[nodiscard]] inline std::uint64_t NowNs() noexcept {
    return static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

// ---- vectors and poses -----------------------------------------------------------------------------------------

struct V3 {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

[[nodiscard]] inline V3 operator+(V3 a, V3 b) noexcept { return { a.x + b.x, a.y + b.y, a.z + b.z }; }
[[nodiscard]] inline V3 operator-(V3 a, V3 b) noexcept { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
[[nodiscard]] inline V3 operator*(V3 a, float s) noexcept { return { a.x * s, a.y * s, a.z * s }; }
[[nodiscard]] inline float Dot(V3 a, V3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
[[nodiscard]] inline V3 Cross(V3 a, V3 b) noexcept {
    return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
[[nodiscard]] inline float Length(V3 a) noexcept { return std::sqrt(Dot(a, a)); }
/// Unit vector, or (0, 0, 1) when the input is (numerically) zero.
[[nodiscard]] inline V3 Normalized(V3 a) noexcept {
    const float len = Length(a);
    return len > 1e-12f ? a * (1.0f / len) : V3{ 0.0f, 0.0f, 1.0f };
}

/// One camera pose: position, unit forward direction and unit up direction (mesh units).
struct Pose {
    V3 pos{};
    V3 fwd{ 0.0f, 0.0f, 1.0f };
    V3 up{ 0.0f, 1.0f, 0.0f };
};

/// Angle in degrees between two unit vectors.
[[nodiscard]] inline float AngleDeg(V3 a, V3 b) noexcept {
    const float c = std::clamp(Dot(a, b), -1.0f, 1.0f);
    return std::acos(c) * 180.0f / kPi;
}

/// Linear extrapolation of the position and the forward direction \p horizonFrames ahead. \p older is the pose two frames
/// before \p now; the velocity is (now - older) / 2 per frame. The up vector is kept (the walk never rolls).
[[nodiscard]] inline Pose Extrapolate(const Pose& now, const Pose& older, float horizonFrames) noexcept {
    const float h = 0.5f * horizonFrames;
    Pose p;
    p.pos = now.pos + (now.pos - older.pos) * h;
    p.fwd = Normalized(now.fwd + (now.fwd - older.fwd) * h);
    p.up = now.up;
    return p;
}

/// The tolerance rule: the predicted pose is usable when its position is within \p tolPos unit radii of the real one and its
/// forward direction within \p tolDeg degrees.
[[nodiscard]] inline bool WithinTolerance(const Pose& predicted, const Pose& actual, float tolPos, float unitRadius,
                                          float tolDeg) noexcept {
    const float dist = Length(predicted.pos - actual.pos);
    return dist <= tolPos * unitRadius && AngleDeg(predicted.fwd, actual.fwd) <= tolDeg;
}

// ---- cells -----------------------------------------------------------------------------------------------------

/// One cell (a group of triangles, in tree order). Triangles of a cell are contiguous in draw order, so its indices are one
/// contiguous range of the welded index buffer.
struct Cell {
    std::uint32_t firstTriangle = 0; ///< draw position of its first triangle
    std::uint32_t triangles = 0;
    std::uint32_t firstIndex = 0;    ///< 3 * firstTriangle
    std::uint32_t indexCount = 0;    ///< 3 * triangles
    V3 center{};                     ///< bounding sphere
    float radius = 0.0f;
    V3 axis{ 0.0f, 0.0f, 1.0f };     ///< unit axis of the normal cone
    float cosCone = 1.0f;            ///< cosine of the cone half-angle (covers every triangle normal)
    float sinCone = 0.0f;
    std::uint8_t removable = 0;      ///< 1 when every triangle is in a closed component (only then may it be culled)
};

/// Fits the bounding sphere and the normal cone of \p c from its triangles: \p normals one unit normal per triangle,
/// \p vertices three per triangle. A zero normal gives a half-angle of 180 degrees (never culled). Setup only.
void FitCell(Cell& c, std::span<const V3> normals, std::span<const V3> vertices, bool removable) noexcept;

/// True when every point of the cell is back-facing from \p eye, so the cell can be dropped without changing the image.
/// Conservative: the cone of the normals is tested against the sphere of the points. Cells that are not removable are
/// never culled.
[[nodiscard]] bool ConeCulled(const Cell& c, V3 eye) noexcept;

/// A span of cells [begin, end) in tree order.
struct CellSpan {
    std::uint32_t begin = 0;
    std::uint32_t end = 0;
};

// ---- ranges (glMultiDrawElements arguments) --------------------------------------------------------------------

/// Count and byte-offset arrays of one glMultiDrawElements call on the welded index buffer. Reserve before use: building
/// into a reserved list allocates nothing.
struct RangeList {
    std::vector<int> counts;
    std::vector<const void*> offsets;

    void Reserve(std::size_t n) {
        counts.reserve(n);
        offsets.reserve(n);
    }
};

/// Adds cells to a RangeList, merging neighbours that are adjacent in index space into one range.
class RangeBuilder {
public:
    RangeBuilder(RangeList& out, std::span<std::uint8_t> drawn) noexcept : out_(out), drawn_(drawn) {
        out_.counts.clear();
        out_.offsets.clear();
        std::fill(drawn_.begin(), drawn_.end(), std::uint8_t{ 0 });
    }

    /// Adds cell \p index (the cell \p c) as drawn.
    void Add(std::size_t index, const Cell& c) noexcept {
        if (c.triangles == 0) return;
        drawn_[index] = 1;
        kept_ += c.triangles;
        if (open_ && runFirst_ + runCount_ == c.firstIndex) {
            runCount_ += c.indexCount;
            return;
        }
        Flush();
        runFirst_ = c.firstIndex;
        runCount_ = c.indexCount;
        open_ = true;
    }

    /// Closes the last range. Returns the number of triangles kept.
    std::size_t Finish() noexcept {
        Flush();
        return kept_;
    }

private:
    void Flush() noexcept {
        if (!open_) return;
        out_.counts.push_back(static_cast<int>(runCount_));
        out_.offsets.push_back(reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst_) * sizeof(std::uint32_t)));
        open_ = false;
    }

    RangeList& out_;
    std::span<std::uint8_t> drawn_;
    bool open_ = false;
    std::uint32_t runFirst_ = 0;
    std::uint32_t runCount_ = 0;
    std::size_t kept_ = 0;
};

/// Ranges of the cells with keep[c] = 1 that are not cone-culled from \p eye (\p cone false: no culling). Returns the kept
/// triangle count. drawn[c] is set for every cell that goes into the list.
std::size_t BuildFromMask(std::span<const std::uint8_t> keep, std::span<const Cell> cells, V3 eye, bool cone,
                          std::span<std::uint8_t> drawn, RangeList& out) noexcept;

/// Ranges of the cells of the spans that are not cone-culled from \p eye (\p cone false: no culling). Same outputs as above.
std::size_t BuildFromSpans(std::span<const CellSpan> spans, std::span<const Cell> cells, V3 eye, bool cone,
                           std::span<std::uint8_t> drawn, RangeList& out) noexcept;

// ---- buckets ---------------------------------------------------------------------------------------------------

/// Weight of the view angle (radians) in the bucket distance, as the flow's DIR_WEIGHT (one radian = one unit radius).
constexpr float kDirWeight = 1.0f;

/// The up vector of a unit view direction: world up (0, 1, 0) projected off the view; straight down or up views use z.
/// The flow's _up_vectors, so the network sees the same features.
[[nodiscard]] V3 UpFromForward(V3 d) noexcept;

/// One bucket centre in the bucket space: (position - rig) / unit radius, and the unit view direction.
struct BucketCentre {
    V3 rel{};
    V3 dir{ 0.0f, 0.0f, 1.0f };
};

/// K view buckets: their centres, and their precomputed cell spans (tree positions) as range lists.
struct BucketTable {
    std::vector<BucketCentre> centres;
    std::vector<std::vector<CellSpan>> spans;
    std::size_t cells = 0;
};

/// Index of the bucket nearest to \p p: the distance of the bucket space, |rel - centre.rel| + kDirWeight * angle(dir, fwd).
/// Ties go to the lower index. K must be at least 1.
[[nodiscard]] std::size_t NearestBucket(const BucketTable& t, const Pose& p, V3 rig, float unitRadius) noexcept;

/// Reads bucket_centres.csv (columns bucket,x,y,z,dx,dy,dz; bucket ids 0..K-1 in order) into \p out.centres.
bool ReadBucketCentres(const std::string& path, BucketTable& out, std::string& err);

/// Checks buckets.bin (K rows of \p cells bytes, the flow's per-bucket masks; reported only, the tool draws the spans).
bool CheckBucketMaskFile(const std::string& path, std::size_t buckets, std::size_t cells, std::string& err);

/// Reads one span table (bucket_ranges.bin layout), checked against \p cells: every span inside [0, cells).
bool ReadSpanTable(const std::string& path, std::size_t cells, std::vector<std::vector<CellSpan>>& out, std::string& err);

// ---- readers ---------------------------------------------------------------------------------------------------

/// Reads a uint32 little-endian binary array of exactly \p count entries.
bool ReadUint32Array(const std::string& path, std::size_t count, std::vector<std::uint32_t>& out, std::string& err);

/// Reads the numeric columns \p columns (matched by name in the header) of a CSV, row-major, in the order given. '#' lines and
/// blank lines are skipped. Fails on a missing column, a non-number, or a short row.
bool ReadCsvColumns(const std::string& path, const std::vector<std::string>& columns, std::vector<double>& rowMajor,
                    std::size_t& rows, std::string& err);

// ---- hand-over between two threads -----------------------------------------------------------------------------

/// A lock-free single-slot hand-over with three buffers (the triple-buffer scheme). One writer thread and one reader thread.
/// The writer fills Writable() and calls Publish(); the reader calls Acquire(), which returns the newest published value (or
/// nullptr before the first publish). Neither side waits for the other. Intermediate values may be skipped (latest wins).
template <class T>
class TripleSlot {
public:
    explicit TripleSlot(const T& proto) : buf_{ proto, proto, proto } {}

    /// Writer: the buffer to fill next. Never the buffer the reader holds or the one published last.
    [[nodiscard]] T& Writable() noexcept { return buf_[write_]; }

    /// Writer: publishes the buffer last returned by Writable().
    void Publish() noexcept {
        const std::uint32_t old = back_.exchange(write_ | kDirty, std::memory_order_acq_rel);
        write_ = old & kIndexMask;
    }

    /// Reader: the newest published value. \p fresh is true when something was published since the last call. The pointer
    /// stays valid until the next call.
    [[nodiscard]] const T* Acquire(bool& fresh) noexcept {
        fresh = false;
        if ((back_.load(std::memory_order_acquire) & kDirty) != 0) {
            const std::uint32_t old = back_.exchange(read_, std::memory_order_acq_rel);
            read_ = old & kIndexMask;
            fresh = true;
            seen_ = true;
        }
        return seen_ ? &buf_[read_] : nullptr;
    }

private:
    static constexpr std::uint32_t kDirty = 4u;
    static constexpr std::uint32_t kIndexMask = 3u;

    std::array<T, 3> buf_;
    std::atomic<std::uint32_t> back_{ 1u };
    std::uint32_t write_ = 0u;
    std::uint32_t read_ = 2u;
    bool seen_ = false;
};

/// Request from the render thread to the mask worker: the pose predicted for \p targetFrame.
struct MaskRequest {
    std::uint32_t epoch = 0;
    std::uint32_t targetFrame = 0;
    Pose predicted{};
};

/// Mask published by the worker: the cells the network keeps at \p predicted (tau applied, non-removable cells always kept).
struct MaskMessage {
    std::uint32_t epoch = 0;
    std::uint32_t targetFrame = 0;
    std::uint64_t inferNs = 0;   ///< worker time for the network and the threshold
    Pose predicted{};
    std::vector<std::uint8_t> keep; ///< one byte per cell, sized once
};

} // namespace nosp::x126
