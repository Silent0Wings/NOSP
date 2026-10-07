#pragma once

// IStepModel / IStepView -- the model/view split every pipeline-stage example is
// built on.
//
//   * `IStepModel` is the window-free half: the real pipeline work, exposed as a
//     sequence of discrete steps that can be applied, described, narrated,
//     checked and serialised. It never calls Raylib.
//   * `IStepView` is the thin Raylib half. It may draw, and it may own GPU
//     resources through RAII handles, but it must not compute the answer.
//
// Everything the user confirms visually is also confirmed headlessly by the same
// invariants, so the visual claim and the `--verify` claim cannot disagree
// (plan_example_step_player_framework.md section 2.1).
//
// The method set below is the FROZEN interface other examples call into. The
// additive methods at the end have defaulted implementations and only exist so a
// model can opt into replay checkpoints and exact level mapping.

#include "nosp/render/example/HudLayout.hpp"
#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/NarrationPanel.hpp"
#include "nosp/render/example/StepInfo.hpp"

#include <cstddef>
#include <cstdint>
#include <iosfwd>
#include <span>
#include <string_view>

namespace nosp::render::example {

class StepPlayer;

class IStepModel {
public:
    virtual ~IStepModel() = default;

    /// Number of discrete steps at `level`.
    [[nodiscard]] virtual std::size_t StepCount(std::uint32_t level) const = 0;

    /// Number of step-granularity levels (>= 1). Level 0 is the finest, and is
    /// the level `--verify` walks.
    [[nodiscard]] virtual std::uint32_t LevelCount() const = 0;

    /// Human-readable name of `level`, e.g. "per-candidate".
    [[nodiscard]] virtual std::string_view LevelName(std::uint32_t level) const = 0;

    /// Return to the state before step 0. Must also drop any accumulated state,
    /// so a replay from here is deterministic.
    virtual void Reset() = 0;

    /// Advance to the state reached by applying steps 0..k of `level`. May
    /// assume step k is applied exactly once after 0..k-1 (the player replays
    /// from a checkpoint otherwise).
    virtual void Apply(std::uint32_t level, std::size_t k) = 0;

    /// True when `Apply(level, k)` fully determines the state from k alone, so
    /// the player can seek directly instead of replaying. False when the model
    /// accumulates state and must be driven through 0..k.
    [[nodiscard]] virtual bool Rewindable() const noexcept = 0;

    /// Write the LIVE values of the current step into `out`, generated from model
    /// state -- never hand-written prose. `StepPlayer::Narrate` clears the sink
    /// first, so a model only appends. Use `FieldF` so this stays
    /// allocation-free.
    virtual void Narrate(NarrationSink& out) const = 0;

    /// Register this model's behaviour checks. Called once, before the first
    /// step, and the registry is then evaluated after every applied step by the
    /// player and drawn by the panel.
    virtual void RegisterInvariants(InvariantRegistry& reg) = 0;

    /// Write the current state as a JSON OBJECT (the shell wraps it in the
    /// snapshot envelope). Must be deterministic: no timestamp, no pointer, no
    /// unordered iteration, fixed key order, fixed float formatting, so the same
    /// step serialises byte-identically across runs.
    virtual void WriteSnapshotJson(std::ostream& os) const = 0;

    /// Name the pipeline stage and the real function exercised by step k.
    /// The returned `string_view`s must point at model-owned or static storage.
    [[nodiscard]] virtual StepInfo Describe(std::uint32_t level, std::size_t k) const = 0;

    // -----------------------------------------------------------------------
    // Additive extensions (defaulted; the contract above is frozen)
    // -----------------------------------------------------------------------

    /// The level-independent position of step `k` at `level` -- for example the
    /// pose a per-candidate step belongs to -- or -1 when the model has no such
    /// concept. Must be a pure function of (level, k), answerable at any time.
    /// `StepPlayer::SetLevel` uses it to land on the step that shows the same
    /// underlying object; without it the normalised progress is preserved.
    [[nodiscard]] virtual std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                        std::size_t k) const noexcept {
        (void)level;
        (void)k;
        return -1;
    }

    /// True when `SaveState` / `LoadState` round-trip the full model state.
    /// StepPlayer then checkpoints every `kCheckpointInterval` steps, so a
    /// back-step on an accumulating model replays from the nearest checkpoint
    /// instead of from step 0.
    [[nodiscard]] virtual bool SupportsStateCheckpoints() const noexcept { return false; }

    /// Serialise the complete model state. Only called when the model reports
    /// `SupportsStateCheckpoints()`. May allocate: it runs on a back-step, never
    /// in the per-frame path.
    virtual void SaveState(std::ostream& os) const { (void)os; }

    /// Inverse of `SaveState`. Must restore a state that `SaveState` wrote, so
    /// that replaying from it reaches the identical state.
    virtual void LoadState(std::istream& is) { (void)is; }
};

class IStepView {
public:
    virtual ~IStepView() = default;

    /// Draw one frame. `model`, `player`, `narration` and `invariants` are owned
    /// by `ExampleShell` and are valid for the duration of the call.
    virtual void Draw(const IStepModel& model, const StepPlayer& player,
                      const NarrationSink& narration,
                      const InvariantRegistry& invariants) = 0;

    /// The window was created or resized to `width` x `height`.
    virtual void OnResize(int width, int height) {
        (void)width;
        (void)height;
    }

    /// The shell recomputed the HUD layout (on resize or on the TAB panels
    /// toggle) and delivers it here. A view stores the layout and places every
    /// HUD overlay inside one of its named free slots, never at a literal
    /// screen coordinate. The default ignores it (a view that draws no HUD text
    /// does not need the layout).
    virtual void OnLayout(const HudLayout& layout) { (void)layout; }

    /// The user asked for a snapshot (`S`). The shell writes the JSON and the
    /// PNG itself; this hook is for view-specific extras (camera state).
    virtual void OnSnapshot(const IStepModel& model, const StepPlayer& player) {
        (void)model;
        (void)player;
    }

    /// Called by `ExampleShell` after the frame loop and BEFORE `CloseWindow`,
    /// while the GL context still exists. Release every GPU resource here (a
    /// `ModelHandle` reset is enough). RAII destructors remain the backstop; a
    /// view that owns no GPU resource may ignore this.
    virtual void OnShutdown() {}

    /// Every HUD overlay this view would draw for the current model state, in
    /// screen pixels, placed inside the shell's free slots. Pure: no Raylib
    /// call, no window, no allocation. `out[0..capacity)` is a caller-owned
    /// buffer; the return value is the number of rects written (it never writes
    /// past `out.size()`). The default (0) is valid only for views that draw no
    /// HUD text.
    ///
    /// The collision test (`tests/render/examples/test_example_overlay_layout.cpp`)
    /// checks, over a resolution x visibility grid, that every declared rect lies
    /// inside the screen and intersects no reserved shell region and no other
    /// declared rect, so the on-screen layout and the headless claim cannot
    /// disagree.
    virtual std::size_t OverlayRects(const IStepModel& model, const HudLayout& layout,
                                     std::span<NamedRect> out) const {
        (void)model;
        (void)layout;
        (void)out;
        return 0;
    }
};

} // namespace nosp::render::example
