#pragma once

// Campaign selection for `nosp_collect` (backlog `collection-campaign-runner`,
// stage 1): the named mesh catalog with pinned SHA-256 digests, and the category
// registry that maps `--categories` names onto split families (frozen registry
// ids from nosp/spatial/SplitFamily.hpp) and onto categories whose implementation
// is not built yet.
//
// Implemented in src/tools/MeshCatalog.cpp. The CLI and the per-mesh driver live
// in src/tools/CollectMain.cpp.

#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::spatial {

// ---------------------------------------------------------------------------
// Mesh catalog
// ---------------------------------------------------------------------------

/// One named mesh of the catalog. The digest is pinned: a file whose SHA-256
/// differs is a usage error (exit 3) and is never collected on.
struct CatalogMesh {
    std::string_view name;    ///< name accepted by `--meshes`
    std::string_view relPath; ///< repository-relative path (resolved by ResolveAssetPath)
    std::string_view sha256;  ///< pinned lowercase hex SHA-256 of the file
};

/// Every catalog entry, in campaign order.
[[nodiscard]] std::span<const CatalogMesh> MeshCatalogEntries() noexcept;

/// The entry named \p name, or nullptr.
[[nodiscard]] const CatalogMesh* FindCatalogMesh(std::string_view name) noexcept;

// ---------------------------------------------------------------------------
// Categories
// ---------------------------------------------------------------------------

enum class CategoryKind : std::uint8_t {
    PlaneFamily, ///< emits split planes scored by the one shared scorer (familyId valid)
    Structures,  ///< per-view acceleration-structure choice (no collector path yet)
};

struct CategoryInfo {
    std::string_view name;        ///< name accepted by `--categories` (also the --families name)
    CategoryKind     kind;
    std::uint16_t    familyId;    ///< PlaneFamily: registry id (SplitFamily.hpp); Structures: 0xFFFF
    bool             available;   ///< implemented and registered in this build
    std::string_view owningEntry; ///< backlog entry that provides it (the blocker when unavailable)
};

/// Every category, in registry order (axis, view_depth, camera_frame,
/// free_oriented, pca, structures).
[[nodiscard]] std::span<const CategoryInfo> CategoryRegistry() noexcept;

/// A named group accepted by `--categories` next to the plain category names.
/// `members` is a comma-joined list of category names.
struct CategoryAlias {
    std::string_view name;
    std::string_view members;
};

/// The aliases: `model_axes` (axis, pca, view_depth, camera_frame,
/// free_oriented) and `algorithms` (structures).
[[nodiscard]] std::span<const CategoryAlias> CategoryAliases() noexcept;

/// Result of expanding a `--categories` value.
struct CategorySelection {
    std::vector<const CategoryInfo*> active;  ///< implemented categories, registry order
    std::vector<const CategoryInfo*> skipped; ///< unavailable, reached only through `all`: skipped, never substituted
    std::string error;                        ///< non-empty: unknown name, or an unavailable category named explicitly
    int exitCode = 0;                         ///< 3 unknown or malformed value, 2 unavailable named explicitly, 0 otherwise
};

/// Expands "all" | a plain name | an alias, comma-separated (for example
/// "all", "axis,pca", "model_axes", "algorithms"). `all` never fails: an
/// unavailable category it reaches is listed in `skipped`. Naming an unavailable
/// category, directly or through an alias, sets `error` and exitCode 2.
[[nodiscard]] CategorySelection ExpandCategories(std::string_view csv);

} // namespace nosp::spatial
