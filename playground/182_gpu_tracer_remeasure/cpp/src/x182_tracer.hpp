// Idea 182: the GPU tracer. Tree in, views in; frame times, counts and the picture out.
//
// This is the interface idea 181 (n orientation trees) calls. Compile x182_tracer.cpp, x149_gl.cpp and the generated
// shader header into the calling tool BY PATH (as ideas compile idea 79's sources), or run nosp_x182_gpu_trace with a
// tree file per tree (kind `file`, x182_treefile.hpp). Nothing here builds a tree: any binary CountedTree is packed
// (x182_layout.hpp) and uploaded.
//
//     Tracer tr;
//     tr.Init(triangles, stackEntries, err);            // one shared triangle buffer; a current GL 4.3 context
//     tr.Reserve(Layout::N32, nodeWords, primWords, err);   // persistent buffers, sized once
//     TreeHandle h;  tr.Upload(packed, h, err);          // append a tree; several trees stay resident
//     tr.SetTarget(1920, 1080, err);  tr.SetView(MakeView(camera, 16.0f / 9.0f));
//     tr.Prepare(h.layout, RaySource::Camera);           // program, buffers, image, view uniforms: no sync
//     tr.Dispatch(h);                                    // the frame: one uniform (the root) + ONE dispatch
//     tr.ReadHits(hits, err);                            // the picture (untimed: barrier + read-back)
//     tr.Count(h, RaySource::Camera, hits, counts, err); // box and triangle tests per pixel (untimed build)
//     tr.TimeDispatches(h, RaySource::Camera, rounds, ns, err);  // GPU time of `rounds` single dispatches
//
// The timed path (Prepare + Dispatch) has no read-back, no barrier, no glFinish and no buffer write. Switching the
// tree between two frames of one layout is the root uniform only.
#pragma once

#include "x149_gl.hpp"
#include "x182_layout.hpp"

#include <cstdint>
#include <map>
#include <span>
#include <string>
#include <utility>
#include <vector>

namespace nosp::x182 {

/// A camera as the shader reads it: rays leave `eye` through the pixel centres; row 0 is the top row.
struct View {
    Vector3 eye{};
    Vector3 fwd{};    ///< unit view direction
    Vector3 right{};  ///< right * tan(fovy / 2) * aspect
    Vector3 up{};     ///< up * tan(fovy / 2)
};

/// The view of a raylib perspective camera (float maths, the same on every call).
[[nodiscard]] View MakeView(const Camera3D& camera, float aspect) noexcept;

/// The direction of pixel (x, y) of a \p width x \p height picture, with the shader's own formula. It is NOT
/// guaranteed to be bit-equal to the shader's (a GPU may round sqrt and the division differently): the checks read
/// the shader's directions back (Tracer::TraceWithRays) instead of trusting this.
[[nodiscard]] Vector3 PixelDirection(const View& v, int x, int y, int width, int height) noexcept;

enum class RaySource : int { Camera = 0, Buffer = 1 };

/// One tree resident in the GPU buffers.
struct TreeHandle {
    Layout layout = Layout::N32;
    std::uint32_t root = 0;        ///< absolute node index: the only value a tree switch changes
    std::uint32_t nodeBase = 0, nodeCount = 0;
    std::uint32_t primBase = 0, primCount = 0;
    std::uint32_t stackNeed = 0;
    std::uint64_t bytes = 0;       ///< node and prim bytes on the GPU
    double uploadNs = 0.0;         ///< host time of the two buffer writes and the glFinish that follows
};

struct Hit {
    std::uint32_t prim = 0xFFFFFFFFu;  ///< caller-space triangle id; 0xFFFFFFFF = miss
    float t = -1.0f;                   ///< distance; < 0 = miss
};
static_assert(sizeof(Hit) == 8, "Hit is one rg32ui texel");

struct PixelCount {
    std::uint32_t boxTests = 0;
    std::uint32_t triTests = 0;
};
static_assert(sizeof(PixelCount) == 8, "PixelCount is one rg32ui texel");

class Tracer {
public:
    /// Uploads the triangles (48 bytes each: v0, v1 - v0, v2 - v0) and fixes the shader stack size. Needs a current
    /// OpenGL 4.3 context and x149::LoadGl done.
    bool Init(std::span<const Triangle> tris, std::uint32_t stackEntries, std::string& err);
    void Shutdown();

    /// Allocates the persistent node and prim buffers of \p layout (\p nodeWords 16-byte words, \p primWords
    /// 4-byte ids) and forgets the trees of that layout. Call once per batch of trees, outside timing.
    bool Reserve(Layout layout, std::uint64_t nodeWords, std::uint64_t primWords, std::string& err);

    /// Appends \p tree to its layout's buffers (refs made absolute). False when it does not fit or needs a deeper
    /// stack than Init was given.
    bool Upload(const PackedTree& tree, TreeHandle& out, std::string& err);

    /// The output images of this size (made once per size, then reused).
    bool SetTarget(int width, int height, std::string& err);
    void SetView(const View& view) noexcept { view_ = view; }
    /// Rays for RaySource::Buffer: width * height rays, row-major, row 0 the top row. Outside timing.
    bool SetRays(std::span<const Ray> rays, std::string& err);

    /// Everything a frame needs but the tree: program, buffer and image bindings, size and view uniforms.
    bool Prepare(Layout layout, RaySource source, std::string& err);
    /// The frame: the root uniform and one glDispatchCompute. No sync of any kind.
    void Dispatch(const TreeHandle& tree) noexcept;
    /// Dispatch inside a GL_TIME_ELAPSED query (the query brackets the dispatch only).
    void DispatchTimed(const TreeHandle& tree, x149::GLuint query) noexcept;

    /// GPU nanoseconds of \p rounds single dispatches of one tree: glFinish, then one query per dispatch; the
    /// results are read after the last one. For callers that time one tree at a time.
    bool TimeDispatches(const TreeHandle& tree, RaySource source, int rounds, std::vector<std::uint64_t>& ns,
                        std::string& err);

    /// The picture of the last dispatch (barrier + read-back; never inside a timed frame).
    bool ReadHits(std::vector<Hit>& hits, std::string& err);
    /// The counting build: the picture and the box and triangle tests per pixel.
    bool Count(const TreeHandle& tree, RaySource source, std::vector<Hit>& hits, std::vector<PixelCount>& counts,
               std::string& err);
    /// The checking build (camera rays): the picture and the ray direction the shader used for every pixel.
    bool TraceWithRays(const TreeHandle& tree, std::vector<Hit>& hits, std::vector<Vector3>& dirs, std::string& err);

    [[nodiscard]] int Width() const noexcept { return width_; }
    [[nodiscard]] int Height() const noexcept { return height_; }
    [[nodiscard]] std::uint32_t StackEntries() const noexcept { return stack_; }
    [[nodiscard]] std::uint64_t TriangleBytes() const noexcept { return triBytes_; }
    [[nodiscard]] double TriangleUploadNs() const noexcept { return triUploadNs_; }
    [[nodiscard]] std::uint64_t ReservedBytes(Layout l) const noexcept {
        const Pool& p = pools_[static_cast<int>(l)];
        return p.nodeWordsCap * 16u + p.primWordsCap * 4u;
    }

private:
    struct Program {
        x149::GLuint id = 0;
        x149::GLint root = -1, size = -1, eye = -1, fwd = -1, right = -1, up = -1;
    };
    struct Pool {
        x149::GLuint nodes = 0, prims = 0;
        std::uint64_t nodeWordsCap = 0, primWordsCap = 0;
        std::uint64_t nodeWordsUsed = 0, primWordsUsed = 0;
    };
    struct Target {
        x149::GLuint hits = 0, counts = 0, rayDirs = 0;
    };
    enum Variant : int { kTimed = 0, kCount = 1, kDump = 2 };

    Program* GetProgram(Layout layout, RaySource source, Variant variant, std::string& err);
    bool Bind(Layout layout, RaySource source, Variant variant, std::string& err);
    bool ReadTexels(x149::GLuint tex, x149::GLenum format, x149::GLenum type, void* out);

    std::uint32_t stack_ = 0;
    x149::GLuint tris_ = 0, rays_ = 0;
    std::uint64_t triBytes_ = 0, rayCap_ = 0, rayCount_ = 0;
    double triUploadNs_ = 0.0;
    std::uint32_t triCount_ = 0;
    Pool pools_[kLayoutCount];
    Program programs_[kLayoutCount][2][3];
    std::map<std::pair<int, int>, Target> targets_;
    Target* target_ = nullptr;
    int width_ = 0, height_ = 0;
    View view_{};
    const Program* bound_ = nullptr;
};

}  // namespace nosp::x182
