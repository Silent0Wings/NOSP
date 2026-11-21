// Winner 169's sun table and sun shadow pass as engine code. See include/nosp/features/SunShadow169.hpp.
#include "nosp/features/SunShadow169.hpp"

#include "nosp/render/MeshAsset.hpp"          // ResolveAssetPath
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex
#include "raymath.h"
#include "rlgl.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <span>

namespace nosp::features::sun169 {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr char kMagic[8] = { 'X', '1', '6', '9', 'S', 'U', 'N', '1' };
constexpr std::size_t kHeaderBytes = 24; ///< magic (8), int32 cells, groups, sub per side, margin
constexpr int kTableSub = 6;             ///< the winner's sub-directions per cell side (its table settings)
constexpr int kTableMargin = 1;          ///< the winner's margin cells
constexpr std::uint32_t kDrawCommandBytes = sizeof(DrawCommand);
constexpr const char* kTablesDir = "playground/_output/169_scene_shadow_tables/tables";

// The nine sun tables (the winner's pins, configs/scene_shadow_tables.json "pins"): mesh file, table file, sha256.
struct SunTablePin {
    const char* meshFile;
    const char* tableFile;
    const char* sha256;
};
constexpr SunTablePin kPins[] = {
    { "T100k_1.obj", "T100k_1.sun.bin", "669f4653f308f1a50b364dd351f29f9ce1fd228eaa7e43fb7f0785eca179bfac" },
    { "T100k_2.obj", "T100k_2.sun.bin", "34a5426aea6d4e97a884147fb4723f6296164d35b9553744df3ac7264f90ed80" },
    { "T100k_3.obj", "T100k_3.sun.bin", "42fb39f67b2b1a4e8bddc516f6606607367a3a38ea024f885bfe4885ec4e2a25" },
    { "T250k_1.obj", "T250k_1.sun.bin", "4f7d5af525f835c112128f8ec7827134c85bb1436b901887fe7efaae9ff84ba9" },
    { "T250k_2.obj", "T250k_2.sun.bin", "f6cfb97d4f16ab5a10412b9db92e409b11b445568d7c687a2557f6a69cb5c74b" },
    { "T250k_3.obj", "T250k_3.sun.bin", "dbd4f8d6f8cd17a3920a6b95446508b11b6ef432f6726128f72a761a038fab66" },
    { "T500k_1.obj", "T500k_1.sun.bin", "c38e4677716a5fef87edb488d8392b24c05cc71f31522b52a48435acfbb48ec4" },
    { "T500k_2.obj", "T500k_2.sun.bin", "b0388935425b334e133750ebb4ebf36c809d088d0bb6169fdbb7e0b2545ab6f5" },
    { "T500k_3.obj", "T500k_3.sun.bin", "beea6f40c165f60f025529366514bf09b14630fb5c6af6a43d451035822edf89" },
};

// One tint per mesh (the plain pipeline's palette).
constexpr float kTints[9][3] = {
    { 0.90f, 0.62f, 0.40f }, { 0.55f, 0.75f, 0.95f }, { 0.65f, 0.88f, 0.55f },
    { 0.95f, 0.85f, 0.45f }, { 0.80f, 0.55f, 0.85f }, { 0.50f, 0.85f, 0.82f },
    { 0.92f, 0.50f, 0.55f }, { 0.75f, 0.75f, 0.72f }, { 0.60f, 0.62f, 0.95f },
};

// Depth-only pass: the sun's view-projection times the object's model, one matrix per draw.
constexpr const char* kDepthVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
uniform mat4 uMvp;
void main() {
    gl_Position = uMvp * vec4(aPos, 1.0);
}
)";

constexpr const char* kDepthFragmentShader = R"(#version 430
void main() {
}
)";

// Instanced per-object data: model matrix (column-major) and tint, 80 bytes.
constexpr int kInstanceFloats = 20;

Vector3 Sub(Vector3 a, Vector3 b) noexcept { return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z }; }
Vector3 Add(Vector3 a, Vector3 b) noexcept { return Vector3{ a.x + b.x, a.y + b.y, a.z + b.z }; }
Vector3 Scale(Vector3 a, float s) noexcept { return Vector3{ a.x * s, a.y * s, a.z * s }; }
float Dot(Vector3 a, Vector3 b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }

/// The winner's TransformPoint: column-major, w = 1.
Vector3 TransformPoint(const Mat4& m, Vector3 p) noexcept {
    return { m[0] * p.x + m[4] * p.y + m[8] * p.z + m[12],
             m[1] * p.x + m[5] * p.y + m[9] * p.z + m[13],
             m[2] * p.x + m[6] * p.y + m[10] * p.z + m[14] };
}

/// Right-handed look-at, the winner's ViewMatrix (rows: right, up, -forward).
Mat4 LookAt(Vector3 eye, Vector3 target, Vector3 up) noexcept {
    const Vector3 f = Vector3Normalize(Sub(target, eye));
    Vector3 r = Vector3CrossProduct(f, up);
    if (Vector3Length(r) < 1.0e-6f) r = Vector3CrossProduct(f, Vector3{ 1.0f, 0.0f, 0.0f });
    r = Vector3Normalize(r);
    const Vector3 u = Vector3CrossProduct(r, f);
    return { r.x, u.x, -f.x, 0.0f, r.y, u.y, -f.y, 0.0f, r.z, u.z, -f.z, 0.0f,
             -Dot(r, eye), -Dot(u, eye), Dot(f, eye), 1.0f };
}

/// A table's row index of a mesh (mesh * 256 + cell).
std::size_t RowIndex(std::uint32_t mesh, int cell) noexcept {
    return static_cast<std::size_t>(mesh) * kOctaCells + static_cast<std::size_t>(cell);
}

/// The table file's bytes (whole file). False when it cannot be read.
bool ReadFileBytes(const std::string& path, std::vector<std::uint8_t>& out) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) return false;
    const std::streamoff size = in.tellg();
    if (size < 0) return false;
    out.resize(static_cast<std::size_t>(size));
    in.seekg(0);
    return static_cast<bool>(in.read(reinterpret_cast<char*>(out.data()), size));
}

/// One stored sun table: kOctaCells rows of \p groups bytes; 1 = the group casts for that cell.
struct SunTable {
    std::uint32_t groups = 0;
    std::vector<std::uint8_t> rows;
    const std::uint8_t* Row(int cell) const noexcept { return rows.data() + static_cast<std::size_t>(cell) * groups; }
};

/// One pinned table, read and checked against its mesh's group count and the sha256 pin.
bool LoadSunTable(const std::string& meshFile, std::uint32_t groups, SunTable& out, std::string& error) {
    const SunTablePin* pin = nullptr;
    for (const SunTablePin& p : kPins) {
        if (meshFile == p.meshFile) pin = &p;
    }
    if (pin == nullptr) {
        error = "no sun table is pinned for mesh " + meshFile;
        return false;
    }
    const std::string rel = std::string(kTablesDir) + "/" + pin->tableFile;
    const std::string path = render::ResolveAssetPath(rel);
    if (path.empty()) {
        error = "sun table missing: " + rel + " (the winner's fill of idea 169; it is read, never written here)";
        return false;
    }
    std::vector<std::uint8_t> bytes;
    if (!ReadFileBytes(path, bytes)) {
        error = "cannot read sun table " + path;
        return false;
    }
    const std::string sha = spatial::ComputeSha256Hex(std::span<const std::uint8_t>(bytes.data(), bytes.size()));
    if (sha != pin->sha256) {
        error = "sun table " + rel + " sha256 " + sha + " differs from its pin " + pin->sha256;
        return false;
    }
    if (bytes.size() < kHeaderBytes || std::memcmp(bytes.data(), kMagic, sizeof(kMagic)) != 0) {
        error = "not a sun table (magic X169SUN1): " + rel;
        return false;
    }
    std::int32_t head[4] = { 0, 0, 0, 0 };
    std::memcpy(head, bytes.data() + 8, sizeof(head));
    if (head[0] != kOctaCells || head[2] != kTableSub || head[3] != kTableMargin) {
        error = "sun table " + rel + " has other settings (cells, sub, margin) than the winner's";
        return false;
    }
    if (head[1] < 0 || static_cast<std::uint32_t>(head[1]) != groups) {
        error = "sun table " + rel + " has " + std::to_string(head[1]) + " groups; mesh " + meshFile + " has " +
                std::to_string(groups);
        return false;
    }
    if (bytes.size() != kHeaderBytes + static_cast<std::size_t>(kOctaCells) * groups) {
        error = "sun table " + rel + " size does not match its header";
        return false;
    }
    out.groups = groups;
    out.rows.assign(bytes.begin() + static_cast<std::ptrdiff_t>(kHeaderBytes), bytes.end());
    return true;
}

/// A depth-only sun map: a framebuffer with one kShadowRes x kShadowRes depth texture. False when incomplete.
bool CreateSunMap(unsigned& fbo, unsigned& tex) {
    fbo = rlLoadFramebuffer();
    tex = rlLoadTextureDepth(kShadowRes, kShadowRes, false);
    if (fbo == 0 || tex == 0) return false;
    rlFramebufferAttach(fbo, tex, RL_ATTACHMENT_DEPTH, RL_ATTACHMENT_TEXTURE2D, 0);
    return rlFramebufferComplete(fbo);
}

/// The file name of a mesh path ("playground/.../T100k_1.obj" -> "T100k_1.obj").
std::string FileNameOf(const std::string& path) {
    const std::size_t slash = path.find_last_of("/\\");
    return slash == std::string::npos ? path : path.substr(slash + 1);
}

} // namespace

// ---- directions, cells, frames -------------------------------------------------------------------------------------

Vector3 SunDirAt(double azDeg, double elDeg) noexcept {
    const double az = azDeg * kPi / 180.0, el = elDeg * kPi / 180.0;
    return Vector3Normalize(Vector3{ static_cast<float>(std::cos(el) * std::sin(az)), static_cast<float>(std::sin(el)),
                                     static_cast<float>(std::cos(el) * std::cos(az)) });
}

int OctaCell(Vector3 d) noexcept {
    const double x = d.x, y = d.y, z = d.z;
    const double inv = 1.0 / (std::fabs(x) + std::fabs(y) + std::fabs(z));
    double px = x * inv, py = y * inv;
    if (z < 0.0) {
        const double qx = (1.0 - std::fabs(py)) * (px >= 0.0 ? 1.0 : -1.0);
        const double qy = (1.0 - std::fabs(px)) * (py >= 0.0 ? 1.0 : -1.0);
        px = qx;
        py = qy;
    }
    const int n = kOctaSide;
    int iu = static_cast<int>(std::floor((px * 0.5 + 0.5) * n));
    int iv = static_cast<int>(std::floor((py * 0.5 + 0.5) * n));
    iu = std::clamp(iu, 0, n - 1);
    iv = std::clamp(iv, 0, n - 1);
    return iv * n + iu;
}

Vector3 ObjectDirOf(const Mat4& m, Vector3 v) noexcept {
    return { m[0] * v.x + m[1] * v.y + m[2] * v.z, m[4] * v.x + m[5] * v.y + m[6] * v.z,
             m[8] * v.x + m[9] * v.y + m[10] * v.z };
}

Mat4 ToMat4(const Matrix& m) noexcept {
    const float16 f = MatrixToFloatV(m); // the GL array: element i is the named field m_i
    Mat4 out{};
    std::memcpy(out.data(), f.v, sizeof(out));
    return out;
}

Matrix ToMatrix(const Mat4& a) noexcept {
    Matrix m{};
    m.m0 = a[0];  m.m4 = a[4];  m.m8 = a[8];   m.m12 = a[12];
    m.m1 = a[1];  m.m5 = a[5];  m.m9 = a[9];   m.m13 = a[13];
    m.m2 = a[2];  m.m6 = a[6];  m.m10 = a[10]; m.m14 = a[14];
    m.m3 = a[3];  m.m7 = a[7];  m.m11 = a[11]; m.m15 = a[15];
    return m;
}

Mat4 Multiply(const Mat4& a, const Mat4& b) noexcept {
    Mat4 r{};
    for (int c = 0; c < 4; ++c) {
        for (int row = 0; row < 4; ++row) {
            float s = 0.0f;
            for (int k = 0; k < 4; ++k) s += a[static_cast<std::size_t>(k * 4 + row)] * b[static_cast<std::size_t>(c * 4 + k)];
            r[static_cast<std::size_t>(c * 4 + row)] = s;
        }
    }
    return r;
}

SunFrame SunFrameOf(Vector3 dir, Vector3 lo, Vector3 hi) noexcept {
    const Vector3 centre = Scale(Add(lo, hi), 0.5f);
    const float radius = Vector3Length(Sub(hi, lo)) * 0.5f + 1.0e-3f;
    const Vector3 eye = Add(centre, Scale(dir, 2.0f * radius + 1.0f));
    Vector3 up{ 0.0f, 1.0f, 0.0f };
    if (std::fabs(dir.y) > 0.999f) up = Vector3{ 0.0f, 0.0f, 1.0f };
    const Mat4 view = LookAt(eye, centre, up);
    Vector3 mn{ 1e30f, 1e30f, 1e30f }, mx{ -1e30f, -1e30f, -1e30f };
    for (int c = 0; c < 8; ++c) {
        const Vector3 p{ (c & 1) ? hi.x : lo.x, (c & 2) ? hi.y : lo.y, (c & 4) ? hi.z : lo.z };
        const Vector3 v = TransformPoint(view, p);
        mn = { std::min(mn.x, v.x), std::min(mn.y, v.y), std::min(mn.z, v.z) };
        mx = { std::max(mx.x, v.x), std::max(mx.y, v.y), std::max(mx.z, v.z) };
    }
    const float half = 0.5f * std::max(mx.x - mn.x, mx.y - mn.y) * 1.0001f + 1.0e-4f;
    const float cx = 0.5f * (mn.x + mx.x), cy = 0.5f * (mn.y + mx.y);
    const float nearD = std::max(1.0e-3f, -mx.z - 0.01f * radius), farD = -mn.z + 0.01f * radius;
    const float l = cx - half, r = cx + half, b = cy - half, t = cy + half;
    const Mat4 proj = { 2.0f / (r - l), 0, 0, 0, 0, 2.0f / (t - b), 0, 0, 0, 0, -2.0f / (farD - nearD), 0,
                        -(r + l) / (r - l), -(t + b) / (t - b), -(farD + nearD) / (farD - nearD), 1 };
    SunFrame f;
    f.vp = Multiply(proj, view);
    f.side = 2.0f * half;
    return f;
}

// ---- the CPU part --------------------------------------------------------------------------------------------------

bool BuildSunRows(const scene::WinnerScene& scene, SunRowSet& out, std::string& error, const ProgressFn& progress) {
    out = SunRowSet{};
    const std::size_t meshCount = scene.meshes.size();
    std::uint32_t indexCursor = 0;
    std::int32_t vertexCursor = 0;
    for (std::size_t m = 0; m < meshCount; ++m) {
        const scene::SceneMesh& sm = scene.meshes[m];
        const scene::GroupedMesh& g = sm.grouped;
        const std::string file = FileNameOf(sm.path);
        if (progress) {
            char label[96];
            std::snprintf(label, sizeof(label), "sun table %zu of %zu (%s)", m + 1, meshCount, file.c_str());
            progress(label, static_cast<float>(m) / static_cast<float>(meshCount));
        }
        const auto groups = static_cast<std::uint32_t>(sm.groupCount);
        if (g.groupFirst.size() != groups || g.groupCount.size() != groups) {
            error = "mesh " + file + ": its groups do not match its group count";
            return false;
        }
        for (std::uint32_t gi = 1; gi < groups; ++gi) {
            if (g.groupFirst[gi] != g.groupFirst[gi - 1] + g.groupCount[gi - 1]) {
                error = "mesh " + file + ": its groups are not contiguous in the index buffer";
                return false;
            }
        }
        SunTable table;
        if (!LoadSunTable(file, groups, table, error)) return false;

        MeshRange range;
        range.firstIndex = indexCursor;
        range.indexCount = static_cast<std::uint32_t>(g.indices.size());
        range.baseVertex = vertexCursor;
        out.meshes.push_back(range);
        indexCursor += range.indexCount;
        vertexCursor += static_cast<std::int32_t>(g.VertexCount());

        out.groupBegin.push_back(static_cast<std::uint32_t>(out.groupFirst.size()));
        out.groupFirst.insert(out.groupFirst.end(), g.groupFirst.begin(), g.groupFirst.end());
        out.groupCount.insert(out.groupCount.end(), g.groupCount.begin(), g.groupCount.end());

        // The winner's BuildSunCommands: per cell, one command per run of consecutive kept groups.
        for (int cell = 0; cell < kOctaCells; ++cell) {
            const std::uint8_t* row = table.Row(cell);
            out.rowBase.push_back(static_cast<std::uint32_t>(out.commands.size()));
            std::uint32_t commands = 0, drawn = 0;
            std::uint64_t tris = 0;
            std::uint32_t k = 0;
            while (k < groups) {
                if (row[k] == 0) {
                    ++k;
                    continue;
                }
                const std::uint32_t first = k;
                std::uint32_t count = 0;
                while (k < groups && row[k] != 0) {
                    count += g.groupCount[k];
                    tris += g.groupCount[k] / 3;
                    ++drawn;
                    ++k;
                }
                DrawCommand c;
                c.count = count;
                c.firstIndex = range.firstIndex + g.groupFirst[first];
                c.baseVertex = range.baseVertex;
                out.commands.push_back(c);
                ++commands;
            }
            out.rowCount.push_back(commands);
            out.rowGroups.push_back(drawn);
            out.rowTris.push_back(tris);
        }
    }
    out.groupBegin.push_back(static_cast<std::uint32_t>(out.groupFirst.size()));
    if (out.commands.empty()) {
        error = "the sun tables keep no group at any cell";
        return false;
    }
    return true;
}

bool DecodeCasterGroups(const SunRowSet& rows, const scene::WinnerScene& scene, const std::vector<std::uint32_t>& cells,
                        std::vector<std::vector<std::uint32_t>>& perObject, std::string& error) {
    const auto& objects = scene.file.objects;
    if (cells.size() != objects.size()) {
        error = "one cell per object is needed";
        return false;
    }
    perObject.assign(objects.size(), {});
    for (std::size_t k = 0; k < objects.size(); ++k) {
        const std::uint32_t mesh = objects[k].mesh;
        if (mesh >= rows.meshes.size()) {
            error = "object " + std::to_string(k) + " names a mesh without a row";
            return false;
        }
        const MeshRange& range = rows.meshes[mesh];
        const std::uint32_t begin = rows.groupBegin[mesh], end = rows.groupBegin[mesh + 1];
        const std::size_t row = RowIndex(mesh, static_cast<int>(cells[k]));
        for (std::uint32_t c = rows.rowBase[row]; c < rows.rowBase[row] + rows.rowCount[row]; ++c) {
            const DrawCommand& cmd = rows.commands[c];
            if (cmd.baseVertex != range.baseVertex || cmd.firstIndex < range.firstIndex) {
                error = "object " + std::to_string(k) + ": a command of its row names another mesh";
                return false;
            }
            const std::uint32_t relative = cmd.firstIndex - range.firstIndex;
            const auto first = rows.groupFirst.begin() + begin, last = rows.groupFirst.begin() + end;
            const auto it = std::lower_bound(first, last, relative);
            if (it == last || *it != relative) {
                error = "object " + std::to_string(k) + ": a command starts inside a group";
                return false;
            }
            std::uint32_t g = static_cast<std::uint32_t>(it - first), sum = 0;
            while (sum < cmd.count) {
                if (begin + g >= end) {
                    error = "object " + std::to_string(k) + ": a command runs past its mesh's groups";
                    return false;
                }
                perObject[k].push_back(g);
                sum += rows.groupCount[begin + g];
                ++g;
            }
            if (sum != cmd.count) {
                error = "object " + std::to_string(k) + ": a command does not end on a group boundary";
                return false;
            }
        }
    }
    return true;
}

// ---- the GPU part --------------------------------------------------------------------------------------------------

SunShadowPass::SunShadowPass() : towardsSun_(SunDirAt(kDefaultSunAzDeg, kDefaultSunElDeg)) {}

SunShadowPass::~SunShadowPass() { Unload(); }

void SunShadowPass::SetTowardsSun(Vector3 towardsSun) noexcept {
    towardsSun_ = Vector3Normalize(towardsSun);
}

bool SunShadowPass::Load(const scene::WinnerScene& scene, std::string& error, const ProgressFn& progress) {
    Unload();
    if (!render::gl::api.loaded) {
        error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
        return false;
    }
    if (scene.meshes.empty() || scene.file.objects.empty()) {
        error = "the scene has no meshes or no objects";
        return false;
    }
    if (!BuildSunRows(scene, rows_, error, progress)) {
        rows_ = SunRowSet{};
        return false;
    }
    scene_ = &scene;
    objects_ = scene.file.objects;
    lo_ = objects_[0].world.min;
    hi_ = objects_[0].world.max;
    for (const scene::SceneObject& o : objects_) {
        lo_ = Vector3{ std::min(lo_.x, o.world.min.x), std::min(lo_.y, o.world.min.y), std::min(lo_.z, o.world.min.z) };
        hi_ = Vector3{ std::max(hi_.x, o.world.max.x), std::max(hi_.y, o.world.max.y), std::max(hi_.z, o.world.max.z) };
    }

    // One vertex and one index buffer for every mesh, as the plain pipeline (BuildSunRows laid them out this way).
    std::vector<float> positions;
    std::vector<std::uint32_t> indices;
    for (const scene::SceneMesh& m : scene.meshes) {
        positions.insert(positions.end(), m.grouped.positions.begin(), m.grouped.positions.end());
        indices.insert(indices.end(), m.grouped.indices.begin(), m.grouped.indices.end());
    }
    std::vector<float> instances(objects_.size() * kInstanceFloats);
    for (std::size_t k = 0; k < objects_.size(); ++k) {
        const Mat4 model = ToMat4(objects_[k].model);
        std::memcpy(&instances[k * kInstanceFloats], model.data(), 16 * sizeof(float));
        const float* tint = kTints[objects_[k].mesh % 9];
        instances[k * kInstanceFloats + 16] = tint[0];
        instances[k * kInstanceFloats + 17] = tint[1];
        instances[k * kInstanceFloats + 18] = tint[2];
        instances[k * kInstanceFloats + 19] = 1.0f;
    }

    if (progress) progress("sun pass: GPU buffers, sun map", 0.95f);
    depthProgram_ = rlLoadShaderProgram(kDepthVertexShader, kDepthFragmentShader);
    if (depthProgram_ == 0 || depthProgram_ == rlGetShaderIdDefault()) {
        depthProgram_ = 0;
        error = "the sun pass's depth shader failed to build (see the log above)";
        Unload();
        return false;
    }
    mvpLoc_ = rlGetLocationUniform(depthProgram_, "uMvp");

    vao_ = rlLoadVertexArray();
    rlEnableVertexArray(vao_);
    positionVbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
    rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
    rlEnableVertexAttribute(0);
    instanceVbo_ = rlLoadVertexBuffer(instances.data(), static_cast<int>(instances.size() * sizeof(float)), false);
    for (unsigned int a = 0; a < 5; ++a) {
        rlSetVertexAttribute(1 + a, 4, RL_FLOAT, false, kInstanceFloats * 4, static_cast<int>(a * 16));
        rlEnableVertexAttribute(1 + a);
        rlSetVertexAttributeDivisor(1 + a, 1);
    }
    ebo_ = rlLoadVertexBufferElement(indices.data(), static_cast<int>(indices.size() * sizeof(std::uint32_t)), false);
    rlDisableVertexArray();
    render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);

    commandBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(rows_.commands.size() * kDrawCommandBytes),
                                        rows_.commands.data(), RL_STATIC_DRAW);

    if (!CreateSunMap(depthFbo_, depthTex_) || !CreateSunMap(baselineFbo_, baselineTex_)) {
        error = "the sun map's framebuffer or depth texture could not be created";
        Unload();
        return false;
    }
    // shadow_all's commands: one whole-mesh command per object, drawn with that object's matrix.
    objectCommands_.clear();
    for (const scene::SceneObject& o : objects_) {
        const MeshRange& r = rows_.meshes[o.mesh];
        objectCommands_.push_back(DrawCommand{ r.indexCount, 1, r.firstIndex, r.baseVertex, 0 });
    }
    baselineCommands_ = rlLoadShaderBuffer(static_cast<unsigned int>(objectCommands_.size() * kDrawCommandBytes),
                                           objectCommands_.data(), RL_STATIC_DRAW);
    // The compare mode is set now, so the camera pass can sample the map with sampler2DShadow later.
    rlActiveTextureSlot(1);
    rlEnableTexture(depthTex_);
    render::gl::api.TexParameteri(render::gl::kTexture2D, render::gl::kCompareMode, render::gl::kCompareRefToTexture);
    render::gl::api.TexParameteri(render::gl::kTexture2D, render::gl::kCompareFunc, render::gl::kLequal);
    rlDisableTexture();
    rlActiveTextureSlot(0);

    if (vao_ == 0 || positionVbo_ == 0 || instanceVbo_ == 0 || ebo_ == 0 || commandBuffer_ == 0 || baselineCommands_ == 0) {
        error = "GPU buffer creation failed";
        Unload();
        return false;
    }
    cell_.reserve(objects_.size());
    mvp_.reserve(objects_.size());
    stats_ = Stats{};
    baseline_ = Stats{};
    for (const scene::SceneObject& o : objects_) baseline_.casterGroups += scene.meshes[o.mesh].groupCount;
    for (const DrawCommand& d : objectCommands_) baseline_.casterTriangles += d.count / 3;
    baseline_.objectsCasting = objects_.size();
    loaded_ = true;
    return true;
}

void SunShadowPass::Unload() {
    if (commandBuffer_ != 0) rlUnloadShaderBuffer(commandBuffer_);
    if (baselineCommands_ != 0) rlUnloadShaderBuffer(baselineCommands_);
    if (baselineFbo_ != 0) rlUnloadFramebuffer(baselineFbo_);
    if (baselineTex_ != 0) rlUnloadTexture(baselineTex_);
    baselineCommands_ = baselineFbo_ = baselineTex_ = 0;
    objectCommands_.clear();
    baseline_ = Stats{};
    if (ebo_ != 0) rlUnloadVertexBuffer(ebo_);
    if (instanceVbo_ != 0) rlUnloadVertexBuffer(instanceVbo_);
    if (positionVbo_ != 0) rlUnloadVertexBuffer(positionVbo_);
    if (vao_ != 0) rlUnloadVertexArray(vao_);
    if (depthProgram_ != 0) rlUnloadShaderProgram(depthProgram_);
    if (depthFbo_ != 0) rlUnloadFramebuffer(depthFbo_);
    if (depthTex_ != 0) rlUnloadTexture(depthTex_);
    commandBuffer_ = ebo_ = instanceVbo_ = positionVbo_ = vao_ = depthProgram_ = depthFbo_ = depthTex_ = 0;
    mvpLoc_ = -1;
    objects_.clear();
    rows_ = SunRowSet{};
    cell_.clear();
    mvp_.clear();
    scene_ = nullptr;
    loaded_ = false;
}

std::size_t SunShadowPass::ExtraBytes() const noexcept {
    std::size_t bytes = rows_.meshes.capacity() * sizeof(MeshRange) + rows_.groupBegin.capacity() * sizeof(std::uint32_t) +
                        rows_.groupFirst.capacity() * sizeof(std::uint32_t) + rows_.groupCount.capacity() * sizeof(std::uint32_t) +
                        rows_.rowBase.capacity() * sizeof(std::uint32_t) + rows_.rowCount.capacity() * sizeof(std::uint32_t) +
                        rows_.rowGroups.capacity() * sizeof(std::uint32_t) + rows_.rowTris.capacity() * sizeof(std::uint64_t) +
                        rows_.commands.capacity() * sizeof(DrawCommand);
    bytes += cell_.capacity() * sizeof(std::uint32_t) + mvp_.capacity() * sizeof(Mat4);
    bytes += objectCommands_.capacity() * sizeof(DrawCommand);
    if (commandBuffer_ != 0) bytes += rows_.commands.size() * kDrawCommandBytes;
    if (baselineCommands_ != 0) bytes += objectCommands_.size() * kDrawCommandBytes;
    if (depthTex_ != 0) bytes += static_cast<std::size_t>(kShadowRes) * kShadowRes * 4; // GL_DEPTH_COMPONENT, UNSIGNED_INT
    if (baselineTex_ != 0) bytes += static_cast<std::size_t>(kShadowRes) * kShadowRes * 4;
    return bytes;
}

void SunShadowPass::Decide() {
    const auto t0 = std::chrono::steady_clock::now();
    frame_ = SunFrameOf(towardsSun_, lo_, hi_);
    const std::size_t n = objects_.size();
    cell_.resize(n);
    mvp_.resize(n);
    std::size_t groups = 0, casting = 0;
    std::uint64_t tris = 0;
    for (std::size_t k = 0; k < n; ++k) {
        const scene::SceneObject& o = objects_[k];
        const Mat4 model = ToMat4(o.model);
        const int cell = OctaCell(ObjectDirOf(model, towardsSun_));
        cell_[k] = static_cast<std::uint32_t>(cell);
        mvp_[k] = Multiply(frame_.vp, model);
        const std::size_t row = RowIndex(o.mesh, cell);
        groups += rows_.rowGroups[row];
        tris += rows_.rowTris[row];
        casting += rows_.rowGroups[row] != 0 ? 1 : 0;
    }
    stats_.casterGroups = groups;
    stats_.casterTriangles = tris;
    stats_.objectsCasting = casting;
    stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
}

void SunShadowPass::RenderBaselineShadowMap() {
    if (!loaded_) return;
    using namespace render::gl;
    rlDrawRenderBatchActive();
    baselineTimer_.Begin();
    const unsigned int callerFbo = rlGetActiveFramebuffer(); // the camera pass draws into what the caller bound
    rlEnableFramebuffer(baselineFbo_);
    rlViewport(0, 0, kShadowRes, kShadowRes);
    rlEnableDepthTest();
    rlEnableDepthMask();
    rlEnableBackfaceCulling();
    rlClearScreenBuffers();
    rlEnableShader(depthProgram_);
    rlEnableVertexArray(vao_);
    api.BindBuffer(kIndirectBuffer, baselineCommands_);
    for (std::size_t k = 0; k < objects_.size(); ++k) {
        rlSetUniformMatrix(mvpLoc_, ToMatrix(mvp_[k]));
        api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt,
                                      reinterpret_cast<const void*>(k * kDrawCommandBytes), 1,
                                      static_cast<GLsizei>(kDrawCommandBytes));
    }
    api.BindBuffer(kIndirectBuffer, 0);
    rlDisableVertexArray();
    rlDisableShader();
    rlEnableFramebuffer(callerFbo);
    rlViewport(0, 0, rlGetFramebufferWidth(), rlGetFramebufferHeight());
    baselineTimer_.End();
    baseline_.gpuUs = baselineTimer_.LastMicroseconds();
}

void SunShadowPass::RenderShadowMap() {
    if (!loaded_) return;
    using namespace render::gl;
    rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
    timer_.Begin();
    const unsigned int callerFbo = rlGetActiveFramebuffer(); // the camera pass draws into what the caller bound
    rlEnableFramebuffer(depthFbo_);
    rlViewport(0, 0, kShadowRes, kShadowRes);
    rlEnableDepthTest();
    rlEnableDepthMask();
    rlEnableBackfaceCulling();
    rlClearScreenBuffers();
    rlEnableShader(depthProgram_);
    rlEnableVertexArray(vao_);
    api.BindBuffer(kIndirectBuffer, commandBuffer_);
    for (std::size_t k = 0; k < objects_.size(); ++k) {
        const std::size_t row = RowIndex(objects_[k].mesh, static_cast<int>(cell_[k]));
        const std::uint32_t count = rows_.rowCount[row];
        if (count == 0) continue;
        rlSetUniformMatrix(mvpLoc_, ToMatrix(mvp_[k]));
        // The row's commands are contiguous in the command buffer: one indirect multi-draw per object.
        api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt,
                                      reinterpret_cast<const void*>(static_cast<std::size_t>(rows_.rowBase[row]) * kDrawCommandBytes),
                                      static_cast<GLsizei>(count), static_cast<GLsizei>(kDrawCommandBytes));
    }
    api.BindBuffer(kIndirectBuffer, 0);
    rlDisableVertexArray();
    rlDisableShader();
    rlEnableFramebuffer(callerFbo);
    rlViewport(0, 0, rlGetFramebufferWidth(), rlGetFramebufferHeight());
    timer_.End();
    stats_.gpuUs = timer_.LastMicroseconds();
}

} // namespace nosp::features::sun169
