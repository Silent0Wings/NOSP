#include "nosp/neural/RetrainShard.hpp"

#include "nosp/spatial/DatasetProvenance.hpp"

namespace nosp::neural {

bool RetrainSampleBuffer::Flush(const std::filesystem::path& posesCsv, const std::string& comment,
                                std::string& err) {
    if (poses_.empty()) {
        err = "no buffered poses";
        return false;
    }
    if (!spatial::WritePosesCsv(posesCsv, poses_, comment, err)) return false;
    poses_.clear(); // keeps the reserved capacity
    return true;
}

std::vector<std::string> ShardDatagenArgs(const std::filesystem::path& posesCsv,
                                          const std::filesystem::path& shardOut, int rays,
                                          const std::filesystem::path& mesh) {
    std::vector<std::string> args{ "--poses", posesCsv.string(), "--out", shardOut.string(), "--rays",
                                   std::to_string(rays) };
    if (!mesh.empty()) {
        args.emplace_back("--mesh");
        args.push_back(mesh.string());
    }
    return args;
}

} // namespace nosp::neural
