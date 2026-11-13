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
    int32_t head[1] = {0};
    if (!ReadHeader(in, head, 1) || head[0] < 1) {
        return Fail(error, path, "bad region count");
    }
    if (!ReadArray(in, out.boxes, static_cast<std::size_t>(head[0]))) {
        return Fail(error, path, "short region data");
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
