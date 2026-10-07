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

#include <array>
#include <cstddef>
#include <functional>
#include <string>
#include <string_view>

namespace nosp::render::example {

/// Outcome of one invariant check. `detail` is what the user reads when the
/// check is red: it must name the offending value, e.g.
/// "left 2,311 + right 2,657 != 4,968 triangles".
struct CheckResult {
    bool ok = false;
    std::string detail;

    [[nodiscard]] static CheckResult Pass(std::string detail = {}) {
        return CheckResult{ true, std::move(detail) };
    }
    [[nodiscard]] static CheckResult Fail(std::string detail) {
        return CheckResult{ false, std::move(detail) };
    }
};

using InvariantCheck = std::function<CheckResult()>;

/// One evaluated invariant. `name` and `detail` point into the registry's own
/// fixed storage, so the view can draw them without copying.
struct InvariantResult {
    std::string_view name{};
    std::string_view detail{};
    bool ok = false;
    std::size_t step = 0;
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
    [[nodiscard]] bool AllPass() const noexcept;
    [[nodiscard]] std::size_t FailureCount() const noexcept;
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

/// Draws every result in registration order: green when it holds, red with the
/// offending value when it does not. `failedStep` is the step the player
/// auto-paused on (`StepPlayer::kNoStep` when nothing is red) and `flash` drives
/// the attention pulse on the failing row. No-op without a window.
class InvariantPanel {
public:
    static void Draw(const InvariantRegistry& registry, Rectangle area,
                     std::size_t failedStep, bool flash);
};

} // namespace nosp::render::example
