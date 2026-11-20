// ---- steps 3 and 4 (idea 175): the combined frame (--mode frame) and its checks ---------------------------------------
// Included by nosp_x175_scene_combined.cpp, after the copied winner bodies, before main().
//
// One frame = the sun's shadow pass (depth only, into the sun map), then the camera pass (colour and depth, the
// shaded program: diffuse plus one lookup into the sun map). Every arm pays the same shading cost.
// Arms (camera list / sun list):
//   plain       frustum (CPU, whole objects)        all casters         (A/A twin: plain_b, identical code)
//   all_all     every object                        all casters
//   comb_a      onion4 (171: per-object cache, GPU network on a miss)  t_sun (169: per-object table row)
//   comb_b      t145 (168: stored table by eye key) t_sun
//   only_171    onion4                              all casters
//   only_168    t145                                all casters
//   only_169    frustum                             t_sun
// The camera's list and the sun's list are independent: the sun pass never reads the camera list.
//
// Timing (as 171's scene mode): per sample, `frames` consecutive frames of the path from empty caches. Per frame the
// host decides both passes (timed: decide), then submits both passes (timed: submit). One GPU timer query covers the
// sample's submits. Frame time = max(GPU, submit) + decide, per frame. Every cost is inside: the sun row lookup, the
// cache zone tests, the network dispatches, the table keys, both passes' draws, the clears and state changes.
//
// Sun pass state changed (restored before the camera pass by RestoreCameraState): framebuffer (sun map), viewport
// (4096 square), program (169's depth program), depth test (on), depth function (LESS), depth mask (on), cull face
// (on, BACK), front face (CCW), vertex array and the indirect and parameter buffer bindings of the t_sun draws.
// Colour mask: not touched by either pass.
//
// Step 4 checks (untimed, read back from the GPU): --mode frame_mixed_selfcheck (each arm's own draw lists on the mixed
// scene against the same method run on each mesh alone), --mode frame_pixels_selfcheck (sun map, final image and
// hidden parts against exact references), --mode independence_selfcheck (the sun lists do not depend on the camera),
// --mode bias_selfcheck (shadow acne and peter-panning by bias). The draw logs are written only by the checks.

enum class CamKind { Frustum, DrawAll, Onion, Table };
enum class SunKind { ShadowAll, TSun };

struct FrameArmDef {
    std::string name;
    CamKind cam;
    SunKind sun;
};

const std::vector<FrameArmDef>& FrameArmDefs() {
    static const std::vector<FrameArmDef> defs = {
        { "plain", CamKind::Frustum, SunKind::ShadowAll },
        { "plain_b", CamKind::Frustum, SunKind::ShadowAll },
        { "all_all", CamKind::DrawAll, SunKind::ShadowAll },
        { "comb_a", CamKind::Onion, SunKind::TSun },
        { "comb_b", CamKind::Table, SunKind::TSun },
        { "only_171", CamKind::Onion, SunKind::ShadowAll },
        { "only_168", CamKind::Table, SunKind::ShadowAll },
        { "only_169", CamKind::Frustum, SunKind::TSun },
    };
    return defs;
}

const char* const kDefaultFrameArms = "plain,plain_b,all_all,comb_a,comb_b,only_171,only_168,only_169";

/// Everything built once per run (read only during the samples).
struct FrameRig {
    SceneRig rig;                     // the camera's objects, frustum and whole-object draws
    MeshList meshes;                  // 171: one Scene and network per mesh
    x168::TableMeshList tables;       // 168: one table mesh per mesh
    x169::SunWorld sun;               // 169: the sun meshes with their tables
    x169::DepthTarget sunMap;         // the sun depth map
    GLuint sunProg = 0;
    GLint sunMvp = -1;
    ShadeProg shade;
    std::vector<Affine> tfs;          // per object: its transform
    x169::Kernel kernel = x169::Kernel::Scalar;
    V3 sunDir{};
    int width = 1024, height = 1024;
    int sunRes = x169::kSunMapRes;
    std::vector<MeshSpec> specs171;   // the mesh tables (kept for the checks' solo builds)
    std::vector<x168::MeshSpec> specs168;
    x168::Settings base168;
    std::vector<Settings> meshSettings;
};

/// One arm's state: its cache objects (onion), its per-frame lists and its sun decision.
struct FrameArmState {
    std::string name;
    CamKind cam = CamKind::Frustum;
    x169::SunArm sunArm = x169::SunArm::ShadowAll;
    CacheArm cache;
    FrameBufs fb;
    std::vector<std::uint32_t> kept;
    std::vector<std::uint32_t> keys;
    x169::SunDecision sd;
};

/// One camera-pass draw of an object (the checks read these back; the timed frame logs nothing).
struct FrameDraw {
    std::uint32_t obj = 0;
    bool whole = false;                 // a whole-object draw: every part
    GLuint cmd = 0, counter = 0;        // the command list and its count
    std::uint32_t cmdBase = 0, slot = 0, maxDraws = 0;
};

struct FrameLogs {
    std::vector<FrameDraw> cam;
    std::vector<x169::SunDrawRecord> sun;
};

/// Checks only, default 0 (never in a timed run): 1 = a cache arm's cull reads another mesh's part table (binding 0);
/// 2 = a table arm draws another mesh's command list. The sun tooth is idea 169's gSunInjectOtherMesh.
int gCamInject = 0;
/// Object-frames a camera tooth could not inject (no other mesh with enough parts or keys).
std::uint64_t gInjectSkipped = 0;
/// Commands whose first index starts no group (checks only; 0 on a correct run).
std::uint64_t gUnmappedCommands = 0;

constexpr std::size_t kNoMesh = static_cast<std::size_t>(-1);

/// The mesh another object's part table comes from (teeth only): the first other mesh with at least this part count,
/// so the cull reads in range. kNoMesh when there is none.
std::size_t OtherMeshIndex(const MeshList& meshes, std::uint32_t geom) {
    const std::uint32_t own = meshes[geom]->sc->partCount;
    for (std::size_t j = 1; j < meshes.size(); ++j) {
        const std::size_t g = (geom + j) % meshes.size();
        if (meshes[g]->sc->partCount >= own) return g;
    }
    return kNoMesh;
}

/// Binds the sun pass: its target, its viewport and its state (the clear is in SubmitSunFrame, as in 169).
void BindSunPass(const x169::DepthTarget& t, GLuint prog) {
    gl.BindFramebuffer(kFramebuffer, t.fbo);
    gl.Viewport(0, 0, t.res, t.res);
    gl.Enable(kDepthTest);
    gl.DepthFunc(kLess);
    gl.DepthMask(1);
    gl.Enable(kCullFaceCap);
    gl.CullFace(kBack);
    gl.FrontFace(kCcw);
    gl.UseProgram(prog);
}

/// Restores the camera's state after the sun pass (see the list above).
void RestoreCameraState(const SceneRig& rig) {
    gl.BindFramebuffer(kFramebuffer, rig.fbo);
    gl.Viewport(0, 0, rig.width, rig.height);
    gl.Enable(kDepthTest);
    gl.DepthFunc(kLess);
    gl.DepthMask(1);
    gl.Enable(kCullFaceCap);
    gl.CullFace(kBack);
    gl.FrontFace(kCcw);
}

/// The camera pass's start: its target cleared, the shaded program, the sun map on unit 1, the matrices of the frame.
void BeginCameraPass(const SceneRig& rig, const ShadeProg& sp, GLuint sunTex, const M4& sunVp, V3 sunDir, const M4& vp) {
    gl.Clear(kColorBit | kDepthBit);
    gl.UseProgram(sp.prog);
    gl.ActiveTexture(kTexture0 + 1);
    gl.BindTexture(kTexture2D, sunTex);
    gl.Uniform3f(sp.sunDir, sunDir.x, sunDir.y, sunDir.z);
    gl.Uniform1i(sp.shadowOn, 1);
    gl.UniformMatrix4fv(sp.vp, 1, 0, vp.data());
    gl.UniformMatrix4fv(sp.sunVp, 1, 0, sunVp.data());
    (void)rig;
}

/// One shaded indirect multi-draw of a command list. The program is bound again: a cache's cull pass may have changed it.
void DrawListShaded(const ShadeProg& sp, const M4& model, GLuint vao, GLuint cmdBuf, GLuint counterBuf, std::uint32_t cmdBase,
                    std::uint32_t slot, std::uint32_t maxDraws) {
    gl.UseProgram(sp.prog);
    gl.UniformMatrix4fv(sp.model, 1, 0, model.data());
    gl.BindVertexArray(vao);
    gl.BindBuffer(kIndirectBuffer, cmdBuf);
    gl.BindBuffer(kParameterBuffer, counterBuf);
    gl.MultiDrawElementsIndirectCount(kTriangles, kUnsignedInt, reinterpret_cast<const void*>(std::size_t{ 20 } * cmdBase),
                                      static_cast<GLintptr>(4) * slot, static_cast<GLsizei>(maxDraws), 0);
}

/// The GL side of one cache object (171's SubmitObject with the shaded draw): its network dispatch on a miss, then its
/// list. The list's maximum is the object's own part count: the cull writes at most one command per part of its own
/// mesh into its slot (cull.comp), so the draw cannot reach another object's region.
void SubmitObjectShaded(PartObject& o, const PartMesh& m, const CamState& c, const Decision& d, const ShadeProg& sp,
                        GLuint partsOverride, std::uint32_t obj, FrameLogs* logs) {
    (void)c;
    const Scene& sc = *m.sc;
    Arm& a = o.arms[0];
    if (a.kind != Kind::Onion) Fail("SubmitObjectShaded: only the onion4 arm is wired into the frame");
    if (d.cellMiss) {
        o.run->BindNet(a, *d.prog);
        sc.RunCull(*d.prog, d.cell, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot, partsOverride);
    }
    DrawListShaded(sp, o.model, sc.vao, a.cmdBuf, a.counterBuf, d.slot * sc.partCount, d.slot, sc.partCount);
    if (logs != nullptr) {
        logs->cam.push_back(FrameDraw{ obj, false, a.cmdBuf, a.counterBuf, d.slot * sc.partCount, d.slot, sc.partCount });
    }
}

/// The camera pass of one frame for a cache arm: every kept object (decided before the query).
void SubmitCacheShaded(const SceneRig& rig, const MeshList& meshes, CacheArm& arm, const FrameBufs& b, const ShadeProg& sp,
                       FrameLogs* logs) {
    for (const std::uint32_t k : b.kept) {
        PartObject& o = *arm.objs[k];
        const std::uint32_t geom = rig.objects[k].geom;
        GLuint parts = 0;
        if (gCamInject == 1) {
            const std::size_t g = OtherMeshIndex(meshes, geom);
            if (g == kNoMesh) ++gInjectSkipped;
            else parts = meshes[g]->sc->partsBuf;
        }
        SubmitObjectShaded(o, *meshes[geom], b.cams[k], b.decs[k], sp, parts, k, logs);
    }
}

/// Host side of one frame: the sun decision (every object's sun matrix, and the row for t_sun), then the camera's
/// decision. Returns the world view-projection of the camera.
M4 DecideFrame(FrameRig& R, FrameArmState& A, const std::array<float, 6>& f, std::uint32_t frame) {
    x169::DecideSunFrame(R.sun, R.sunDir, A.sunArm, R.kernel, A.sd);
    if (A.cam == CamKind::Onion) {
        return DecideCacheFrame(R.rig, R.meshes, A.cache, f, R.width, R.height, frame, A.fb);
    }
    Planes planes;
    const M4 vp = SceneRig::ViewProj(f, R.width, R.height, planes);
    if (A.cam == CamKind::DrawAll) {
        DecideKept(R.rig, "draw_all", planes, A.kept);
    } else {
        DecideKept(R.rig, "obj_frustum", planes, A.kept);
    }
    if (A.cam == CamKind::Table) {
        const Cam world = PathCam(f);
        A.keys.resize(R.rig.objects.size(), 0);
        for (const std::uint32_t k : A.kept) {
            const x168::TableMesh& tm = *R.tables[R.rig.objects[k].geom];
            const Cam eyeCam = ObjectCamOf(R.tfs[k], world);
            const double rel[3] = { double(eyeCam.eye.x) - double(tm.rig.x), double(eyeCam.eye.y) - double(tm.rig.y),
                                    double(eyeCam.eye.z) - double(tm.rig.z) };
            A.keys[k] = x168::EyeKey(rel, tm.unit);
        }
    }
    return vp;
}

/// GL side of one frame: the sun pass (its draws, a framebuffer barrier so the map can be sampled), the restored camera
/// state, then the camera pass. logs: checks only (null in a timed run).
void SubmitFrame(FrameRig& R, FrameArmState& A, const M4& vp, FrameLogs* logs = nullptr) {
    BindSunPass(R.sunMap, R.sunProg);
    x169::SubmitSunFrame(R.sun, A.sunArm, A.sd, R.sunMvp, logs != nullptr ? &logs->sun : nullptr);
    gl.MemoryBarrier(kFramebufferBarrier);
    RestoreCameraState(R.rig);
    BeginCameraPass(R.rig, R.shade, R.sunMap.tex, A.sd.frame.vp, R.sunDir, vp);
    switch (A.cam) {
    case CamKind::Frustum:
    case CamKind::DrawAll:
        for (const std::uint32_t k : A.kept) {
            const SceneObject& o = R.rig.objects[k];
            gl.UniformMatrix4fv(R.shade.model, 1, 0, o.model.data());
            gl.BindVertexArray(R.rig.geoms[o.geom].vao);
            gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * o.tris), kUnsignedInt, nullptr);
            if (logs != nullptr) logs->cam.push_back(FrameDraw{ k, true, 0, 0, 0, 0, 0 });
        }
        break;
    case CamKind::Onion:
        SubmitCacheShaded(R.rig, R.meshes, A.cache, A.fb, R.shade, logs);
        break;
    case CamKind::Table:
        for (const std::uint32_t k : A.kept) {
            const SceneObject& o = R.rig.objects[k];
            const x168::TableMesh* tm = R.tables[o.geom].get();
            const std::uint32_t key = A.keys[k];
            if (gCamInject == 2) {
                const std::size_t g = OtherMeshIndex(R.meshes, o.geom);
                if (g == kNoMesh) ++gInjectSkipped;
                else tm = R.tables[g].get();
            }
            if (key >= tm->rowBase.size()) Fail("the table key is outside the drawn table");
            // The maximum draw count is the row's own command count (the fix of idea 168).
            DrawListShaded(R.shade, o.model, tm->sc->vao, tm->cmdBuf, tm->counterBuf, tm->rowBase[key], key, tm->rowCount[key]);
            if (logs != nullptr) {
                logs->cam.push_back(FrameDraw{ k, false, tm->cmdBuf, tm->counterBuf, tm->rowBase[key], key, tm->rowCount[key] });
            }
        }
        break;
    }
}

/// Triangles and groups a t_sun row draws (untimed: stats only).
void SunRowTotals(const x169::SunMesh& m, std::uint32_t cell, std::uint64_t& groups, std::uint64_t& tris) {
    const std::uint8_t* row = x169::SunRow(m.table, cell);
    for (std::uint32_t g = 0; g < m.table.groups; ++g) groups += row[g] != 0 ? 1u : 0u;
    for (std::uint32_t c = m.rowBase[cell]; c < m.rowBase[cell] + m.rowCount[cell]; ++c) tris += m.cmds[5 * c] / 3;
}

// ---- setup shared by the timed mode and the checks -------------------------------------------------------------------

/// The arms named in a list (--arms, or the defaults). Unknown names fail.
std::vector<const FrameArmDef*> ParseFrameArms(const Args& a, const std::string& defaults) {
    std::vector<const FrameArmDef*> arms;
    const std::string list = a.Has("arms") ? a.Str("arms") : defaults;
    for (std::size_t p = 0; p <= list.size();) {
        const std::size_t c = list.find(',', p);
        const std::string name = list.substr(p, c == std::string::npos ? std::string::npos : c - p);
        const FrameArmDef* def = nullptr;
        for (const FrameArmDef& d : FrameArmDefs()) if (d.name == name) def = &d;
        if (def == nullptr) Fail("unknown frame arm " + name);
        arms.push_back(def);
        if (c == std::string::npos) break;
        p = c + 1;
    }
    return arms;
}

/// Builds the rig of the frame: the camera scene, 171's meshes with their networks, 168's tables, 169's sun world, the
/// sun map and the shaded program. Read only after this.
void BuildFrameRig(const Args& a, const SceneDesc& desc, int res, FrameRig& R) {
    R.width = res;
    R.height = res;
    R.specs171 = ReadMeshTable(a.Str("meshes"));
    R.specs168 = x168::ReadMeshTable(a.Str("tables168"));
    const std::vector<x169::MeshSpec> specs169 = x169::ReadMeshTable(a.Str("tables169"));
    for (std::size_t i = 0; i < desc.meshPaths.size(); ++i) {
        if (i >= R.specs171.size() || R.specs171[i].path != desc.meshPaths[i]) Fail("--meshes disagrees with the scene file on mesh " + std::to_string(i));
        if (i >= R.specs168.size() || R.specs168[i].path != desc.meshPaths[i]) Fail("--tables168 disagrees with the scene file on mesh " + std::to_string(i));
        if (i >= specs169.size() || specs169[i].path != desc.meshPaths[i]) Fail("--tables169 disagrees with the scene file on mesh " + std::to_string(i));
    }
    if (R.specs171.size() != desc.meshPaths.size() || R.specs168.size() != desc.meshPaths.size() || specs169.size() != desc.meshPaths.size()) {
        Fail("the mesh tables and the scene file name different numbers of meshes");
    }
    R.sunDir = x169::ParseSunDir(a.Has("sun") ? a.Str("sun") : std::string("30,50"));
    R.kernel = x169::Avx2Usable() ? x169::Kernel::Avx2 : x169::Kernel::Scalar;
    R.rig.Init(desc, res, res);
    // 171's caches: one Scene and one network per mesh (read only).
    const Settings base = ReadSettings(a);
    for (const MeshSpec& sp : R.specs171) {
        Settings ms = base;
        ms.width = res;
        ms.height = res;
        ms.rig = sp.rig;
        ms.unit = sp.unit;
        R.meshes.push_back(std::make_unique<PartMesh>(LoadPartMesh(BuildMeshScene(sp, ms), sp.weights)));
        R.meshSettings.push_back(ms);
    }
    // 168's tables: one table mesh per mesh (read only).
    R.base168.width = res;
    R.base168.height = res;
    R.tables = x168::BuildTableMeshes(R.specs168, R.base168, res, res);
    for (std::size_t g = 0; g < R.meshes.size(); ++g) {
        if (R.tables[g]->sc->partCount != R.meshes[g]->sc->partCount) Fail("the table and the cache of mesh " + std::to_string(g) + " differ in parts");
    }
    // 169's sun world: the sun meshes with their tables.
    R.sun = x169::LoadSunWorld(a.Str("scene"), specs169);
    R.sunRes = static_cast<int>(a.Num("sun-res", x169::kSunMapRes));
    R.sunProg = x169::MakeDepthProgram(R.sunMvp);
    R.sunMap = x169::MakeDepthTarget(R.sunRes);
    SetShadowCompare(R.sunMap.tex);
    R.shade = MakeShadeProgram();
    for (const SceneObject& o : R.rig.objects) R.tfs.push_back(AffineFromModel(o.model));
}

/// The arms' states: the cache objects of the onion arms, the key and decision buffers.
std::vector<FrameArmState> MakeFrameArms(FrameRig& R, const std::vector<const FrameArmDef*>& arms) {
    std::vector<FrameArmState> st(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        st[i].name = arms[i]->name;
        st[i].cam = arms[i]->cam;
        st[i].sunArm = arms[i]->sun == SunKind::TSun ? x169::SunArm::TSun : x169::SunArm::ShadowAll;
        if (st[i].cam == CamKind::Onion) {
            for (const SceneObject& o : R.rig.objects) {
                st[i].cache.objs.push_back(MakePartObject(*R.meshes[o.geom], "onion4", AffineFromModel(o.model), o.geom, R.meshSettings[o.geom]));
            }
            st[i].fb.cams.resize(R.rig.objects.size());
            st[i].fb.decs.resize(R.rig.objects.size());
        }
        if (st[i].cam == CamKind::Onion || st[i].cam == CamKind::Table) st[i].keys.assign(R.rig.objects.size(), 0);
    }
    return st;
}

// ---- untimed read-back and comparison helpers (checks only) -----------------------------------------------------------

using CmdRow = std::array<std::uint32_t, 5>;  ///< one indirect command: count, instances, first index, base vertex, base instance

/// Untimed read-back: the count of one slot of a counter buffer.
std::uint32_t ReadCount(GLuint buf, GLenum target, std::uint32_t slot) {
    std::uint32_t n = 0;
    gl.BindBuffer(target, buf);
    gl.GetBufferSubData(target, static_cast<GLintptr>(4) * slot, 4, &n);
    return n;
}

/// Untimed read-back: n commands of a command list, from command index cmdBase, as raw uints (5 per command).
std::vector<std::uint32_t> ReadCommands(GLuint buf, GLenum target, std::uint32_t cmdBase, std::uint32_t n) {
    std::vector<std::uint32_t> out(std::size_t{ 5 } * n, 0u);
    if (n == 0) return out;
    gl.BindBuffer(target, buf);
    gl.GetBufferSubData(target, static_cast<GLintptr>(20) * cmdBase, static_cast<GLsizeiptr>(20) * n, out.data());
    return out;
}

/// The commands as a sorted list (the cull appends in GPU order: the set of commands is what must agree).
std::vector<CmdRow> AsCommands(const std::vector<std::uint32_t>& raw) {
    std::vector<CmdRow> out(raw.size() / 5);
    for (std::size_t i = 0; i < out.size(); ++i) {
        out[i] = CmdRow{ raw[5 * i], raw[5 * i + 1], raw[5 * i + 2], raw[5 * i + 3], raw[5 * i + 4] };
    }
    std::sort(out.begin(), out.end());
    return out;
}

/// The commands one logged camera draw read back (its count, capped at its maximum). Table rows and cache lists differ
/// only in their buffer targets.
std::vector<CmdRow> LoggedCommands(const FrameDraw& d, bool tableRows) {
    const GLenum cmdTarget = tableRows ? kIndirectBuffer : kStorageBuffer;
    const GLenum counterTarget = tableRows ? kParameterBuffer : kStorageBuffer;
    const std::uint32_t n = std::min(ReadCount(d.counter, counterTarget, d.slot), d.maxDraws);
    return AsCommands(ReadCommands(d.cmd, cmdTarget, d.cmdBase, n));
}

/// The parts (for a table row: the groups) one logged draw covers, as flags. A whole-object draw covers every part.
template <class SceneT>
std::vector<std::uint8_t> CoveredParts(const FrameDraw& d, const SceneT& sc, bool tableRows) {
    std::vector<std::uint8_t> flags(sc.partCount, 0);
    if (d.whole) {
        std::fill(flags.begin(), flags.end(), std::uint8_t{ 1 });
        return flags;
    }
    if (!tableRows) {
        for (const CmdRow& c : LoggedCommands(d, false)) {
            if (c[4] < sc.partCount) flags[c[4]] = 1;  // cache lists: the base instance is the part
        }
        return flags;
    }
    // Table rows: a command starts at the first index of a group and spans the groups of its index count.
    std::unordered_map<std::uint32_t, std::uint32_t> groupAt;
    for (std::uint32_t g = 0; g < sc.partCount; ++g) groupAt.emplace(sc.mesh.parts[g].first, g);
    for (const CmdRow& c : LoggedCommands(d, true)) {
        const auto it = groupAt.find(c[2]);
        if (it == groupAt.end()) {
            ++gUnmappedCommands;
            continue;
        }
        std::uint64_t acc = 0;
        for (std::uint32_t g = it->second; acc < c[0] && g < sc.partCount; ++g) {
            flags[g] = 1;
            acc += sc.mesh.parts[g].count;
        }
    }
    return flags;
}

/// The logged camera draw of object k in one frame (nullptr: the object was not drawn).
const FrameDraw* FindDraw(const FrameLogs& logs, std::uint32_t k) {
    for (const FrameDraw& d : logs.cam) {
        if (d.obj == k) return &d;
    }
    return nullptr;
}

/// The sun draw record of object k in one frame (t_sun arms record every object).
const x169::SunDrawRecord* FindSun(const FrameLogs& logs, std::uint32_t k) {
    for (const x169::SunDrawRecord& r : logs.sun) {
        if (r.obj == k) return &r;
    }
    return nullptr;
}

/// A t_sun draw against its own mesh's table row: the draw must use the object's own mesh's buffers, and the commands
/// read back from the GPU must equal the own row (host copy). Untimed.
bool SunDrawMatchesOwnRow(const FrameRig& R, const x169::SunDrawRecord& rec) {
    if (rec.ownGeom != rec.drawnGeom) return false;
    const x169::SunMesh& own = R.sun.meshes[rec.ownGeom];
    const std::uint32_t cell = rec.cell;
    const std::uint32_t n = own.rowCount[cell];
    const std::vector<std::uint32_t> got = ReadCommands(own.cmdBuf, kIndirectBuffer, own.rowBase[cell], n);
    const auto first = own.cmds.begin() + static_cast<std::ptrdiff_t>(5 * own.rowBase[cell]);
    const std::vector<std::uint32_t> want(first, first + static_cast<std::ptrdiff_t>(5 * n));
    return got == want;
}

/// The kept objects of an arm's current frame, as flags.
std::vector<std::uint8_t> KeptFlags(const FrameArmState& A, std::size_t n) {
    std::vector<std::uint8_t> flags(n, 0);
    const std::vector<std::uint32_t>& kept = A.cam == CamKind::Onion ? A.fb.kept : A.kept;
    for (const std::uint32_t k : kept) flags[k] = 1;
    return flags;
}

std::size_t DifferingTexels(const std::vector<float>& a, const std::vector<float>& b) {
    std::size_t n = 0;
    for (std::size_t i = 0; i < a.size() && i < b.size(); ++i) n += a[i] != b[i] ? 1u : 0u;
    return n + (a.size() > b.size() ? a.size() - b.size() : b.size() - a.size());
}

// ---- the timed mode ---------------------------------------------------------------------------------------------------

/// The timed frame mode. Arms: the eight of FrameArmDefs (a subset with --arms). Shuffled rounds, the plain twin pair
/// adjacent (its order alternates). Untimed stats pass after the rounds.
int RunFrameMode(const Args& a, const Window& win) {
    const auto tStart = std::chrono::steady_clock::now();
    const SceneDesc desc = ReadSceneFile(a.Str("scene"));
    const std::vector<std::array<float, 6>> path = ReadScenePath(a.Str("path"));
    const int frames = static_cast<int>(a.Need("frames"));
    const int warmup = static_cast<int>(a.Need("warmup")), repeats = static_cast<int>(a.Need("repeats"));
    const std::uint32_t orderSeed = static_cast<std::uint32_t>(a.Need("order-seed"));
    const bool smoke = a.Has("smoke") && a.Num("smoke", 0) != 0;
    if (frames < 1 || repeats < 1 || warmup < 0) Fail("bad --frames, --repeats or --warmup");
    if (frames < 32 && !smoke) Fail("a timed sample needs at least 32 frames (--smoke 1 for a run that is not a result)");
    const int res = static_cast<int>(a.Num("res", 1024));
    if (res < 16) Fail("--res must be at least 16");
    const std::vector<const FrameArmDef*> arms = ParseFrameArms(a, kDefaultFrameArms);

    const int power = nosp::tools::AcLineStatus();
    if (power != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power; plug in or pass --allow-battery\n", kTag);
        return 3;
    }
    FrameRig R;
    BuildFrameRig(a, desc, res, R);
    std::vector<FrameArmState> st = MakeFrameArms(R, arms);
    auto indexOf = [&st](const std::string& name) {
        for (std::size_t i = 0; i < st.size(); ++i) if (st[i].name == name) return i;
        Fail("arm missing: " + name);
        return std::size_t{ 0 };
    };

    GLuint q = 0;
    gl.GenQueries(1, &q);
    std::fprintf(stderr, "%s frame: %zu objects, %u triangles, %zu meshes, sun map %d, camera %d\n", kTag, R.rig.objects.size(),
                 R.rig.allTris, R.rig.geoms.size(), R.sunRes, res);

    std::ofstream csv(a.Str("out"));
    if (!csv) Fail("cannot write " + a.Str("out"));
    csv.precision(12);
    csv << "# tool=nosp_x175_scene_combined mode=frame\n# renderer=" << win.renderer << "\n# gl_version=" << win.version
        << "\n# scene=" << a.Str("scene") << "\n# path=" << a.Str("path") << "\n# meshes=" << a.Str("meshes")
        << "\n# tables168=" << a.Str("tables168") << "\n# tables169=" << a.Str("tables169") << "\n# sun=" << a.Str("sun")
        << "\n# frames_per_sample=" << frames << "\n# smoke=" << (smoke ? 1 : 0) << "\n# objects=" << R.rig.objects.size()
        << "\n# camera_res=" << res << "\n# sun_res=" << R.sunRes << "\n";
    csv << "round,phase,arm,frames,gpu_ns_per_frame,submit_ns_per_frame,decide_ns_per_frame,frame_ns,camera_objects_per_frame\n";

    std::mt19937 rng(orderSeed);
    const auto tRounds = std::chrono::steady_clock::now();
    for (int round = 0; round < warmup + repeats; ++round) {
        // Units: the plain twin pair (adjacent, order alternating by round) and the other arms alone.
        std::vector<std::vector<std::string>> units;
        const auto present = [&arms](const char* name) {
            return std::find_if(arms.begin(), arms.end(), [name](const FrameArmDef* d) { return d->name == name; }) != arms.end();
        };
        const bool hasA = present("plain"), hasB = present("plain_b");
        for (const FrameArmDef* d : arms) {
            if (d->name != "plain" && d->name != "plain_b") units.push_back({ d->name });
        }
        if (hasA && hasB) {
            units.push_back(round % 2 == 0 ? std::vector<std::string>{ "plain", "plain_b" } : std::vector<std::string>{ "plain_b", "plain" });
        } else if (hasA) {
            units.push_back({ "plain" });
        } else if (hasB) {
            units.push_back({ "plain_b" });
        }
        std::shuffle(units.begin(), units.end(), rng);
        std::vector<std::string> order;
        for (const auto& u : units) order.insert(order.end(), u.begin(), u.end());
        for (const std::string& name : order) {
            const std::size_t idx = indexOf(name);
            FrameArmState& A = st[idx];
            const std::size_t start = static_cast<std::size_t>(round) * static_cast<std::size_t>(frames);
            if (A.cam == CamKind::Onion) {
                for (auto& op : A.cache.objs) op->run->Init(op->arms[0], CamState{});  // untimed: empty caches
            }
            double decideNs = 0.0, submitNs = 0.0;
            std::uint64_t camObjs = 0;
            std::uint64_t gpuNs = 0;
            gl.BeginQuery(kTimeElapsed, q);
            for (int i = 0; i < frames; ++i) {
                const auto t0 = std::chrono::steady_clock::now();
                const auto& f = path[(start + static_cast<std::size_t>(i)) % path.size()];
                const M4 vp = DecideFrame(R, A, f, static_cast<std::uint32_t>(i));
                const auto t1 = std::chrono::steady_clock::now();
                SubmitFrame(R, A, vp);
                const auto t2 = std::chrono::steady_clock::now();
                decideNs += std::chrono::duration<double, std::nano>(t1 - t0).count();
                submitNs += std::chrono::duration<double, std::nano>(t2 - t1).count();
                camObjs += A.cam == CamKind::Onion ? A.fb.kept.size() : A.kept.size();
            }
            gl.EndQuery(kTimeElapsed);
            gl.GetQueryObjectui64v(q, kQueryResult, &gpuNs);
            const double n = frames;
            const double gpu = static_cast<double>(gpuNs) / n, submit = submitNs / n, decide = decideNs / n;
            const double frame = std::max(gpu, submit) + decide;
            csv << round << "," << (round < warmup ? "warm" : "timed") << "," << name << "," << frames << "," << gpu << "," << submit
                << "," << decide << "," << frame << "," << static_cast<double>(camObjs) / n << "\n";
        }
    }
    csv.flush();
    if (!csv) Fail("write failed: " + a.Str("out"));

    const auto tStats = std::chrono::steady_clock::now();
    // Untimed stats pass: the first `frames` frames of the path from empty caches, per arm. The GL work is the same.
    std::ofstream st2(a.Str("stats-out"));
    if (!st2) Fail("cannot write " + a.Str("stats-out"));
    st2.precision(12);
    st2 << "# tool=nosp_x175_scene_combined mode=frame stats (untimed)\n# frames_per_sample=" << frames << "\n";
    st2 << "arm,frames,shadow_objects_per_frame,shadow_groups_per_frame,shadow_triangles_per_frame,camera_objects_per_frame,"
           "camera_parts_per_frame,camera_triangles_per_frame,network_runs_per_frame,cache_hit_rate,"
           "table_rows_beyond_last_band_per_frame\n";
    for (FrameArmState& A : st) {
        double shObjs = 0, shGroups = 0, shTris = 0, camObjs = 0, camParts = 0, camTris = 0, runs = 0;
        std::vector<std::uint8_t> drawn;
        std::vector<std::uint32_t> scratch;
        if (A.cam == CamKind::Onion) for (auto& op : A.cache.objs) op->run->Init(op->arms[0], CamState{});
        x168::gRowsBeyondLastBand = 0;
        for (int i = 0; i < frames; ++i) {
            const auto& f = path[static_cast<std::size_t>(i) % path.size()];
            const M4 vp = DecideFrame(R, A, f, static_cast<std::uint32_t>(i));
            // Sun side, from the decision (the same lists the pass draws).
            const std::size_t n = R.rig.objects.size();
            for (std::size_t k = 0; k < n; ++k) {
                const SceneObject& o = R.rig.objects[k];
                const x169::SunMesh& m = R.sun.meshes[o.geom];
                if (A.sunArm == x169::SunArm::ShadowAll) {
                    shObjs += 1;
                    shGroups += static_cast<double>(m.sm.groups);
                    shTris += static_cast<double>(m.sm.tris);
                } else if (m.rowCount[A.sd.key[k]] > 0) {
                    std::uint64_t g = 0, t = 0;
                    SunRowTotals(m, A.sd.key[k], g, t);
                    shObjs += 1;
                    shGroups += static_cast<double>(g);
                    shTris += static_cast<double>(t);
                }
            }
            SubmitFrame(R, A, vp);
            // Camera side: the lists the pass drew.
            if (A.cam == CamKind::Frustum || A.cam == CamKind::DrawAll) {
                for (const std::uint32_t k : A.kept) {
                    const SceneObject& o = R.rig.objects[k];
                    camObjs += 1;
                    camParts += static_cast<double>(R.meshes[o.geom]->sc->partCount);
                    camTris += static_cast<double>(o.tris);
                }
            } else if (A.cam == CamKind::Table) {
                for (const std::uint32_t k : A.kept) {
                    const x168::TableMesh& tm = *R.tables[R.rig.objects[k].geom];
                    camObjs += 1;
                    camParts += static_cast<double>(tm.rowParts[A.keys[k]]);
                    camTris += static_cast<double>(tm.rowTris[A.keys[k]]);
                }
            } else {
                for (const std::uint32_t k : A.fb.kept) {
                    PartObject& o = *A.cache.objs[k];
                    const PartMesh& m = *R.meshes[R.rig.objects[k].geom];
                    drawn.assign(m.sc->partCount, 0);
                    std::uint64_t t = 0;
                    const std::uint32_t nParts = ReadDrawnList(o.arms[0], *m.sc, drawn, t, scratch);
                    camObjs += 1;
                    camParts += static_cast<double>(nParts);
                    camTris += static_cast<double>(t);
                }
            }
        }
        if (A.cam == CamKind::Onion) {
            for (const auto& op : A.cache.objs) runs += static_cast<double>(op->arms[0].count.netRuns);
        }
        const double hit = camObjs > 0 && A.cam == CamKind::Onion ? (camObjs - runs) / camObjs : -1.0;
        const double beyond = A.cam == CamKind::Table ? static_cast<double>(x168::gRowsBeyondLastBand) / frames : -1.0;
        st2 << A.name << "," << frames << "," << shObjs / frames << "," << shGroups / frames << "," << shTris / frames << ","
            << camObjs / frames << "," << camParts / frames << "," << camTris / frames << ","
            << (A.cam == CamKind::Onion ? runs / frames : -1.0) << "," << hit << "," << beyond << "\n";
    }
    st2.flush();
    if (!st2) Fail("write failed: " + a.Str("stats-out"));
    const auto tEnd = std::chrono::steady_clock::now();
    auto ms = [](std::chrono::steady_clock::time_point x, std::chrono::steady_clock::time_point y) {
        return std::chrono::duration<double, std::milli>(y - x).count();
    };
    std::fprintf(stderr, "FRAME_MS setup=%.1f rounds=%.1f stats=%.1f\n", ms(tStart, tRounds), ms(tRounds, tStats), ms(tStats, tEnd));
    std::fprintf(stderr, "%s wrote %s and %s\n", kTag, a.Str("out").c_str(), a.Str("stats-out").c_str());
    return 0;
}

// ---- step 4a: the mixed scene, every arm's own draw lists against each mesh alone ------------------------------------

/// --mode frame_mixed_selfcheck [--arms ...] [--frames N >= 32] [--inject-cam 1|2] [--inject-sun 1]. Each arm runs its own
/// frames on the mixed scene (every mesh, one walk-through path, one sun). Per frame and object:
///  (i) camera: kept by the frustum exactly as the object alone is; for a kept object, the list the arm drew (the whole
///      object, the cache's commands, the table row's commands) equals the list the same method gives on the object's
///      mesh run alone, from empty state, with the same frames;
///  (ii) shadow pass: a t_sun object's draw uses its own mesh's buffers and its own row (read back). The arms without a
///      table draw every group: counted by construction (not read back).
/// Teeth (inject runs; the counts are reported, a difference is the expected result): --inject-cam 1 (comb_a's cull
/// reads another mesh's part table), --inject-cam 2 (comb_b draws another mesh's table), --inject-sun 1 (t_sun draws
/// another mesh's buffers).
int RunFrameMixedSelfCheck(const Args& a, const Window& win) {
    (void)win;
    const SceneDesc desc = ReadSceneFile(a.Str("scene"));
    const std::vector<std::array<float, 6>> path = ReadScenePath(a.Str("path"));
    const int frames = static_cast<int>(a.Num("frames", 32));
    const int res = static_cast<int>(a.Num("res", 1024));
    if (frames < 32) Fail("the mixed check needs at least 32 frames");
    const std::vector<const FrameArmDef*> arms = ParseFrameArms(a, kDefaultFrameArms);
    FrameRig R;
    BuildFrameRig(a, desc, res, R);
    const std::size_t n = R.rig.objects.size();
    gCamInject = static_cast<int>(a.Num("inject-cam", 0));
    x169::gSunInjectOtherMesh = a.Num("inject-sun", 0) != 0;
    const bool teeth = gCamInject != 0 || x169::gSunInjectOtherMesh;

    // The solo references: each mesh alone (built on first use); each object alone with its own state.
    std::vector<std::unique_ptr<PartMesh>> soloMesh(R.meshes.size());
    std::vector<std::unique_ptr<x168::TableMesh>> soloTable(R.tables.size());
    auto soloOf = [&](std::uint32_t g) -> PartMesh& {
        if (!soloMesh[g]) soloMesh[g] = std::make_unique<PartMesh>(LoadPartMesh(BuildMeshScene(R.specs171[g], R.meshSettings[g]), R.specs171[g].weights));
        return *soloMesh[g];
    };
    auto soloTableOf = [&](std::uint32_t g) -> x168::TableMesh& {
        if (!soloTable[g]) {
            x168::TableMeshList one = x168::BuildTableMeshes(std::vector<x168::MeshSpec>{ R.specs168[g] }, R.base168, res, res);
            soloTable[g] = std::move(one[0]);
        }
        return *soloTable[g];
    };

    std::uint64_t anyCam = 0, anySun = 0;
    for (const FrameArmDef* def : arms) {
        const std::vector<const FrameArmDef*> one{ def };
        std::vector<FrameArmState> st = MakeFrameArms(R, one);
        FrameArmState& A = st[0];
        if (A.cam == CamKind::Onion) for (auto& op : A.cache.objs) op->run->Init(op->arms[0], CamState{});
        std::vector<std::unique_ptr<PartObject>> solo(n);
        std::uint64_t camDiff = 0, sunDiff = 0, objFrames = 0;
        for (int i = 0; i < frames; ++i) {
            const auto& f = path[static_cast<std::size_t>(i) % path.size()];
            Planes pl;
            (void)SceneRig::ViewProj(f, res, res, pl);
            const M4 vp = DecideFrame(R, A, f, static_cast<std::uint32_t>(i));
            FrameLogs logs;
            SubmitFrame(R, A, vp, &logs);
            const std::vector<std::uint8_t> kept = KeptFlags(A, n);
            const Cam world = PathCam(f);
            for (std::uint32_t k = 0; k < n; ++k) {
                ++objFrames;
                const SceneObject& o = R.rig.objects[k];
                const bool keptAlone = A.cam == CamKind::DrawAll || BoxMeetsFrustum(pl, o.lo, o.hi);
                if ((kept[k] != 0) != keptAlone) ++camDiff;
                const FrameDraw* cam = FindDraw(logs, k);
                if (keptAlone && kept[k] != 0) {
                    if (A.cam == CamKind::Frustum || A.cam == CamKind::DrawAll) {
                        if (cam == nullptr || !cam->whole) ++camDiff;
                    } else if (A.cam == CamKind::Onion) {
                        if (!solo[k]) {
                            solo[k] = MakePartObject(soloOf(o.geom), "onion4", AffineFromModel(o.model), o.geom, R.meshSettings[o.geom]);
                            solo[k]->run->Init(solo[k]->arms[0], CamState{});
                        }
                        PartObject& so = *solo[k];
                        const Scene& ssc = *soloOf(o.geom).sc;
                        const CamState c0 = ssc.MakeCam(ObjectCamOf(so.tf, world));
                        Decision d;
                        so.run->Decide(so.arms[0], c0, static_cast<std::uint32_t>(i), d);
                        if (d.cellMiss) {
                            so.run->BindNet(so.arms[0], *d.prog);
                            ssc.RunCull(*d.prog, d.cell, so.arms[0].cmdBuf, d.slot * ssc.partCount, so.arms[0].counterBuf, d.slot);
                        }
                        const std::uint32_t nAlone = std::min(ReadCount(so.arms[0].counterBuf, kStorageBuffer, d.slot), ssc.partCount);
                        const std::vector<CmdRow> alone = AsCommands(ReadCommands(so.arms[0].cmdBuf, kStorageBuffer, d.slot * ssc.partCount, nAlone));
                        if (cam == nullptr || cam->whole || LoggedCommands(*cam, false) != alone) ++camDiff;
                    } else {
                        x168::TableMesh& st2 = soloTableOf(o.geom);
                        const Cam eyeCam = ObjectCamOf(R.tfs[k], world);
                        const double rel[3] = { double(eyeCam.eye.x) - double(st2.rig.x), double(eyeCam.eye.y) - double(st2.rig.y),
                                                double(eyeCam.eye.z) - double(st2.rig.z) };
                        const std::uint32_t key = x168::EyeKey(rel, st2.unit);
                        const std::vector<CmdRow> alone = AsCommands(ReadCommands(st2.cmdBuf, kIndirectBuffer, st2.rowBase[key], st2.rowCount[key]));
                        if (key != A.keys[k] || cam == nullptr || cam->whole || LoggedCommands(*cam, true) != alone) ++camDiff;
                    }
                }
                if (A.sunArm == x169::SunArm::TSun) {
                    const x169::SunDrawRecord* rec = FindSun(logs, k);
                    if (rec == nullptr || !SunDrawMatchesOwnRow(R, *rec)) ++sunDiff;
                }
            }
        }
        std::printf("FRAME_MIXED arm=%s camera_differing=%llu casters_differing=%llu object_frames=%llu\n", def->name.c_str(),
                    static_cast<unsigned long long>(camDiff), static_cast<unsigned long long>(sunDiff),
                    static_cast<unsigned long long>(objFrames));
        anyCam += camDiff;
        anySun += sunDiff;
    }
    std::printf("FRAME_MIXED_TOTAL camera_differing=%llu casters_differing=%llu inject_cam=%d inject_sun=%d inject_skipped=%llu "
                "frames=%d arms=%zu\n",
                static_cast<unsigned long long>(anyCam), static_cast<unsigned long long>(anySun), gCamInject,
                x169::gSunInjectOtherMesh ? 1 : 0, static_cast<unsigned long long>(gInjectSkipped), frames, arms.size());
    gCamInject = 0;
    x169::gSunInjectOtherMesh = false;
    const bool differ = anyCam + anySun != 0;
    return teeth ? (differ ? 0 : 1) : (differ ? 1 : 0);
}

// ---- step 4b: the pixels of every arm against the exact references -------------------------------------------------

/// --mode frame_pixels_selfcheck [--arms ...] [--frames N]. From each arm's real draw calls, per frame:
///  (i) the sun map the arm writes against the map with every caster drawn: differing texels (%);
///  (ii) the final shaded image against all_all's image: differing pixels (%);
///  (iii) the camera pass's wrongly hidden parts and pixels against the exact per-object reference (each object alone,
///        the id pass of its own mesh, the same camera). Reported. For plain, plain_b and all_all all three must be 0.
int RunFramePixelsSelfCheck(const Args& a, const Window& win) {
    (void)win;
    const SceneDesc desc = ReadSceneFile(a.Str("scene"));
    const std::vector<std::array<float, 6>> path = ReadScenePath(a.Str("path"));
    const int frames = static_cast<int>(a.Num("frames", 32));
    const int res = static_cast<int>(a.Num("res", 1024));
    if (frames < 1) Fail("bad --frames");
    std::vector<const FrameArmDef*> arms = ParseFrameArms(a, kDefaultFrameArms);
    std::stable_partition(arms.begin(), arms.end(), [](const FrameArmDef* d) { return d->name == "all_all"; });
    if (arms.empty() || arms.front()->name != "all_all") Fail("frame_pixels_selfcheck needs all_all among the arms");
    FrameRig R;
    BuildFrameRig(a, desc, res, R);
    const std::size_t n = R.rig.objects.size();
    const std::size_t F = static_cast<std::size_t>(frames);

    // (iii) the exact reference per frame and object: pixels per part of the object alone (the id pass of its mesh).
    std::vector<std::vector<std::vector<std::uint32_t>>> ref(F, std::vector<std::vector<std::uint32_t>>(n));
    for (std::size_t i = 0; i < F; ++i) {
        const Cam world = PathCam(path[i % path.size()]);
        for (std::uint32_t k = 0; k < n; ++k) {
            const Scene& sc = *R.meshes[R.rig.objects[k].geom]->sc;
            ref[i][k].assign(sc.partCount, 0);
            sc.ExactCounts(sc.MakeCam(ObjectCamOf(R.tfs[k], world)), ref[i][k].data());
        }
    }
    // (i) the map with every caster drawn (the sun is one direction, so the map is the same in every frame).
    x169::DepthTarget refMap = x169::MakeDepthTarget(R.sunRes);
    x169::SunDecision dAll;
    x169::DecideSunFrame(R.sun, R.sunDir, x169::SunArm::ShadowAll, R.kernel, dAll);
    BindSunPass(refMap, R.sunProg);
    x169::SubmitSunFrame(R.sun, x169::SunArm::ShadowAll, dAll, R.sunMvp, nullptr);
    const std::vector<float> refDepth = x169::ReadDepth(refMap);

    std::vector<std::vector<std::uint8_t>> allImg(F);
    bool errorFound = false;
    for (const FrameArmDef* def : arms) {
        const std::vector<const FrameArmDef*> one{ def };
        std::vector<FrameArmState> st = MakeFrameArms(R, one);
        FrameArmState& A = st[0];
        if (A.cam == CamKind::Onion) for (auto& op : A.cache.objs) op->run->Init(op->arms[0], CamState{});
        const bool tableArm = A.cam == CamKind::Table;
        std::uint64_t sunDiff = 0, imgDiff = 0, hiddenParts = 0, visibleParts = 0, hiddenPix = 0, visiblePix = 0;
        for (std::size_t i = 0; i < F; ++i) {
            const auto& f = path[i % path.size()];
            const M4 vp = DecideFrame(R, A, f, static_cast<std::uint32_t>(i));
            FrameLogs logs;
            SubmitFrame(R, A, vp, &logs);
            sunDiff += DifferingTexels(x169::ReadDepth(R.sunMap), refDepth);
            std::vector<std::uint8_t> img = ReadColour(R.rig);
            if (def->name == "all_all") allImg[i] = img;
            else imgDiff += DifferingPixels(img, allImg[i]);
            for (std::uint32_t k = 0; k < n; ++k) {
                const SceneObject& o = R.rig.objects[k];
                const FrameDraw* d = FindDraw(logs, k);
                const Scene& sc = *R.meshes[o.geom]->sc;
                std::vector<std::uint8_t> drawn(sc.partCount, 0);
                if (d != nullptr) {
                    drawn = tableArm ? CoveredParts(*d, *R.tables[o.geom]->sc, true) : CoveredParts(*d, sc, false);
                }
                const std::vector<std::uint32_t>& r = ref[i][k];
                for (std::size_t p = 0; p < r.size(); ++p) {
                    if (r[p] == 0) continue;
                    visibleParts += 1;
                    visiblePix += r[p];
                    if (drawn[p] == 0) {
                        hiddenParts += 1;
                        hiddenPix += r[p];
                    }
                }
            }
        }
        const double sunPct = 100.0 * static_cast<double>(sunDiff) / (static_cast<double>(F) * static_cast<double>(refDepth.size()));
        const double imgPct = 100.0 * static_cast<double>(imgDiff) / (static_cast<double>(F) * res * res);
        const double hpPct = visibleParts > 0 ? 100.0 * static_cast<double>(hiddenParts) / static_cast<double>(visibleParts) : 0.0;
        const double hxPct = visiblePix > 0 ? 100.0 * static_cast<double>(hiddenPix) / static_cast<double>(visiblePix) : 0.0;
        std::printf("FRAME_CHECK arm=%s sun_texels_differing_pct=%.4f image_differing_pct=%.4f hidden_parts_pct=%.4f hidden_pixels_pct=%.4f\n",
                    def->name.c_str(), sunPct, imgPct, hpPct, hxPct);
        const bool mustBeZero = def->name == "plain" || def->name == "plain_b" || def->name == "all_all";
        if (mustBeZero && (sunDiff != 0 || imgDiff != 0 || hiddenParts != 0 || hiddenPix != 0)) {
            std::printf("FRAME_CHECK_ERROR arm=%s: the state restore or the shading is wrong (must be 0)\n", def->name.c_str());
            errorFound = true;
        }
    }
    std::printf("FRAME_CHECK_UNMAPPED commands=%llu frames=%d\n", static_cast<unsigned long long>(gUnmappedCommands), frames);
    return errorFound ? 1 : 0;
}

// ---- step 4c: the shadow pass does not depend on the camera -----------------------------------------------------------

/// --mode independence_selfcheck [--frames N]. For the t_sun arms: each object's sun draw in every frame is compared
/// between the path and the same path with the view turned round (the camera sees less or nothing). Also: an object the
/// camera culls is still drawn into the shadow pass when its row lists groups (offscreen_casters_drawn), and the sun map
/// of the two paths is equal.
int RunIndependenceSelfCheck(const Args& a, const Window& win) {
    (void)win;
    const SceneDesc desc = ReadSceneFile(a.Str("scene"));
    const std::vector<std::array<float, 6>> path = ReadScenePath(a.Str("path"));
    const int frames = static_cast<int>(a.Num("frames", 32));
    const int res = static_cast<int>(a.Num("res", 1024));
    if (frames < 1) Fail("bad --frames");
    const std::vector<const FrameArmDef*> arms = ParseFrameArms(a, "comb_a,comb_b,only_169");
    FrameRig R;
    BuildFrameRig(a, desc, res, R);
    const std::size_t n = R.rig.objects.size();
    const std::size_t F = static_cast<std::size_t>(frames);
    std::vector<std::array<float, 6>> turned(F);
    for (std::size_t i = 0; i < F; ++i) {
        turned[i] = path[i % path.size()];
        for (std::size_t c = 3; c < 6; ++c) turned[i][c] = -turned[i][c];
    }

    struct Rec {
        std::uint32_t drawnGeom = 0, cell = 0;
        bool ok = false, kept = false;
    };
    std::uint64_t differing = 0, offDrawn = 0, offMissing = 0, mapDiff = 0;
    for (const FrameArmDef* def : arms) {
        if (def->sun != SunKind::TSun) Fail("independence applies to the arms with a sun table: " + def->name);
        const std::vector<const FrameArmDef*> one{ def };
        std::vector<FrameArmState> st = MakeFrameArms(R, one);
        FrameArmState& A = st[0];
        std::vector<Rec> rec[2];
        std::vector<float> map0[2];
        for (int pass = 0; pass < 2; ++pass) {
            if (A.cam == CamKind::Onion) for (auto& op : A.cache.objs) op->run->Init(op->arms[0], CamState{});
            rec[pass].assign(F * n, Rec{});
            for (std::size_t i = 0; i < F; ++i) {
                const auto& f = pass == 0 ? path[i % path.size()] : turned[i];
                const M4 vp = DecideFrame(R, A, f, static_cast<std::uint32_t>(i));
                FrameLogs logs;
                SubmitFrame(R, A, vp, &logs);
                const std::vector<std::uint8_t> kept = KeptFlags(A, n);
                for (std::uint32_t k = 0; k < n; ++k) {
                    Rec& r = rec[pass][i * n + k];
                    const x169::SunDrawRecord* s = FindSun(logs, k);
                    if (s == nullptr) {
                        ++offMissing;
                        continue;
                    }
                    r.drawnGeom = s->drawnGeom;
                    r.cell = s->cell;
                    r.ok = SunDrawMatchesOwnRow(R, *s);
                    r.kept = kept[k] != 0;
                    const std::uint32_t own = R.rig.objects[k].geom;
                    if (!r.kept && R.sun.meshes[own].rowCount[r.cell] > 0) {
                        if (r.ok) ++offDrawn;
                        else ++offMissing;
                    }
                }
                if (i == 0) map0[pass] = x169::ReadDepth(R.sunMap);
            }
        }
        std::uint64_t armDiff = 0;
        for (std::size_t j = 0; j < F * n; ++j) {
            const Rec& x = rec[0][j];
            const Rec& y = rec[1][j];
            if (x.drawnGeom != y.drawnGeom || x.cell != y.cell || x.ok != y.ok) ++armDiff;
        }
        const std::uint64_t armMap = DifferingTexels(map0[0], map0[1]);
        differing += armDiff;
        mapDiff += armMap;
        std::printf("INDEPENDENCE_ARM arm=%s differing=%llu sun_map_differing_texels=%llu\n", def->name.c_str(),
                    static_cast<unsigned long long>(armDiff), static_cast<unsigned long long>(armMap));
    }
    std::printf("INDEPENDENCE_CHECK differing=%llu offscreen_casters_drawn=%llu offscreen_casters_missing=%llu "
                "sun_map_differing_texels=%llu frames=%d\n",
                static_cast<unsigned long long>(differing), static_cast<unsigned long long>(offDrawn),
                static_cast<unsigned long long>(offMissing), static_cast<unsigned long long>(mapDiff), frames);
    return (differing == 0 && offMissing == 0 && mapDiff == 0) ? 0 : 1;
}

// ---- step 4e: shadow bias (picture quality, the same for every arm) ----------------------------------------------------

/// --mode bias_selfcheck [--frames N]. The all_all arm's frames, shaded at several constant biases with the mask program
/// (r = lit by the sun map, g = max(n.l, 0) of the visible side). Pixels are counted only where the visible side faces
/// the sun (g > 0), for the primary numbers; the same numbers over n.l > 0.3 are a diagnostic (grazing angles).
/// Per bias: acne = lit pixels under the large reference (0.02) that are shadowed at the bias, as a share of the lit
/// pixels; peter-panning = shadow pixels under the small reference (0.0001) that are lit at the bias, as a share of them.
int RunBiasCheck(const Args& a, const Window& win) {
    (void)win;
    const SceneDesc desc = ReadSceneFile(a.Str("scene"));
    const std::vector<std::array<float, 6>> path = ReadScenePath(a.Str("path"));
    const int frames = static_cast<int>(a.Num("frames", 16));
    const int res = static_cast<int>(a.Num("res", 1024));
    if (frames < 1) Fail("bad --frames");
    FrameRig R;
    BuildFrameRig(a, desc, res, R);
    const FrameArmDef def{ "all_all", CamKind::DrawAll, SunKind::ShadowAll };
    const std::vector<const FrameArmDef*> one{ &def };
    std::vector<FrameArmState> st = MakeFrameArms(R, one);
    FrameArmState& A = st[0];
    // The mask program (the same lookup as the timed program). Swapped in for this check only.
    ShadeProg maskSp = MakeShadeProgram(true);
    std::swap(R.shade, maskSp);
    gl.ClearColor(0.0f, 0.0f, 0.0f, 0.0f);  // background: alpha 0, nothing else
    // [0] the small reference, [5] the large reference; [1] to [4] are the candidates.
    const std::vector<float> biases = { 0.0001f, 0.0005f, 0.0010f, 0.0020f, 0.0040f, 0.0200f };
    const std::size_t B = biases.size();
    // Two sets: set 0 = facing the sun (the primary numbers), set 1 = n.l > 0.3 (diagnostic).
    std::array<std::vector<std::uint64_t>, 2> acne{ std::vector<std::uint64_t>(B, 0), std::vector<std::uint64_t>(B, 0) };
    std::array<std::vector<std::uint64_t>, 2> peter{ std::vector<std::uint64_t>(B, 0), std::vector<std::uint64_t>(B, 0) };
    std::array<std::uint64_t, 2> litBig{ 0, 0 }, shadowSmall{ 0, 0 };
    const std::size_t px = static_cast<std::size_t>(res) * static_cast<std::size_t>(res);
    std::vector<std::vector<std::uint8_t>> lit(B, std::vector<std::uint8_t>(px, 0));
    std::vector<std::uint8_t> nl(px, 0);
    for (int i = 0; i < frames; ++i) {
        const auto& f = path[static_cast<std::size_t>(i) % path.size()];
        const M4 vp = DecideFrame(R, A, f, static_cast<std::uint32_t>(i));
        const Cam world = PathCam(f);
        for (std::size_t j = 0; j < B; ++j) {
            gl.UseProgram(R.shade.prog);
            gl.Uniform1f(R.shade.bias, biases[j]);
            gl.Uniform3f(R.shade.eye, world.eye.x, world.eye.y, world.eye.z);
            SubmitFrame(R, A, vp);
            const std::vector<std::uint8_t> img = ReadColour(R.rig);
            for (std::size_t p = 0; p < px; ++p) {
                lit[j][p] = img[4 * p] >= 128 ? 1 : 0;
                if (j == 0) nl[p] = img[4 * p + 1];  // n.l of the visible side, 8 bits, the same for every bias
            }
        }
        for (std::size_t p = 0; p < px; ++p) {
            for (std::size_t s = 0; s < 2; ++s) {
                const bool inSet = s == 0 ? nl[p] > 0 : nl[p] >= 77;  // 77 = 0.3 of 255
                if (!inSet) continue;
                if (lit[B - 1][p] == 1) {
                    ++litBig[s];
                    for (std::size_t j = 0; j < B; ++j) acne[s][j] += lit[j][p] == 0 ? 1u : 0u;
                }
                if (lit[0][p] == 0) {
                    ++shadowSmall[s];
                    for (std::size_t j = 0; j < B; ++j) peter[s][j] += lit[j][p] == 1 ? 1u : 0u;
                }
            }
        }
    }
    std::swap(R.shade, maskSp);  // back to the timed program (the process ends after this check)
    gl.Uniform1f(R.shade.bias, kShadowBias);
    int best = -1;
    double bestSum = 0.0;
    for (std::size_t s = 0; s < 2; ++s) {
        const char* name = s == 0 ? "facing" : "nl_above_0.3";
        for (std::size_t j = 0; j < B; ++j) {
            const double ac = litBig[s] > 0 ? 100.0 * static_cast<double>(acne[s][j]) / static_cast<double>(litBig[s]) : 0.0;
            const double pp = shadowSmall[s] > 0 ? 100.0 * static_cast<double>(peter[s][j]) / static_cast<double>(shadowSmall[s]) : 0.0;
            std::printf("BIAS_CHECK set=%s bias=%.4f acne_pct=%.4f peter_pct=%.4f\n", name, static_cast<double>(biases[j]), ac, pp);
            if (s == 0 && j >= 1 && j <= 4 && ac < 0.5 && pp < 0.5 && (best < 0 || ac + pp < bestSum)) {
                best = static_cast<int>(j);
                bestSum = ac + pp;
            }
        }
        std::printf("BIAS_CHECK set=%s lit_pixels=%llu shadow_pixels=%llu\n", name, static_cast<unsigned long long>(litBig[s]),
                    static_cast<unsigned long long>(shadowSmall[s]));
    }
    std::printf("BIAS_CHECK frames=%d default=%.4f\n", frames, static_cast<double>(kShadowBias));
    if (best >= 0) std::printf("BIAS_CHOSEN bias=%.4f\n", static_cast<double>(biases[static_cast<std::size_t>(best)]));
    else std::printf("BIAS_CHOSEN none (no candidate has acne and peter-panning both under 0.5 %%)\n");
    return 0;
}
