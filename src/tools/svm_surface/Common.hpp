#pragma once

// Shared helpers for the nosp_svm_surface modes (U1-owned; other modes may use
// them read-only). Argument parsing, statistics and small JSON writing.

#include <cstdint>
#include <filesystem>
#include <map>
#include <string>
#include <vector>

namespace nosp::tools::svm_surface {

/// `--key value` and bare `--flag` arguments; argv[0] (the mode name) is skipped.
class Args {
public:
    Args(int argc, char** argv);
    [[nodiscard]] bool Has(const std::string& key) const;
    [[nodiscard]] std::string Str(const std::string& key, const std::string& def = {}) const;
    [[nodiscard]] long long Int(const std::string& key, long long def) const;
    [[nodiscard]] double Num(const std::string& key, double def) const;
    /// Keys that were given but never read (typos); empty when all were used.
    [[nodiscard]] std::vector<std::string> Unused() const;

private:
    std::map<std::string, std::string> kv_;
    mutable std::map<std::string, bool> used_;
};

/// Linear-interpolated percentile q in [0, 1] (copies and sorts). NaN when empty.
[[nodiscard]] double Percentile(std::vector<double> v, double q);
[[nodiscard]] double Median(const std::vector<double>& v);

/// Minimal ordered JSON object writer for summaries (numbers, strings, bools,
/// nested raw JSON).
class JsonObject {
public:
    JsonObject& Num(const std::string& k, double v);
    JsonObject& Int(const std::string& k, long long v);
    JsonObject& Str(const std::string& k, const std::string& v);
    JsonObject& Bool(const std::string& k, bool v);
    JsonObject& Raw(const std::string& k, const std::string& json);
    [[nodiscard]] std::string Dump(int indent = 2) const;

private:
    std::vector<std::pair<std::string, std::string>> items_;
};

[[nodiscard]] bool WriteText(const std::filesystem::path& path, const std::string& text);

/// "BatteryStatus=<n>" from Win32_Battery (2 = AC), "unknown" elsewhere.
[[nodiscard]] std::string PowerStatusLine();

} // namespace nosp::tools::svm_surface
