#pragma once
// ---- Idea 213: the shared cache's answers as ONE batched GPU call per frame (shared_batch, shared_async).
// Included by nosp_x213_many_copies.cpp after x213_shared.hpp. The key, the validity ball, the held and table lookups and
// the ranking are idea 209's (SharedKeyOf, SharedInside, SharedBindNet, the screen order); only the timing of the answers
// is new.
//
//  * shared_batch: the frame's ranked misses (at most kBatchMax, a batch per mesh present) are evaluated by one compute
//    dispatch per mesh (cull.comp with BATCH: gl_WorkGroupID.y is the pose), and read back IN THE FRAME (glGetBufferSubData
//    of the counts waits for the GPU). The answers are usable by this frame's copies, as in 209.
//  * shared_async: the same dispatch, not read back in its frame. A fence (glFenceSync) follows it. At the start of each
//    later frame the fences are polled with glClientWaitSync at timeout 0 (never waits). A signalled batch is adopted (its
//    counts read, its entries made and put in the tables) before that frame's lookups. Until then its copies are drawn
//    whole. A key in flight is not requested again. At most kBatchRing batches are in flight; a frame that finds the ring
//    full requests nothing (its misses are drawn whole).
//
// Lists stay on the GPU: an entry draws its list with the command slot (slot * partCount) and the count slot (slot) of its
// batch, the offsets DrawListMvp already takes. Batch buffers are reused only after a reset (nothing in flight, no live
// entry). A reset drains the ring (outside the timed region of a sample).

constexpr GLenum kSyncGpuCommandsComplete = 0x9117;
constexpr GLenum kAlreadySignaled = 0x911A, kConditionSatisfied = 0x911C;
constexpr GLbitfield kSyncFlushCommandsBit = 0x00000001;
constexpr std::uint32_t kBatchMax = 16;   // answers per frame (the budget of 209's shared arm)
constexpr std::size_t kBatchRing = 4;     // batches in flight (shared_async)

/// GL buffers of one batch of one mesh: the lists (20 bytes per part and slot), the counts (one word per slot), the poses.
struct BatchBufs {
    GLuint cmd = 0, counter = 0, pose = 0;
    std::uint32_t mesh = 0, cap = 0;  // cap: the slots the buffers hold (a power of two, at least the batch's entries)
};

/// One answer: its pose (object-frame eye and forward), its key and validity ball, and where its list is.
struct BatchEntry {
    V3 eye{}, fwd{};
    float zone = 0.0f;
    std::uint64_t key = 0;
    std::uint32_t owner = 0, mesh = 0, slot = 0, listed = 0;
    BatchBufs* buf = nullptr;
};

/// One batch in flight (shared_async): its fence, its buffers, the frame it was issued in, and its entries (one per pose).
struct BatchPending {
    GLsync fence = nullptr;
    BatchBufs* buf = nullptr;
    std::uint64_t issued = 0;
    std::vector<BatchEntry> entries;
};

/// Host seconds per part of a frame (the profile's columns: decide, batch = dispatch and read-back or fence, list = the
/// arrivals of the async arm, draw) and the frame's in-flight and arrived batch counts.
struct BatchTimes {
    double decide = 0.0, batch = 0.0, list = 0.0, draw = 0.0;
    std::uint32_t inflight = 0, arrived = 0, answers = 0;  // answers: the answers issued in this frame
};

/// Per frame: the kept copies, hits, misses, answers issued (pairs), copies served by an answer, copies drawn whole,
/// copies drawn whole while their key is in flight, batches dispatched, batches arrived, batches in flight at frame end.
struct BatchCounts {
    std::uint64_t kept = 0, hits = 0, misses = 0, answered = 0, served = 0, whole = 0, wholeWaiting = 0, batches = 0,
                  arrived = 0, inflight = 0;
};

/// One answer as the parity pass records it: its mesh, key, pose, listed parts and the FNV-1a hash of its sorted part set.
struct BatchParityRow {
    std::uint64_t frame = 0, key = 0, hash = 0;
    std::uint32_t owner = 0, listed = 0;
    V3 eye{}, fwd{};
};

struct BatchState {
    bool async = false;        // shared_async (true) or shared_batch (false)
    bool recordParity = false; // the parity pass: every adopted answer is recorded, and counts are read back
    bool keepLast = false;     // the holes pass: the copy records of the last frame (untimed)
    std::vector<CopyRecord> last;
    std::uint32_t budget = kBatchMax;  // answers per frame (16; the shared_batch_b4 diagnostic arm uses 4)
    SharedZone zone;
    std::uint64_t frame = 0;   // frames since the last reset
    std::vector<std::map<std::uint64_t, BatchEntry*>> tables;  // table entry per key, one table per mesh
    std::vector<BatchEntry*> held;                             // per object: the entry it last used
    std::vector<std::unique_ptr<BatchEntry>> pool;             // every adopted answer since the last reset (owned)
    std::vector<std::unique_ptr<BatchBufs>> allBufs;           // every batch buffer ever made (released at the end)
    std::vector<BatchBufs*> freeBufs;                          // buffers no entry and no batch uses
    std::uint64_t allocs = 0;                                  // batch buffer sets allocated (timed frames count theirs)
    std::vector<BatchPending> inflight;                        // shared_async: issued, not yet adopted (issue order)
    std::set<std::pair<std::uint32_t, std::uint64_t>> pendingKeys;  // (mesh, key) of the in-flight answers
    std::vector<Affine> tfs;                                   // per object: its affine (object frame)
    std::vector<V3> meshRig;                                   // per mesh: rig centre (object frame)
    std::vector<float> meshUnit;                               // per mesh: unit radius
    std::uint64_t delaySum = 0, delayMax = 0, arrivals = 0;    // frames from issue to adoption, over the adopted answers
    std::vector<BatchParityRow> parity;
};

// ---- pure helpers (no GL): used by the frame and by RunBatchSelfCheck ----------------------------------------------

/// The pose words of a batch: per pose 8 floats, eye (xyz, 0) then forward (xyz, 0), in slot order (cull.comp BATCH).
std::vector<float> BatchPoseWords(const std::vector<BatchEntry>& entries) {
    std::vector<float> w(8 * entries.size(), 0.0f);
    for (std::size_t i = 0; i < entries.size(); ++i) {
        const BatchEntry& e = entries[i];
        w[8 * i + 0] = e.eye.x;
        w[8 * i + 1] = e.eye.y;
        w[8 * i + 2] = e.eye.z;
        w[8 * i + 4] = e.fwd.x;
        w[8 * i + 5] = e.fwd.y;
        w[8 * i + 6] = e.fwd.z;
    }
    return w;
}

/// The FNV-1a hash of a part set: the ids sorted, then hashed as 32-bit words (order of the list does not matter).
std::uint64_t BatchSetHash(std::vector<std::uint32_t> ids) {
    std::sort(ids.begin(), ids.end());
    std::uint64_t h = 1469598103934665603ULL;
    const auto mix = [&h](std::uint32_t v) {
        for (int s = 0; s < 4; ++s) h = (h ^ ((v >> (8 * s)) & 0xFFu)) * 1099511628211ULL;
    };
    mix(static_cast<std::uint32_t>(ids.size()));
    for (const std::uint32_t id : ids) mix(id);
    return h;
}

/// The mesh groups of the ranked answers (the first `count` of them): one group per mesh in order of first appearance,
/// each with the ranked indices it holds, in rank order.
std::vector<std::pair<std::uint32_t, std::vector<std::size_t>>> BatchGroups(const std::vector<std::uint32_t>& meshOfRank,
                                                                           std::size_t count) {
    std::vector<std::pair<std::uint32_t, std::vector<std::size_t>>> out;
    for (std::size_t j = 0; j < std::min(count, meshOfRank.size()); ++j) {
        std::size_t g = 0;
        while (g < out.size() && out[g].first != meshOfRank[j]) ++g;
        if (g == out.size()) out.emplace_back(meshOfRank[j], std::vector<std::size_t>{});
        out[g].second.push_back(j);
    }
    return out;
}

/// Ring rule: a new batch may be issued while fewer than kBatchRing are in flight.
bool BatchMayIssue(std::size_t inflightNow) { return inflightNow < kBatchRing; }

// ---- GL side ----------------------------------------------------------------------------------------------------

/// Makes one batch buffer set (no free list involved); owned by st.allBufs.
BatchBufs* BatchNewBufs(BatchState& st, std::uint32_t mesh, std::uint32_t parts, std::uint32_t cap) {
    auto up = std::make_unique<BatchBufs>();
    up->mesh = mesh;
    up->cap = cap;
    up->cmd = MakeBuffer(kStorageBuffer, std::size_t{ 20 } * parts * cap, nullptr);
    up->counter = MakeBuffer(kStorageBuffer, std::size_t{ 4 } * cap, nullptr);
    up->pose = MakeBuffer(kStorageBuffer, std::size_t{ 32 } * cap, nullptr);
    st.allBufs.push_back(std::move(up));
    return st.allBufs.back().get();
}

/// A batch buffer of a mesh: a free one of that mesh, else a new one (lists of kBatchMax slices of the mesh's parts).
BatchBufs* BatchAcquire(BatchState& st, std::uint32_t mesh, std::uint32_t parts, std::uint32_t slots) {
    std::uint32_t cap = 1;  // the smallest power of two that holds the batch: a 1-pose batch gets 1-slot buffers
    while (cap < slots) cap *= 2;
    for (std::size_t i = 0; i < st.freeBufs.size(); ++i) {
        if (st.freeBufs[i]->mesh != mesh || st.freeBufs[i]->cap != cap) continue;
        BatchBufs* b = st.freeBufs[i];
        st.freeBufs.erase(st.freeBufs.begin() + static_cast<std::ptrdiff_t>(i));
        return b;
    }
    st.allocs++;  // idea 213: a timed allocation when this runs inside a timed frame
    return BatchNewBufs(st, mesh, parts, cap);
}

/// idea 213: untimed, after the priming. Every mesh of the scene gets at least kBatchMax free buffers of each capacity class
/// (1, 2, 4, 8, 16), so a timed frame's batch pops one instead of allocating. Allocations made here are not timed.
void BatchReserve(BatchState& st, const MeshList& meshes) {
    for (std::uint32_t m = 0; m < meshes.size(); ++m) {
        const std::uint32_t parts = meshes[m]->sc->partCount;
        for (std::uint32_t cap = 1; cap <= kBatchMax; cap *= 2) {
            std::size_t have = 0;
            for (const BatchBufs* b : st.freeBufs) have += (b->mesh == m && b->cap == cap) ? 1 : 0;
            for (; have < kBatchMax; ++have) st.freeBufs.push_back(BatchNewBufs(st, m, parts, cap));
        }
    }
}

/// One batched dispatch of the mesh's network cull over the poses of `entries` (slot i = entries[i]): the counts cleared,
/// the poses uploaded, one dispatch with one work-group row per pose, and a barrier before any read or draw of the lists.
void BatchSubmit(const MeshList& meshes, BatchBufs* b, const std::vector<BatchEntry>& entries, bool readBack) {
    const PartMesh& m = *meshes[b->mesh];
    const std::uint32_t parts = m.sc->partCount;
    const std::size_t n = entries.size();
    if (n == 0 || n > b->cap) Fail("batch: more poses than the buffers hold");
    if (m.nets.empty()) Fail("shared_batch needs the mesh's network (the 10th token of the mesh line)");
    const std::vector<float> words = BatchPoseWords(entries);
    gl.BindBuffer(kStorageBuffer, b->pose);
    gl.BufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(4 * words.size()), words.data());
    gl.BindBuffer(kStorageBuffer, b->counter);
    gl.ClearBufferSubData(kStorageBuffer, kR32UI, 0, static_cast<GLsizeiptr>(4 * n), kRedInteger, kUnsignedInt, nullptr);
    const Net& net = m.nets[0];
    const CullProg& prog = m.sc->Cull("#define NET_ALL\n#define BATCH\n" + NetDefines(&net));
    SharedBindNet(net, prog);
    gl.BindBufferBase(kStorageBuffer, 0, m.sc->partsBuf);
    gl.BindBufferBase(kStorageBuffer, 1, b->cmd);
    gl.BindBufferBase(kStorageBuffer, 2, b->counter);
    gl.BindBufferBase(kStorageBuffer, 9, b->pose);
    gl.DispatchCompute((parts + 63) / 64, static_cast<GLuint>(n), 1);
    // The buffer-update bit is added only where a read-back of the counts follows (the parity and recheck paths).
    constexpr GLbitfield kBufferUpdateBarrier = 0x200;  // GL_BUFFER_UPDATE_BARRIER_BIT
    gl.MemoryBarrier(kStorageBarrier | kCommandBarrier | (readBack ? kBufferUpdateBarrier : 0u));
}

/// The sorted part set of one list: its count word at cntOff of counter, its commands at cmdOff of cmd (20 bytes each,
/// the part id in the fifth word). Reads the GPU (a wait when the list is not complete): untimed use only.
std::uint64_t PartSetHash(GLuint cmd, std::size_t cmdOff, GLuint counter, std::size_t cntOff, std::uint32_t parts,
                          std::uint32_t& listed) {
    std::uint32_t n = 0;
    gl.BindBuffer(kStorageBuffer, counter);
    gl.GetBufferSubData(kStorageBuffer, static_cast<GLintptr>(cntOff), 4, &n);
    n = std::min(n, parts);
    std::vector<std::uint32_t> ids;
    if (n > 0) {
        std::vector<std::uint32_t> cmds(std::size_t{ 5 } * n, 0);
        gl.BindBuffer(kStorageBuffer, cmd);
        gl.GetBufferSubData(kStorageBuffer, static_cast<GLintptr>(cmdOff), static_cast<GLsizeiptr>(20 * n), cmds.data());
        for (std::uint32_t k = 0; k < n; ++k) ids.push_back(cmds[5 * k + 4]);
    }
    listed = n;
    return BatchSetHash(ids);
}

/// Adopts a batch whose GL work is complete: reads its counts (one per slot) and makes one pool entry per pose. The caller
/// puts them in the tables (shared_async: before the frame's lookups; shared_batch: after them).
/// readCounts: the counts are read back (the parity pass only). The timed path never reads them: its draws use the GPU
/// count buffers, as 209's shared arm does; `listed` stays 0 there.
std::vector<BatchEntry*> BatchAdopt(BatchState& st, const std::vector<BatchEntry>& entries, BatchBufs* b, std::uint64_t issued,
                                    std::uint64_t frame, const MeshList& meshes, bool readCounts) {
    const std::size_t n = entries.size();
    std::vector<std::uint32_t> lens(n, 0);
    if (readCounts) {
        gl.BindBuffer(kStorageBuffer, b->counter);
        gl.GetBufferSubData(kStorageBuffer, 0, static_cast<GLsizeiptr>(4 * n), lens.data());
    }
    std::vector<BatchEntry*> out;
    out.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        auto up = std::make_unique<BatchEntry>(entries[i]);
        up->buf = b;
        up->listed = readCounts ? std::min(lens[i], meshes[entries[i].mesh]->sc->partCount) : 0u;
        BatchEntry* e = up.get();
        st.pool.push_back(std::move(up));
        out.push_back(e);
        const std::uint64_t delay = frame - issued;
        st.delaySum += delay;
        st.delayMax = std::max(st.delayMax, delay);
        st.arrivals++;
        if (st.recordParity) {
            BatchParityRow r;
            r.frame = frame;
            r.owner = e->owner;
            r.key = e->key;
            r.eye = e->eye;
            r.fwd = e->fwd;
            const std::uint32_t parts = meshes[e->mesh]->sc->partCount;
            r.hash = PartSetHash(b->cmd, static_cast<std::size_t>(e->slot) * parts * 20, b->counter, 4 * e->slot, parts, r.listed);
            st.parity.push_back(r);
        }
    }
    return out;
}

/// shared_async, untimed poll: the batches whose fence has signalled are adopted, in issue order. Never waits: the fence is
/// tested with timeout 0. Returns the number of batches adopted.
std::uint32_t BatchArrive(BatchState& st, const MeshList& meshes, std::uint64_t frame) {
    std::uint32_t arrived = 0;
    for (std::size_t i = 0; i < st.inflight.size();) {
        BatchPending& p = st.inflight[i];
        const GLenum r = gl.ClientWaitSync(p.fence, kSyncFlushCommandsBit, 0);
        if (r != kAlreadySignaled && r != kConditionSatisfied) {
            ++i;
            continue;
        }
        const std::vector<BatchEntry*> got = BatchAdopt(st, p.entries, p.buf, p.issued, frame, meshes, st.recordParity);
        for (BatchEntry* e : got) {
            st.tables[e->mesh][e->key] = e;
            st.pendingKeys.erase(std::make_pair(e->mesh, e->key));
        }
        gl.DeleteSync(p.fence);
        st.inflight.erase(st.inflight.begin() + static_cast<std::ptrdiff_t>(i));
        ++arrived;
    }
    return arrived;
}

/// Ends the batches in flight (outside the timed region): waits for the GPU, deletes the fences, forgets the pending keys.
void BatchDrain(BatchState& st) {
    if (!st.inflight.empty()) gl.Finish();
    for (BatchPending& p : st.inflight) gl.DeleteSync(p.fence);
    st.inflight.clear();
    st.pendingKeys.clear();
}

/// Empties the caches and the ring; every batch buffer goes back to the free list. Untimed.
void BatchReset(BatchState& st) {
    BatchDrain(st);
    for (auto& tb : st.tables) tb.clear();
    for (auto& h : st.held) h = nullptr;
    st.pool.clear();
    st.freeBufs.clear();
    for (auto& b : st.allBufs) st.freeBufs.push_back(b.get());
    st.frame = 0;
    st.delaySum = 0;
    st.delayMax = 0;
    st.arrivals = 0;
    st.parity.clear();
}

/// Deletes the GL buffers (called once per arm, at the end of the run).
void BatchRelease(BatchState& st) {
    BatchReset(st);
    for (auto& b : st.allBufs) {
        gl.DeleteBuffers(1, &b->cmd);
        gl.DeleteBuffers(1, &b->counter);
        gl.DeleteBuffers(1, &b->pose);
    }
    st.allBufs.clear();
    st.freeBufs.clear();
}

/// Bytes of the stored command slots of the adopted answers (20 bytes per part of the mesh and a count word each): the
/// slots are reserved, not counted, on the timed path (no read-back), so this is the reserved size.
std::uint64_t BatchBytes(const BatchState& st, const MeshList& meshes) {
    std::uint64_t bytes = 0;
    for (const auto& e : st.pool) bytes += std::uint64_t{ 20 } * meshes[e->mesh]->sc->partCount + 4;
    return bytes;
}

/// One frame of a batch arm. Host: the arrivals (async), the per-object frustum test, the cameras and keys, the held and
/// table lookups, the pending check, the ranking and the grouping by mesh. GL: one batched dispatch per mesh group (sync:
/// read back in this frame; async: a fence), then one draw per kept copy (its list, or one DrawElements when whole).
BatchCounts BatchFrame(BatchState& st, const SceneRig& rig, const MeshList& meshes, const std::array<float, 6>& f, int w,
                       int h, BatchTimes& t) {
    using Clock = std::chrono::steady_clock;
    const auto sec = [](Clock::time_point a, Clock::time_point b) { return std::chrono::duration<double>(b - a).count(); };
    const std::uint64_t frame = st.frame++;
    BatchCounts c;

    // 1. Arrivals (shared_async): polled, never waited for. They are the tables' entries before this frame's lookups.
    Clock::time_point t0 = Clock::now();
    if (st.async) c.arrived = BatchArrive(st, meshes, frame);
    t.list += sec(t0, Clock::now());

    // 2. Host decision: the kept copies, their cameras and keys, the lookups, the misses to request.
    t0 = Clock::now();
    Planes planes;
    const M4 vp = SceneRig::ViewProj(f, w, h, planes);
    std::vector<std::uint32_t> kept;
    DecideKept(rig, "obj_frustum", planes, kept);
    const Cam world = PathCam(f);
    struct Work {
        std::uint32_t copy = 0, mesh = 0;
        bool miss = false, waiting = false;
        double distU = 0.0;
        CamState cam;
        std::uint64_t key = 0;
        BatchEntry* use = nullptr;  // the held or table entry, or this frame's answer; nullptr = drawn whole
    };
    struct Pair {
        std::uint32_t mesh = 0, copy = 0;
        std::uint64_t key = 0;
        double screen = 0.0;
        float zone = 0.0f;
        CamState cam;
        BatchEntry* fresh = nullptr;  // sync: this frame's answer
    };
    c.kept = kept.size();
    std::vector<Work> work(kept.size());
    std::vector<Pair> pairs;
    std::map<std::pair<std::uint32_t, std::uint64_t>, std::size_t> pairAt;
    for (std::size_t i = 0; i < kept.size(); ++i) {
        const std::uint32_t k = kept[i];
        const std::uint32_t mesh = rig.objects[k].geom;
        Work& wk = work[i];
        wk.copy = k;
        wk.mesh = mesh;
        wk.cam = meshes[mesh]->sc->MakeCam(ObjectCamOf(st.tfs[k], world));
        const V3 eye = wk.cam.cam.eye;
        const SharedKeyInfo ki = SharedKeyOf(eye, st.meshRig[mesh], st.meshUnit[mesh], st.zone);
        wk.key = ki.key;
        wk.distU = ki.distU;
        BatchEntry* held = st.held[k];
        if (held != nullptr && held->mesh == mesh && SharedInside(eye, held->eye, st.meshRig[mesh], held->zone, st.zone)) {
            wk.use = held;
            c.hits++;
            continue;
        }
        const auto it = st.tables[mesh].find(ki.key);
        if (it != st.tables[mesh].end() && SharedInside(eye, it->second->eye, st.meshRig[mesh], it->second->zone, st.zone)) {
            wk.use = it->second;
            c.hits++;
            continue;
        }
        wk.miss = true;
        c.misses++;
        const auto pk = std::make_pair(mesh, ki.key);
        if (st.pendingKeys.count(pk) != 0) {  // in flight: drawn whole, and not requested again
            wk.waiting = true;
            continue;
        }
        const double screen = 1.0 / (ki.distU * ki.distU);
        const auto pit = pairAt.find(pk);
        if (pit == pairAt.end()) {
            pairAt[pk] = pairs.size();
            Pair p;
            p.mesh = mesh;
            p.copy = k;
            p.key = ki.key;
            p.screen = screen;
            p.zone = ki.zone;
            p.cam = wk.cam;
            pairs.push_back(std::move(p));
        } else {
            Pair& p = pairs[pit->second];
            if (screen > p.screen || (screen == p.screen && k < p.copy)) {
                p.screen = screen;
                p.copy = k;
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
    std::vector<std::uint32_t> meshOfRank(nAns);
    for (std::size_t j = 0; j < nAns; ++j) meshOfRank[j] = pairs[order[j]].mesh;
    const auto groups = BatchGroups(meshOfRank, nAns);
    t.decide += sec(t0, Clock::now());

    // 3. The batches: one per mesh group. Async: a fence each, and the pairs pending; a frame whose ring is full requests none.
    t0 = Clock::now();
    for (const auto& grp : groups) {
        if (st.async && !BatchMayIssue(st.inflight.size())) break;
        const std::uint32_t mesh = grp.first;
        std::vector<BatchEntry> entries;
        std::vector<std::size_t> members;  // pair indices, in slot order
        for (const std::size_t j : grp.second) {
            const std::size_t pi = order[j];
            const Pair& p = pairs[pi];
            BatchEntry e;
            e.eye = p.cam.cam.eye;
            e.fwd = p.cam.fwd;
            e.zone = p.zone;
            e.key = p.key;
            e.owner = mesh;
            e.mesh = mesh;
            e.slot = static_cast<std::uint32_t>(entries.size());
            entries.push_back(e);
            members.push_back(pi);
        }
        BatchBufs* b = BatchAcquire(st, mesh, meshes[mesh]->sc->partCount, static_cast<std::uint32_t>(entries.size()));
        BatchSubmit(meshes, b, entries, st.recordParity);
        c.batches++;
        if (st.async) {
            BatchPending pend;
            pend.fence = gl.FenceSync(kSyncGpuCommandsComplete, 0);
            gl.Flush();  // the fence's commands reach the GPU now, not at some later point
            pend.buf = b;
            pend.issued = frame;
            pend.entries = entries;
            for (const BatchEntry& e : entries) st.pendingKeys.insert(std::make_pair(e.mesh, e.key));
            st.inflight.push_back(std::move(pend));
            c.answered += entries.size();
        } else {
            // Read back in this frame: the counts (the wait for the GPU is here, inside the frame).
            const std::vector<BatchEntry*> got = BatchAdopt(st, entries, b, frame, frame, meshes, st.recordParity);
            for (std::size_t i = 0; i < got.size(); ++i) pairs[members[i]].fresh = got[i];
            c.answered += got.size();
        }
    }
    c.inflight = st.inflight.size();

    // 4. Each miss: this frame's answer when its own copy lies in the answer's ball (sync only); otherwise drawn whole.
    for (Work& wk : work) {
        if (!wk.miss) continue;
        if (wk.waiting) {
            c.whole++;
            c.wholeWaiting++;
            continue;
        }
        const Pair& p = pairs[pairAt.at(std::make_pair(wk.mesh, wk.key))];
        if (p.fresh != nullptr && SharedInside(wk.cam.cam.eye, p.fresh->eye, st.meshRig[wk.mesh], p.fresh->zone, st.zone)) {
            wk.use = p.fresh;
            c.served++;
        } else {
            c.whole++;
        }
    }
    t.batch += sec(t0, Clock::now());

    // 5. The draw: a copy with a list draws its list (its batch's slice and count word); a copy drawn whole draws its mesh once.
    t0 = Clock::now();
    for (const Work& wk : work) {
        const Scene& sc = *meshes[wk.mesh]->sc;
        const M4 mvp = Mul(vp, rig.objects[wk.copy].model);
        if (wk.use != nullptr) {
            DrawListMvp(sc, mvp, wk.use->buf->cmd, wk.use->slot * sc.partCount, wk.use->buf->counter, wk.use->slot);
        } else {
            gl.UseProgram(sc.progDraw);
            gl.UniformMatrix4fv(sc.drawMvp, 1, 0, mvp.data());
            gl.BindVertexArray(sc.vao);
            gl.DrawElements(kTriangles, static_cast<GLsizei>(3 * sc.triCount), kUnsignedInt, nullptr);
        }
    }
    // Holes pass only (keepLast): one record per kept copy, its list at the slice of its batch (byte offsets as the draw).
    if (st.keepLast) {
        st.last.clear();
        for (const Work& wk : work) {
            CopyRecord r;
            r.copy = wk.copy;
            r.mesh = wk.mesh;
            r.distU = static_cast<float>(wk.distU);
            r.whole = wk.use == nullptr;
            r.cam = wk.cam;
            if (!r.whole) {
                const std::uint32_t parts = meshes[wk.mesh]->sc->partCount;
                r.cmd = wk.use->buf->cmd;
                r.counter = wk.use->buf->counter;
                r.cmdOff = 20u * wk.use->slot * parts;
                r.cntOff = 4u * wk.use->slot;
            }
            st.last.push_back(r);
        }
    }
    // Held entries and tables: the copies that used an entry hold it; this frame's answers become their keys' entries
    // (lookups above saw the frame-start state).
    for (const Work& wk : work) {
        if (wk.use != nullptr) st.held[wk.copy] = wk.use;
    }
    for (const Pair& p : pairs) {
        if (p.fresh != nullptr) st.tables[p.mesh][p.key] = p.fresh;
    }
    t.draw += sec(t0, Clock::now());
    t.inflight = static_cast<std::uint32_t>(c.inflight);
    t.arrived = static_cast<std::uint32_t>(c.arrived);
    t.answers = static_cast<std::uint32_t>(c.answered);
    return c;
}

/// Untimed: the mask of one pose through the same batch path (one entry, its own buffers, read back at once). Its sorted
/// part-set hash: the parity check of shared_async's answers.
std::uint64_t BatchRecheck(BatchState& st, const MeshList& meshes, std::uint32_t mesh, V3 eye, V3 fwd) {
    BatchEntry e;
    e.eye = eye;
    e.fwd = fwd;
    e.mesh = mesh;
    e.owner = mesh;
    e.slot = 0;
    const std::vector<BatchEntry> one{ e };
    BatchBufs* b = BatchAcquire(st, mesh, meshes[mesh]->sc->partCount, 1);
    BatchSubmit(meshes, b, one, true);  // parity only: the counts are read back right below
    std::uint32_t listed = 0;
    const std::uint64_t h = PartSetHash(b->cmd, 0, b->counter, 0, meshes[mesh]->sc->partCount, listed);
    st.freeBufs.push_back(b);  // no entry uses it
    return h;
}

/// Untimed: the batch arms' frames replayed before a sample's first frame (as 209's SharedPrime).
void BatchPrime(BatchState& st, const SceneRig& rig, const MeshList& meshes, const std::vector<std::array<float, 6>>& path,
                std::size_t start, int primeN, int w, int h) {
    const std::size_t from = start > static_cast<std::size_t>(primeN) ? start - static_cast<std::size_t>(primeN) : 0;
    BatchTimes unused;
    for (std::size_t j = from; j < start; ++j) BatchFrame(st, rig, meshes, path[j % path.size()], w, h, unused);
}

/// Toy checks of the pure helpers (no GL).
int RunBatchSelfCheck() {
    int failures = 0;
    const auto expect = [&](bool ok, const char* name) {
        std::fprintf(stderr, "BATCH_CHECK %s %s\n", name, ok ? "PASS" : "FAIL");
        if (!ok) ++failures;
    };
    {
        const auto g = BatchGroups({ 0, 1, 0, 2 }, 4);
        expect(g.size() == 3 && g[0].first == 0 && g[0].second.size() == 2 && g[0].second[1] == 2 && g[2].second[0] == 3,
               "groups_by_mesh_in_rank_order");
        expect(BatchGroups({ 0, 1, 0, 2 }, 2).size() == 2, "groups_take_only_the_first_count");
    }
    {
        expect(BatchSetHash({ 3, 1, 2 }) == BatchSetHash({ 1, 2, 3 }), "set_hash_ignores_order");
        expect(BatchSetHash({ 1, 2 }) != BatchSetHash({ 1, 2, 3 }), "set_hash_sees_members");
        expect(BatchSetHash({}) != BatchSetHash({ 0 }), "set_hash_sees_empty_list");
    }
    {
        std::vector<BatchEntry> two(2);
        two[0].eye = V3{ 1, 2, 3 };
        two[0].fwd = V3{ 4, 5, 6 };
        two[1].eye = V3{ 7, 8, 9 };
        two[1].fwd = V3{ 10, 11, 12 };
        const std::vector<float> w = BatchPoseWords(two);
        expect(w.size() == 16 && w[0] == 1.0f && w[4] == 4.0f && w[8] == 7.0f && w[12] == 10.0f && w[14] == 12.0f,
               "pose_words_eye_then_forward_per_slot");
    }
    {
        expect(BatchMayIssue(0) && BatchMayIssue(kBatchRing - 1) && !BatchMayIssue(kBatchRing), "ring_full_requests_nothing");
    }
    std::fprintf(stderr, "BATCH_CHECK failures=%d\n", failures);
    return failures == 0 ? 0 : 1;
}
