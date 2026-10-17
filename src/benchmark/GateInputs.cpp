#include "nosp/benchmark/GateInputs.hpp"

#include "nosp/spatial/DatasetProvenance.hpp" // ComputeFileSha256Hex

#include "nlohmann/json.hpp"

#include <cmath>
#include <fstream>
#include <sstream>

namespace nosp::benchmark {
namespace {

constexpr const char* kRequired[] = { "inference_latency_p99_us", "composite_reduction_pct", "oracle_parity_pct",
                                      "steady_state_allocations" };
constexpr const char* kOptional[] = { "traversal_reduction_pct", "box_tests", "tri_tests" };

} // namespace

GateInputsStatus LoadGateInputs(const std::filesystem::path& path, GateInputMetrics& out,
                                std::vector<GateInputSource>& sources, std::string& err) {
    sources.clear();
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        err = "cannot read " + path.string();
        return GateInputsStatus::BadInputs;
    }
    nlohmann::json j;
    try {
        in >> j;
    } catch (const std::exception& e) {
        err = path.string() + ": malformed JSON: " + e.what();
        return GateInputsStatus::BadInputs;
    }
    if (!j.is_object() || j.value("version", 0) != 1 || !j.contains("metrics") || !j["metrics"].is_object()) {
        err = path.string() + ": expected {\"version\": 1, \"metrics\": {...}}";
        return GateInputsStatus::BadInputs;
    }
    out = GateInputMetrics{};
    out.backendName = j.value("backend", std::string("(unnamed)"));
    const auto& m = j["metrics"];

    auto read = [&](const char* name, bool required) -> GateInputsStatus {
        GateInputSource s;
        s.metric = name;
        if (!m.contains(name)) {
            if (required) {
                err = "required metric '" + std::string(name) + "' is missing (gate INCOMPLETE)";
                return GateInputsStatus::Incomplete;
            }
            s.note = "not measured";
            sources.push_back(s);
            return GateInputsStatus::Ok;
        }
        const auto& e = m[name];
        if (!e.is_object() || !e.contains("value") || !e["value"].is_number() || !e.contains("source") ||
            !e.contains("sha256")) {
            err = "metric '" + std::string(name) + "' needs value (number), source and sha256";
            return GateInputsStatus::BadInputs;
        }
        s.value = e["value"].get<double>();
        s.source = e["source"].get<std::string>();
        s.sha256 = e["sha256"].get<std::string>();
        s.note = e.value("note", std::string());
        if (!std::isfinite(s.value)) {
            err = "metric '" + std::string(name) + "' is not finite";
            return GateInputsStatus::BadInputs;
        }
        std::string hex, herr;
        if (!spatial::ComputeFileSha256Hex(s.source, hex, &herr)) {
            err = "metric '" + std::string(name) + "': source " + s.source + " unreadable: " + herr;
            return GateInputsStatus::BadInputs;
        }
        if (hex != s.sha256) {
            err = "metric '" + std::string(name) + "': source " + s.source + " sha256 " + hex +
                  " != recorded " + s.sha256;
            return GateInputsStatus::BadInputs;
        }
        s.measured = true;
        sources.push_back(s);
        return GateInputsStatus::Ok;
    };
    for (const char* name : kRequired) {
        const GateInputsStatus st = read(name, true);
        if (st != GateInputsStatus::Ok) return st;
    }
    for (const char* name : kOptional) {
        const GateInputsStatus st = read(name, false);
        if (st != GateInputsStatus::Ok) return st;
    }
    for (const GateInputSource& s : sources) {
        if (!s.measured) continue;
        if (s.metric == "inference_latency_p99_us") out.inferenceLatencyP99Us = s.value;
        else if (s.metric == "composite_reduction_pct") out.compositeReductionPct = s.value;
        else if (s.metric == "oracle_parity_pct") out.oracleParityPct = s.value;
        else if (s.metric == "steady_state_allocations") out.steadyStateAllocations = static_cast<std::size_t>(s.value);
        else if (s.metric == "traversal_reduction_pct") out.traversalReductionPct = s.value;
        else if (s.metric == "box_tests") out.boxTests = static_cast<std::uint64_t>(s.value);
        else if (s.metric == "tri_tests") out.triTests = static_cast<std::uint64_t>(s.value);
    }
    return GateInputsStatus::Ok;
}

std::string GateInputsMarkdown(const std::filesystem::path& inputsFile, const std::vector<GateInputSource>& sources) {
    std::ostringstream os;
    os << "\n## Measured inputs\n\nFrom `" << inputsFile.string()
       << "`; every source was re-hashed by the gate before evaluation.\n\n"
       << "| metric | value | source | sha256 | how |\n|---|---:|---|---|---|\n";
    for (const GateInputSource& s : sources) {
        if (!s.measured) {
            os << "| " << s.metric << " | not measured | | | |\n";
            continue;
        }
        os << "| " << s.metric << " | " << s.value << " | `" << s.source << "` | `" << s.sha256.substr(0, 16)
           << "...` | " << s.note << " |\n";
    }
    return os.str();
}

} // namespace nosp::benchmark
