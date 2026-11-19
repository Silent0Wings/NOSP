#include "nosp/spatial/SegmentCostMatrix.hpp"

#include "nosp/spatial/FlatBvhSerialize.hpp" // FlatBvhCrc32

#include <algorithm>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <fstream>
#include <limits>
#include <span>
#include <string>
#include <thread>
#include <utility>
#include <vector>

namespace nosp::spatial {

namespace {

constexpr char kMagic[8] = {'N', 'O', 'S', 'P', 'S', 'C', 'M', '\0'};
constexpr std::uint32_t kVersion = 1;
constexpr std::size_t kHeaderBytes = 176;  ///< magic .. SwapProvenance block
constexpr std::size_t kCrcBytes = 4;

/// Writes a 32-bit value in little-endian byte order at out[at..at+4).
void PutU32(std::span<std::byte> out, std::size_t at, std::uint32_t v) noexcept {
    for (std::size_t i = 0; i < 4; ++i) out[at + i] = static_cast<std::byte>((v >> (8 * i)) & 0xFFu);
}

/// Writes a 64-bit value in little-endian byte order at out[at..at+8).
void PutU64(std::span<std::byte> out, std::size_t at, std::uint64_t v) noexcept {
    for (std::size_t i = 0; i < 8; ++i) out[at + i] = static_cast<std::byte>((v >> (8 * i)) & 0xFFu);
}

std::uint32_t GetU32(std::span<const std::byte> in, std::size_t at) noexcept {
    std::uint32_t v = 0;
    for (std::size_t i = 0; i < 4; ++i) v |= static_cast<std::uint32_t>(in[at + i]) << (8 * i);
    return v;
}

std::uint64_t GetU64(std::span<const std::byte> in, std::size_t at) noexcept {
    std::uint64_t v = 0;
    for (std::size_t i = 0; i < 8; ++i) v |= static_cast<std::uint64_t>(in[at + i]) << (8 * i);
    return v;
}

void PutF64(std::span<std::byte> out, std::size_t at, double v) noexcept {
    PutU64(out, at, std::bit_cast<std::uint64_t>(v));
}

double GetF64(std::span<const std::byte> in, std::size_t at) noexcept {
    return std::bit_cast<double>(GetU64(in, at));
}

} // namespace

void PerFrameCost(const FlatBVH& tree, std::span<const Triangle> tris, const PathRaySet& rays,
                  double ct, double ci, std::span<RayHit> hits, std::span<double> out) noexcept {
    const std::uint32_t frames = rays.FrameCount();
    const std::uint32_t perFrame = rays.RaysPerFrame();
    // Caller contract (see header): out holds FrameCount() entries and hits
    // holds RaysPerFrame() entries. A short buffer is ignored, never written past.
    if (out.size() < frames || hits.size() < perFrame) return;

    // TraceRaySet is not declared noexcept, but its counted traversal uses a
    // fixed value-type stack and writes only into `hits`, so it neither
    // allocates nor throws. A throw here would still terminate, as for any
    // noexcept function.
    for (std::uint32_t f = 0; f < frames; ++f) {
        const TraversalStats st = TraceRaySet(tree, tris, rays.FrameRange(f, 1), hits.first(perFrame));
        out[f] = CompositeTraversalCost(st, ct, ci);
    }
}

bool SegmentCostMatrix::Compute(std::span<const Triangle> tris, const PathRaySet& rays,
                                const PathSegmentation& seg, const SegmentCostConfig& cfg,
                                const SwapProvenance& prov, std::uint32_t threads,
                                SegmentCostMatrix& out, std::string& err) {
    out = SegmentCostMatrix{}; // refusal leaves `out` empty

    if (threads == 0) {
        err = "segment cost matrix: threads must be >= 1";
        return false;
    }
    if (rays.FrameCount() != seg.FrameCount()) {
        err = "segment cost matrix: ray frames " + std::to_string(rays.FrameCount()) +
              " != segmentation frames " + std::to_string(seg.FrameCount());
        return false;
    }
    if (seg.SegmentCount() == 0) {
        err = "segment cost matrix: no segments";
        return false;
    }
    if (tris.size() > static_cast<std::size_t>(std::numeric_limits<std::uint32_t>::max())) {
        err = "segment cost matrix: too many triangles";
        return false;
    }

    const std::uint32_t n = seg.SegmentCount();
    const std::uint32_t frames = rays.FrameCount();
    const std::uint32_t triCount = static_cast<std::uint32_t>(tris.size());
    const std::size_t rowLen = n;

    std::vector<double> c(rowLen * rowLen, 0.0);
    // One slot per row: workers write only their own rows, so no locking is
    // needed, and the lowest failing row is reported regardless of timing.
    std::vector<std::string> rowErr(rowLen);
    std::vector<std::uint8_t> rowFailed(rowLen, 0);

    const std::uint32_t workers = std::min(threads, n);

    // Worker w owns rows w, w + workers, ... Each row is written by exactly
    // one worker, so the matrix is identical for any thread count.
    auto runWorker = [&](std::uint32_t w) {
        BuildArena arena;
        arena.Reserve(triCount);
        FlatBVH tree;
        std::vector<RayHit> hits(rays.RaysPerFrame());
        std::vector<double> frameCost(frames);

        for (std::uint32_t i = w; i < n; i += workers) {
            try {
                const PathSegment& ps = seg.Segments()[i];
                std::string buildErr;
                if (!PathWeightedBuilder::Build(tris, rays.FrameRange(ps.firstFrame, ps.frameCount),
                                                cfg.build, arena, tree, buildErr)) {
                    rowFailed[i] = 1;
                    rowErr[i] = buildErr;
                    break; // later rows of this worker are not needed for the first error
                }

                PerFrameCost(tree, tris, rays, cfg.ct, cfg.ci, hits, frameCost);

                // Fixed-order reduction: frames ascending, each added to its segment's cell.
                double* row = c.data() + std::size_t(i) * rowLen;
                for (std::uint32_t f = 0; f < frames; ++f) {
                    row[seg.SegmentOfFrame(f)] += frameCost[f];
                }
            } catch (const std::exception& e) {
                rowFailed[i] = 1;
                rowErr[i] = e.what();
                break;
            } catch (...) {
                rowFailed[i] = 1;
                rowErr[i] = "unknown exception";
                break;
            }
        }
    };

    {
        // std::jthread joins on destruction, so an exception while starting
        // a worker still waits for the ones already running.
        std::vector<std::jthread> pool;
        try {
            for (std::uint32_t w = 1; w < workers; ++w) pool.emplace_back(runWorker, w);
            runWorker(0);
        } catch (const std::exception& e) {
            for (auto& t : pool) {
                if (t.joinable()) t.join();
            }
            err = std::string("segment cost matrix: thread start failed: ") + e.what();
            return false;
        }
        for (auto& t : pool) {
            if (t.joinable()) t.join();
        }
    }

    for (std::size_t i = 0; i < rowLen; ++i) {
        if (rowFailed[i] != 0) {
            err = "segment cost matrix: tree " + std::to_string(i) + ": " + rowErr[i];
            return false;
        }
    }

    out.c_ = std::move(c);
    out.n_ = n;
    out.ct_ = cfg.ct;
    out.ci_ = cfg.ci;
    out.prov_ = prov;
    return true;
}

bool SegmentCostMatrix::Save(const std::filesystem::path& file, std::string& err) const {
    const std::size_t cells = std::size_t(n_) * n_;
    if (c_.size() != cells) {
        err = "segment cost matrix: data size does not match N";
        return false;
    }

    const std::size_t payload = kHeaderBytes + 8 * cells;
    std::vector<std::byte> buf(payload + kCrcBytes);
    for (std::size_t i = 0; i < sizeof(kMagic); ++i) buf[i] = static_cast<std::byte>(kMagic[i]);
    const std::span<std::byte> out(buf);
    PutU32(out, 8, kVersion);
    PutU32(out, 12, n_);
    PutF64(out, 16, ct_);
    PutF64(out, 24, ci_);
    EncodeSwapProvenance(prov_, out.subspan(32, kSwapProvenanceBytes));
    for (std::size_t k = 0; k < cells; ++k) PutF64(out, kHeaderBytes + 8 * k, c_[k]);

    PutU32(out, payload, FlatBvhCrc32(std::span<const std::byte>(buf.data(), payload)));

    std::ofstream f(file, std::ios::binary | std::ios::trunc);
    if (!f) {
        err = "segment cost matrix: cannot open " + file.string() + " for writing";
        return false;
    }
    f.write(reinterpret_cast<const char*>(buf.data()), static_cast<std::streamsize>(buf.size()));
    if (!f) {
        err = "segment cost matrix: write failed for " + file.string();
        return false;
    }
    return true;
}

bool SegmentCostMatrix::Load(const std::filesystem::path& file, SegmentCostMatrix& out, std::string& err) {
    out = SegmentCostMatrix{}; // refusal leaves `out` empty

    std::ifstream f(file, std::ios::binary);
    if (!f) {
        err = "segment cost matrix: cannot open " + file.string();
        return false;
    }
    f.seekg(0, std::ios::end);
    const std::streamoff end = static_cast<std::streamoff>(f.tellg());
    f.seekg(0, std::ios::beg);
    if (end < 0) {
        err = "segment cost matrix: cannot size " + file.string();
        return false;
    }
    const std::uint64_t size = static_cast<std::uint64_t>(end);
    if (size < kHeaderBytes + kCrcBytes) {
        err = "segment cost matrix: file too short";
        return false;
    }

    std::vector<std::byte> buf(static_cast<std::size_t>(size));
    f.read(reinterpret_cast<char*>(buf.data()), static_cast<std::streamsize>(buf.size()));
    if (!f || static_cast<std::uint64_t>(f.gcount()) != size) {
        err = "segment cost matrix: short read of " + file.string();
        return false;
    }

    for (std::size_t i = 0; i < sizeof(kMagic); ++i) {
        if (buf[i] != static_cast<std::byte>(kMagic[i])) {
            err = "segment cost matrix: bad magic";
            return false;
        }
    }
    const std::span<const std::byte> in(buf);
    if (GetU32(in, 8) != kVersion) {
        err = "segment cost matrix: unsupported version";
        return false;
    }

    // N*N cells of 8 bytes. Bound the cell count by the file size first, so
    // the size check below cannot overflow.
    const std::uint32_t n = GetU32(in, 12);
    const std::uint64_t cells = std::uint64_t(n) * n;
    const std::uint64_t dataBytes = size - kHeaderBytes - kCrcBytes;
    if (cells > dataBytes / 8 || size != kHeaderBytes + 8 * cells + kCrcBytes) {
        err = "segment cost matrix: size does not match N";
        return false;
    }

    const std::size_t payload = static_cast<std::size_t>(size - kCrcBytes);
    const std::uint32_t storedCrc = GetU32(in, payload);
    const std::uint32_t crc = FlatBvhCrc32(in.first(payload));
    if (storedCrc != crc) {
        err = "segment cost matrix: CRC mismatch";
        return false;
    }

    SwapProvenance prov;
    if (!DecodeSwapProvenance(in.subspan(32, kSwapProvenanceBytes), prov)) {
        err = "segment cost matrix: bad provenance block";
        return false;
    }

    const double ct = GetF64(in, 16);
    const double ci = GetF64(in, 24);
    std::vector<double> c(static_cast<std::size_t>(cells));
    for (std::size_t k = 0; k < c.size(); ++k) c[k] = GetF64(in, kHeaderBytes + 8 * k);

    if (!FromData(n, c, ct, ci, prov, out)) {
        out = SegmentCostMatrix{};
        err = "segment cost matrix: data size does not match N";
        return false;
    }
    return true;
}

bool SegmentCostMatrix::FromData(std::uint32_t n, std::span<const double> c, double ct, double ci,
                                 const SwapProvenance& prov, SegmentCostMatrix& out) {
    out = SegmentCostMatrix{};
    if (c.size() != std::size_t(n) * n) return false;

    out.c_.assign(c.begin(), c.end());
    out.n_ = n;
    out.ct_ = ct;
    out.ci_ = ci;
    out.prov_ = prov;
    return true;
}

} // namespace nosp::spatial
