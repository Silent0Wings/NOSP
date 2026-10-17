#pragma once
// online-retraining-trigger, plan Stage 2 Item 2 (`sample-accumulator`).
// Live views chosen for relabelling are buffered as camera poses (fixed
// capacity, reserved once: Add never allocates) and flushed as a poses CSV.
// The shard itself is labelled by the collector, `nosp_datagen --poses CSV`,
// launched as a subprocess: the labels, the .nospds layout and the provenance
// (orbitPath "poses_file" with the CSV's sha256) are then exactly those of a
// normal collection, and `nosp_dataset_verify` can re-check the shard.

#include "nosp/camera/OrbitRig.hpp"

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::neural {

class RetrainSampleBuffer {
public:
    explicit RetrainSampleBuffer(std::size_t capacity) { poses_.reserve(capacity); capacity_ = capacity; }

    /// Buffer one pose; returns false (and counts it) once the buffer is full.
    bool Add(const camera::OrbitPose& pose) noexcept {
        if (poses_.size() >= capacity_) {
            ++dropped_;
            return false;
        }
        poses_.push_back(pose); // within reserved capacity: no allocation
        poses_.back().index = static_cast<int>(poses_.size() - 1);
        return true;
    }

    [[nodiscard]] std::size_t Size() const noexcept { return poses_.size(); }
    [[nodiscard]] bool Full() const noexcept { return poses_.size() >= capacity_; }
    [[nodiscard]] std::uint64_t Dropped() const noexcept { return dropped_; }

    /// Write the buffered poses as a poses CSV (WritePosesCsv format) and clear
    /// the buffer on success. False with `err` when empty or not writable.
    bool Flush(const std::filesystem::path& posesCsv, const std::string& comment, std::string& err);

private:
    std::vector<camera::OrbitPose> poses_;
    std::size_t capacity_ = 0;
    std::uint64_t dropped_ = 0;
};

/// Arguments for labelling a flushed buffer with the collector:
/// `--poses CSV --out SHARD --rays RAYS [--mesh MESH]`.
[[nodiscard]] std::vector<std::string> ShardDatagenArgs(const std::filesystem::path& posesCsv,
                                                        const std::filesystem::path& shardOut, int rays,
                                                        const std::filesystem::path& mesh = {});

} // namespace nosp::neural
