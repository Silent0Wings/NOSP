#include "nosp/spatial/PathSegmentation.hpp"

#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <iterator>
#include <limits>
#include <string>
#include <vector>

namespace nosp::spatial {

namespace {

/// Unit view direction (target - position) of a pose, computed in double.
/// Returns false for a zero-length direction, so the caller drops the angular
/// term for that step instead of dividing by zero.
bool ViewDirection(const camera::OrbitPose& pose, std::array<double, 3>& d) {
    const double dx = static_cast<double>(pose.target.x) - static_cast<double>(pose.position.x);
    const double dy = static_cast<double>(pose.target.y) - static_cast<double>(pose.position.y);
    const double dz = static_cast<double>(pose.target.z) - static_cast<double>(pose.position.z);
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    if (!(len > 0.0)) return false;
    d = { dx / len, dy / len, dz / len };
    return true;
}

bool IsFiniteVec(const Vector3& v) {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

/// Appends a 32-bit value in little-endian byte order (canonical, host-independent).
void AppendU32(std::vector<std::uint8_t>& bytes, std::uint32_t v) {
    for (int i = 0; i < 4; ++i) bytes.push_back(static_cast<std::uint8_t>((v >> (8 * i)) & 0xFFu));
}

void AppendF32(std::vector<std::uint8_t>& bytes, float v) {
    AppendU32(bytes, std::bit_cast<std::uint32_t>(v));
}

/// Decodes one lowercase or uppercase hex digit; returns 0xFF for anything else.
std::uint8_t HexNibble(char c) {
    if (c >= '0' && c <= '9') return static_cast<std::uint8_t>(c - '0');
    if (c >= 'a' && c <= 'f') return static_cast<std::uint8_t>(c - 'a' + 10);
    if (c >= 'A' && c <= 'F') return static_cast<std::uint8_t>(c - 'A' + 10);
    return 0xFFu;
}

/// SHA-256 of `bytes`, decoded from ComputeSha256Hex's hex digest into `out`.
bool DigestInto(const std::vector<std::uint8_t>& bytes, std::array<std::uint8_t, 32>& out) {
    const std::string hex = ComputeSha256Hex(std::span<const std::uint8_t>(bytes.data(), bytes.size()));
    if (hex.size() != 64) return false;
    for (std::size_t i = 0; i < 32; ++i) {
        const std::uint8_t hi = HexNibble(hex[2 * i]);
        const std::uint8_t lo = HexNibble(hex[2 * i + 1]);
        out[i] = static_cast<std::uint8_t>((hi << 4) | lo);
    }
    return true;
}

} // namespace

bool PathSegmentation::Build(std::span<const camera::OrbitPose> poses, float meshRadius,
                             const SegmentationConfig& cfg, PathSegmentation& out, std::string& err) {
    out = PathSegmentation{}; // refusal leaves `out` empty

    if (cfg.segments == 0) {
        err = "path segmentation: segment count must be >= 1";
        return false;
    }
    if (poses.size() > static_cast<std::size_t>(std::numeric_limits<std::uint32_t>::max())) {
        err = "path segmentation: too many poses";
        return false;
    }
    if (poses.size() < static_cast<std::size_t>(cfg.segments)) {
        err = "path segmentation: " + std::to_string(poses.size()) + " frames cannot fill " +
              std::to_string(cfg.segments) + " segments";
        return false;
    }
    if (!std::isfinite(meshRadius) || meshRadius <= 0.0f) {
        err = "path segmentation: meshRadius must be finite and > 0";
        return false;
    }
    if (!std::isfinite(cfg.angularWeight) || cfg.angularWeight < 0.0f) {
        err = "path segmentation: angularWeight must be finite and >= 0";
        return false;
    }
    for (std::size_t f = 0; f < poses.size(); ++f) {
        const camera::OrbitPose& p = poses[f];
        if (!IsFiniteVec(p.position) || !IsFiniteVec(p.target) || !IsFiniteVec(p.up)) {
            err = "path segmentation: pose " + std::to_string(f) + " is not finite";
            return false;
        }
    }

    const std::size_t frames = poses.size();
    const std::size_t segCount = static_cast<std::size_t>(cfg.segments);

    // Cumulative arc per frame in double. Step = translation + weighted angle
    // between consecutive unit view directions (a pure rotation still advances).
    std::vector<double> cum(frames, 0.0);
    std::array<double, 3> dPrev{};
    bool prevValid = ViewDirection(poses[0], dPrev);
    for (std::size_t f = 1; f < frames; ++f) {
        std::array<double, 3> dCur{};
        const bool curValid = ViewDirection(poses[f], dCur);

        const double ex = static_cast<double>(poses[f].position.x) - static_cast<double>(poses[f - 1].position.x);
        const double ey = static_cast<double>(poses[f].position.y) - static_cast<double>(poses[f - 1].position.y);
        const double ez = static_cast<double>(poses[f].position.z) - static_cast<double>(poses[f - 1].position.z);
        const double translation = std::sqrt(ex * ex + ey * ey + ez * ez);

        double angle = 0.0;
        if (prevValid && curValid) {
            const double dot = std::clamp(dPrev[0] * dCur[0] + dPrev[1] * dCur[1] + dPrev[2] * dCur[2], -1.0, 1.0);
            angle = std::acos(dot); // dot is clamped first, so acos never sees |x| > 1
        }
        cum[f] = cum[f - 1] + translation +
                 static_cast<double>(cfg.angularWeight) * static_cast<double>(meshRadius) * angle;

        dPrev = dCur;
        prevValid = curValid;
    }

    const double total = cum[frames - 1];
    out.frameArc_.resize(frames);
    if (total > 0.0) {
        for (std::size_t f = 0; f < frames; ++f) out.frameArc_[f] = static_cast<float>(cum[f] / total);
    } else {
        std::fill(out.frameArc_.begin(), out.frameArc_.end(), 0.0f);
    }

    // Segment boundaries: bound[s] is the first frame of segment s, bound[N] = F.
    std::vector<std::size_t> bound(segCount + 1, 0);
    bound[segCount] = frames;
    if (total > 0.0) {
        // Raw quantile cut: first frame whose arc reaches s/N.
        for (std::size_t s = 1; s < segCount; ++s) {
            const float thr = static_cast<float>(s) / static_cast<float>(segCount);
            const auto it = std::lower_bound(out.frameArc_.begin(), out.frameArc_.end(), thr);
            bound[s] = static_cast<std::size_t>(std::distance(out.frameArc_.begin(), it));
        }
        // Forward pass: strictly increasing, so every segment has a frame.
        for (std::size_t s = 1; s < segCount; ++s) bound[s] = std::max(bound[s], bound[s - 1] + 1);
        // Backward pass: leave room for the segments after s, so bound[s] <= F - (N - s).
        for (std::size_t s = segCount - 1; s >= 1; --s) bound[s] = std::min(bound[s], bound[s + 1] - 1);
    } else {
        // Zero total arc: equal frame counts, remainder to the last segment.
        const std::size_t base = frames / segCount;
        for (std::size_t s = 1; s < segCount; ++s) bound[s] = s * base;
    }

    out.segments_.reserve(segCount);
    for (std::size_t s = 0; s < segCount; ++s) {
        PathSegment seg;
        seg.firstFrame = static_cast<std::uint32_t>(bound[s]);
        seg.frameCount = static_cast<std::uint32_t>(bound[s + 1] - bound[s]);
        seg.arcStart = out.frameArc_[bound[s]];
        seg.arcEnd = (s + 1 < segCount) ? out.frameArc_[bound[s + 1]] : 1.0f;
        out.segments_.push_back(seg);
    }

    out.frameToSegment_.resize(frames);
    for (std::size_t s = 0; s < segCount; ++s) {
        for (std::size_t f = bound[s]; f < bound[s + 1]; ++f) {
            out.frameToSegment_[f] = static_cast<std::uint32_t>(s);
        }
    }

    // Fingerprint over canonical little-endian bytes: poses, config, segment table.
    std::vector<std::uint8_t> bytes;
    bytes.reserve(frames * 9 * 4 + 3 * 4 + segCount * 2 * 4);
    for (const camera::OrbitPose& p : poses) {
        AppendF32(bytes, p.position.x);
        AppendF32(bytes, p.position.y);
        AppendF32(bytes, p.position.z);
        AppendF32(bytes, p.target.x);
        AppendF32(bytes, p.target.y);
        AppendF32(bytes, p.target.z);
        AppendF32(bytes, p.up.x);
        AppendF32(bytes, p.up.y);
        AppendF32(bytes, p.up.z);
    }
    AppendU32(bytes, cfg.segments);
    AppendF32(bytes, cfg.angularWeight);
    AppendF32(bytes, meshRadius);
    for (const PathSegment& seg : out.segments_) {
        AppendU32(bytes, seg.firstFrame);
        AppendU32(bytes, seg.frameCount);
    }

    if (!DigestInto(bytes, out.fingerprint_)) {
        out = PathSegmentation{};
        err = "path segmentation: fingerprint digest has unexpected length";
        return false;
    }

    err.clear();
    return true;
}

bool PathSegmentation::FromFrameSegments(std::span<const std::uint32_t> frameSegment,
                                         std::span<const float> frameArc, std::uint32_t segments,
                                         PathSegmentation& out, std::string& err) {
    out = PathSegmentation{};
    const std::size_t frames = frameSegment.size();
    if (segments == 0 || frames < segments || frameArc.size() != frames ||
        frames > static_cast<std::size_t>(std::numeric_limits<std::uint32_t>::max())) {
        err = "path segmentation: frame table does not fit " + std::to_string(segments) + " segments";
        return false;
    }
    // Non-decreasing, starts at 0, steps by at most 1, ends at N-1: every segment non-empty.
    if (frameSegment[0] != 0 || frameSegment[frames - 1] != segments - 1) {
        err = "path segmentation: frame table must start at segment 0 and end at the last segment";
        return false;
    }
    for (std::size_t f = 0; f < frames; ++f) {
        if (!std::isfinite(frameArc[f]) || frameArc[f] < 0.0f || frameArc[f] > 1.0f) {
            err = "path segmentation: frame arc " + std::to_string(f) + " outside [0, 1]";
            return false;
        }
        if (f > 0 && (frameSegment[f] < frameSegment[f - 1] || frameSegment[f] > frameSegment[f - 1] + 1)) {
            err = "path segmentation: frame " + std::to_string(f) + " skips or reverses a segment";
            return false;
        }
    }

    out.frameToSegment_.assign(frameSegment.begin(), frameSegment.end());
    out.frameArc_.assign(frameArc.begin(), frameArc.end());
    out.segments_.reserve(segments);
    for (std::size_t f = 0; f < frames; ++f) {
        if (f == 0 || frameSegment[f] != frameSegment[f - 1]) {
            PathSegment seg;
            seg.firstFrame = static_cast<std::uint32_t>(f);
            seg.arcStart = frameArc[f];
            if (!out.segments_.empty()) out.segments_.back().arcEnd = seg.arcStart;
            out.segments_.push_back(seg);
        }
        ++out.segments_.back().frameCount;
    }
    out.segments_.back().arcEnd = 1.0f;

    std::vector<std::uint8_t> bytes;
    bytes.reserve(frames * 8 + 4);
    AppendU32(bytes, segments);
    for (std::size_t f = 0; f < frames; ++f) {
        AppendU32(bytes, frameSegment[f]);
        AppendF32(bytes, frameArc[f]);
    }
    if (!DigestInto(bytes, out.fingerprint_)) {
        out = PathSegmentation{};
        err = "path segmentation: fingerprint digest has unexpected length";
        return false;
    }
    err.clear();
    return true;
}

std::uint32_t PathSegmentation::SegmentOfFrame(std::uint32_t frame) const noexcept {
    return frameToSegment_[frame];
}

std::uint32_t PathSegmentation::SegmentOfArc(float arc01) const noexcept {
    if (segments_.empty()) return 0;
    if (!(arc01 > 0.0f)) return 0; // also catches NaN
    const auto last = static_cast<std::uint32_t>(segments_.size() - 1);
    if (arc01 >= 1.0f) return last;

    // Last segment whose arcStart <= arc01. arcStart[0] == 0 < arc01, so the
    // result is at least 0 after the decrement.
    const auto it = std::upper_bound(segments_.begin(), segments_.end(), arc01,
                                     [](float v, const PathSegment& s) noexcept { return v < s.arcStart; });
    return static_cast<std::uint32_t>(std::distance(segments_.begin(), it)) - 1u;
}

} // namespace nosp::spatial
