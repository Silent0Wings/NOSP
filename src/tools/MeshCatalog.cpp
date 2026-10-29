// nosp_collect: named mesh catalog and category registry (see
// include/nosp/spatial/CollectionCampaign.hpp). Pure tables and string handling:
// no file access, no collection.

#include "nosp/spatial/CollectionCampaign.hpp"

#include "nosp/render/MeshAsset.hpp"    // kBunnyAssetRelativePath, kBunnyAssetSha256
#include "nosp/spatial/SplitFamily.hpp" // kFamilyId* (frozen split-family registry ids)

#include <array>
#include <cstddef>
#include <string>

namespace nosp::spatial {
namespace {

// Pinned digests, computed on the committed files with sha256sum (2026-10-28).
// The bunny pin is the canonical constant the rest of the repo already verifies
// against, so it is taken from there rather than repeated.
constexpr std::array<CatalogMesh, 3> kCatalog{{
    {"bunny", nosp::render::kBunnyAssetRelativePath, nosp::render::kBunnyAssetSha256},
    {"elongated_diagonal", "assets/models/elongated_diagonal.obj.txt",
     "27054315dd4443b34ea9357d8908c983362d2ac1bbcc20942efa7ce33c129419"},
    {"high_depth_complexity", "assets/models/high_depth_complexity.obj.txt",
     "8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8"},
}};

// Registry order is the --families order of nosp_datagen and the order of
// every manifest list. The three plane families below are DONE in the backlog
// (camera-frame-split-family, free-oriented-split-family, pca-split-family).
constexpr std::array<CategoryInfo, 6> kCategories{{
    {"axis", CategoryKind::PlaneFamily, kFamilyIdAxis, true, "split-family-registry"},
    {"view_depth", CategoryKind::PlaneFamily, kFamilyIdViewDepth, true, "split-family-registry"},
    {"camera_frame", CategoryKind::PlaneFamily, kFamilyIdCameraFrame, true, "camera-frame-split-family"},
    {"free_oriented", CategoryKind::PlaneFamily, kFamilyIdFreeOriented, true, "free-oriented-split-family"},
    {"pca", CategoryKind::PlaneFamily, kFamilyIdPca, true, "pca-split-family"},
    // No collector path yet: BatchDataCollector::Collect has no structure output.
    {"structures", CategoryKind::Structures, std::uint16_t{0xFFFF}, false, "per-view-structure-selection"},
}};

constexpr std::array<CategoryAlias, 2> kAliases{{
    {"model_axes", "axis,pca,view_depth,camera_frame,free_oriented"},
    {"algorithms", "structures"},
}};

[[nodiscard]] int IndexOfCategory(std::span<const CategoryInfo> reg, std::string_view name) noexcept {
    for (std::size_t i = 0; i < reg.size(); ++i) {
        if (reg[i].name == name) return static_cast<int>(i);
    }
    return -1;
}

[[nodiscard]] const CategoryAlias* FindAlias(std::span<const CategoryAlias> aliases, std::string_view name) noexcept {
    for (const CategoryAlias& a : aliases) {
        if (a.name == name) return &a;
    }
    return nullptr;
}

} // namespace

std::span<const CatalogMesh> MeshCatalogEntries() noexcept { return kCatalog; }

const CatalogMesh* FindCatalogMesh(std::string_view name) noexcept {
    for (const CatalogMesh& m : kCatalog) {
        if (m.name == name) return &m;
    }
    return nullptr;
}

std::span<const CategoryInfo> CategoryRegistry() noexcept { return kCategories; }

std::span<const CategoryAlias> CategoryAliases() noexcept { return kAliases; }

CategorySelection ExpandCategories(std::string_view csv) {
    CategorySelection sel;
    const std::span<const CategoryInfo> reg = CategoryRegistry();
    std::vector<bool> named(reg.size(), false); // named directly or through an alias
    bool everything = false;                    // the token `all`

    std::size_t start = 0;
    while (true) {
        const std::size_t comma = csv.find(',', start);
        const std::string_view tok =
            csv.substr(start, comma == std::string_view::npos ? std::string_view::npos : comma - start);
        if (tok.empty()) {
            sel.error = "empty entry in --categories list";
            sel.exitCode = 3;
            return sel;
        }
        if (tok == "all") {
            everything = true;
        } else {
            const CategoryAlias* alias = FindAlias(CategoryAliases(), tok);
            const std::string_view members = alias != nullptr ? alias->members : tok;
            std::size_t ms = 0;
            while (true) {
                const std::size_t mc = members.find(',', ms);
                const std::string_view member =
                    members.substr(ms, mc == std::string_view::npos ? std::string_view::npos : mc - ms);
                const int idx = IndexOfCategory(reg, member);
                if (idx < 0) {
                    sel.error = "unknown category '" + std::string(member) + "' (see --list)";
                    sel.exitCode = 3;
                    return sel;
                }
                named[static_cast<std::size_t>(idx)] = true;
                if (mc == std::string_view::npos) break;
                ms = mc + 1;
            }
        }
        if (comma == std::string_view::npos) break;
        start = comma + 1;
    }

    for (std::size_t i = 0; i < reg.size(); ++i) {
        const CategoryInfo& c = reg[i];
        if (named[i] && !c.available) {
            sel.error = "category '" + std::string(c.name) + "' is unavailable: owned by '" +
                        std::string(c.owningEntry) + "' (not built yet; it is never substituted)";
            sel.exitCode = 2;
            return sel;
        }
        if (!named[i] && !everything) continue;
        if (c.available) {
            sel.active.push_back(&c);
        } else {
            sel.skipped.push_back(&c);
        }
    }
    return sel;
}

} // namespace nosp::spatial
