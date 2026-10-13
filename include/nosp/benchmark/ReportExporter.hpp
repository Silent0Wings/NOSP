#pragma once

#include "nosp/Core.hpp"
#include <string>
#include <vector>
#include <map>
#include <cstdint>
#include <fstream>
#include <sstream>

#include "nosp/benchmark/AutomatedReportExporter.hpp"

namespace nosp::benchmark {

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

} // namespace nosp::benchmark
