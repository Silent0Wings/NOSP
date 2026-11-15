// Idea 126: the pure CPU core (declarations and contracts: x126_core.hpp). Plan: .ignore/implementation/plan_free_view_predictive_masks.md.

#include "x126_core.hpp"

#include <cstring>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <limits>
#include <sstream>

namespace nosp::x126 {

namespace {

std::string Trim(const std::string& s) {
    const std::size_t b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return {};
    const std::size_t e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

std::vector<std::string> SplitCsv(const std::string& line) {
    std::vector<std::string> out;
    std::string cur;
    std::istringstream in(line);
    while (std::getline(in, cur, ',')) out.push_back(Trim(cur));
    return out;
}

bool ReadBytes(const std::string& path, std::vector<unsigned char>& bytes, std::string& err) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        err = "cannot open " + path;
        return false;
    }
    bytes.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
    return true;
}

std::uint32_t LoadU32(const unsigned char* p) noexcept {
    std::uint32_t v = 0;
    std::memcpy(&v, p, sizeof v);
    return v;
}

} // namespace

void FitCell(Cell& c, std::span<const V3> normals, std::span<const V3> vertices, bool removable) noexcept {
    V3 sum{};
    for (const V3& n : normals) sum = sum + n;
    c.axis = Normalized(sum);
    float cosMin = 1.0f;
    for (const V3& n : normals) {
        // A zero normal (degenerate triangle) gives a 180 degree cone: the cell is then never culled.
        const float len = Length(n);
        const float d = len > 1e-20f ? Dot(c.axis, n * (1.0f / len)) : -1.0f;
        cosMin = std::min(cosMin, d);
    }
    cosMin = std::clamp(cosMin, -1.0f, 1.0f);
    c.cosCone = cosMin;
    c.sinCone = std::sqrt(std::max(0.0f, 1.0f - cosMin * cosMin));

    V3 mean{};
    for (const V3& v : vertices) mean = mean + v;
    if (!vertices.empty()) mean = mean * (1.0f / static_cast<float>(vertices.size()));
    float r2 = 0.0f;
    for (const V3& v : vertices) {
        const V3 d = v - mean;
        r2 = std::max(r2, Dot(d, d));
    }
    c.center = mean;
    c.radius = std::sqrt(r2);
    c.removable = removable ? 1 : 0;
}

bool ConeCulled(const Cell& c, V3 eye) noexcept {
    if (c.removable == 0) return false;
    const V3 v = eye - c.center;
    const float d = Length(v);
    if (!(d > c.radius)) return false; // the eye is inside the sphere: never culled
    const float cosPhi = Dot(c.axis, v) / d;
    // Inside the cone (angle to the axis within the half-angle): some normal faces the eye at some point, keep.
    if (cosPhi >= c.cosCone) return false;
    // Outside the cone: the largest dot(n, eye - p) over the cone and the sphere is d * cos(phi - theta) + r. Culled when it is
    // at most 0, i.e. cos(phi - theta) <= -r / d.
    const float sinPhi = std::sqrt(std::max(0.0f, 1.0f - cosPhi * cosPhi));
    const float cosDiff = cosPhi * c.cosCone + sinPhi * c.sinCone;
    return cosDiff <= -c.radius / d;
}

std::size_t BuildFromMask(std::span<const std::uint8_t> keep, std::span<const Cell> cells, V3 eye, bool cone,
                          std::span<std::uint8_t> drawn, RangeList& out) noexcept {
    RangeBuilder b(out, drawn);
    for (std::size_t i = 0; i < cells.size(); ++i) {
        if (keep[i] == 0) continue;
        if (cone && ConeCulled(cells[i], eye)) continue;
        b.Add(i, cells[i]);
    }
    return b.Finish();
}

std::size_t BuildFromSpans(std::span<const CellSpan> spans, std::span<const Cell> cells, V3 eye, bool cone,
                           std::span<std::uint8_t> drawn, RangeList& out) noexcept {
    RangeBuilder b(out, drawn);
    for (const CellSpan& s : spans) {
        for (std::uint32_t i = s.begin; i < s.end; ++i) {
            if (cone && ConeCulled(cells[i], eye)) continue;
            b.Add(i, cells[i]);
        }
    }
    return b.Finish();
}

V3 UpFromForward(V3 d) noexcept {
    const V3 world{ 0.0f, 1.0f, 0.0f };
    V3 up = world - d * Dot(world, d);
    if (Length(up) <= 1e-9f) up = V3{ 0.0f, 0.0f, 1.0f } - d * d.z;
    return Normalized(up);
}

std::size_t NearestBucket(const BucketTable& t, const Pose& p, V3 rig, float unitRadius) noexcept {
    std::size_t best = 0;
    float bestScore = std::numeric_limits<float>::max();
    const float invR = unitRadius > 0.0f ? 1.0f / unitRadius : 1.0f;
    const V3 rel = (p.pos - rig) * invR;
    for (std::size_t k = 0; k < t.centres.size(); ++k) {
        const float ang = std::acos(std::clamp(Dot(t.centres[k].dir, p.fwd), -1.0f, 1.0f));
        const float score = Length(rel - t.centres[k].rel) + kDirWeight * ang;
        if (score < bestScore) {
            bestScore = score;
            best = k;
        }
    }
    return best;
}

bool ReadBucketCentres(const std::string& path, BucketTable& out, std::string& err) {
    std::vector<double> v;
    std::size_t rows = 0;
    if (!ReadCsvColumns(path, { "bucket", "x", "y", "z", "dx", "dy", "dz" }, v, rows, err)) return false;
    if (rows == 0) {
        err = path + ": no buckets";
        return false;
    }
    out.centres.assign(rows, BucketCentre{});
    for (std::size_t r = 0; r < rows; ++r) {
        const double* row = v.data() + 7 * r;
        if (static_cast<std::size_t>(row[0]) != r) {
            err = path + ": bucket ids are not 0..K-1 in order";
            return false;
        }
        out.centres[r].rel = { static_cast<float>(row[1]), static_cast<float>(row[2]), static_cast<float>(row[3]) };
        out.centres[r].dir = Normalized({ static_cast<float>(row[4]), static_cast<float>(row[5]), static_cast<float>(row[6]) });
    }
    return true;
}

bool CheckBucketMaskFile(const std::string& path, std::size_t buckets, std::size_t cells, std::string& err) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) {
        err = "cannot open " + path;
        return false;
    }
    const std::size_t size = static_cast<std::size_t>(f.tellg());
    if (size != buckets * cells) {
        err = path + ": " + std::to_string(size) + " bytes, expected " + std::to_string(buckets * cells);
        return false;
    }
    return true;
}

bool ReadSpanTable(const std::string& path, std::size_t cells, std::vector<std::vector<CellSpan>>& out, std::string& err) {
    std::vector<unsigned char> b;
    if (!ReadBytes(path, b, err)) return false;
    if (b.size() < 4) {
        err = path + ": too short";
        return false;
    }
    const std::size_t k = LoadU32(b.data());
    std::size_t at = 4;
    out.assign(k, std::vector<CellSpan>{});
    for (std::size_t i = 0; i < k; ++i) {
        if (at + 4 > b.size()) {
            err = path + ": truncated at bucket " + std::to_string(i);
            return false;
        }
        const std::size_t n = LoadU32(b.data() + at);
        at += 4;
        if (at + 8 * n > b.size()) {
            err = path + ": truncated spans at bucket " + std::to_string(i);
            return false;
        }
        out[i].resize(n);
        for (std::size_t s = 0; s < n; ++s) {
            CellSpan& sp = out[i][s];
            sp.begin = LoadU32(b.data() + at);
            sp.end = LoadU32(b.data() + at + 4);
            at += 8;
            if (sp.begin > sp.end || sp.end > cells) {
                err = path + ": span outside the cells in bucket " + std::to_string(i);
                return false;
            }
        }
    }
    if (at != b.size()) {
        err = path + ": trailing bytes";
        return false;
    }
    return true;
}

bool ReadUint32Array(const std::string& path, std::size_t count, std::vector<std::uint32_t>& out, std::string& err) {
    std::vector<unsigned char> b;
    if (!ReadBytes(path, b, err)) return false;
    if (b.size() != 4 * count) {
        err = path + ": expected " + std::to_string(count) + " uint32, file has " + std::to_string(b.size() / 4);
        return false;
    }
    out.resize(count);
    for (std::size_t i = 0; i < count; ++i) out[i] = LoadU32(b.data() + 4 * i);
    return true;
}

bool ReadCsvColumns(const std::string& path, const std::vector<std::string>& columns, std::vector<double>& rowMajor,
                    std::size_t& rows, std::string& err) {
    std::ifstream f(path);
    if (!f) {
        err = "cannot open " + path;
        return false;
    }
    std::string line;
    std::vector<std::string> header;
    bool haveHeader = false;
    std::vector<std::size_t> at(columns.size(), 0);
    rows = 0;
    rowMajor.clear();
    while (std::getline(f, line)) {
        const std::string t = Trim(line);
        if (t.empty() || t[0] == '#') continue;
        if (!haveHeader) {
            header = SplitCsv(t);
            for (std::size_t c = 0; c < columns.size(); ++c) {
                const auto it = std::find(header.begin(), header.end(), columns[c]);
                if (it == header.end()) {
                    err = path + ": missing column " + columns[c];
                    return false;
                }
                at[c] = static_cast<std::size_t>(it - header.begin());
            }
            haveHeader = true;
            continue;
        }
        const std::vector<std::string> cells = SplitCsv(t);
        for (std::size_t c = 0; c < columns.size(); ++c) {
            if (at[c] >= cells.size()) {
                err = path + ": short row " + std::to_string(rows + 1);
                return false;
            }
            char* end = nullptr;
            const double v = std::strtod(cells[at[c]].c_str(), &end);
            if (end == cells[at[c]].c_str() || *end != '\0') {
                err = path + ": not a number in row " + std::to_string(rows + 1) + " column " + columns[c];
                return false;
            }
            rowMajor.push_back(v);
        }
        ++rows;
    }
    if (!haveHeader) {
        err = path + ": no header line";
        return false;
    }
    return true;
}

} // namespace nosp::x126
