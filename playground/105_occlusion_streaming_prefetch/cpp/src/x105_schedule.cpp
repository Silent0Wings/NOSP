// Idea 105: the upload schedule's parser and grouping, pure CPU. Declarations and the file format: x105_schedule.hpp.
// Plan: .ignore/implementation/plan_occlusion_streaming_prefetch.md, sections 3 and 4.

#include "x105_schedule.hpp"

#include <algorithm>
#include <limits>
#include <numeric>
#include <tuple>
#include <utility>

namespace nosp::x105 {
namespace {

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

std::vector<std::string> SplitComma(const std::string& s) {
    std::vector<std::string> parts;
    std::size_t start = 0;
    for (;;) {
        const std::size_t at = s.find(',', start);
        parts.push_back(s.substr(start, at == std::string::npos ? std::string::npos : at - start));
        if (at == std::string::npos) break;
        start = at + 1;
    }
    return parts;
}

} // namespace

bool ParseU64(const std::string& s, std::uint64_t& out) noexcept {
    if (s.empty()) return false;
    std::uint64_t v = 0;
    for (const char c : s) {
        if (c < '0' || c > '9') return false;
        const auto d = static_cast<std::uint64_t>(c - '0');
        if (v > (std::numeric_limits<std::uint64_t>::max() - d) / 10) return false; // v * 10 + d would overflow
        v = v * 10 + d;
    }
    out = v;
    return true;
}

bool ParseU32(const std::string& s, std::uint32_t& out) noexcept {
    std::uint64_t v = 0;
    if (!ParseU64(s, v) || v > std::numeric_limits<std::uint32_t>::max()) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

bool ParseScheduleLine(const std::string& line, std::uint64_t budgetBytes, ScheduleRow& row, std::string& err) {
    const std::vector<std::string> f = SplitComma(Trim(line));
    if (f.size() != 5) {
        err = "expected 5 fields (frame,path,policy,kind,bytes), found " + std::to_string(f.size());
        return false;
    }
    ScheduleRow r;
    if (!ParseU32(Trim(f[0]), r.frame)) {
        err = "frame '" + Trim(f[0]) + "' is not an unsigned 32-bit integer";
        return false;
    }
    r.path = Trim(f[1]);
    r.policy = Trim(f[2]);
    if (r.path.empty()) {
        err = "path is empty";
        return false;
    }
    if (r.policy.empty()) {
        err = "policy is empty";
        return false;
    }
    const std::string kind = Trim(f[3]);
    if (kind == "critical") {
        r.kind = UploadKind::Critical;
    } else if (kind == "prefetch") {
        r.kind = UploadKind::Prefetch;
    } else {
        err = "kind '" + kind + "' is not critical or prefetch";
        return false;
    }
    if (!ParseU64(Trim(f[4]), r.bytes)) {
        err = "bytes '" + Trim(f[4]) + "' is not an unsigned integer";
        return false;
    }
    if (r.bytes > budgetBytes) {
        err = "bytes " + std::to_string(r.bytes) + " exceeds the ring buffer size " + std::to_string(budgetBytes);
        return false;
    }
    row = std::move(r);
    return true;
}

bool ReadScheduleText(const std::string& text, std::uint64_t budgetBytes, Schedule& out, std::string& err) {
    out = Schedule{};
    std::vector<ScheduleRow> rows;
    bool sawHeader = false;
    std::size_t lineNo = 0;
    std::size_t start = 0;
    for (;;) {
        std::size_t end = text.find('\n', start);
        if (end == std::string::npos) end = text.size();
        ++lineNo;
        const std::string line = Trim(text.substr(start, end - start));
        start = end + 1;
        if (!line.empty() && line[0] != '#') {
            if (!sawHeader) {
                if (line != kScheduleHeader) {
                    err = "line " + std::to_string(lineNo) + ": the header must be " + kScheduleHeader;
                    return false;
                }
                sawHeader = true;
            } else {
                ScheduleRow row;
                if (!ParseScheduleLine(line, budgetBytes, row, err)) {
                    err = "line " + std::to_string(lineNo) + ": " + err;
                    return false;
                }
                rows.push_back(std::move(row));
            }
        }
        if (end >= text.size()) break;
    }
    if (!sawHeader) {
        err = std::string("no header line ") + kScheduleHeader;
        return false;
    }
    if (rows.empty()) {
        err = "the schedule has no rows";
        return false;
    }

    // Stable, so the rows of one frame and kind keep their file order; critical sorts before prefetch within a frame.
    std::stable_sort(rows.begin(), rows.end(), [](const ScheduleRow& x, const ScheduleRow& y) {
        return std::tie(x.path, x.policy, x.frame, x.kind) < std::tie(y.path, y.policy, y.frame, y.kind);
    });

    out.rowCount = rows.size();
    out.uploadBytes.reserve(rows.size());
    const auto sameRun = [](const ScheduleRow& x, const ScheduleRow& y) {
        return x.path == y.path && x.policy == y.policy;
    };
    std::size_t i = 0;
    while (i < rows.size()) {
        RunSpec run;
        run.path = rows[i].path;
        run.policy = rows[i].policy;
        run.frameBegin = out.frames.size();
        std::size_t j = i;
        while (j < rows.size() && sameRun(rows[j], rows[i])) {
            std::size_t k = j;
            while (k < rows.size() && sameRun(rows[k], rows[i]) && rows[k].frame == rows[j].frame) ++k;
            FrameSpec fs;
            fs.frame = rows[j].frame;
            fs.critBegin = out.uploadBytes.size();
            for (std::size_t m = j; m < k; ++m) {
                if (rows[m].kind != UploadKind::Critical) continue;
                out.uploadBytes.push_back(rows[m].bytes);
                fs.criticalBytes += rows[m].bytes;
            }
            fs.prefBegin = out.uploadBytes.size();
            fs.critCount = fs.prefBegin - fs.critBegin;
            for (std::size_t m = j; m < k; ++m) {
                if (rows[m].kind != UploadKind::Prefetch) continue;
                out.uploadBytes.push_back(rows[m].bytes);
                fs.prefetchBytes += rows[m].bytes;
            }
            fs.prefCount = out.uploadBytes.size() - fs.prefBegin;
            out.frames.push_back(fs);
            ++run.frameCount;
            j = k;
        }
        out.runs.push_back(std::move(run));
        i = j;
    }
    return true;
}

void ShuffleIndices(std::mt19937& rng, std::span<std::size_t> order) noexcept {
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    for (std::size_t i = order.size(); i > 1; --i) std::swap(order[i - 1], order[rng() % i]);
}

double Median(std::vector<double>& values) {
    if (values.empty()) return 0.0;
    std::sort(values.begin(), values.end());
    const std::size_t n = values.size();
    return n % 2 == 1 ? values[n / 2] : (values[n / 2 - 1] + values[n / 2]) / 2.0;
}

} // namespace nosp::x105
