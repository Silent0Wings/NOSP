// Idea 169's sun pass (winner, frozen) copied into this tool, namespace x169. Copied from
// winning_ideas/169_scene_shadow_tables/cpp/src/nosp_x169_scene_shadow_tables.cpp lines 82-2476 (sha256 of that file is pinned in configs/).
// Changes from the copy: the shader names (nosp::x175sun), and RunSunMode below replaces the copied main.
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
        "objects", "views", "kind", "ref-cam", "table", "count", "seed", "eyes", "inject-other-mesh",
        "sun", "suns", "res", "scenes", "sub", "margin", "directions", "sun-motion" };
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

constexpr GLenum kLequal = 0x0203;
constexpr GLenum kSamplesPassed = 0x8914;
constexpr GLenum kDepthComponent = 0x1902;
constexpr int kSunMapRes = 4096;
constexpr int kOctaSide = 16;  // 146's dirBins
constexpr int kOctaSub = 6;    // sub-directions per cell side (6 x 6: decision of 2026-11-19)
constexpr int kOctaMargin = 1; // cells around a cell whose directions join its row (the safety margin)
constexpr double kPi = 3.14159265358979323846;

/// The unit direction towards the sun of --sun AZ,EL (degrees): AZ from +z towards +x, EL above the x-z plane.
V3 ParseSunDir(const std::string& s) {
    const auto p = Split(s, ',');
    if (p.size() != 2) Fail("--sun expects AZ,EL in degrees: " + s);
    const double az = std::strtod(p[0].c_str(), nullptr) * kPi / 180.0;
    const double el = std::strtod(p[1].c_str(), nullptr) * kPi / 180.0;
    if (!(el > 0.0 && el < kPi / 2.0)) Fail("--sun elevation must be above 0 and below 90 degrees");
    return Norm(V3{ static_cast<float>(std::cos(el) * std::sin(az)), static_cast<float>(std::sin(el)),
                    static_cast<float>(std::cos(el) * std::cos(az)) });
}

inline V3 TransformPoint(const M4& m, V3 p) {  // column-major, w = 1
    return { m[0] * p.x + m[4] * p.y + m[8] * p.z + m[12],
             m[1] * p.x + m[5] * p.y + m[9] * p.z + m[13],
             m[2] * p.x + m[6] * p.y + m[10] * p.z + m[14] };
}

/// The orthographic sun frame of a box seen along dir: view-projection, and the side of the square it covers (world units).
struct SunFrame {
    M4 vp{};
    float side = 0.0f;
};

SunFrame FrameOf(V3 dir, V3 lo, V3 hi) {
    const V3 centre = (lo + hi) * 0.5f;
    const float radius = Len(hi - lo) * 0.5f + 1.0e-3f;
    Cam cam;
    cam.eye = centre + dir * (2.0f * radius + 1.0f);
    cam.target = centre;
    cam.up = { 0, 1, 0 };
    if (std::fabs(dir.y) > 0.999f) cam.up = { 0, 0, 1 };
    const M4 view = ViewMatrix(cam);
    V3 mn{ 1e30f, 1e30f, 1e30f }, mx{ -1e30f, -1e30f, -1e30f };
    for (int c = 0; c < 8; ++c) {
        const V3 p{ (c & 1) ? hi.x : lo.x, (c & 2) ? hi.y : lo.y, (c & 4) ? hi.z : lo.z };
        const V3 v = TransformPoint(view, p);
        mn = { std::min(mn.x, v.x), std::min(mn.y, v.y), std::min(mn.z, v.z) };
        mx = { std::max(mx.x, v.x), std::max(mx.y, v.y), std::max(mx.z, v.z) };
    }
    const float half = 0.5f * std::max(mx.x - mn.x, mx.y - mn.y) * 1.0001f + 1.0e-4f;
    const float cx = 0.5f * (mn.x + mx.x), cy = 0.5f * (mn.y + mx.y);
    const float nearD = std::max(1.0e-3f, -mx.z - 0.01f * radius), farD = -mn.z + 0.01f * radius;
    const float l = cx - half, r = cx + half, b = cy - half, t = cy + half;
    const M4 proj = { 2.0f / (r - l), 0, 0, 0, 0, 2.0f / (t - b), 0, 0, 0, 0, -2.0f / (farD - nearD), 0,
                      -(r + l) / (r - l), -(t + b) / (t - b), -(farD + nearD) / (farD - nearD), 1 };
    SunFrame f;
    f.vp = Mul(proj, view);
    f.side = 2.0f * half;
    return f;
}

/// The smallest texel (world units) that the sun map of a box can have over 4096 sun directions spread over the sphere.
float FinestSceneTexel(V3 lo, V3 hi) {
    constexpr int kSamples = 4096;
    float best = 1.0e30f;
    for (int i = 0; i < kSamples; ++i) {
        const double z = 1.0 - 2.0 * (i + 0.5) / kSamples;  // Fibonacci sphere: an even spread
        const double phi = i * 2.399963229728653;
        const double r = std::sqrt(std::max(0.0, 1.0 - z * z));
        const V3 d{ static_cast<float>(r * std::cos(phi)), static_cast<float>(z), static_cast<float>(r * std::sin(phi)) };
        best = std::min(best, FrameOf(d, lo, hi).side);
    }
    return best / static_cast<float>(kSunMapRes);
}

/// One depth target (depth only, no colour attachment).
struct DepthTarget {
    GLuint tex = 0, fbo = 0;
    int res = 0;
};

DepthTarget MakeDepthTarget(int res) {
    DepthTarget t;
    t.res = res;
    t.tex = MakeTexture(kDepth32F, res, res, 1);
    gl.GenFramebuffers(1, &t.fbo);
    gl.BindFramebuffer(kFramebuffer, t.fbo);
    gl.FramebufferTexture2D(kFramebuffer, kDepthAttachment, kTexture2D, t.tex, 0);
    if (gl.CheckFramebufferStatus(kFramebuffer) != kFramebufferComplete) Fail("depth target incomplete");
    return t;
}

/// The depth-only program: misc.glsl's mesh draw with one matrix.
GLuint MakeDepthProgram(GLint& mvpLoc) {
    std::string err;
    const GLuint prog = MakeProgram({ { kVertexShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_VERT\n") },
                                      { kFragmentShader, WithDefines(nosp::x175sun::kSunMiscShaderSource, "#define DRAW_FRAG\n") } }, err);
    if (prog == 0) Fail(err);
    mvpLoc = gl.GetUniformLocation(prog, "mvp");
    return prog;
}

/// Starts a depth pass into the target's top-left res x res square: depth test on, depth writes on, back-face culling
/// on, depth cleared.
void BeginDepthPass(const DepthTarget& t, int res, GLuint prog, GLenum depthFunc) {
    gl.BindFramebuffer(kFramebuffer, t.fbo);
    gl.Viewport(0, 0, res, res);
    gl.Enable(kDepthTest);
    gl.DepthFunc(depthFunc);
    gl.DepthMask(1);
    gl.Enable(kCullFaceCap);
    gl.CullFace(kBack);
    gl.FrontFace(kCcw);
    gl.Clear(kDepthBit);
    gl.UseProgram(prog);
}

/// One mesh of the sun pass: its group-ordered index buffer (the parts of BuildMesh), its box and its group count.
struct ShadowMesh {
    GLuint vao = 0, vbo = 0, ebo = 0;
    std::vector<PartGpu> parts;
    std::uint32_t tris = 0, groups = 0;
    V3 lo, hi;
};

/// The grouped mesh of a mesh-table row, with the same groups as the scene's tables (idea 79's groups, max group from the row).
MeshCpu LoadGroupedMesh(const MeshSpec& sp, std::uint32_t& groupCount) {
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(sp.path);
    if (!loaded.ok || loaded.mesh.Empty()) Fail("mesh has no usable triangles: " + sp.path);
    const std::vector<Triangle>& tris = loaded.mesh.triangles;
    const nosp::x79::Topology topo = nosp::x79::AnalyseTopology(tris);
    const nosp::x79::Groups groups = nosp::x79::BuildGroups(tris, topo, sp.maxGroup);
    groupCount = static_cast<std::uint32_t>(groups.desc.size());
    return BuildMesh(tris, groups.groupOf, groups.desc.size());
}

ShadowMesh UploadShadowMesh(const MeshCpu& m, std::uint32_t groups) {
    ShadowMesh s;
    s.parts = m.parts;
    s.groups = groups;
    s.tris = static_cast<std::uint32_t>(m.indices.size() / 3);
    V3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
    for (std::size_t v = 0; v < m.positions.size(); v += 3) {
        const V3 p{ m.positions[v], m.positions[v + 1], m.positions[v + 2] };
        lo = { std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z) };
        hi = { std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z) };
    }
    s.lo = lo;
    s.hi = hi;
    gl.GenVertexArrays(1, &s.vao);
    gl.BindVertexArray(s.vao);
    s.vbo = MakeBuffer(kArrayBuffer, m.positions.size() * 4, m.positions.data(), kStaticDraw);
    gl.VertexAttribPointer(0, 3, kFloat, 0, 12, nullptr);
    gl.EnableVertexAttribArray(0);
    s.ebo = MakeBuffer(kElementBuffer, m.indices.size() * 4, m.indices.data(), kStaticDraw);
    gl.BindVertexArray(0);
    return s;
}

/// A scene for the sun pass: every mesh of the scene file (on the GPU), the objects, and the box of all objects.
struct SunScene {
    std::vector<ShadowMesh> meshes;
    SceneDesc desc;
    V3 lo, hi;
};

SunScene LoadSunScene(const std::string& scenePath, const std::vector<MeshSpec>& specs) {
    SunScene sc;
    sc.desc = ReadSceneFile(scenePath);
    if (specs.size() != sc.desc.meshPaths.size()) Fail("the mesh table and the scene file name different numbers of meshes");
    for (std::size_t i = 0; i < specs.size(); ++i) {
        if (specs[i].path != sc.desc.meshPaths[i]) Fail("the mesh table and the scene file disagree on mesh " + std::to_string(i));
        std::uint32_t groups = 0;
        const MeshCpu m = LoadGroupedMesh(specs[i], groups);
        sc.meshes.push_back(UploadShadowMesh(m, groups));
    }
    sc.lo = { 1e30f, 1e30f, 1e30f };
    sc.hi = { -1e30f, -1e30f, -1e30f };
    for (const SceneObject& o : sc.desc.objects) {
        if (o.geom >= sc.meshes.size()) Fail("object names a mesh that is not in the scene file");
        sc.lo = { std::min(sc.lo.x, o.lo[0]), std::min(sc.lo.y, o.lo[1]), std::min(sc.lo.z, o.lo[2]) };
        sc.hi = { std::max(sc.hi.x, o.hi[0]), std::max(sc.hi.y, o.hi[1]), std::max(sc.hi.z, o.hi[2]) };
    }
    return sc;
}

/// The depth pass of the sun for the listed objects, in the given order: each object's own buffers are bound before its
/// one call (the whole mesh). Returns the triangles drawn.
std::uint64_t DrawCasters(const SunScene& s, const M4& sunVp, const std::vector<std::uint32_t>& order, GLint mvpLoc) {
    std::uint64_t tris = 0;
    for (const std::uint32_t id : order) {
        const SceneObject& o = s.desc.objects[id];
        const ShadowMesh& m = s.meshes[o.geom];
        const M4 mvp = Mul(sunVp, o.model);
        gl.UniformMatrix4fv(mvpLoc, 1, 0, mvp.data());
        gl.BindVertexArray(m.vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * m.tris), kUnsignedInt, nullptr);
        tris += m.tris;
    }
    return tris;
}

/// The depth values of a target (untimed; selfchecks only).
std::vector<float> ReadDepth(const DepthTarget& t) {
    std::vector<float> d(static_cast<std::size_t>(t.res) * static_cast<std::size_t>(t.res));
    gl.BindTexture(kTexture2D, t.tex);
    gl.GetTexImage(kTexture2D, 0, kDepthComponent, kFloat, d.data());
    return d;
}

/// --mode shadow_selfcheck --scene FILE --meshes FILE [--sun AZ,EL] [--res N] (GL). The two-order check of step 2: every
/// object drawn forward and reversed into the sun map; the two depth maps must be identical (0 differing texels).
int RunShadowSelfCheck(const Args& a) {
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    const SunScene sc = LoadSunScene(a.Str("scene"), specs);
    const V3 sun = ParseSunDir(a.Has("sun") ? a.Str("sun") : std::string("30,50"));
    const int res = static_cast<int>(a.Num("res", kSunMapRes));
    const SunFrame frame = FrameOf(sun, sc.lo, sc.hi);
    GLint mvpLoc = -1;
    const GLuint prog = MakeDepthProgram(mvpLoc);
    const DepthTarget target = MakeDepthTarget(res);
    const std::size_t n = sc.desc.objects.size();
    std::vector<std::uint32_t> fwd(n), rev(n);
    for (std::size_t i = 0; i < n; ++i) {
        fwd[i] = static_cast<std::uint32_t>(i);
        rev[i] = static_cast<std::uint32_t>(n - 1 - i);
    }
    BeginDepthPass(target, res, prog, kLess);
    DrawCasters(sc, frame.vp, fwd, mvpLoc);
    const std::vector<float> a0 = ReadDepth(target);
    BeginDepthPass(target, res, prog, kLess);
    DrawCasters(sc, frame.vp, rev, mvpLoc);
    const std::vector<float> a1 = ReadDepth(target);
    std::size_t differ = 0, covered = 0;
    for (std::size_t i = 0; i < a0.size(); ++i) {
        if (a0[i] != a1[i]) ++differ;
        if (a0[i] < 1.0f) ++covered;
    }
    gl.BindFramebuffer(kFramebuffer, 0);
    std::printf("%s SHADOW_ORDER_CHECK objects=%zu meshes=%zu res=%d side=%.4f covered_texels=%zu differing_texels=%zu\n",
                kTag, n, sc.meshes.size(), res, static_cast<double>(frame.side), covered, differ);
    return differ == 0 ? 0 : 1;
}

/// Octahedral cell of a direction on a kOctaSide x kOctaSide grid (146's CellOf folding, without the shell).
int OctaCell(V3 d) {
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

/// The unit direction of a point (u, v) of the square [-1, 1]^2: the inverse of OctaCell's folding.
V3 OctaDir(double u, double v) {
    double px = u, py = v;
    double z = 1.0 - std::fabs(u) - std::fabs(v);
    if (z < 0.0) {
        px = (u >= 0.0 ? 1.0 : -1.0) * (1.0 - std::fabs(v));
        py = (v >= 0.0 ? 1.0 : -1.0) * (1.0 - std::fabs(u));
        z = -(1.0 - std::fabs(px) - std::fabs(py));
    }
    const double len = std::sqrt(px * px + py * py + z * z);
    return { static_cast<float>(px / len), static_cast<float>(py / len), static_cast<float>(z / len) };
}

/// The groups of one mesh that own a texel of a depth map of the mesh alone, seen along dir (146's labels). The map is a
/// square of res x res over the mesh's own box, res = side / texel (at least 16, at most the target). Returns one flag per
/// group; res and capped (the map would need more than the target) are set.
std::vector<std::uint8_t> OwnersAlone(const ShadowMesh& m, const DepthTarget& t, GLuint prog, GLint mvpLoc, V3 dir,
                                      float texel, const std::vector<GLuint>& queries, int& res, bool& capped) {
    const SunFrame f = FrameOf(dir, m.lo, m.hi);
    const double want = std::ceil(static_cast<double>(f.side) / static_cast<double>(texel));
    capped = want > static_cast<double>(t.res);
    res = static_cast<int>(std::clamp(want, 16.0, static_cast<double>(t.res)));
    BeginDepthPass(t, res, prog, kLequal);
    gl.UniformMatrix4fv(mvpLoc, 1, 0, f.vp.data());
    gl.BindVertexArray(m.vao);
    gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * m.tris), kUnsignedInt, nullptr);  // the prepass: every group
    gl.DepthMask(0);
    for (std::uint32_t g = 0; g < m.groups; ++g) {
        const PartGpu& p = m.parts[g];
        if (p.count == 0) continue;
        gl.BeginQuery(kSamplesPassed, queries[g]);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(p.count), kUnsignedInt,
                        reinterpret_cast<const void*>(static_cast<std::uintptr_t>(p.first) * 4u));
        gl.EndQuery(kSamplesPassed);
    }
    gl.DepthMask(1);
    std::vector<std::uint8_t> owns(m.groups, 0);
    for (std::uint32_t g = 0; g < m.groups; ++g) {
        if (m.parts[g].count == 0) continue;
        std::uint64_t samples = 0;
        gl.GetQueryObjectui64v(queries[g], kQueryResult, &samples);
        owns[g] = samples > 0 ? 1 : 0;
    }
    return owns;
}

/// The finest texel of the scenes listed (comma separated scene texts), in world units. The objects are rigid, so
/// mesh units are world units.
float SceneTexelOf(const std::string& scenesList) {
    float texel = 1.0e30f;
    for (const std::string& path : Split(scenesList, ',')) {
        const SceneDesc d = ReadSceneFile(path);
        V3 lo{ 1e30f, 1e30f, 1e30f }, hi{ -1e30f, -1e30f, -1e30f };
        for (const SceneObject& o : d.objects) {
            lo = { std::min(lo.x, o.lo[0]), std::min(lo.y, o.lo[1]), std::min(lo.z, o.lo[2]) };
            hi = { std::max(hi.x, o.hi[0]), std::max(hi.y, o.hi[1]), std::max(hi.z, o.hi[2]) };
        }
        const float t = FinestSceneTexel(lo, hi);
        texel = std::min(texel, t);
        std::printf("%s scene %s: finest texel %.6f\n", kTag, path.c_str(), static_cast<double>(t));
    }
    return texel;
}

/// The table file of one mesh: 8 bytes magic, int32 cells, int32 groups, int32 sub-directions per side, then cells x
/// groups uint8 (1 = draw the group).
constexpr char kSunTableMagic[9] = "X169SUN1";

/// --mode fill_table --meshes FILE --mesh K --scenes S10.txt,S40.txt,S160.txt --out FILE [--sub 4] (GL, untimed).
int RunFillTable(const Args& a) {
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    const std::size_t k = static_cast<std::size_t>(a.Need("mesh"));
    if (k >= specs.size()) Fail("--mesh is outside the mesh table");
    const int sub = static_cast<int>(a.Num("sub", kOctaSub));
    if (sub < 1 || sub > 16) Fail("--sub must be 1..16");
    const int margin = static_cast<int>(a.Num("margin", kOctaMargin));
    if (margin < 0 || margin > 4) Fail("--margin must be 0..4 cells");
    const float texel = SceneTexelOf(a.Str("scenes"));
    std::uint32_t groups = 0;
    const MeshCpu m = LoadGroupedMesh(specs[k], groups);
    const ShadowMesh sm = UploadShadowMesh(m, groups);
    GLint mvpLoc = -1;
    const GLuint prog = MakeDepthProgram(mvpLoc);
    const DepthTarget target = MakeDepthTarget(kSunMapRes);
    std::vector<GLuint> queries(groups, 0);
    gl.GenQueries(static_cast<GLsizei>(groups), queries.data());
    const int n = kOctaSide;
    std::vector<std::uint8_t> rows(static_cast<std::size_t>(n * n) * groups, 0);
    std::size_t capHits = 0, renders = 0;
    int maxRes = 0;
    const auto t0 = std::chrono::steady_clock::now();
    for (int cell = 0; cell < n * n; ++cell) {
        const int iu = cell % n, iv = cell / n;
        // The safety margin: the sub-grid of the cell and of the cells within `margin` steps of it, inside the square.
        for (int dj = -margin; dj <= margin; ++dj) {
            for (int di = -margin; di <= margin; ++di) {
                const int ii = iu + di, jj = iv + dj;
                if (ii < 0 || jj < 0 || ii >= n || jj >= n) continue;
                for (int b = 0; b < sub; ++b) {
                    for (int c = 0; c < sub; ++c) {
                        const double u = -1.0 + (ii + (c + 0.5) / sub) * 2.0 / n;
                        const double v = -1.0 + (jj + (b + 0.5) / sub) * 2.0 / n;
                        int res = 0;
                        bool capped = false;
                        const std::vector<std::uint8_t> owns =
                            OwnersAlone(sm, target, prog, mvpLoc, OctaDir(u, v), texel, queries, res, capped);
                        capHits += capped ? 1 : 0;
                        maxRes = std::max(maxRes, res);
                        ++renders;
                        for (std::uint32_t g = 0; g < groups; ++g) {
                            std::uint8_t& dst = rows[static_cast<std::size_t>(cell) * groups + g];
                            dst = static_cast<std::uint8_t>(dst | owns[g]);
                        }
                    }
                }
            }
        }
    }
    gl.Finish();
    const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    gl.DeleteQueries(static_cast<GLsizei>(groups), queries.data());
    gl.BindFramebuffer(kFramebuffer, 0);
    std::string out;
    out.append(kSunTableMagic, 8);
    const std::int32_t head[4] = { static_cast<std::int32_t>(n * n), static_cast<std::int32_t>(groups), sub, margin };
    out.append(reinterpret_cast<const char*>(head), sizeof(head));
    out.append(reinterpret_cast<const char*>(rows.data()), rows.size());
    WriteBytes(a.Str("out"), out.data(), out.size());
    std::size_t kept = 0;
    for (const std::uint8_t v : rows) kept += v;
    std::printf("%s FILL_DONE mesh=%zu groups=%u cells=%d sub=%d renders=%zu texel=%.6f max_res=%d capped=%zu "
                "kept_share_pct=%.2f seconds=%.2f\n",
                kTag, k, groups, n * n, sub, renders, static_cast<double>(texel), maxRes, capHits,
                100.0 * static_cast<double>(kept) / static_cast<double>(std::max<std::size_t>(rows.size(), 1)), seconds);
    return 0;
}

/// --mode fill_selfcheck --meshes FILE --mesh K --scenes LIST --table FILE [--directions 200] [--seed S] (GL, untimed).
/// Random sun directions (uniform on the sphere, mesh frame). Each one's own groups (rendered alone at the fill's texel)
/// must all be in the row of its cell. Wrongly dropped groups are counted and reported.
int RunFillSelfCheck(const Args& a) {
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    const std::size_t k = static_cast<std::size_t>(a.Need("mesh"));
    if (k >= specs.size()) Fail("--mesh is outside the mesh table");
    const float texel = SceneTexelOf(a.Str("scenes"));
    const std::vector<char> raw = ReadBytes(a.Str("table"));
    if (raw.size() < 24 || std::memcmp(raw.data(), kSunTableMagic, 8) != 0) Fail("not a sun table (magic X169SUN1)");
    std::int32_t head[4] = { 0, 0, 0, 0 };
    std::memcpy(head, raw.data() + 8, 16);
    const int cells = head[0];
    const std::uint32_t groups = static_cast<std::uint32_t>(head[1]);
    if (raw.size() != 24 + static_cast<std::size_t>(cells) * groups) Fail("sun table size does not match its header");
    const std::uint8_t* rows = reinterpret_cast<const std::uint8_t*>(raw.data() + 24);
    std::uint32_t meshGroups = 0;
    const MeshCpu m = LoadGroupedMesh(specs[k], meshGroups);
    if (meshGroups != groups) Fail("the table has " + std::to_string(groups) + " groups, the mesh " + std::to_string(meshGroups));
    const ShadowMesh sm = UploadShadowMesh(m, meshGroups);
    GLint mvpLoc = -1;
    const GLuint prog = MakeDepthProgram(mvpLoc);
    const DepthTarget target = MakeDepthTarget(kSunMapRes);
    std::vector<GLuint> queries(groups, 0);
    gl.GenQueries(static_cast<GLsizei>(groups), queries.data());
    const int count = static_cast<int>(a.Num("directions", 200));
    std::mt19937 rng(static_cast<std::uint32_t>(a.Num("seed", 169)));
    std::normal_distribution<double> gauss(0.0, 1.0);
    std::size_t wrongly = 0, withDrop = 0, ownedTotal = 0, keptTotal = 0;
    for (int i = 0; i < count; ++i) {
        const V3 d = Norm(V3{ static_cast<float>(gauss(rng)), static_cast<float>(gauss(rng)), static_cast<float>(gauss(rng)) });
        const int cell = OctaCell(d);
        int res = 0;
        bool capped = false;
        const std::vector<std::uint8_t> owns = OwnersAlone(sm, target, prog, mvpLoc, d, texel, queries, res, capped);
        const std::uint8_t* row = rows + static_cast<std::size_t>(cell) * groups;
        std::size_t drop = 0;
        for (std::uint32_t g = 0; g < groups; ++g) {
            keptTotal += row[g];
            if (owns[g] != 0) {
                ++ownedTotal;
                if (row[g] == 0) ++drop;
            }
        }
        wrongly += drop;
        withDrop += drop > 0 ? 1 : 0;
    }
    gl.Finish();
    gl.DeleteQueries(static_cast<GLsizei>(groups), queries.data());
    gl.BindFramebuffer(kFramebuffer, 0);
    const double total = static_cast<double>(std::max<std::size_t>(1, static_cast<std::size_t>(count) * groups));
    // Reported only (owner's rule: wrongly dropped parts are never a pass or fail). Both counts are summed over the
    // directions (group-direction pairs). Exit 0 whenever the check ran.
    std::printf("%s FILL_CHECK mesh=%zu directions=%d wrongly_dropped_groups=%zu of_visible_groups=%zu "
                "kept_share_pct=%.2f\n",
                kTag, k, count, wrongly, ownedTotal, 100.0 * static_cast<double>(keptTotal) / total);
    (void)withDrop;
    return 0;
}

// ---- idea 169 step 4: the sun pass (scene mode) ----------------------------------------------------------------
// Winner 162's tuned light-frustum test, copied (x162_tuned.hpp): boxes as structure-of-arrays (centre and half extent,
// padded to 8), one plane-outer pass per plane, branch-free; AVX2 (8 boxes per step, separate multiply and add, no FMA)
// and the scalar reference. The sun's six planes are the clip planes of the sun's orthographic view-projection; per
// object they are moved into the object's frame (R^T n, n . t + d), so the group boxes stay in the mesh frame.

enum class Kernel { Scalar, Avx2 };

/// Six planes, a point is inside a plane when n . x + d >= 0 (the layout of 162's Planes).
struct SunPlanes {
    float n[6][3]{};
    float d[6]{};
};

/// The clip planes of an orthographic view-projection (w = 1): x, y and z in [-1, 1]. M4 is column-major.
SunPlanes PlanesOfVp(const M4& vp) {
    float r[4][4];
    for (int row = 0; row < 4; ++row) {
        for (int col = 0; col < 4; ++col) r[row][col] = vp[static_cast<std::size_t>(col * 4 + row)];
    }
    SunPlanes p;
    for (int a = 0; a < 3; ++a) {
        for (int s = 0; s < 2; ++s) {
            const int k = 2 * a + s;
            const float sign = s == 0 ? 1.0f : -1.0f;
            for (int c = 0; c < 3; ++c) p.n[k][c] = r[3][c] + sign * r[a][c];
            p.d[k] = r[3][3] + sign * r[a][3];
        }
    }
    return p;
}

/// The world planes in an object's frame: x = R p + t gives n' = R^T n and d' = n . t + d.
SunPlanes ObjectPlanes(const SunPlanes& w, const M4& m) {
    SunPlanes p;
    const float tx = m[12], ty = m[13], tz = m[14];
    for (int k = 0; k < 6; ++k) {
        const float* n = w.n[k];
        for (int i = 0; i < 3; ++i) {
            p.n[k][i] = m[static_cast<std::size_t>(i * 4 + 0)] * n[0] + m[static_cast<std::size_t>(i * 4 + 1)] * n[1] +
                        m[static_cast<std::size_t>(i * 4 + 2)] * n[2];
        }
        p.d[k] = n[0] * tx + n[1] * ty + n[2] * tz + w.d[k];
    }
    return p;
}

/// A world direction in an object's frame: R^T v (the rotation part of the model, no translation).
V3 ObjectDirOf(const M4& m, V3 v) {
    return { m[0] * v.x + m[1] * v.y + m[2] * v.z, m[4] * v.x + m[5] * v.y + m[6] * v.z, m[8] * v.x + m[9] * v.y + m[10] * v.z };
}

/// The sun direction (unit, towards the sun) of azimuth and elevation in degrees: the same convention as ParseSunDir.
V3 SunDirAt(double azDeg, double elDeg) {
    const double az = azDeg * kPi / 180.0, el = elDeg * kPi / 180.0;
    return Norm(V3{ static_cast<float>(std::cos(el) * std::sin(az)), static_cast<float>(std::sin(el)),
                    static_cast<float>(std::cos(el) * std::cos(az)) });
}

// The structure-of-arrays boxes of one mesh (162's BoxSoA).
struct BoxSoA {
    int count = 0;
    int padded = 0;
    std::vector<float> cx, cy, cz, hx, hy, hz;
};

inline int PaddedCount(int n) { return (n + 7) & ~7; }

/// lohi: six floats per group (lo x y z, hi x y z), converted once to centre and half extent.
inline void BuildBoxSoA(const std::vector<float>& lohi, int count, BoxSoA& out) {
    out.count = count;
    out.padded = PaddedCount(count);
    const auto size = static_cast<std::size_t>(out.padded);
    out.cx.assign(size, 0.0f);
    out.cy.assign(size, 0.0f);
    out.cz.assign(size, 0.0f);
    out.hx.assign(size, 0.0f);
    out.hy.assign(size, 0.0f);
    out.hz.assign(size, 0.0f);
    for (int g = 0; g < count; ++g) {
        const float* b = lohi.data() + 6 * static_cast<std::size_t>(g);
        const auto i = static_cast<std::size_t>(g);
        out.cx[i] = 0.5f * (b[0] + b[3]);
        out.cy[i] = 0.5f * (b[1] + b[4]);
        out.cz[i] = 0.5f * (b[2] + b[5]);
        out.hx[i] = 0.5f * (b[3] - b[0]);
        out.hy[i] = 0.5f * (b[4] - b[1]);
        out.hz[i] = 0.5f * (b[5] - b[2]);
    }
}

// Clears the keep bits past n in the last chunk.
inline void FinishKeep(std::uint8_t* keep, int n) {
    const int chunks = (n + 7) / 8;
    const int rest = n & 7;
    if (rest != 0) keep[chunks - 1] &= static_cast<std::uint8_t>((1u << rest) - 1u);
}

// Reference kernel: plane-outer, one box at a time, the same operations as the AVX2 kernel.
inline void TestPlanesScalar(const SunPlanes& p, const float* cx, const float* cy, const float* cz, const float* hx,
                             const float* hy, const float* hz, int n, std::uint8_t* keep) {
    const int chunks = (n + 7) / 8;
    for (int c = 0; c < chunks; ++c) keep[c] = 0xFFu;
    for (int k = 0; k < 6; ++k) {
        const float nx = p.n[k][0], ny = p.n[k][1], nz = p.n[k][2], d = p.d[k];
        const float sx = nx >= 0.0f ? 1.0f : -1.0f, sy = ny >= 0.0f ? 1.0f : -1.0f, sz = nz >= 0.0f ? 1.0f : -1.0f;
        for (int i = 0; i < n; ++i) {
            const float px = cx[i] + sx * hx[i];
            const float py = cy[i] + sy * hy[i];
            const float pz = cz[i] + sz * hz[i];
            const float t = ((nx * px + ny * py) + nz * pz) + d;
            const std::uint8_t in = (t < 0.0f) ? 0u : 1u;
            keep[i >> 3] &= static_cast<std::uint8_t>(~((in ^ 1u) << (i & 7)));
        }
    }
    FinishKeep(keep, n);
}

#if defined(__AVX2__)
// AVX2 kernel: the same six planes, eight boxes per step. Multiply and add are separate instructions (no FMA), in the
// reference's order, so every lane equals the scalar result.
inline void TestPlanesAvx2(const SunPlanes& p, const float* cx, const float* cy, const float* cz, const float* hx, const float* hy,
                           const float* hz, int n, std::uint8_t* keep) {
    const int chunks = (n + 7) / 8;
    for (int c = 0; c < chunks; ++c) keep[c] = 0xFFu;
    const __m256 zero = _mm256_setzero_ps();
    for (int k = 0; k < 6; ++k) {
        const float nx = p.n[k][0], ny = p.n[k][1], nz = p.n[k][2], d = p.d[k];
        const __m256 vnx = _mm256_set1_ps(nx), vny = _mm256_set1_ps(ny), vnz = _mm256_set1_ps(nz), vd = _mm256_set1_ps(d);
        const __m256 vsx = _mm256_set1_ps(nx >= 0.0f ? 1.0f : -1.0f);
        const __m256 vsy = _mm256_set1_ps(ny >= 0.0f ? 1.0f : -1.0f);
        const __m256 vsz = _mm256_set1_ps(nz >= 0.0f ? 1.0f : -1.0f);
        for (int c = 0; c < chunks; ++c) {
            const int i = 8 * c;
            const __m256 px = _mm256_add_ps(_mm256_loadu_ps(cx + i), _mm256_mul_ps(vsx, _mm256_loadu_ps(hx + i)));
            const __m256 py = _mm256_add_ps(_mm256_loadu_ps(cy + i), _mm256_mul_ps(vsy, _mm256_loadu_ps(hy + i)));
            const __m256 pz = _mm256_add_ps(_mm256_loadu_ps(cz + i), _mm256_mul_ps(vsz, _mm256_loadu_ps(hz + i)));
            __m256 t = _mm256_add_ps(_mm256_mul_ps(vnx, px), _mm256_mul_ps(vny, py));
            t = _mm256_add_ps(t, _mm256_mul_ps(vnz, pz));
            t = _mm256_add_ps(t, vd);
            // not (t < 0): inside this plane (NaN counts as inside, as in the scalar kernel)
            const int in = _mm256_movemask_ps(_mm256_cmp_ps(t, zero, _CMP_NLT_UQ));
            keep[c] &= static_cast<std::uint8_t>(in);
        }
    }
    FinishKeep(keep, n);
}
#endif

// Whether the AVX2 kernel exists in this build and the processor and OS run it (cpuid and XGETBV).
inline bool Avx2Usable() {
#if defined(__AVX2__) && defined(_MSC_VER)
    int info[4] = { 0, 0, 0, 0 };
    __cpuid(info, 1);
    const bool osxsave = (info[2] & (1 << 27)) != 0, avx = (info[2] & (1 << 28)) != 0;
    if (!osxsave || !avx) return false;
    const unsigned long long xcr0 = _xgetbv(0);
    if ((xcr0 & 6ull) != 6ull) return false;
    __cpuidex(info, 7, 0);
    return (info[1] & (1 << 5)) != 0;
#else
    return false;
#endif
}

// The lowest set bit of a non-zero byte.
inline int LowestBit(unsigned w) {
#if defined(_MSC_VER)
    unsigned long r = 0;
    _BitScanForward(&r, w);
    return static_cast<int>(r);
#else
    return __builtin_ctz(w);
#endif
}

inline void TestPlanes(Kernel kernel, const SunPlanes& p, const BoxSoA& b, std::uint8_t* keep) {
#if defined(__AVX2__)
    if (kernel == Kernel::Avx2) {
        TestPlanesAvx2(p, b.cx.data(), b.cy.data(), b.cz.data(), b.hx.data(), b.hy.data(), b.hz.data(), b.count, keep);
        return;
    }
#endif
    (void)kernel;
    TestPlanesScalar(p, b.cx.data(), b.cy.data(), b.cz.data(), b.hx.data(), b.hy.data(), b.hz.data(), b.count, keep);
}

/// Kept groups as runs of consecutive groups (first group, group count), appended. Groups come out ascending.
void EmitRuns(const std::uint8_t* keep, int n, std::vector<std::uint32_t>& first, std::vector<std::uint32_t>& count) {
    const int chunks = (n + 7) / 8;
    std::int64_t end = -1;  // one past the last group of the run this object is building
    for (int c = 0; c < chunks; ++c) {
        unsigned w = keep[c];
        while (w != 0u) {
            const int g = 8 * c + LowestBit(w);
            w &= w - 1u;
            if (g == end && !count.empty()) {
                ++count.back();
            } else {
                first.push_back(static_cast<std::uint32_t>(g));
                count.push_back(1);
            }
            end = g + 1;
        }
    }
}

/// One stored sun table (the file of --mode fill_table): cells x groups bytes, 1 = the group is drawn for the cell.
struct SunTable {
    int cells = 0;
    std::uint32_t groups = 0;
    std::vector<std::uint8_t> rows;
};

SunTable ReadSunTable(const std::string& path) {
    const std::vector<char> raw = ReadBytes(path);
    if (raw.size() < 24 || std::memcmp(raw.data(), kSunTableMagic, 8) != 0) Fail("not a sun table (magic X169SUN1): " + path);
    std::int32_t head[4] = { 0, 0, 0, 0 };
    std::memcpy(head, raw.data() + 8, 16);
    SunTable t;
    t.cells = head[0];
    t.groups = static_cast<std::uint32_t>(head[1]);
    if (t.cells != kOctaSide * kOctaSide) Fail("sun table has the wrong cell count: " + path);
    if (raw.size() != 24 + static_cast<std::size_t>(t.cells) * t.groups) Fail("sun table size does not match its header: " + path);
    t.rows.assign(reinterpret_cast<const std::uint8_t*>(raw.data() + 24), reinterpret_cast<const std::uint8_t*>(raw.data() + raw.size()));
    return t;
}

inline const std::uint8_t* SunRow(const SunTable& t, std::uint32_t cell) {
    return t.rows.data() + static_cast<std::size_t>(cell) * t.groups;
}

/// One mesh of the sun pass: the GPU copy of its grouped mesh, its groups' boxes, its sun table and the command list of
/// every table row (uploaded once, before the timed loop). Commands: count, instances, first index, base vertex, base
/// instance (= the first group of the run), as DrawElementsIndirectCommand.
struct SunMesh {
    ShadowMesh sm;
    BoxSoA boxes;
    SunTable table;
    std::vector<std::uint32_t> cmds;
    std::vector<std::uint32_t> rowBase, rowCount;
    GLuint cmdBuf = 0, counterBuf = 0;
};

void BuildSunCommands(SunMesh& m) {
    const std::vector<PartGpu>& parts = m.sm.parts;
    const std::uint32_t groups = m.sm.groups;
    for (std::uint32_t g = 0; g + 1 < groups; ++g) {
        if (parts[g + 1].first != parts[g].first + parts[g].count) Fail("the parts of a mesh are not contiguous");
    }
    m.cmds.clear();
    m.rowBase.assign(static_cast<std::size_t>(m.table.cells), 0);
    m.rowCount.assign(static_cast<std::size_t>(m.table.cells), 0);
    for (int cell = 0; cell < m.table.cells; ++cell) {
        const std::uint8_t* row = SunRow(m.table, static_cast<std::uint32_t>(cell));
        const auto c = static_cast<std::size_t>(cell);
        m.rowBase[c] = static_cast<std::uint32_t>(m.cmds.size() / 5);
        std::uint32_t g = 0;
        while (g < groups) {
            if (row[g] == 0) {
                ++g;
                continue;
            }
            const std::uint32_t first = g;
            std::uint32_t count = 0;
            while (g < groups && row[g] != 0) {
                count += parts[g].count;
                ++g;
            }
            m.cmds.insert(m.cmds.end(), { count, 1u, parts[first].first, 0u, first });
            ++m.rowCount[c];
        }
    }
    m.cmdBuf = MakeBuffer(kIndirectBuffer, std::max<std::size_t>(m.cmds.size(), 1) * 4, m.cmds.data(), kStaticDraw);
    m.counterBuf = MakeBuffer(kParameterBuffer, static_cast<std::size_t>(m.table.cells) * 4, m.rowCount.data(), kStaticDraw);
}

SunMesh LoadSunMesh(const MeshSpec& sp) {
    if (sp.table == "-") Fail("the sun pass needs a sun table for every mesh: " + sp.path);
    SunMesh m;
    std::uint32_t groups = 0;
    const MeshCpu cpu = LoadGroupedMesh(sp, groups);
    m.sm = UploadShadowMesh(cpu, groups);
    std::vector<float> lohi(std::size_t{ 6 } * groups, 0.0f);
    for (std::uint32_t g = 0; g < groups; ++g) {
        const PartGpu& p = cpu.parts[g];
        if (p.count == 0) continue;  // an empty group: a point box at the origin, it draws nothing
        float lo[3] = { 1e30f, 1e30f, 1e30f }, hi[3] = { -1e30f, -1e30f, -1e30f };
        for (std::uint32_t i = p.first; i < p.first + p.count; ++i) {
            const std::uint32_t v = cpu.indices[i];
            for (std::size_t c = 0; c < 3; ++c) {
                const float x = cpu.positions[3 * std::size_t{ v } + c];
                lo[c] = std::min(lo[c], x);
                hi[c] = std::max(hi[c], x);
            }
        }
        for (std::size_t c = 0; c < 3; ++c) {
            lohi[6 * std::size_t{ g } + c] = lo[c];
            lohi[6 * std::size_t{ g } + 3 + c] = hi[c];
        }
    }
    BuildBoxSoA(lohi, static_cast<int>(groups), m.boxes);
    m.table = ReadSunTable(sp.table);
    if (m.table.groups != groups) {
        Fail("sun table has " + std::to_string(m.table.groups) + " groups, the mesh " + std::to_string(groups) + ": " + sp.table);
    }
    BuildSunCommands(m);
    return m;
}

/// The world of the sun pass: every mesh of the scene file (with its table), the objects, the box of all objects.
struct SunWorld {
    std::vector<SunMesh> meshes;
    SceneDesc desc;
    V3 lo{}, hi{};
    std::size_t maxKeepBytes = 1;
};

SunWorld LoadSunWorld(const std::string& scenePath, const std::vector<MeshSpec>& specs) {
    SunWorld w;
    w.desc = ReadSceneFile(scenePath);
    if (specs.size() != w.desc.meshPaths.size()) Fail("the mesh table and the scene file name different numbers of meshes");
    for (std::size_t i = 0; i < specs.size(); ++i) {
        if (specs[i].path != w.desc.meshPaths[i]) Fail("the mesh table and the scene file disagree on mesh " + std::to_string(i));
        w.meshes.push_back(LoadSunMesh(specs[i]));
        w.maxKeepBytes = std::max(w.maxKeepBytes, static_cast<std::size_t>(w.meshes.back().boxes.padded / 8 + 1));
    }
    w.lo = { 1e30f, 1e30f, 1e30f };
    w.hi = { -1e30f, -1e30f, -1e30f };
    for (const SceneObject& o : w.desc.objects) {
        if (o.geom >= w.meshes.size()) Fail("object names a mesh that is not in the scene file");
        w.lo = { std::min(w.lo.x, o.lo[0]), std::min(w.lo.y, o.lo[1]), std::min(w.lo.z, o.lo[2]) };
        w.hi = { std::max(w.hi.x, o.hi[0]), std::max(w.hi.y, o.hi[1]), std::max(w.hi.z, o.hi[2]) };
    }
    return w;
}

enum class SunArm { ShadowAll, GrpTuned, GrpTunedB, TSun };

SunArm ArmOf(const std::string& name) {
    if (name == "shadow_all") return SunArm::ShadowAll;
    if (name == "grp_frustum_tuned") return SunArm::GrpTuned;
    if (name == "grp_frustum_tuned_b") return SunArm::GrpTunedB;
    if (name == "t_sun") return SunArm::TSun;
    Fail("unknown sun arm " + name);
    return SunArm::ShadowAll;
}

/// One frame's decision: the sun's view, each object's matrix, and the arm's own choice (table cell or kept runs).
struct SunDecision {
    SunFrame frame;
    std::vector<M4> mvp;                              // per object: sun view-projection times its model
    std::vector<std::uint32_t> key;                   // per object: its table cell (t_sun)
    std::vector<std::uint32_t> runFirst, runCount;    // grp arms: kept groups as runs (first group, group count)
    std::vector<std::size_t> runBegin;                // per object: its first run; one more entry at the end
    std::vector<std::uint8_t> keep;                   // scratch: keep bits of one object
    std::uint64_t lookups = 0;                        // t_sun: table lookups this frame
};

/// The decision of one frame. The sun is one direction for the frame; no state is kept between frames.
void DecideSunFrame(const SunWorld& w, V3 sunDir, SunArm arm, Kernel kernel, SunDecision& d) {
    d.frame = FrameOf(sunDir, w.lo, w.hi);
    const SunPlanes wp = PlanesOfVp(d.frame.vp);
    const std::size_t n = w.desc.objects.size();
    if (d.keep.size() < w.maxKeepBytes) d.keep.assign(w.maxKeepBytes, 0);
    d.mvp.resize(n);
    d.key.resize(n);
    d.runFirst.clear();
    d.runCount.clear();
    d.runBegin.assign(n + 1, 0);
    d.lookups = 0;
    for (std::size_t k = 0; k < n; ++k) {
        const SceneObject& o = w.desc.objects[k];
        const SunMesh& m = w.meshes[o.geom];
        d.runBegin[k] = d.runFirst.size();
        d.mvp[k] = Mul(d.frame.vp, o.model);
        if (arm == SunArm::TSun) {
            d.key[k] = static_cast<std::uint32_t>(OctaCell(ObjectDirOf(o.model, sunDir)));
            ++d.lookups;
        } else if (arm == SunArm::GrpTuned || arm == SunArm::GrpTunedB) {
            const SunPlanes op = ObjectPlanes(wp, o.model);
            TestPlanes(kernel, op, m.boxes, d.keep.data());
            EmitRuns(d.keep.data(), m.boxes.count, d.runFirst, d.runCount);
        }
    }
    d.runBegin[n] = d.runFirst.size();
}

/// Optional record of one t_sun draw (checks only): the object, its own mesh, the mesh whose buffers were drawn, the cell.
struct SunDrawRecord {
    std::uint32_t obj = 0, ownGeom = 0, drawnGeom = 0, cell = 0;
};

/// Set by --inject-other-mesh 1 (checks only, never in a timed run): t_sun draws the next mesh's buffers for an object.
bool gSunInjectOtherMesh = false;

/// The depth draws of one frame for the arm: the clear, then each object's own draw call(s). The caller binds the target.
void SubmitSunFrame(const SunWorld& w, SunArm arm, const SunDecision& d, GLint mvpLoc, std::vector<SunDrawRecord>* log) {
    gl.Clear(kDepthBit);
    for (std::size_t k = 0; k < w.desc.objects.size(); ++k) {
        const SceneObject& o = w.desc.objects[k];
        const SunMesh& own = w.meshes[o.geom];
        gl.UniformMatrix4fv(mvpLoc, 1, 0, d.mvp[k].data());
        if (arm == SunArm::ShadowAll) {
            gl.BindVertexArray(own.sm.vao);
            gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * own.sm.tris), kUnsignedInt, nullptr);
        } else if (arm == SunArm::TSun) {
            const std::uint32_t drawnGeom = (gSunInjectOtherMesh && w.meshes.size() > 1) ? (o.geom + 1) % w.meshes.size() : o.geom;
            const SunMesh& m = w.meshes[drawnGeom];
            const std::uint32_t cell = d.key[k];
            if (log != nullptr) log->push_back(SunDrawRecord{ static_cast<std::uint32_t>(k), o.geom, drawnGeom, cell });
            const std::uint32_t count = m.rowCount[cell];
            if (count == 0) continue;
            gl.BindVertexArray(m.sm.vao);
            gl.BindBuffer(kIndirectBuffer, m.cmdBuf);
            gl.BindBuffer(kParameterBuffer, m.counterBuf);
            // The maximum draw count is the row's own command count (the parameter buffer holds the same count).
            gl.MultiDrawElementsIndirectCount(kTriangles, kUnsignedInt,
                                              reinterpret_cast<const void*>(std::size_t{ 20 } * m.rowBase[cell]),
                                              static_cast<GLintptr>(4) * static_cast<GLintptr>(cell), static_cast<GLsizei>(count), 0);
        } else {
            gl.BindVertexArray(own.sm.vao);
            for (std::size_t r = d.runBegin[k]; r < d.runBegin[k + 1]; ++r) {
                const std::uint32_t g0 = d.runFirst[r], gc = d.runCount[r];
                const std::uint32_t first = own.sm.parts[g0].first;
                const std::uint32_t endIdx = own.sm.parts[g0 + gc - 1].first + own.sm.parts[g0 + gc - 1].count;
                gl.DrawElements(kTriangles, static_cast<GLsizei>(endIdx - first), kUnsignedInt,
                                reinterpret_cast<const void*>(static_cast<std::uintptr_t>(first) * 4u));
            }
        }
    }
}

/// The groups an arm draws of one object in one frame, one flag per group (untimed: stats and checks only).
void DrawnFlags(const SunWorld& w, SunArm arm, const SunDecision& d, std::size_t k, std::vector<std::uint8_t>& out) {
    const SunMesh& m = w.meshes[w.desc.objects[k].geom];
    out.assign(m.sm.groups, 0);
    if (arm == SunArm::ShadowAll) {
        std::fill(out.begin(), out.end(), std::uint8_t{ 1 });
    } else if (arm == SunArm::TSun) {
        const std::uint8_t* row = SunRow(m.table, d.key[k]);
        for (std::uint32_t g = 0; g < m.sm.groups; ++g) out[g] = row[g] != 0 ? 1 : 0;
    } else {
        for (std::size_t r = d.runBegin[k]; r < d.runBegin[k + 1]; ++r) {
            for (std::uint32_t g = d.runFirst[r]; g < d.runFirst[r] + d.runCount[r]; ++g) out[g] = 1;
        }
    }
}

/// The exact reference of one sun (untimed). For every object and group: full = the group owns a texel of the sun map
/// with every caster drawn; alone = the group owns a texel with its own object alone drawn. full is a subset of alone.
/// One GL_SAMPLES_PASSED query per group (depth writes off, LEQUAL), a batch per object.
struct SunRef {
    std::vector<std::vector<std::uint8_t>> full, alone;
};

void OwnersBatch(const SunMesh& m, std::vector<GLuint>& q, std::vector<std::uint8_t>& owns) {
    const std::uint32_t G = m.sm.groups;
    owns.assign(G, 0);
    for (std::uint32_t g = 0; g < G; ++g) {
        const PartGpu& p = m.sm.parts[g];
        if (p.count == 0) continue;
        gl.BeginQuery(kSamplesPassed, q[g]);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(p.count), kUnsignedInt,
                        reinterpret_cast<const void*>(static_cast<std::uintptr_t>(p.first) * 4u));
        gl.EndQuery(kSamplesPassed);
    }
    for (std::uint32_t g = 0; g < G; ++g) {
        if (m.sm.parts[g].count == 0) continue;
        std::uint64_t samples = 0;
        gl.GetQueryObjectui64v(q[g], kQueryResult, &samples);
        owns[g] = samples > 0 ? 1 : 0;
    }
}

SunRef ReferenceOwners(const SunWorld& w, const SunDecision& d, GLint mvpLoc, const DepthTarget& t, GLuint prog) {
    SunRef r;
    const std::size_t n = w.desc.objects.size();
    std::uint32_t maxG = 1;
    for (const SunMesh& m : w.meshes) maxG = std::max(maxG, m.sm.groups);
    std::vector<GLuint> q(maxG, 0);
    gl.GenQueries(static_cast<GLsizei>(maxG), q.data());
    r.full.resize(n);
    r.alone.resize(n);
    // full: every caster drawn into the map
    BeginDepthPass(t, t.res, prog, kLess);
    for (std::size_t k = 0; k < n; ++k) {
        const SunMesh& m = w.meshes[w.desc.objects[k].geom];
        gl.UniformMatrix4fv(mvpLoc, 1, 0, d.mvp[k].data());
        gl.BindVertexArray(m.sm.vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * m.sm.tris), kUnsignedInt, nullptr);
    }
    gl.DepthMask(0);
    gl.DepthFunc(kLequal);
    for (std::size_t k = 0; k < n; ++k) {
        const SunMesh& m = w.meshes[w.desc.objects[k].geom];
        gl.UniformMatrix4fv(mvpLoc, 1, 0, d.mvp[k].data());
        gl.BindVertexArray(m.sm.vao);
        OwnersBatch(m, q, r.full[k]);
    }
    // alone: one object at a time
    for (std::size_t k = 0; k < n; ++k) {
        const SunMesh& m = w.meshes[w.desc.objects[k].geom];
        BeginDepthPass(t, t.res, prog, kLess);
        gl.UniformMatrix4fv(mvpLoc, 1, 0, d.mvp[k].data());
        gl.BindVertexArray(m.sm.vao);
        gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * m.sm.tris), kUnsignedInt, nullptr);
        gl.DepthMask(0);
        gl.DepthFunc(kLequal);
        OwnersBatch(m, q, r.alone[k]);
    }
    gl.DepthMask(1);
    gl.DepthFunc(kLess);
    gl.DeleteQueries(static_cast<GLsizei>(maxG), q.data());
    return r;
}

/// The sun direction of frame i: the azimuth moves by motion degrees per frame (0 = a fixed sun).
V3 SunAtFrame(double az0, double el0, double motion, int i) {
    return SunDirAt(az0 + motion * static_cast<double>(i), el0);
}

/// --mode scene --scene FILE --path FILE --meshes FILE --sun AZ,EL [--sun-motion DEG] [--res N] --arms LIST
///   --frames N --warmup W --repeats R --order-seed S --out CSV --stats-out CSV [--allow-battery]
/// The timed sun pass: the shadow map of one sun (depth only) drawn with each arm's own choice per object. The camera
/// path file is read only for its frame count check (it does not move the sun, the sun is fixed unless --sun-motion).
int RunSunScene(const Args& a, const Window& win) {
    static const std::set<std::string> known = { "shadow_all", "grp_frustum_tuned", "grp_frustum_tuned_b", "t_sun" };
    const int frames = static_cast<int>(a.Need("frames"));
    const int warmup = static_cast<int>(a.Need("warmup")), repeats = static_cast<int>(a.Need("repeats"));
    const std::uint32_t orderSeed = static_cast<std::uint32_t>(a.Need("order-seed"));
    if (frames < 1 || repeats < 1 || warmup < 0) Fail("bad --frames, --repeats or --warmup");
    std::vector<std::string> arms;
    const std::string list = a.Str("arms");
    for (std::size_t p = 0; p <= list.size();) {
        const std::size_t c = list.find(',', p);
        const std::string name = list.substr(p, c == std::string::npos ? std::string::npos : c - p);
        if (known.count(name) == 0) Fail("unknown sun arm " + name);
        arms.push_back(name);
        if (c == std::string::npos) break;
        p = c + 1;
    }
    const std::vector<std::array<float, 6>> path = ReadScenePath(a.Str("path"));
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    const std::vector<std::string> sunParts = Split(a.Str("sun"), ',');
    if (sunParts.size() != 2) Fail("--sun expects AZ,EL in degrees");
    const double az0 = std::strtod(sunParts[0].c_str(), nullptr), el0 = std::strtod(sunParts[1].c_str(), nullptr);
    if (!(el0 > 0.0 && el0 < 90.0)) Fail("--sun elevation must be above 0 and below 90 degrees");
    const double motion = a.Has("sun-motion") ? static_cast<double>(a.Num("sun-motion", 0)) : 0.0;
    const int res = static_cast<int>(a.Num("res", kSunMapRes));
    if (res < 64 || res > 8192) Fail("--res must be 64..8192");
    const int power = nosp::tools::AcLineStatus();
    if (power != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power; plug in or pass --allow-battery\n", kTag);
        return 3;
    }
    const SunWorld w = LoadSunWorld(a.Str("scene"), specs);
    GLint mvpLoc = -1;
    const GLuint prog = MakeDepthProgram(mvpLoc);
    const DepthTarget target = MakeDepthTarget(res);
    const Kernel kernel = Avx2Usable() ? Kernel::Avx2 : Kernel::Scalar;
    std::fprintf(stderr, "%s sun pass: %zu objects, %zu meshes, res %d, kernel %s, path frames %zu\n", kTag,
                 w.desc.objects.size(), w.meshes.size(), res, kernel == Kernel::Avx2 ? "avx2" : "scalar", path.size());

    std::ofstream csv(a.Str("out"));
    if (!csv) Fail("cannot write " + a.Str("out"));
    csv << "# tool=nosp_x169_scene_shadow_tables mode=scene\n# renderer=" << win.renderer << "\n# gl_version=" << win.version
        << "\n# scene=" << a.Str("scene") << "\n# meshes=" << a.Str("meshes") << "\n# sun_az_deg=" << az0 << "\n# sun_el_deg=" << el0
        << "\n# sun_motion_deg_per_frame=" << motion << "\n# res=" << res << "\n# kernel=" << (kernel == Kernel::Avx2 ? "avx2" : "scalar")
        << "\n# frames_per_sample=" << frames << "\n# objects=" << w.desc.objects.size() << "\n";
    csv << "round,phase,arm,frames,gpu_ns_per_frame,submit_ns_per_frame,decide_ns_per_frame,frame_ns,lookups_per_frame,runs_per_frame\n";

    std::mt19937 rng(orderSeed);
    SunDecision dec;
    const bool twins = std::find(arms.begin(), arms.end(), "grp_frustum_tuned") != arms.end() &&
                       std::find(arms.begin(), arms.end(), "grp_frustum_tuned_b") != arms.end();
    GLuint q = 0;
    gl.GenQueries(1, &q);
    for (int round = 0; round < warmup + repeats; ++round) {
        std::vector<std::vector<std::string>> units;
        for (const std::string& n : arms) {
            if (twins && (n == "grp_frustum_tuned" || n == "grp_frustum_tuned_b")) continue;
            units.push_back({ n });
        }
        if (twins) {
            units.push_back(round % 2 == 0 ? std::vector<std::string>{ "grp_frustum_tuned", "grp_frustum_tuned_b" }
                                           : std::vector<std::string>{ "grp_frustum_tuned_b", "grp_frustum_tuned" });
        }
        std::shuffle(units.begin(), units.end(), rng);
        std::vector<std::string> order;
        for (const auto& u : units) order.insert(order.end(), u.begin(), u.end());
        for (const std::string& name : order) {
            const SunArm arm = ArmOf(name);
            BeginDepthPass(target, res, prog, kLess);
            double decideNs = 0.0, submitNs = 0.0;
            std::uint64_t lookups = 0, runs = 0;
            gl.BeginQuery(kTimeElapsed, q);
            for (int i = 0; i < frames; ++i) {
                const auto t0 = std::chrono::steady_clock::now();
                DecideSunFrame(w, SunAtFrame(az0, el0, motion, i), arm, kernel, dec);
                const auto t1 = std::chrono::steady_clock::now();
                SubmitSunFrame(w, arm, dec, mvpLoc, nullptr);
                const auto t2 = std::chrono::steady_clock::now();
                decideNs += std::chrono::duration<double, std::nano>(t1 - t0).count();
                submitNs += std::chrono::duration<double, std::nano>(t2 - t1).count();
                lookups += dec.lookups;
                runs += dec.runFirst.size();
            }
            gl.EndQuery(kTimeElapsed);
            std::uint64_t gpuNs = 0;
            gl.GetQueryObjectui64v(q, kQueryResult, &gpuNs);
            const double n = frames;
            const double gpu = static_cast<double>(gpuNs) / n, submit = submitNs / n, decide = decideNs / n;
            const double frame = std::max(gpu, submit) + decide;
            csv << round << "," << (round < warmup ? "warm" : "timed") << "," << name << "," << frames << "," << gpu << ","
                << submit << "," << decide << "," << frame << "," << static_cast<double>(lookups) / n << ","
                << static_cast<double>(runs) / n << "\n";
        }
    }
    gl.DeleteQueries(1, &q);
    csv.flush();
    if (!csv) Fail("write failed: " + a.Str("out"));
    csv.close();

    // Untimed stats: sampled frames of the sun's motion (a fixed sun has one), every arm, against the exact reference.
    const int samples = motion == 0.0 ? 1 : std::min(frames, 4);
    struct ArmStats {
        double objects = 0, groups = 0, tris = 0, wrongly = 0, hidden = 0, owned = 0, total = 0;
    };
    std::vector<ArmStats> st(arms.size());
    std::uint64_t kernelDiffer = 0, kernelGroups = 0;
    std::vector<std::uint8_t> flags, scalarKeep, avxKeep;
    for (int s = 0; s < samples; ++s) {
        const int f = s * frames / samples;
        const V3 sunDir = SunAtFrame(az0, el0, motion, f);
        DecideSunFrame(w, sunDir, SunArm::ShadowAll, kernel, dec);
        const SunRef ref = ReferenceOwners(w, dec, mvpLoc, target, prog);
        for (std::size_t ai = 0; ai < arms.size(); ++ai) {
            const SunArm arm = ArmOf(arms[ai]);
            DecideSunFrame(w, sunDir, arm, kernel, dec);
            ArmStats& a2 = st[ai];
            for (std::size_t k = 0; k < w.desc.objects.size(); ++k) {
                const SunMesh& m = w.meshes[w.desc.objects[k].geom];
                DrawnFlags(w, arm, dec, k, flags);
                bool any = false;
                for (std::uint32_t g = 0; g < m.sm.groups; ++g) {
                    const bool drawn = flags[g] != 0;
                    any = any || drawn;
                    if (drawn) {
                        a2.groups += 1;
                        a2.tris += m.sm.parts[g].count / 3.0;
                    }
                    if (!drawn && ref.full[k][g] != 0) a2.wrongly += 1;
                    if (!drawn && ref.alone[k][g] != 0 && ref.full[k][g] == 0) a2.hidden += 1;
                }
                a2.objects += any ? 1 : 0;
                a2.total += m.sm.groups;
                for (std::uint32_t g = 0; g < m.sm.groups; ++g) a2.owned += ref.full[k][g];
            }
#if defined(__AVX2__)
            if (arm == SunArm::GrpTuned && Avx2Usable()) {
                for (std::size_t k = 0; k < w.desc.objects.size(); ++k) {
                    const SunMesh& m = w.meshes[w.desc.objects[k].geom];
                    const SunPlanes op = ObjectPlanes(PlanesOfVp(dec.frame.vp), w.desc.objects[k].model);
                    scalarKeep.assign(static_cast<std::size_t>(m.boxes.padded / 8) + 1, 0);
                    avxKeep.assign(static_cast<std::size_t>(m.boxes.padded / 8) + 1, 0);
                    TestPlanesScalar(op, m.boxes.cx.data(), m.boxes.cy.data(), m.boxes.cz.data(), m.boxes.hx.data(),
                                     m.boxes.hy.data(), m.boxes.hz.data(), m.boxes.count, scalarKeep.data());
                    TestPlanesAvx2(op, m.boxes.cx.data(), m.boxes.cy.data(), m.boxes.cz.data(), m.boxes.hx.data(),
                                   m.boxes.hy.data(), m.boxes.hz.data(), m.boxes.count, avxKeep.data());
                    for (std::uint32_t g = 0; g < m.sm.groups; ++g) {
                        const bool x = ((scalarKeep[g >> 3] >> (g & 7)) & 1u) != 0;
                        const bool y = ((avxKeep[g >> 3] >> (g & 7)) & 1u) != 0;
                        kernelDiffer += x != y ? 1 : 0;
                        kernelGroups += 1;
                    }
                }
            }
        }
    }
#endif
    std::ofstream sout(a.Str("stats-out"));
    if (!sout) Fail("cannot write " + a.Str("stats-out"));
    sout << "# tool=nosp_x169_scene_shadow_tables mode=scene stats (untimed)\n# sun_az_deg=" << az0 << "\n# sun_el_deg=" << el0
         << "\n# sun_motion_deg_per_frame=" << motion << "\n# frames_sampled=" << samples << "\n# res=" << res << "\n";
    sout << "# wrongly_dropped = dropped groups that own a texel of the full scene's sun map (the error).\n"
         << "# hidden_by_other = dropped groups that own a texel alone but not in the full scene (harmless, listed apart).\n";
    sout << "arm,objects_drawn_per_frame,groups_drawn_per_frame,triangles_drawn_per_frame,groups_total_per_frame,"
            "owned_groups_per_frame,wrongly_dropped_groups_per_frame,hidden_by_other_groups_per_frame\n";
    const double ns = static_cast<double>(samples);
    for (std::size_t ai = 0; ai < arms.size(); ++ai) {
        const ArmStats& s = st[ai];
        sout << arms[ai] << "," << s.objects / ns << "," << s.groups / ns << "," << s.tris / ns << "," << s.total / ns << ","
             << s.owned / ns << "," << s.wrongly / ns << "," << s.hidden / ns << "\n";
    }
    sout << "kernel_avx2_vs_scalar_differing_groups=" << kernelDiffer << " of " << kernelGroups << "\n";
    gl.BindFramebuffer(kFramebuffer, 0);
    return 0;
}

/// --mode shadow_pixels_selfcheck --scene FILE --meshes FILE [--suns "AZ,EL;AZ,EL;AZ,EL"] [--res N] (GL).
/// The depth each arm really writes (its own draw calls) against the map with every caster drawn, per sun.
/// shadow_all and grp_frustum_tuned must give 0 differing texels (an error otherwise); t_sun is reported.
int RunShadowPixelsCheck(const Args& a) {
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    const SunWorld w = LoadSunWorld(a.Str("scene"), specs);
    const int res = static_cast<int>(a.Num("res", kSunMapRes));
    const std::string suns = a.Has("suns") ? a.Str("suns") : std::string("222.3910,51.3306;169.2327,59.1306;116.5798,36.0340");
    GLint mvpLoc = -1;
    const GLuint prog = MakeDepthProgram(mvpLoc);
    const DepthTarget target = MakeDepthTarget(res);
    const Kernel kernel = Avx2Usable() ? Kernel::Avx2 : Kernel::Scalar;
    const std::size_t texels = static_cast<std::size_t>(res) * static_cast<std::size_t>(res);
    int status = 0;
    SunDecision dec;
    for (const std::string& pair : Split(suns, ';')) {
        const std::vector<std::string> p = Split(pair, ',');
        if (p.size() != 2) Fail("--suns expects AZ,EL pairs separated by ';'");
        const V3 sunDir = SunDirAt(std::strtod(p[0].c_str(), nullptr), std::strtod(p[1].c_str(), nullptr));
        DecideSunFrame(w, sunDir, SunArm::ShadowAll, kernel, dec);
        BeginDepthPass(target, res, prog, kLess);
        SubmitSunFrame(w, SunArm::ShadowAll, dec, mvpLoc, nullptr);
        const std::vector<float> reference = ReadDepth(target);
        const SunRef ref = ReferenceOwners(w, dec, mvpLoc, target, prog);
        std::uint64_t owned = 0;
        for (std::size_t k = 0; k < w.desc.objects.size(); ++k) {
            for (const std::uint8_t v : ref.full[k]) owned += v;
        }
        for (const SunArm arm : { SunArm::ShadowAll, SunArm::GrpTuned, SunArm::TSun }) {
            DecideSunFrame(w, sunDir, arm, kernel, dec);
            BeginDepthPass(target, res, prog, kLess);
            SubmitSunFrame(w, arm, dec, mvpLoc, nullptr);
            const std::vector<float> depth = ReadDepth(target);
            std::size_t differ = 0;
            for (std::size_t i = 0; i < texels; ++i) differ += depth[i] != reference[i] ? 1 : 0;
            std::uint64_t wrongly = 0;
            std::vector<std::uint8_t> flags;
            for (std::size_t k = 0; k < w.desc.objects.size(); ++k) {
                DrawnFlags(w, arm, dec, k, flags);
                for (std::size_t g = 0; g < flags.size(); ++g) wrongly += (flags[g] == 0 && ref.full[k][g] != 0) ? 1 : 0;
            }
            const char* name = arm == SunArm::ShadowAll ? "shadow_all" : arm == SunArm::GrpTuned ? "grp_frustum_tuned" : "t_sun";
            std::printf("%s SHADOW_CHECK arm=%s sun=%s differing_texels_pct=%.4f wrongly_dropped_groups_pct=%.4f\n", kTag, name,
                        pair.c_str(), 100.0 * static_cast<double>(differ) / static_cast<double>(texels),
                        owned == 0 ? 0.0 : 100.0 * static_cast<double>(wrongly) / static_cast<double>(owned));
            if (arm != SunArm::TSun && differ != 0) status = 1;
        }
    }
    gl.BindFramebuffer(kFramebuffer, 0);
    return status;
}

/// --mode scene_mixed_selfcheck --scene FILE --meshes FILE [--sun AZ,EL] [--inject-other-mesh 1] (GL).
/// Each object's t_sun draw is decoded from the GPU's own command buffer (read back, untimed) and must draw the groups of
/// its OWN mesh's row. With --inject-other-mesh 1 the draws use the next mesh's buffers: the count must then be above 0.
int RunSunMixedCheck(const Args& a) {
    const std::vector<MeshSpec> specs = ReadMeshTable(a.Str("meshes"));
    const SunWorld w = LoadSunWorld(a.Str("scene"), specs);
    const std::vector<std::string> p = Split(a.Has("sun") ? a.Str("sun") : std::string("222.3910,51.3306"), ',');
    if (p.size() != 2) Fail("--sun expects AZ,EL");
    const V3 sunDir = SunDirAt(std::strtod(p[0].c_str(), nullptr), std::strtod(p[1].c_str(), nullptr));
    const bool inject = a.Has("inject-other-mesh") && a.Num("inject-other-mesh", 0) != 0;
    gSunInjectOtherMesh = inject;
    const Kernel kernel = Avx2Usable() ? Kernel::Avx2 : Kernel::Scalar;
    GLint mvpLoc = -1;
    const GLuint prog = MakeDepthProgram(mvpLoc);
    const int res = 1024;
    const DepthTarget target = MakeDepthTarget(res);
    SunDecision dec;
    DecideSunFrame(w, sunDir, SunArm::TSun, kernel, dec);
    std::vector<SunDrawRecord> log;
    BeginDepthPass(target, res, prog, kLess);
    SubmitSunFrame(w, SunArm::TSun, dec, mvpLoc, &log);
    gSunInjectOtherMesh = false;
    // The GPU's commands and counts, read back (untimed).
    std::vector<std::vector<std::uint32_t>> cmdHost(w.meshes.size()), countHost(w.meshes.size());
    for (std::size_t mi = 0; mi < w.meshes.size(); ++mi) {
        const SunMesh& m = w.meshes[mi];
        cmdHost[mi].assign(m.cmds.size(), 0);
        countHost[mi].assign(m.rowCount.size(), 0);
        gl.BindBuffer(kIndirectBuffer, m.cmdBuf);
        gl.GetBufferSubData(kIndirectBuffer, 0, static_cast<GLsizeiptr>(m.cmds.size() * 4), cmdHost[mi].data());
        gl.BindBuffer(kParameterBuffer, m.counterBuf);
        gl.GetBufferSubData(kParameterBuffer, 0, static_cast<GLsizeiptr>(countHost[mi].size() * 4), countHost[mi].data());
    }
    std::size_t differing = 0, badCount = 0;
    std::vector<std::uint8_t> drawn;
    for (const SunDrawRecord& r : log) {
        const SunMesh& own = w.meshes[r.ownGeom];
        const SunMesh& got = w.meshes[r.drawnGeom];
        const std::uint32_t G = own.sm.groups;
        drawn.assign(G, 0);
        if (countHost[r.drawnGeom][r.cell] != got.rowCount[r.cell]) ++badCount;
        for (std::uint32_t c = 0; c < got.rowCount[r.cell]; ++c) {
            const std::size_t at = 5 * (std::size_t{ got.rowBase[r.cell] } + c);
            const std::uint32_t count = cmdHost[r.drawnGeom][at];
            const std::uint32_t first = cmdHost[r.drawnGeom][at + 2];
            const std::uint32_t base = cmdHost[r.drawnGeom][at + 4];
            if (base >= got.sm.groups || got.sm.parts[base].first != first) {
                drawn.assign(G, 2);
                break;
            }
            std::uint32_t covered = 0, g = base;
            while (covered < count && g < got.sm.groups) {
                if (g < G) drawn[g] = 1;
                covered += got.sm.parts[g].count;
                ++g;
            }
        }
        const std::uint8_t* row = SunRow(own.table, r.cell);
        bool same = true;
        for (std::uint32_t g = 0; g < G && same; ++g) same = (row[g] != 0) == (drawn[g] == 1);
        if (!same) ++differing;
    }
    gl.BindFramebuffer(kFramebuffer, 0);
    std::printf("%s MIXED_CHECK differing=%zu objects=%zu meshes=%zu inject=%d count_mismatch=%zu\n", kTag, differing,
                log.size(), w.meshes.size(), inject ? 1 : 0, badCount);
    if (!inject) return differing == 0 && badCount == 0 ? 0 : 1;
    return differing > 0 ? 0 : 1;  // the teeth: the injected draws must differ from their own rows
}

} // namespace

// The sun modes (idea 169's checks), run from the combined tool's main. The 169 timed scene mode is not exposed here:
// the combined timed mode comes in its own step.
int RunSunMode(int argc, char** argv) {
    try {
        const Args a = ParseArgs(argc, argv);
        const std::string mode = a.Str("mode");
        if (mode == "sun_selfcheck") return RunSelfCheck();
        if (mode == "sun_shadow_selfcheck" || mode == "sun_shadow_pixels_selfcheck" || mode == "sun_mixed_selfcheck") {
            Window win(1024, 1024);  // the GL context; the sun maps have their own size
            if (win.blocked) {
                std::fprintf(stderr, "%s BLOCKED: GL %s without the indirect count draw\n", kTag, win.version.c_str());
                return kExitBlocked;
            }
            std::fprintf(stderr, "%s renderer: %s (GL %s)\n", kTag, win.renderer.c_str(), win.version.c_str());
            if (mode == "sun_shadow_selfcheck") return RunShadowSelfCheck(a);
            if (mode == "sun_shadow_pixels_selfcheck") return RunShadowPixelsCheck(a);
            return RunSunMixedCheck(a);
        }
        Fail("unknown sun mode " + mode);
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s %s\n", kTag, e.what());
        return 2;
    }
}

} // namespace x169
