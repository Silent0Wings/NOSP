#pragma once
// ---- Idea 209: the shared and per-copy caches. Included by nosp_x213_many_copies.cpp after the scene types and before
// RunScene. playground/209.../scripts/timed_core.py replays this rule (its tests check the toy cases).
//
// The rule:
//  * lookups see the cache as it stood at the frame start;
//  * a kept copy is a HIT when (a) its held entry (the entry it last used) has its eye inside that entry's ball, or
//    (b) the table entry of its key (owner: its mesh for `shared`, its object for `per_copy`) has its eye inside the
//    ball. Otherwise it is a MISS;
//  * the distinct missing (owner, key) pairs are ranked by their best asker's screen size ((unit / distance)^2, largest
//    first, ties by the smaller copy index); the first `budget` pairs are answered: one cull dispatch each, all issued
//    before any read-back (one batch per frame);
//  * an answer is a NEW entry (no entry is overwritten in place): it becomes the table entry of its key and the held
//    entry of every copy whose eye lies in its ball this frame; a miss not covered this frame is drawn WHOLE, with one
//    DrawElements of the mesh (the baseline's own draw).
// Entries are owned by st.pool. SharedReset empties the caches and returns their GL buffers to a free list (reused, so
// nothing is allocated inside a timed frame once a sample has run); SharedRelease deletes the buffers.

struct SharedZone {
    double z0 = 2.0, d0 = 2.0, p = 1.0, zmax = 32.0, spo = 2.0, scale = 1.0;
};

struct SharedEntry {
    V3 eye{};
    float zone = 0.0f;
    GLuint cmd = 0, counter = 0;
    std::uint64_t key = 0;
    std::uint32_t owner = 0, mesh = 0;
    std::uint32_t parts = 0;  // idea 213: the part capacity the buffers were sized for (20 bytes per part)
};

/// idea 213 (fix A): a freed GL buffer pair with the part capacity it was sized for. A buffer is reused only by an answer
/// of a mesh with the same part count (an exact match), so a small mesh never gets a large mesh's buffer or the reverse.
struct SharedFreeBuf {
    GLuint cmd = 0, counter = 0;
    std::uint32_t parts = 0;
};

/// Host seconds per part of a frame, summed over a sample. `decide` runs inside the GPU timer for these arms; `list` is
/// not used by this arm (kept for the profile's columns) and stays 0.
struct SharedTimes {
    double decide = 0.0, batch = 0.0, list = 0.0, draw = 0.0;
    std::uint32_t answers = 0;  // idea 213: the answers issued in the frame (the profile's answers column)
};

struct SharedCounts {
    std::uint64_t kept = 0, hits = 0, heldHits = 0, misses = 0, answered = 0, whole = 0, calls = 0, batches = 0;
};

/// One kept copy of the last frame (holes and plans modes): its camera, distance in units, and its list (or whole).
struct CopyRecord {
    std::uint32_t copy = 0, mesh = 0;
    float distU = 0.0f;
    bool whole = false;
    GLuint cmd = 0, counter = 0;
    std::uint32_t cmdOff = 0, cntOff = 0;  // idea 213: bytes of the copy's list in cmd and of its count word in counter
    CamState cam;
};

struct SharedState {
    bool perCopy = false;
    int netIndex = 0;        // 0: the mesh's network (retrained); 1: idea 149's original (shared_old_net)
    bool keepLast = false;   // holes and plans modes: keep the frame's copy records
    bool wantHash = false;   // plans mode: hash the answered lists (read back, untimed)
    std::uint64_t maskHash = 0;
    std::vector<CopyRecord> last;
    SharedZone zone;
    std::uint32_t budget = 16;
    std::vector<std::map<std::uint64_t, SharedEntry*>> tables;  // table entry per key: one per mesh, or per object
    std::vector<SharedEntry*> held;                             // per object: the entry it last used
    std::vector<std::unique_ptr<SharedEntry>> pool;             // every entry answered since the last reset (owned)
    std::map<std::uint32_t, std::vector<SharedFreeBuf>> freeBufs;  // one free list per part count (reset entries, reused)
    std::uint64_t allocs = 0;                                   // GL buffer pairs allocated (the timed frames count theirs)
    std::vector<Affine> tfs;                                    // per object: its affine (object frame)
    std::vector<V3> meshRig;                                    // per mesh: rig centre (object frame)
    std::vector<float> meshUnit;                                // per mesh: unit radius
    std::uint64_t entries = 0;
};

/// The key of an object-frame eye: idea 200's lod_core.lod_keys with the zone of the eye's own shell. The distance is
/// computed in float32, as lod_keys does (d = eye - rig in float32; dist = max(sqrt(sum d*d), 1e-12)).
struct SharedKeyInfo {
    std::uint64_t key = 0;
    float zone = 0.0f;
    double distU = 0.0;
};

SharedKeyInfo SharedKeyOf(V3 eyeObj, V3 rig, float unit, const SharedZone& z) {
    const double kPi = 3.14159265358979323846;
    const float dx = static_cast<float>(eyeObj.x - rig.x), dy = static_cast<float>(eyeObj.y - rig.y),
                dz = static_cast<float>(eyeObj.z - rig.z);
    const float dist = std::max(std::sqrt(dx * dx + dy * dy + dz * dz), 1.0e-12f);
    const double distU = static_cast<double>(dist) / static_cast<double>(unit);
    const std::int64_t shell = static_cast<std::int64_t>(std::floor(std::log2(distU) * z.spo));
    const double dLow = std::pow(2.0, static_cast<double>(shell) / z.spo);
    const double zone = std::clamp(z.z0 * std::pow(dLow / z.d0, z.p), z.z0, z.zmax);
    const double el = std::asin(std::clamp(static_cast<double>(dy) / static_cast<double>(dist), -1.0, 1.0)) * 180.0 / kPi;
    double az = std::atan2(static_cast<double>(dz), static_cast<double>(dx)) * 180.0 / kPi;
    if (az < 0.0) az += 360.0;
    const std::int64_t bands = std::max<std::int64_t>(1, static_cast<std::int64_t>(std::nearbyint(180.0 / zone)));
    const std::int64_t band = std::clamp<std::int64_t>(static_cast<std::int64_t>(std::floor((el + 90.0) / 180.0 * static_cast<double>(bands))), 0, bands - 1);
    const double mid = (static_cast<double>(band) + 0.5) / static_cast<double>(bands) * 180.0 - 90.0;
    const std::int64_t cells = std::max<std::int64_t>(1, static_cast<std::int64_t>(std::nearbyint(360.0 * std::cos(mid * kPi / 180.0) / zone)));
    const std::int64_t cell = std::clamp<std::int64_t>(static_cast<std::int64_t>(std::floor(az / 360.0 * static_cast<double>(cells))), 0, cells - 1);
    SharedKeyInfo out;
    out.key = (static_cast<std::uint64_t>(shell + 512) << 40) | (static_cast<std::uint64_t>(band) << 20) | static_cast<std::uint64_t>(cell);
    out.zone = static_cast<float>(zone);
    out.distU = distU;
    return out;
}

/// The validity ball of an entry with its own zone (lod_core.inside_z with scale): angle at most zone / 2 and the distance
/// within half a shell's log-ratio.
bool SharedInside(V3 e, V3 s, V3 rig, float zone, const SharedZone& z) {
    const double ax = e.x - rig.x, ay = e.y - rig.y, az = e.z - rig.z;
    const double bx = s.x - rig.x, by = s.y - rig.y, bz = s.z - rig.z;
    const double la = std::max(std::sqrt(ax * ax + ay * ay + az * az), 1.0e-12);
    const double lb = std::max(std::sqrt(bx * bx + by * by + bz * bz), 1.0e-12);
    const double cosv = std::clamp((ax * bx + ay * by + az * bz) / (la * lb), -1.0, 1.0);
    const double ang = std::acos(cosv) * 180.0 / 3.14159265358979323846;
    return ang <= 0.5 * static_cast<double>(zone) * z.scale && std::fabs(std::log2(la / lb)) <= 0.5 / z.spo * z.scale;
}

/// BindNet for one network (the answers bind their mesh's network directly).
void SharedBindNet(const Net& n, const CullProg& p) {
    gl.BindBufferBase(kStorageBuffer, 3, n.wBuf);
    gl.BindBufferBase(kStorageBuffer, 4, n.eBuf);
    gl.UseProgram(p.id);
    gl.Uniform1f(p.zcut, Zcut(n.hideThreshold));
}

/// The zone (degrees) of a distance shell under the shared rule: the same formula as SharedKeyOf.
double SharedZoneOfShell(std::int64_t shell, const SharedZone& z) {
    const double dLow = std::pow(2.0, static_cast<double>(shell) / z.spo);
    return std::clamp(z.z0 * std::pow(dLow / z.d0, z.p), z.z0, z.zmax);
}

/// A candidate miss of one frame: its pair (owner, key), its copy and its screen size.
struct SharedCand {
    std::uint32_t owner = 0, copy = 0;
    std::uint64_t key = 0;
    double screen = 0.0;
};

/// The answer order of the distinct (owner, key) pairs: the best asker's screen (largest first, ties by the smaller copy
/// index). The first `budget` pairs are answered; answered[i] says whether candidate i's pair is answered. Pure: used by
/// the self-check; SharedFrame applies the same order.
std::vector<std::pair<std::uint32_t, std::uint64_t>> SharedRankPairs(const std::vector<SharedCand>& cands, std::size_t budget,
                                                                     std::vector<bool>& answered) {
    std::map<std::pair<std::uint32_t, std::uint64_t>, std::size_t> at;
    std::vector<SharedCand> best;
    for (const SharedCand& c : cands) {
        const auto pk = std::make_pair(c.owner, c.key);
        const auto it = at.find(pk);
        if (it == at.end()) {
            at[pk] = best.size();
            best.push_back(c);
        } else {
            SharedCand& b = best[it->second];
            if (c.screen > b.screen || (c.screen == b.screen && c.copy < b.copy)) b = c;
        }
    }
    std::vector<std::size_t> order(best.size());
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    std::sort(order.begin(), order.end(), [&](std::size_t x, std::size_t y) {
        if (best[x].screen != best[y].screen) return best[x].screen > best[y].screen;
        return best[x].copy < best[y].copy;
    });
    std::vector<std::pair<std::uint32_t, std::uint64_t>> out;
    std::vector<bool> ok(best.size(), false);
    for (std::size_t j = 0; j < std::min(budget, best.size()); ++j) {
        ok[order[j]] = true;
        out.emplace_back(best[order[j]].owner, best[order[j]].key);
    }
    answered.assign(cands.size(), false);
    for (std::size_t i = 0; i < cands.size(); ++i) answered[i] = ok[at.at(std::make_pair(cands[i].owner, cands[i].key))];
    return out;
}

/// One distinct missing pair of a frame. fresh: its answer this frame (nullptr when not answered).
struct SharedPair {
    std::uint32_t owner = 0, mesh = 0, copy = 0;
    std::uint64_t key = 0;
    double screen = 0.0;
    float zone = 0.0f;
    CamState cam;
    SharedEntry* fresh = nullptr;
};

/// One frame of a shared or per-copy arm. Host: the per-object frustum test (obj_frustum's), the object-frame cameras,
/// the keys, the held and table lookups, the ranking. GL: the answers (one dispatch each, issued together, before any
/// read-back), then one draw per kept copy: its list (a hit or an answer) or, when drawn whole, one DrawElements.
SharedCounts SharedFrame(SharedState& st, const SceneRig& rig, const MeshList& meshes, const std::array<float, 6>& f,
                         int w, int h, SharedTimes& t) {
    using Clock = std::chrono::steady_clock;
    const auto sec = [](Clock::time_point a, Clock::time_point b) { return std::chrono::duration<double>(b - a).count(); };
    Clock::time_point t0 = Clock::now();
    Planes planes;
    const M4 vp = SceneRig::ViewProj(f, w, h, planes);
    std::vector<std::uint32_t> kept;
    DecideKept(rig, "obj_frustum", planes, kept);
    const Cam world = PathCam(f);

    struct Work {
        std::uint32_t copy = 0, mesh = 0, owner = 0;
        CamState cam;
        std::uint64_t key = 0;
        double distU = 0.0;
        bool miss = false;
        SharedEntry* use = nullptr;  // the held or table entry, or this frame's answer; nullptr = drawn whole
    };
    SharedCounts c;
    c.kept = kept.size();
    std::vector<Work> work(kept.size());
    std::vector<SharedPair> pairs;
    std::map<std::pair<std::uint32_t, std::uint64_t>, std::size_t> pairAt;
    for (std::size_t i = 0; i < kept.size(); ++i) {
        const std::uint32_t k = kept[i];
        const std::uint32_t mesh = rig.objects[k].geom;
        const std::uint32_t owner = st.perCopy ? k : mesh;
        Work& wk = work[i];
        wk.copy = k;
        wk.mesh = mesh;
        wk.owner = owner;
        wk.cam = meshes[mesh]->sc->MakeCam(ObjectCamOf(st.tfs[k], world));
        const V3 eye = wk.cam.cam.eye;
        const SharedKeyInfo ki = SharedKeyOf(eye, st.meshRig[mesh], st.meshUnit[mesh], st.zone);
        wk.key = ki.key;
        wk.distU = ki.distU;
        // (a) the held entry: this copy's last entry, while its eye is inside the ball.
        SharedEntry* held = st.held[k];
        if (held != nullptr && held->owner == owner && SharedInside(eye, held->eye, st.meshRig[mesh], held->zone, st.zone)) {
            wk.use = held;
            c.hits++;
            c.heldHits++;
            continue;
        }
        // (b) the table entry of the key, while the eye is inside its ball.
        const auto& table = st.tables[owner];
        const auto it = table.find(ki.key);
        if (it != table.end() && SharedInside(eye, it->second->eye, st.meshRig[mesh], it->second->zone, st.zone)) {
            wk.use = it->second;
            c.hits++;
            continue;
        }
        wk.miss = true;
        c.misses++;
        const double screen = 1.0 / (ki.distU * ki.distU);
        const auto pk = std::make_pair(owner, ki.key);
        const auto pit = pairAt.find(pk);
        if (pit == pairAt.end()) {
            pairAt[pk] = pairs.size();
            SharedPair p;
            p.owner = owner;
            p.mesh = mesh;
            p.copy = k;
            p.key = ki.key;
            p.screen = screen;
            p.zone = ki.zone;
            p.cam = wk.cam;
            pairs.push_back(std::move(p));
        } else {
            SharedPair& p = pairs[pit->second];
            if (screen > p.screen || (screen == p.screen && k < p.copy)) {
                p.screen = screen;
                p.copy = k;
                p.mesh = mesh;
                p.zone = ki.zone;
                p.cam = wk.cam;
            }
        }
    }
    std::vector<std::size_t> order(pairs.size());
    std::iota(order.begin(), order.end(), std::size_t{ 0 });
    std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
        if (pairs[a].screen != pairs[b].screen) return pairs[a].screen > pairs[b].screen;
        return pairs[a].copy < pairs[b].copy;
    });
    const std::size_t nAns = std::min<std::size_t>(pairs.size(), static_cast<std::size_t>(st.budget));
    t.answers = static_cast<std::uint32_t>(nAns);
    t.decide += sec(t0, Clock::now());

    // The answers: one cull dispatch each, all before any read-back. Each answer is a new pool entry.
    t0 = Clock::now();
    std::vector<SharedEntry*> freshList;
    freshList.reserve(nAns);
    for (std::size_t j = 0; j < nAns; ++j) {
        SharedPair& p = pairs[order[j]];
        const PartMesh& m = *meshes[p.mesh];
        if (static_cast<std::size_t>(st.netIndex) >= m.nets.size()) {
            Fail("shared_old_net needs the mesh table's original network (the 10th token of the mesh line)");
        }
        auto up = std::make_unique<SharedEntry>();
        up->eye = p.cam.cam.eye;
        up->zone = p.zone;
        up->key = p.key;
        up->owner = p.owner;
        up->mesh = p.mesh;
        // idea 213 (fix A): one free list per part count; an answer pops from its mesh's list (O(1)). Only a list that is
        // empty allocates (counted in st.allocs; during a timed frame that is a timed allocation).
        const std::uint32_t wantParts = m.sc->partCount;
        std::vector<SharedFreeBuf>& freeList = st.freeBufs[wantParts];
        if (!freeList.empty()) {
            const SharedFreeBuf b = freeList.back();
            freeList.pop_back();
            // The capacity assert on the popped pair: its buffers must cover this mesh's list before RunCull writes it.
            if (b.parts < wantParts) Fail("shared arm: a free buffer is smaller than the mesh's part list");
            up->cmd = b.cmd;
            up->counter = b.counter;
            up->parts = b.parts;
        } else {
            up->cmd = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * wantParts, nullptr);
            up->counter = MakeBuffer(kStorageBuffer, 4, nullptr);
            up->parts = wantParts;
            st.allocs++;
        }
        SharedEntry* e = up.get();
        st.pool.push_back(std::move(up));
        p.fresh = e;
        freshList.push_back(e);
        const Net& net = m.nets[static_cast<std::size_t>(st.netIndex)];
        const CullProg& prog = m.sc->Cull("#define NET_ALL\n" + NetDefines(&net));
        SharedBindNet(net, prog);
        m.sc->RunCull(prog, p.cam, e->cmd, 0, e->counter, 0);
    }
    for (Work& wk : work) {
        if (!wk.miss) continue;
        const SharedPair& p = pairs[pairAt.at(std::make_pair(wk.owner, wk.key))];
        if (p.fresh != nullptr && SharedInside(wk.cam.cam.eye, p.fresh->eye, st.meshRig[wk.mesh], p.fresh->zone, st.zone)) {
            wk.use = p.fresh;
            c.answered++;
        } else {
            c.whole++;
        }
    }
    c.calls = nAns;
    c.batches = nAns > 0 ? 1 : 0;
    if (st.wantHash) {  // plans mode (untimed): FNV-1a over each answered list (count, then its commands)
        std::uint64_t h = 1469598103934665603ULL;
        for (const SharedEntry* e : freshList) {
            std::uint32_t n = 0;
            gl.BindBuffer(kStorageBuffer, e->counter);
            gl.GetBufferSubData(kStorageBuffer, 0, 4, &n);
            std::vector<std::uint8_t> bytes(std::size_t{ 20 } * n + 4, 0);
            std::memcpy(bytes.data(), &n, 4);
            if (n > 0) {
                gl.BindBuffer(kStorageBuffer, e->cmd);
                gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(std::size_t{ 20 } * n), bytes.data() + 4);
            }
            for (const std::uint8_t b : bytes) h = (h ^ b) * 1099511628211ULL;
        }
        st.maskHash = h;
    }
    t.batch += sec(t0, Clock::now());

    // The draw: a copy with a list draws its list (one indirect multi-draw, as the cached arms); a copy drawn whole draws
    // the mesh with one DrawElements, exactly as the baseline draws a copy.
    t0 = Clock::now();
    st.last.clear();
    for (const Work& wk : work) {
        const Scene& sc = *meshes[wk.mesh]->sc;
        const M4 mvp = Mul(vp, rig.objects[wk.copy].model);
        if (wk.use != nullptr) {
            DrawListMvp(sc, mvp, wk.use->cmd, 0, wk.use->counter, 0);
        } else {
            gl.UseProgram(sc.progDraw);
            gl.UniformMatrix4fv(sc.drawMvp, 1, 0, mvp.data());
            gl.BindVertexArray(sc.vao);
            gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * sc.triCount), kUnsignedInt, nullptr);
        }
        if (st.keepLast) {
            CopyRecord r;
            r.copy = wk.copy;
            r.mesh = wk.mesh;
            r.distU = static_cast<float>(wk.distU);
            r.whole = wk.use == nullptr;
            if (!r.whole) {
                r.cmd = wk.use->cmd;
                r.counter = wk.use->counter;
            }
            r.cam = wk.cam;
            st.last.push_back(r);
        }
    }
    t.draw += sec(t0, Clock::now());

    // Held entries and the table: the copies that used an entry hold it; each answer becomes its key's table entry.
    for (const Work& wk : work) {
        if (wk.use != nullptr) st.held[wk.copy] = wk.use;
    }
    for (const std::size_t idx : order) {
        const SharedPair& p = pairs[idx];
        if (p.fresh != nullptr) st.tables[p.owner][p.key] = p.fresh;
    }
    st.entries = st.pool.size();
    return c;
}

/// Empties the caches: the tables, the held entries and the pool. The GL buffers of the pool go to the free list (reused
/// by the next answers; nothing is deleted here).
void SharedReset(SharedState& st) {
    for (auto& tb : st.tables) tb.clear();
    for (auto& h : st.held) h = nullptr;
    for (auto& e : st.pool) st.freeBufs[e->parts].push_back(SharedFreeBuf{ e->cmd, e->counter, e->parts });
    st.pool.clear();
    st.entries = 0;
}

/// idea 213: untimed, after the priming. Every part count present in the scene gets a free list of at least `perMesh`
/// pairs per mesh with that count, so the timed frames pop pairs instead of allocating. Allocations here are not timed.
void SharedReserve(SharedState& st, const MeshList& meshes, std::size_t perMesh) {
    std::map<std::uint32_t, std::size_t> meshesOfParts;
    for (const auto& m : meshes) meshesOfParts[m->sc->partCount]++;
    for (const auto& kv : meshesOfParts) {
        std::vector<SharedFreeBuf>& freeList = st.freeBufs[kv.first];
        const std::size_t want = perMesh * kv.second;
        while (freeList.size() < want) {
            SharedFreeBuf b;
            b.parts = kv.first;
            b.cmd = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * kv.first, nullptr);
            b.counter = MakeBuffer(kStorageBuffer, 4, nullptr);
            freeList.push_back(b);
        }
    }
}

/// Resets and deletes the GL buffers (called once per arm, at the end of its use).
void SharedRelease(SharedState& st) {
    SharedReset(st);
    for (auto& kv : st.freeBufs) {
        for (auto& b : kv.second) {
            gl.DeleteBuffers(1, &b.cmd);
            gl.DeleteBuffers(1, &b.counter);
        }
    }
    st.freeBufs.clear();
}

/// Bytes of the stored command lists (20 bytes per part and a counter) of the pool. Unbounded store.
std::uint64_t SharedBytes(const SharedState& st, const SceneRig& rig, const MeshList& meshes) {
    (void)rig;
    std::uint64_t bytes = 0;
    for (const auto& e : st.pool) bytes += std::uint64_t{ 20 } * meshes[e->mesh]->sc->partCount + 4;
    return bytes;
}

/// Untimed: replays the frames that precede the sample's first frame (up to primeN of them) with the arm's own rule.
void SharedPrime(SharedState& st, const SceneRig& rig, const MeshList& meshes, const std::vector<std::array<float, 6>>& path,
                 std::size_t start, int primeN, int w, int h) {
    const std::size_t from = start > static_cast<std::size_t>(primeN) ? start - static_cast<std::size_t>(primeN) : 0;
    SharedTimes unused;
    for (std::size_t j = from; j < start; ++j) SharedFrame(st, rig, meshes, path[j % path.size()], w, h, unused);
}

/// Shared-cache toy checks (no GL): two copies with the same relative view share one answer; the budget answers the
/// largest on screen first; an unanswered miss is not answered (drawn whole); the zone per shell; the validity ball.
int RunSharedSelfCheck() {
    int failures = 0;
    const auto expect = [&](bool ok, const char* name) {
        std::fprintf(stderr, "SHARED_CHECK %s %s\n", name, ok ? "PASS" : "FAIL");
        if (!ok) ++failures;
    };
    {
        std::vector<SharedCand> c = { { 0, 0, 77, 1.0 }, { 0, 1, 77, 1.0 } };
        std::vector<bool> ans;
        const auto out = SharedRankPairs(c, 16, ans);
        expect(out.size() == 1 && ans[0] && ans[1], "two_copies_share_one_entry_and_one_answer");
    }
    {
        std::vector<SharedCand> c = { { 0, 0, 1, 0.1 }, { 0, 1, 2, 0.9 }, { 0, 2, 3, 0.5 } };
        std::vector<bool> ans;
        const auto out = SharedRankPairs(c, 2, ans);
        expect(out.size() == 2 && ans[1] && ans[2] && !ans[0], "budget_answers_largest_on_screen_first");
        expect(!ans[0], "unanswered_miss_is_drawn_whole");
    }
    {
        const SharedZone z;
        const std::int64_t shells[8] = { -2, 0, 2, 4, 6, 8, 10, 12 };
        const double want[8] = { 2, 2, 2, 4, 8, 16, 32, 32 };
        bool ok = true;
        for (int i = 0; i < 8; ++i) ok = ok && std::fabs(SharedZoneOfShell(shells[i], z) - want[i]) < 1e-9;
        expect(ok, "distance_aware_zone_per_shell");
    }
    {
        const SharedZone z;
        const V3 rig{ 0, 0, 0 };
        const V3 s{ 4, 0, 0 };
        expect(SharedInside(s, s, rig, 2.0f, z) && !SharedInside(V3{ 8, 0, 0 }, s, rig, 2.0f, z), "validity_ball");
    }
    std::fprintf(stderr, "SHARED_CHECK failures=%d\n", failures);
    return failures == 0 ? 0 : 1;
}
