#pragma once

namespace nosp::tools {

/// 1 = on AC power, 0 = on battery, -1 = unknown (no API or the call failed).
/// Timing tools refuse to report on battery: the laptop throttles about 3x.
[[nodiscard]] int AcLineStatus() noexcept;

} // namespace nosp::tools
