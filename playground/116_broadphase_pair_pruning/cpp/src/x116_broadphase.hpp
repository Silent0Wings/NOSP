// Playground idea 116: the broad-phase passes the tool times. Sort-and-sweep over a list of bodies (the baseline), the region
// of each body (nearest region box, lowest index on a tie) and the learned pass, which sweeps only the bodies in kept
// regions. Plan: .ignore/implementation/plan_broadphase_pair_pruning.md, sections 3.2 and 3.6.
//
// Zero allocation in the timed passes: Scratch::Size sizes both buffers once, before the first frame. A pass writes into
// them by index; nothing here calls push_back, resize or new.
#pragma once

#include <algorithm>
#include <cstddef>
#include <vector>

#include "x116_io.hpp"

namespace nosp::broadphase {

// What one pass found. candidates: pairs whose x intervals overlap (the pairs the sweep tests on y and z). reported:
// the overlapping pairs found. kept: the bodies the sweep was given.
struct PassCounts {
    long long candidates = 0;
    long long reported = 0;
    long long kept = 0;
};

// Working memory of one pass, sized for the body count.
class Scratch {
public:
    void Size(int bodies) {
        const auto n = static_cast<std::size_t>(bodies);
        region_.assign(n, 0);
        order_.assign(n, 0);
    }
    int* Region() { return region_.data(); }
    int* Order() { return order_.data(); }

private:
    std::vector<int> region_;
    std::vector<int> order_;
};

// Overlap of two closed boxes: the test the sweep, the brute-force count and the flow's numpy reference all use.
inline bool Overlaps(const Box& a, const Box& b) {
    for (int axis = 0; axis < 3; ++axis) {
        if (a.min[axis] > b.max[axis] || b.min[axis] > a.max[axis]) {
            return false;
        }
    }
    return true;
}

// Sort-and-sweep over order[0..count): sorted by min x (ties by body index); each body is tested against the bodies after
// it whose min x is not past its max x. Each overlapping pair is reported once.
inline void Sweep(const Box* bodies, int* order, int count, PassCounts& out) {
    std::sort(order, order + count, [bodies](int a, int b) {
        if (bodies[a].min[0] != bodies[b].min[0]) {
            return bodies[a].min[0] < bodies[b].min[0];
        }
        return a < b;
    });
    for (int a = 0; a < count; ++a) {
        const Box& first = bodies[order[a]];
        for (int b = a + 1; b < count; ++b) {
            const Box& second = bodies[order[b]];
            if (second.min[0] > first.max[0]) {
                break;
            }
            ++out.candidates;
            if (first.min[1] <= second.max[1] && second.min[1] <= first.max[1] && first.min[2] <= second.max[2] &&
                second.min[2] <= first.max[2]) {
                ++out.reported;
            }
        }
    }
}

// Every overlapping pair of the bodies, each counted once. The reference the sweeps are checked against (not timed).
inline long long CountOverlaps(const Box* bodies, int count) {
    long long total = 0;
    for (int i = 0; i < count; ++i) {
        for (int j = i + 1; j < count; ++j) {
            if (Overlaps(bodies[i], bodies[j])) {
                ++total;
            }
        }
    }
    return total;
}

// The region of a body: the region box nearest its centre (squared distance in float64, 0 inside a box), the lowest index on
// a tie. The flow's region_ids computes the same in numpy float64; the --dump-regions check compares the two exactly.
inline int RegionOf(const Box& body, const Box* regions, int region_count) {
    double centre[3];
    for (int axis = 0; axis < 3; ++axis) {
        centre[axis] = (static_cast<double>(body.min[axis]) + static_cast<double>(body.max[axis])) * 0.5;
    }
    int best = 0;
    double best_d2 = 0.0;
    for (int r = 0; r < region_count; ++r) {
        double d2 = 0.0;
        for (int axis = 0; axis < 3; ++axis) {
            const double gap_lo = static_cast<double>(regions[r].min[axis]) - centre[axis];
            const double gap_hi = centre[axis] - static_cast<double>(regions[r].max[axis]);
            const double gap = std::max(std::max(gap_lo, 0.0), gap_hi);
            d2 += gap * gap;
        }
        if (r == 0 || d2 < best_d2) {
            best = r;
            best_d2 = d2;
        }
    }
    return best;
}

// The baseline: sort-and-sweep over every body.
inline PassCounts SapPass(const Box* bodies, int count, Scratch& scratch) {
    PassCounts out;
    int* order = scratch.Order();
    for (int i = 0; i < count; ++i) {
        order[i] = i;
    }
    Sweep(bodies, order, count, out);
    out.kept = count;
    return out;
}

// The learned pass: each body's region is looked up, and a body is swept only when its region's probability at this frame
// is at least tau. The lookup is part of the timed pass.
inline PassCounts LearnedPass(const Box* bodies, int count, const Box* regions, int region_count, const float* probs_row,
                              float tau, Scratch& scratch) {
    PassCounts out;
    int* region = scratch.Region();
    int* order = scratch.Order();
    int kept = 0;
    for (int i = 0; i < count; ++i) {
        region[i] = RegionOf(bodies[i], regions, region_count);
        if (probs_row[region[i]] >= tau) {
            order[kept] = i;
            ++kept;
        }
    }
    Sweep(bodies, order, kept, out);
    out.kept = kept;
    return out;
}

}  // namespace nosp::broadphase
