#pragma once

// DepthPlaneAudit — measure what is learnable about the split DEPTH BUDGET
// before any training (backlog `depth-and-plane-predictor`, idea 08,
// plan Stage 2 Item 3 / section 5 "Go/no-go gate 1").
//
// The question this answers is narrow and is NOT the flat audit's question.
// `HeadroomAudit` asks "which split PLANE is best per view". This asks "how much
// is gained by choosing the split DEPTH per view instead of fixing one depth for
// every view". So the quantity that matters is
//
//     gain(lambda) = mean_v C_v(bestFixedDepth) - mean_v C_v(oracle D*_v, lambda)
//
// expressed in percent of C_SAH, where
//   * C_v(D)          is the MEASURED cost of a real build at budget D (from the
//                     .nospdp record -- never a model of the cost),
//   * bestFixedDepth  is the single D minimising mean_v C_v(D)/C_v,SAH, i.e. the
//                     ceiling of any predictor that always answers the same
//                     depth, and
//   * D*_v(lambda)    is argmin_D [ C_v(D)/C_v,SAH + lambda * planes(D) ], the
//                     per-view optimum under a rebuild-cost price lambda.
//
// If that gain is under the threshold for every lambda, the depth head is
// pointless and training must not start. A negative result here is a valid
// outcome and is reported as one.
//
// WHAT IS DELIBERATELY NOT REPORTED
// ---------------------------------
// Plan section 1.2 row (d) "best fixed depth with the best constant planes"
// needs the cost of a tree built from ONE pose-independent (axis, t) set. That
// number cannot be derived from the stored cost vectors -- it requires rebuilding
// the tree per view with the constant planes and re-tracing the view's rays -- so
// the audit does not estimate it and does not print a number for it. It is
// reported as `unavailable` with that reason. Estimating it from a fit or a
// surrogate would be exactly the kind of fabricated figure the plan's
// "no claim beyond what was measured" rule forbids.

#include "nosp/Core.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/DepthPlaneDatasetFile.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"   // RatioStats, AuditConfig (reused, not redefined)

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// One lambda's audit row over one group of views.
struct DepthPlaneLambdaRow {
    float lambda = 0.0f;
    /// mean_v min_D [ C_v(D)/C_v,SAH + lambda * planes(D) ] over finite views.
    RatioStats oracleBestBudget;
    /// The single D whose mean ratio is lowest, and that mean ratio.
    std::uint32_t bestFixedDepth = 0;
    RatioStats bestFixedDepthAny;   ///< mean ratio of `bestFixedDepth`
    RatioStats rootOnly;            ///< budget 1: the Model 1 equivalent
    RatioStats randomBudget;        ///< uniformly drawn D per view (seeded)
    /// (bestFixedDepthAny.mean - oracleBestBudget.mean) * 100. THE gate quantity.
    double gainPct = 0.0;
    bool passed = false;
};

/// One distance shell's audit.
struct DepthPlaneShellAudit {
    double radius = 0.0;            ///< mean camera distance from the scene centre
    std::size_t views = 0;
    std::vector<DepthPlaneLambdaRow> rows;   ///< one per lambda in the grid
};

/// Full audit over a `.nospdp` dataset.
struct DepthPlaneAuditReport {
    std::size_t views = 0;                 ///< records examined
    std::size_t validViews = 0;            ///< records with a finite C_SAH > 0
    RatioStats sah;                        ///< identically 1.0 by construction
    std::uint32_t bestFixedDepthPooled = 0;
    RatioStats bestFixedDepthPlanes;       ///< mean ratio of `bestFixedDepthPooled`
    RatioStats rootOnlyPooled;
    RatioStats randomPooled;
    std::vector<DepthPlaneLambdaRow> pooledRows;
    std::vector<DepthPlaneShellAudit> shells;

    /// Gate 1: gain >= config.minHeadroomPct on >= 2 shells for SOME lambda.
    bool gatePassed = false;
    std::uint32_t shellsPassingBest = 0;   ///< shells passing for the best lambda
    float bestLambda = 0.0f;
    double bestGainPct = 0.0;
    double gateThresholdPct = 1.0;
    bool groupByRadius = false;
    std::string verdictReason;
    AuditConfig config;
};

/// Run the depth-budget audit over the records of one `.nospdp` file.
///
/// \p sceneBounds is used only to derive the orbit centre for shell grouping; it
/// may be null, in which case the shell grouping falls back to the centroid of
/// the camera positions (which is the orbit centre for any orbit rig, so the two
/// agree in practice).
[[nodiscard]] DepthPlaneAuditReport AuditDepthPlanes(std::span<const DepthPlaneRecord> records,
                                                     const AuditConfig& config,
                                                     bool groupByRadius = true);

/// Markdown report. Includes the per-lambda gate table and, when grouped, one
/// section per distance shell followed by the pooled rows.
[[nodiscard]] std::string FormatDepthPlaneAuditMarkdown(const DepthPlaneAuditReport& report);

/// Compact machine-readable form for the playground flow, so the flow reads the
/// gate verdict without regex-scraping the markdown.
[[nodiscard]] std::string FormatDepthPlaneAuditJson(const DepthPlaneAuditReport& report);

} // namespace nosp::spatial
