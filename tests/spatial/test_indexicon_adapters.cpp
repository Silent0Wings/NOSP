#include "nosp/spatial/IndexiconAdapters.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "raylib.h"

#include <cassert>
#include <cstdio>
#include <vector>

using ::BoundingBox;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::IndexiconKDTreeIndex;
using nosp::spatial::IndexiconQuadtreeIndex;
using nosp::spatial::IndexiconRTreeMBRIndex;

int main() {
    std::printf("Running Indexicon Adapters Test Suite...\n");

    std::vector<BoundingBox> objects = {
        { { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } },
        { {  2.0f,  2.0f,  2.0f }, { 4.0f, 4.0f, 4.0f } },
        { { -5.0f, -5.0f, -5.0f }, { -3.0f, -3.0f, -3.0f } }
    };

    BruteForceIndex oracle;
    oracle.Build(objects);

    IndexiconKDTreeIndex kdtree;
    kdtree.Build(objects);

    IndexiconQuadtreeIndex quadtree;
    quadtree.Build(objects);

    IndexiconRTreeMBRIndex rtree;
    rtree.Build(objects);

    // Dummy frustum
    Frustum fr{};
    auto setPlane = [&](int i, Vector3 n, float d) {
        fr.planes[i].normal = n;
        fr.planes[i].distance = d;
    };
    setPlane(0, { 0, 0, 1 }, 10.0f);
    setPlane(1, { 0, 0, -1 }, 10.0f);
    setPlane(2, { 1, 0, 0 }, 10.0f);
    setPlane(3, { -1, 0, 0 }, 10.0f);
    setPlane(4, { 0, 1, 0 }, 10.0f);
    setPlane(5, { 0, -1, 0 }, 10.0f);

    std::vector<std::size_t> oracleVisible;
    oracle.Query(fr, oracleVisible);

    std::vector<std::size_t> kdVisible;
    kdtree.Query(fr, kdVisible);
    assert(kdVisible == oracleVisible);

    std::vector<std::size_t> quadVisible;
    quadtree.Query(fr, quadVisible);
    assert(quadVisible == oracleVisible);

    std::vector<std::size_t> rtreeVisible;
    rtree.Query(fr, rtreeVisible);
    assert(rtreeVisible == oracleVisible);

    assert(kdtree.MemoryUsage() > 0);
    assert(quadtree.MemoryUsage() > 0);
    assert(rtree.MemoryUsage() > 0);

    assert(std::string(kdtree.Name()) == "IndexiconKDTree");
    assert(std::string(quadtree.Name()) == "IndexiconQuadtree");
    assert(std::string(rtree.Name()) == "IndexiconRTreeMBR");

    std::printf("Indexicon Adapters Test Suite: ALL CHECKS PASSED!\n");
    return 0;
}
