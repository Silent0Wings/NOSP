// Playground idea 116: readers of the tool's binary inputs (see x116_io.hpp). Load time only: the vectors are sized here,
// before any timed pass.
#include "x116_io.hpp"

#include <cstddef>
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>

namespace nosp::broadphase {
namespace {

// Reads `count` int32 values from the start of the file; false when the file is short.
bool ReadHeader(std::ifstream& in, int32_t* values, int count) {
    in.read(reinterpret_cast<char*>(values), static_cast<std::streamsize>(sizeof(int32_t)) * count);
    return static_cast<bool>(in);
}

// Reads `count` values of T after the header.
template <typename T>
bool ReadArray(std::ifstream& in, std::vector<T>& out, std::size_t count) {
    out.resize(count);
    in.read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(sizeof(T) * count));
    return static_cast<bool>(in);
}

bool Fail(std::string& error, const std::string& path, const char* what) {
    error = path + ": " + what;
    return false;
}

}  // namespace

bool ReadRegions(const std::string& path, Regions& out, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        return Fail(error, path, "cannot open");
    }
    int32_t head[2] = {0, 0};
    if (!ReadHeader(in, head, 2) || head[0] < 1 || head[1] < 1) {
        return Fail(error, path, "bad region or node count");
    }
    const int regions = head[0];
    const std::size_t nodes = static_cast<std::size_t>(head[1]);
    // The cell boxes follow the arrays; the tool needs only the tree, so they are not read.
    if (!ReadArray(in, out.left, nodes) || !ReadArray(in, out.right, nodes) || !ReadArray(in, out.region, nodes) ||
        !ReadArray(in, out.axis, nodes) || !ReadArray(in, out.split, nodes)) {
        return Fail(error, path, "short tree data");
    }
    out.count = regions;
    // Every region id 0..R-1 once; an inner node (region -1) has a split axis 0..2 and children with larger ids in the file.
    std::vector<int> seen(static_cast<std::size_t>(regions), 0);
    for (std::size_t k = 0; k < nodes; ++k) {
        const int32_t id = out.region[k];
        if (id < -1 || id >= regions) {
            return Fail(error, path, "a region id is out of range");
        }
        if (id >= 0) {
            ++seen[static_cast<std::size_t>(id)];
            continue;
        }
        const int64_t l = out.left[k];
        const int64_t r = out.right[k];
        const int64_t here = static_cast<int64_t>(k);
        if (out.axis[k] < 0 || out.axis[k] > 2) {
            return Fail(error, path, "an inner node has no split axis");
        }
        if (l <= here || l >= static_cast<int64_t>(nodes) || r <= here || r >= static_cast<int64_t>(nodes)) {
            return Fail(error, path, "an inner node has no valid children");
        }
    }
    for (int count : seen) {
        if (count != 1) {
            return Fail(error, path, "every region id must appear on exactly one node");
        }
    }
    return true;
}

bool ReadBodies(const std::string& path, Bodies& out, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        return Fail(error, path, "cannot open");
    }
    int32_t head[3] = {0, 0, 0};
    if (!ReadHeader(in, head, 3) || head[0] < 1 || head[1] < 1 || head[2] < 1) {
        return Fail(error, path, "bad scene, frame or body count");
    }
    out.scenes = head[0];
    out.frames = head[1];
    out.count = head[2];
    const std::size_t n = static_cast<std::size_t>(out.scenes) * static_cast<std::size_t>(out.frames) *
                          static_cast<std::size_t>(out.count);
    if (!ReadArray(in, out.boxes, n)) {
        return Fail(error, path, "short body data");
    }
    return true;
}

bool ReadProbs(const std::string& path, Probs& out, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        return Fail(error, path, "cannot open");
    }
    int32_t head[3] = {0, 0, 0};
    if (!ReadHeader(in, head, 3) || head[0] < 1 || head[1] < 1 || head[2] < 1) {
        return Fail(error, path, "bad scene, frame or region count");
    }
    out.scenes = head[0];
    out.frames = head[1];
    out.regions = head[2];
    const std::size_t n = static_cast<std::size_t>(out.scenes) * static_cast<std::size_t>(out.frames) *
                          static_cast<std::size_t>(out.regions);
    if (!ReadArray(in, out.values, n)) {
        return Fail(error, path, "short probability data");
    }
    return true;
}

}  // namespace nosp::broadphase
