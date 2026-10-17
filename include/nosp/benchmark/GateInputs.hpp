#pragma once
// performance-acceptance-gate `measured-inputs` (owner decision 2026-10-16): the
// gate evaluates only metrics that were MEASURED, each traceable to a file.
//
// gate_inputs.json (written by tools/benchmark/collect_gate_inputs.py):
//   { "version": 1, "backend": "<name>",
//     "metrics": { "<metric>": { "value": <number>, "source": "<path>",
//                                "sha256": "<hex of source>", "note": "<how>" }, ... } }
//
// Required metrics (a missing one makes the gate INCOMPLETE, never a default PASS):
//   inference_latency_p99_us, composite_reduction_pct, oracle_parity_pct,
//   steady_state_allocations
// Optional (reported "not measured" when absent):
//   traversal_reduction_pct, box_tests, tri_tests
// Every source file must exist and hash to its recorded sha256.

#include "nosp/benchmark/AcceptanceGate.hpp"

#include <filesystem>
#include <string>
#include <vector>

namespace nosp::benchmark {

struct GateInputSource {
    std::string metric;
    double value = 0.0;
    std::string source;
    std::string sha256;
    std::string note;
    bool measured = false; ///< false: optional metric absent from the inputs file
};

enum class GateInputsStatus { Ok, Incomplete, BadInputs };

/// Load and verify \p path into \p out. Incomplete: a required metric is
/// missing (named in \p err). BadInputs: unreadable / malformed file, a source
/// that does not exist, or a sha256 mismatch.
[[nodiscard]] GateInputsStatus LoadGateInputs(const std::filesystem::path& path, GateInputMetrics& out,
                                              std::vector<GateInputSource>& sources, std::string& err);

/// Markdown table of the inputs and their provenance (appended to the verdict).
[[nodiscard]] std::string GateInputsMarkdown(const std::filesystem::path& inputsFile,
                                             const std::vector<GateInputSource>& sources);

} // namespace nosp::benchmark
