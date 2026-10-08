#pragma once

// InvariantPanel -- live behaviour checks, green/red with the offending value.
//
// The point of the framework is that the claim shown on screen and the claim
// checked headlessly are the SAME code path: a model registers its invariants
// once (`IStepModel::RegisterInvariants`), `StepPlayer` evaluates that registry
// after every step it applies, the panel draws the results, `--verify` prints
// them and the auto-pause triggers on the same values. A green screen and a
// green `--verify` cannot disagree (plan section 2.1).
//
// Storage is fixed for the same reason the narration is: evaluating every
// invariant after every step must not allocate once the registry has filled its
// slots.

#include "raylib.h"

#include "nosp/render/example/HudLayout.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <span>
#include <string>
#include <string_view>

namespace nosp::render::example {

/// Tri-state status of one invariant check. `Pass` means the property was
/// evaluated and holds, `Fail` means it was evaluated and does not, and
/// `NotApplicable` means the property could not be evaluated at this step/level
/// (so it must never be counted as a pass). Stored as a `std::uint8_t` so the
/// fixed `InvariantResult` storage keeps its exact size.
enum class CheckStatus : std::uint8_t { Pass, Fail, NotApplicable };

/// Outcome of one invariant check. `detail` is what the user reads when the
/// check is red: it must name the offending value, e.g.
/// "left 2,311 + right 2,657 != 4,968 triangles".
struct CheckResult {
    CheckStatus status = CheckStatus::Fail;
    std::string detail;

    /// Kept for callers that only care about the green/red split: true only for
    /// an evaluated property that holds, so a n/a check is never a pass.
    [[nodiscard]] bool ok() const noexcept { return status == CheckStatus::Pass; }

    [[nodiscard]] static CheckResult Pass(std::string detail = {}) {
        return CheckResult{ CheckStatus::Pass, std::move(detail) };
    }
    [[nodiscard]] static CheckResult Fail(std::string detail) {
        return CheckResult{ CheckStatus::Fail, std::move(detail) };
    }
    /// `reason` is required and non-empty: a caller that cannot say why a check
    /// did not apply is reporting a failure, not an n/a (plan §4 Stage 1 Item 2).
    [[nodiscard]] static CheckResult NotApplicable(std::string reason) {
        if (reason.empty()) {
            return CheckResult{ CheckStatus::Fail, std::string("n/a without a reason") };
        }
        return CheckResult{ CheckStatus::NotApplicable, std::move(reason) };
    }
};

using InvariantCheck = std::function<CheckResult()>;

/// One evaluated invariant. `name` and `detail` point into the registry's own
/// fixed storage, so the view can draw them without copying.
struct InvariantResult {
    std::string_view name{};
    std::string_view detail{};
    CheckStatus status = CheckStatus::Fail;
    std::size_t step = 0;

    /// True only for an evaluated property that holds; n/a is not a pass.
    [[nodiscard]] bool ok() const noexcept { return status == CheckStatus::Pass; }
};

/// Registration-order, fixed-capacity registry of named invariants.
///
/// `EvaluateAll` walks the checks in registration order, so the table printed by
/// `--verify` and the rows drawn by the panel are stable across runs.
class InvariantRegistry {
public:
    static constexpr std::size_t kMaxInvariants = 32;
    static constexpr std::size_t kNameCapacity = 80;
    static constexpr std::size_t kDetailCapacity = 160;

    InvariantRegistry() = default;

    /// Register one named check. The name is copied into fixed storage, so
    /// passing a temporary is safe. Registering more than `kMaxInvariants`
    /// checks is ignored (and reported by `Overflowed()`); it never reallocates.
    void Add(std::string_view name, InvariantCheck check);

    [[nodiscard]] std::size_t Count() const noexcept { return count_; }
    [[nodiscard]] std::string_view Name(std::size_t index) const noexcept;
    [[nodiscard]] bool Overflowed() const noexcept { return overflow_; }

    /// Evaluate every registered check at step `step` and store the results.
    /// A slot whose check is empty counts as a failure, never as a silent pass.
    void EvaluateAll(std::size_t step);

    [[nodiscard]] std::size_t ResultCount() const noexcept { return resultCount_; }
    [[nodiscard]] const InvariantResult& Result(std::size_t index) const noexcept;
    /// True when no result is `Fail`. A n/a result is not a failure, so a
    /// registry with only n/a results still reports AllPass (plan §4 Stage 1).
    [[nodiscard]] bool AllPass() const noexcept;
    /// Count of results that evaluated and held.
    [[nodiscard]] std::size_t PassCount() const noexcept;
    /// Count of results that evaluated and did not hold.
    [[nodiscard]] std::size_t FailureCount() const noexcept;
    /// Count of results that could not be evaluated at this step.
    [[nodiscard]] std::size_t NotApplicableCount() const noexcept;
    /// The first red result in registration order, or nullptr when all are green.
    [[nodiscard]] const InvariantResult* FirstFailure() const noexcept;
    [[nodiscard]] std::size_t EvaluatedStep() const noexcept { return evaluatedStep_; }
    /// Increments once per `EvaluateAll`; lets a caller detect a re-evaluation.
    [[nodiscard]] std::size_t EvaluationSerial() const noexcept { return serial_; }

private:
    struct Entry {
        std::array<char, kNameCapacity + 1> name{};
        std::size_t nameLength = 0;
        InvariantCheck check;
    };

    std::array<Entry, kMaxInvariants> entries_{};
    std::array<InvariantResult, kMaxInvariants> results_{};
    std::array<std::array<char, kDetailCapacity + 1>, kMaxInvariants> details_{};
    std::size_t count_ = 0;
    std::size_t resultCount_ = 0;
    std::size_t evaluatedStep_ = 0;
    std::size_t serial_ = 0;
    bool overflow_ = false;
};

/// Geometry and colours of the invariant panel. `Draw` and `LayoutInvariantRows`
/// read exactly the same fields, so the pure layout and the drawn panel cannot
/// disagree about where a row goes or how wide the name and detail columns are.
struct InvariantPanelStyle {
    int titleFontSize = 15;
    int rowFontSize = 13;
    float padding = 8.0f;       // inner padding, left and right
    float headerTop = 6.0f;     // y of the title, relative to `area.y`
    float headerGap = 26.0f;    // gap under the title: reserves the auto-pause line
    float bottomPadding = 4.0f; // left below the last row
    float tagWidth = 38.0f;     // "[RED]" column; the name starts after it
    float detailIndent = 44.0f; // the detail line is indented by this much
    float nameLineHeight = 14.0f;   // name row to its first detail line
    float detailLineHeight = 14.0f; // detail line to the next detail line
    float rowGap = 2.0f;            // between two rows
};

/// Most detail lines one invariant row may occupy. A detail that outgrows them is
/// ellipsised on the last line, so a long offending value is always visibly
/// shortened rather than clipped.
inline constexpr std::size_t kInvariantDetailMaxLines = 2;

/// One laid-out invariant row: the fitted name, the wrapped detail lines (0 to
/// `kInvariantDetailMaxLines`), the status the row is coloured by, and the row
/// rectangle. `rect.h` grows with the number of detail lines.
struct InvariantRowLayout {
    std::string_view name{};
    std::array<std::string_view, kInvariantDetailMaxLines> detail{};
    std::size_t detailLines = 0;
    CheckStatus status = CheckStatus::Fail;
    Rect rect{};
};

/// The invariant panel's pure layout: names fitted to the name column, details
/// word-wrapped to at most `kInvariantDetailMaxLines` lines, row heights growing
/// with the wrap, and rows that do not fit vertically counted into a trailing
/// `+N more` row. `out` and `scratch` are caller-owned fixed storage: no
/// allocation, no Raylib call, no window.
[[nodiscard]] PanelLayout LayoutInvariantRows(const InvariantRegistry& registry, Rect area,
                                              const InvariantPanelStyle& style,
                                              std::span<InvariantRowLayout> out,
                                              PanelScratch& scratch) noexcept;

/// Draws every result in registration order: green when it holds, red with the
/// offending value when it does not. `failedStep` is the step the player
/// auto-paused on (`StepPlayer::kNoStep` when nothing is red) and `flash` drives
/// the attention pulse on the failing row. No-op without a window. Every row it
/// draws is one `LayoutInvariantRows` produced, so no name or detail is cut
/// mid-glyph by the column edge.
class InvariantPanel {
public:
    static void Draw(const InvariantRegistry& registry, Rectangle area,
                     std::size_t failedStep, bool flash,
                     const InvariantPanelStyle& style = {});
};

} // namespace nosp::render::example
