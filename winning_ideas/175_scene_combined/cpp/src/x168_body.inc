// Idea 168's stored-table tool (winner, frozen) copied into this tool, namespace x168. Copied from
// winning_ideas/168_scene_stored_tables/cpp/src/nosp_x168_scene_stored_tables.cpp lines 75-2863 (its sha256 is in configs/pins.json).
// Changes from the copy: the shader names (nosp::x175sun; the same files as idea 168's shaders), and RunTableMode below
// replaces the copied main (its checks only; the timed scene mode is not exposed here).
namespace {

constexpr const char* kTag = "[x149]";
constexpr int kExitBlocked = 5;

[[noreturn]] void Fail(const std::string& what) { throw std::runtime_error(what); }

// ---- files ----------------------------------------------------------------------------------------------

void WriteBytes(const std::string& path, const void* data, std::size_t size) {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (f == nullptr) Fail("cannot write " + path);
    const bool ok = std::fwrite(data, 1, size, f) == size;
    if (std::fclose(f) != 0 || !ok) Fail("failed writing " + path);
}

std::vector<char> ReadBytes(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) Fail("cannot open " + path);
    return std::vector<char>((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
}

std::vector<std::string> Split(const std::string& s, char sep) {
    std::vector<std::string> out;
    std::string item;
    std::istringstream in(s);
    while (std::getline(in, item, sep)) out.push_back(item);
    return out;
}

/// poses.csv of the engine (or one written by the flow): index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...
std::vector<Cam> ReadPoses(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot open poses " + path);
    std::vector<Cam> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#' || line[0] == 'i') continue;
        const auto c = Split(line, ',');
        if (c.size() < 11) Fail("bad pose line: " + line);
        Cam cam;
        float v[11];
        for (int k = 1; k < 11; ++k) v[k] = std::strtof(c[k].c_str(), nullptr);
        cam.eye = { v[1], v[2], v[3] };
        cam.target = { v[4], v[5], v[6] };
        cam.up = { v[7], v[8], v[9] };
        cam.fovy = v[10];
        out.push_back(cam);
    }
    if (out.empty()) Fail("no poses in " + path);
    return out;
}

std::vector<std::uint32_t> ReadRows(const std::string& path, std::size_t poses) {
    std::ifstream in(path);
    if (!in) Fail("cannot open rows " + path);
    std::vector<std::uint32_t> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.find_first_not_of(" \t\r\n") == std::string::npos) continue;
        const unsigned long v = std::strtoul(line.c_str(), nullptr, 10);
        if (v >= poses) Fail("row " + line + " is outside the poses");
        out.push_back(static_cast<std::uint32_t>(v));
    }
    if (out.empty()) Fail("no rows in " + path);
    return out;
}

// ---- the scene on the CPU -------------------------------------------------------------------------------

struct MeshCpu {
    std::vector<float> positions;         // welded, 3 per vertex
    std::vector<std::uint32_t> indices;   // triangles ordered by part
    std::vector<std::uint32_t> partOfTri; // per triangle in draw order
    std::vector<PartGpu> parts;
    V3 centre;
    float radius = 0;
};

struct KeyHash {
    std::size_t operator()(const std::array<std::uint32_t, 3>& k) const noexcept {
        return (k[0] * 73856093u) ^ (k[1] * 19349663u) ^ (k[2] * 83492791u);
    }
};

V3 ToV3(Vector3 v) { return { v.x, v.y, v.z }; }

/// Orders the triangles by part, welds the vertices and computes each part's sphere and normal cone.
MeshCpu BuildMesh(const std::vector<Triangle>& tris, const std::vector<std::uint32_t>& groupOf, std::size_t groupCount) {
    MeshCpu m;
    std::vector<std::uint32_t> counts(groupCount, 0), start(groupCount, 0);
    for (const std::uint32_t g : groupOf) ++counts[g];
    std::uint32_t run = 0;
    for (std::size_t g = 0; g < groupCount; ++g) { start[g] = run; run += counts[g]; }
    std::vector<std::uint32_t> order(tris.size()), cursor = start;
    for (std::size_t t = 0; t < tris.size(); ++t) order[cursor[groupOf[t]]++] = static_cast<std::uint32_t>(t);

    std::unordered_map<std::array<std::uint32_t, 3>, std::uint32_t, KeyHash> ids;
    ids.reserve(tris.size());
    m.indices.reserve(3 * tris.size());
    m.partOfTri.resize(tris.size());
    V3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
    for (std::size_t d = 0; d < order.size(); ++d) {
        const Triangle& t = tris[order[d]];
        m.partOfTri[d] = groupOf[order[d]];
        for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
            std::array<std::uint32_t, 3> key;
            std::memcpy(key.data(), &v, 12);
            auto it = ids.find(key);
            if (it == ids.end()) {
                it = ids.emplace(key, static_cast<std::uint32_t>(ids.size())).first;
                m.positions.insert(m.positions.end(), { v.x, v.y, v.z });
                lo = { std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z) };
                hi = { std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z) };
            }
            m.indices.push_back(it->second);
        }
    }
    m.centre = (lo + hi) * 0.5f;
    for (std::size_t v = 0; v < m.positions.size(); v += 3) {
        m.radius = std::max(m.radius, Len(V3{ m.positions[v], m.positions[v + 1], m.positions[v + 2] } - m.centre));
    }

    m.parts.resize(groupCount);
    for (std::size_t g = 0; g < groupCount; ++g) {
        PartGpu& p = m.parts[g];
        p.first = 3 * start[g];
        p.count = 3 * counts[g];
        V3 blo{ 1e30f, 1e30f, 1e30f }, bhi{ -1e30f, -1e30f, -1e30f }, mean{};
        for (std::uint32_t d = start[g]; d < start[g] + counts[g]; ++d) {
            const Triangle& t = tris[order[d]];
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                blo = { std::min(blo.x, v.x), std::min(blo.y, v.y), std::min(blo.z, v.z) };
                bhi = { std::max(bhi.x, v.x), std::max(bhi.y, v.y), std::max(bhi.z, v.z) };
            }
            mean = mean + Cross(ToV3(t.v1) - ToV3(t.v0), ToV3(t.v2) - ToV3(t.v0));  // area weighted
        }
        const V3 c = (blo + bhi) * 0.5f;
        float r = 0;
        float minCos = 1.0f;
        float perimPerArea = 0.0f;  // the largest perimeter / area: a thin triangle is seen with snapping error
        bool sliver = false;        // a zero-area triangle has no normal and no screen facing: never culled
        const bool flat = Len(mean) <= 0.0f;
        const V3 axis = Norm(mean);
        for (std::uint32_t d = start[g]; d < start[g] + counts[g]; ++d) {
            const Triangle& t = tris[order[d]];
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) r = std::max(r, Len(ToV3(v) - c));
            const V3 n = Cross(ToV3(t.v1) - ToV3(t.v0), ToV3(t.v2) - ToV3(t.v0));
            const float twiceArea = Len(n);
            if (twiceArea > 0.0f) {
                minCos = std::min(minCos, Dot(Norm(n), axis));
                const float perimeter = Len(ToV3(t.v1) - ToV3(t.v0)) + Len(ToV3(t.v2) - ToV3(t.v1)) +
                                        Len(ToV3(t.v0) - ToV3(t.v2));
                perimPerArea = std::max(perimPerArea, 2.0f * perimeter / twiceArea);
            } else {
                sliver = true;
            }
        }
        // A small margin keeps the cone conservative against float rounding.
        const float half = std::acos(std::clamp(minCos, -1.0f, 1.0f)) + 2.0e-3f;
        p.sphere[0] = c.x; p.sphere[1] = c.y; p.sphere[2] = c.z; p.sphere[3] = r * 1.0001f + 1.0e-7f;
        p.cone[0] = axis.x; p.cone[1] = axis.y; p.cone[2] = axis.z;
        const bool usable = !flat && !sliver && half < 1.5f;
        p.cone[3] = usable ? std::cos(half) : -2.0f;
        p.sinA = usable ? std::sin(half) : 1.0f;
        p.perimPerArea = usable ? perimPerArea : 0.0f;
    }
    return m;
}

// ---- the scene on the GPU -------------------------------------------------------------------------------

GLuint MakeBuffer(GLenum target, std::size_t bytes, const void* data, GLenum usage = kDynamicCopy) {
    GLuint id = 0;
    gl.GenBuffers(1, &id);
    gl.BindBuffer(target, id);
    gl.BufferData(target, static_cast<GLsizeiptr>(std::max<std::size_t>(bytes, 4)), data, usage);
    return id;
}

GLuint MakeTexture(GLenum format, int w, int h, int levels) {
    GLuint id = 0;
    gl.GenTextures(1, &id);
    gl.BindTexture(kTexture2D, id);
    gl.TexStorage2D(kTexture2D, levels, format, w, h);
    gl.TexParameteri(kTexture2D, kMinFilter, static_cast<GLint>(levels > 1 ? kNearestMipNearest : kNearest));
    gl.TexParameteri(kTexture2D, kMagFilter, static_cast<GLint>(kNearest));
    gl.TexParameteri(kTexture2D, kWrapS, static_cast<GLint>(kClampToEdge));
    gl.TexParameteri(kTexture2D, kWrapT, static_cast<GLint>(kClampToEdge));
    return id;
}

GLuint MakeFbo(GLuint colour, int level, GLuint depth) {
    GLuint id = 0;
    gl.GenFramebuffers(1, &id);
    gl.BindFramebuffer(kFramebuffer, id);
    gl.FramebufferTexture2D(kFramebuffer, kColorAttachment0, kTexture2D, colour, level);
    if (depth != 0) gl.FramebufferTexture2D(kFramebuffer, kDepthAttachment, kTexture2D, depth, 0);
    if (gl.CheckFramebufferStatus(kFramebuffer) != kFramebufferComplete) Fail("framebuffer incomplete");
    return id;
}

/// One frame's camera, with everything the passes need.
struct CamState {
    Cam cam;
    M4 view{}, proj{}, vp{};
    std::array<std::array<float, 4>, 6> planes{};
    V3 fwd;
};

struct CullProg {
    GLuint id = 0;
    GLint cmdBase = -1, counterSlot = -1, view = -1, planes = -1, eye = -1, fwd = -1, proj = -1, bfMargin = -1;
};

struct Settings {
    int width = 1024, height = 1024, hizBase = 512, hizLevels = 4;
    V3 rig;
    float unit = 1.0f;
};

struct Scene {
    Settings s;
    MeshCpu mesh;
    std::uint32_t partCount = 0, triCount = 0;
    GLuint vao = 0, partsBuf = 0, partOfTriBuf = 0, countsBuf = 0, flagsBuf = 0;
    GLuint posBuf = 0;  // the vertex positions (shared with the binned VAO of the table arms)
    GLuint fbo = 0, colourTex = 0, depthTex = 0, idFbo = 0, idTex = 0, idDepthTex = 0, pyrTex = 0;
    GLuint progDraw = 0, progId = 0, progPyr = 0, progCount = 0;
    GLint drawMvp = -1, idMvp = -1, pyrLod = -1, pyrScale = -1;
    std::map<std::string, CullProg> cullProgs;

    void Create(MeshCpu&& m, const Settings& settings) {
        s = settings;
        mesh = std::move(m);
        partCount = static_cast<std::uint32_t>(mesh.parts.size());
        triCount = static_cast<std::uint32_t>(mesh.indices.size() / 3);
        gl.GenVertexArrays(1, &vao);
        gl.BindVertexArray(vao);
        posBuf = MakeBuffer(kArrayBuffer, mesh.positions.size() * 4, mesh.positions.data(), kStaticDraw);
        gl.VertexAttribPointer(0, 3, kFloat, 0, 12, nullptr);
        gl.EnableVertexAttribArray(0);
        MakeBuffer(kElementBuffer, mesh.indices.size() * 4, mesh.indices.data(), kStaticDraw);
        partsBuf = MakeBuffer(kStorageBuffer, mesh.parts.size() * sizeof(PartGpu), mesh.parts.data(), kStaticDraw);
        partOfTriBuf = MakeBuffer(kStorageBuffer, mesh.partOfTri.size() * 4, mesh.partOfTri.data(), kStaticDraw);
        countsBuf = MakeBuffer(kStorageBuffer, partCount * 4, nullptr);
        flagsBuf = MakeBuffer(kStorageBuffer, partCount * 4, nullptr);

        colourTex = MakeTexture(kRGBA8, s.width, s.height, 1);
        depthTex = MakeTexture(kDepth32F, s.width, s.height, 1);
        fbo = MakeFbo(colourTex, 0, depthTex);
        idTex = MakeTexture(kR32UI, s.width, s.height, 1);
        idDepthTex = MakeTexture(kDepth32F, s.width, s.height, 1);
        idFbo = MakeFbo(idTex, 0, idDepthTex);
        pyrTex = MakeTexture(kR32F, s.hizBase, s.hizBase, s.hizLevels);

        std::string err;
        const auto prog = [&err](std::initializer_list<std::pair<GLenum, std::string>> stages) {
            const GLuint id = MakeProgram(stages, err);
            if (id == 0) Fail(err);
            return id;
        };
        progDraw = prog({ { kVertexShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_VERT\n") },
                          { kFragmentShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_FRAG\n") } });
        progId = prog({ { kVertexShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_VERT\n") },
                        { kFragmentShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_FRAG\n#define ID_OUT\n") } });
        progPyr = prog({ { kComputeShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define PYR_COMP\n") } });
        progCount = prog({ { kComputeShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define COUNT_COMP\n") } });
        drawMvp = gl.GetUniformLocation(progDraw, "mvp");
        idMvp = gl.GetUniformLocation(progId, "mvp");
        pyrLod = gl.GetUniformLocation(progPyr, "srcLod");
        pyrScale = gl.GetUniformLocation(progPyr, "srcScale");
        gl.UseProgram(progPyr);
        gl.Uniform1i(gl.GetUniformLocation(progPyr, "src"), 0);
        gl.UseProgram(progCount);
        gl.Uniform1i(gl.GetUniformLocation(progCount, "ids"), 1);

        gl.Disable(0x0BE2);  // blend (raylib turns it on)
        gl.Enable(kDepthTest);
        gl.DepthFunc(kLess);
        gl.DepthMask(1);
        gl.Enable(kCullFaceCap);
        gl.CullFace(kBack);
        gl.FrontFace(kCcw);
        gl.ClearColor(0, 0, 0, 1);
        gl.BindBufferBase(kStorageBuffer, 0, partsBuf);
    }

    /// A variant of cull.comp, compiled once per set of defines.
    const CullProg& Cull(const std::string& defines) {
        auto it = cullProgs.find(defines);
        if (it != cullProgs.end()) return it->second;
        std::string err;
        CullProg p;
        p.id = MakeProgram({ { kComputeShader, WithDefines(nosp::x175sun::kSunCullShaderSource, defines) } }, err);
        if (p.id == 0) Fail(err + " (defines: " + defines + ")");
        gl.UseProgram(p.id);
        const auto loc = [&p](const char* name) { return gl.GetUniformLocation(p.id, name); };
        gl.Uniform1ui(loc("partCount"), partCount);
        gl.Uniform3f(loc("rig"), s.rig.x, s.rig.y, s.rig.z);
        gl.Uniform1f(loc("unit"), s.unit);
        gl.Uniform1i(loc("hiz"), 0);
        gl.Uniform2f(loc("hizSize"), static_cast<float>(s.hizBase), static_cast<float>(s.hizBase));
        gl.Uniform1i(loc("hizTop"), s.hizLevels - 1);
        p.cmdBase = loc("cmdBase"); p.counterSlot = loc("counterSlot"); p.view = loc("view");
        p.planes = loc("planes[0]"); p.eye = loc("eye"); p.fwd = loc("fwd"); p.proj = loc("proj");
        p.bfMargin = loc("bfMargin");
        return cullProgs.emplace(defines, p).first->second;
    }

    /// The rasterizer margin of the back-face test for this camera (see kSnapPx), from the target's focal length.
    [[nodiscard]] float Margin(const CamState& c) const {
        return BackfaceMargin(std::min(c.proj[0] * static_cast<float>(s.width), c.proj[5] * static_cast<float>(s.height)) * 0.5f);
    }

    [[nodiscard]] CamState MakeCam(Cam cam) const {
        const float dc = Len(cam.eye - mesh.centre);
        cam.nearZ = std::max(0.02f * mesh.radius, (dc - mesh.radius) * 0.95f);
        cam.farZ = (dc + mesh.radius) * 1.05f;
        CamState c;
        c.cam = cam;
        c.view = ViewMatrix(cam);
        c.proj = ProjMatrix(cam, static_cast<float>(s.width) / static_cast<float>(s.height));
        c.vp = Mul(c.proj, c.view);
        c.planes = FrustumPlanes(c.vp);
        c.fwd = Norm(cam.target - cam.eye);
        return c;
    }

    void BeginMainTarget() const {
        gl.BindFramebuffer(kFramebuffer, fbo);
        gl.Viewport(0, 0, s.width, s.height);
        gl.Clear(kColorBit | kDepthBit);
    }

    /// The whole mesh, one draw call.
    void DrawWhole(const CamState& c) const {
        gl.UseProgram(progDraw);
        gl.UniformMatrix4fv(drawMvp, 1, 0, c.vp.data());
        BeginMainTarget();
        gl.BindVertexArray(vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * triCount), kUnsignedInt, nullptr);
    }

    /// One indirect multi-draw of a command list; the count comes from the counter buffer on the GPU.
    void DrawList(const CamState& c, GLuint cmdBuf, std::uint32_t cmdBase, GLuint counterBuf, std::uint32_t slot) const {
        gl.UseProgram(progDraw);
        gl.UniformMatrix4fv(drawMvp, 1, 0, c.vp.data());
        BeginMainTarget();
        gl.BindVertexArray(vao);
        gl.BindBuffer(kIndirectBuffer, cmdBuf);
        gl.BindBuffer(kParameterBuffer, counterBuf);
        gl.MultiDrawElementsIndirectCount(kTriangles, kUnsignedInt, reinterpret_cast<const void*>(std::size_t{ 20 } * cmdBase),
                                          static_cast<GLintptr>(4) * slot, static_cast<GLsizei>(partCount), 0);
    }

    /// The depth pyramid of the main target's depth: level 0 is hizBase, each texel the farthest of the 2 x 2 below.
    /// One compute dispatch writes four levels; eight levels take a second, small dispatch.
    void BuildPyramid() const {
        gl.UseProgram(progPyr);
        gl.ActiveTexture(kTexture0);
        for (int pass = 0; pass * 4 < s.hizLevels; ++pass) {
            gl.BindTexture(kTexture2D, pass == 0 ? depthTex : pyrTex);
            gl.Uniform1i(pyrLod, pass == 0 ? 0 : 3);
            gl.Uniform1i(pyrScale, (pass == 0 && s.hizBase == s.width) ? 1 : 2);
            for (int l = 0; l < 4; ++l) gl.BindImageTexture(static_cast<GLuint>(l), pyrTex, pass * 4 + l, 0, 0, 0x88B9, kR32F);
            const GLuint groups = static_cast<GLuint>((s.hizBase >> (pass * 4)) / 8);
            gl.DispatchCompute(groups, groups, 1);
            gl.MemoryBarrier(kFetchBarrier | 0x20);
        }
    }

    /// The per-part pass: counter reset, one dispatch, the barrier before the draw reads the list.
    void RunCull(const CullProg& p, const CamState& c, GLuint cmdBuf, std::uint32_t cmdBase, GLuint counterBuf,
                 std::uint32_t slot) const {
        gl.BindBuffer(kStorageBuffer, counterBuf);
        gl.ClearBufferSubData(kStorageBuffer, kR32UI, static_cast<GLintptr>(4) * slot, 4, kRedInteger, kUnsignedInt, nullptr);
        gl.BindBufferBase(kStorageBuffer, 1, cmdBuf);
        gl.BindBufferBase(kStorageBuffer, 2, counterBuf);
        gl.UseProgram(p.id);
        gl.Uniform1ui(p.cmdBase, cmdBase);
        gl.Uniform1ui(p.counterSlot, slot);
        gl.UniformMatrix4fv(p.view, 1, 0, c.view.data());
        gl.Uniform4fv(p.planes, 6, c.planes[0].data());
        gl.Uniform3f(p.eye, c.cam.eye.x, c.cam.eye.y, c.cam.eye.z);
        gl.Uniform3f(p.fwd, c.fwd.x, c.fwd.y, c.fwd.z);
        gl.Uniform4f(p.proj, c.proj[0], c.proj[5], c.cam.nearZ, c.cam.farZ);
        gl.Uniform1f(p.bfMargin, Margin(c));
        gl.ActiveTexture(kTexture0);
        gl.BindTexture(kTexture2D, pyrTex);
        gl.DispatchCompute((partCount + 63) / 64, 1, 1);
        gl.MemoryBarrier(kStorageBarrier | kCommandBarrier);
    }

    /// Exact visibility of one pose: pixels per part of the whole mesh drawn with part ids (untimed, read back).
    void ExactCounts(const CamState& c, std::uint32_t* out) const {
        gl.UseProgram(progId);
        gl.UniformMatrix4fv(idMvp, 1, 0, c.vp.data());
        gl.BindFramebuffer(kFramebuffer, idFbo);
        gl.Viewport(0, 0, s.width, s.height);
        const GLuint zero[4] = { 0, 0, 0, 0 };
        gl.ClearBufferuiv(kColor, 0, zero);
        gl.Clear(kDepthBit);
        gl.BindBufferBase(kStorageBuffer, 0, partOfTriBuf);
        gl.BindVertexArray(vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * triCount), kUnsignedInt, nullptr);
        gl.BindBuffer(kStorageBuffer, countsBuf);
        gl.ClearBufferData(kStorageBuffer, kR32UI, kRedInteger, kUnsignedInt, nullptr);
        gl.BindBufferBase(kStorageBuffer, 0, countsBuf);
        gl.UseProgram(progCount);
        gl.ActiveTexture(kTexture0 + 1);
        gl.BindTexture(kTexture2D, idTex);
        gl.MemoryBarrier(kFramebufferBarrier | kFetchBarrier);
        gl.DispatchCompute(static_cast<GLuint>(s.width + 15) / 16, static_cast<GLuint>(s.height + 15) / 16, 1);
        gl.MemoryBarrier(kStorageBarrier | 0x200);
        gl.BindBuffer(kStorageBuffer, countsBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(partCount) * 4, out);
        gl.BindBufferBase(kStorageBuffer, 0, partsBuf);
        gl.ActiveTexture(kTexture0);
    }
};

std::string LiveDefines(int tests) {
    std::string d;
    if (tests & 1) d += "#define DO_FRUSTUM\n";
    if (tests & 2) d += "#define DO_BACKFACE\n";
    if (tests & 4) d += "#define DO_HIZ\n";
    return d.empty() ? "#define NO_TEST\n" : d;
}

// ---- arguments ------------------------------------------------------------------------------------------

struct Args {
    std::map<std::string, std::string> kv;
    std::vector<std::string> armSpecs;
    bool allowBattery = false;
    [[nodiscard]] bool Has(const std::string& k) const { return kv.count(k) != 0; }
    [[nodiscard]] std::string Str(const std::string& k) const {
        const auto it = kv.find(k);
        if (it == kv.end()) Fail("--" + k + " is required");
        return it->second;
    }
    [[nodiscard]] double Num(const std::string& k, double fallback) const {
        const auto it = kv.find(k);
        if (it == kv.end()) return fallback;
        char* end = nullptr;
        const double v = std::strtod(it->second.c_str(), &end);
        if (end == it->second.c_str() || *end != '\0') Fail("--" + k + " needs a number");
        return v;
    }
    [[nodiscard]] double Need(const std::string& k) const {
        if (!Has(k)) Fail("--" + k + " is required");
        return Num(k, 0);
    }
};

Args ParseArgs(int argc, char** argv) {
    static const std::set<std::string> known = {
        "mode", "mesh", "max-group", "poses", "rows", "rig", "unit", "out", "frames", "path-amp", "warmup",
        "repeats", "order-seed", "audit-stride", "warm-cycles", "width", "height", "hiz-base", "hiz-levels",
        "scene", "path", "arms", "frames", "repeats", "warmup", "frames", "order-seed", "out", "allow-battery",
        "meshes", "stats-out",
        "objects", "views", "kind", "ref-cam", "table", "count", "seed", "eyes", "inject-other-mesh" };
    Args a;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (arg.rfind("--", 0) != 0 || i + 1 >= argc) Fail("bad argument " + arg);
        const std::string key = arg.substr(2), value = argv[++i];
        if (key == "arm") { a.armSpecs.push_back(value); continue; }
        if (known.count(key) == 0) Fail("unknown argument " + arg);
        a.kv[key] = value;
    }
    return a;
}

V3 ParseV3(const std::string& s) {
    const auto p = Split(s, ',');
    if (p.size() != 3) Fail("expected X,Y,Z: " + s);
    return { std::strtof(p[0].c_str(), nullptr), std::strtof(p[1].c_str(), nullptr), std::strtof(p[2].c_str(), nullptr) };
}

Settings ReadSettings(const Args& a) {
    Settings s;
    s.width = static_cast<int>(a.Num("width", 1024));
    s.height = static_cast<int>(a.Num("height", 1024));
    s.hizBase = static_cast<int>(a.Num("hiz-base", 512));
    s.hizLevels = static_cast<int>(a.Num("hiz-levels", 4));
    if (s.width < 16 || s.height < 16 || s.width > 8192 || s.height > 8192) Fail("bad --width or --height");
    if (s.hizBase < 128 || (s.hizBase & (s.hizBase - 1)) != 0 || s.width != s.height ||
        (s.hizBase != s.width && s.hizBase * 2 != s.width)) {
        Fail("--hiz-base must be a power of two >= 128, the side of a square target or half of it");
    }
    if (s.hizLevels != 4 && s.hizLevels != 8) Fail("--hiz-levels must be 4 or 8 (one or two compute passes)");
    return s;
}

// ---- window ---------------------------------------------------------------------------------------------

struct Window {
    std::string renderer, version;
    Window(int w, int h) {
        SetTraceLogLevel(LOG_WARNING);
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(w, h, "nosp_x167_scene_visibility_caches");
        if (!IsWindowReady()) Fail("cannot open the hidden window");
        std::string err;
        if (!LoadGl(err)) Fail(err);
        renderer = reinterpret_cast<const char*>(gl.GetString(kRenderer));
        GLint major = 0, minor = 0;
        gl.GetIntegerv(kMajor, &major);
        gl.GetIntegerv(kMinor, &minor);
        version = std::to_string(major) + "." + std::to_string(minor);
        blocked = major < 4 || (major == 4 && minor < 3) || gl.MultiDrawElementsIndirectCount == nullptr;
    }
    ~Window() {
        if (IsWindowReady()) CloseWindow();
    }
    bool blocked = false;
};

// ---- self-check -----------------------------------------------------------------------------------------

void AddQuad(std::vector<Triangle>& tris, std::vector<std::uint32_t>& groupOf, std::uint32_t group, V3 c, V3 ax, V3 ay) {
    const auto v = [&](float sx, float sy) {
        const V3 p = c + ax * sx + ay * sy;
        return Vector3{ p.x, p.y, p.z };
    };
    tris.push_back(Triangle{ v(-1, -1), v(1, -1), v(1, 1) });
    tris.push_back(Triangle{ v(-1, -1), v(1, 1), v(-1, 1) });
    groupOf.insert(groupOf.end(), { group, group });
}

int RunSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "%s self-check FAILED: %s\n", kTag, what);
        }
    };

    // Cam math and cache keys (no GPU).
    Cam cam;
    cam.eye = { 0, 0, 5 }; cam.target = { 0, 0, 0 }; cam.up = { 0, 1, 0 }; cam.fovy = 45; cam.nearZ = 1; cam.farZ = 20;
    const auto planes = FrustumPlanes(Mul(ProjMatrix(cam), ViewMatrix(cam)));
    expect(FrustumPass(planes, { 0, 0, 0 }, 0.1f), "a point in front of the camera is inside the frustum");
    expect(!FrustumPass(planes, { 0, 0, 8 }, 0.1f), "a point behind the camera is outside");
    expect(!FrustumPass(planes, { 9, 0, 0 }, 0.5f), "a point far to the side is outside");
    expect(FrustumPass(planes, { 2.2f, 0, 0 }, 0.5f), "a sphere that crosses the side plane is kept");
    PartGpu facing{ { 0, 0, 0, 0.1f }, { 0, 0, 1, std::cos(0.2f) }, 0, 3, std::sin(0.2f), 0 };
    expect(!BackfaceCulled(facing, { 0, 0, 5 }, 0.0f), "a part facing the camera is not culled");
    expect(BackfaceCulled(facing, { 0, 0, -5 }, 0.0f), "a part facing away is culled");
    expect(!BackfaceCulled(facing, { 5, 0, -0.5f }, 0.0f), "a part seen almost edge-on is kept");
    PartGpu never = facing;
    never.cone[3] = -2.0f;
    expect(!BackfaceCulled(never, { 0, 0, -5 }, 0.0f), "a part with no usable cone is never culled");
    // The snapping margin (regression: a thin triangle 1.5 degrees past edge-on, 35 units away, flipped on the GPU
    // and hid a part with one pixel; the cone alone called it back-facing).
    const float margin = BackfaceMargin(1000.0f);
    PartGpu thin{ { 0, 0, 35.5f, 0.48f }, { 0.99966f, 0, 0.0262f, std::cos(0.002f) }, 0, 3, std::sin(0.002f), 4676.0f };
    expect(!BackfaceCulled(thin, { 0, 0, 0 }, margin), "a thin triangle seen edge-on is kept (snapping margin)");
    PartGpu fat{ { 0, 0, 35.5f, 0.48f }, { 0, 0, 1, std::cos(0.002f) }, 0, 3, std::sin(0.002f), 100.0f };
    expect(BackfaceCulled(fat, { 0, 0, 0 }, margin), "a part of normal triangles facing away is still culled");
    // A zero-area triangle has no normal and no screen facing: its part is never culled.
    std::vector<Triangle> degTris{ Triangle{ { 0, 0, 5 }, { 1, 0, 5 }, { 2, 0, 5 } } };
    const MeshCpu degMesh = BuildMesh(degTris, { 0 }, 1);
    expect(!BackfaceCulled(degMesh.parts[0], { 0, 0, -50 }, margin), "a part with a zero-area triangle is never culled");
    ZoneParams zp;
    // A small scene: a wall of 16 quads facing +z, 4 quads hidden behind it, one quad facing away, one off to the side.
    std::vector<Triangle> tris;
    std::vector<std::uint32_t> groupOf;
    std::uint32_t g = 0;
    for (int y = 0; y < 4; ++y)
        for (int x = 0; x < 4; ++x) AddQuad(tris, groupOf, g++, { -1.5f + x, -1.5f + y, 0 }, { 0.5f, 0, 0 }, { 0, 0.5f, 0 });
    const std::uint32_t hiddenFirst = g;
    for (int k = 0; k < 4; ++k) AddQuad(tris, groupOf, g++, { -0.6f + 0.4f * k, 0, -1.0f }, { 0.1f, 0, 0 }, { 0, 0.1f, 0 });
    const std::uint32_t awayPart = g;
    AddQuad(tris, groupOf, g++, { 0, 0, 1.0f }, { 0, 0.2f, 0 }, { 0.2f, 0, 0 });  // normal -z: faces away from +z cameras
    const std::uint32_t sidePart = g;
    AddQuad(tris, groupOf, g++, { 40, 0, 0 }, { 0.5f, 0, 0 }, { 0, 0.5f, 0 });

    Window win(256, 256);
    if (win.blocked) {
        std::fprintf(stderr, "%s BLOCKED: GL %s without the indirect count draw\n", kTag, win.version.c_str());
        return kExitBlocked;
    }
    Settings s;
    s.width = s.height = 256;
    s.hizBase = 128;
    s.hizLevels = 8;
    s.rig = { 0, 0, 0 };
    s.unit = 2.0f;
    Scene sc;
    sc.Create(BuildMesh(tris, groupOf, g), s);
    const std::uint32_t P = sc.partCount;
    expect(P == 22 && sc.triCount == 44, "the test scene has 22 parts and 44 triangles");

    const GLuint cmdBuf = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * P, nullptr);
    const GLuint counterBuf = MakeBuffer(kStorageBuffer, 4, nullptr);
    std::vector<std::uint32_t> counts(P), flags(P);
    int mismatches = 0, exactHides = 0;
    bool hiddenSeen = true, hiddenCulled = true, awayCulled = true, sideCulled = true;
    for (int k = 0; k < 24; ++k) {
        Cam c;
        c.target = { 0, 0, 0 };
        c.up = { 0, 1, 0 };
        c.eye = RotateAbout({ 0, 0.5f, 6.0f + 0.2f * static_cast<float>(k % 3) }, { 0, 0, 0 }, { 0, 1, 0 }, -30.0f + 2.5f * static_cast<float>(k));
        const CamState cs = sc.MakeCam(c);
        sc.ExactCounts(cs, counts.data());
        sc.DrawWhole(cs);
        sc.BuildPyramid();
        gl.BindBufferBase(kStorageBuffer, 7, sc.flagsBuf);
        sc.RunCull(sc.Cull("#define OUT_FLAGS\n"), cs, cmdBuf, 0, counterBuf, 0);
        gl.BindBuffer(kStorageBuffer, sc.flagsBuf);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(P) * 4, flags.data());
        for (std::uint32_t i = 0; i < P; ++i) {
            const PartGpu& p = sc.mesh.parts[i];
            const bool f = FrustumPass(cs.planes, { p.sphere[0], p.sphere[1], p.sphere[2] }, p.sphere[3]);
            const bool b = !BackfaceCulled(p, c.eye, sc.Margin(cs));
            if (((flags[i] & 1u) != 0) != f || ((flags[i] & 2u) != 0) != b) ++mismatches;
            if (counts[i] != 0 && flags[i] != 7u) ++exactHides;
        }
        for (std::uint32_t i = hiddenFirst; i < hiddenFirst + 4; ++i) {
            hiddenSeen = hiddenSeen && counts[i] == 0;
            hiddenCulled = hiddenCulled && (flags[i] & 4u) == 0;
        }
        awayCulled = awayCulled && (flags[awayPart] & 2u) == 0 && counts[awayPart] == 0;
        sideCulled = sideCulled && (flags[sidePart] & 1u) == 0;
    }
    expect(mismatches == 0, "the GPU frustum and back-face tests equal the CPU tests on every part and camera");
    expect(exactHides == 0, "no exact test hides a part that has pixels");
    expect(hiddenSeen, "the parts behind the wall have no pixels");
    expect(hiddenCulled, "the depth pyramid hides the parts behind the wall");
    expect(awayCulled, "the part facing away fails the back-face test and has no pixels");
    expect(sideCulled, "the part off to the side fails the frustum test");


    if (failures == 0) std::fprintf(stderr, "%s self-check ok (%s, GL %s)\n", kTag, win.renderer.c_str(), win.version.c_str());
    return failures == 0 ? 0 : 2;
}

// ---- scene mode (idea 166, steps 2 and 3): many instances from a scene text file ----------------------------
//
// Scene file (written by scripts/scene_text.py from the layout JSON): "mesh K PATH" lines (nine meshes) and
// "obj K m00..m33 wminx wminy wminz wmaxx wmaxy wmaxz" lines (mesh index, the 4 x 4 transform row-major, the world
// box). Path file: one line per frame "ex ey ez fx fy fz". Arms: draw_all (every object, one draw per object with a
// model matrix) and obj_frustum (each object's world box against the six planes on the CPU, kept objects drawn).

struct SceneGeom {
    GLuint vao = 0, vbo = 0, ebo = 0;
    std::uint32_t tris = 0;
};

struct SceneObject {
    std::uint32_t geom = 0;
    M4 model{};                       // column-major, as GL reads it
    std::array<float, 3> lo{}, hi{};  // world box
    std::uint32_t tris = 0;
};

struct SceneDesc {
    std::vector<std::string> meshPaths;
    std::vector<SceneObject> objects;
};

SceneDesc ReadSceneFile(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot read scene file " + path);
    SceneDesc d;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        std::string tag;
        if (!(ss >> tag) || tag[0] == '#') continue;
        if (tag == "mesh") {
            std::size_t k = 0;
            std::string p;
            if (!(ss >> k >> p)) Fail("bad mesh line: " + line);
            if (d.meshPaths.size() <= k) d.meshPaths.resize(k + 1);
            d.meshPaths[k] = p;
        } else if (tag == "obj") {
            SceneObject o;
            float t[16], b[6];
            if (!(ss >> o.geom)) Fail("bad obj line: " + line);
            for (float& v : t) if (!(ss >> v)) Fail("bad obj transform: " + line);
            for (float& v : b) if (!(ss >> v)) Fail("bad obj box: " + line);
            for (int r = 0; r < 4; ++r)
                for (int c = 0; c < 4; ++c) o.model[c * 4 + r] = t[r * 4 + c];  // row-major file -> column-major GL
            o.lo = { b[0], b[1], b[2] };
            o.hi = { b[3], b[4], b[5] };
            d.objects.push_back(o);
        } else {
            Fail("unknown scene line: " + tag);
        }
    }
    if (d.objects.empty()) Fail("scene has no objects: " + path);
    return d;
}

std::vector<std::array<float, 6>> ReadScenePath(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot read path file " + path);
    std::vector<std::array<float, 6>> out;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        std::array<float, 6> f{};
        if (!(ss >> f[0] >> f[1] >> f[2] >> f[3] >> f[4] >> f[5])) continue;
        out.push_back(f);
    }
    if (out.empty()) Fail("path has no frames: " + path);
    return out;
}

/// Uploads one geometry (welded positions and indices, as Scene::Create does).
SceneGeom UploadGeom(const std::vector<Triangle>& tris) {
    const std::vector<std::uint32_t> zeros(tris.size(), 0u);
    const MeshCpu m = BuildMesh(tris, zeros, 1);
    SceneGeom g;
    g.tris = static_cast<std::uint32_t>(m.indices.size() / 3);
    gl.GenVertexArrays(1, &g.vao);
    gl.BindVertexArray(g.vao);
    g.vbo = MakeBuffer(kArrayBuffer, m.positions.size() * 4, m.positions.data(), kStaticDraw);
    gl.VertexAttribPointer(0, 3, kFloat, 0, 12, nullptr);
    gl.EnableVertexAttribArray(0);
    g.ebo = MakeBuffer(kElementBuffer, m.indices.size() * 4, m.indices.data(), kStaticDraw);
    gl.BindVertexArray(0);
    return g;
}

/// Six planes of the view-projection matrix, inside where dot(n, p) + w >= 0 (the tool's FrustumPlanes).
using Planes = std::array<std::array<float, 4>, 6>;

/// The box's most-inside corner (the positive vertex) against each plane. Conservative: a box that meets the frustum
/// is never dropped.
bool BoxMeetsFrustum(const Planes& pl, const std::array<float, 3>& lo, const std::array<float, 3>& hi) {
    for (const auto& p : pl) {
        const float x = p[0] >= 0 ? hi[0] : lo[0];
        const float y = p[1] >= 0 ? hi[1] : lo[1];
        const float z = p[2] >= 0 ? hi[2] : lo[2];
        if (p[0] * x + p[1] * y + p[2] * z + p[3] < 0.0f) return false;
    }
    return true;
}

/// Independent reference for the selfcheck: a box is dropped when all eight of its corners are outside one plane.
bool ReferenceMeetsFrustum(const Planes& pl, const std::array<float, 3>& lo, const std::array<float, 3>& hi) {
    for (const auto& p : pl) {
        int outside = 0;
        for (int corner = 0; corner < 8; ++corner) {
            const float x = (corner & 1) ? hi[0] : lo[0];
            const float y = (corner & 2) ? hi[1] : lo[1];
            const float z = (corner & 4) ? hi[2] : lo[2];
            if (p[0] * x + p[1] * y + p[2] * z + p[3] < 0.0f) ++outside;
        }
        if (outside == 8) return false;
    }
    return true;
}

struct SceneRig {
    std::vector<SceneGeom> geoms;
    std::vector<SceneObject> objects;
    GLuint prog = 0, fbo = 0, colour = 0, depth = 0;
    GLint mvp = -1;
    int width = 1024, height = 1024;
    std::uint32_t allTris = 0;

    void Init(const SceneDesc& d, int w, int h) {
        width = w;
        height = h;
        std::string err;
        prog = MakeProgram({ { kVertexShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_VERT\n") },
                             { kFragmentShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_FRAG\n") } }, err);
        if (prog == 0) Fail(err);
        mvp = gl.GetUniformLocation(prog, "mvp");
        colour = MakeTexture(kRGBA8, w, h, 1);
        depth = MakeTexture(kDepth32F, w, h, 1);
        fbo = MakeFbo(colour, 0, depth);
        gl.Disable(0x0BE2);
        gl.Enable(kDepthTest);
        gl.DepthFunc(kLess);
        gl.DepthMask(1);
        gl.Enable(kCullFaceCap);
        gl.CullFace(kBack);
        gl.FrontFace(kCcw);
        gl.ClearColor(0, 0, 0, 1);
        objects = d.objects;
        for (const std::string& p : d.meshPaths) {
            const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(p);
            if (!loaded.ok || loaded.mesh.Empty()) Fail("mesh has no usable triangles: " + p);
            geoms.push_back(UploadGeom(loaded.mesh.triangles));
        }
        for (SceneObject& o : objects) {
            if (o.geom >= geoms.size()) Fail("object names a mesh that is not in the scene file");
            o.tris = geoms[o.geom].tris;
            allTris += o.tris;
        }
    }

    /// View-projection of one path frame: eye, view direction, 45 degrees, near 0.1 and far 4000.
    static M4 ViewProj(const std::array<float, 6>& f, int w, int h, Planes& planes) {
        Cam cam;
        cam.eye = { f[0], f[1], f[2] };
        cam.target = cam.eye + V3{ f[3], f[4], f[5] };
        cam.up = { 0, 1, 0 };
        cam.nearZ = 0.1f;
        cam.farZ = 4000.0f;
        const M4 vp = Mul(ProjMatrix(cam, static_cast<float>(w) / static_cast<float>(h)), ViewMatrix(cam));
        planes = FrustumPlanes(vp);
        return vp;
    }

    void BeginFrame() const {
        gl.BindFramebuffer(kFramebuffer, fbo);
        gl.Viewport(0, 0, width, height);
        gl.Clear(kColorBit | kDepthBit);
        gl.UseProgram(prog);
    }

    /// Draws the listed objects; returns the triangles drawn.
    std::uint64_t Draw(const M4& vp, const std::vector<std::uint32_t>& kept) const {
        std::uint64_t tris = 0;
        for (const std::uint32_t id : kept) {
            const SceneObject& o = objects[id];
            const M4 m = Mul(vp, o.model);
            gl.UniformMatrix4fv(mvp, 1, 0, m.data());
            gl.BindVertexArray(geoms[o.geom].vao);
            gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * o.tris), kUnsignedInt, nullptr);
            tris += o.tris;
        }
        return tris;
    }
};

/// The kept list of one frame for an arm. draw_all keeps everything; obj_frustum tests each box on the CPU.
void DecideKept(const SceneRig& r, const std::string& arm, const Planes& pl, std::vector<std::uint32_t>& kept) {
    kept.clear();
    if (arm == "draw_all") {
        for (std::uint32_t i = 0; i < r.objects.size(); ++i) kept.push_back(i);
        return;
    }
    for (std::uint32_t i = 0; i < r.objects.size(); ++i) {
        if (BoxMeetsFrustum(pl, r.objects[i].lo, r.objects[i].hi)) kept.push_back(i);
    }
}

/// Selfcheck of the scene mode. (1) One object at the origin with the identity draws the same primitives as the tool's
/// whole-mesh arm (GL_PRIMITIVES_GENERATED of both draws). (2) On 200 seeded random poses the frustum kept set equals the
/// independent reference, and no box with a sampled point inside the frustum is dropped.
int RunSceneSelfCheck() {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "%s scene self-check FAILED: %s\n", kTag, what);
        }
    };
    std::vector<Triangle> tris;
    std::vector<std::uint32_t> groupOf;
    AddQuad(tris, groupOf, 0, V3{ 0, 0, 0 }, V3{ 1, 0, 0 }, V3{ 0, 1, 0 });
    AddQuad(tris, groupOf, 0, V3{ 0, 0, 0.5f }, V3{ 1, 0, 0 }, V3{ 0, 0, 1 });
    AddQuad(tris, groupOf, 0, V3{ 0.5f, 0.5f, 0 }, V3{ 0, 0, 1 }, V3{ 0, 1, 0 });

    Settings settings;
    settings.width = 512;
    settings.height = 512;
    Scene whole;
    whole.Create(BuildMesh(tris, groupOf, 1), settings);
    SceneRig rig;
    rig.Init(SceneDesc{ {}, {} }, 512, 512);
    rig.geoms.push_back(UploadGeom(tris));
    SceneObject one;
    one.geom = 0;
    one.model = M4{ 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1 };
    one.tris = rig.geoms[0].tris;
    rig.objects.push_back(one);
    rig.allTris = one.tris;

    Cam cam;
    cam.eye = { 0.4f, 0.3f, 2.5f };
    cam.target = { 0.3f, 0.3f, 0.0f };
    cam.up = { 0, 1, 0 };
    cam.nearZ = 0.1f;
    cam.farZ = 100.0f;
    const M4 vp = Mul(ProjMatrix(cam, 1.0f), ViewMatrix(cam));
    GLuint q = 0;
    gl.GenQueries(1, &q);
    const auto primitives = [&q](const std::function<void()>& draw) {
        gl.BeginQuery(0x8C87, q);  // GL_PRIMITIVES_GENERATED
        draw();
        gl.EndQuery(0x8C87);
        std::uint64_t n = 0;
        gl.GetQueryObjectui64v(q, kQueryResult, &n);
        return n;
    };
    const std::uint64_t wholeN = primitives([&]() { whole.BeginMainTarget(); whole.DrawWhole(whole.MakeCam(cam)); });
    const std::uint64_t sceneN = primitives([&]() { rig.BeginFrame(); rig.Draw(vp, { 0 }); });
    std::fprintf(stderr, "%s one object: whole-mesh arm %llu primitives, scene arm %llu (triangles %u)\n", kTag,
                 static_cast<unsigned long long>(wholeN), static_cast<unsigned long long>(sceneN), rig.allTris);
    expect(wholeN == sceneN, "one-object primitive counts differ from the whole-mesh arm");
    expect(rig.allTris == whole.triCount, "triangle count of the scene object differs from the whole mesh");

    // Frustum against the reference on 200 seeded random poses (the stream is a counter hash: the same every run).
    std::uint64_t counter = 0;
    const auto unit = [&counter]() {
        std::uint64_t z = (counter++) * 0x9E3779B97F4A7C15ull + 0x2545F4914F6CDD1Dull;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return static_cast<float>(static_cast<double>((z ^ (z >> 31)) >> 11) / 9007199254740992.0);
    };
    std::vector<std::array<float, 3>> los, his;
    for (int i = 0; i < 40; ++i) {
        const std::array<float, 3> c{ 40 * unit() - 20, 3 * unit(), 40 * unit() - 20 };
        const std::array<float, 3> h{ 0.25f + 2 * unit(), 0.25f + 2 * unit(), 0.25f + 2 * unit() };
        los.push_back({ c[0] - h[0], c[1] - h[1], c[2] - h[2] });
        his.push_back({ c[0] + h[0], c[1] + h[1], c[2] + h[2] });
    }
    std::uint64_t kept = 0, differences = 0, wrongDrops = 0, meets_n = 0;
    for (int pose = 0; pose < 200; ++pose) {
        Cam pc;
        pc.eye = { 30 * unit() - 15, 4 * unit(), 30 * unit() - 15 };
        pc.target = pc.eye + V3{ unit() - 0.5f, unit() - 0.5f, unit() - 0.5f };
        pc.up = { 0, 1, 0 };
        pc.fovy = 30 + 60 * unit();
        pc.nearZ = 0.1f;
        pc.farZ = 200.0f;
        const Planes ppl = FrustumPlanes(Mul(ProjMatrix(pc, 1.0f), ViewMatrix(pc)));
        for (std::size_t i = 0; i < los.size(); ++i) {
            const bool mine = BoxMeetsFrustum(ppl, los[i], his[i]);
            const bool ref = ReferenceMeetsFrustum(ppl, los[i], his[i]);
            differences += mine != ref;
            kept += mine;
            bool meets = false;
            for (int s = 0; s < 64 && !meets; ++s) {
                const float x = los[i][0] + (his[i][0] - los[i][0]) * unit();
                const float y = los[i][1] + (his[i][1] - los[i][1]) * unit();
                const float z = los[i][2] + (his[i][2] - los[i][2]) * unit();
                bool inside = true;
                for (const auto& p : ppl) inside = inside && (p[0] * x + p[1] * y + p[2] * z + p[3] >= 0.0f);
                meets = inside;
            }
            meets_n += meets;
            wrongDrops += (meets && !mine);
        }
    }
    std::fprintf(stderr, "%s frustum: 200 poses x 40 boxes, kept %llu, differences from the reference %llu, "
                         "boxes with an inside sample dropped %llu (boxes with an inside sample %llu)\n", kTag,
                 static_cast<unsigned long long>(kept), static_cast<unsigned long long>(differences),
                 static_cast<unsigned long long>(wrongDrops), static_cast<unsigned long long>(meets_n));
    expect(differences == 0, "frustum kept set differs from the reference");
    expect(wrongDrops == 0, "a box that meets the frustum was dropped");
    gl.DeleteQueries(1, &q);
    if (failures == 0) std::fprintf(stderr, "%s scene self-check ok\n", kTag);
    return failures == 0 ? 0 : 1;
}

// ---- idea 168 (steps 2 and 3): stored tables and the object-frame key ------------------------------------------
//
// A stored table is idea 132's 288-key answer table of one mesh and seed (answers, 1 = draw the group), exported by
// scripts/table_export.py. File: int32 magic, int32 K (288), int32 G (groups), uint8 rows[K * G], uint8 constant[G].
// Key (idea 73's cell_band, as idea 132 serves it): cube cell of the direction (idea 65's cell_index with 4 x 4 cells
// per face) * 3 + band, band = [0, 1, 2, 2, 2, 2][shell]. The direction is the eye in the mesh frame minus the rig
// centre; the shell is the view's distance in units of R: the nearest of the scales 0.4, 0.6, 1, 2, 4, 8 on a LINEAR
// scale, ties to the lower shell (idea 132's export rule: argmin of |d - scale|). Beyond 8 R the shell is 5 (band 2).

constexpr std::int32_t kTableMagic = 0x38363154;  // "T168" as little-endian int32
constexpr int kCellsPerSide = 4;
constexpr int kShells = 6;
constexpr int kBands = 3;
constexpr int kBandOfShell[kShells] = { 0, 1, 2, 2, 2, 2 };
constexpr double kShellScale[kShells] = { 0.4, 0.6, 1.0, 2.0, 4.0, 8.0 };

struct StoredTable {
    std::uint32_t keys = 0;
    std::uint32_t groups = 0;
    std::vector<std::uint8_t> rows;      ///< keys x groups, row-major, 1 = draw the group
    std::vector<std::uint8_t> constant;  ///< groups: the any-view-keeps row (not used by a key of the table)
};

StoredTable ReadStoredTable(const std::string& path) {
    const std::vector<char> raw = ReadBytes(path);
    if (raw.size() < 12) Fail("stored table too short: " + path);
    std::int32_t head[3] = { 0, 0, 0 };
    std::memcpy(head, raw.data(), 12);
    if (head[0] != kTableMagic) Fail("not a stored table (bad magic): " + path);
    if (head[1] < 1 || head[2] < 1) Fail("stored table without keys or groups: " + path);
    StoredTable t;
    t.keys = static_cast<std::uint32_t>(head[1]);
    t.groups = static_cast<std::uint32_t>(head[2]);
    const std::size_t rowBytes = std::size_t{ t.keys } * t.groups;
    if (raw.size() != 12 + rowBytes + t.groups) Fail("stored table size does not match its header: " + path);
    t.rows.resize(rowBytes);
    t.constant.resize(t.groups);
    std::memcpy(t.rows.data(), raw.data() + 12, rowBytes);
    std::memcpy(t.constant.data(), raw.data() + 12 + rowBytes, t.groups);
    for (const std::uint8_t v : t.rows) if (v > 1) Fail("stored table rows must be 0 or 1: " + path);
    for (const std::uint8_t v : t.constant) if (v > 1) Fail("stored table constant must be 0 or 1: " + path);
    return t;
}

/// Idea 65's cell_index (4 x 4 per face) of one direction, in double and in numpy's order of operations.
int TableCell(double x, double y, double z) {
    const double c[3] = { x, y, z };
    int axis = 0;
    for (int i = 1; i < 3; ++i) if (std::fabs(c[i]) > std::fabs(c[axis])) axis = i;  // first of equal maxima
    const int negative = c[axis] < 0.0 ? 1 : 0;
    const double dominant = std::fabs(c[axis]);
    const auto side = [&](int k) {
        const int v = static_cast<int>(std::floor((c[k] / dominant + 1.0) * 0.5 * kCellsPerSide));
        return std::clamp(v, 0, kCellsPerSide - 1);
    };
    const int u = side((axis + 1) % 3), v = side((axis + 2) % 3);
    return (axis * 2 + negative) * kCellsPerSide * kCellsPerSide + u * kCellsPerSide + v;
}

/// The shell (0..5) of a distance in units of R: the nearest scale on a linear scale, the first of equal gaps (as numpy's
/// argmin in idea 132's export). Breakpoints are the midpoints of neighbouring scales: 0.5, 0.8, 1.5, 3, 6 R.
int TableShellOfRatio(double ratio) {
    if (!(ratio >= 0.0) || !std::isfinite(ratio)) Fail("distance ratio must be a finite number >= 0");
    int best = 0;
    double bestGap = std::fabs(ratio - kShellScale[0]);
    for (int s = 1; s < kShells; ++s) {
        const double gap = std::fabs(ratio - kShellScale[s]);
        if (gap < bestGap) { best = s; bestGap = gap; }
    }
    return best;
}

/// Lookups whose distance lies beyond the last scale (8 R): they are served by the outermost band (counted, reported).
std::uint64_t gRowsBeyondLastBand = 0;

/// The table key of a view: cell x 3 + band of its shell.
std::uint32_t TableKey(double x, double y, double z, int shell) {
    if (shell < 0 || shell >= kShells) Fail("shell must be 0..5");
    return static_cast<std::uint32_t>(TableCell(x, y, z) * kBands + kBandOfShell[shell]);
}

/// The row a key serves. A key outside the table is an error, never a silent fallback.
const std::uint8_t* TableRow(const StoredTable& t, std::uint32_t key) {
    if (key >= t.keys) Fail("table key outside the table");
    return t.rows.data() + std::size_t{ key } * t.groups;
}

/// Writes the selfcheck outputs for a list of views: PREFIX_keys.txt (one key per line), PREFIX_rows.bin (views x G
/// uint8, the rows as the tool reads them) and PREFIX_parts.txt (per view, the drawn group ids, space separated).
void WriteTableOutputs(const std::string& prefix, const StoredTable& t, const std::vector<std::uint32_t>& keys) {
    std::string keyText, partText;
    std::vector<std::uint8_t> rowBytes;
    rowBytes.reserve(keys.size() * t.groups);
    for (const std::uint32_t k : keys) {
        keyText += std::to_string(k) + "\n";
        const std::uint8_t* row = TableRow(t, k);
        rowBytes.insert(rowBytes.end(), row, row + t.groups);
        for (std::uint32_t g = 0; g < t.groups; ++g) if (row[g] != 0) partText += std::to_string(g) + " ";
        partText += "\n";
    }
    WriteBytes(prefix + "_keys.txt", keyText.data(), keyText.size());
    WriteBytes(prefix + "_rows.bin", rowBytes.data(), rowBytes.size());
    WriteBytes(prefix + "_parts.txt", partText.data(), partText.size());
}

/// A view of a views CSV: the direction in the mesh frame (not normalised), the view's shell 0..5.
struct TableView {
    double x = 0, y = 0, z = 0;
    int shell = 0;
};

std::vector<TableView> ReadTableViews(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot read views " + path);
    std::vector<TableView> out;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        TableView v;
        if (!(ss >> v.x >> v.y >> v.z >> v.shell)) continue;
        out.push_back(v);
    }
    if (out.empty()) Fail("views file has no lines: " + path);
    return out;
}

/// --mode table_selfcheck --table FILE --views CSV --out PREFIX. Writes the rows the tool looks up for each view, and
/// checks the built-in key rules: the distance bands (0.2 to 60 R), the face rule and the table's 288 keys.
int RunTableSelfCheck(const Args& a) {
    int failures = 0;
    const auto expect = [&failures](bool ok, const char* what) {
        if (!ok) {
            ++failures;
            std::fprintf(stderr, "%s table self-check FAILED: %s\n", kTag, what);
        }
    };
    const auto bandOfRatio = [](double r) { return kBandOfShell[TableShellOfRatio(r)]; };
    expect(bandOfRatio(0.2) == 0 && bandOfRatio(0.4) == 0, "0.2 R and 0.4 R are band 0");
    expect(bandOfRatio(0.6) == 1, "0.6 R is band 1");
    expect(bandOfRatio(1.0) == 2 && bandOfRatio(2.0) == 2 && bandOfRatio(8.0) == 2, "1, 2 and 8 R are band 2");
    expect(bandOfRatio(20.0) == 2 && bandOfRatio(60.0) == 2, "20 R and 60 R are band 2");
    // The breakpoints of idea 132's rule (linear midpoints): band 0 up to 0.5 R, band 1 up to 0.8 R, band 2 from there.
    expect(bandOfRatio(0.49) == 0 && bandOfRatio(0.51) == 1, "the band 0 / band 1 breakpoint is 0.5 R");
    expect(bandOfRatio(0.79) == 1 && bandOfRatio(0.81) == 2, "the band 1 / band 2 breakpoint is 0.8 R");
    expect(bandOfRatio(0.3) == 0 && bandOfRatio(0.7) == 1 && bandOfRatio(1.2) == 2 && bandOfRatio(5.0) == 2,
           "a few more distances: 0.3 R band 0, 0.7 R band 1, 1.2 R and 5 R band 2");
    // 100,000 seeded distances (0.001 to 100 R) against the argmin reference, away from the breakpoints (ties there are
    // float-dependent in both forms and are not counted). Distances beyond 8 R count as lookups beyond the last band.
    std::uint64_t rulesDiffer = 0, beyond = 0;
    std::uint32_t seed = 12345u;
    const double centre[kShells] = { 0.4, 0.6, 1.0, 2.0, 4.0, 8.0 };
    for (int i = 0; i < 100000; ++i) {
        seed = seed * 1664525u + 1013904223u;
        const double r = 0.001 + 99.999 * (static_cast<double>(seed >> 8) / 16777216.0);
        if (std::fabs(r - 0.5) < 1e-9 || std::fabs(r - 0.8) < 1e-9) continue;
        int ref = 0;
        for (int s = 1; s < kShells; ++s) if (std::fabs(r - centre[s]) < std::fabs(r - centre[ref])) ref = s;
        if (kBandOfShell[ref] != bandOfRatio(r)) ++rulesDiffer;
        if (r > 8.0) ++beyond;
    }
    expect(rulesDiffer == 0, "the band of 100,000 seeded distances equals the argmin reference of idea 132");
    std::printf("%s distance rule: 100000 seeded distances, %llu differing bands, %llu beyond 8 R\n", kTag,
                static_cast<unsigned long long>(rulesDiffer), static_cast<unsigned long long>(beyond));
    // Face rule: a tie between two axes goes to the first axis (x); the sign picks the face of that axis.
    expect(TableCell(1.0, 1.0, 0.0) / 16 == 0, "a tie between x and y goes to x");
    expect(TableCell(0.0, 0.0, 1.0) / 16 == 4 && TableCell(0.0, 0.0, -1.0) / 16 == 5, "z faces: +z is 4, -z is 5");

    const StoredTable t = ReadStoredTable(a.Str("table"));
    expect(t.keys == 288, "a stored table of idea 132 has 288 keys");
    const std::vector<TableView> views = ReadTableViews(a.Str("views"));
    std::vector<std::uint32_t> keys;
    keys.reserve(views.size());
    for (const TableView& v : views) keys.push_back(TableKey(v.x, v.y, v.z, v.shell));
    for (const std::uint32_t k : keys) expect(k < t.keys, "a view key is inside the table");
    WriteTableOutputs(a.Str("out"), t, keys);
    std::printf("%s table self-check: keys %u, groups %u, views %zu, failures %d\n", kTag, t.keys, t.groups, views.size(),
                failures);
    return failures == 0 ? 0 : 1;
}

/// The key of an eye given in the mesh frame relative to the rig centre: its direction (cube cell) and its distance in
/// units of R (shell, then band). A distance of zero is an error (a camera cannot sit on the rig centre).
std::uint32_t EyeKey(const double rel[3], double unit) {
    const double dist = std::sqrt(rel[0] * rel[0] + rel[1] * rel[1] + rel[2] * rel[2]);
    if (dist / unit > kShellScale[kShells - 1]) ++gRowsBeyondLastBand;
    return TableKey(rel[0], rel[1], rel[2], TableShellOfRatio(dist / unit));
}

// ---- idea 167 (steps b and c): per-object part decisions in a scene -------------------------------------------
//
// An object is a rigid copy of one mesh: model = [R t], R a rotation about the up axis (the layout's yaw). Its part
// decision uses the camera in the OBJECT's frame:
//   eye_o = R^T (eye - t),  target_o = R^T (target - t),  up_o = R^T up.
// The mesh's parts and index buffers are shared by its copies (read only). The table arms keep no state per object.

/// A rigid transform of an object: a world point is R p + t of its object point p.
struct Affine {
    float r[3][3]{};
    V3 t{};
};

Affine AffineYaw(float radians, V3 t) {
    Affine a;
    const float c = std::cos(radians), s = std::sin(radians);
    a.r[0][0] = c;  a.r[0][1] = 0; a.r[0][2] = s;
    a.r[1][0] = 0;  a.r[1][1] = 1; a.r[1][2] = 0;
    a.r[2][0] = -s; a.r[2][1] = 0; a.r[2][2] = c;
    a.t = t;
    return a;
}

/// From a column-major model matrix (the scene file's storage, as ReadSceneFile keeps it).
Affine AffineFromModel(const M4& m) {
    Affine a;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) a.r[i][j] = m[static_cast<std::size_t>(j * 4 + i)];
    a.t = { m[12], m[13], m[14] };
    return a;
}

/// The column-major model matrix of a transform, as the draw reads it.
M4 ModelOf(const Affine& a) {
    M4 m{};
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) m[static_cast<std::size_t>(j * 4 + i)] = a.r[i][j];
    m[12] = a.t.x;
    m[13] = a.t.y;
    m[14] = a.t.z;
    m[15] = 1.0f;
    return m;
}

/// A world point to the object's frame: R^T (p - t).
V3 ToObjectPoint(const Affine& a, V3 p) {
    const V3 d = p - a.t;
    return { a.r[0][0] * d.x + a.r[1][0] * d.y + a.r[2][0] * d.z,
             a.r[0][1] * d.x + a.r[1][1] * d.y + a.r[2][1] * d.z,
             a.r[0][2] * d.x + a.r[1][2] * d.y + a.r[2][2] * d.z };
}

/// An object-frame point to the world: R p + t.
V3 ToWorldPoint(const Affine& a, V3 p) {
    return { a.r[0][0] * p.x + a.r[0][1] * p.y + a.r[0][2] * p.z + a.t.x,
             a.r[1][0] * p.x + a.r[1][1] * p.y + a.r[1][2] * p.z + a.t.y,
             a.r[2][0] * p.x + a.r[2][1] * p.y + a.r[2][2] * p.z + a.t.z };
}

/// A world direction to the object's frame: R^T v.
V3 ToObjectDir(const Affine& a, V3 v) {
    return { a.r[0][0] * v.x + a.r[1][0] * v.y + a.r[2][0] * v.z,
             a.r[0][1] * v.x + a.r[1][1] * v.y + a.r[2][1] * v.z,
             a.r[0][2] * v.x + a.r[1][2] * v.y + a.r[2][2] * v.z };
}

/// The world camera of the object-frame pose: the camera that sees the object's copy exactly as the mesh's own camera
/// sees the mesh (used by the selfcheck to build the world path of a moved object).
Cam WorldCamOf(const Affine& a, const Cam& objectCam) {
    Cam w = objectCam;
    w.eye = ToWorldPoint(a, objectCam.eye);
    w.target = ToWorldPoint(a, objectCam.target);
    w.up = { a.r[0][0] * objectCam.up.x + a.r[0][1] * objectCam.up.y + a.r[0][2] * objectCam.up.z,
             a.r[1][0] * objectCam.up.x + a.r[1][1] * objectCam.up.y + a.r[1][2] * objectCam.up.z,
             a.r[2][0] * objectCam.up.x + a.r[2][1] * objectCam.up.y + a.r[2][2] * objectCam.up.z };
    return w;
}

/// The object-frame camera of a world camera: the inverse of the object's transform applied to eye, target and up.
Cam ObjectCamOf(const Affine& a, const Cam& world) {
    Cam c = world;
    c.eye = ToObjectPoint(a, world.eye);
    c.target = ToObjectPoint(a, world.target);
    c.up = ToObjectDir(a, world.up);
    return c;
}

/// The world view-projection (45 degrees, near 0.1, far 4000 as the harness draws). Only the draw uses it.
M4 WorldVp(Cam cam, int w, int h) {
    cam.nearZ = 0.1f;
    cam.farZ = 4000.0f;
    return Mul(ProjMatrix(cam, static_cast<float>(w) / static_cast<float>(h)), ViewMatrix(cam));
}

/// The indirect multi-draw of one command list, with the given matrix (the world view-projection times the model).
/// Unlike Scene::DrawList it neither clears nor binds the target: the scene clears once per frame.
/// `maxDraws` is the row's own command count (known on the host at upload). The draw count still comes from the parameter
/// buffer on the GPU; with the whole group count as the maximum, this NVIDIA driver drew too few triangles (found by the
/// drawn-pixel check: 36 % of the reference's pixels hidden against 5 % with the exact maximum, and the exact maximum equals
/// the direct draws of the same commands).
void DrawListMvp(const Scene& sc, const M4& mvp, GLuint cmdBuf, std::uint32_t cmdBase, GLuint counterBuf, std::uint32_t slot,
                 std::uint32_t maxDraws) {
    gl.UseProgram(sc.progDraw);
    gl.UniformMatrix4fv(sc.drawMvp, 1, 0, mvp.data());
    gl.BindVertexArray(sc.vao);
    gl.BindBuffer(kIndirectBuffer, cmdBuf);
    gl.BindBuffer(kParameterBuffer, counterBuf);
    gl.MultiDrawElementsIndirectCount(kTriangles, kUnsignedInt, reinterpret_cast<const void*>(std::size_t{ 20 } * cmdBase),
                                      static_cast<GLintptr>(4) * slot, static_cast<GLsizei>(maxDraws), 0);
}

/// One line of the mesh table of a scene: index, path, max-group, rig centre, unit radius, the stored table's file.
struct MeshSpec {
    std::string path, table = "-";
    std::uint32_t maxGroup = 64;
    V3 rig;
    float unit = 1.0f;
};

std::vector<MeshSpec> ReadMeshTable(const std::string& path) {
    std::ifstream in(path);
    if (!in) Fail("cannot read mesh table " + path);
    std::vector<MeshSpec> out;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        std::size_t k = 0;
        MeshSpec m;
        float rx = 0.0f, ry = 0.0f, rz = 0.0f;
        if (!(ss >> k)) continue;  // blank or comment
        if (!(ss >> m.path >> m.maxGroup >> rx >> ry >> rz >> m.unit >> m.table)) Fail("bad mesh table line: " + line);
        if (k != out.size()) Fail("mesh table indices must be 0, 1, 2 ... in order");
        m.rig = { rx, ry, rz };
        out.push_back(m);
    }
    if (out.empty()) Fail("mesh table has no meshes: " + path);
    return out;
}

/// The 149 Scene of one mesh file (the same parts as the tool's LoadScene, with its own max-group and settings).
Scene BuildMeshScene(const MeshSpec& sp, const Settings& s) {
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(sp.path);
    if (!loaded.ok || loaded.mesh.Empty()) Fail("mesh has no usable triangles: " + sp.path);
    const std::vector<Triangle>& tris = loaded.mesh.triangles;
    const nosp::x79::Topology topo = nosp::x79::AnalyseTopology(tris);
    const nosp::x79::Groups groups = nosp::x79::BuildGroups(tris, topo, sp.maxGroup);
    Scene sc;
    sc.Create(BuildMesh(tris, groups.groupOf, groups.desc.size()), s);
    return sc;
}

/// The camera of one path frame (the same as SceneRig::ViewProj's): eye, view direction, up = y, near 0.1, far 4000.
Cam PathCam(const std::array<float, 6>& f) {
    Cam c;
    c.eye = { f[0], f[1], f[2] };
    c.target = c.eye + V3{ f[3], f[4], f[5] };
    c.up = { 0, 1, 0 };
    c.nearZ = 0.1f;
    c.farZ = 4000.0f;
    return c;
}

// ---- idea 168 (step 4b): arm t145, one stored table per mesh. The table arm draws each object from its row only.

// ---- idea 168 (step 4c): arm t147, idea 147's normal bins inside the kept groups of the table row ---------------------
// The bin code is idea 147's tool (its lines 600-965), ported: 6 bins by the dominant axis and sign of each triangle's
// normal (147's gate: bins 6, open components always drawn), the cones on bounding spheres, the SSE2 side test, and the
// range walk. Here the groups and the triangle order are this tool's (the same as its 149 mesh), and the binned index
// buffer is built once per mesh. A kept group is drawn as its bins that are not wholly back-facing for the object-frame
// eye, plus its always-drawn tail; an all-front group as a whole; an all-back group as its tail only.

constexpr double kConePadRad = 1.0e-3;    ///< every cone half-angle grows by this (0.057 degrees)
constexpr double kConeMinCos = 0.02;      ///< a padded cone wider than about 88.85 degrees can never be all-back
constexpr double kSpherePadRel = 1.0e-5;  ///< every sphere radius grows by this share
constexpr float kSideMarginRel = 1.0e-5f; ///< a side test must clear zero by this share of |x| + y + r
constexpr std::uint8_t kSideBack = 0;     ///< every triangle of the cone is back-facing for the eye
constexpr std::uint8_t kSideFront = 1;    ///< every triangle of the cone is front-facing for the eye
constexpr std::uint8_t kSideMixed = 2;    ///< not proven either way

/// A normal cone on a bounding sphere (147's BinCone). The default cone can never be all-back or all-front.
struct BinCone {
    float cx = 0.0f, cy = 0.0f, cz = 0.0f;
    float ax = 0.0f, ay = 0.0f, az = 1.0f;
    float cosT = 0.0f, sinT = 1.0f;
    float r = std::numeric_limits<float>::infinity();
};

/// The side of the eye for every triangle of a cone (147's ConeSide, the same operation order as ClassifyGroups).
inline std::uint8_t ConeSide(const BinCone& c, float ex, float ey, float ez) noexcept {
    const float dx = ex - c.cx;
    const float dy = ey - c.cy;
    const float dz = ez - c.cz;
    const float x = (c.ax * dx + c.ay * dy) + c.az * dz;
    const float px = dx - x * c.ax;
    const float py = dy - x * c.ay;
    const float pz = dz - x * c.az;
    const float y = std::sqrt((px * px + py * py) + pz * pz);
    const float xc = x * c.cosT;
    const float ys = y * c.sinT;
    const float m = kSideMarginRel * ((std::fabs(x) + y) + c.r);
    if ((xc + ys) + c.r < -m) return kSideBack;
    if ((xc - ys) - c.r > m) return kSideFront;
    return kSideMixed;
}

/// The cones as nine float arrays (structure of arrays, padded with default cones to a multiple of 4).
struct ConeTable {
    std::vector<float> cx, cy, cz, ax, ay, az, cosT, sinT, r;
    std::size_t count = 0;  ///< real cones; the arrays hold Padded() entries

    void Push(const BinCone& c) {
        cx.push_back(c.cx); cy.push_back(c.cy); cz.push_back(c.cz);
        ax.push_back(c.ax); ay.push_back(c.ay); az.push_back(c.az);
        cosT.push_back(c.cosT); sinT.push_back(c.sinT); r.push_back(c.r);
    }
    void Finish() {
        count = cx.size();
        while (cx.size() % 4 != 0) Push(BinCone{});
    }
    [[nodiscard]] std::size_t Padded() const noexcept { return cx.size(); }
    [[nodiscard]] BinCone At(std::size_t i) const noexcept {
        BinCone c;
        c.cx = cx[i]; c.cy = cy[i]; c.cz = cz[i];
        c.ax = ax[i]; c.ay = ay[i]; c.az = az[i];
        c.cosT = cosT[i]; c.sinT = sinT[i]; c.r = r[i];
        return c;
    }
};

/// ConeSide of every cone of t for the eye, one byte per cone into out (t.Padded() bytes). SSE2, 4 cones per step.
void ClassifyGroups(const ConeTable& t, float ex, float ey, float ez, std::uint8_t* out) noexcept {
    const std::size_t n = t.Padded();
#if defined(_M_X64) || defined(__x86_64__)
    const __m128 vex = _mm_set1_ps(ex);
    const __m128 vey = _mm_set1_ps(ey);
    const __m128 vez = _mm_set1_ps(ez);
    const __m128 margin = _mm_set1_ps(kSideMarginRel);
    const __m128 absMask = _mm_castsi128_ps(_mm_set1_epi32(0x7fffffff));
    const __m128 signMask = _mm_castsi128_ps(_mm_set1_epi32(static_cast<int>(0x80000000u)));
    const __m128i one = _mm_set1_epi32(1);
    const __m128i two = _mm_set1_epi32(2);
    for (std::size_t i = 0; i < n; i += 4) {
        const __m128 ax = _mm_loadu_ps(t.ax.data() + i);
        const __m128 ay = _mm_loadu_ps(t.ay.data() + i);
        const __m128 az = _mm_loadu_ps(t.az.data() + i);
        const __m128 r = _mm_loadu_ps(t.r.data() + i);
        const __m128 dx = _mm_sub_ps(vex, _mm_loadu_ps(t.cx.data() + i));
        const __m128 dy = _mm_sub_ps(vey, _mm_loadu_ps(t.cy.data() + i));
        const __m128 dz = _mm_sub_ps(vez, _mm_loadu_ps(t.cz.data() + i));
        const __m128 x = _mm_add_ps(_mm_add_ps(_mm_mul_ps(ax, dx), _mm_mul_ps(ay, dy)), _mm_mul_ps(az, dz));
        const __m128 px = _mm_sub_ps(dx, _mm_mul_ps(x, ax));
        const __m128 py = _mm_sub_ps(dy, _mm_mul_ps(x, ay));
        const __m128 pz = _mm_sub_ps(dz, _mm_mul_ps(x, az));
        const __m128 y = _mm_sqrt_ps(_mm_add_ps(_mm_add_ps(_mm_mul_ps(px, px), _mm_mul_ps(py, py)), _mm_mul_ps(pz, pz)));
        const __m128 xc = _mm_mul_ps(x, _mm_loadu_ps(t.cosT.data() + i));
        const __m128 ys = _mm_mul_ps(y, _mm_loadu_ps(t.sinT.data() + i));
        const __m128 m = _mm_mul_ps(margin, _mm_add_ps(_mm_add_ps(_mm_and_ps(x, absMask), y), r));
        const __m128 back = _mm_cmplt_ps(_mm_add_ps(_mm_add_ps(xc, ys), r), _mm_xor_ps(m, signMask));
        const __m128 front = _mm_cmpgt_ps(_mm_sub_ps(_mm_sub_ps(xc, ys), r), m);
        // back -> 0, else front -> 1, else 2
        const __m128i cls = _mm_andnot_si128(_mm_castps_si128(back),
                                             _mm_sub_epi32(two, _mm_and_si128(_mm_castps_si128(front), one)));
        const __m128i p16 = _mm_packs_epi32(cls, cls);
        const __m128i p8 = _mm_packus_epi16(p16, p16);
        const int packed = _mm_cvtsi128_si32(p8);
        std::memcpy(out + i, &packed, 4);
    }
#else
    for (std::size_t i = 0; i < n; ++i) out[i] = ConeSide(t.At(i), ex, ey, ez);
#endif
}

/// The unit normal of a triangle in double, cross(v1 - v0, v2 - v0). False for a degenerate triangle.
bool UnitNormal(const Triangle& t, double& nx, double& ny, double& nz) noexcept {
    const double e1x = static_cast<double>(t.v1.x) - t.v0.x;
    const double e1y = static_cast<double>(t.v1.y) - t.v0.y;
    const double e1z = static_cast<double>(t.v1.z) - t.v0.z;
    const double e2x = static_cast<double>(t.v2.x) - t.v0.x;
    const double e2y = static_cast<double>(t.v2.y) - t.v0.y;
    const double e2z = static_cast<double>(t.v2.z) - t.v0.z;
    const double cx = e1y * e2z - e1z * e2y;
    const double cy = e1z * e2x - e1x * e2z;
    const double cz = e1x * e2y - e1y * e2x;
    const double len = std::sqrt(cx * cx + cy * cy + cz * cz);
    if (!(len > 0.0) || !std::isfinite(len)) return false;
    nx = cx / len;
    ny = cy / len;
    nz = cz / len;
    return true;
}

/// The normal bin of a unit normal for k bins: 6 = the dominant axis and its sign (ties to the lower axis).
std::uint32_t BinOf(double nx, double ny, double nz, std::uint32_t k) noexcept {
    if (k == 6) {
        const double ax = std::fabs(nx);
        const double ay = std::fabs(ny);
        const double az = std::fabs(nz);
        if (ax >= ay && ax >= az) return nx < 0.0 ? 1u : 0u;
        if (ay >= az) return ny < 0.0 ? 3u : 2u;
        return nz < 0.0 ? 5u : 4u;
    }
    return 0;
}

/// The padded cone and sphere of the triangles ids (147's MakeCone). The default (never) cone when no usable axis or
/// the padded cone is wider than kConeMinCos allows.
BinCone MakeCone(std::span<const Triangle> tris, std::span<const std::uint32_t> ids) {
    const BinCone never;
    if (ids.empty()) return never;
    double sx = 0.0, sy = 0.0, sz = 0.0;
    double lo[3] = { std::numeric_limits<double>::max(), std::numeric_limits<double>::max(), std::numeric_limits<double>::max() };
    double hi[3] = { -lo[0], -lo[1], -lo[2] };
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return never;
        sx += nx;
        sy += ny;
        sz += nz;
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double q[3] = { v.x, v.y, v.z };
            for (int k = 0; k < 3; ++k) {
                lo[k] = std::min(lo[k], q[k]);
                hi[k] = std::max(hi[k], q[k]);
            }
        }
    }
    const double len = std::sqrt(sx * sx + sy * sy + sz * sz);
    if (!(len > 1.0e-9)) return never;
    BinCone c;
    c.ax = static_cast<float>(sx / len);
    c.ay = static_cast<float>(sy / len);
    c.az = static_cast<float>(sz / len);
    const double fx = c.ax, fy = c.ay, fz = c.az;
    const double flen = std::sqrt(fx * fx + fy * fy + fz * fz);
    if (!(flen > 0.5)) return never;
    double minDot = 1.0;
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return never;
        minDot = std::min(minDot, (fx * nx + fy * ny + fz * nz) / flen);
    }
    minDot = std::min(1.0, minDot);
    const double sinMin = std::sqrt(std::max(0.0, 1.0 - minDot * minDot));
    const double cosT = minDot * std::cos(kConePadRad) - sinMin * std::sin(kConePadRad);
    if (!(cosT >= kConeMinCos)) return never;
    c.cosT = static_cast<float>(cosT);
    c.sinT = static_cast<float>(std::sqrt(std::max(0.0, 1.0 - cosT * cosT)));
    c.cx = static_cast<float>(0.5 * (lo[0] + hi[0]));
    c.cy = static_cast<float>(0.5 * (lo[1] + hi[1]));
    c.cz = static_cast<float>(0.5 * (lo[2] + hi[2]));
    double far2 = 0.0;
    for (const std::uint32_t t : ids) {
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double qx = static_cast<double>(v.x) - c.cx;
            const double qy = static_cast<double>(v.y) - c.cy;
            const double qz = static_cast<double>(v.z) - c.cz;
            far2 = std::max(far2, qx * qx + qy * qy + qz * qz);
        }
    }
    c.r = std::nextafter(static_cast<float>(std::sqrt(far2) * (1.0 + kSpherePadRel)), std::numeric_limits<float>::infinity());
    return c;
}

/// One cullable bin of a group: its cone and its index range in the binned buffer.
struct BinEntry {
    BinCone cone;
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
};

/// One group of the binned buffer: its whole range (the group's block of the mesh, unchanged), its cullable bins
/// [binBegin, binEnd) in bin order, then its always-drawn tail (tailCount may be 0).
struct GroupWalk {
    std::uint32_t firstIndex = 0;
    std::uint32_t indexCount = 0;
    std::uint32_t binBegin = 0;
    std::uint32_t binEnd = 0;
    std::uint32_t tailFirst = 0;
    std::uint32_t tailCount = 0;
};

/// The binned order and its tables, built once per mesh.
struct BinLayout {
    std::vector<std::uint32_t> order;  ///< per triangle of the binned buffer, the triangle's id (this tool's triangle ids)
    std::vector<GroupWalk> walk;       ///< per group
    std::vector<BinEntry> bins;        ///< the non-empty cullable bins, group by group
    ConeTable groupCone;               ///< per group, the cone of its cullable triangles
    std::size_t alwaysTriangles = 0;   ///< triangles in always-drawn tails (degenerate or open components)
};

/// Sorts every group's triangles by normal bin (k = 6, BinOf), ascending triangle id inside a bin, the always-drawn ones
/// (degenerate, and the triangles of open components: openAlways) last. A group keeps its block of the buffer.
BinLayout BuildBinLayout(std::span<const Triangle> tris, std::span<const std::uint32_t> groupOf, std::size_t groupCount,
                         const std::vector<PartGpu>& parts, std::span<const std::uint8_t> closedTriangle, std::uint32_t k,
                         bool openAlways) {
    BinLayout out;
    std::vector<std::vector<std::uint32_t>> members(groupCount);
    for (std::uint32_t t = 0; t < tris.size(); ++t) members[groupOf[t]].push_back(t);
    std::vector<std::vector<std::uint32_t>> bucket(static_cast<std::size_t>(k) + 1);
    std::vector<std::uint32_t> ids;
    std::vector<std::uint32_t> groupIds;
    out.walk.reserve(groupCount);
    for (std::size_t g = 0; g < groupCount; ++g) {
        for (auto& b : bucket) b.clear();
        for (const std::uint32_t t : members[g]) {
            double nx = 0.0, ny = 0.0, nz = 0.0;
            const bool usable = UnitNormal(tris[t], nx, ny, nz);
            const bool always = !usable || (openAlways && closedTriangle[t] == 0);
            bucket[always ? k : BinOf(nx, ny, nz, k)].push_back(t);
        }
        GroupWalk w;
        w.firstIndex = parts[g].first;
        w.indexCount = parts[g].count;
        w.binBegin = static_cast<std::uint32_t>(out.bins.size());
        groupIds.clear();
        for (std::uint32_t b = 0; b < k; ++b) {
            if (bucket[b].empty()) continue;
            groupIds.insert(groupIds.end(), bucket[b].begin(), bucket[b].end());
            BinEntry e;
            e.cone = MakeCone(tris, bucket[b]);
            e.firstIndex = 3 * static_cast<std::uint32_t>(out.order.size());
            e.indexCount = 3 * static_cast<std::uint32_t>(bucket[b].size());
            out.bins.push_back(e);
            out.order.insert(out.order.end(), bucket[b].begin(), bucket[b].end());
        }
        w.binEnd = static_cast<std::uint32_t>(out.bins.size());
        w.tailFirst = 3 * static_cast<std::uint32_t>(out.order.size());
        w.tailCount = 3 * static_cast<std::uint32_t>(bucket[k].size());
        out.alwaysTriangles += bucket[k].size();
        out.order.insert(out.order.end(), bucket[k].begin(), bucket[k].end());
        out.groupCone.Push(MakeCone(tris, groupIds));
        out.walk.push_back(w);
    }
    out.groupCone.Finish();
    return out;
}

/// Per-object storage of a bins object, sized once: the groups' classes and the draw ranges (glMultiDrawElements' arrays).
struct BinScratch {
    std::vector<std::uint8_t> side;
    std::vector<int> counts;
    std::vector<const void*> offsets;

    void Reserve(const BinLayout& l) {
        side.assign(l.groupCone.Padded(), kSideMixed);
        counts.assign(l.bins.size() + l.walk.size() + 1, 0);
        offsets.assign(l.bins.size() + l.walk.size() + 1, nullptr);
    }
};

/// The per-frame bin test (147's BuildBinRanges): classes every group for the eye, then walks the groups keep marks 1.
/// An all-front group is its whole block; an all-back group only its tail; a mixed group each bin that is not all-back,
/// then its tail. Adjacent ranges are merged. Fills s.counts / s.offsets and returns the number of ranges.
std::size_t BuildBinRanges(const BinLayout& l, std::span<const std::uint8_t> keep, V3 eye, BinScratch& s) noexcept {
    ClassifyGroups(l.groupCone, eye.x, eye.y, eye.z, s.side.data());
    int* const counts = s.counts.data();
    const void** const offsets = s.offsets.data();
    const GroupWalk* const walk = l.walk.data();
    const BinEntry* const bins = l.bins.data();
    const std::uint8_t* const side = s.side.data();
    std::size_t n = 0;
    std::uint32_t runFirst = 0;
    std::uint32_t runCount = 0;  // 0 = no open run
    const auto emit = [&](std::uint32_t first, std::uint32_t count) noexcept {
        if (runCount != 0 && runFirst + runCount == first) {
            runCount += count;
            return;
        }
        if (runCount != 0) {
            counts[n] = static_cast<int>(runCount);
            offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
            ++n;
        }
        runFirst = first;
        runCount = count;
    };
    const std::size_t groupCount = l.walk.size();
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (keep[g] == 0) continue;
        const GroupWalk& w = walk[g];
        const std::uint8_t cls = side[g];
        if (cls == kSideFront) {
            emit(w.firstIndex, w.indexCount);
            continue;
        }
        if (cls == kSideMixed) {
            if (w.binEnd - w.binBegin == 1) {
                emit(bins[w.binBegin].firstIndex, bins[w.binBegin].indexCount);
            } else {
                for (std::uint32_t b = w.binBegin; b < w.binEnd; ++b) {
                    if (ConeSide(bins[b].cone, eye.x, eye.y, eye.z) != kSideBack) emit(bins[b].firstIndex, bins[b].indexCount);
                }
            }
        }
        if (w.tailCount != 0) emit(w.tailFirst, w.tailCount);
    }
    if (runCount != 0) {
        counts[n] = static_cast<int>(runCount);
        offsets[n] = reinterpret_cast<const void*>(static_cast<std::uintptr_t>(runFirst) * sizeof(std::uint32_t));
        ++n;
    }
    return n;
}

/// One mesh of the scene for the table arm: its 149 Scene (draw program, parts, index ranges), its stored table, and the
/// indirect command lists of its 288 rows, uploaded once before the timed loop. A frame only selects a row.
struct TableMesh {
    std::unique_ptr<Scene> sc;
    StoredTable table;
    GLuint cmdBuf = 0, counterBuf = 0;
    std::vector<std::uint32_t> cmds;      ///< host copy of the command lists, 5 uint per command (cull.comp's layout)
    std::vector<std::uint32_t> rowBase;   ///< per key: its first command
    std::vector<std::uint32_t> rowCount;  ///< per key: its commands (merged runs of kept groups)
    std::vector<std::uint32_t> rowParts;  ///< per key: its kept groups
    std::vector<std::uint64_t> rowTris;   ///< per key: its triangles
    BinLayout bins;                       ///< idea 147's normal bins of the mesh (the bins arm)
    std::vector<std::uint32_t> binIdx;    ///< the binned index buffer (welded vertex ids, 3 per triangle)
    std::vector<std::uint32_t> binDraw;   ///< per binned triangle: its draw position (the id copy of the drawn-pixel check)
    GLuint binVao = 0, binEbo = 0;
    V3 rig;
    float unit = 1.0f;
};

using TableMeshList = std::vector<std::unique_ptr<TableMesh>>;

/// Builds the command list of every row: one command per run of consecutive kept groups. The parts of a mesh are
/// contiguous in its index buffer (BuildMesh orders them), so a run is one command: first index and index count.
/// The lists go to two GL buffers: the commands (indirect) and one count per key (parameter buffer).
void BuildTableRows(TableMesh& tm) {
    const Scene& sc = *tm.sc;
    const StoredTable& t = tm.table;
    if (t.groups != sc.partCount) {
        Fail("stored table has " + std::to_string(t.groups) + " groups, the mesh has " + std::to_string(sc.partCount));
    }
    const std::vector<PartGpu>& parts = sc.mesh.parts;
    for (std::uint32_t g = 0; g + 1 < sc.partCount; ++g) {
        if (parts[g + 1].first != parts[g].first + parts[g].count) Fail("the parts of a mesh are not contiguous");
    }
    tm.cmds.clear();
    tm.rowBase.assign(t.keys, 0);
    tm.rowCount.assign(t.keys, 0);
    tm.rowParts.assign(t.keys, 0);
    tm.rowTris.assign(t.keys, 0);
    for (std::uint32_t k = 0; k < t.keys; ++k) {
        const std::uint8_t* row = TableRow(t, k);
        tm.rowBase[k] = static_cast<std::uint32_t>(tm.cmds.size() / 5);
        std::uint32_t g = 0;
        std::uint64_t indices = 0;
        while (g < sc.partCount) {
            if (row[g] == 0) { ++g; continue; }
            const std::uint32_t first = g;
            std::uint32_t count = 0;
            while (g < sc.partCount && row[g] != 0) {
                count += parts[g].count;
                ++tm.rowParts[k];
                ++g;
            }
            tm.cmds.insert(tm.cmds.end(), { count, 1u, parts[first].first, 0u, first });
            ++tm.rowCount[k];
            indices += count;
        }
        tm.rowTris[k] = indices / 3;
    }
    tm.cmdBuf = MakeBuffer(kIndirectBuffer, tm.cmds.size() * 4, tm.cmds.data(), kStaticDraw);
    tm.counterBuf = MakeBuffer(kParameterBuffer, std::size_t{ t.keys } * 4, tm.rowCount.data(), kStaticDraw);
}

/// The binned index buffer of a table mesh: its groups' triangles in BinLayout order, with the welded vertex ids of the
/// mesh (the same vertices as the 149 Scene). Its own VAO on the scene's position buffer.
void BuildBins(TableMesh& tm, std::span<const Triangle> tris, std::span<const std::uint32_t> groupOf,
               std::span<const std::uint8_t> closedTriangle) {
    const Scene& sc = *tm.sc;
    const std::vector<PartGpu>& parts = sc.mesh.parts;
    // Draw position of each triangle: the same stable order by group as BuildMesh.
    std::vector<std::uint32_t> cursor(parts.size()), posOf(tris.size());
    for (std::size_t g = 0; g < parts.size(); ++g) cursor[g] = parts[g].first / 3;
    for (std::uint32_t t = 0; t < tris.size(); ++t) posOf[t] = cursor[groupOf[t]]++;
    tm.bins = BuildBinLayout(tris, groupOf, parts.size(), parts, closedTriangle, 6, true);
    tm.binIdx.clear();
    tm.binIdx.reserve(3 * tris.size());
    tm.binDraw.clear();
    tm.binDraw.reserve(tris.size());
    for (const std::uint32_t t : tm.bins.order) {
        const std::uint32_t d = posOf[t];
        tm.binDraw.push_back(d);
        for (int c = 0; c < 3; ++c) tm.binIdx.push_back(sc.mesh.indices[3 * std::size_t{ d } + c]);
    }
    if (tm.binIdx.size() != 3 * tris.size()) Fail("the binned buffer lost triangles");
    gl.BindVertexArray(0);
    gl.GenVertexArrays(1, &tm.binVao);
    gl.BindVertexArray(tm.binVao);
    gl.BindBuffer(kArrayBuffer, sc.posBuf);
    gl.VertexAttribPointer(0, 3, kFloat, 0, 12, nullptr);
    gl.EnableVertexAttribArray(0);
    tm.binEbo = MakeBuffer(kElementBuffer, tm.binIdx.size() * 4, tm.binIdx.data(), kStaticDraw);
    gl.BindVertexArray(0);
}

/// The table meshes of a scene: one per mesh file with its own stored table (read only, shared by its objects).
TableMeshList BuildTableMeshes(const std::vector<MeshSpec>& specs, const Settings& base, int width, int height) {
    TableMeshList out;
    for (const MeshSpec& sp : specs) {
        if (sp.table == "-") Fail("a table arm needs a stored table for every mesh: " + sp.path);
        Settings ms = base;
        ms.width = width;
        ms.height = height;
        ms.rig = sp.rig;
        ms.unit = sp.unit;
        auto tm = std::make_unique<TableMesh>();
        const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(sp.path);
        if (!loaded.ok || loaded.mesh.Empty()) Fail("mesh has no usable triangles: " + sp.path);
        const std::vector<Triangle>& tris = loaded.mesh.triangles;
        const nosp::x79::Topology topo = nosp::x79::AnalyseTopology(tris);
        const nosp::x79::Groups groups = nosp::x79::BuildGroups(tris, topo, sp.maxGroup);
        tm->sc = std::make_unique<Scene>();
        tm->sc->Create(BuildMesh(tris, groups.groupOf, groups.desc.size()), ms);
        tm->table = ReadStoredTable(sp.table);
        tm->rig = sp.rig;
        tm->unit = sp.unit;
        BuildTableRows(*tm);
        BuildBins(*tm, tris, groups.groupOf, topo.closedTriangle);
        out.push_back(std::move(tm));
    }
    return out;
}

/// One object's draw of a table arm, as the GL call received it (selfchecks only; the timed loop passes no log).
struct DrawLog {
    std::uint32_t frame = 0, object = 0, geom = 0, key = 0;
    GLuint cmdBuf = 0, counterBuf = 0;                // t145: the buffers of the indirect multi-draw
    std::uint32_t cmdBase = 0, slot = 0;              // t145: the first command of the row, its parameter slot
    std::vector<std::uint32_t> binFirst, binCount;    // t147: the ranges of the multi-draw (index units)
};

/// Set by --inject-other-mesh 1: the table arm draws the next mesh's geometry and command list (a fault the mixed-scene
/// check must catch). Never set in a timed run.
bool gInjectOtherMesh = false;

/// Per-frame buffers of the table arm: the kept objects and each object's key this frame.
struct TableBufs {
    std::vector<std::uint32_t> kept;
    std::vector<std::uint32_t> keys;
};

/// Host side of one frame of the table arm: the world view-projection, obj_frustum's per-object frustum test, then for
/// each kept object its object-frame eye (R^T (eye - t)) and its key (the eye minus the mesh's rig centre, as the
/// direction and the distance in units of R). No state is kept between frames.
M4 DecideTableFrame(const SceneRig& rig, const TableMeshList& tms, const std::vector<Affine>& tfs, const std::array<float, 6>& f,
                    int w, int h, TableBufs& b) {
    Planes planes;
    const M4 vp = SceneRig::ViewProj(f, w, h, planes);
    DecideKept(rig, "obj_frustum", planes, b.kept);
    const Cam world = PathCam(f);
    b.keys.resize(rig.objects.size(), 0);
    for (const std::uint32_t k : b.kept) {
        const TableMesh& tm = *tms[rig.objects[k].geom];
        const Cam eyeCam = ObjectCamOf(tfs[k], world);
        const double rel[3] = { double(eyeCam.eye.x) - double(tm.rig.x), double(eyeCam.eye.y) - double(tm.rig.y),
                                double(eyeCam.eye.z) - double(tm.rig.z) };
        b.keys[k] = EyeKey(rel, tm.unit);
    }
    return vp;
}

/// GL side of one frame of the table arm: for each kept object the multi-draw of its key's row (the row's commands are
/// already on the GPU). The matrix is the world view-projection times the object's model, as the cache arms draw.
void SubmitTableFrame(const SceneRig& rig, const TableMeshList& tms, const M4& vp, const TableBufs& b,
                      std::vector<DrawLog>* log = nullptr, std::uint32_t frame = 0) {
    for (const std::uint32_t k : b.kept) {
        const std::uint32_t geom = rig.objects[k].geom;
        const std::uint32_t key = b.keys[k];
        // Fault injection (selfcheck only): the next mesh's geometry and command list are drawn for this object.
        const TableMesh& tm = (gInjectOtherMesh && tms.size() > 1) ? *tms[(geom + 1) % tms.size()] : *tms[geom];
        DrawListMvp(*tm.sc, Mul(vp, rig.objects[k].model), tm.cmdBuf, tm.rowBase[key], tm.counterBuf, key, tm.rowCount[key]);
        if (log != nullptr) log->push_back(DrawLog{ frame, k, geom, key, tm.cmdBuf, tm.counterBuf, tm.rowBase[key], key, {}, {} });
    }
}

/// --mode table_rows_selfcheck --scene FILE --meshes FILE (GL). For each mesh with a stored table:
/// (1) every row's command list covers exactly the groups of its row (each command decoded against the row), and the
///     GPU copy of the commands equals the host copy (read back, untimed): differing rows and uploads 0;
/// (2) the all-keep row draws each object's triangles: the object's own triangle count against the all-keep count of
///     its mesh (the same object drawn whole by obj_frustum): differing objects 0.
int RunTableRowsSelfCheck(const Args& a, const Window& win) {
    (void)win;
    const SceneDesc desc = ReadSceneFile(a.Str("scene"));
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    if (specs.size() != desc.meshPaths.size()) Fail("the mesh table and the scene file name different numbers of meshes");
    const int width = static_cast<int>(a.Num("width", 1024)), height = static_cast<int>(a.Num("height", 1024));
    SceneRig rig;
    rig.Init(desc, width, height);
    const TableMeshList tms = BuildTableMeshes(specs, ReadSettings(a), width, height);
    std::uint64_t rows = 0, rowsDiffer = 0, uploadDiffer = 0, objects = 0, objectsDiffer = 0;
    std::vector<std::uint64_t> allKeepTris(tms.size(), 0);
    for (std::size_t m = 0; m < tms.size(); ++m) {
        const TableMesh& tm = *tms[m];
        const Scene& sc = *tm.sc;
        const std::vector<PartGpu>& parts = sc.mesh.parts;
        std::vector<std::uint32_t> back(tm.cmds.size(), 0);
        gl.BindBuffer(kIndirectBuffer, tm.cmdBuf);
        if (!back.empty()) gl.GetBufferSubData(kIndirectBuffer, 0, static_cast<GLsizeiptr>(back.size() * 4), back.data());
        if (back != tm.cmds) ++uploadDiffer;
        std::uint64_t all = 0;
        for (const PartGpu& p : parts) all += p.count;
        allKeepTris[m] = all / 3;
        for (std::uint32_t k = 0; k < tm.table.keys; ++k) {
            ++rows;
            const std::uint8_t* row = TableRow(tm.table, k);
            std::vector<std::uint8_t> covered(sc.partCount, 0);
            bool ok = true;
            for (std::uint32_t c = 0; c < tm.rowCount[k]; ++c) {
                const std::uint32_t* q = &tm.cmds[5 * (std::size_t{ tm.rowBase[k] } + c)];
                const std::uint32_t count = q[0], first = q[2], g0 = q[4];
                if (g0 >= sc.partCount || parts[g0].first != first) { ok = false; break; }
                std::uint32_t sum = 0;
                for (std::uint32_t g = g0; g < sc.partCount && sum < count; ++g) {
                    if (covered[g] != 0) ok = false;
                    covered[g] = 1;
                    sum += parts[g].count;
                }
                if (sum != count) ok = false;
            }
            for (std::uint32_t g = 0; g < sc.partCount && ok; ++g) {
                if ((covered[g] != 0) != (row[g] != 0)) ok = false;
            }
            if (!ok) ++rowsDiffer;
        }
    }
    for (const SceneObject& o : rig.objects) {
        ++objects;
        if (o.geom >= allKeepTris.size() || allKeepTris[o.geom] != o.tris) ++objectsDiffer;
    }
    const int failures = (rowsDiffer == 0 && uploadDiffer == 0 && objectsDiffer == 0) ? 0 : 1;
    std::printf("%s table rows self-check: meshes %zu, rows %llu, differing rows %llu, differing GPU uploads %llu, "
                "objects %llu, objects whose all-keep draw differs from their triangles %llu, failures %d\n",
                kTag, tms.size(), static_cast<unsigned long long>(rows), static_cast<unsigned long long>(rowsDiffer),
                static_cast<unsigned long long>(uploadDiffer), static_cast<unsigned long long>(objects),
                static_cast<unsigned long long>(objectsDiffer), failures);
    return failures;
}

/// Host side of one frame of the bins arm: the table decision (the key of each kept object, as the table arm), then for
/// each kept object the bin test of its row's groups for its object-frame eye. The ranges stay in the object's scratch.
M4 DecideBinFrame(const SceneRig& rig, const TableMeshList& tms, const std::vector<Affine>& tfs, const std::array<float, 6>& f,
                  int w, int h, TableBufs& b, std::vector<BinScratch>& scr, std::vector<std::size_t>& nRanges) {
    Planes planes;
    const M4 vp = SceneRig::ViewProj(f, w, h, planes);
    DecideKept(rig, "obj_frustum", planes, b.kept);
    const Cam world = PathCam(f);
    b.keys.resize(rig.objects.size(), 0);
    nRanges.resize(rig.objects.size(), 0);
    for (const std::uint32_t k : b.kept) {
        const TableMesh& tm = *tms[rig.objects[k].geom];
        const Cam eyeCam = ObjectCamOf(tfs[k], world);
        const double rel[3] = { double(eyeCam.eye.x) - double(tm.rig.x), double(eyeCam.eye.y) - double(tm.rig.y),
                                double(eyeCam.eye.z) - double(tm.rig.z) };
        const std::uint32_t key = EyeKey(rel, tm.unit);
        b.keys[k] = key;
        nRanges[k] = BuildBinRanges(tm.bins, std::span<const std::uint8_t>(TableRow(tm.table, key), tm.table.groups),
                                    eyeCam.eye, scr[k]);
    }
    return vp;
}

/// GL side of one frame of the bins arm: for each kept object, one glMultiDrawElements over its ranges in the mesh's
/// binned buffer (the same VAO for all objects of a mesh). The matrix is the world view-projection times the model.
void SubmitBinFrame(const SceneRig& rig, const TableMeshList& tms, const M4& vp, const TableBufs& b,
                    const std::vector<BinScratch>& scr, const std::vector<std::size_t>& nRanges,
                    std::vector<DrawLog>* log = nullptr, std::uint32_t frame = 0) {
    for (const std::uint32_t k : b.kept) {
        if (nRanges[k] == 0) continue;
        const TableMesh& tm = *tms[rig.objects[k].geom];
        const Scene& sc = *tm.sc;
        const M4 mvp = Mul(vp, rig.objects[k].model);
        gl.UseProgram(sc.progDraw);
        gl.UniformMatrix4fv(sc.drawMvp, 1, 0, mvp.data());
        gl.BindVertexArray(tm.binVao);
        gl.MultiDrawElements(kTriangles, scr[k].counts.data(), kUnsignedInt, scr[k].offsets.data(),
                             static_cast<GLsizei>(nRanges[k]));
        if (log != nullptr) {
            DrawLog d;
            d.frame = frame;
            d.object = k;
            d.geom = rig.objects[k].geom;
            d.key = b.keys[k];
            for (std::size_t c = 0; c < nRanges[k]; ++c) {
                d.binFirst.push_back(static_cast<std::uint32_t>(reinterpret_cast<std::uintptr_t>(scr[k].offsets[c]) / 4));
                d.binCount.push_back(static_cast<std::uint32_t>(scr[k].counts[c]));
            }
            log->push_back(std::move(d));
        }
    }
}

/// The position of an index in a mesh's groups: the group whose block holds it (blocks are in group order).
std::uint32_t GroupOfIndex(const Scene& sc, std::uint32_t index) {
    const auto& parts = sc.mesh.parts;
    const auto it = std::upper_bound(parts.begin(), parts.end(), index,
                                     [](std::uint32_t v, const PartGpu& p) { return v < p.first; });
    return static_cast<std::uint32_t>((it - parts.begin()) - 1);
}

/// The scalar re-implementation of 147's test for one eye and one row (the self-check's reference): the ranges as
/// (first index, index count) pairs, adjacent ones merged, in the order the walk emits them.
std::vector<std::pair<std::uint32_t, std::uint32_t>> ReferenceBinRanges(const BinLayout& l, const std::uint8_t* keep,
                                                                       V3 eye) {
    std::vector<std::pair<std::uint32_t, std::uint32_t>> out;
    const auto add = [&out](std::uint32_t first, std::uint32_t count) {
        if (!out.empty() && out.back().first + out.back().second == first) out.back().second += count;
        else out.push_back({ first, count });
    };
    for (std::size_t g = 0; g < l.walk.size(); ++g) {
        if (keep[g] == 0) continue;
        const GroupWalk& w = l.walk[g];
        const std::uint8_t cls = ConeSide(l.groupCone.At(g), eye.x, eye.y, eye.z);
        if (cls == kSideFront) {
            add(w.firstIndex, w.indexCount);
            continue;
        }
        if (cls == kSideMixed) {
            if (w.binEnd - w.binBegin == 1) {
                add(l.bins[w.binBegin].firstIndex, l.bins[w.binBegin].indexCount);
            } else {
                for (std::uint32_t b = w.binBegin; b < w.binEnd; ++b) {
                    if (ConeSide(l.bins[b].cone, eye.x, eye.y, eye.z) != kSideBack) add(l.bins[b].firstIndex, l.bins[b].indexCount);
                }
            }
        }
        if (w.tailCount != 0) add(w.tailFirst, w.tailCount);
    }
    return out;
}

/// --mode table_bins_selfcheck --meshes FILE [--eyes N] [--seed S] (GL). For each mesh with a stored table:
/// (1) the binned buffer keeps each group's block: the sorted vertex triples of each block equal the mesh's, and the GPU
///     copy of the binned buffer equals the host copy (read back, untimed); differing blocks and uploads 0;
/// (2) for N seeded object-frame eyes (2 to 50 R from the rig centre, as 147's check): the ranges of the SSE bin test
///     equal the ranges of the scalar re-implementation, for the eye's row and for the all-keep row; differing 0;
/// (3) exact per-triangle test: a front-facing triangle (its normal toward the eye) of a kept group that no drawn
///     range covers is dropped; dropped counted over the same eyes and rows, expected 0.
int RunTableBinsSelfCheck(const Args& a, const Window& win) {
    (void)win;
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    const int eyes = static_cast<int>(a.Num("eyes", 2000));
    const std::uint32_t seed = static_cast<std::uint32_t>(a.Num("seed", 168));
    if (eyes < 1) Fail("--eyes must be >= 1");
    const int width = 1024, height = 1024;
    const TableMeshList tms = BuildTableMeshes(specs, ReadSettings(a), width, height);
    std::uint64_t blocksDiffer = 0, uploadDiffer = 0, eyeRuns = 0, rangesDiffer = 0, frontTested = 0, dropped = 0;
    std::uint64_t triCount = 0;
    std::mt19937 rng(seed);
    std::normal_distribution<double> gauss(0.0, 1.0);
    std::uniform_real_distribution<double> uni(0.0, 1.0);
    for (std::size_t m = 0; m < tms.size(); ++m) {
        const TableMesh& tm = *tms[m];
        const Scene& sc = *tm.sc;
        const auto& parts = sc.mesh.parts;
        const std::uint32_t G = sc.partCount;
        // (1) blocks and the GPU copy
        for (std::uint32_t g = 0; g < G; ++g) {
            std::vector<std::array<std::uint32_t, 3>> want, have;
            for (std::uint32_t i = 0; i < parts[g].count; i += 3) {
                const std::uint32_t d = parts[g].first + i;
                want.push_back({ sc.mesh.indices[d], sc.mesh.indices[d + 1], sc.mesh.indices[d + 2] });
                have.push_back({ tm.binIdx[d], tm.binIdx[d + 1], tm.binIdx[d + 2] });
            }
            std::sort(want.begin(), want.end());
            std::sort(have.begin(), have.end());
            if (want != have) ++blocksDiffer;
        }
        std::vector<std::uint32_t> back(tm.binIdx.size(), 0);
        gl.BindVertexArray(tm.binVao);
        gl.GetBufferSubData(kElementBuffer, 0, static_cast<GLsizeiptr>(back.size() * 4), back.data());
        gl.BindVertexArray(0);
        if (back != tm.binIdx) ++uploadDiffer;
        // (2) and (3) on seeded eyes, against the all-keep row and the eye's own row
        std::vector<std::uint8_t> allKeep(G, 1);
        std::vector<std::uint8_t> covered(tm.binIdx.size() / 3, 0);
        for (int e = 0; e < eyes; ++e) {
            double dir[3] = { gauss(rng), gauss(rng), gauss(rng) };
            const double len = std::sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
            const double ratio = std::exp(std::log(2.0) + uni(rng) * (std::log(50.0) - std::log(2.0)));
            const V3 eye{ tm.rig.x + static_cast<float>(dir[0] / len * ratio * tm.unit),
                          tm.rig.y + static_cast<float>(dir[1] / len * ratio * tm.unit),
                          tm.rig.z + static_cast<float>(dir[2] / len * ratio * tm.unit) };
            const double rel[3] = { double(eye.x) - double(tm.rig.x), double(eye.y) - double(tm.rig.y),
                                    double(eye.z) - double(tm.rig.z) };
            const std::uint32_t key = EyeKey(rel, tm.unit);
            const std::uint8_t* rows[2] = { TableRow(tm.table, key), allKeep.data() };
            for (const std::uint8_t* keep : rows) {
                ++eyeRuns;
                BinScratch s;
                s.Reserve(tm.bins);
                const std::size_t n = BuildBinRanges(tm.bins, std::span<const std::uint8_t>(keep, G), eye, s);
                std::vector<std::pair<std::uint32_t, std::uint32_t>> port;
                for (std::size_t c = 0; c < n; ++c) {
                    port.push_back({ static_cast<std::uint32_t>(reinterpret_cast<std::uintptr_t>(s.offsets[c]) / 4),
                                     static_cast<std::uint32_t>(s.counts[c]) });
                }
                if (port != ReferenceBinRanges(tm.bins, keep, eye)) ++rangesDiffer;
                if (e >= eyes / 4) continue;  // (3) on the first quarter of the eyes (cost)
                std::fill(covered.begin(), covered.end(), std::uint8_t{ 0 });
                for (const auto& r : port) {
                    for (std::uint32_t t = r.first / 3; t < (r.first + r.second) / 3; ++t) covered[t] = 1;
                }
                for (std::size_t j = 0; j < covered.size(); ++j) {
                    const std::uint32_t i0 = tm.binIdx[3 * j], i1 = tm.binIdx[3 * j + 1], i2 = tm.binIdx[3 * j + 2];
                    const std::uint32_t g = GroupOfIndex(sc, static_cast<std::uint32_t>(3 * j));
                    if (keep[g] == 0) continue;
                    const V3 p0{ sc.mesh.positions[3 * i0], sc.mesh.positions[3 * i0 + 1], sc.mesh.positions[3 * i0 + 2] };
                    const V3 p1{ sc.mesh.positions[3 * i1], sc.mesh.positions[3 * i1 + 1], sc.mesh.positions[3 * i1 + 2] };
                    const V3 p2{ sc.mesh.positions[3 * i2], sc.mesh.positions[3 * i2 + 1], sc.mesh.positions[3 * i2 + 2] };
                    const double e1[3] = { double(p1.x) - p0.x, double(p1.y) - p0.y, double(p1.z) - p0.z };
                    const double e2[3] = { double(p2.x) - p0.x, double(p2.y) - p0.y, double(p2.z) - p0.z };
                    const double nrm[3] = { e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0] };
                    const double toEye[3] = { double(eye.x) - p0.x, double(eye.y) - p0.y, double(eye.z) - p0.z };
                    if (nrm[0] * toEye[0] + nrm[1] * toEye[1] + nrm[2] * toEye[2] <= 0.0) continue;
                    ++frontTested;
                    if (covered[j] == 0) ++dropped;
                }
            }
        }
        triCount += covered.size();
    }
    const int failures = (blocksDiffer == 0 && uploadDiffer == 0 && rangesDiffer == 0 && dropped == 0) ? 0 : 1;
    std::printf("%s table bins self-check: meshes %zu, eyes per mesh %d (rows per eye 2), blocks differing %llu, "
                "GPU uploads differing %llu, eye tests %llu, range lists differing from the scalar re-implementation %llu, "
                "front-facing triangles tested %llu, dropped %llu, failures %d\n",
                kTag, tms.size(), eyes, static_cast<unsigned long long>(blocksDiffer),
                static_cast<unsigned long long>(uploadDiffer), static_cast<unsigned long long>(eyeRuns),
                static_cast<unsigned long long>(rangesDiffer), static_cast<unsigned long long>(frontTested),
                static_cast<unsigned long long>(dropped), failures);
    (void)triCount;
    return failures;
}

/// The scene timing run (step e). Arms: draw_all and obj_frustum (and its A/A twin obj_frustum_b) draw whole objects;
/// t145 draws each kept object from its table row; t147 also bins the row's kept groups. Shuffled rounds (warm-up
/// rounds first, not written); the twin pair runs adjacent in each round, its order alternating. Each sample starts from
/// the same state and runs `frames` consecutive frames of the path. Timed: one GPU timer query over the sample, the
/// host decide and submit times per frame. Frame time = max(GPU, submit) + decide, per frame.
/// A second, untimed pass (stats file) gives per arm the objects, triangles, parts and the wrongly hidden parts against
/// the exact per-object reference (reported only), and the lookups beyond the last table band.
int RunScene(const Args& a, const Window& win) {
    const auto tStart = std::chrono::steady_clock::now();
    static const std::set<std::string> known = { "draw_all", "obj_frustum", "obj_frustum_b", "t145", "t147" };
    const SceneDesc desc = ReadSceneFile(a.Str("scene"));
    const std::vector<std::array<float, 6>> path = ReadScenePath(a.Str("path"));
    const int frames = static_cast<int>(a.Need("frames"));
    const int warmup = static_cast<int>(a.Need("warmup")), repeats = static_cast<int>(a.Need("repeats"));
    const std::uint32_t orderSeed = static_cast<std::uint32_t>(a.Need("order-seed"));
    if (frames < 1 || repeats < 1 || warmup < 0) Fail("bad --frames, --repeats or --warmup");
    std::vector<std::string> arms;
    const std::string list = a.Str("arms");
    for (std::size_t p = 0; p <= list.size();) {
        const std::size_t c = list.find(',', p);
        const std::string name = list.substr(p, c == std::string::npos ? std::string::npos : c - p);
        if (known.count(name) == 0) Fail("unknown scene arm " + name);
        arms.push_back(name);
        if (c == std::string::npos) break;
        p = c + 1;
    }
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    if (specs.size() != desc.meshPaths.size()) Fail("the mesh table and the scene file name different numbers of meshes");
    for (std::size_t i = 0; i < specs.size(); ++i) {
        if (specs[i].path != desc.meshPaths[i]) Fail("the mesh table and the scene file disagree on mesh " + std::to_string(i));
    }
    const int width = static_cast<int>(a.Num("width", 1024)), height = static_cast<int>(a.Num("height", 1024));
    SceneRig rig;
    rig.Init(desc, width, height);
    const int power = nosp::tools::AcLineStatus();
    if (power != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power; plug in or pass --allow-battery\n", kTag);
        return 3;
    }

    const Settings base = ReadSettings(a);
    auto isTable = [](const std::string& name) { return name == "t145"; };
    auto isBins = [](const std::string& name) { return name == "t147"; };
    TableMeshList tmeshes;
    if (std::any_of(arms.begin(), arms.end(), [&](const std::string& n) { return isTable(n) || isBins(n); })) {
        tmeshes = BuildTableMeshes(specs, base, width, height);
    }
    std::vector<Affine> tfs;
    for (const SceneObject& o : rig.objects) tfs.push_back(AffineFromModel(o.model));
    std::vector<BinScratch> binScr(rig.objects.size());
    if (std::any_of(arms.begin(), arms.end(), isBins)) {
        for (std::size_t k = 0; k < rig.objects.size(); ++k) binScr[k].Reserve(tmeshes[rig.objects[k].geom]->bins);
    }
    GLuint q = 0;
    gl.GenQueries(1, &q);
    std::fprintf(stderr, "%s scene: %zu objects, %u triangles, %zu meshes\n", kTag, rig.objects.size(), rig.allTris,
                 rig.geoms.size());

    std::ofstream csv(a.Str("out"));
    if (!csv) Fail("cannot write " + a.Str("out"));
    csv << "# tool=nosp_x168_scene_stored_tables mode=scene\n# renderer=" << win.renderer << "\n# gl_version=" << win.version
        << "\n# scene=" << a.Str("scene") << "\n# path=" << a.Str("path") << "\n# meshes=" << a.Str("meshes")
        << "\n# frames_per_sample=" << frames << "\n# objects=" << rig.objects.size() << "\n# triangles=" << rig.allTris << "\n";
    csv << "round,phase,arm,frames,gpu_ns_per_frame,submit_ns_per_frame,decide_ns_per_frame,frame_ns,frustum_kept_per_frame\n";

    const auto tRounds = std::chrono::steady_clock::now();
    std::mt19937 rng(orderSeed);
    std::vector<M4> vps(static_cast<std::size_t>(frames));
    std::vector<Planes> planes(static_cast<std::size_t>(frames));
    std::vector<std::vector<std::uint32_t>> keptOf(static_cast<std::size_t>(frames));
    TableBufs tb;
    std::vector<std::size_t> nR;
    const bool twins = std::find(arms.begin(), arms.end(), "obj_frustum") != arms.end() &&
                       std::find(arms.begin(), arms.end(), "obj_frustum_b") != arms.end();
    for (int round = 0; round < warmup + repeats; ++round) {
        std::vector<std::vector<std::string>> units;
        for (const std::string& n : arms) {
            if (twins && (n == "obj_frustum" || n == "obj_frustum_b")) continue;
            units.push_back({ n });
        }
        if (twins) units.push_back(round % 2 == 0 ? std::vector<std::string>{ "obj_frustum", "obj_frustum_b" }
                                                  : std::vector<std::string>{ "obj_frustum_b", "obj_frustum" });
        std::shuffle(units.begin(), units.end(), rng);
        std::vector<std::string> order;
        for (const auto& u : units) order.insert(order.end(), u.begin(), u.end());
        for (const std::string& arm : order) {
            const std::size_t start = static_cast<std::size_t>(round) * static_cast<std::size_t>(frames);
            std::uint64_t tris = 0, objs = 0, gpuNs = 0;
            double decideNs = 0.0, submitNs = 0.0;
            if (isBins(arm)) {
                rig.BeginFrame();
                gl.BeginQuery(kTimeElapsed, q);
                for (int i = 0; i < frames; ++i) {
                    const auto t0 = std::chrono::steady_clock::now();
                    const auto& f = path[(start + static_cast<std::size_t>(i)) % path.size()];
                    const M4 vp = DecideBinFrame(rig, tmeshes, tfs, f, width, height, tb, binScr, nR);
                    const auto t1 = std::chrono::steady_clock::now();
                    SubmitBinFrame(rig, tmeshes, vp, tb, binScr, nR);
                    const auto t2 = std::chrono::steady_clock::now();
                    decideNs += std::chrono::duration<double, std::nano>(t1 - t0).count();
                    submitNs += std::chrono::duration<double, std::nano>(t2 - t1).count();
                    objs += tb.kept.size();
                }
                gl.EndQuery(kTimeElapsed);
                gl.GetQueryObjectui64v(q, kQueryResult, &gpuNs);
            } else if (isTable(arm)) {
                rig.BeginFrame();
                gl.BeginQuery(kTimeElapsed, q);
                for (int i = 0; i < frames; ++i) {
                    const auto t0 = std::chrono::steady_clock::now();
                    const auto& f = path[(start + static_cast<std::size_t>(i)) % path.size()];
                    const M4 vp = DecideTableFrame(rig, tmeshes, tfs, f, width, height, tb);
                    const auto t1 = std::chrono::steady_clock::now();
                    SubmitTableFrame(rig, tmeshes, vp, tb);
                    const auto t2 = std::chrono::steady_clock::now();
                    decideNs += std::chrono::duration<double, std::nano>(t1 - t0).count();
                    submitNs += std::chrono::duration<double, std::nano>(t2 - t1).count();
                    objs += tb.kept.size();
                }
                gl.EndQuery(kTimeElapsed);
                gl.GetQueryObjectui64v(q, kQueryResult, &gpuNs);
            } else {
                const std::string kind = arm == "draw_all" ? "draw_all" : "obj_frustum";
                const auto d0 = std::chrono::steady_clock::now();
                for (int i = 0; i < frames; ++i) {
                    const auto& f = path[(start + static_cast<std::size_t>(i)) % path.size()];
                    const std::size_t k = static_cast<std::size_t>(i);
                    vps[k] = SceneRig::ViewProj(f, width, height, planes[k]);
                    DecideKept(rig, kind, planes[k], keptOf[k]);
                }
                decideNs = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - d0).count();
                rig.BeginFrame();
                const auto s0 = std::chrono::steady_clock::now();
                gl.BeginQuery(kTimeElapsed, q);
                for (int i = 0; i < frames; ++i) {
                    const std::size_t k = static_cast<std::size_t>(i);
                    tris += rig.Draw(vps[k], keptOf[k]);
                    objs += keptOf[k].size();
                }
                gl.EndQuery(kTimeElapsed);
                submitNs = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - s0).count();
                gl.GetQueryObjectui64v(q, kQueryResult, &gpuNs);
            }
            const double n = frames;
            const double gpu = static_cast<double>(gpuNs) / n, submit = submitNs / n, decide = decideNs / n;
            const double frame = std::max(gpu, submit) + decide;
            csv << round << "," << (round < warmup ? "warm" : "timed") << "," << arm << "," << frames << "," << gpu << ","
                << submit << "," << decide << "," << frame << "," << static_cast<double>(objs) / n << "\n";
        }
    }
    csv.flush();
    if (!csv) Fail("write failed: " + a.Str("out"));

    const auto tStats = std::chrono::steady_clock::now();
    // Untimed stats pass: the first `frames` frames of the path, per arm.
    std::ofstream st(a.Str("stats-out"));
    if (!st) Fail("cannot write " + a.Str("stats-out"));
    st << "# tool=nosp_x168_scene_stored_tables mode=scene stats\n# frames_per_sample=" << frames << "\n";
    st << "arm,frames,frustum_kept,objects_drawn_per_frame,parts_per_frame,triangles_per_frame,"
          "reference_parts_per_frame,wrongly_hidden_parts_per_frame,rows_beyond_last_band_per_frame\n";
    for (const std::string& arm : arms) {
        double objs = 0, drawnObjs = 0, parts = 0, tris = 0, refParts = 0, hidden = 0;
        std::vector<std::uint32_t> exact;
        std::vector<std::uint8_t> drawnG;
        gRowsBeyondLastBand = 0;
        if (!isBins(arm) && !isTable(arm)) {
            const std::string kind = arm == "draw_all" ? "draw_all" : "obj_frustum";
            std::vector<std::uint32_t> kept;
            for (int i = 0; i < frames; ++i) {
                Planes pl;
                SceneRig::ViewProj(path[static_cast<std::size_t>(i) % path.size()], width, height, pl);
                DecideKept(rig, kind, pl, kept);
                objs += static_cast<double>(kept.size());
                for (const std::uint32_t k : kept) tris += static_cast<double>(rig.objects[k].tris);
            }
            st << arm << "," << frames << "," << objs / frames << "," << objs / frames << ",-1," << tris / frames
               << ",-1,-1,-1\n";
            continue;
        }
        for (int i = 0; i < frames; ++i) {
            const auto& f = path[static_cast<std::size_t>(i) % path.size()];
            M4 vp;
            if (isBins(arm)) {
                vp = DecideBinFrame(rig, tmeshes, tfs, f, width, height, tb, binScr, nR);
                rig.BeginFrame();
                SubmitBinFrame(rig, tmeshes, vp, tb, binScr, nR);
            } else {
                vp = DecideTableFrame(rig, tmeshes, tfs, f, width, height, tb);
                rig.BeginFrame();
                SubmitTableFrame(rig, tmeshes, vp, tb);
            }
            objs += static_cast<double>(tb.kept.size());
            const Cam world = PathCam(f);
            for (const std::uint32_t k : tb.kept) {
                const TableMesh& tm = *tmeshes[rig.objects[k].geom];
                Scene& sc = *tm.sc;
                const std::uint32_t G = sc.partCount;
                const std::uint32_t key = tb.keys[k];
                const CamState cam = sc.MakeCam(ObjectCamOf(tfs[k], world));
                drawnG.assign(G, 0);
                if (isBins(arm)) {
                    // A group counts as drawn when a range covers any of its indices.
                    std::uint64_t idx = 0;
                    for (std::size_t c = 0; c < nR[k]; ++c) {
                        const std::uint32_t first = static_cast<std::uint32_t>(reinterpret_cast<std::uintptr_t>(binScr[k].offsets[c]) / 4);
                        const std::uint32_t count = static_cast<std::uint32_t>(binScr[k].counts[c]);
                        idx += count;
                        for (std::uint32_t g = GroupOfIndex(sc, first); g < G && sc.mesh.parts[g].first < first + count; ++g) drawnG[g] = 1;
                    }
                    if (nR[k] > 0) drawnObjs += 1.0;
                    tris += static_cast<double>(idx / 3);
                } else {
                    const std::uint8_t* row = TableRow(tm.table, key);
                    for (std::uint32_t p = 0; p < G; ++p) drawnG[p] = row[p];
                    if (tm.rowParts[key] > 0) drawnObjs += 1.0;
                    tris += static_cast<double>(tm.rowTris[key]);
                }
                for (std::uint32_t g = 0; g < G; ++g) parts += static_cast<double>(drawnG[g]);
                exact.assign(G, 0);
                sc.ExactCounts(cam, exact.data());
                for (std::uint32_t p = 0; p < G; ++p) {
                    if (exact[p] == 0) continue;
                    refParts += 1;
                    if (drawnG[p] == 0) hidden += 1;
                }
            }
        }
        const double beyond = static_cast<double>(gRowsBeyondLastBand);
        st << arm << "," << frames << "," << objs / frames << "," << drawnObjs / frames << "," << parts / frames << ","
           << tris / frames << "," << refParts / frames << "," << hidden / frames << "," << beyond / frames << "\n";
    }
    st.flush();
    if (!st) Fail("write failed: " + a.Str("stats-out"));
    const auto tEnd = std::chrono::steady_clock::now();
    auto ms = [](std::chrono::steady_clock::time_point x, std::chrono::steady_clock::time_point y) {
        return std::chrono::duration<double, std::milli>(y - x).count();
    };
    // Measured by the tool (the flow's estimate reads this line): setup, the timed rounds, the stats pass.
    std::fprintf(stderr, "SCENE_MS setup=%.1f rounds=%.1f stats=%.1f\n", ms(tStart, tRounds), ms(tRounds, tStats), ms(tStats, tEnd));
    std::fprintf(stderr, "%s wrote %s and %s\n", kTag, a.Str("out").c_str(), a.Str("stats-out").c_str());
    return 0;
}

/// A world point to the object frame and back, in double (the decision's arithmetic; the scene's float path is a
/// diagnostic only). The rotation entries are the float values of the transform, exact in double.
void ToWorldD(const Affine& a, const double p[3], double out[3]) {
    for (int i = 0; i < 3; ++i)
        out[i] = a.r[i][0] * p[0] + a.r[i][1] * p[1] + a.r[i][2] * p[2] + (i == 0 ? a.t.x : i == 1 ? a.t.y : a.t.z);
}

void ToObjectD(const Affine& a, const double p[3], double out[3]) {
    const double d[3] = { p[0] - a.t.x, p[1] - a.t.y, p[2] - a.t.z };
    for (int i = 0; i < 3; ++i) out[i] = a.r[0][i] * d[0] + a.r[1][i] * d[1] + a.r[2][i] * d[2];
}

/// --mode scene_part_selfcheck --kind t145|t147 --table FILE --rig X,Y,Z --unit R [--count N] [--seed S].
/// For N seeded placements (yaw, translation) and object-frame eyes (direction random, distance 0.2 to 60 R): the key of
/// the object-frame eye (direct) against the key of the same eye moved to the world and back into the object's frame
/// (the scene's path). Differing keys must be 0. A float-path count is printed as a diagnostic only (rounding of
/// the scene's float transform, not the decision).
int RunTableScenePartSelfCheck(const Args& a) {
    const std::string kind = a.Str("kind");
    if (kind != "t145" && kind != "t147") Fail("--kind must be t145 or t147 for this check");
    const StoredTable t = ReadStoredTable(a.Str("table"));
    if (t.keys != 288) Fail("the table must have 288 keys");
    const V3 rig = ParseV3(a.Str("rig"));
    const double unit = a.Need("unit");
    if (!(unit > 0.0)) Fail("--unit must be > 0");
    const int count = static_cast<int>(a.Num("count", 20000));
    if (count < 1) Fail("--count must be >= 1");
    std::mt19937 rng(static_cast<std::uint32_t>(a.Num("seed", 168)));
    std::uniform_real_distribution<double> uni(0.0, 1.0);
    std::normal_distribution<double> gauss(0.0, 1.0);
    const double rigD[3] = { double(rig.x), double(rig.y), double(rig.z) };
    int differ = 0, rowDiffer = 0, floatDiffer = 0;
    std::array<int, 3> bands{ 0, 0, 0 };
    for (int i = 0; i < count; ++i) {
        const double yaw = (uni(rng) * 2.0 - 1.0) * 3.14159265358979323846;
        const Affine tf = AffineYaw(static_cast<float>(yaw), { static_cast<float>(uni(rng) * 100.0 - 50.0),
                                                               static_cast<float>(uni(rng) * 100.0 - 50.0),
                                                               static_cast<float>(uni(rng) * 100.0 - 50.0) });
        double dir[3] = { gauss(rng), gauss(rng), gauss(rng) };
        const double len = std::sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
        const double ratio = std::exp(std::log(0.2) + uni(rng) * (std::log(60.0) - std::log(0.2)));
        // Object-frame eye (the direct arm): the rig plus the direction scaled to the distance.
        double eyeObj[3], eyeWorld[3], eyeBack[3], relDirect[3], relBack[3];
        for (int k = 0; k < 3; ++k) eyeObj[k] = rigD[k] + dir[k] / len * ratio * unit;
        ToWorldD(tf, eyeObj, eyeWorld);
        ToObjectD(tf, eyeWorld, eyeBack);
        for (int k = 0; k < 3; ++k) { relDirect[k] = eyeObj[k] - rigD[k]; relBack[k] = eyeBack[k] - rigD[k]; }
        const std::uint32_t kd = EyeKey(relDirect, unit), kb = EyeKey(relBack, unit);
        if (kd != kb) ++differ;
        if (std::memcmp(TableRow(t, kd), TableRow(t, kb), t.groups) != 0) ++rowDiffer;
        ++bands[kd % 3];
        // Diagnostic: the same through the scene's float transform (V3 and Affine as the draw path keeps them).
        const V3 eyeF = { float(eyeObj[0]), float(eyeObj[1]), float(eyeObj[2]) };
        const V3 worldF = ToWorldPoint(tf, eyeF);
        const V3 backF = ToObjectPoint(tf, worldF);
        const double relF[3] = { double(backF.x) - rigD[0], double(backF.y) - rigD[1], double(backF.z) - rigD[2] };
        if (EyeKey(relF, unit) != kd) ++floatDiffer;
    }
    std::printf("%s scene part self-check %s: cases %d, differing keys %d, differing rows %d, "
                "float-path key differences %d (diagnostic), keys by band 0/1/2 = %d/%d/%d\n",
                kTag, kind.c_str(), count, differ, rowDiffer, floatDiffer, bands[0], bands[1], bands[2]);
    return (differ == 0 && rowDiffer == 0) ? 0 : 1;
}

// ---- idea 168 (step 5): the checks the table arms are judged with ----------------------------------------------------

/// The inputs of the two checks: the scene and its path, the mesh table (each mesh with its stored table), the frames.
struct CheckScene {
    SceneDesc desc;
    std::vector<std::array<float, 6>> path;
    std::vector<MeshSpec> specs;
    int frames = 0, width = 1024, height = 1024;
};

CheckScene LoadCheckScene(const Args& a) {
    CheckScene c;
    c.desc = ReadSceneFile(a.Str("scene"));
    c.path = ReadScenePath(a.Str("path"));
    c.specs = ReadMeshTable(a.Str("meshes"));
    if (c.specs.size() != c.desc.meshPaths.size()) Fail("the mesh table and the scene file name different numbers of meshes");
    for (std::size_t i = 0; i < c.specs.size(); ++i) {
        if (c.specs[i].path != c.desc.meshPaths[i]) Fail("the mesh table and the scene file disagree on mesh " + std::to_string(i));
    }
    c.frames = static_cast<int>(a.Num("frames", 32));
    if (c.frames < 32) Fail("the checks need at least 32 frames");
    c.width = static_cast<int>(a.Num("width", 1024));
    c.height = static_cast<int>(a.Num("height", 1024));
    return c;
}

/// The table rows of every mesh, read from its table file again: the check's own CPU copy, not the arm's.
std::vector<StoredTable> ReadFileTables(const std::vector<MeshSpec>& specs) {
    std::vector<StoredTable> out;
    for (const MeshSpec& sp : specs) {
        if (sp.table == "-") Fail("a table check needs a stored table for every mesh: " + sp.path);
        out.push_back(ReadStoredTable(sp.table));
    }
    return out;
}

/// The command runs of a row as the table arm builds them: maximal runs of consecutive kept groups, as (first, count).
std::vector<std::pair<std::uint32_t, std::uint32_t>> RowRuns(const std::uint8_t* row, const std::vector<PartGpu>& parts) {
    std::vector<std::pair<std::uint32_t, std::uint32_t>> out;
    const std::uint32_t G = static_cast<std::uint32_t>(parts.size());
    for (std::uint32_t g = 0; g < G;) {
        if (row[g] == 0) { ++g; continue; }
        const std::uint32_t first = g;
        std::uint32_t count = 0;
        while (g < G && row[g] != 0) { count += parts[g].count; ++g; }
        out.push_back({ parts[first].first, count });
    }
    return out;
}

/// Index ranges as their union: sorted, overlapping or touching ranges merged. Equal unions draw the same triangles.
std::vector<std::pair<std::uint32_t, std::uint32_t>> RangeUnion(std::vector<std::pair<std::uint32_t, std::uint32_t>> v) {
    std::sort(v.begin(), v.end());
    std::vector<std::pair<std::uint32_t, std::uint32_t>> out;
    for (const auto& r : v) {
        if (r.second == 0) continue;
        if (!out.empty() && r.first <= out.back().first + out.back().second) {
            const std::uint32_t end = std::max(out.back().first + out.back().second, r.first + r.second);
            out.back().second = end - out.back().first;
        } else {
            out.push_back(r);
        }
    }
    return out;
}

std::uint64_t IndexTotal(const std::vector<std::pair<std::uint32_t, std::uint32_t>>& v) {
    std::uint64_t n = 0;
    for (const auto& r : v) n += r.second;
    return n;
}

/// --mode scene_mixed_selfcheck (GL). Both table arms draw the frustum-kept objects of a scene with at least three meshes
/// over at least 32 frames. Each draw's own GL arguments are logged (the buffer names, the command offset, the parameter
/// slot, the bin ranges) and checked against the object's OWN mesh and the row of its own table file, read on the CPU:
///   t145: the buffers are that mesh's, the command offset is its row's, the count is the row's run count, and the decoded
///         groups of the commands (through that mesh's parts) equal the groups the row lists;
///   t147: the bin ranges (union) equal the scalar reference of the row, the eye and that mesh's bins (idea 147's test).
/// An object that draws nothing must have an empty reference. Counted: differing draws (must be 0).
/// --inject-other-mesh 1 draws the next mesh's list for every object: the check must then report differing draws.
int RunSceneMixedSelfCheck(const Args& a, const Window& win) {
    (void)win;
    const CheckScene in = LoadCheckScene(a);
    if (in.specs.size() < 3) Fail("the mixed check needs at least three meshes in the mesh table");
    std::set<std::uint32_t> placed;
    for (const SceneObject& o : in.desc.objects) placed.insert(o.geom);
    if (placed.size() < 3) Fail("the mixed check needs at least three different meshes placed in the scene");
    gInjectOtherMesh = a.Num("inject-other-mesh", 0) != 0;

    SceneRig rig;
    rig.Init(in.desc, in.width, in.height);
    const TableMeshList tms = BuildTableMeshes(in.specs, ReadSettings(a), in.width, in.height);
    const std::vector<StoredTable> fileTables = ReadFileTables(in.specs);
    std::vector<Affine> tfs;
    for (const SceneObject& o : rig.objects) tfs.push_back(AffineFromModel(o.model));
    std::vector<BinScratch> binScr(rig.objects.size());
    for (std::size_t k = 0; k < rig.objects.size(); ++k) binScr[k].Reserve(tms[rig.objects[k].geom]->bins);

    std::uint64_t draws = 0, differing = 0, notDrawn = 0;
    const std::size_t F = static_cast<std::size_t>(in.frames);
    for (const char* armName : { "t145", "t147" }) {
        const bool bins = std::string(armName) == "t147";
        std::vector<DrawLog> logs;
        std::vector<std::vector<std::uint32_t>> keptAt(F);
        std::vector<std::vector<std::uint32_t>> keysAt(F);
        TableBufs tb;
        std::vector<std::size_t> nR;
        for (std::size_t i = 0; i < F; ++i) {
            const auto& f = in.path[i % in.path.size()];
            const M4 vp = bins ? DecideBinFrame(rig, tms, tfs, f, in.width, in.height, tb, binScr, nR)
                               : DecideTableFrame(rig, tms, tfs, f, in.width, in.height, tb);
            keptAt[i] = tb.kept;
            keysAt[i] = tb.keys;
            rig.BeginFrame();
            if (bins) SubmitBinFrame(rig, tms, vp, tb, binScr, nR, &logs, static_cast<std::uint32_t>(i));
            else SubmitTableFrame(rig, tms, vp, tb, &logs, static_cast<std::uint32_t>(i));
        }
        // Index the logs by (frame, object); one draw per kept object at most.
        std::map<std::pair<std::uint32_t, std::uint32_t>, const DrawLog*> byObject;
        for (const DrawLog& d : logs) {
            if (!byObject.emplace(std::make_pair(d.frame, d.object), &d).second) ++differing;  // drawn twice
        }
        for (std::size_t i = 0; i < F; ++i) {
            const auto& f = in.path[i % in.path.size()];
            const Cam world = PathCam(f);
            for (const std::uint32_t k : keptAt[i]) {
                ++draws;
                const std::uint32_t geom = rig.objects[k].geom;
                const TableMesh& own = *tms[geom];
                const StoredTable& file = fileTables[geom];
                const std::uint32_t key = keysAt[i][k];
                const std::uint8_t* row = TableRow(file, key);
                const auto hit = byObject.find(std::make_pair(static_cast<std::uint32_t>(i), k));
                const DrawLog* d = hit == byObject.end() ? nullptr : hit->second;
                if (d == nullptr) {
                    // Nothing drawn: the row must list no group (t145) or the bins must give no range (t147).
                    ++notDrawn;
                    bool empty = true;
                    if (!bins) {
                        for (std::uint32_t g = 0; g < file.groups && empty; ++g) empty = row[g] == 0;
                    } else {
                        const Cam eyeCam = ObjectCamOf(tfs[k], world);
                        empty = ReferenceBinRanges(own.bins, row, eyeCam.eye).empty();
                    }
                    if (!empty) ++differing;
                    continue;
                }
                if (d->key != key) { ++differing; continue; }
                if (!bins) {
                    // The buffers, the offset and the slot of this mesh's own table.
                    if (d->cmdBuf != own.cmdBuf || d->counterBuf != own.counterBuf || d->cmdBase != own.rowBase[key] ||
                        d->slot != key) {
                        ++differing;
                        continue;
                    }
                    // The GPU's copies: the run count of the row, and the groups its commands cover through this mesh's parts.
                    const auto want = RowRuns(row, own.sc->mesh.parts);
                    std::uint32_t n = 0;
                    gl.BindBuffer(kParameterBuffer, own.counterBuf);
                    gl.GetBufferSubData(kParameterBuffer, static_cast<GLintptr>(4) * key, 4, &n);
                    bool ok = n == want.size();
                    if (ok && n != 0) {
                        std::vector<std::uint32_t> cmd(std::size_t{ n } * 5, 0);
                        gl.BindBuffer(kIndirectBuffer, d->cmdBuf);
                        gl.GetBufferSubData(kIndirectBuffer, static_cast<GLintptr>(20) * d->cmdBase,
                                            static_cast<GLsizeiptr>(cmd.size() * 4), cmd.data());
                        std::vector<std::uint8_t> covered(file.groups, 0);
                        for (std::uint32_t c = 0; c < n; ++c) {
                            const std::uint32_t count = cmd[5 * c], first = cmd[5 * c + 2];
                            for (std::uint32_t g = 0; g < file.groups; ++g) {
                                if (own.sc->mesh.parts[g].first >= first && own.sc->mesh.parts[g].first < first + count) covered[g] = 1;
                            }
                        }
                        for (std::uint32_t g = 0; g < file.groups && ok; ++g) ok = (covered[g] != 0) == (row[g] != 0);
                    }
                    if (!ok) ++differing;
                } else {
                    // The bin ranges of the draw against the scalar reference for this mesh's bins and the row of its file.
                    const Cam eyeCam = ObjectCamOf(tfs[k], world);
                    const auto ref = ReferenceBinRanges(own.bins, row, eyeCam.eye);
                    std::vector<std::pair<std::uint32_t, std::uint32_t>> got;
                    for (std::size_t c = 0; c < d->binFirst.size(); ++c) got.push_back({ d->binFirst[c], d->binCount[c] });
    const bool same = RangeUnion(got) == RangeUnion(ref) && IndexTotal(got) == IndexTotal(ref);
                    if (!same) ++differing;
                }
            }
        }
    }
    std::printf("MIXED_CHECK differing=%llu draws=%llu not_drawn=%llu frames=%d meshes=%zu placed_meshes=%zu objects=%zu "
                "arms=t145,t147 inject_other_mesh=%d\n",
                static_cast<unsigned long long>(differing), static_cast<unsigned long long>(draws),
                static_cast<unsigned long long>(notDrawn), in.frames, in.specs.size(), placed.size(), rig.objects.size(),
                gInjectOtherMesh ? 1 : 0);
    return differing == 0 ? 0 : 1;
}

/// The id copies of a mesh for the drawn-pixel check: one vertex per triangle corner (no welding), the group of its
/// triangle as a float beside the position, and an identity element buffer. Draw order (the table arm t145) or binned
/// order (t147): the same index ranges as the arm's commands pick the same triangles.
struct IdVao {
    GLuint vao = 0, vbo = 0, ebo = 0;
    std::uint32_t verts = 0;
};

IdVao BuildIdVao(const MeshCpu& m, const std::vector<std::uint32_t>& triOrder) {
    // triOrder[j]: the draw position of the j-th triangle of this copy.
    std::vector<float> data;
    data.reserve(triOrder.size() * 3 * 4);
    for (const std::uint32_t d : triOrder) {
        for (int c = 0; c < 3; ++c) {
            const std::uint32_t v = m.indices[3 * std::size_t{ d } + c];
            data.push_back(m.positions[3 * std::size_t{ v }]);
            data.push_back(m.positions[3 * std::size_t{ v } + 1]);
            data.push_back(m.positions[3 * std::size_t{ v } + 2]);
            data.push_back(static_cast<float>(m.partOfTri[d]));
        }
    }
    IdVao out;
    out.verts = static_cast<std::uint32_t>(triOrder.size() * 3);
    std::vector<std::uint32_t> ident(out.verts);
    for (std::uint32_t i = 0; i < out.verts; ++i) ident[i] = i;
    gl.GenVertexArrays(1, &out.vao);
    gl.BindVertexArray(out.vao);
    out.vbo = MakeBuffer(kArrayBuffer, data.size() * 4, data.data(), kStaticDraw);
    gl.VertexAttribPointer(0, 3, kFloat, 0, 16, nullptr);
    gl.EnableVertexAttribArray(0);
    gl.VertexAttribPointer(1, 1, kFloat, 0, 16, reinterpret_cast<const void*>(std::size_t{ 12 }));
    gl.EnableVertexAttribArray(1);
    out.ebo = MakeBuffer(kElementBuffer, ident.size() * 4, ident.data(), kStaticDraw);
    gl.BindVertexArray(0);
    return out;
}

/// Id slots per object: id = object * kIdStride + group + 1 (0 = nothing). A mesh must have fewer groups than this.
constexpr std::uint32_t kIdStride = 65536;

/// --mode drawn_pixels_selfcheck (GL). Over the frames of one path (at least 32), the frustum-kept objects are drawn whole
/// into an id buffer: the exact reference. Each table arm then draws its own calls with the same arguments as the timed
/// loop (its command list or its bin ranges, its matrices, back-face culling, depth test) into its own id buffer. The only
/// difference is the program (ids) and the unwelded copy of the mesh, which carries the group of each triangle.
/// Per arm: the reference's groups that are not on the arm's screen, and the reference's pixels the arm does not show
/// (reported only, never a criterion). Checked: no group on an arm's screen lies outside the arm's own list (0 required).
int RunDrawnPixelsSelfCheck(const Args& a, const Window& win) {
    (void)win;
    const CheckScene in = LoadCheckScene(a);
    gInjectOtherMesh = false;
    SceneRig rig;
    rig.Init(in.desc, in.width, in.height);
    const TableMeshList tms = BuildTableMeshes(in.specs, ReadSettings(a), in.width, in.height);
    const std::vector<StoredTable> fileTables = ReadFileTables(in.specs);
    std::vector<Affine> tfs;
    for (const SceneObject& o : rig.objects) tfs.push_back(AffineFromModel(o.model));
    for (const auto& tm : tms) {
        if (tm->sc->partCount >= kIdStride - 1) Fail("a mesh has too many groups for the id slots");
    }
    // The id copies: draw order for t145, binned order for t147 (built once, before the frames).
    std::vector<IdVao> idDraw, idBin;
    for (const auto& tmp : tms) {
        const MeshCpu& m = tmp->sc->mesh;
        std::vector<std::uint32_t> drawOrder(m.partOfTri.size());
        for (std::uint32_t d = 0; d < drawOrder.size(); ++d) drawOrder[d] = d;
        idDraw.push_back(BuildIdVao(m, drawOrder));
        idBin.push_back(BuildIdVao(m, tmp->binDraw));
    }
    std::string err;
    const GLuint progIds = MakeProgram({ { kVertexShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define GROUP_VERT\n") },
                                         { kFragmentShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define GROUP_FRAG\n") } }, err);
    if (progIds == 0) Fail(err);
    const GLint mvpLoc = gl.GetUniformLocation(progIds, "mvp");
    const GLint baseLoc = gl.GetUniformLocation(progIds, "idBase");
    gl.UseProgram(progIds);

    // Three targets: the reference and the two arms (id texture and depth), as the timed loop's main target size.
    const int w = in.width, h = in.height;
    const std::size_t px = static_cast<std::size_t>(w) * static_cast<std::size_t>(h);
    GLuint refTex = MakeTexture(kR32UI, w, h, 1), refDepth = MakeTexture(kDepth32F, w, h, 1);
    const GLuint refFbo = MakeFbo(refTex, 0, refDepth);
    GLuint armTex = MakeTexture(kR32UI, w, h, 1), armDepth = MakeTexture(kDepth32F, w, h, 1);
    const GLuint armFbo = MakeFbo(armTex, 0, armDepth);
    const auto clear = [&](GLuint fbo) {
        gl.BindFramebuffer(kFramebuffer, fbo);
        gl.Viewport(0, 0, w, h);
        const GLuint zero[4] = { 0, 0, 0, 0 };
        gl.ClearBufferuiv(kColor, 0, zero);
        gl.Clear(kDepthBit);
    };
    std::vector<std::uint32_t> refIds(px), armIds(px);
    const auto readIds = [&](GLuint tex, std::vector<std::uint32_t>& out) {
        gl.BindTexture(kTexture2D, tex);
        gl.GetTexImage(kTexture2D, 0, kRedInteger, kUnsignedInt, out.data());
    };

    struct Tally {
        std::uint64_t refGroups = 0, hiddenGroups = 0, refPixels = 0, hiddenPixels = 0, tableHidden = 0, offList = 0;
        std::uint64_t armOnlyPixels = 0, armPixels = 0;
    };
    Tally tTable, tBins;
    const std::size_t idSlots = rig.objects.size() * kIdStride + 1;
    std::vector<std::uint8_t> refSeen(idSlots, 0), armSeen(idSlots, 0);  // flags, cleared per frame for the ids seen
    std::vector<std::uint32_t> refList, armList;                          // the ids seen this frame
    const std::size_t F = static_cast<std::size_t>(in.frames);
    for (const char* armName : { "t145", "t147" }) {
        const bool bins = std::string(armName) == "t147";
        Tally& tally = bins ? tBins : tTable;
        TableBufs tb;
        std::vector<BinScratch> binScr(rig.objects.size());
        for (std::size_t k = 0; k < rig.objects.size(); ++k) binScr[k].Reserve(tms[rig.objects[k].geom]->bins);
        std::vector<std::size_t> nR;
        for (std::size_t i = 0; i < F; ++i) {
            const auto& f = in.path[i % in.path.size()];
            const M4 vp = bins ? DecideBinFrame(rig, tms, tfs, f, w, h, tb, binScr, nR)
                               : DecideTableFrame(rig, tms, tfs, f, w, h, tb);
            // Reference: every kept object whole, one draw each, depth test and back-face culling as the arms.
            clear(refFbo);
            for (const std::uint32_t k : tb.kept) {
                const std::uint32_t geom = rig.objects[k].geom;
                gl.UseProgram(progIds);
                const M4 mvp = Mul(vp, rig.objects[k].model);
                gl.UniformMatrix4fv(mvpLoc, 1, 0, mvp.data());
                gl.Uniform1ui(baseLoc, k * kIdStride + 1);
                gl.BindVertexArray(idDraw[geom].vao);
                gl.DrawElements(kTriangles, static_cast<GLsizei>(idDraw[geom].verts), kUnsignedInt, nullptr);
            }
            readIds(refTex, refIds);
            // The arm's own draw calls, as the timed loop issues them.
            clear(armFbo);
            for (const std::uint32_t k : tb.kept) {
                const std::uint32_t geom = rig.objects[k].geom;
                const TableMesh& tm = *tms[geom];
                const M4 mvp = Mul(vp, rig.objects[k].model);
                gl.UseProgram(progIds);
                gl.UniformMatrix4fv(mvpLoc, 1, 0, mvp.data());
                gl.Uniform1ui(baseLoc, k * kIdStride + 1);
                if (bins) {
                    if (nR[k] == 0) continue;
                    gl.BindVertexArray(idBin[geom].vao);
                    gl.MultiDrawElements(kTriangles, binScr[k].counts.data(), kUnsignedInt, binScr[k].offsets.data(),
                                         static_cast<GLsizei>(nR[k]));
                } else {
                    // The timed loop's draw (DrawListMvp), with the id program and the unwelded copy of the mesh.
                    const std::uint32_t key = tb.keys[k];
                    gl.BindVertexArray(idDraw[geom].vao);
                    gl.BindBuffer(kIndirectBuffer, tm.cmdBuf);
                    gl.BindBuffer(kParameterBuffer, tm.counterBuf);
                    gl.MultiDrawElementsIndirectCount(kTriangles, kUnsignedInt,
                                                      reinterpret_cast<const void*>(std::size_t{ 20 } * tm.rowBase[key]),
                                                      static_cast<GLintptr>(4) * key, static_cast<GLsizei>(tm.rowCount[key]), 0);
                }
            }
            readIds(armTex, armIds);
            // Counting, untimed. An id names an object and a group; the intended list is that object's own row.
            refList.clear();
            armList.clear();
            for (std::size_t p = 0; p < px; ++p) {
                const std::uint32_t r = refIds[p], q = armIds[p];
                if (q != 0 && armSeen[q] == 0) { armSeen[q] = 1; armList.push_back(q); }
                if (q != 0) ++tally.armPixels;
                if (q != 0 && r == 0) ++tally.armOnlyPixels;
                if (r != 0) {
                    if (refSeen[r] == 0) { refSeen[r] = 1; refList.push_back(r); }
                    ++tally.refPixels;
                    if (q != r) ++tally.hiddenPixels;
                }
            }
            const auto intendedOf = [&](std::uint32_t id) {
                const std::uint32_t k = (id - 1) / kIdStride, g = (id - 1) % kIdStride;
                const std::uint32_t geom = rig.objects[k].geom;
                return g < fileTables[geom].groups && TableRow(fileTables[geom], tb.keys[k])[g] != 0;
            };
            for (const std::uint32_t id : refList) {
                ++tally.refGroups;
                if (armSeen[id] == 0) ++tally.hiddenGroups;
                if (!intendedOf(id)) ++tally.tableHidden;
            }
            for (const std::uint32_t id : armList) {
                if (!intendedOf(id)) ++tally.offList;
            }
            for (const std::uint32_t id : refList) refSeen[id] = 0;
            for (const std::uint32_t id : armList) armSeen[id] = 0;
        }
    }
    const auto pct = [](std::uint64_t part, std::uint64_t whole) { return whole == 0 ? 0.0 : 100.0 * static_cast<double>(part) / static_cast<double>(whole); };
    int failures = 0;
    const std::pair<const char*, const Tally*> rows[] = { { "t145", &tTable }, { "t147", &tBins } };
    for (const auto& row : rows) {
        const Tally& t = *row.second;
        std::printf("PIXEL_CHECK hidden_groups_pct=%.4f hidden_pixels_pct=%.4f arm=%s frames=%d visible_groups=%llu "
                    "hidden_groups=%llu visible_pixels=%llu hidden_pixels=%llu table_hidden_groups=%llu offlist_groups=%llu "
                    "arm_pixels=%llu arm_only_pixels=%llu\n",
                    pct(t.hiddenGroups, t.refGroups), pct(t.hiddenPixels, t.refPixels), row.first, in.frames,
                    static_cast<unsigned long long>(t.refGroups), static_cast<unsigned long long>(t.hiddenGroups),
                    static_cast<unsigned long long>(t.refPixels), static_cast<unsigned long long>(t.hiddenPixels),
                    static_cast<unsigned long long>(t.tableHidden), static_cast<unsigned long long>(t.offList),
                    static_cast<unsigned long long>(t.armPixels), static_cast<unsigned long long>(t.armOnlyPixels));
        if (t.offList != 0) ++failures;
    }
    return failures == 0 ? 0 : 1;
}

} // namespace

// The table checks of idea 168, run from the combined tool's main.
int RunTableMode(int argc, char** argv) {
    try {
        const Args a = ParseArgs(argc, argv);
        const std::string mode = a.Str("mode");
        if (mode == "tab_selfcheck") return RunSelfCheck();
        if (mode == "tab_table_selfcheck") return RunTableSelfCheck(a);
        if (mode == "tab_part_selfcheck") {
            if (!(a.Has("kind") && a.Str("kind").rfind("t1", 0) == 0)) Fail("tab_part_selfcheck needs --kind t145");
            return RunTableScenePartSelfCheck(a);
        }
        if (mode == "tab_rows_selfcheck" || mode == "tab_bins_selfcheck" || mode == "tab_mixed_selfcheck" ||
            mode == "tab_drawn_pixels_selfcheck") {
            Window win(static_cast<int>(a.Num("width", 1024)), static_cast<int>(a.Num("height", 1024)));
            if (win.blocked) {
                std::fprintf(stderr, "%s BLOCKED: GL %s without the indirect count draw\n", kTag, win.version.c_str());
                return kExitBlocked;
            }
            std::fprintf(stderr, "%s renderer: %s (GL %s)\n", kTag, win.renderer.c_str(), win.version.c_str());
            if (mode == "tab_rows_selfcheck") return RunTableRowsSelfCheck(a, win);
            if (mode == "tab_bins_selfcheck") return RunTableBinsSelfCheck(a, win);
            if (mode == "tab_mixed_selfcheck") return RunSceneMixedSelfCheck(a, win);
            return RunDrawnPixelsSelfCheck(a, win);
        }
        Fail("unknown table mode " + mode);
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}

} // namespace x168
