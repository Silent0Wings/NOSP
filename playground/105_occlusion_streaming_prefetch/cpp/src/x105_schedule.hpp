#pragma once

// Idea 105 (predictive loading of tree nodes for scenes larger than GPU memory): the upload schedule the timing tool replays,
// as pure CPU code (no window, no GL). Plan: .ignore/implementation/plan_occlusion_streaming_prefetch.md, sections 3 and 4.
//
// The schedule is the simulation's upload log, one row per upload, written by scripts/prefetch_core.py. Its first
// non-comment line must be exactly kScheduleHeader; every other non-empty line starting with '#' is a comment. Each row has
// five fields: frame (unsigned integer), path (the camera path name, no commas), policy (the replay name, no commas), kind
// (critical or prefetch) and bytes (unsigned integer, at most the ring buffer size). Rows are grouped into runs by (path,
// policy); within a run, the rows of one frame form one FrameSpec whose critical uploads come before its prefetch uploads.

#include <cstddef>
#include <cstdint>
#include <random>
#include <span>
#include <string>
#include <vector>

namespace nosp::x105 {

/// The header line the schedule CSV must carry (after trimming).
inline constexpr const char* kScheduleHeader = "frame,path,policy,kind,bytes";

/// Critical: a node the frame needs that is not resident. Prefetch: a node loaded ahead of its need.
enum class UploadKind : std::uint8_t { Critical = 0, Prefetch = 1 };

/// One parsed row of the schedule.
struct ScheduleRow {
    std::uint32_t frame = 0;
    std::string path;
    std::string policy;
    UploadKind kind = UploadKind::Critical;
    std::uint64_t bytes = 0;
};

/// One frame of one run. Its uploads are uploadBytes[critBegin, critBegin + critCount), then
/// uploadBytes[prefBegin, prefBegin + prefCount).
struct FrameSpec {
    std::uint32_t frame = 0;
    std::size_t critBegin = 0;
    std::size_t critCount = 0;
    std::size_t prefBegin = 0;
    std::size_t prefCount = 0;
    std::uint64_t criticalBytes = 0;
    std::uint64_t prefetchBytes = 0;
};

/// One replay: the frames of one (path, policy) pair, in increasing frame order. Frames are indices into Schedule::frames.
struct RunSpec {
    std::string path;
    std::string policy;
    std::size_t frameBegin = 0;
    std::size_t frameCount = 0;
};

/// The whole schedule. Everything is sized once by ReadScheduleText; the timing loop only reads it.
struct Schedule {
    std::vector<RunSpec> runs;
    std::vector<FrameSpec> frames;
    std::vector<std::uint64_t> uploadBytes; ///< flat, per frame: critical uploads, then prefetch uploads
    std::size_t rowCount = 0;
};

/// Unsigned decimal, no sign, no spaces, no overflow. False when \p s is not one.
[[nodiscard]] bool ParseU64(const std::string& s, std::uint64_t& out) noexcept;

/// As ParseU64, and the value must fit in 32 bits.
[[nodiscard]] bool ParseU32(const std::string& s, std::uint32_t& out) noexcept;

/// Parses one schedule row. \p budgetBytes is the largest allowed bytes value. False with \p err naming the bad field.
[[nodiscard]] bool ParseScheduleLine(const std::string& line, std::uint64_t budgetBytes, ScheduleRow& row,
                                     std::string& err);

/// Reads a whole schedule text: header, comments, rows, then groups the rows into runs and frames (stable, so the rows of
/// one frame keep their file order within each kind). False with \p err naming the line on the first bad line.
[[nodiscard]] bool ReadScheduleText(const std::string& text, std::uint64_t budgetBytes, Schedule& out, std::string& err);

/// Fills \p order with 0..n-1 in a random order (Fisher-Yates on \p rng). Does not allocate.
void ShuffleIndices(std::mt19937& rng, std::span<std::size_t> order) noexcept;

/// Median of \p values (sorts them in place). The mean of the two middle values for an even count, 0 for none.
[[nodiscard]] double Median(std::vector<double>& values);

} // namespace nosp::x105
