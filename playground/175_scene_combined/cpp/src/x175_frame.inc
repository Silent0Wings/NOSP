// ---- step 3 (idea 175): the combined frame, timed (--mode frame) ----------------------------------------------------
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

/// The GL side of one cache object (171's SubmitObject with the shaded draw): its network dispatch on a miss, then its list.
void SubmitObjectShaded(PartObject& o, const PartMesh& m, const CamState& c, const Decision& d, const ShadeProg& sp) {
    const Scene& sc = *m.sc;
    Arm& a = o.arms[0];
    switch (a.kind) {
    case Kind::Onion:
        if (d.cellMiss) {
            o.run->BindNet(a, *d.prog);
            sc.RunCull(*d.prog, d.cell, a.cmdBuf, d.slot * sc.partCount, a.counterBuf, d.slot);
        }
        DrawListShaded(sp, o.model, sc.vao, a.cmdBuf, a.counterBuf, d.slot * sc.partCount, d.slot, sc.partCount);
        break;
    default:
        Fail("SubmitObjectShaded: only the onion4 arm is wired into the frame");
    }
}

/// The camera pass of one frame for a cache arm: every kept object (decided before the query).
void SubmitCacheShaded(const SceneRig& rig, const MeshList& meshes, CacheArm& arm, const FrameBufs& b, const ShadeProg& sp) {
    for (const std::uint32_t k : b.kept) {
        PartObject& o = *arm.objs[k];
        SubmitObjectShaded(o, *meshes[rig.objects[k].geom], b.cams[k], b.decs[k], sp);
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
/// state, then the camera pass.
void SubmitFrame(FrameRig& R, FrameArmState& A, const M4& vp) {
    BindSunPass(R.sunMap, R.sunProg);
    x169::SubmitSunFrame(R.sun, A.sunArm, A.sd, R.sunMvp, nullptr);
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
        }
        break;
    case CamKind::Onion:
        SubmitCacheShaded(R.rig, R.meshes, A.cache, A.fb, R.shade);
        break;
    case CamKind::Table:
        for (const std::uint32_t k : A.kept) {
            const SceneObject& o = R.rig.objects[k];
            const x168::TableMesh& tm = *R.tables[o.geom];
            const std::uint32_t key = A.keys[k];
            // The maximum draw count is the row's own command count (the fix of idea 168).
            DrawListShaded(R.shade, o.model, tm.sc->vao, tm.cmdBuf, tm.counterBuf, tm.rowBase[key], key, tm.rowCount[key]);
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

    std::vector<const FrameArmDef*> arms;
    const std::string list = a.Has("arms") ? a.Str("arms") : std::string("plain,plain_b,all_all,comb_a,comb_b,only_171,only_168,only_169");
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

    const std::vector<MeshSpec> specs171 = ReadMeshTable(a.Str("meshes"));
    const std::vector<x168::MeshSpec> specs168 = x168::ReadMeshTable(a.Str("tables168"));
    const std::vector<x169::MeshSpec> specs169 = x169::ReadMeshTable(a.Str("tables169"));
    for (std::size_t i = 0; i < desc.meshPaths.size(); ++i) {
        if (i >= specs171.size() || specs171[i].path != desc.meshPaths[i]) Fail("--meshes disagrees with the scene file on mesh " + std::to_string(i));
        if (i >= specs168.size() || specs168[i].path != desc.meshPaths[i]) Fail("--tables168 disagrees with the scene file on mesh " + std::to_string(i));
        if (i >= specs169.size() || specs169[i].path != desc.meshPaths[i]) Fail("--tables169 disagrees with the scene file on mesh " + std::to_string(i));
    }
    if (specs171.size() != desc.meshPaths.size() || specs168.size() != desc.meshPaths.size() || specs169.size() != desc.meshPaths.size()) {
        Fail("the mesh tables and the scene file name different numbers of meshes");
    }

    FrameRig R;
    R.width = res;
    R.height = res;
    R.sunDir = x169::ParseSunDir(a.Has("sun") ? a.Str("sun") : std::string("30,50"));
    R.kernel = x169::Avx2Usable() ? x169::Kernel::Avx2 : x169::Kernel::Scalar;
    R.rig.Init(desc, res, res);
    const int power = nosp::tools::AcLineStatus();
    if (power != 1 && !a.allowBattery) {
        std::fprintf(stderr, "%s not on AC power; plug in or pass --allow-battery\n", kTag);
        return 3;
    }
    // 171's caches: one Scene and one network per mesh (read only).
    const Settings base = ReadSettings(a);
    std::vector<Settings> meshSettings;
    for (const MeshSpec& sp : specs171) {
        Settings ms = base;
        ms.width = res;
        ms.height = res;
        ms.rig = sp.rig;
        ms.unit = sp.unit;
        R.meshes.push_back(std::make_unique<PartMesh>(LoadPartMesh(BuildMeshScene(sp, ms), sp.weights)));
        meshSettings.push_back(ms);
    }
    // 168's tables: one table mesh per mesh (read only).
    x168::Settings base168;
    base168.width = res;
    base168.height = res;
    R.tables = x168::BuildTableMeshes(specs168, base168, res, res);
    // 169's sun world: the sun meshes with their tables.
    R.sun = x169::LoadSunWorld(a.Str("scene"), specs169);
    const int sunRes = static_cast<int>(a.Num("sun-res", x169::kSunMapRes));
    R.sunProg = x169::MakeDepthProgram(R.sunMvp);
    R.sunMap = x169::MakeDepthTarget(sunRes);
    SetShadowCompare(R.sunMap.tex);
    R.shade = MakeShadeProgram();
    for (const SceneObject& o : R.rig.objects) R.tfs.push_back(AffineFromModel(o.model));

    std::vector<FrameArmState> st(arms.size());
    for (std::size_t i = 0; i < arms.size(); ++i) {
        st[i].name = arms[i]->name;
        st[i].cam = arms[i]->cam;
        st[i].sunArm = arms[i]->sun == SunKind::TSun ? x169::SunArm::TSun : x169::SunArm::ShadowAll;
        if (st[i].cam == CamKind::Onion) {
            for (const SceneObject& o : R.rig.objects) {
                st[i].cache.objs.push_back(MakePartObject(*R.meshes[o.geom], "onion4", AffineFromModel(o.model), o.geom, meshSettings[o.geom]));
            }
            st[i].fb.cams.resize(R.rig.objects.size());
            st[i].fb.decs.resize(R.rig.objects.size());
        }
        if (st[i].cam == CamKind::Onion || st[i].cam == CamKind::Table) st[i].keys.assign(R.rig.objects.size(), 0);
    }
    auto indexOf = [&st](const std::string& name) {
        for (std::size_t i = 0; i < st.size(); ++i) if (st[i].name == name) return i;
        Fail("arm missing: " + name);
        return std::size_t{ 0 };
    };

    GLuint q = 0;
    gl.GenQueries(1, &q);
    std::fprintf(stderr, "%s frame: %zu objects, %u triangles, %zu meshes, sun map %d, camera %d\n", kTag, R.rig.objects.size(),
                 R.rig.allTris, R.rig.geoms.size(), sunRes, res);

    std::ofstream csv(a.Str("out"));
    if (!csv) Fail("cannot write " + a.Str("out"));
    csv.precision(12);
    csv << "# tool=nosp_x175_scene_combined mode=frame\n# renderer=" << win.renderer << "\n# gl_version=" << win.version
        << "\n# scene=" << a.Str("scene") << "\n# path=" << a.Str("path") << "\n# meshes=" << a.Str("meshes")
        << "\n# tables168=" << a.Str("tables168") << "\n# tables169=" << a.Str("tables169") << "\n# sun=" << a.Str("sun")
        << "\n# frames_per_sample=" << frames << "\n# smoke=" << (smoke ? 1 : 0) << "\n# objects=" << R.rig.objects.size()
        << "\n# camera_res=" << res << "\n# sun_res=" << sunRes << "\n";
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
