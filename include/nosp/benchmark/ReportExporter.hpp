#pragma once

#include "nosp/Core.hpp"
#include <string>
#include <vector>
#include <map>
#include <cstdint>
#include <fstream>
#include <sstream>

namespace nosp::benchmark {

/// Backend type for performance comparison
enum class BackendType {
    BRUTE_FORCE,
    UNIFORM_GRID,
    OCTREE,
    BVH,
    NOSP_MODEL1,
    NOSP_MODEL2,
    UNKNOWN
};

/// Performance metrics for a single benchmark run
struct BenchmarkMetrics {
    std::string backendName;
    BackendType backendType = BackendType::UNKNOWN;
    
    // Timing metrics (in microseconds)
    double queryTimeUs = 0.0;           ///< Time to query the spatial index
    
    // Query results
    std::uint32_t visibleCount = 0;    ///< Number of visible objects
    std::uint32_t totalCount = 0;      ///< Total number of objects
    double cullingRatio = 0.0;         ///< Ratio of culled objects (0.0 to 1.0)
    
    // Statistical metrics
    double meanQueryTimeUs = 0.0;      ///< Mean query time across multiple runs
    double medianQueryTimeUs = 0.0;   ///< Median query time
    double p95QueryTimeUs = 0.0;       ///< 95th percentile query time
    double stdDevQueryTimeUs = 0.0;   ///< Standard deviation of query times
};

/// Viewpoint-specific metrics
struct ViewpointMetrics {
    std::uint32_t viewpointId = 0;
    std::string backendName;        ///< Name of the backend for this viewpoint
    Vector3 cameraPosition;
    Vector3 cameraTarget;
    float cameraFov = 0.0f;
    
    // Per-viewpoint timing
    double queryTimeUs = 0.0;
    std::uint32_t visibleCount = 0;
    std::uint32_t totalCount = 0;
};

/// Complete benchmark dataset for a single backend
struct BackendDataset {
    std::string backendName;
    BackendType backendType = BackendType::UNKNOWN;
    std::vector<ViewpointMetrics> viewpoints;
    BenchmarkMetrics aggregated;
};

/// Report configuration
struct ReportConfig {
    std::string outputDirectory = ".ignore/benchmark_results/"; ///< Output directory for reports
    std::string reportPrefix = "nosp_report_";           ///< Prefix for report files
    bool generateCSV = true;                            ///< Generate CSV report
    bool generateMarkdown = true;                      ///< Generate Markdown report
    
    // Formatting options
    int decimalPrecision = 4;                         ///< Decimal precision for numeric values
    bool useScientificNotation = false;               ///< Use scientific notation for small values
};

/// Report exporter for benchmark results
/// 
/// Exports CSV and Markdown performance comparison reports
/// with summary statistics (mean, median, p95, stddev).
class ReportExporter {
public:
    /// Constructor with default configuration
    ReportExporter();
    
    /// Constructor with custom configuration
    explicit ReportExporter(const ReportConfig& config);
    
    /// Set the report configuration
    void SetConfig(const ReportConfig& config);
    
    /// Get the current configuration
    const ReportConfig& GetConfig() const;
    
    /// Add a complete dataset for a backend
    /// @param dataset The dataset to add
    void AddDataset(const BackendDataset& dataset);
    
    /// Add metrics for a single benchmark run
    /// @param metrics The metrics to add
    void AddMetrics(const BenchmarkMetrics& metrics);
    
    /// Add viewpoint-specific metrics
    /// @param backendName Name of the backend
    /// @param viewpointMetrics Viewpoint-specific metrics
    void AddViewpointMetrics(const std::string& backendName, const ViewpointMetrics& viewpointMetrics);
    
    /// Clear all stored data
    void Clear();
    
    /// Clear datasets for a specific backend
    void ClearBackend(const std::string& backendName);
    
    /// Generate and export all reports
    /// @param timestamp Optional timestamp for report filenames
    /// @return true if all reports were generated successfully
    bool ExportAll(const std::string& timestamp = "");
    
    /// Generate and export CSV report
    /// @param filename Output filename; empty uses default naming
    /// @return true if CSV was generated successfully
    bool ExportCSV(const std::string& filename = "");
    
    /// Generate and export Markdown report
    /// @param filename Output filename; empty uses default naming
    /// @return true if Markdown was generated successfully
    bool ExportMarkdown(const std::string& filename = "");
    
    /// Calculate speedup factors relative to a baseline backend
    /// @param baselineBackend Name of the baseline backend
    /// @return Map of backend names to speedup factors
    std::map<std::string, double> CalculateSpeedupFactors(const std::string& baselineBackend) const;
    
    /// Get all backend names
    std::vector<std::string> GetBackendNames() const;
    
    /// Get the number of backends
    std::size_t GetBackendCount() const;
    
    /// Get the number of viewpoints for a backend
    std::size_t GetViewpointCount(const std::string& backendName) const;
    
    /// Check if a backend exists
    bool HasBackend(const std::string& backendName) const;

private:
    ReportConfig config_;
    std::map<std::string, BackendDataset> datasets_;
    
    /// Helper to create output directory if it doesn't exist
    bool EnsureOutputDirectory() const;
    
    /// Resolve an export filename to a full output path
    std::string ResolveOutputPath(const std::string& filename,
                                   const std::string& defaultFilename,
                                   const char* extension) const;
    
    /// Helper to generate timestamp string
    std::string GenerateTimestamp() const;
    
    /// Helper to format numeric value
    std::string FormatValue(double value, int precision = -1) const;
    
    /// Helper to calculate mean
    double CalculateMean(const std::vector<double>& values) const;
    
    /// Helper to calculate median
    double CalculateMedian(std::vector<double> values) const;
    
    /// Helper to calculate standard deviation
    double CalculateStdDev(const std::vector<double>& values, double mean) const;
    
    /// Helper to calculate percentile
    double CalculatePercentile(std::vector<double> values, double percentile) const;
    
    /// Helper to aggregate metrics from viewpoints
    BenchmarkMetrics AggregateMetrics(const std::vector<ViewpointMetrics>& viewpoints) const;
    
    /// Helper to write CSV file
    bool WriteCSV(const std::string& filepath, const std::string& content) const;
    
    /// Helper to write Markdown file
    bool WriteMarkdown(const std::string& filepath, const std::string& content) const;
    
    /// Generate CSV content
    std::string GenerateCSVContent() const;
    
    /// Generate Markdown content
    std::string GenerateMarkdownContent() const;
};

/// Convenience function to convert BackendType to string
[[nodiscard]] inline std::string BackendTypeToString(BackendType type) {
    switch (type) {
        case BackendType::BRUTE_FORCE: return "Brute Force";
        case BackendType::UNIFORM_GRID: return "Uniform Grid";
        case BackendType::OCTREE: return "Octree";
        case BackendType::BVH: return "BVH";
        case BackendType::NOSP_MODEL1: return "NOSP Model 1";
        case BackendType::NOSP_MODEL2: return "NOSP Model 2";
        case BackendType::UNKNOWN: return "Unknown";
        default: return "Unknown";
    }
}

/// Convenience function to convert string to BackendType
[[nodiscard]] inline BackendType StringToBackendType(const std::string& name) {
    if (name == "Brute Force" || name == "brute_force" || name == "BRUTE_FORCE") {
        return BackendType::BRUTE_FORCE;
    } else if (name == "Uniform Grid" || name == "uniform_grid" || name == "UNIFORM_GRID") {
        return BackendType::UNIFORM_GRID;
    } else if (name == "Octree" || name == "octree" || name == "OCTREE") {
        return BackendType::OCTREE;
    } else if (name == "BVH" || name == "bvh") {
        return BackendType::BVH;
    } else if (name == "NOSP Model 1" || name == "nosp_model1" || name == "NOSP_MODEL1") {
        return BackendType::NOSP_MODEL1;
    } else if (name == "NOSP Model 2" || name == "nosp_model2" || name == "NOSP_MODEL2") {
        return BackendType::NOSP_MODEL2;
    }
    return BackendType::UNKNOWN;
}

/// Convenience function to calculate speedup factor
/// @param baselineTime Baseline time in microseconds
/// @param testTime Test time in microseconds
/// @return Speedup factor (baselineTime / testTime)
[[nodiscard]] inline double CalculateSpeedupFactor(double baselineTime, double testTime) {
    if (baselineTime <= 0.0 || testTime <= 0.0) {
        return 1.0;
    }
    return baselineTime / testTime;
}

} // namespace nosp::benchmark
