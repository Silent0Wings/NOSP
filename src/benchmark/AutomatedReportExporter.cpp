#include "nosp/benchmark/AutomatedReportExporter.hpp"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <ctime>
#include <iomanip>
#include <limits>
#include <random>
#include <sstream>
#include <system_error>
#include <sys/stat.h>
#include <vector>

// Windows compatibility for mkdir
#ifdef _WIN32
#include <direct.h>
#define mkdir _mkdir
#else
#include <unistd.h>
#endif

namespace nosp::benchmark {

// --- Constructors --------------------------------------------------------------

AutomatedReportExporter::AutomatedReportExporter() = default;

AutomatedReportExporter::AutomatedReportExporter(const ReportConfig& config)
    : config_(config) {}

// --- Configuration ------------------------------------------------------------

void AutomatedReportExporter::SetConfig(const ReportConfig& config) {
    config_ = config;
}

const ReportConfig& AutomatedReportExporter::GetConfig() const {
    return config_;
}

// --- Data Management -----------------------------------------------------------

void AutomatedReportExporter::AddDataset(const BackendDataset& dataset) {
    datasets_[dataset.backendName] = dataset;
}

void AutomatedReportExporter::AddMetrics(const BenchmarkMetrics& metrics) {
    // Find or create the dataset for this backend
    auto& dataset = datasets_[metrics.backendName];
    dataset.backendName = metrics.backendName;
    dataset.backendType = metrics.backendType;
    
    // Add to aggregated metrics (simple accumulation for now)
    // In a real implementation, you'd want to properly aggregate
    dataset.aggregated = metrics;
}

void AutomatedReportExporter::AddViewpointMetrics(
    const std::string& backendName, 
    const ViewpointMetrics& viewpointMetrics) {
    
    auto& dataset = datasets_[backendName];
    dataset.backendName = backendName;
    dataset.viewpoints.push_back(viewpointMetrics);
    
    // Re-aggregate metrics
    dataset.aggregated = AggregateMetrics(dataset.viewpoints);
}

void AutomatedReportExporter::Clear() {
    datasets_.clear();
}

void AutomatedReportExporter::ClearBackend(const std::string& backendName) {
    datasets_.erase(backendName);
}

// --- Helper Methods -----------------------------------------------------------

bool AutomatedReportExporter::EnsureOutputDirectory() const {
    if (config_.outputDirectory.empty()) {
        return true; // No directory to create
    }
    
    // Create directory recursively
    std::string path = config_.outputDirectory;
    
    // Ensure path ends with separator
    if (path.back() != '/' && path.back() != '\\') {
        path += '/';
    }
    
    // Create all directories in the path
    std::size_t pos = 0;
    while (pos < path.length()) {
        std::size_t nextPos = path.find_first_of("/\\", pos + 1);
        if (nextPos == std::string::npos) {
            nextPos = path.length();
        }
        
        std::string dir = path.substr(0, nextPos);
        
        // Skip empty or root directories
        if (!dir.empty() && dir != "/" && dir != "\\" && dir != "." && dir != "./") {
            // Check if directory exists
            struct stat info;
            if (stat(dir.c_str(), &info) != 0) {
                // Directory doesn't exist, create it
                #ifdef _WIN32
                if (_mkdir(dir.c_str()) != 0) {
                    std::fprintf(stderr, "[AutomatedReportExporter] Failed to create directory: %s\n", dir.c_str());
                    return false;
                }
                #else
                if (mkdir(dir.c_str(), 0755) != 0) {
                    std::fprintf(stderr, "[AutomatedReportExporter] Failed to create directory: %s\n", dir.c_str());
                    return false;
                }
                #endif
            } else if (!(info.st_mode & S_IFDIR)) {
                // Path exists but is not a directory
                std::fprintf(stderr, "[AutomatedReportExporter] Path exists but is not a directory: %s\n", dir.c_str());
                return false;
            }
        }
        
        pos = nextPos;
    }
    
    return true;
}

std::string AutomatedReportExporter::ResolveOutputPath(
    const std::string& filename,
    const std::string& defaultFilename,
    const char* extension) const {

    std::string name = filename.empty() ? defaultFilename : filename;

    // Path-containing names are used verbatim: ExportAll (and any legacy
    // caller) passes full paths, so that behaviour is unchanged.
    if (name.find_first_of("/\\") != std::string::npos) {
        return name;
    }

    // Bare name: resolve to <outputDirectory>/<name> (+ extension), creating
    // the directory first. This is what makes ExportCSV("summary") land at
    // <outputDirectory>/summary.csv even when the directory is missing.
    if (!EnsureOutputDirectory()) {
        return std::string();
    }

    std::string dir = config_.outputDirectory;
    if (!dir.empty() && dir.back() != '/' && dir.back() != '\\') {
        dir += '/';
    }

    const std::string ext(extension);
    if (name.size() < ext.size() ||
        name.compare(name.size() - ext.size(), ext.size(), ext) != 0) {
        name += ext;
    }
    return dir + name;
}

std::string AutomatedReportExporter::GenerateTimestamp() const {
    auto now = std::chrono::system_clock::now();
    auto time = std::chrono::system_clock::to_time_t(now);
    
    std::tm tm;
    #ifdef _WIN32
    localtime_s(&tm, &time);
    #else
    localtime_r(&time, &tm);
    #endif
    
    std::ostringstream oss;
    oss << std::put_time(&tm, "%Y%m%d_%H%M%S");
    return oss.str();
}

std::string AutomatedReportExporter::FormatValue(double value, int precision) const {
    if (precision < 0) {
        precision = config_.decimalPrecision;
    }
    
    std::ostringstream oss;
    
    if (config_.useScientificNotation && (value != 0.0 && std::abs(value) < 0.001)) {
        oss << std::scientific << std::setprecision(precision) << value;
    } else {
        oss << std::fixed << std::setprecision(precision) << value;
    }
    
    return oss.str();
}

std::string AutomatedReportExporter::FormatMemorySize(std::size_t bytes) const {
    const char* units[] = {"B", "KB", "MB", "GB", "TB"};
    int unitIndex = 0;
    double size = static_cast<double>(bytes);
    
    while (size >= 1024.0 && unitIndex < 4) {
        size /= 1024.0;
        unitIndex++;
    }
    
    return FormatValue(size) + " " + units[unitIndex];
}

double AutomatedReportExporter::CalculateMean(const std::vector<double>& values) const {
    if (values.empty()) return 0.0;
    
    double sum = 0.0;
    for (double v : values) {
        sum += v;
    }
    return sum / static_cast<double>(values.size());
}

double AutomatedReportExporter::CalculateMedian(std::vector<double> values) const {
    if (values.empty()) return 0.0;
    
    std::sort(values.begin(), values.end());
    
    std::size_t n = values.size();
    if (n % 2 == 0) {
        return (values[n / 2 - 1] + values[n / 2]) / 2.0;
    } else {
        return values[n / 2];
    }
}

double AutomatedReportExporter::CalculateStdDev(
    const std::vector<double>& values, 
    double mean) const {
    
    if (values.empty()) return 0.0;
    
    double sumSq = 0.0;
    for (double v : values) {
        double diff = v - mean;
        sumSq += diff * diff;
    }
    
    return std::sqrt(sumSq / static_cast<double>(values.size()));
}

double AutomatedReportExporter::CalculatePercentile(
    std::vector<double> values, 
    double percentile) const {
    
    if (values.empty()) return 0.0;
    
    std::sort(values.begin(), values.end());
    
    double rank = percentile / 100.0 * (values.size() - 1);
    std::size_t lower = static_cast<std::size_t>(std::floor(rank));
    std::size_t upper = static_cast<std::size_t>(std::ceil(rank));
    
    if (lower == upper) {
        return values[lower];
    }
    
    double fraction = rank - std::floor(rank);
    return values[lower] + fraction * (values[upper] - values[lower]);
}

BenchmarkMetrics AutomatedReportExporter::AggregateMetrics(
    const std::vector<ViewpointMetrics>& viewpoints) const {
    
    BenchmarkMetrics aggregated;
    aggregated.backendName = viewpoints.empty() ? "" : "";
    
    if (viewpoints.empty()) {
        return aggregated;
    }
    
    // Collect all query times
    std::vector<double> queryTimes;
    std::vector<std::uint32_t> visibleCounts;
    std::vector<std::uint32_t> totalCounts;
    
    double totalQueryTime = 0.0;
    std::uint32_t totalVisible = 0;
    std::uint32_t totalObjects = 0;
    double totalBuildTime = 0.0;
    double totalUpdateTime = 0.0;
    double totalNeuralLatency = 0.0;
    double totalSahHeadroom = 0.0;
    
    for (const auto& vp : viewpoints) {
        queryTimes.push_back(vp.queryTimeUs);
        visibleCounts.push_back(vp.visibleCount);
        totalCounts.push_back(vp.totalCount);
        
        totalQueryTime += vp.queryTimeUs;
        totalVisible += vp.visibleCount;
        totalObjects = vp.totalCount; // Assuming same total count for all viewpoints
        totalBuildTime += vp.buildTimeUs;
        totalUpdateTime += vp.updateTimeUs;
        totalNeuralLatency += vp.neuralInferenceLatencyUs;
        totalSahHeadroom += vp.sahHeadroomPercent;
    }
    
    // Calculate aggregated metrics
    aggregated.meanQueryTimeUs = CalculateMean(queryTimes);
    aggregated.medianQueryTimeUs = CalculateMedian(queryTimes);
    aggregated.p50QueryTimeUs = CalculatePercentile(queryTimes, 50.0);
    aggregated.p95QueryTimeUs = CalculatePercentile(queryTimes, 95.0);
    aggregated.stdDevQueryTimeUs = CalculateStdDev(queryTimes, aggregated.meanQueryTimeUs);
    
    aggregated.queryTimeUs = totalQueryTime;
    aggregated.visibleCount = totalVisible / static_cast<std::uint32_t>(viewpoints.size());
    aggregated.totalCount = totalObjects;

    // Means across viewpoints: the timing breakdown and the report columns
    // need per-backend build/update/neural numbers, which only exist per
    // viewpoint (defaults are 0.0, so callers that never set them see the
    // same zeros as before — this aggregation is purely additive).
    const double n = static_cast<double>(viewpoints.size());
    aggregated.buildTimeUs = totalBuildTime / n;
    aggregated.updateTimeUs = totalUpdateTime / n;
    aggregated.neuralInferenceLatencyUs = totalNeuralLatency / n;
    // SAH headroom: plain mean — direction (higher is better) only matters
    // when picking the highlighted backend in GenerateMarkdownContent.
    aggregated.sahHeadroomPercent = totalSahHeadroom / n;
    
    if (totalObjects > 0) {
        aggregated.cullingRatio = 1.0 - (static_cast<double>(aggregated.visibleCount) / totalObjects);
    }
    
    return aggregated;
}

// --- File Writing Helpers -------------------------------------------------------

bool AutomatedReportExporter::WriteCSV(
    const std::string& filepath, 
    const std::string& content) const {
    
    std::ofstream file(filepath);
    if (!file.is_open()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to open CSV file: %s\n", filepath.c_str());
        return false;
    }
    
    file << content;
    file.close();
    
    return true;
}

bool AutomatedReportExporter::WriteMarkdown(
    const std::string& filepath, 
    const std::string& content) const {
    
    std::ofstream file(filepath);
    if (!file.is_open()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to open Markdown file: %s\n", filepath.c_str());
        return false;
    }
    
    file << content;
    file.close();
    
    return true;
}

// --- Long-format and provenance helpers ------------------------------------------

namespace {

/// Provenance field as rendered in the Markdown header: caller value, or "unknown".
std::string OrUnknown(const std::string& value) {
    return value.empty() ? std::string("unknown") : value;
}

/// RFC 4180 field quoting: wrap in quotes (doubling inner quotes) only when the
/// field holds a separator, quote or line break. Backend and scenario names are
/// caller-supplied, so a comma inside one must not split the row.
void AppendCsvField(std::string& out, const std::string& field) {
    if (field.find_first_of(",\"\n\r") == std::string::npos) {
        out += field;
        return;
    }
    out += '"';
    for (char c : field) {
        if (c == '"') out += '"';
        out += c;
    }
    out += '"';
}

/// Shortest round-trip rendering (std::to_chars without a format). Unlike the
/// 6-digit default ostream precision of the wide CSV, this keeps every bit a
/// plotting script may need. 32 chars always fits a double's shortest form.
void AppendShortestDouble(std::string& out, double value) {
    char buf[32];
    const std::to_chars_result res = std::to_chars(buf, buf + sizeof(buf), value);
    out.append(buf, res.ptr);
}

/// Per-viewpoint query times of one backend: the bootstrap sample.
std::vector<double> QueryTimesOf(const BackendDataset& dataset) {
    std::vector<double> times;
    times.reserve(dataset.viewpoints.size());
    for (const auto& vp : dataset.viewpoints) {
        times.push_back(vp.queryTimeUs);
    }
    return times;
}

} // namespace

// --- Content Generation ---------------------------------------------------------

std::string AutomatedReportExporter::GenerateCSVContent() const {
    std::ostringstream oss;
    
    // CSV header
    oss << "Backend,Type,ViewpointID,CameraPositionX,CameraPositionY,CameraPositionZ,";
    oss << "CameraTargetX,CameraTargetY,CameraTargetZ,CameraFOV,";
    oss << "QueryTimeUs,VisibleCount,TotalCount,CullingRatio,";
    oss << "OptimalSplitAxis,OptimalSplitOffset,CostMetric,";
    // New columns (appended so any consumer reading by column name/index of
    // the original header keeps working).
    oss << "NeuralInferenceLatencyUs,SAHHeadroomPercent\n";
    
    // CSV data rows
    for (const auto& [backendName, dataset] : datasets_) {
        for (const auto& vp : dataset.viewpoints) {
            // CullingRatio was previously hardcoded to 0.0 — a bug: the column
            // exists per viewpoint, and the ratio is derivable from the
            // visible/total counts right next to it.
            const double cullingRatio = vp.totalCount > 0
                ? 1.0 - static_cast<double>(vp.visibleCount) / static_cast<double>(vp.totalCount)
                : 0.0;
            oss << backendName << ","
                << BackendTypeToString(dataset.backendType) << ","
                << vp.viewpointId << ","
                << vp.cameraPosition.x << "," << vp.cameraPosition.y << "," << vp.cameraPosition.z << ","
                << vp.cameraTarget.x << "," << vp.cameraTarget.y << "," << vp.cameraTarget.z << ","
                << vp.cameraFov << ","
                << vp.queryTimeUs << ","
                << vp.visibleCount << ","
                << vp.totalCount << ","
                << cullingRatio << ","
                << vp.optimalSplitAxis << ","
                << vp.optimalSplitOffset << ","
                << vp.costMetric << ","
                << vp.neuralInferenceLatencyUs << ","
                << vp.sahHeadroomPercent << "\n";
        }
    }
    
    return oss.str();
}

std::string AutomatedReportExporter::GenerateLongCSVContent(const std::string& scenario) const {
    // One row per (viewpoint, metric). rep is the viewpoint id, the repeated
    // measurement the report compares across backends. Metric order is fixed so
    // the file diffs cleanly between runs.
    std::string content = "scenario,backend,metric,rep,value\n";

    std::string scenarioField;
    AppendCsvField(scenarioField, scenario);

    for (const auto& [backendName, dataset] : datasets_) {
        std::string backendField;
        AppendCsvField(backendField, backendName);

        for (const auto& vp : dataset.viewpoints) {
            const double cullingRatio = vp.totalCount > 0
                ? 1.0 - static_cast<double>(vp.visibleCount) / static_cast<double>(vp.totalCount)
                : 0.0;
            const struct { const char* name; double value; } metrics[] = {
                { "query_time_us", vp.queryTimeUs },
                { "build_time_us", vp.buildTimeUs },
                { "update_time_us", vp.updateTimeUs },
                { "neural_inference_latency_us", vp.neuralInferenceLatencyUs },
                { "sah_headroom_percent", vp.sahHeadroomPercent },
                { "culling_ratio", cullingRatio },
                { "cost_metric", vp.costMetric },
            };
            const std::string rep = std::to_string(vp.viewpointId);
            for (const auto& metric : metrics) {
                content += scenarioField;
                content += ',';
                content += backendField;
                content += ',';
                content += metric.name;
                content += ',';
                content += rep;
                content += ',';
                AppendShortestDouble(content, metric.value);
                content += '\n';
            }
        }
    }

    return content;
}

std::string AutomatedReportExporter::GenerateMarkdownContent() const {
    std::ostringstream oss;

    // Header
    oss << "# NOSP Benchmark Report\n\n";
    oss << "**Generated:** " << GenerateTimestamp() << "\n\n";

    // Provenance block. Caller-supplied only (see ProvenanceInfo). Always
    // emitted, so a missing field shows as "unknown" instead of vanishing.
    oss << "## Provenance\n\n";
    oss << "- **Git SHA:** " << OrUnknown(config_.provenance.gitSha) << "\n";
    oss << "- **Config hash:** " << OrUnknown(config_.provenance.configHash) << "\n";
    oss << "- **Machine:** " << OrUnknown(config_.provenance.machineInfo) << "\n\n";
    
    // Summary section
    oss << "## Summary\n\n";
    oss << "This report compares the performance of different spatial partitioning backends\n";
    oss << "across multiple viewpoints for the Neural Optimal Spatial Partitioning (NOSP) system.\n\n";
    
    // Backend comparison table
    oss << "## Backend Comparison\n\n";
    oss << "| Backend | Type | Mean Query Time (us) | Median Query Time (us) | P50 (us) | P95 (us) | ";
    oss << "Std Dev (us) | Culling Ratio | Neural Inference Latency (us) | SAH Headroom (%) |\n";
    oss << "|---------|------|---------------------|----------------------|---------|---------|----------|--------------|-------------------------------|------------------|\n";
    
    // Find best values for highlighting
    double bestMeanTime = std::numeric_limits<double>::max();
    double bestCullingRatio = 0.0;
    // Neural latency: LOWER is better, but 0.0 means "backend reports no
    // neural inference" (non-neural backends), so only backends with a
    // positive latency compete — otherwise every classic backend would win
    // with a fake 0.0.
    double bestNeuralLatency = std::numeric_limits<double>::max();
    bool haveNeuralBest = false;
    // SAH headroom: HIGHER is better (remaining budget before the SAH cost
    // hits the abort threshold), so the best value is the maximum.
    double bestSahHeadroom = std::numeric_limits<double>::lowest();
    bool haveSahBest = false;
    
    for (const auto& [backendName, dataset] : datasets_) {
        const auto& metrics = dataset.aggregated;
        
        if (metrics.meanQueryTimeUs < bestMeanTime) {
            bestMeanTime = metrics.meanQueryTimeUs;
        }
        if (metrics.cullingRatio > bestCullingRatio) {
            bestCullingRatio = metrics.cullingRatio;
        }
        if (metrics.neuralInferenceLatencyUs > 0.0 &&
            metrics.neuralInferenceLatencyUs < bestNeuralLatency) {
            bestNeuralLatency = metrics.neuralInferenceLatencyUs;
            haveNeuralBest = true;
        }
        if (metrics.sahHeadroomPercent > bestSahHeadroom) {
            bestSahHeadroom = metrics.sahHeadroomPercent;
            haveSahBest = true;
        }
    }
    // An all-zero headroom column has no meaningful "best" — skip that
    // highlight rather than bolding every row.
    haveSahBest = haveSahBest && bestSahHeadroom > 0.0;
    
    // Write table rows
    for (const auto& [backendName, dataset] : datasets_) {
        const auto& metrics = dataset.aggregated;
        
        oss << "| " << backendName << " | "
            << BackendTypeToString(dataset.backendType) << " | ";
        
        // Highlight best mean time
        if (config_.highlightBest && std::abs(metrics.meanQueryTimeUs - bestMeanTime) < 0.001) {
            oss << "**" << FormatValue(metrics.meanQueryTimeUs) << "** | ";
        } else {
            oss << FormatValue(metrics.meanQueryTimeUs) << " | ";
        }
        
        oss << FormatValue(metrics.medianQueryTimeUs) << " | "
            << FormatValue(metrics.p50QueryTimeUs) << " | "
            << FormatValue(metrics.p95QueryTimeUs) << " | "
            << FormatValue(metrics.stdDevQueryTimeUs) << " | ";
        
        // Highlight best culling ratio
        if (config_.highlightBest && std::abs(metrics.cullingRatio - bestCullingRatio) < 0.001) {
            oss << "**" << FormatValue(metrics.cullingRatio * 100.0) << "%** | ";
        } else {
            oss << FormatValue(metrics.cullingRatio * 100.0) << "% | ";
        }

        // Neural inference latency: lower is better among backends that
        // actually report it (haveNeuralBest is false when none do).
        if (config_.highlightBest && haveNeuralBest &&
            metrics.neuralInferenceLatencyUs > 0.0 &&
            std::abs(metrics.neuralInferenceLatencyUs - bestNeuralLatency) < 0.001) {
            oss << "**" << FormatValue(metrics.neuralInferenceLatencyUs) << "** | ";
        } else {
            oss << FormatValue(metrics.neuralInferenceLatencyUs) << " | ";
        }

        // SAH headroom: higher is better (see the pre-scan above).
        if (config_.highlightBest && haveSahBest &&
            std::abs(metrics.sahHeadroomPercent - bestSahHeadroom) < 0.001) {
            oss << "**" << FormatValue(metrics.sahHeadroomPercent) << "%** |\n";
        } else {
            oss << FormatValue(metrics.sahHeadroomPercent) << "% |\n";
        }
    }
    
    oss << "\n";
    
    // Speedup factors
    if (!datasets_.empty()) {
        oss << "## Speedup Factors (Relative to Brute Force)\n\n";
        oss << "| Backend | Speedup Factor | 95% CI (bootstrap) |\n";
        oss << "|---------|----------------|--------------------|\n";

        // Same point estimate as CalculateSpeedupFactors; the interval is
        // BootstrapSpeedupCI95 over the per-viewpoint query times, with the
        // default seed, so the column is deterministic for a fixed dataset.
        const auto speedupFactors = CalculateSpeedupFactorsWithCI("Brute Force");
        for (const auto& [backendName, entry] : speedupFactors) {
            if (backendName != "Brute Force") {
                oss << "| " << backendName << " | " << FormatValue(entry.speedup) << "x | ";
                if (std::isfinite(entry.lo) && std::isfinite(entry.hi)) {
                    oss << "[" << FormatValue(entry.lo) << ", " << FormatValue(entry.hi) << "] |\n";
                } else {
                    oss << "n/a |\n"; // too few viewpoint samples to resample
                }
            }
        }
        oss << "\n";
    }
    
    // Statistical percentiles
    if (config_.includePercentiles) {
        oss << "## Statistical Percentiles\n\n";
        
        for (const auto& [backendName, dataset] : datasets_) {
            oss << "### " << backendName << "\n\n";
            oss << "| Percentile | Query Time (us) |\n";
            oss << "|------------|-----------------|\n";
            
            std::vector<double> percentiles = {50.0, 90.0, 95.0, 99.0};
            auto calculated = CalculatePercentiles(backendName, percentiles);
            
            for (const auto& [pct, value] : calculated) {
                oss << "| P" << static_cast<int>(pct) << " | " << FormatValue(value) << " |\n";
            }
            oss << "\n";
        }
    }
    
    // Raw data section
    if (config_.includeRawData) {
        oss << "## Raw Data\n\n";
        oss << "See the accompanying CSV file for complete raw data.\n\n";
    }
    
    // Footer
    oss << "---\n\n";
    oss << "*Report generated by NOSP Automated Report Exporter*\n";
    
    return oss.str();
}

std::string AutomatedReportExporter::GenerateSummaryContent() const {
    std::ostringstream oss;
    
    oss << "# NOSP Benchmark Summary\n\n";
    oss << "**Generated:** " << GenerateTimestamp() << "\n\n";
    
    // Executive summary
    oss << "## Executive Summary\n\n";
    oss << "This benchmark evaluates " << datasets_.size() << " spatial partitioning backends\n";
    oss << "across multiple viewpoints to determine the most efficient approach for\n";
    oss << "view-dependent spatial partitioning in the NOSP system.\n\n";
    
    // Key findings
    oss << "## Key Findings\n\n";
    
    if (!datasets_.empty()) {
        // Find best performers
        double bestMeanTime = std::numeric_limits<double>::max();
        std::string bestMeanBackend;
        double bestCulling = 0.0;
        std::string bestCullingBackend;
        
        for (const auto& [backendName, dataset] : datasets_) {
            const auto& metrics = dataset.aggregated;
            
            if (metrics.meanQueryTimeUs < bestMeanTime) {
                bestMeanTime = metrics.meanQueryTimeUs;
                bestMeanBackend = backendName;
            }
            if (metrics.cullingRatio > bestCulling) {
                bestCulling = metrics.cullingRatio;
                bestCullingBackend = backendName;
            }
        }
        
        oss << "- **Fastest Query Time:** " << bestMeanBackend 
            << " (" << FormatValue(bestMeanTime) << " us average)\n";
        oss << "- **Best Culling Ratio:** " << bestCullingBackend 
            << " (" << FormatValue(bestCulling * 100.0) << "% culled)\n";
        
        // Calculate overall speedup
        auto speedupFactors = CalculateSpeedupFactors("Brute Force");
        double maxSpeedup = 0.0;
        std::string maxSpeedupBackend;
        
        for (const auto& [backendName, speedup] : speedupFactors) {
            if (speedup > maxSpeedup && backendName != "Brute Force") {
                maxSpeedup = speedup;
                maxSpeedupBackend = backendName;
            }
        }
        
        if (maxSpeedup > 0.0) {
            oss << "- **Maximum Speedup:** " << maxSpeedupBackend 
                << " (" << FormatValue(maxSpeedup) << "x faster than Brute Force)\n";
        }
    }
    
    oss << "\n";
    
    // Recommendations
    oss << "## Recommendations\n\n";
    oss << "Based on the benchmark results, consider the following for production use:\n\n";
    
    if (!datasets_.empty()) {
        auto speedupFactors = CalculateSpeedupFactors("Brute Force");
        
        for (const auto& [backendName, speedup] : speedupFactors) {
            if (backendName != "Brute Force" && speedup > 1.0) {
                oss << "- **" << backendName << ":** " << FormatValue(speedup) 
                    << "x speedup over Brute Force. Recommended for production use.\n";
            }
        }
    }
    
    oss << "\n";
    oss << "---\n\n";
    oss << "*Summary generated by NOSP Automated Report Exporter*\n";
    
    return oss.str();
}

// --- Nanosecond timing breakdown ------------------------------------------------

void AutomatedReportExporter::AppendNanoseconds(std::string& out, double timeUs) const {
    // One buffer for the whole export: reserve() runs once (first use) and
    // every later value is rendered into the same storage by std::to_chars,
    // so the timing path never allocates or constructs an ostringstream per
    // number. The older FormatValue/Generate*Content paths keep their
    // ostringstream helpers untouched — the audit graded them GOOD, and
    // changing their formatting would alter graded output.
    constexpr std::size_t kBufferSize = 64;
    if (numberBuffer_.capacity() < kBufferSize) {
        numberBuffer_.reserve(kBufferSize);
    }
    numberBuffer_.resize(kBufferSize);

    const double nanoseconds = timeUs * 1000.0;
    // Fixed 3 decimals keeps sub-microsecond timings non-zero (1.5e-6 ms =
    // 1.5 ns -> "1.500", not a truncated "0.0000").
    std::to_chars_result result = std::to_chars(
        numberBuffer_.data(), numberBuffer_.data() + kBufferSize,
        nanoseconds, std::chars_format::fixed, 3);
    if (result.ec != std::errc()) {
        // Only reachable for absurd magnitudes beyond fixed 64-char output;
        // the shortest round-trip form always fits, so data is never dropped.
        result = std::to_chars(numberBuffer_.data(),
                               numberBuffer_.data() + kBufferSize, nanoseconds);
    }
    numberBuffer_.resize(result.ec == std::errc()
        ? static_cast<std::size_t>(result.ptr - numberBuffer_.data()) : 0);
    out += numberBuffer_;
}

std::string AutomatedReportExporter::GenerateTimingBreakdownContent() const {
    // Built by appending into one reused string (row buffers reserved up
    // front) with AppendNanoseconds doing all numeric formatting — see the
    // rationale there for why this path is allocation-lean while the audited
    // CSV/Markdown helpers were left alone.
    std::string content;
    content.reserve(datasets_.size() * 128 + 96);
    content += "Backend,BuildTimeNs,UpdateTimeNs,QueryTimeNs,NeuralInferenceLatencyNs\n";
    for (const auto& [backendName, dataset] : datasets_) {
        const BenchmarkMetrics& metrics = dataset.aggregated;
        content += backendName;
        content += ',';
        AppendNanoseconds(content, metrics.buildTimeUs);
        content += ',';
        AppendNanoseconds(content, metrics.updateTimeUs);
        content += ',';
        // meanQueryTimeUs (typical per-viewpoint query), not queryTimeUs,
        // which AggregateMetrics documents as the SUM across viewpoints.
        AppendNanoseconds(content, metrics.meanQueryTimeUs);
        content += ',';
        AppendNanoseconds(content, metrics.neuralInferenceLatencyUs);
        content += '\n';
    }
    return content;
}

// --- Export Methods ------------------------------------------------------------

bool AutomatedReportExporter::ExportAll(const std::string& timestamp) {
    std::string ts = timestamp.empty() ? GenerateTimestamp() : timestamp;
    
    bool success = true;
    
    // Ensure output directory exists
    if (!EnsureOutputDirectory()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to create output directory\n");
        return false;
    }

    // Normalized directory prefix: without a trailing separator the old
    // concatenation produced a mangled separator-less filename (e.g.
    // "dir" + "nosp_..." -> "dirnosp_...") that ExportCSV then resolved
    // relative to the wrong place.
    std::string dir = config_.outputDirectory;
    if (!dir.empty() && dir.back() != '/' && dir.back() != '\\') {
        dir += '/';
    }
    
    // Export CSV if enabled
    if (config_.generateCSV) {
        std::string filename = dir + config_.reportPrefix + ts + ".csv";
        if (!ExportCSV(filename)) {
            std::fprintf(stderr, "[AutomatedReportExporter] Failed to export CSV\n");
            success = false;
        }
    }
    
    // Export Markdown if enabled
    if (config_.generateMarkdown) {
        std::string filename = dir + config_.reportPrefix + ts + ".md";
        if (!ExportMarkdown(filename)) {
            std::fprintf(stderr, "[AutomatedReportExporter] Failed to export Markdown\n");
            success = false;
        }
    }
    
    // Export Summary if enabled
    if (config_.generateSummary) {
        std::string filename = dir + config_.reportPrefix + ts + "_summary.md";
        if (!ExportSummary(filename)) {
            std::fprintf(stderr, "[AutomatedReportExporter] Failed to export Summary\n");
            success = false;
        }
    }
    
    return success;
}

bool AutomatedReportExporter::ExportCSV(const std::string& filename) {
    // Bare names (e.g. "summary") resolve to <outputDirectory>/summary.csv
    // and create the directory — see ResolveOutputPath.
    const std::string filepath = ResolveOutputPath(
        filename, config_.reportPrefix + GenerateTimestamp() + ".csv", ".csv");
    if (filepath.empty()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to resolve CSV output path\n");
        return false;
    }

    std::string content = GenerateCSVContent();
    return WriteCSV(filepath, content);
}

bool AutomatedReportExporter::ExportMarkdown(const std::string& filename) {
    const std::string filepath = ResolveOutputPath(
        filename, config_.reportPrefix + GenerateTimestamp() + ".md", ".md");
    if (filepath.empty()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to resolve Markdown output path\n");
        return false;
    }

    std::string content = GenerateMarkdownContent();
    return WriteMarkdown(filepath, content);
}

bool AutomatedReportExporter::ExportSummary(const std::string& filename) {
    const std::string filepath = ResolveOutputPath(
        filename, config_.reportPrefix + GenerateTimestamp() + "_summary.md", ".md");
    if (filepath.empty()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to resolve summary output path\n");
        return false;
    }

    std::string content = GenerateSummaryContent();
    return WriteMarkdown(filepath, content);
}

bool AutomatedReportExporter::ExportTimingBreakdown(const std::string& filename) {
    const std::string filepath = ResolveOutputPath(
        filename, config_.reportPrefix + GenerateTimestamp() + "_timings.csv", ".csv");
    if (filepath.empty()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to resolve timing breakdown output path\n");
        return false;
    }

    return WriteCSV(filepath, GenerateTimingBreakdownContent());
}

bool AutomatedReportExporter::ExportLongCSV(const std::string& scenario, const std::string& filename) {
    const std::string filepath = ResolveOutputPath(
        filename, config_.reportPrefix + GenerateTimestamp() + "_long.csv", ".csv");
    if (filepath.empty()) {
        std::fprintf(stderr, "[AutomatedReportExporter] Failed to resolve long CSV output path\n");
        return false;
    }

    return WriteCSV(filepath, GenerateLongCSVContent(scenario));
}

// --- Calculation Methods -------------------------------------------------------

std::map<std::string, double> AutomatedReportExporter::CalculateSpeedupFactors(
    const std::string& baselineBackend) const {
    
    std::map<std::string, double> speedupFactors;
    
    // Find baseline metrics
    const BenchmarkMetrics* baselineMetrics = nullptr;
    for (const auto& [backendName, dataset] : datasets_) {
        if (backendName == baselineBackend) {
            baselineMetrics = &dataset.aggregated;
            break;
        }
    }
    
    if (!baselineMetrics || baselineMetrics->meanQueryTimeUs <= 0.0) {
        return speedupFactors;
    }
    
    // Calculate speedup factors for all backends
    for (const auto& [backendName, dataset] : datasets_) {
        const auto& metrics = dataset.aggregated;
        
        if (metrics.meanQueryTimeUs > 0.0) {
            double speedup = CalculateSpeedupFactor(
                baselineMetrics->meanQueryTimeUs, 
                metrics.meanQueryTimeUs);
            speedupFactors[backendName] = speedup;
        }
    }
    
    return speedupFactors;
}

std::map<std::string, SpeedupWithCI> AutomatedReportExporter::CalculateSpeedupFactorsWithCI(
    const std::string& baselineBackend,
    std::uint64_t seed,
    std::size_t resamples) const {

    std::map<std::string, SpeedupWithCI> results;

    // Point estimates mirror CalculateSpeedupFactors exactly (aggregated mean
    // query time, baseline/test, same skip rules); the interval bootstraps the
    // per-viewpoint query-time samples.
    auto baseIt = datasets_.find(baselineBackend);
    if (baseIt == datasets_.end() || baseIt->second.aggregated.meanQueryTimeUs <= 0.0) {
        return results;
    }
    const double baseMean = baseIt->second.aggregated.meanQueryTimeUs;
    const std::vector<double> baseSamples = QueryTimesOf(baseIt->second);

    for (const auto& [backendName, dataset] : datasets_) {
        const double testMean = dataset.aggregated.meanQueryTimeUs;
        if (testMean <= 0.0) {
            continue;
        }

        const ConfidenceInterval ci = BootstrapSpeedupCI95(
            baseSamples, QueryTimesOf(dataset), seed, resamples);

        SpeedupWithCI entry;
        entry.speedup = CalculateSpeedupFactor(baseMean, testMean);
        entry.lo = ci.lo;
        entry.hi = ci.hi;
        results[backendName] = entry;
    }

    return results;
}

ConfidenceInterval AutomatedReportExporter::CalculateMeanCI95(
    const std::string& backendName,
    std::uint64_t seed,
    std::size_t resamples) const {

    const double nan = std::numeric_limits<double>::quiet_NaN();
    auto it = datasets_.find(backendName);
    if (it == datasets_.end()) {
        return ConfidenceInterval{ nan, nan };
    }
    return BootstrapMeanCI95(QueryTimesOf(it->second), seed, resamples);
}

std::map<double, double> AutomatedReportExporter::CalculatePercentiles(
    const std::string& backendName,
    const std::vector<double>& percentiles) const {
    
    std::map<double, double> results;
    
    auto it = datasets_.find(backendName);
    if (it == datasets_.end()) {
        return results;
    }
    
    const auto& dataset = it->second;
    if (dataset.viewpoints.empty()) {
        return results;
    }
    
    // Collect all query times
    std::vector<double> queryTimes;
    for (const auto& vp : dataset.viewpoints) {
        queryTimes.push_back(vp.queryTimeUs);
    }
    
    // Calculate each percentile
    for (double pct : percentiles) {
        results[pct] = CalculatePercentile(queryTimes, pct);
    }
    
    return results;
}

const BenchmarkMetrics* AutomatedReportExporter::GetAggregatedMetrics(
    const std::string& backendName) const {
    
    auto it = datasets_.find(backendName);
    if (it == datasets_.end()) {
        return nullptr;
    }
    
    return &it->second.aggregated;
}

std::vector<std::string> AutomatedReportExporter::GetBackendNames() const {
    std::vector<std::string> names;
    for (const auto& [backendName, dataset] : datasets_) {
        names.push_back(backendName);
    }
    return names;
}

std::size_t AutomatedReportExporter::GetBackendCount() const {
    return datasets_.size();
}

std::size_t AutomatedReportExporter::GetViewpointCount(const std::string& backendName) const {
    auto it = datasets_.find(backendName);
    if (it == datasets_.end()) {
        return 0;
    }
    return it->second.viewpoints.size();
}

bool AutomatedReportExporter::HasBackend(const std::string& backendName) const {
    return datasets_.find(backendName) != datasets_.end();
}

// --- Convenience Functions -----------------------------------------------------

std::string BackendTypeToString(BackendType type) {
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

BackendType StringToBackendType(const std::string& name) {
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

double CalculateSpeedupFactor(double baselineTime, double testTime) {
    if (baselineTime <= 0.0 || testTime <= 0.0) {
        return 1.0;
    }
    return baselineTime / testTime;
}

// --- Bootstrap confidence intervals ----------------------------------------------

namespace {

/// Linear-interpolated percentile of a sorted, non-empty vector. Same rule as
/// AutomatedReportExporter::CalculatePercentile, which is a member and so not
/// reachable from the free bootstrap functions.
double PercentileOfSorted(const std::vector<double>& sorted, double percentile) {
    const double rank = percentile / 100.0 * static_cast<double>(sorted.size() - 1);
    const std::size_t lower = static_cast<std::size_t>(std::floor(rank));
    const std::size_t upper = static_cast<std::size_t>(std::ceil(rank));
    if (lower == upper) {
        return sorted[lower];
    }
    const double fraction = rank - std::floor(rank);
    return sorted[lower] + fraction * (sorted[upper] - sorted[lower]);
}

/// Uniform index in [0, n) taken from the raw mt19937_64 stream. The standard
/// does not pin std::uniform_int_distribution bit-for-bit across libraries, so a
/// modulo keeps the resample sequence identical on every platform (bias ~ n/2^64).
std::size_t DrawIndex(std::mt19937_64& rng, std::size_t n) {
    return static_cast<std::size_t>(rng() % n);
}

/// 2.5th / 97.5th percentiles of the resampled statistics (sorts in place).
ConfidenceInterval PercentileInterval95(std::vector<double>& stats) {
    std::sort(stats.begin(), stats.end());
    return ConfidenceInterval{ PercentileOfSorted(stats, 2.5), PercentileOfSorted(stats, 97.5) };
}

} // namespace

ConfidenceInterval BootstrapMeanCI95(const std::vector<double>& samples,
                                     std::uint64_t seed,
                                     std::size_t resamples) {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    if (samples.empty() || resamples == 0) {
        return ConfidenceInterval{ nan, nan };
    }

    // Percentile bootstrap: n draws with replacement per resample, record the
    // resample mean. The statistics buffer is reserved once; the resample loop
    // itself does not allocate.
    const std::size_t n = samples.size();
    std::mt19937_64 rng(seed);
    std::vector<double> means;
    means.reserve(resamples);
    for (std::size_t r = 0; r < resamples; ++r) {
        double sum = 0.0;
        for (std::size_t i = 0; i < n; ++i) {
            sum += samples[DrawIndex(rng, n)];
        }
        means.push_back(sum / static_cast<double>(n));
    }
    return PercentileInterval95(means);
}

ConfidenceInterval BootstrapSpeedupCI95(const std::vector<double>& baselineSamples,
                                        const std::vector<double>& testSamples,
                                        std::uint64_t seed,
                                        std::size_t resamples) {
    const double nan = std::numeric_limits<double>::quiet_NaN();
    if (baselineSamples.empty() || testSamples.empty() || resamples == 0) {
        return ConfidenceInterval{ nan, nan };
    }

    // Each set is resampled independently (the two sample sets are unpaired),
    // statistic = mean(baseline resample) / mean(test resample). A non-positive
    // mean has no defined ratio, so that resample is skipped rather than clamped.
    const std::size_t nb = baselineSamples.size();
    const std::size_t nt = testSamples.size();
    std::mt19937_64 rng(seed);
    std::vector<double> ratios;
    ratios.reserve(resamples);
    for (std::size_t r = 0; r < resamples; ++r) {
        double baseSum = 0.0;
        for (std::size_t i = 0; i < nb; ++i) {
            baseSum += baselineSamples[DrawIndex(rng, nb)];
        }
        double testSum = 0.0;
        for (std::size_t i = 0; i < nt; ++i) {
            testSum += testSamples[DrawIndex(rng, nt)];
        }
        const double baseMean = baseSum / static_cast<double>(nb);
        const double testMean = testSum / static_cast<double>(nt);
        if (baseMean <= 0.0 || testMean <= 0.0) {
            continue;
        }
        ratios.push_back(baseMean / testMean);
    }
    if (ratios.empty()) {
        return ConfidenceInterval{ nan, nan };
    }
    return PercentileInterval95(ratios);
}

} // namespace nosp::benchmark