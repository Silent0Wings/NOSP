# Design Ambiguity: Oriented Coordinate Transforms & Tree Building Mode

## Problem Statement
`OrientedTreeWrapper` and `PCAOrientedIndex` support non-axis-aligned split planes by transforming the camera frustum into local centroid coordinates ($n' = R \cdot n$).

We need to clarify the tree building mode and bounding box inflation bounds:
1. **OBVH vs BSP Execution Mode:** Should the default oriented builder operate in **OBVH mode** (primitive splitting, zero geometry duplication) or **BSP mode** (space splitting with triangle clipping across oriented planes)?
2. **AABB Inflation Tolerance:** Transforming oriented bounding boxes back into conservative axis-aligned bounding boxes introduces AABB inflation. What is the maximum acceptable candidate candidate over-estimation percentage before triggering a full orientation refit?

=========================
