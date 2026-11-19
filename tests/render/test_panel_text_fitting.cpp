// test_panel_text_fitting.cpp -- headless proof that the narration and invariant
// panels never cut text mid-glyph.
//
// Backlog item `example-panel-text-fitting`; plan_example_panel_text_fitting.md,
// section 5 (HTP matrix) rows U (fitting grid, wrap), G (overflow, the seeded
// regression) and N (determinism). Architectural reference: the audit of
// 2026-10-07 (W2) and plan_example_hud_overlay_layout.md Golden Rule 3 ("no text
// is cut mid-glyph"), which this file turns into an executable claim.
//
// Headless: no window, no GPU, no Raylib call, no file I/O. Every assertion runs
// against the pure layout half of the two panels -- FitNarrationLine,
// LayoutNarrationLines, WrapText, LayoutInvariantRows -- so "no glyph is ever cut
// by the column edge" is checked without drawing a frame. The layout path itself
// allocates nothing: the strings live in a fixed PanelScratch arena and in fixed
// arrays. (The one place a std::string exists is the InvariantRegistry's own API:
// CheckResult owns its detail text, so registering the fixture rows goes through
// it. That is the frozen registry interface, not the layout path.)
//
// Cases, one function each, called from main:
//   * TestColumnWidthGeometry    the three tested screen widths really are the
//                                three tested text-column widths.
//   * TestFixtureShape           the table really is 12 examples x 3 steps x 3
//                                invariant rows, every string fits the sink and
//                                registry capacities, and the grid covers both a
//                                fitting and an overflowing line.
//   * TestNarrationFittingGrid   U: 12 model x 3 steps x {260, 332.8, 440} px x
//                                {12, 13, 14}: width bound, ellipsis iff
//                                shortened, the key is kept, nothing garbled.
//   * TestNarrationPanelFitting  U: the same claim through LayoutNarrationLines,
//                                i.e. the path the panel actually draws from.
//   * TestInvariantFittingGrid   U: names fitted and details wrapped inside the
//                                real invariant column at 1000/1280/1692 px.
//   * TestWrapText               U: word boundaries, a single word split at a
//                                character boundary, empty text.
//   * TestOverflowReporting      G: descending panel heights, Shown()+hidden ==
//                                total, the "+N more" row and its count, row
//                                geometry inside the panel.
//   * TestSeededAuditRegressions G: the exact strings the audit saw cut mid-glyph.
//   * TestDeterminism            N: two calls with fresh scratch agree byte for
//                                byte.
//
// ---------------------------------------------------------------------------
// FIXTURE PROVENANCE -- read this before touching a string in the table below
// ---------------------------------------------------------------------------
// The 12 entries E01..E12 mirror the REAL narration and the REAL invariants of
// the 12 example models, one entry per model, each naming its source file:
//
//   E01 MeshAssetModel            src/render/example/models/MeshAssetModel.cpp
//   E02 FibonacciOrbitModel       src/render/example/models/FibonacciOrbitModel.cpp
//   E03 CameraRaysModel           src/render/example/models/CameraRaysModel.cpp
//   E04 CandidateSweepModel       src/render/example/models/CandidateSweepModel.cpp
//   E05 ForcedBuildTraverseModel  src/render/example/models/ForcedBuildTraverseModel.cpp
//   E06 CollectionLoopModel       src/render/example/models/CollectionLoopModel.cpp
//   E07 SplitGalleryModel         src/render/example/models/SplitGalleryModel.cpp
//   E08 HeadroomAuditModel        src/render/example/models/HeadroomAuditModel.cpp
//   E09 TrainingReplayModel       src/render/example/models/TrainingReplayModel.cpp
//   E10 InferenceRebuildModel     src/render/example/models/InferenceRebuildModel.cpp
//   E11 InstanceCullingModel      src/render/example/models/InstanceCullingModel.cpp
//   E12 CompareBackendsModel      src/render/example/models/CompareBackendsModel.cpp
//
// Every narration key, invariant name and detail wording is taken from the named
// model source, and `line` is its 1-based location there: the Field/FieldF call for
// a narration line, the reg.Add call for an invariant (its detail is formatted a
// few lines below). The values are printed with exactly the model's
// own format string and precision: where the value is a repository constant the
// real constant is used -- E01 carries the genuine bunny digest, its 2503/4968
// vertex/triangle pin and its 0.1247 bounding radius, E02 carries the literal
// "(same seed -> bit-identical)" and "multi-distance-orbit-sampling" tails --
// and where the model derives a value at run time the fixture carries a
// representative magnitude of the kind the model reports, consistent with the
// model's own parameters (E04's 153 axis + 19 view-depth candidates sum to the
// 172 candidates E07 also names; E10's cost equals Ct*20480 + 1.2*4096).
//
// The models themselves are deliberately NOT linked. Linking them would drag in
// Raylib, the OBJ loader, the neural controller and their data files, and this
// test needs strings shaped like the real ones, not the simulations behind them.
// Staying dependency-free is exactly what makes this a fast unit test of the
// FITTING code, which is the code the audit found wanting.
//
// The strings the 2026-10-07 audit saw on screen actually cut (E02's tails, the
// E04 name "guard rejec", and E10's cost value) are in the table verbatim, and
// TestSeededAuditRegressions() pins them by name together with the audit's own
// fragments. The audit's E04 "only the 15" detail is no longer in the table: that
// row was replaced by the registry-planes check.

#include "nosp/render/example/HudLayout.hpp"
#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/NarrationPanel.hpp"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <span>
#include <string_view>

using nosp::render::example::CheckResult;
using nosp::render::example::CheckStatus;
using nosp::render::example::ComputeHudLayout;
using nosp::render::example::Contains;
using nosp::render::example::FitNarrationLine;
using nosp::render::example::FitText;
using nosp::render::example::FontAdvanceUpperBound;
using nosp::render::example::HudLayout;
using nosp::render::example::Intersects;
using nosp::render::example::InvariantPanelStyle;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::InvariantRowLayout;
using nosp::render::example::kInvariantDetailMaxLines;
using nosp::render::example::LayoutInvariantRows;
using nosp::render::example::LayoutNarrationLines;
using nosp::render::example::NarrationPanelStyle;
using nosp::render::example::NarrationSink;
using nosp::render::example::PanelLayout;
using nosp::render::example::PanelLine;
using nosp::render::example::PanelScratch;
using nosp::render::example::Rect;
using nosp::render::example::TextWidthUpperBound;
using nosp::render::example::WrapText;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

#define CHECK_NEAR(actual, expected, tolerance)                                         \
    do {                                                                                \
        ++g_checks;                                                                     \
        const double a_ = (actual);                                                     \
        const double e_ = (expected);                                                   \
        const double t_ = (tolerance);                                                  \
        if (!(std::abs(a_ - e_) <= t_)) {                                               \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n", __FILE__, __LINE__, a_, \
                         e_, t_);                                                       \
        }                                                                               \
    } while (0)

// ---------------------------------------------------------------------------
// Small text helpers. Fixed buffers only: nothing here allocates.
// ---------------------------------------------------------------------------

/// The separator `NarrationSink::Field` inserts between key and value.
constexpr std::string_view kNarrationSeparator = " = ";

bool ContainsEllipsis(std::string_view text) {
    return text.find("...") != std::string_view::npos;
}

bool StartsWith(std::string_view text, std::string_view prefix) {
    return text.size() >= prefix.size() && text.substr(0, prefix.size()) == prefix;
}

bool EndsWith(std::string_view text, std::string_view suffix) {
    return text.size() >= suffix.size() && text.substr(text.size() - suffix.size()) == suffix;
}

/// True when `fitted` is the source text with an optional visible "..." cut:
/// dropping a trailing ellipsis must leave a prefix of the source. A fitted
/// string that is not such a prefix means the layout garbled the text -- added,
/// dropped or reordered characters in the middle -- which no ellipsis excuses.
bool IsVisibleCutOf(std::string_view fitted, std::string_view source) {
    std::string_view body = fitted;
    if (EndsWith(body, "...")) body.remove_suffix(3);
    return StartsWith(source, body);
}

/// True when the text was cut inside a word with nothing on screen to say so --
/// literally the audit's defect ("bit-identica", "guard rejec"). A fitted string
/// is allowed to be short only if it is the untouched source or ends in "...".
bool EndsMidWordWithoutEllipsis(std::string_view fitted, std::string_view source) {
    if (fitted == source) return false;       // nothing was cut
    if (EndsWith(fitted, "...")) return false; // the cut is visible
    return true;                               // silently cut
}

/// Build `key` + " = " + `value` into a caller-owned buffer, the same text
/// `NarrationSink::Field` stores. Returns an empty view when `out` is unusable.
std::string_view MakeNarrationLine(std::string_view key, std::string_view value,
                                   std::span<char> out) {
    if (out.empty()) return {};
    std::size_t n = 0;
    const auto append = [&out, &n](std::string_view part) {
        for (const char c : part) {
            if (n + 1 >= out.size()) break;
            out[n++] = c;
        }
    };
    append(key);
    append(kNarrationSeparator);
    append(value);
    out[n] = '\0';
    return std::string_view(out.data(), n);
}

/// Everything up to and including the first " = ", i.e. the key plus its
/// separator; empty when the line has no separator.
std::string_view KeyPrefix(std::string_view line) {
    const std::size_t separator = line.find(kNarrationSeparator);
    if (separator == std::string_view::npos) return {};
    return line.substr(0, separator + kNarrationSeparator.size());
}

/// Join `lines` with single spaces. Word wrapping drops the space it broke on, so
/// this is how a wrapped detail is compared with its source text.
std::string_view JoinLines(std::span<const std::string_view> lines, std::span<char> out) {
    if (out.empty()) return {};
    std::size_t n = 0;
    for (std::size_t i = 0; i < lines.size(); ++i) {
        if (i != 0 && n + 1 < out.size()) out[n++] = ' ';
        for (const char c : lines[i]) {
            if (n + 1 >= out.size()) break;
            out[n++] = c;
        }
    }
    out[n] = '\0';
    return std::string_view(out.data(), n);
}

/// Collapse runs of blanks and trim both ends, so a wrapped-and-rejoined detail
/// can be compared with its source without depending on incidental spacing.
std::string_view NormalizeSpaces(std::string_view text, std::span<char> out) {
    if (out.empty()) return {};
    std::size_t n = 0;
    bool pendingSpace = false;
    for (const char c : text) {
        if (c == ' ' || c == '\t' || c == '\n') {
            pendingSpace = (n > 0);
            continue;
        }
        if (n + 1 >= out.size()) break;
        if (pendingSpace) out[n++] = ' ';
        pendingSpace = false;
        if (n + 1 >= out.size()) break;
        out[n++] = c;
    }
    out[n] = '\0';
    return std::string_view(out.data(), n);
}

/// Drop every blank from `text`, so a wrapped detail can be compared with its
/// source when the wrap legitimately broke inside a word (a single word wider
/// than the column is hard-split at a character boundary).
std::string_view StripSpaces(std::string_view text, std::span<char> out) {
    if (out.empty()) return {};
    std::size_t n = 0;
    for (const char c : text) {
        if (c == ' ' || c == '\t' || c == '\n' || c == '\r') continue;
        if (n + 1 >= out.size()) break;
        out[n++] = c;
    }
    out[n] = '\0';
    return std::string_view(out.data(), n);
}

/// Parse the "+N more" row: a plus sign, the hidden count, then the word "more".
/// Returns false when the text is not of that shape.
bool ParseMoreRow(std::string_view text, std::size_t& hiddenOut) {
    if (text.size() < 3 || text[0] != '+') return false;
    std::size_t i = 1;
    std::size_t value = 0;
    std::size_t digits = 0;
    while (i < text.size() && text[i] >= '0' && text[i] <= '9') {
        value = value * 10u + static_cast<std::size_t>(text[i] - '0');
        ++i;
        ++digits;
    }
    if (digits == 0) return false;
    while (i < text.size() && text[i] == ' ') ++i;
    if (text.substr(i) != "more") return false;
    hiddenOut = value;
    return true;
}

/// A row rect that the layout actually placed (a degenerate rect carries no
/// geometry, so the geometry assertions skip it rather than blaming it).
bool IsPlaced(const Rect& r) {
    return r.w > 0.0f && r.h > 0.0f;
}

// ---------------------------------------------------------------------------
// The fixture table: 12 example models x 3 narration steps x 3 invariant rows.
// See FIXTURE PROVENANCE in the file header. Every array element is spelled out,
// so a missing string is a compile error (-Wmissing-field-initializers), which is
// how "every example has three steps and three rows" stays true.
// ---------------------------------------------------------------------------

constexpr std::size_t kStepsPerExample = 3;
constexpr std::size_t kInvariantRowsPerExample = 3;

struct InvariantFixture {
    const char* name;   ///< verbatim `reg.Add(...)` name
    const char* detail; ///< verbatim detail text, values filled in
    unsigned line;      ///< 1-based source line
};

struct ExampleFixture {
    const char* id;     ///< E01..E12
    const char* model;  ///< the model class
    const char* source; ///< the model's source file
    const char* narrationKey[kStepsPerExample];
    const char* narrationValue[kStepsPerExample];
    unsigned narrationLine[kStepsPerExample];
    InvariantFixture invariants[kInvariantRowsPerExample];
};

constexpr ExampleFixture kExamples[] = {
    // E01 -------------------------------------------------------------------
    { "E01", "MeshAssetModel", "src/render/example/models/MeshAssetModel.cpp",
      { "sha256 expected", "aabb min", "sphere radius" },
      { "e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c",
        "-0.094242 -0.061874 -0.062124", "0.124700" },
      { 239u, 258u, 266u },
      { { "sha256 == kBunnyAssetSha256",
          "e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c == pinned digest",
          312u },
        { "counts == the loader's bunny pin",
          "2503 vertices / 4968 triangles == the loader pin", 339u },
        { "aabb == recomputed from triangles",
          "[-0.094242 -0.061874 -0.062124]-[0.060806 0.056906 0.044706]", 367u } } },

    // E02 -- both audit-seeded narration tails live here.
    { "E02", "FibonacciOrbitModel",
      "src/render/example/models/FibonacciOrbitModel.cpp",
      { "deterministic replay", "multi-distance shells", "pose position" },
      { "yes (same seed -> bit-identical)",
        "not built yet: one sphere only (task multi-distance-orbit-sampling)",
        "-0.646627 -0.410424 -0.923441" },
      { 365u, 367u, 330u },
      { { "every relaxed pose lies on the sphere",
          "worst |dist - R| = 2.734e-07 < 1.200e-05 (R = 1.200000)", 418u },
        { "same seed reproduces the same poses",
          "re-Generate with relaxSeed 424242 is bit-identical", 527u },
        { "tour visits the final poses in order",
          "step 21 -> final pose 21 (-0.647, -0.410, -0.923)", 547u } } },

    // E03 -------------------------------------------------------------------
    { "E03", "CameraRaysModel", "src/render/example/models/CameraRaysModel.cpp",
      { "camera position", "grid", "box / tri tests" },
      { "-0.912345 -0.623456 1.234567",
        "16 x 16 (ViewpointMetricProfiler::GenerateRayGrid)", "148736 / 297984" },
      { 382u, 380u, 406u },
      { { "every generated origin is on the near plane",
          "origin axial 0.010000 (error 2.4e-07), in-plane 0.00731/0.00412 within "
          "0.00737/0.00414",
          506u },
        { "every ray direction lies inside the frustum",
          "256 rays: worst |x|/z 0.7373 <= 0.7380, |y|/z 0.4142 <= 0.4148, unit to 2.4e-07",
          544u },
        { "every hit triangle is frustum-visible",
          "137 revealed hits all inside the frustum (41234 visible triangles)", 660u } } },

    // E04 -- "guard rejec" (the clipped name) is audit-seeded here. The audit's
    // "only the 15" detail was the removed split-family row; its replacement, the
    // registry-planes check, is long enough to be ellipsised too.
    { "E04", "CandidateSweepModel",
      "src/render/example/models/CandidateSweepModel.cpp",
      { "function", "guard rejected", "dataset cost poses" },
      { "EvaluateViewpointWithCachedRays (all candidates)", "yes (+inf)",
        "5000 / 5000 fully bit-equal" },
      { 526u, 532u, 553u },
      { { "recomputed cost == dataset costVector[k]",
          "pose 4999: 153 axis costs bit-equal (5000 poses, 765000 costs total, 0 mismatches)",
          654u },
        { "candidates == split-family registry planes",
          "5000 pose(s) x 172 planes bit-identical (axis 153 + view_depth 19)",
          694u },
        { "infinity exactly when the guard rejects",
          "all 172 applied candidates: +inf <=> guard rejects", 598u } } },

    // E05 -------------------------------------------------------------------
    { "E05", "ForcedBuildTraverseModel",
      "src/render/example/models/ForcedBuildTraverseModel.cpp",
      { "function", "parity (rays)", "current node" },
      { "SplitConstrainedBuilder::BuildWithSplit (one tree level)",
        "1024 / 1024 identical counters", "#510 depth 8 internal" },
      { 676u, 717u, 740u },
      { { "forced SAH-root reproduces SAH cost",
          "1024/1024 rays identical counters, 1023/1023 nodes", 756u },
        { "closest hit equals brute force",
          "walk and brute force agree (prim 1023, t=3.418457)", 789u },
        { "counters match the production kernel",
          "147 visits, 147 box + 296 tri tests match kernel", 814u } } },

    // E06 -------------------------------------------------------------------
    { "E06", "CollectionLoopModel",
      "src/render/example/models/CollectionLoopModel.cpp",
      { "function", "record best axis / t", "replay source" },
      { "BatchDataCollector::Collect <-> EvaluateViewpointWithCachedRays", "2 / 0.4371",
        "replay: 5000 records, CRC 0x9C3F1A27 ok" },
      { 466u, 481u, 500u },
      { { "collector produced the records",
          "5000 records, payload CRC 0x9C3F1A27", 508u },
        { "running CRC equals the file CRC",
          "137/5000 records chained, running CRC 0x4D2A91BC (file 0x9C3F1A27)", 555u },
        { "pose reconstruction round-trips within 1e-6",
          "max error 3.81e-08 over 5000 poses <= 1e-6", 535u } } },

    // E07 -------------------------------------------------------------------
    { "E07", "SplitGalleryModel", "src/render/example/models/SplitGalleryModel.cpp",
      { "function", "best candidate", "scrubber plane" },
      { "OptimalSliceEvaluator::EvaluateViewpointWithCachedRays (one pose)",
        "#160 view-depth t=0.5000 cost 41.3628", "view-depth t=0.2000 cost 18.7426" },
      { 541u, 575u, 584u },
      { { "candidate ranking is sorted ascending",
          "172 candidates sorted, best #160 cost 41.3628", 693u },
        { "best candidate is the argmin",
          "#160 view-depth t=0.5000 cost 41.3628", 731u },
        { "candidate quad vertices lie on the plane",
          "best #160 -> 4 vertices on the plane and inside the box", 757u } } },

    // E08 -------------------------------------------------------------------
    { "E08", "HeadroomAuditModel",
      "src/render/example/models/HeadroomAuditModel.cpp",
      { "verdict", "csv exact at printed precision", "shell csv exact at printed precision" },
      { "provisional NOTHING TO LEARN (accumulating)", "yes (0.000001 precision)", "yes" },
      { 690u, 699u, 718u },
      { { "e08_shell_rows_match_reference_csv",
          "6 shells are byte-identical to their nosp_headroom_audit CSVs; worst raw |diff| "
          "5.000e-07",
          789u },
        { "e08_running_means_match_prefix_audit",
          "prefix 4000 views: accumulated oracle and spatial median equal a real "
          "AuditHeadroom exactly",
          829u },
        { "e08_running_means_reach_full_audit",
          "all 5000 views accumulated; oracle, best constant and spatial median means are "
          "bit-equal to AuditHeadroom",
          878u } } },

    // E09 -------------------------------------------------------------------
    { "E09", "TrainingReplayModel",
      "src/render/example/models/TrainingReplayModel.cpp",
      { "train / val loss", "chain run echo sha", "last held-out view" },
      { "0.041287314 / 0.052931120",
        "9f2c4b7e1a8d3605c7b1e49f0a3d8251e6c4b9a70d2f8e1357ac6b4d90e2f18a",
        "view 18422  pred label=1 t=0.3125  dataset label=1 t=0.4688" },
      { 965u, 977u, 1002u },
      { { "e09_held_out_state_is_honest",
          "2160 held-out views from m2_predictions_20261006-182259.csv, 2087 axis matches",
          1098u },
        { "e09_fingerprint_chain",
          "MATCH_RECORDED: manifest.json records the dataset hash and it equals the live one",
          1168u },
        { "e09_replay_reaches_last_epoch",
          "all 40 epochs revealed; final val_loss = 0.052931120", 1213u } } },

    // E10 -- the audit's cut narration value lives on the cost line.
    { "E10", "InferenceRebuildModel",
      "src/render/example/models/InferenceRebuildModel.cpp",
      { "refit gate", "cache lookup", "cost (Ct*box + Ci*tri)" },
      { "REFIT (posDelta 1.086821, dirAngle 45.0000 deg)",
        "miss (key 9f2c4a71b3e0d85c, dirty yes)",
        "25395.200  [box 20480, tri 4096, 1024 rays, 512 hits]" },
      { 617u, 625u, 649u },
      { { "gate order is fixed (live probe)",
          "order holds: never-built -> position -> direction -> unchanged; degenerate "
          "direction refits",
          784u },
        { "static path gates exactly once",
          "6 identical frames: 1 gate, 1 inference, 1 rebuild", 733u },
        { "every gated frame is decided once",
          "36 frames: 14 gated, 14 rebuilt, 36 lookups", 789u } } },

    // E11 -------------------------------------------------------------------
    { "E11", "InstanceCullingModel",
      "src/render/example/models/InstanceCullingModel.cpp",
      { "sub-volume box", "view-depth members", "oracle parity (cumulative)" },
      { "min -0.09453 -0.06145 0.01120  max 0.09453 0.15234 0.07001",
        "near 35118, far 34333, sum 69451 of 69451",
        "views 0..11: axis 0, view-depth 0 mismatches" },
      { 349u, 356u, 371u },
      { { "placed instances reported unavailable",
          "0 placed instances; culling runs on a per-triangle AABB stand-in, labelled "
          "'unavailable: test-scene-generator'",
          392u },
        { "the axis partition covers every instance",
          "left 42318 + right 27556 = 69451 + 423 straddling", 472u },
        { "the frustum culls a proper non-empty subset",
          "view 11: 17063 visible of 69451 (52388 culled)", 555u } } },

    // E12 -------------------------------------------------------------------
    { "E12", "CompareBackendsModel",
      "src/render/example/models/CompareBackendsModel.cpp",
      { "shared frustum use", "UniformGrid", "oracle parity" },
      { "view 3 fed 5 times (one per backend)",
        "visible 512, this view 0 mismatches, cumulative 0, mem 65536 B",
        "view EXACT, cumulative EXACT" },
      { 346u, 350u, 361u },
      { { "every backend returns the oracle's set",
          "view 3: all 4 backends set-equal to BruteForce", 377u },
        { "every backend sees the identical object set",
          "1200 boxes, hash a3f19c2d5e6b7081, all 5 backends sized", 428u },
        { "the view set culls a proper non-empty subset",
          "view 3: 512 visible of 1200 (688 culled)", 526u } } },
};

constexpr std::size_t kExampleCount = sizeof(kExamples) / sizeof(kExamples[0]);

/// The three text-column widths the shell can produce: clamp(0.26*W, 260, 440)
/// is 260 at 1000 px, 332.8 at the pinned 1280 px shell and 440 from 1692 px up.
constexpr float kColumnWidths[] = { 260.0f, 332.8f, 440.0f };

/// The narration panel's own font size and its two neighbours.
constexpr int kNarrationFontSizes[] = { 12, 13, 14 };

/// The three screen widths the invariant column is checked at (260 / 332.8 / 440).
constexpr float kScreenWidths[] = { 1000.0f, 1280.0f, 1692.0f };

constexpr std::size_t kHeightSteps = 12;

/// Build the sink a model's narration produces: one line per step, exactly the
/// text `Field(key, value)` stores.
void BuildSink(const ExampleFixture& fx, NarrationSink& sink) {
    sink.Clear();
    char line[256];
    for (std::size_t step = 0; step < kStepsPerExample; ++step) {
        // The real path: the model narrates a key and a value. The sink stores
        // exactly the `key = value` text the fixture table describes.
        sink.Field(fx.narrationKey[step], fx.narrationValue[step]);
        const std::string_view expected =
            MakeNarrationLine(fx.narrationKey[step], fx.narrationValue[step], line);
        CHECK(sink.Line(step) == expected);
    }
}

/// Build a registry whose three results mirror the fixture's three invariant
/// rows. The status only drives the row's colour -- the panel lays out the detail
/// of every row -- so the fixture mixes Pass and Fail and the grid below therefore
/// proves the fitting is status-independent.
void BuildRegistry(const ExampleFixture& fx, InvariantRegistry& registry) {
    for (std::size_t row = 0; row < kInvariantRowsPerExample; ++row) {
        const char* const detail = fx.invariants[row].detail;
        const bool passes = (row % 2u) == 1u;
        registry.Add(fx.invariants[row].name, [detail, passes]() -> CheckResult {
            return passes ? CheckResult::Pass(detail) : CheckResult::Fail(detail);
        });
    }
}

const ExampleFixture* FindExample(std::string_view id) {
    for (const ExampleFixture& fx : kExamples) {
        if (std::string_view(fx.id) == id) return &fx;
    }
    return nullptr;
}

// ---------------------------------------------------------------------------
// U -- the fixture is the shape the grid claims, and it covers both branches.
// ---------------------------------------------------------------------------

void TestFixtureShape() {
    CHECK(kExampleCount == 12u);
    CHECK(kStepsPerExample == 3u);
    CHECK(kInvariantRowsPerExample == 3u);

    char line[256];
    for (const ExampleFixture& fx : kExamples) {
        CHECK(fx.id != nullptr);
        CHECK(fx.model != nullptr);
        CHECK(fx.source != nullptr);

        std::size_t overflowing = 0;
        for (std::size_t step = 0; step < kStepsPerExample; ++step) {
            CHECK(fx.narrationKey[step] != nullptr);
            CHECK(fx.narrationValue[step] != nullptr);
            CHECK(fx.narrationKey[step][0] != '\0');
            CHECK(fx.narrationValue[step][0] != '\0');

            const std::string_view text =
                MakeNarrationLine(fx.narrationKey[step], fx.narrationValue[step], line);
            // The sink must be able to hold what the model narrates, otherwise the
            // fixture would be testing text the panel can never see.
            CHECK(!text.empty());
            CHECK(text.size() < NarrationSink::kLineCapacity);
            // It is a `key = value` line, so the key-kept rule below has a key.
            CHECK(text.find(kNarrationSeparator) != std::string_view::npos);
            CHECK(!KeyPrefix(text).empty());
            // The step really overflows the narrowest column at the panel's size.
            if (TextWidthUpperBound(text, 13) > kColumnWidths[0]) ++overflowing;
        }
        // Every example must contribute at least one line that has to be fitted:
        // a fixture of short strings would make this whole file vacuous.
        CHECK(overflowing > 0u);

        for (std::size_t row = 0; row < kInvariantRowsPerExample; ++row) {
            CHECK(fx.invariants[row].name != nullptr);
            CHECK(fx.invariants[row].detail != nullptr);
            CHECK(fx.invariants[row].name[0] != '\0');
            CHECK(fx.invariants[row].detail[0] != '\0');
            // The registry stores a bounded detail; a longer fixture string would
            // be silently clipped before the layout ever saw it.
            CHECK(std::string_view(fx.invariants[row].detail).size() <=
                  InvariantRegistry::kDetailCapacity);
        }
    }
}

// ---------------------------------------------------------------------------
// The grid's widths are the shell's columns: clamp(0.26*W, 260, 440) gives the
// three text-column widths at the three tested screen widths.
// ---------------------------------------------------------------------------

void TestColumnWidthGeometry() {
    for (std::size_t i = 0; i < std::size(kScreenWidths); ++i) {
        const HudLayout hud = ComputeHudLayout(kScreenWidths[i], 720.0f, false);
        // 260 px at 1000 px, 332.8 px at the pinned 1280 px shell, and 439.92 px
        // at 1692 px, where the 440 px cap has effectively been reached.
        CHECK_NEAR(hud.narration.w, kColumnWidths[i], 0.1);
        CHECK_NEAR(hud.invariants.w, kColumnWidths[i], 0.1);
        // Both panels share the same column height band at 720 px tall.
        CHECK_NEAR(hud.narration.h, 720.0f - 132.0f, 0.001);
    }
}

// ---------------------------------------------------------------------------
// U -- the narration fitting grid: 12 examples x 3 steps x 3 widths x 3 sizes.
// ---------------------------------------------------------------------------

void TestNarrationFittingGrid() {
    PanelScratch scratch;
    char lineBuffer[256];
    std::size_t shortened = 0;
    std::size_t untouched = 0;
    std::size_t keysKept = 0;

    for (const ExampleFixture& fx : kExamples) {
        for (std::size_t step = 0; step < kStepsPerExample; ++step) {
            const std::string_view source =
                MakeNarrationLine(fx.narrationKey[step], fx.narrationValue[step], lineBuffer);
            const std::string_view keyPrefix = KeyPrefix(source);
            CHECK(!source.empty());

            for (const float width : kColumnWidths) {
                for (const int size : kNarrationFontSizes) {
                    scratch.Reset();
                    const std::string_view fitted =
                        FitNarrationLine(source, size, width, scratch);

                    // 1. A fitted line is never wider than its column.
                    CHECK(TextWidthUpperBound(fitted, size) <= width + 1e-3f);

                    if (fitted == source) {
                        // 2a. A line that fits is not decorated: the untouched source.
                        ++untouched;
                    } else {
                        // 2b. A shortened line says so, and is genuinely shorter.
                        ++shortened;
                        CHECK(ContainsEllipsis(fitted));
                        CHECK(fitted.size() < source.size());
                    }

                    // 3. The key is kept when it can be. When the key plus its
                    //    separator leaves no room for even the ellipsis, the header
                    //    documents the fallback to fitting the whole line, so the
                    //    rule applies only while the key AND a visible "..." fit.
                    if (fitted != source &&
                        TextWidthUpperBound(keyPrefix, size) +
                                3.0f * FontAdvanceUpperBound(size) <=
                            width) {
                        CHECK(StartsWith(fitted, keyPrefix));
                        if (StartsWith(fitted, keyPrefix)) ++keysKept;
                    }

                    // 4. Whatever is on screen came off the front of the real line:
                    //    text is only ever cut, never reordered or garbled.
                    CHECK(IsVisibleCutOf(fitted, source));
                }
            }
        }
    }

    // The grid must actually exercise both branches of the rule it asserts.
    CHECK(shortened > 0u);
    CHECK(untouched > 0u);
    CHECK(keysKept > 0u);
}

// ---------------------------------------------------------------------------
// U -- the same claim through LayoutNarrationLines, the path the panel draws.
// ---------------------------------------------------------------------------

void TestNarrationPanelFitting() {
    const NarrationPanelStyle style{};
    std::array<PanelLine, 64> rows{};
    PanelScratch scratch;
    char lineBuffer[256];

    for (const ExampleFixture& fx : kExamples) {
        NarrationSink sink;
        BuildSink(fx, sink);
        CHECK(sink.LineCount() == kStepsPerExample);

        for (const float screenWidth : kScreenWidths) {
            const HudLayout hud = ComputeHudLayout(screenWidth, 720.0f, false);
            const Rect area = hud.narration;
            const float textColumn = area.w - 2.0f * style.padding;
            CHECK(textColumn > 0.0f);

            scratch.Reset();
            const PanelLayout layout =
                LayoutNarrationLines(sink, area, style, rows, scratch);

            CHECK(layout.rows <= rows.size());
            CHECK(layout.Shown() + layout.hidden == sink.LineCount());
            CHECK(layout.Shown() <= kStepsPerExample);

            for (std::size_t row = 0; row < layout.rows; ++row) {
                // Every written row -- the "+N more" row included -- fits the
                // panel's text column at the panel's own font size.
                CHECK(TextWidthUpperBound(rows[row].text, style.textFontSize) <=
                      textColumn + 1e-3f);
            }

            // Reading order: the rows that are drawn are the first source lines,
            // each either the untouched line or visibly shortened.
            for (std::size_t row = 0; row < layout.Shown(); ++row) {
                const std::string_view source = MakeNarrationLine(
                    fx.narrationKey[row], fx.narrationValue[row], lineBuffer);
                CHECK(rows[row].text == source || EndsWith(rows[row].text, "..."));
                CHECK(IsVisibleCutOf(rows[row].text, source));
            }
        }
    }
}

// ---------------------------------------------------------------------------
// U -- the invariant fitting grid: real column areas at 1000 / 1280 / 1692 px.
// ---------------------------------------------------------------------------

void TestInvariantFittingGrid() {
    const InvariantPanelStyle style{};
    std::array<InvariantRowLayout, 32> rows{};
    PanelScratch scratch;
    char joinBuffer[512];
    char sourceBuffer[512];
    char shownBuffer[512];
    char tightBodyBuffer[512];
    char tightSourceBuffer[512];
    std::size_t shortenedDetails = 0;
    std::size_t intactDetails = 0;

    for (const ExampleFixture& fx : kExamples) {
        InvariantRegistry registry;
        BuildRegistry(fx, registry);
        registry.EvaluateAll(0u);
        CHECK(registry.ResultCount() == kInvariantRowsPerExample);

        for (const float screenWidth : kScreenWidths) {
            const HudLayout hud = ComputeHudLayout(screenWidth, 720.0f, false);
            const Rect area = hud.invariants;
            const float nameColumn = area.w - 2.0f * style.padding - style.tagWidth;
            const float detailColumn = area.w - 2.0f * style.padding - style.detailIndent;
            CHECK(nameColumn > 0.0f);
            CHECK(detailColumn > 0.0f);

            scratch.Reset();
            const PanelLayout layout =
                LayoutInvariantRows(registry, area, style, rows, scratch);

            CHECK(layout.rows <= rows.size());
            CHECK(layout.Shown() + layout.hidden == registry.ResultCount());
            CHECK(layout.Shown() <= kInvariantRowsPerExample);

            for (std::size_t row = 0; row < layout.Shown(); ++row) {
                const InvariantRowLayout& laid = rows[row];

                // Every fitted name fits the name column beside the "[RED]" tag.
                CHECK(TextWidthUpperBound(laid.name, style.rowFontSize) <=
                      nameColumn + 1e-3f);

                // A row never wraps past the documented maximum.
                CHECK(laid.detailLines <= kInvariantDetailMaxLines);

                for (std::size_t d = 0; d < laid.detailLines; ++d) {
                    CHECK(TextWidthUpperBound(laid.detail[d], style.rowFontSize) <=
                          detailColumn + 1e-3f);
                }

                // The shown detail must be the real detail, and when it is not,
                // the LAST line must end with the ellipsis: a shortened detail is
                // always visibly shortened (plan Golden Rule: truncation is
                // always visible).
                //
                // The comparison ignores blanks on both sides: a wrap consumes the
                // space it breaks on, and a single WORD wider than the column is
                // hard-split at a character boundary (documented in HudLayout.hpp),
                // so a rejoin cannot reproduce the original spacing exactly. What
                // must hold is that no character of the detail was reordered, added
                // or dropped before the visible cut.
                const std::span<const std::string_view> wrapped(laid.detail.data(),
                                                                laid.detailLines);
                const std::string_view joined = JoinLines(wrapped, joinBuffer);
                const std::string_view shown = NormalizeSpaces(joined, shownBuffer);
                const std::string_view source =
                    NormalizeSpaces(registry.Result(row).detail, sourceBuffer);

                std::string_view body = shown;
                const bool shortened = EndsWith(body, "...");
                if (shortened) body.remove_suffix(3);
                const std::string_view bodyTight = StripSpaces(body, tightBodyBuffer);
                const std::string_view sourceTight = StripSpaces(source, tightSourceBuffer);

                CHECK(StartsWith(sourceTight, bodyTight)); // nothing garbled in the wrap
                if (shortened) {
                    ++shortenedDetails;
                    CHECK(laid.detailLines > 0u);
                    if (laid.detailLines > 0u) {
                        CHECK(EndsWith(laid.detail[laid.detailLines - 1u], "..."));
                    }
                } else {
                    // Not shortened means the whole detail is on screen.
                    ++intactDetails;
                    CHECK(body == source);
                }
            }
        }
    }

    // Both branches of the detail rule must have been exercised: some details wrap
    // and are cut, some fit whole.
    CHECK(shortenedDetails > 0u);
    CHECK(intactDetails > 0u);
}

// ---------------------------------------------------------------------------
// U -- WrapText: word boundaries, a character-boundary split, empty text.
// ---------------------------------------------------------------------------

void TestWrapText() {
    constexpr int kSize = 13;        // the panel's row font size
    constexpr float kWidth = 200.0f; // one detail column inside a 260 px panel
    const float advance = TextWidthUpperBound(std::string_view("x"), kSize);
    CHECK(advance > 0.0f);
    const std::size_t fitChars = static_cast<std::size_t>(kWidth / advance);
    CHECK(fitChars > 0u);

    PanelScratch scratch;
    std::array<std::string_view, 8> lines{};

    // --- whole words only ---------------------------------------------------
    // Nine words, each of which fits the line on its own, so every break has a
    // space to land on and no returned line may end inside a word.
    constexpr std::string_view kWords[] = { "alpha",   "bravo", "charlie", "delta", "echo",
                                            "foxtrot", "golf",  "hotel",   "india" };
    char textBuffer[256];
    std::size_t textLength = 0;
    for (std::size_t i = 0; i < std::size(kWords); ++i) {
        if (i != 0) textBuffer[textLength++] = ' ';
        for (const char c : kWords[i]) textBuffer[textLength++] = c;
    }
    const std::string_view text(textBuffer, textLength);

    scratch.Reset();
    const std::size_t count =
        WrapText(text, kSize, kWidth, lines.size(), scratch, lines);
    CHECK(count > 0u);
    // Fewer lines than the span means the last slot was never used as the
    // "absorbs the remainder" slot, so every break came from the word logic.
    CHECK(count < lines.size());

    std::size_t wordIndex = 0;
    for (std::size_t i = 0; i < count; ++i) {
        CHECK(!lines[i].empty());
        if (lines[i].empty()) continue;
        CHECK(lines[i].front() != ' ');
        CHECK(lines[i].back() != ' ');
        CHECK(TextWidthUpperBound(lines[i], kSize) <= kWidth + 1e-3f);

        // Each line is a whole number of source words, in reading order.
        std::size_t pos = 0;
        while (pos < lines[i].size()) {
            const std::size_t space = lines[i].find(' ', pos);
            const std::size_t end = (space == std::string_view::npos) ? lines[i].size() : space;
            CHECK(wordIndex < std::size(kWords));
            if (wordIndex < std::size(kWords)) {
                CHECK(lines[i].substr(pos, end - pos) == kWords[wordIndex]);
            }
            ++wordIndex;
            if (space == std::string_view::npos) break;
            pos = space + 1;
        }
    }
    CHECK(wordIndex == std::size(kWords)); // no word was dropped or duplicated

    // --- a single word wider than the line ----------------------------------
    // There is no space to break on, so it is split at a character boundary and
    // every line still satisfies the width bound.
    constexpr std::string_view kLongWord =
        "supercalifragilisticexpialidociousantidisestablishmentarianism";
    CHECK(kLongWord.size() > fitChars); // the split case is really exercised
    scratch.Reset();
    const std::size_t longCount =
        WrapText(kLongWord, kSize, kWidth, 2u, scratch, lines);
    CHECK(longCount > 0u);
    CHECK(longCount <= 2u);
    for (std::size_t i = 0; i < longCount; ++i) {
        CHECK(TextWidthUpperBound(lines[i], kSize) <= kWidth + 1e-3f);
        CHECK(!lines[i].empty());
    }
    // The split is at a character boundary off the front of the word, never a
    // slice out of its middle.
    if (longCount > 0u) {
        CHECK(StartsWith(kLongWord, lines[0]));
        CHECK(lines[0].size() <= fitChars);
    }
    // Nothing is dropped silently: if the last line is not visibly shortened the
    // lines really do reconstruct the word.
    if (longCount > 0u && !EndsWith(lines[longCount - 1u], "...")) {
        char joinedBuffer[256];
        const std::span<const std::string_view> wrapped(lines.data(), longCount);
        CHECK(JoinLines(wrapped, joinedBuffer) == kLongWord);
    }

    // --- empty text ---------------------------------------------------------
    scratch.Reset();
    CHECK(WrapText(std::string_view{}, kSize, kWidth, lines.size(), scratch, lines) == 0u);
    // No slots either.
    scratch.Reset();
    CHECK(WrapText(text, kSize, kWidth, 0u, scratch, lines) == 0u);
}

// ---------------------------------------------------------------------------
// G -- overflow: descending panel heights down to 40 px, for both panels.
// ---------------------------------------------------------------------------

/// Assert the vertical-overflow contract a PanelLayout promises: the counts add
/// up, the "+N more" row is present exactly when rows are hidden and there was
/// room to say so, and it names the hidden count.
void CheckOverflowContract(const PanelLayout& layout, std::size_t total) {
    CHECK(layout.Shown() + layout.hidden == total);
    if (layout.hidden > 0u) {
        // Either the "+N more" row was placed, or the panel was too short for any
        // row at all (nothing was drawn, so nothing was clipped either).
        CHECK(layout.more || layout.rows == 0u);
    } else {
        CHECK(!layout.more);
    }
    if (layout.more) {
        std::size_t hidden = 0;
        const bool parsed = ParseMoreRow(layout.moreRow.text, hidden);
        CHECK(parsed);
        CHECK(!layout.moreRow.text.empty());
        if (!layout.moreRow.text.empty()) CHECK(layout.moreRow.text.front() == '+');
        CHECK(hidden == layout.hidden);
        CHECK(EndsWith(layout.moreRow.text, "more"));
    }
}

// The "+N more" row summarises the checks it hides. It used to carry the n/a
// status, so all 13 examples drew "[n/a] +5 more" under a header that said
// "10 ok, 0 n/a" (found 2026-10-16 in E03). Now: status Pass with a "N ok"
// detail, "ok, n/a" when n/a rows are hidden, and Fail ("RED") when a hidden
// check is red.
void TestMoreRowSummary() {
    const InvariantPanelStyle style{};
    const HudLayout hud = ComputeHudLayout(1280.0f, 720.0f, false);
    Rect area = hud.invariants;
    area.h = 150.0f; // room for a few rows, so the tail is hidden

    struct Case {
        const char* label;
        CheckStatus last;          // status of the last (hidden) check
        CheckStatus wantStatus;    // the "+N more" row's status
        std::string_view wantDetailPrefix;
    };
    const Case cases[] = {
        { "all ok", CheckStatus::Pass, CheckStatus::Pass, "" },
        { "one n/a hidden", CheckStatus::NotApplicable, CheckStatus::Pass, "" },
        { "one red hidden", CheckStatus::Fail, CheckStatus::Fail, "1 RED" },
    };
    for (const Case& c : cases) {
        InvariantRegistry registry;
        constexpr std::size_t kTotal = 10;
        for (std::size_t i = 0; i < kTotal; ++i) {
            const CheckStatus status = (i + 1 == kTotal) ? c.last : CheckStatus::Pass;
            registry.Add("check " + std::to_string(i), [status]() -> CheckResult {
                if (status == CheckStatus::Fail) return CheckResult::Fail("bad");
                if (status == CheckStatus::NotApplicable) return CheckResult::NotApplicable("n/a");
                return CheckResult::Pass("fine");
            });
        }
        registry.EvaluateAll(0u);
        std::array<InvariantRowLayout, 32> rows{};
        PanelScratch scratch;
        const PanelLayout layout = LayoutInvariantRows(registry, area, style, rows, scratch);
        CHECK(layout.more);
        if (!layout.more) continue;
        const InvariantRowLayout& more = rows[layout.rows - 1u];
        CHECK(more.status == c.wantStatus);
        CHECK(more.status != CheckStatus::NotApplicable);
        CHECK(more.detailLines == 1u);
        const std::string_view detail = more.detail[0];
        std::printf("  more-row summary (%s): '%.*s' -> '%.*s'\n", c.label,
                    static_cast<int>(more.name.size()), more.name.data(),
                    static_cast<int>(detail.size()), detail.data());
        const std::size_t hidden = layout.hidden;
        std::string expected;
        if (c.last == CheckStatus::Fail) {
            expected = "1 RED, " + std::to_string(hidden - 1u) + " ok, 0 n/a";
        } else if (c.last == CheckStatus::NotApplicable) {
            expected = std::to_string(hidden - 1u) + " ok, 1 n/a";
        } else {
            expected = std::to_string(hidden) + " ok";
        }
        CHECK(detail == expected);
        if (!c.wantDetailPrefix.empty()) CHECK(detail.substr(0, c.wantDetailPrefix.size()) == c.wantDetailPrefix);
    }
}

void TestOverflowReporting() {
    const NarrationPanelStyle narrationStyle{};
    const InvariantPanelStyle invariantStyle{};
    std::array<PanelLine, 64> narrationRows{};
    std::array<InvariantRowLayout, 32> invariantRows{};
    PanelScratch scratch;

    for (const ExampleFixture& fx : kExamples) {
        NarrationSink sink;
        BuildSink(fx, sink);
        InvariantRegistry registry;
        BuildRegistry(fx, registry);
        registry.EvaluateAll(0u);

        for (const float screenWidth : kScreenWidths) {
            const HudLayout hud = ComputeHudLayout(screenWidth, 720.0f, false);
            const float fullNarration = hud.narration.h;
            const float fullInvariant = hud.invariants.h;
            CHECK(fullNarration > 40.0f);
            CHECK(fullInvariant > 40.0f);

            for (std::size_t step = 0; step < kHeightSteps; ++step) {
                const float t =
                    static_cast<float>(step) / static_cast<float>(kHeightSteps - 1u);

                // --- narration ---------------------------------------------
                Rect narrationArea = hud.narration;
                narrationArea.h = fullNarration + (40.0f - fullNarration) * t;
                scratch.Reset();
                const PanelLayout narration = LayoutNarrationLines(
                    sink, narrationArea, narrationStyle, narrationRows, scratch);
                CHECK(narration.rows <= narrationRows.size());
                CheckOverflowContract(narration, sink.LineCount());
                for (std::size_t row = 0; row < narration.rows; ++row) {
                    const Rect& rect = narrationRows[row].rect;
                    // The one documented exception: the "+N more" row's geometry is
                    // published on `moreRow`, so a degenerate span entry is skipped.
                    const bool moreEntry =
                        narration.more && (row + 1u == narration.rows);
                    if (moreEntry && !IsPlaced(rect)) continue;
                    CHECK(IsPlaced(rect));
                    CHECK(Contains(narrationArea, rect));
                    if (row > 0u) CHECK(!Intersects(narrationRows[row - 1u].rect, rect));
                }
                if (narration.more) {
                    const Rect& rect = narration.moreRow.rect;
                    CHECK(IsPlaced(rect));
                    CHECK(Contains(narrationArea, rect));
                    // The "+N more" row IS the last entry of `narrationRows`
                    // (out[rows-1]), so the row above it is out[rows-2]: comparing
                    // it with the entry at rows-1 would compare it with itself.
                    if (narration.rows >= 2u) {
                        const Rect& previous = narrationRows[narration.rows - 2u].rect;
                        if (IsPlaced(previous)) CHECK(!Intersects(previous, rect));
                    }
                }

                // --- invariants --------------------------------------------
                Rect invariantArea = hud.invariants;
                invariantArea.h = fullInvariant + (40.0f - fullInvariant) * t;
                scratch.Reset();
                const PanelLayout invariants = LayoutInvariantRows(
                    registry, invariantArea, invariantStyle, invariantRows, scratch);
                CHECK(invariants.rows <= invariantRows.size());
                CheckOverflowContract(invariants, registry.ResultCount());
                for (std::size_t row = 0; row < invariants.rows; ++row) {
                    const Rect& rect = invariantRows[row].rect;
                    const bool moreEntry = invariants.more && (row + 1u == invariants.rows);
                    if (moreEntry && !IsPlaced(rect)) continue;
                    CHECK(IsPlaced(rect));
                    CHECK(Contains(invariantArea, rect));
                    if (row > 0u) {
                        CHECK(!Intersects(invariantRows[row - 1u].rect, rect));
                    }
                }
                if (invariants.more) {
                    const Rect& rect = invariants.moreRow.rect;
                    CHECK(IsPlaced(rect));
                    CHECK(Contains(invariantArea, rect));
                    // As above: the "+N more" row is itself the last entry, so the
                    // row above it is out[rows-2].
                    if (invariants.rows >= 2u) {
                        const Rect& previous = invariantRows[invariants.rows - 2u].rect;
                        if (IsPlaced(previous)) CHECK(!Intersects(previous, rect));
                    }
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// G -- the seeded regression: the exact strings the 2026-10-07 audit saw cut.
// ---------------------------------------------------------------------------

void TestSeededAuditRegressions() {
    // plan_example_panel_text_fitting.md section 1.1 (audit 2026-10-07, W2): the
    // panels relied on scissor clipping, and the user read these fragments with
    // nothing on screen saying that text had been lost. Each entry names the
    // fixture row the audit was looking at and the fragment the screen showed.
    struct SeededNarration {
        const char* exampleId;     ///< the example whose narration was cut
        std::size_t step;          ///< which of its three steps
        const char* auditFragment; ///< what the screen actually showed
    };
    const SeededNarration kSeededNarration[] = {
        // E02 FibonacciOrbitModel: the tails "bit-identica" and "multi-distance-or".
        { "E02", 0u, "bit-identica" },
        { "E02", 1u, "multi-distance-or" },
        // E04 CandidateSweepModel: the "guard rejected" field was clipped.
        { "E04", 1u, "guard rejec" },
        // E10 InferenceRebuildModel: the cost line lost its trailing values.
        { "E10", 2u, "512 hits]" },
    };

    PanelScratch scratch;
    char lineBuffer[256];
    for (const SeededNarration& seeded : kSeededNarration) {
        const ExampleFixture* const fx = FindExample(seeded.exampleId);
        CHECK(fx != nullptr);
        if (fx == nullptr) continue;
        CHECK(seeded.step < kStepsPerExample);
        if (seeded.step >= kStepsPerExample) continue;

        // The seeded line is the fixture line: built the way the model narrates it.
        const std::string_view source = MakeNarrationLine(
            fx->narrationKey[seeded.step], fx->narrationValue[seeded.step], lineBuffer);
        CHECK(!source.empty());
        CHECK(TextWidthUpperBound(source, 13) > kColumnWidths[0]); // it really overflows

        for (const int size : kNarrationFontSizes) {
            scratch.Reset();
            const std::string_view fitted =
                FitNarrationLine(source, size, kColumnWidths[0], scratch);

            // Folded into the narrowest column ...
            CHECK(TextWidthUpperBound(fitted, size) <= kColumnWidths[0] + 1e-3f);
            // ... and never shortened silently: the audit's defect was a string
            // that ended mid-word with no ellipsis, which is now impossible.
            CHECK(!EndsMidWordWithoutEllipsis(fitted, source));
            CHECK(IsVisibleCutOf(fitted, source));
            if (fitted != source) {
                CHECK(ContainsEllipsis(fitted));
                CHECK(EndsWith(fitted, "..."));
                // The bare fragment the audit recorded can no longer be the end of
                // what is drawn.
                CHECK(!EndsWith(fitted, seeded.auditFragment));
            }
        }
    }

    // --- E04's invariant rows at the narrowest column (1000 px -> 260 px) -----
    // The audit's E04 fragments are "guard rejec" and "only the 15". The first is
    // the NAME "infinity exactly when the guard rejects", which ends at "guard
    // rejec" once clipped. The second was the DETAIL of the split-family row,
    // which the registry-planes check ("candidates == split-family registry
    // planes", 2026-10-16) replaced, so the fixture no longer carries it. Both
    // rows below must now be visibly shortened instead of silently clipped.
    const ExampleFixture* const e04 = FindExample("E04");
    CHECK(e04 != nullptr);
    if (e04 == nullptr) return;

    const InvariantPanelStyle style{};
    std::array<InvariantRowLayout, 32> rows{};
    InvariantRegistry registry;
    BuildRegistry(*e04, registry);
    registry.EvaluateAll(0u);

    const HudLayout hud = ComputeHudLayout(kScreenWidths[0], 720.0f, false);
    const Rect area = hud.invariants;
    const float detailColumn = area.w - 2.0f * style.padding - style.detailIndent;

    scratch.Reset();
    const PanelLayout layout =
        LayoutInvariantRows(registry, area, style, rows, scratch);
    CHECK(layout.rows <= rows.size());
    CHECK(layout.Shown() <= kInvariantRowsPerExample);

    // Every written detail line fits the detail column, is a real slice of the
    // source detail (nothing garbled), and a shortened detail is always visibly
    // shortened on its last line.
    for (std::size_t row = 0; row < layout.Shown(); ++row) {
        CHECK(rows[row].detailLines <= kInvariantDetailMaxLines);
        const std::string_view source = registry.Result(row).detail;
        for (std::size_t d = 0; d < rows[row].detailLines; ++d) {
            CHECK(TextWidthUpperBound(rows[row].detail[d], style.rowFontSize) <=
                  detailColumn + 1e-3f);
            std::string_view body = rows[row].detail[d];
            if (EndsWith(body, "...")) body.remove_suffix(3);
            CHECK(body.empty() || source.find(body) != std::string_view::npos);
            CHECK(!EndsWith(rows[row].detail[d], "only the 15")); // the audit's silent cut
        }
        if (rows[row].detailLines > 0u) {
            const std::string_view last = rows[row].detail[rows[row].detailLines - 1u];
            CHECK(!EndsWith(last, "only the 15"));
        }
    }

    // Row 1 is the registry-planes check (kSplitFamilyRow keeps its old name). Its
    // detail is longer than one 200 px column can show, so its last line must end
    // with the ellipsis rather than as a silent cut.
    constexpr std::size_t kSplitFamilyRow = 1;
    constexpr std::size_t kGuardNameRow = 2;
    CHECK(layout.Shown() > kSplitFamilyRow);
    CHECK(layout.Shown() > kGuardNameRow);
    if (layout.Shown() > kSplitFamilyRow) {
        const InvariantRowLayout& row = rows[kSplitFamilyRow];
        CHECK(row.detailLines > 0u);
        if (row.detailLines > 0u) {
            CHECK(EndsWith(row.detail[row.detailLines - 1u], "..."));
        }
    }
    if (layout.Shown() > kGuardNameRow) {
        // The 39-character name cannot fit a 20-character name column, so it is
        // ellipsised instead of being clipped at "guard rejec".
        CHECK(EndsWith(rows[kGuardNameRow].name, "..."));
        CHECK(!EndsWith(rows[kGuardNameRow].name, "guard rejec"));
    }
}

// ---------------------------------------------------------------------------
// N -- determinism: two calls with fresh scratch agree byte for byte.
// ---------------------------------------------------------------------------

void CheckSameRect(const Rect& a, const Rect& b) {
    CHECK(a.x == b.x);
    CHECK(a.y == b.y);
    CHECK(a.w == b.w);
    CHECK(a.h == b.h);
}

void TestDeterminism() {
    const NarrationPanelStyle narrationStyle{};
    const InvariantPanelStyle invariantStyle{};
    std::array<PanelLine, 64> rowsA{};
    std::array<PanelLine, 64> rowsB{};
    std::array<InvariantRowLayout, 32> invariantRowsA{};
    std::array<InvariantRowLayout, 32> invariantRowsB{};
    PanelScratch scratchA;
    PanelScratch scratchB;
    char lineBuffer[256];

    for (const ExampleFixture& fx : kExamples) {
        NarrationSink sink;
        BuildSink(fx, sink);
        InvariantRegistry registry;
        BuildRegistry(fx, registry);
        registry.EvaluateAll(0u);

        // --- FitNarrationLine ---------------------------------------------------
        for (std::size_t step = 0; step < kStepsPerExample; ++step) {
            const std::string_view source =
                MakeNarrationLine(fx.narrationKey[step], fx.narrationValue[step], lineBuffer);
            for (const float width : kColumnWidths) {
                for (const int size : kNarrationFontSizes) {
                    scratchA.Reset();
                    const std::string_view first = FitNarrationLine(source, size, width, scratchA);
                    scratchB.Reset();
                    const std::string_view second = FitNarrationLine(source, size, width, scratchB);
                    CHECK(first == second); // same bytes, not the same buffer
                    CHECK(first.size() == second.size());
                }
            }
        }

        // --- LayoutNarrationLines ----------------------------------------------
        for (const float screenWidth : kScreenWidths) {
            const Rect area = ComputeHudLayout(screenWidth, 720.0f, false).narration;
            scratchA.Reset();
            const PanelLayout first =
                LayoutNarrationLines(sink, area, narrationStyle, rowsA, scratchA);
            scratchB.Reset();
            const PanelLayout second =
                LayoutNarrationLines(sink, area, narrationStyle, rowsB, scratchB);

            CHECK(first.rows == second.rows);
            CHECK(first.hidden == second.hidden);
            CHECK(first.more == second.more);
            CHECK(first.Shown() == second.Shown());
            CHECK(first.moreRow.text == second.moreRow.text);
            CheckSameRect(first.moreRow.rect, second.moreRow.rect);
            CHECK(first.rows <= rowsA.size());
            for (std::size_t row = 0; row < first.rows; ++row) {
                CHECK(rowsA[row].text == rowsB[row].text);
                CheckSameRect(rowsA[row].rect, rowsB[row].rect);
            }
        }

        // --- LayoutInvariantRows ----------------------------------------------
        for (const float screenWidth : kScreenWidths) {
            const Rect area = ComputeHudLayout(screenWidth, 720.0f, false).invariants;
            scratchA.Reset();
            const PanelLayout first =
                LayoutInvariantRows(registry, area, invariantStyle, invariantRowsA, scratchA);
            scratchB.Reset();
            const PanelLayout second =
                LayoutInvariantRows(registry, area, invariantStyle, invariantRowsB, scratchB);

            CHECK(first.rows == second.rows);
            CHECK(first.hidden == second.hidden);
            CHECK(first.more == second.more);
            CHECK(first.Shown() == second.Shown());
            CHECK(first.moreRow.text == second.moreRow.text);
            CheckSameRect(first.moreRow.rect, second.moreRow.rect);
            CHECK(first.rows <= invariantRowsA.size());
            for (std::size_t row = 0; row < first.rows; ++row) {
                CHECK(invariantRowsA[row].name == invariantRowsB[row].name);
                CHECK(invariantRowsA[row].detailLines == invariantRowsB[row].detailLines);
                CHECK(invariantRowsA[row].status == invariantRowsB[row].status);
                CheckSameRect(invariantRowsA[row].rect, invariantRowsB[row].rect);
                for (std::size_t d = 0; d < invariantRowsA[row].detailLines; ++d) {
                    CHECK(invariantRowsA[row].detail[d] == invariantRowsB[row].detail[d]);
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// A last, tiny guard on the helper the whole file leans on: FitText is the base
// both panels are built from, so pin its contract here as well.
// ---------------------------------------------------------------------------

void TestFitTextBaseContract() {
    constexpr int kSize = 13;
    constexpr std::string_view kText = "abcdefghijkl";
    const float advance = TextWidthUpperBound(std::string_view("x"), kSize);
    CHECK(advance > 0.0f);

    char buffer[64];
    const std::span<char> out(buffer);

    CHECK(FitText("", kSize, 100.0f, out).empty());
    CHECK(FitText("abcd", kSize, advance * 4.0f, out) == "abcd");
    CHECK(FitText("abcd", kSize, advance * 4.0f, out).find("...") == std::string_view::npos);

    const std::string_view over = FitText(kText, kSize, advance * 4.0f, out);
    CHECK(ContainsEllipsis(over));
    CHECK(TextWidthUpperBound(over, kSize) <= advance * 4.0f + 1e-3f);
    CHECK(IsVisibleCutOf(over, kText));
    CHECK(!EndsMidWordWithoutEllipsis(over, kText));
}

} // namespace

int main() {
    TestColumnWidthGeometry();
    TestFixtureShape();
    TestNarrationFittingGrid();
    TestNarrationPanelFitting();
    TestInvariantFittingGrid();
    TestWrapText();
    TestOverflowReporting();
    TestMoreRowSummary();
    TestSeededAuditRegressions();
    TestDeterminism();
    TestFitTextBaseContract();

    std::printf("panel_text_fitting: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}
