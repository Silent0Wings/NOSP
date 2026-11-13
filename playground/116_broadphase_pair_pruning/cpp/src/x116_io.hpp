// Playground idea 116: the binary inputs of the broad-phase tool (regions, bodies, probabilities). Plan:
// .ignore/implementation/plan_broadphase_pair_pruning.md, section 3.5. Written by scripts/run_flow.py, read here once,
// before the timed loop.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace nosp::broadphase {

// One body or region box: the min corner, then the max corner, float32 (the 24-byte layout of the input files).
struct Box {
    float min[3];
    float max[3];
};
static_assert(sizeof(Box) == 24, "Box must match the file layout");

// Regions file: int32 R, then R boxes (the tree cut of idea 100's tree, written by the flow).
struct Regions {
    std::vector<Box> boxes;
};

// Bodies file: int32 S, int32 T, int32 K, then S * T * K boxes, scene-major then frame-major.
struct Bodies {
    int scenes = 0;
    int frames = 0;
    int count = 0;
    std::vector<Box> boxes;
};

// Probabilities file: int32 S, int32 T, int32 R, then S * T * R float32, scene-major then frame-major.
struct Probs {
    int scenes = 0;
    int frames = 0;
    int regions = 0;
    std::vector<float> values;
};

// Each reader returns false, with a message in `error`, on a missing file, a bad header or a short body.
bool ReadRegions(const std::string& path, Regions& out, std::string& error);
bool ReadBodies(const std::string& path, Bodies& out, std::string& error);
bool ReadProbs(const std::string& path, Probs& out, std::string& error);

}  // namespace nosp::broadphase
