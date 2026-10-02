#include "nosp/benchmark/ReportExporter.hpp"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <ctime>
#include <iomanip>
#include <limits>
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

ReportExporter::ReportExporter() = default;

ReportExporter::ReportExporter(const ReportConfig& config)
    : config_(config) {}

// --- Configuration ------------------------------------------------------------

void ReportExporter::SetConfig(const ReportConfig& config) {
    config_ = config;
}

const ReportConfig& ReportExporter::GetConfig() const {
    return config_;
}

// --- Data Management -----------------------------------------------------------

void ReportExporter::AddDataset(const BackendDataset& dataset) {
    datasets_[dataset.backendName] = dataset;
}

void ReportExporter::AddMetrics(const BenchmarkMetrics& metrics) {
    // Find or create the dataset for this backend
    auto& dataset = datasets_[metrics.backendName];
    dataset.backendName = metrics.backendName;
    dataset.backendType = metrics.backendType;
    
    // Add to aggregated metrics (simple accumulation for now)
    dataset.aggregated = metrics;
}

void ReportExporter::AddViewpointMetrics(
    const std::string& backendName, 
    const ViewpointMetrics& viewpointMetrics) {
    
    auto& dataset = datasets_[backendName];
    dataset.backendName = backendName;
    dataset.viewpoints.push_back(viewpointMetrics);
    
    // Re-aggregate metrics
    dataset.aggregated = AggregateMetrics(dataset.viewpoints);
}

void ReportExporter::Clear() {
    datasets_.clear();
}

void ReportExporter::ClearBackend(const std::string& backendName) {
    datasets_.erase(backendName);
}

// --- Helper Methods -----------------------------------------------------------

bool ReportExporter::EnsureOutputDirectory() const {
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
                    std::fprintf(stderr, "[ReportExporter] Failed to create directory: %s\n", dir.c_str());
                    return false;
                }
                #else
                if (mkdir(dir.c_str(), 0755) != 0) {
                    std::fprintf(stderr, "[ReportExporter] Failed to create directory: %s\n", dir.c_str());
                    return false;
                }
                #endif
            } else if (!(info.st_mode & S_IFDIR)) {
                // Path exists but is not a directory
                std::fprintf(stderr, "[ReportExporter] Path exists but is not a directory: %s\n", dir.c_str());
                return false;
            }
        }
        
        pos = nextPos;
    }
    
    return true;
}

std::string ReportExporter::ResolveOutputPath(
    const std::string& filename,
    const std::string& defaultFilename,
    const char* extension) const {

    std::string name = filename.empty() ? defaultFilename : filename;

    // Path-containing names are used verbatim
    if (name.find_first_of("/\\") != std::string::npos) {
        return name;
    }

    // Bare name: resolve to <outputDirectory>/<name> (+ extension), creating
    // the directory first.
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

std::string ReportExporter::GenerateTimestamp() const {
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

std::string ReportExporter::FormatValue(double value, int precision) const {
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

// --- Statistical Calculations --------------------------------------------------

double ReportExporter::CalculateMean(const std::vector<double>& values) const {
    if (values.empty()) return 0.0;
    
    double sum = 0.0;
    for (double v : values) {
        sum += v;
    }
    return sum / static_cast<double>(values.size());
}

double ReportExporter::CalculateMedian(std::vector<double> values) const {
    if (values.empty()) return 0.0;
    
    std::sort(values.begin(), values.end());
    
    std::size_t n = values.size();
    if (n % 2 == 0) {
        return (values[n / 2 - 1] + values[n / 2]) / 2.0;
    } else {
        return values[n / 2];
    }
}

double ReportExporter::CalculateStdDev(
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

double ReportExporter::CalculatePercentile(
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

BenchmarkMetrics ReportExporter::AggregateMetrics(
    const std::vector<ViewpointMetrics>& viewpoints) const {
    
    BenchmarkMetrics aggregated;
    aggregated.backendName = viewpoints.empty() ? "" : viewpoints.front().backendName;
    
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
    
    for (const auto& vp : viewpoints) {
        queryTimes.push_back(vp.queryTimeUs);
        visibleCounts.push_back(vp.visibleCount);
        totalCounts.push_back(vp.totalCount);
        
        totalQueryTime += vp.queryTimeUs;
        totalVisible += vp.visibleCount;
        totalObjects = vp.totalCount; // Assuming same total count for all viewpoints
    }
    
    // Calculate aggregated metrics
    double meanQueryTime = CalculateMean(queryTimes);
    aggregated.meanQueryTimeUs = meanQueryTime;
    aggregated.medianQueryTimeUs = CalculateMedian(queryTimes);
    aggregated.p95QueryTimeUs = CalculatePercentile(queryTimes, 95.0);
    aggregated.stdDevQueryTimeUs = CalculateStdDev(queryTimes, meanQueryTime);
    
    aggregated.queryTimeUs = totalQueryTime;
    aggregated.visibleCount = totalVisible / static_cast<std::uint32_t>(viewpoints.size());
    aggregated.totalCount = totalObjects;
    
    if (totalObjects > 0) {
        aggregated.cullingRatio = 1.0 - (static_cast<double>(aggregated.visibleCount) / totalObjects);
    }
    
    return aggregated;
}

// --- File Writing Helpers -------------------------------------------------------

bool ReportExporter::WriteCSV(
    const std::string& filepath, 
    const std::string& content) const {
    
    std::ofstream file(filepath);
    if (!file.is_open()) {
        std::fprintf(stderr, "[ReportExporter] Failed to open CSV file: %s\n", filepath.c_str());
        return false;
    }
    
    file << content;
    file.close();
    
    return true;
}

bool ReportExporter::WriteMarkdown(
    const std::string& filepath, 
    const std::string& content) const {
    
    std::ofstream file(filepath);
    if (!file.is_open()) {
        std::fprintf(stderr, "[ReportExporter] Failed to open Markdown file: %s\n", filepath.c_str());
        return false;
    }
    
    file << content;
    file.close();
    
    return true;
}

// --- Content Generation ---------------------------------------------------------

std::string ReportExporter::GenerateCSVContent() const {
    std::ostringstream oss;
    
    // CSV header
    oss << "Backend,Type,ViewpointID,CameraPositionX,CameraPositionY,CameraPositionZ,";
    oss << "CameraTargetX,CameraTargetY,CameraTargetZ,CameraFOV,";
    oss << "QueryTimeUs,VisibleCount,TotalCount,CullingRatio\n";
    
    // CSV data rows
    for (const auto& [backendName, dataset] : datasets_) {
        for (const auto& vp : dataset.viewpoints) {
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
                << cullingRatio << "\n";
        }
    }
    
    return oss.str();
}

std::string ReportExporter::GenerateMarkdownContent() const {
    std::ostringstream oss;
    
    // Header
    oss << "# NOSP Benchmark Report\n\n";
    oss << "**Generated:** " << GenerateTimestamp() << "\n\n";
    
    // Summary section
    oss << "## Summary\n\n";
    oss << "This report compares the performance of different spatial partitioning backends\n";
    oss << "across multiple viewpoints for the Neural Optimal Spatial Partitioning (NOSP) system.\n\n";
    
    // Backend comparison table
    oss << "## Backend Comparison\n\n";
    oss << "| Backend | Type | Mean Query Time (us) | Median Query Time (us) | P95 (us) | Std Dev (us) | Culling Ratio |\n";
    oss << "|---------|------|---------------------|----------------------|---------|----------|--------------|\n";
    
    // Find best values for highlighting
    double bestMeanTime = std::numeric_limits<double>::max();
    double bestCullingRatio = 0.0;
    
    for (const auto& [backendName, dataset] : datasets_) {
        const auto& metrics = dataset.aggregated;
        
        if (metrics.meanQueryTimeUs < bestMeanTime) {
            bestMeanTime = metrics.meanQueryTimeUs;
        }
        if (metrics.cullingRatio > bestCullingRatio) {
            bestCullingRatio = metrics.cullingRatio;
        }
    }
    
    // Write table rows
    for (const auto& [backendName, dataset] : datasets_) {
        const auto& metrics = dataset.aggregated;
        
        oss << "| " << backendName << " | "
            << BackendTypeToString(dataset.backendType) << " | ";
        
        // Highlight best mean time
        if (std::abs(metrics.meanQueryTimeUs - bestMeanTime) < 0.001) {
            oss << "**" << FormatValue(metrics.meanQueryTimeUs) << "** | ";
        } else {
            oss << FormatValue(metrics.meanQueryTimeUs) << " | ";
        }
        
        oss << FormatValue(metrics.medianQueryTimeUs) << " | "
            << FormatValue(metrics.p95QueryTimeUs) << " | "
            << FormatValue(metrics.stdDevQueryTimeUs) << " | ";
        
        // Highlight best culling ratio
        if (std::abs(metrics.cullingRatio - bestCullingRatio) < 0.001) {
            oss << "**" << FormatValue(metrics.cullingRatio * 100.0) << "%** |\n";
        } else {
            oss << FormatValue(metrics.cullingRatio * 100.0) << "% |\n";
        }
    }
    
    oss << "\n";
    
    // Speedup factors
    if (!datasets_.empty()) {
        oss << "## Speedup Factors (Relative to Brute Force)\n\n";
        oss << "| Backend | Speedup Factor |\n";
        oss << "|---------|----------------|\n";
        
        auto speedupFactors = CalculateSpeedupFactors("Brute Force");
        for (const auto& [backendName, speedup] : speedupFactors) {
            if (backendName != "Brute Force") {
                oss << "| " << backendName << " | " << FormatValue(speedup) << "x |\n";
            }
        }
        oss << "\n";
    }
    
    // Footer
    oss << "---\n\n";
    oss << "*Report generated by NOSP Report Exporter*\n";
    
    return oss.str();
}

// --- Export Methods ------------------------------------------------------------

bool ReportExporter::ExportAll(const std::string& timestamp) {
    std::string ts = timestamp.empty() ? GenerateTimestamp() : timestamp;
    
    bool success = true;
    
    // Ensure output directory exists
    if (!EnsureOutputDirectory()) {
        std::fprintf(stderr, "[ReportExporter] Failed to create output directory\n");
        return false;
    }
    
    // Normalized directory prefix
    std::string dir = config_.outputDirectory;
    if (!dir.empty() && dir.back() != '/' && dir.back() != '\\') {
        dir += '/';
    }
    
    // Export CSV if enabled
    if (config_.generateCSV) {
        std::string filename = dir + config_.reportPrefix + ts + ".csv";
        if (!ExportCSV(filename)) {
            std::fprintf(stderr, "[ReportExporter] Failed to export CSV\n");
            success = false;
        }
    }
    
    // Export Markdown if enabled
    if (config_.generateMarkdown) {
        std::string filename = dir + config_.reportPrefix + ts + ".md";
        if (!ExportMarkdown(filename)) {
            std::fprintf(stderr, "[ReportExporter] Failed to export Markdown\n");
            success = false;
        }
    }
    
    return success;
}

bool ReportExporter::ExportCSV(const std::string& filename) {
    const std::string filepath = ResolveOutputPath(
        filename, config_.reportPrefix + GenerateTimestamp() + ".csv", ".csv");
    if (filepath.empty()) {
        std::fprintf(stderr, "[ReportExporter] Failed to resolve CSV output path\n");
        return false;
    }
    
    std::string content = GenerateCSVContent();
    return WriteCSV(filepath, content);
}

bool ReportExporter::ExportMarkdown(const std::string& filename) {
    const std::string filepath = ResolveOutputPath(
        filename, config_.reportPrefix + GenerateTimestamp() + ".md", ".md");
    if (filepath.empty()) {
        std::fprintf(stderr, "[ReportExporter] Failed to resolve Markdown output path\n");
        return false;
    }
    
    std::string content = GenerateMarkdownContent();
    return WriteMarkdown(filepath, content);
}

// --- Calculation Methods -------------------------------------------------------

std::map<std::string, double> ReportExporter::CalculateSpeedupFactors(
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

std::vector<std::string> ReportExporter::GetBackendNames() const {
    std::vector<std::string> names;
    for (const auto& [backendName, dataset] : datasets_) {
        names.push_back(backendName);
    }
    return names;
}

std::size_t ReportExporter::GetBackendCount() const {
    return datasets_.size();
}

std::size_t ReportExporter::GetViewpointCount(const std::string& backendName) const {
    auto it = datasets_.find(backendName);
    if (it == datasets_.end()) {
        return 0;
    }
    return it->second.viewpoints.size();
}

bool ReportExporter::HasBackend(const std::string& backendName) const {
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

} // namespace nosp::benchmark
