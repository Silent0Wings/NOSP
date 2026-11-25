// nosp_x182_gpu_trace - idea 182: our own BVH trees traced by a compute shader, checked against the CPU kernel, and
// timed with idea 80's fair-timing rules. Plan: .ignore/implementation/plan_182_gpu_tracer_remeasure.md.
//
//   nosp_x182_gpu_trace --self-check                      CPU only: layouts, mirrors, order rule, tree file
//   nosp_x182_gpu_trace --gl-check --out PREFIX           a few seconds on the GPU: the built-in mesh, every layout,
//                                                         both ray sources, picture and counts against the CPU
//   nosp_x182_gpu_trace --mode count|verify|shot|time --trees CSV --arms CSV --out PREFIX
//                       (--poses CSV | --provenance JSON) [--mesh OBJ] [--layouts n32,n64,wide4]
//                       [--sizes 1920x1080,64x64] [--grid 64] [--grid-aspect 1] [--jitters 0,1] [--ct 1 --ci 1.2]
//                       [--warmup 5 --repeats 20 --order-seed S --stream 8] [--stack N] [--pool-mb 2048]
//                       [--max-views N] [--save-trees DIR] [--allow-battery]
//
// --trees CSV   `id,kind,arg,...` per line: the recipe of every tree (x182_rebuild.hpp).
// --arms CSV    header `view,arm,tree,fallback`; a view's lines are consecutive. `fallback` is the tree the arm traces
//               when its own tree's plane is rejected by the splitter (the winner's own rule), or empty.
// --save-trees DIR   every built tree is also written as DIR/<id>.x182tree (x182_rebuild.hpp WriteTreeFile), so a
//               later run loads it (kind `file`) instead of building it again.
// --poses CSV   the engine's poses file (ReadPosesCsv). --provenance: a dataset's .provenance.json; the poses are
//               regenerated from it (RegenerateCollectorPoses), and its scene bounds and split guard are used.
//
// Modes (every tree is built and checked on the CPU first; the trees of a batch of views stay resident on the GPU):
//   count    the winners' 64 x 64 ray grids (GenerateRayGrid, uploaded as they are): box and triangle tests of the
//            CPU kernel (the parity target against a winner's record), of the layout's CPU mirror and of the GPU
//            counting build, and the GPU picture against the kernel's. Nothing is timed.
//   verify   the timed picture sizes with camera rays: the shader's ray directions are read back and the CPU kernel
//            traces those same rays; the timed build's picture must equal the checking build's.
//   shot     screenshots: the GPU picture shaded by triangle normal, and its difference from the CPU picture.
//   time     per view: warm-up rounds, then timed rounds of ONE dispatch per frame type (arm x layout x size) in a
//            shuffled order (no two frames of one tree adjacent). Per frame: bindings and view uniforms, glFinish,
//            then the root uniform and the dispatch inside a GL_TIME_ELAPSED query. Query results are read after the
//            view's last round. No read-back, no barrier and no sync inside a timed frame. Afterwards, outside the
//            timed samples: a stream sample (several dispatches of one tree back to back in one query), the host
//            time of a memory barrier, and the read-back time.
//
// Outputs (PREFIX_<mode>.csv with `#` header lines; time mode also PREFIX_samples.csv; all modes PREFIX_trees.csv).
// Exit codes: 0 ok, 1 write failure, 2 usage or input error, 3 not on AC power (time mode) without --allow-battery,
// 4 a check failed (self-check, gl-check), 5 the GL context cannot run the compute shader.

#include "x182_common.hpp"

#include "PowerStatus.hpp"

#include <cstring>
#include <limits>
#include <sstream>

using namespace nosp::x182;
using namespace nosp::spatial;
namespace x149 = nosp::x149;

// A laptop with two GPUs: ask for the discrete one (as ideas 149 to 180 do). The flow still checks the renderer name.
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace {

[[noreturn]] void Fail(const std::string& what, int code = 2) {
    std::fprintf(stderr, "%s FAILED: %s\n", kTag, what.c_str());
    std::exit(code);
}

void Usage() {
    std::fprintf(stderr,
                 "usage: nosp_x182_gpu_trace --self-check\n"
                 "       nosp_x182_gpu_trace --gl-check --out PREFIX\n"
                 "       nosp_x182_gpu_trace --mode count|verify|shot|time --trees CSV --arms CSV --out PREFIX\n"
                 "                           (--poses CSV | --provenance JSON) [--mesh OBJ] [--layouts n32,n64,wide4]\n"
                 "                           [--sizes WxH,...] [--grid N] [--grid-aspect A] [--jitters a,b] [--ct X --ci X]\n"
                 "                           [--warmup W --repeats R --order-seed S --stream K] [--stack N] [--pool-mb M]\n"
                 "                           [--max-views N] [--allow-battery]\n");
}

bool ParseArgs(int argc, char** argv, Args& a) {
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--self-check") { a.selfCheck = true; continue; }
        if (arg == "--gl-check") { a.glCheck = true; continue; }
        if (arg == "--allow-battery") { a.allowBattery = true; continue; }
        if (i + 1 >= argc) { std::fprintf(stderr, "%s %s needs a value\n", kTag, arg.c_str()); return false; }
        const std::string v = argv[++i];
        std::uint32_t u = 0;
        if (arg == "--mode") a.mode = v;
        else if (arg == "--mesh") a.meshPath = v;
        else if (arg == "--poses") a.posesPath = v;
        else if (arg == "--provenance") a.provenancePath = v;
        else if (arg == "--trees") a.treesPath = v;
        else if (arg == "--arms") a.armsPath = v;
        else if (arg == "--out") a.outPrefix = v;
        else if (arg == "--save-trees") a.saveTrees = v;
        else if (arg == "--layouts") {
            a.layouts.clear();
            for (const std::string& s : SplitOn(v, ',')) {
                Layout l;
                if (!ParseLayout(s, l)) { std::fprintf(stderr, "%s unknown layout %s\n", kTag, s.c_str()); return false; }
                a.layouts.push_back(l);
            }
        } else if (arg == "--sizes") {
            a.sizes.clear();
            for (const std::string& s : SplitOn(v, ',')) {
                const std::vector<std::string> wh = SplitOn(s, 'x');
                std::uint32_t w = 0, h = 0;
                if (wh.size() != 2 || !ToU32(wh[0], w) || !ToU32(wh[1], h) || w == 0 || h == 0 || w > 8192 || h > 8192) return false;
                a.sizes.emplace_back(static_cast<int>(w), static_cast<int>(h));
            }
        } else if (arg == "--jitters") {
            a.jitters.clear();
            for (const std::string& s : SplitOn(v, ',')) {
                if (!ToU32(s, u)) return false;
                a.jitters.push_back(u);
            }
        } else if (arg == "--grid-aspect") { if (!ToFloat(v, a.gridAspect) || !(a.gridAspect > 0.0f)) return false; }
        else if (arg == "--ct") { if (!ToFloat(v, a.ct) || !(a.ct > 0.0f)) return false; }
        else if (arg == "--ci") { if (!ToFloat(v, a.ci) || !(a.ci > 0.0f)) return false; }
        else {
            if (!ToU32(v, u)) { std::fprintf(stderr, "%s bad value for %s\n", kTag, arg.c_str()); return false; }
            if (arg == "--grid") a.grid = u;
            else if (arg == "--warmup") a.warmup = u;
            else if (arg == "--repeats") a.repeats = u;
            else if (arg == "--order-seed") a.orderSeed = u;
            else if (arg == "--stream") a.stream = u;
            else if (arg == "--stack") a.stack = u;
            else if (arg == "--pool-mb") a.poolMb = u;
            else if (arg == "--max-views") a.maxViews = u;
            else { std::fprintf(stderr, "%s unknown argument: %s\n", kTag, arg.c_str()); return false; }
        }
    }
    if (a.selfCheck) return true;
    if (a.glCheck) return !a.outPrefix.empty();
    const bool mode = a.mode == "count" || a.mode == "verify" || a.mode == "shot" || a.mode == "time";
    if (!mode || a.treesPath.empty() || a.armsPath.empty() || a.outPrefix.empty()) return false;
    if (a.posesPath.empty() == a.provenancePath.empty()) { std::fprintf(stderr, "%s give --poses or --provenance, not both\n", kTag); return false; }
    if (a.layouts.empty() || a.sizes.empty() || a.jitters.empty() || a.repeats == 0 || a.grid < 16 || a.grid > 128) return false;
    return true;
}

// ---- inputs ------------------------------------------------------------------------------------------------------

void ReadTrees(const std::string& path, Scene& s) {
    std::ifstream in(path);
    if (!in) Fail("cannot open " + path);
    std::string line;
    for (std::size_t n = 1; std::getline(in, line); ++n) {
        if (line.empty() || line == "\r" || line[0] == '#') continue;
        std::vector<std::string> f = SplitOn(line, ',');
        if (f.size() < 2 || f[0].empty()) Fail(path + ":" + std::to_string(n) + ": not 'id,kind,args'");
        if (f[0] == "id" && f[1] == "kind") continue;
        TreeEntry e;
        e.spec.id = f[0];
        e.spec.kind = f[1];
        e.spec.args.assign(f.begin() + 2, f.end());
        if (!s.treeIndex.emplace(e.spec.id, static_cast<int>(s.trees.size())).second) Fail(path + ": tree id '" + f[0] + "' twice");
        s.trees.push_back(std::move(e));
    }
    if (s.trees.empty()) Fail(path + ": no trees");
}

void ReadArms(const std::string& path, Scene& s, std::uint32_t maxViews) {
    std::ifstream in(path);
    if (!in) Fail("cannot open " + path);
    std::string line;
    if (!std::getline(in, line) || SplitOn(line, ',') != std::vector<std::string>{ "view", "arm", "tree", "fallback" }) {
        Fail(path + ": the header must be 'view,arm,tree,fallback'");
    }
    std::set<std::uint32_t> seen;
    for (std::size_t n = 2; std::getline(in, line); ++n) {
        if (line.empty() || line == "\r") continue;
        std::vector<std::string> f = SplitOn(line + " ", ',');  // keeps an empty last field
        std::uint32_t v = 0;
        if (f.size() != 4 || !ToU32(f[0], v) || f[1].empty()) Fail(path + ":" + std::to_string(n) + ": not 'view,arm,tree,fallback'");
        if (v >= s.poses.size()) Fail(path + ":" + std::to_string(n) + ": view " + f[0] + " but there are " + std::to_string(s.poses.size()) + " poses");
        Arm arm;
        arm.name = f[1];
        const auto it = s.treeIndex.find(f[2]);
        if (it == s.treeIndex.end()) Fail(path + ":" + std::to_string(n) + ": unknown tree '" + f[2] + "'");
        arm.tree = it->second;
        if (!f[3].empty()) {
            const auto fb = s.treeIndex.find(f[3]);
            if (fb == s.treeIndex.end()) Fail(path + ":" + std::to_string(n) + ": unknown fallback tree '" + f[3] + "'");
            arm.fallback = fb->second;
        }
        if (s.groups.empty() || s.groups.back().view != v) {
            if (maxViews != 0 && s.groups.size() >= maxViews) break;
            if (!seen.insert(v).second) Fail(path + ":" + std::to_string(n) + ": view " + f[0] + " again after another view");
            s.groups.push_back(ViewGroup{ v, {} });
        }
        for (const Arm& other : s.groups.back().arms) {
            if (other.name == arm.name) Fail(path + ":" + std::to_string(n) + ": arm '" + arm.name + "' twice for view " + f[0]);
        }
        s.groups.back().arms.push_back(arm);
    }
    if (s.groups.empty()) Fail(path + ": no rows");
}

/// Builds every tree an arm names (and its fallback), checks it, and sizes it for every layout.
void BuildTrees(Scene& s, const Args& args, std::span<const Layout> layouts) {
    RebuildContext ctx{};
    ctx.tris = s.tris;
    ctx.boxes = s.boxes;
    ctx.sceneBounds = s.sceneBounds;
    ctx.minTriangleRatio = s.minTriangleRatio;
    ctx.ct = args.ct;
    ctx.ci = args.ci;
    ctx.axisCandidates = &s.axisCandidates;
    ctx.poses = &s.poses;
    ctx.arena = &s.arena;
    for (ViewGroup& g : s.groups) {
        for (Arm& arm : g.arms) {
            s.trees[static_cast<std::size_t>(arm.tree)].used = true;
            if (arm.fallback >= 0) s.trees[static_cast<std::size_t>(arm.fallback)].used = true;
        }
    }
    // A copy's source is built too.
    for (std::size_t i = 0; i < s.trees.size(); ++i) {
        TreeEntry& e = s.trees[i];
        e.source = static_cast<int>(i);
        if (e.spec.kind != "copy") continue;
        const auto it = e.spec.args.size() == 1 ? s.treeIndex.find(e.spec.args[0]) : s.treeIndex.end();
        if (it == s.treeIndex.end() || s.trees[static_cast<std::size_t>(it->second)].spec.kind == "copy") {
            Fail("tree '" + e.spec.id + "': copy needs the id of a tree that is not itself a copy");
        }
        e.source = it->second;
        if (e.used) s.trees[static_cast<std::size_t>(e.source)].used = true;
    }
    std::size_t built = 0;
    for (int pass = 0; pass < 2; ++pass) {  // sources first, then the copies
        for (TreeEntry& e : s.trees) {
            if (!e.used || (e.spec.kind == "copy") != (pass == 1)) continue;
            const auto t0 = Clock::now();
            if (e.spec.kind == "copy") {
                const TreeEntry& src = s.trees[static_cast<std::size_t>(e.source)];
                e.status = src.status;
                e.why = src.why;
                e.tree = src.tree;  // a separate object with its own storage: what the A/A arm traces
            } else if (e.spec.kind == "file") {
                e.status = e.spec.args.size() == 1 && ReadTreeFile(e.spec.args[0], e.tree, e.why) ? BuildStatus::Ok : BuildStatus::Failed;
                if (e.status == BuildStatus::Ok) {  // the file's depth is not trusted: the validator recomputes it
                    std::string why;
                    if (!ValidateCountedTree(e.tree, s.tris.size(), &why)) { e.status = BuildStatus::Failed; e.why = why; }
                }
            } else {
                e.status = Rebuild(ctx, e.spec, e.tree, e.why);
            }
            e.buildNs = ElapsedNs(t0);
            if (e.status == BuildStatus::Failed) Fail("tree '" + e.spec.id + "' (" + e.spec.kind + "): " + e.why);
            if (e.status == BuildStatus::Rejected) continue;
            std::string why;
            if (!CheckTree(e.tree, s.tris.size(), why)) Fail("tree '" + e.spec.id + "' fails the checks before upload: " + why);
            for (const Layout l : layouts) {
                PackedTree p;
                const auto p0 = Clock::now();
                if (!Pack(e.tree, l, p, why)) Fail("tree '" + e.spec.id + "' cannot be packed as " + LayoutName(l) + ": " + why);
                PerLayout& pl = e.lay[static_cast<int>(l)];
                pl.packNs = ElapsedNs(p0);
                pl.bytes = p.Bytes();
                pl.nodes = p.nodeCount;
                pl.stackNeed = p.stackNeed;
            }
            ++built;
            if (built % 20 == 0) std::fprintf(stderr, "%s trees built: %zu\n", kTag, built);  // a progress line for the stall watch
        }
    }
    for (ViewGroup& g : s.groups) {
        for (Arm& arm : g.arms) {
            const TreeEntry& e = s.trees[static_cast<std::size_t>(arm.tree)];
            arm.rejected = e.status == BuildStatus::Rejected;
            arm.traced = arm.rejected ? arm.fallback : arm.tree;
            if (arm.traced < 0 || s.trees[static_cast<std::size_t>(arm.traced)].status != BuildStatus::Ok) {
                Fail("view " + std::to_string(g.view) + ", arm '" + arm.name + "': its tree is rejected and it has no usable fallback");
            }
        }
    }
    if (!args.saveTrees.empty()) {
        for (const TreeEntry& e : s.trees) {
            if (!e.used || e.status != BuildStatus::Ok || e.spec.kind == "copy" || e.spec.kind == "file") continue;
            const std::string path = args.saveTrees + "/" + e.spec.id + ".x182tree";
            if (!WriteTreeFile(path, e.tree)) Fail("cannot write " + path, 1);
        }
    }
    std::fprintf(stderr, "%s %zu trees built and checked\n", kTag, built);
}

std::uint32_t StackFor(const Scene& s, const Args& args, std::span<const Layout> layouts) {
    std::uint32_t need = 0;
    for (const TreeEntry& e : s.trees) {
        if (!e.used || e.status != BuildStatus::Ok) continue;
        for (const Layout l : layouts) need = std::max(need, e.lay[static_cast<int>(l)].stackNeed);
    }
    if (args.stack != 0) {
        if (args.stack < need) Fail("--stack " + std::to_string(args.stack) + " but a tree needs " + std::to_string(need));
        return args.stack;
    }
    std::uint32_t stack = 32;  // the plan's size; larger only when a tree needs it, in steps of 16
    while (stack < need) stack += 16;
    return stack;
}

// ---- the window --------------------------------------------------------------------------------------------------

struct Window {
    std::string renderer, version;
    explicit Window(const char* title) {
        SetTraceLogLevel(LOG_WARNING);
        SetConfigFlags(FLAG_WINDOW_HIDDEN);
        InitWindow(64, 64, title);
        if (!IsWindowReady()) Fail("no window: the GL context could not be made", 5);
        std::string err;
        if (!x149::LoadGl(err)) Fail(err, 5);
        renderer = reinterpret_cast<const char*>(x149::gl.GetString(x149::kRenderer));
        x149::GLint major = 0, minor = 0;
        x149::gl.GetIntegerv(x149::kMajor, &major);
        x149::gl.GetIntegerv(x149::kMinor, &minor);
        version = std::to_string(major) + "." + std::to_string(minor);
        if (major < 4 || (major == 4 && minor < 3)) Fail("OpenGL " + version + ": compute shaders need 4.3", 5);
    }
    ~Window() {
        if (IsWindowReady()) CloseWindow();
    }
};

// ---- batches of resident trees -----------------------------------------------------------------------------------

/// Views [first, last) whose trees fit the pool together; uploads them. Trees stay resident for the whole batch.
std::size_t UploadBatch(Scene& s, Tracer& tr, std::span<const Layout> layouts, std::size_t first, std::uint64_t poolBytes) {
    for (TreeEntry& e : s.trees) {
        for (PerLayout& pl : e.lay) pl.resident = false;
    }
    std::set<int> in;
    std::uint64_t bytes[kLayoutCount] = {};
    std::size_t last = first;
    for (; last < s.groups.size(); ++last) {
        std::uint64_t add[kLayoutCount] = {};
        std::set<int> more;
        for (const Arm& arm : s.groups[last].arms) {
            if (in.count(arm.traced) != 0 || !more.insert(arm.traced).second) continue;
            for (const Layout l : layouts) add[static_cast<int>(l)] += s.trees[static_cast<std::size_t>(arm.traced)].lay[static_cast<int>(l)].bytes;
        }
        bool fits = true;
        for (const Layout l : layouts) fits = fits && bytes[static_cast<int>(l)] + add[static_cast<int>(l)] <= poolBytes;
        if (!fits && last > first) break;
        if (!fits) Fail("the trees of view " + std::to_string(s.groups[last].view) + " alone do not fit the pool; raise --pool-mb");
        in.insert(more.begin(), more.end());
        for (const Layout l : layouts) bytes[static_cast<int>(l)] += add[static_cast<int>(l)];
    }
    std::string err;
    for (const Layout l : layouts) {
        std::uint64_t nodeWords = 0, primWords = 0;
        std::vector<PackedTree> packed;
        std::vector<int> ids;
        for (const int id : in) {
            PackedTree p;
            if (!Pack(s.trees[static_cast<std::size_t>(id)].tree, l, p, err)) Fail(err);
            nodeWords += p.words.size() / 4u;
            primWords += p.prims.size();
            packed.push_back(std::move(p));
            ids.push_back(id);
        }
        if (!tr.Reserve(l, nodeWords, primWords, err)) Fail(err);
        for (std::size_t k = 0; k < ids.size(); ++k) {
            PerLayout& pl = s.trees[static_cast<std::size_t>(ids[k])].lay[static_cast<int>(l)];
            if (!tr.Upload(packed[k], pl.handle, err)) Fail("tree '" + s.trees[static_cast<std::size_t>(ids[k])].spec.id + "': " + err);
            pl.uploadNs = pl.handle.uploadNs;
            pl.resident = true;
        }
    }
    return last;
}

std::string TreesCsv(const Scene& s, std::span<const Layout> layouts) {
    std::ostringstream os;
    os << "tree,kind,status,nodes,prims,max_depth,build_ns";
    for (const Layout l : layouts) {
        const std::string n = LayoutName(l);
        os << "," << n << "_nodes," << n << "_bytes," << n << "_stack," << n << "_pack_ns," << n << "_upload_ns";
    }
    os << ",why\n";
    char buf[256];
    for (const TreeEntry& e : s.trees) {
        if (!e.used) continue;
        const bool ok = e.status == BuildStatus::Ok;
        std::snprintf(buf, sizeof(buf), "%s,%s,%s,%zu,%zu,%u,%.0f", e.spec.id.c_str(), e.spec.kind.c_str(), ok ? "ok" : "rejected",
                      ok ? e.tree.nodes.size() : std::size_t{ 0 }, ok ? e.tree.primIndices.size() : std::size_t{ 0 },
                      ok ? e.tree.maxDepth : 0u, e.buildNs);
        os << buf;
        for (const Layout l : layouts) {
            const PerLayout& pl = e.lay[static_cast<int>(l)];
            std::snprintf(buf, sizeof(buf), ",%u,%llu,%u,%.0f,%.0f", pl.nodes, static_cast<unsigned long long>(pl.bytes), pl.stackNeed,
                          pl.packNs, pl.uploadNs);
            os << buf;
        }
        std::string why = ok ? "" : e.why;
        std::replace(why.begin(), why.end(), ',', ';');
        os << "," << why << "\n";
    }
    return os.str();
}

// ---- pictures ----------------------------------------------------------------------------------------------------

/// The GPU picture shaded by the hit triangle's normal (a flat colour per triangle); a miss is dark blue-grey.
bool SaveShaded(const std::string& path, std::span<const Hit> hits, std::span<const Triangle> tris, const View& view, int w, int h,
                std::uint64_t& covered) {
    std::vector<unsigned char> rgb(static_cast<std::size_t>(w) * static_cast<std::size_t>(h) * 3u, 0);
    covered = 0;
    for (std::size_t i = 0; i < hits.size(); ++i) {
        unsigned char* p = rgb.data() + 3u * i;
        if (hits[i].t < 0.0f || hits[i].prim >= tris.size()) {
            p[0] = 18; p[1] = 22; p[2] = 34;
            continue;
        }
        ++covered;
        const Triangle& t = tris[hits[i].prim];
        const Vector3 e1{ t.v1.x - t.v0.x, t.v1.y - t.v0.y, t.v1.z - t.v0.z }, e2{ t.v2.x - t.v0.x, t.v2.y - t.v0.y, t.v2.z - t.v0.z };
        Vector3 n{ e1.y * e2.z - e1.z * e2.y, e1.z * e2.x - e1.x * e2.z, e1.x * e2.y - e1.y * e2.x };
        const float len = std::sqrt(n.x * n.x + n.y * n.y + n.z * n.z);
        if (len > 0.0f) { n.x /= len; n.y /= len; n.z /= len; }
        const float facing = std::fabs(n.x * view.fwd.x + n.y * view.fwd.y + n.z * view.fwd.z);  // 1 = facing the camera
        const float lit = 0.35f + 0.65f * facing;
        p[0] = static_cast<unsigned char>(255.0f * lit * (0.5f + 0.5f * n.x));
        p[1] = static_cast<unsigned char>(255.0f * lit * (0.5f + 0.5f * n.y));
        p[2] = static_cast<unsigned char>(255.0f * lit * (0.5f + 0.5f * n.z));
    }
    Image img{ rgb.data(), w, h, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8 };
    return ExportImage(img, path.c_str());
}

/// Grey where the two pictures agree on a hit, black where both miss, yellow on a tie, red where they differ.
bool SaveDiff(const std::string& path, std::span<const Hit> gpu, std::span<const Hit> cpu, int w, int h) {
    std::vector<unsigned char> rgb(static_cast<std::size_t>(w) * static_cast<std::size_t>(h) * 3u, 0);
    for (std::size_t i = 0; i < gpu.size() && i < cpu.size(); ++i) {
        unsigned char* p = rgb.data() + 3u * i;
        const bool hg = gpu[i].t >= 0.0f, hc = cpu[i].t >= 0.0f;
        const bool sameT = hg == hc && (!hg || FloatBits(gpu[i].t) == FloatBits(cpu[i].t));
        if (!sameT) { p[0] = 255; p[1] = 0; p[2] = 0; }
        else if (hg && gpu[i].prim != cpu[i].prim) { p[0] = 255; p[1] = 220; p[2] = 0; }
        else if (hg) { p[0] = p[1] = p[2] = 128; }
    }
    Image img{ rgb.data(), w, h, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8 };
    return ExportImage(img, path.c_str());
}

std::vector<Ray> RaysFrom(const View& view, std::span<const Vector3> dirs) {
    std::vector<Ray> rays(dirs.size());
    for (std::size_t i = 0; i < dirs.size(); ++i) rays[i] = Ray{ view.eye, dirs[i] };
    return rays;
}

// ---- count mode: the winners' ray grids ------------------------------------------------------------------------------

struct CountRow {
    std::uint64_t cpuBox = 0, cpuTri = 0, mirrorBox = 0, mirrorTri = 0, gpuBox = 0, gpuTri = 0;
    PictureDiff diff;
    std::uint64_t mirrorPixelDiff = 0;  ///< pixels whose GPU counts differ from the mirror's
};

/// One tree, one layout, one uploaded ray grid: the kernel, the mirror and the GPU counting build.
CountRow CountOne(const TreeEntry& e, Layout l, std::span<const Triangle> tris, std::span<const Ray> rays, Tracer& tr) {
    CountRow row;
    CountedScratch scratch;
    scratch.Reserve(e.tree);
    std::vector<Hit> cpu(rays.size());
    for (std::size_t i = 0; i < rays.size(); ++i) {
        const RayHit h = TraverseCountedTree<true>(e.tree, tris, rays[i], scratch);
        row.cpuBox += h.boxTests;
        row.cpuTri += h.triTests;
        if (h.t >= 0.0f) cpu[i] = Hit{ h.prim, h.t };
    }
    std::string err;
    PackedTree packed;
    if (!Pack(e.tree, l, packed, err)) Fail(err);
    MirrorScratch ms;
    ms.Reserve(packed);
    std::vector<MirrorHit> mirror(rays.size());
    for (std::size_t i = 0; i < rays.size(); ++i) {
        mirror[i] = TraceMirror(packed, tris, rays[i], ms);
        row.mirrorBox += mirror[i].boxTests;
        row.mirrorTri += mirror[i].triTests;
    }
    std::vector<Hit> gpu;
    std::vector<PixelCount> counts;
    if (!tr.Count(e.lay[static_cast<int>(l)].handle, RaySource::Buffer, gpu, counts, err)) Fail(err, 5);
    for (std::size_t i = 0; i < counts.size(); ++i) {
        row.gpuBox += counts[i].boxTests;
        row.gpuTri += counts[i].triTests;
        if (counts[i].boxTests != mirror[i].boxTests || counts[i].triTests != mirror[i].triTests) ++row.mirrorPixelDiff;
    }
    row.diff = ComparePictures(gpu, cpu);
    return row;
}

int RunCount(Scene& s, const Args& args, Tracer& tr, const Window& win) {
    std::ostringstream os;
    os << "# tool=nosp_x182_gpu_trace mode=count\n# renderer=" << win.renderer << "\n# gl_version=" << win.version
       << "\n# grid=" << args.grid << " grid_aspect=" << args.gridAspect << " ct=" << args.ct << " ci=" << args.ci
       << " stack=" << tr.StackEntries() << "\n"
       << "# cpu_* is TraverseCountedTree<true> (the winners' kernel) on GenerateRayGrid's rays; mirror_* is the layout's CPU mirror; "
          "gpu_* is the counting build\n"
       << "view,arm,tree,traced,rejected,layout,jitter,rays,cpu_box,cpu_tri,cpu_composite,mirror_box,mirror_tri,gpu_box,gpu_tri,"
          "gpu_composite,hit_px,id_diff_px,tie_px,t_diff_px,count_diff_px\n";
    std::string err;
    std::vector<Ray> rays;
    std::uint64_t bad = 0;
    for (std::size_t first = 0; first < s.groups.size();) {
        const std::size_t last = UploadBatch(s, tr, args.layouts, first, std::uint64_t{ args.poolMb } << 20);
        for (std::size_t g = first; g < last; ++g) {
            const ViewGroup& group = s.groups[g];
            for (const std::uint32_t jitter : args.jitters) {
                rays.clear();
                nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(s.poses[group.view].camera, args.grid, args.gridAspect, rays, jitter);
                if (rays.size() != std::size_t{ args.grid } * args.grid) Fail("view " + std::to_string(group.view) + ": the ray generator returned no grid");
                if (!tr.SetTarget(static_cast<int>(args.grid), static_cast<int>(args.grid), err) || !tr.SetRays(rays, err)) Fail(err, 5);
                for (const Arm& arm : group.arms) {
                    const TreeEntry& e = s.trees[static_cast<std::size_t>(arm.traced)];
                    for (const Layout l : args.layouts) {
                        const CountRow r = CountOne(e, l, s.tris, rays, tr);
                        const bool ok = r.diff.Same() && r.mirrorPixelDiff == 0 &&
                                        (l != Layout::N32 || (r.mirrorBox == r.cpuBox && r.mirrorTri == r.cpuTri));
                        if (!ok) ++bad;
                        char buf[512];
                        std::snprintf(buf, sizeof(buf), "%u,%s,%s,%s,%d,%s,%u,%zu,%llu,%llu,%.17g,%llu,%llu,%llu,%llu,%.17g,%llu,%llu,%llu,%llu,%llu\n",
                                      group.view, arm.name.c_str(), s.trees[static_cast<std::size_t>(arm.tree)].spec.id.c_str(), e.spec.id.c_str(),
                                      arm.rejected ? 1 : 0, LayoutName(l), jitter, rays.size(),
                                      static_cast<unsigned long long>(r.cpuBox), static_cast<unsigned long long>(r.cpuTri),
                                      CompositeTraversalCost(r.cpuBox, r.cpuTri, args.ct, args.ci),
                                      static_cast<unsigned long long>(r.mirrorBox), static_cast<unsigned long long>(r.mirrorTri),
                                      static_cast<unsigned long long>(r.gpuBox), static_cast<unsigned long long>(r.gpuTri),
                                      CompositeTraversalCost(r.gpuBox, r.gpuTri, args.ct, args.ci),
                                      static_cast<unsigned long long>(r.diff.hitPx), static_cast<unsigned long long>(r.diff.idDiff),
                                      static_cast<unsigned long long>(r.diff.ties), static_cast<unsigned long long>(r.diff.tDiff),
                                      static_cast<unsigned long long>(r.mirrorPixelDiff));
                        os << buf;
                    }
                }
            }
        }
        first = last;
        std::fprintf(stderr, "%s count: views done %zu / %zu\n", kTag, last, s.groups.size());
    }
    if (!WriteAll(args.outPrefix + "_count.csv", os.str()) || !WriteAll(args.outPrefix + "_trees.csv", TreesCsv(s, args.layouts))) return 1;
    std::printf("nosp_x182_gpu_trace count: %zu views, %llu rows differ from the CPU -> %s_count.csv\n", s.groups.size(),
                static_cast<unsigned long long>(bad), args.outPrefix.c_str());
    return 0;
}

// ---- verify and shot modes: camera rays at the timed sizes -------------------------------------------------------------

int RunVerifyOrShot(Scene& s, const Args& args, Tracer& tr, const Window& win, bool shots) {
    std::ostringstream os, ties;
    os << "# tool=nosp_x182_gpu_trace mode=" << (shots ? "shot" : "verify") << "\n# renderer=" << win.renderer << "\n# gl_version="
       << win.version << "\n# stack=" << tr.StackEntries() << "\n"
       << "# the CPU kernel traces the ray directions read back from the shader; timed_diff_px compares the timed build's picture "
          "with the checking build's\n"
       << "view,arm,tree,traced,rejected,layout,width,height,pixels,hit_px,id_diff_px,tie_px,t_diff_px,timed_diff_px"
       << (shots ? ",file,diff_file" : "") << "\n";
    ties << "view,arm,layout,width,height,x,y,gpu_prim,cpu_prim,t\n";
    std::string err;
    std::uint64_t bad = 0, tieRows = 0;
    for (std::size_t first = 0; first < s.groups.size();) {
        const std::size_t last = UploadBatch(s, tr, args.layouts, first, std::uint64_t{ args.poolMb } << 20);
        for (std::size_t g = first; g < last; ++g) {
            const ViewGroup& group = s.groups[g];
            for (const auto& [w, h] : args.sizes) {
                const View view = MakeView(s.poses[group.view].camera, static_cast<float>(w) / static_cast<float>(h));
                if (!tr.SetTarget(w, h, err)) Fail(err, 5);
                tr.SetView(view);
                std::map<int, std::vector<Hit>> cpuOf;  // per traced tree: the kernel's picture on the shader's rays
                std::vector<Vector3> dirs0;
                for (const Arm& arm : group.arms) {
                    const TreeEntry& e = s.trees[static_cast<std::size_t>(arm.traced)];
                    for (const Layout l : args.layouts) {
                        const TreeHandle& handle = e.lay[static_cast<int>(l)].handle;
                        std::vector<Hit> check, timed;
                        std::vector<Vector3> dirs;
                        if (!tr.TraceWithRays(handle, check, dirs, err)) Fail(err, 5);
                        if (!tr.Prepare(l, RaySource::Camera, err)) Fail(err, 5);
                        tr.Dispatch(handle);
                        if (!tr.ReadHits(timed, err)) Fail(err, 5);
                        if (dirs0.empty()) dirs0 = dirs;
                        // Every build must use the same rays: the directions are compared bit for bit.
                        const bool sameRays = dirs.size() == dirs0.size() && std::memcmp(dirs.data(), dirs0.data(), dirs.size() * sizeof(Vector3)) == 0;
                        if (!sameRays) Fail("the shader's ray directions differ between two builds", 4);
                        auto it = cpuOf.find(arm.traced);
                        if (it == cpuOf.end()) {
                            const std::vector<Ray> rays = RaysFrom(view, dirs);
                            std::vector<Hit> cpu;
                            KernelHits(e.tree, s.tris, rays, cpu);
                            it = cpuOf.emplace(arm.traced, std::move(cpu)).first;
                        }
                        std::vector<std::size_t> tiePx;
                        const PictureDiff d = ComparePictures(check, it->second, &tiePx);
                        const PictureDiff td = ComparePictures(timed, check);
                        const std::uint64_t timedDiff = td.tDiff + td.idDiff;
                        if (!d.Same() || timedDiff != 0) ++bad;
                        for (const std::size_t px : tiePx) {
                            if (tieRows++ >= 2000) break;
                            ties << group.view << "," << arm.name << "," << LayoutName(l) << "," << w << "," << h << "," << px % static_cast<std::size_t>(w)
                                 << "," << px / static_cast<std::size_t>(w) << "," << check[px].prim << "," << it->second[px].prim << "," << check[px].t << "\n";
                        }
                        char buf[400];
                        std::snprintf(buf, sizeof(buf), "%u,%s,%s,%s,%d,%s,%d,%d,%llu,%llu,%llu,%llu,%llu,%llu", group.view, arm.name.c_str(),
                                      s.trees[static_cast<std::size_t>(arm.tree)].spec.id.c_str(), e.spec.id.c_str(), arm.rejected ? 1 : 0,
                                      LayoutName(l), w, h, static_cast<unsigned long long>(d.pixels), static_cast<unsigned long long>(d.hitPx),
                                      static_cast<unsigned long long>(d.idDiff), static_cast<unsigned long long>(d.ties),
                                      static_cast<unsigned long long>(d.tDiff), static_cast<unsigned long long>(timedDiff));
                        os << buf;
                        if (shots) {
                            const std::string stem = args.outPrefix + "_v" + std::to_string(group.view) + "_" + arm.name + "_" + LayoutName(l) +
                                                     "_" + std::to_string(w) + "x" + std::to_string(h);
                            std::uint64_t covered = 0;
                            if (!SaveShaded(stem + ".png", timed, s.tris, view, w, h, covered) ||
                                !SaveDiff(stem + "_diff.png", timed, it->second, w, h)) {
                                Fail("cannot write " + stem + ".png", 1);
                            }
                            os << "," << stem << ".png," << stem << "_diff.png";
                        }
                        os << "\n";
                    }
                }
            }
        }
        first = last;
        std::fprintf(stderr, "%s %s: views done %zu / %zu\n", kTag, shots ? "shot" : "verify", last, s.groups.size());
    }
    const std::string name = shots ? "_shot" : "_verify";
    if (!WriteAll(args.outPrefix + name + ".csv", os.str()) || !WriteAll(args.outPrefix + name + "_ties.csv", ties.str()) ||
        !WriteAll(args.outPrefix + "_trees.csv", TreesCsv(s, args.layouts))) {
        return 1;
    }
    std::printf("nosp_x182_gpu_trace %s: %zu views, %llu rows differ from the CPU -> %s%s.csv\n", shots ? "shot" : "verify", s.groups.size(),
                static_cast<unsigned long long>(bad), args.outPrefix.c_str(), name.c_str());
    return 0;
}

// ---- time mode ---------------------------------------------------------------------------------------------------

struct FrameType {
    std::size_t arm = 0;
    Layout layout = Layout::N32;
    std::size_t size = 0;
    int key = 0;                 ///< source tree, layout and size: two frames with one key are never adjacent
    const TreeHandle* handle = nullptr;
};

int RunTime(Scene& s, const Args& args, Tracer& tr, const Window& win) {
    const int powerStart = nosp::tools::AcLineStatus();
    if (powerStart != 1 && !args.allowBattery) {
        std::fprintf(stderr, "%s power: %s -- refusing to time; plug in or pass --allow-battery\n", kTag, powerStart == 0 ? "on battery" : "unknown");
        return 3;
    }
    std::ostringstream rows, samples;
    samples << "view,arm,layout,width,height,round,gpu_ns,submit_ns,finish_ns\n";
    std::string err;
    std::mt19937 orderRng(args.orderSeed);
    std::size_t adjacentSameTree = 0, timedFrames = 0;
    const std::size_t perKey = args.layouts.size() * args.sizes.size();
    const auto t0 = Clock::now();
    std::vector<x149::GLuint> queries;
    x149::GLuint scratchQuery = 0;
    x149::gl.GenQueries(1, &scratchQuery);
    for (std::size_t first = 0; first < s.groups.size();) {
        const std::size_t last = UploadBatch(s, tr, args.layouts, first, std::uint64_t{ args.poolMb } << 20);
        for (std::size_t g = first; g < last; ++g) {
            const ViewGroup& group = s.groups[g];
            std::vector<FrameType> types;
            for (std::size_t a = 0; a < group.arms.size(); ++a) {
                const TreeEntry& e = s.trees[static_cast<std::size_t>(group.arms[a].traced)];
                for (std::size_t li = 0; li < args.layouts.size(); ++li) {
                    for (std::size_t si = 0; si < args.sizes.size(); ++si) {
                        FrameType f;
                        f.arm = a;
                        f.layout = args.layouts[li];
                        f.size = si;
                        f.key = static_cast<int>(static_cast<std::size_t>(e.source) * perKey + li * args.sizes.size() + si);
                        f.handle = &e.lay[static_cast<int>(f.layout)].handle;
                        types.push_back(f);
                    }
                }
            }
            const std::size_t n = types.size();
            std::vector<int> keys(n);
            for (std::size_t k = 0; k < n; ++k) keys[k] = types[k].key;
            std::vector<View> views(args.sizes.size());
            for (std::size_t si = 0; si < args.sizes.size(); ++si) {
                views[si] = MakeView(s.poses[group.view].camera, static_cast<float>(args.sizes[si].first) / static_cast<float>(args.sizes[si].second));
            }
            if (queries.size() < n * args.repeats) {
                const std::size_t old = queries.size();
                queries.resize(n * args.repeats, 0);
                x149::gl.GenQueries(static_cast<x149::GLsizei>(queries.size() - old), queries.data() + old);
            }
            std::vector<double> submitNs(n * args.repeats, 0.0), finishNs(n * args.repeats, 0.0);
            int previous = kNoKey;
            const void* lastTree = nullptr;
            // One frame: bindings and view uniforms, glFinish (an empty queue), then the root uniform and the dispatch.
            const auto frame = [&](std::size_t k, x149::GLuint query, double* submit, double* finish) {
                const FrameType& f = types[k];
                const TreeEntry& e = s.trees[static_cast<std::size_t>(group.arms[f.arm].traced)];
                const void* tree = &s.trees[static_cast<std::size_t>(e.source)];
                if (tree == lastTree && previous == f.key) ++adjacentSameTree;
                lastTree = tree;
                previous = f.key;
                if (!tr.SetTarget(args.sizes[f.size].first, args.sizes[f.size].second, err)) Fail(err, 5);
                tr.SetView(views[f.size]);
                if (!tr.Prepare(f.layout, RaySource::Camera, err)) Fail(err, 5);
                const auto a0 = Clock::now();
                x149::gl.Finish();
                const auto a1 = Clock::now();
                tr.DispatchTimed(*f.handle, query);
                const auto a2 = Clock::now();
                if (finish != nullptr) *finish = std::chrono::duration<double, std::nano>(a1 - a0).count();
                if (submit != nullptr) *submit = std::chrono::duration<double, std::nano>(a2 - a1).count();
            };
            int roundPrev = kNoKey;
            for (std::uint32_t w = 0; w < args.warmup; ++w) {
                const std::vector<std::size_t> order = DrawOrder(orderRng, keys, roundPrev);
                roundPrev = keys[order.back()];
                for (const std::size_t k : order) frame(k, scratchQuery, nullptr, nullptr);
            }
            for (std::uint32_t r = 0; r < args.repeats; ++r) {
                const std::vector<std::size_t> order = DrawOrder(orderRng, keys, roundPrev);
                roundPrev = keys[order.back()];
                for (const std::size_t k : order) frame(k, queries[k * args.repeats + r], &submitNs[k * args.repeats + r], &finishNs[k * args.repeats + r]);
            }
            timedFrames += n * args.repeats;
            // The results, read once the view's last timed frame is submitted.
            std::vector<std::vector<double>> gpuNs(n, std::vector<double>(args.repeats, 0.0));
            for (std::size_t k = 0; k < n; ++k) {
                for (std::uint32_t r = 0; r < args.repeats; ++r) {
                    std::uint64_t ns = 0;
                    x149::gl.GetQueryObjectui64v(queries[k * args.repeats + r], x149::kQueryResult, &ns);
                    gpuNs[k][r] = static_cast<double>(ns);
                }
            }
            // Outside the timed samples: the stream sample, the barrier and the read-back.
            for (std::size_t k = 0; k < n; ++k) {
                const FrameType& f = types[k];
                const Arm& arm = group.arms[f.arm];
                const TreeEntry& e = s.trees[static_cast<std::size_t>(arm.traced)];
                const int w = args.sizes[f.size].first, h = args.sizes[f.size].second;
                double streamNs = -1.0, barrierNs = -1.0, readbackNs = -1.0;
                if (!tr.SetTarget(w, h, err)) Fail(err, 5);
                tr.SetView(views[f.size]);
                if (!tr.Prepare(f.layout, RaySource::Camera, err)) Fail(err, 5);
                if (args.stream > 0) {
                    x149::gl.Finish();
                    x149::gl.BeginQuery(x149::kTimeElapsed, scratchQuery);
                    for (std::uint32_t i = 0; i < args.stream; ++i) tr.Dispatch(*f.handle);
                    x149::gl.EndQuery(x149::kTimeElapsed);
                    std::uint64_t ns = 0;
                    x149::gl.GetQueryObjectui64v(scratchQuery, x149::kQueryResult, &ns);
                    streamNs = static_cast<double>(ns) / static_cast<double>(args.stream);
                }
                if (args.extraSamples > 0) {
                    std::vector<double> barrier, readback;
                    std::vector<Hit> hits;
                    for (std::uint32_t i = 0; i < args.extraSamples; ++i) {
                        x149::gl.Finish();
                        tr.Dispatch(*f.handle);
                        const auto b0 = Clock::now();
                        x149::gl.MemoryBarrier(x149::kAllBarriers);
                        barrier.push_back(ElapsedNs(b0));
                        x149::gl.Finish();  // the dispatch is done: what follows is the copy alone
                        const auto r0 = Clock::now();
                        if (!tr.ReadHits(hits, err)) Fail(err, 5);
                        readback.push_back(ElapsedNs(r0));
                    }
                    barrierNs = Quantile(barrier, 0.5);
                    readbackNs = Quantile(readback, 0.5);
                }
                std::vector<double> sub(submitNs.begin() + static_cast<std::ptrdiff_t>(k * args.repeats), submitNs.begin() + static_cast<std::ptrdiff_t>((k + 1) * args.repeats));
                std::vector<double> fin(finishNs.begin() + static_cast<std::ptrdiff_t>(k * args.repeats), finishNs.begin() + static_cast<std::ptrdiff_t>((k + 1) * args.repeats));
                char buf[640];
                std::snprintf(buf, sizeof(buf), "%u,%s,%s,%s,%d,%s,%d,%d,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f\n", group.view,
                              arm.name.c_str(), s.trees[static_cast<std::size_t>(arm.tree)].spec.id.c_str(), e.spec.id.c_str(), arm.rejected ? 1 : 0,
                              LayoutName(f.layout), w, h, Quantile(gpuNs[k], 0.5), *std::min_element(gpuNs[k].begin(), gpuNs[k].end()),
                              Quantile(gpuNs[k], 0.95), Quantile(gpuNs[k], 0.99), Quantile(sub, 0.5), Quantile(sub, 0.95), Quantile(sub, 0.99),
                              Quantile(fin, 0.5), Quantile(fin, 0.95), Quantile(fin, 0.99), streamNs, barrierNs, readbackNs);
                rows << buf;
                for (std::uint32_t r = 0; r < args.repeats; ++r) {
                    std::snprintf(buf, sizeof(buf), "%u,%s,%s,%d,%d,%u,%.0f,%.0f,%.0f\n", group.view, arm.name.c_str(), LayoutName(f.layout), w, h, r,
                                  gpuNs[k][r], submitNs[k * args.repeats + r], finishNs[k * args.repeats + r]);
                    samples << buf;
                }
            }
            if ((g + 1) % 10 == 0 || g + 1 == s.groups.size()) std::fprintf(stderr, "%s time: views done %zu / %zu\n", kTag, g + 1, s.groups.size());
        }
        first = last;
    }
    const double seconds = std::chrono::duration<double>(Clock::now() - t0).count();
    const int powerEnd = nosp::tools::AcLineStatus();
    if (powerEnd != 1 && !args.allowBattery) {
        std::fprintf(stderr, "%s power: %s at the end of the run -- the timings are void; not written\n", kTag, powerEnd == 0 ? "on battery" : "unknown");
        return 3;
    }
    std::ostringstream os;
    os << "# tool=nosp_x182_gpu_trace mode=time\n# renderer=" << win.renderer << "\n# gl_version=" << win.version << "\n"
       << "# timer=GL_TIME_ELAPSED around one glDispatchCompute; glFinish before each query; results read after the view's last round\n"
       << "# order=" << kOrderRule << "\n"
       << "# warmup=" << args.warmup << " repeats=" << args.repeats << " order_seed=" << args.orderSeed << " stream=" << args.stream
       << " stack=" << tr.StackEntries() << " pool_mb=" << args.poolMb << "\n"
       << "# power_start=" << powerStart << " power_end=" << powerEnd << " allow_battery=" << (args.allowBattery ? 1 : 0) << "\n"
       << "# adjacent_same_tree=" << adjacentSameTree << "\n"
       << "# timed_frames=" << timedFrames << "\n"
       << "# triangle_bytes=" << tr.TriangleBytes() << " triangle_upload_ns=" << static_cast<std::uint64_t>(tr.TriangleUploadNs()) << "\n";
    char buf[64];
    std::snprintf(buf, sizeof(buf), "# seconds=%.3f\n", seconds);
    os << buf
       << "view,arm,tree,traced,rejected,layout,width,height,median_ns,min_ns,p95_ns,p99_ns,submit_p50_ns,submit_p95_ns,submit_p99_ns,"
          "finish_p50_ns,finish_p95_ns,finish_p99_ns,stream_ns,barrier_ns,readback_ns\n"
       << rows.str();
    if (!WriteAll(args.outPrefix + "_time.csv", os.str()) || !WriteAll(args.outPrefix + "_samples.csv", samples.str()) ||
        !WriteAll(args.outPrefix + "_trees.csv", TreesCsv(s, args.layouts))) {
        return 1;
    }
    std::printf("nosp_x182_gpu_trace time: %zu timed frames over %zu views, %.1f s, power %d -> %d -> %s_time.csv\n", timedFrames, s.groups.size(),
                seconds, powerStart, powerEnd, args.outPrefix.c_str());
    return 0;
}

// ---- self-check (CPU only) and gl-check (a few seconds on the GPU) ---------------------------------------------------

struct CheckLog {
    int failures = 0;
    void Expect(bool ok, const std::string& what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s check FAILED: %s\n", kTag, what.c_str());
    }
};

/// The built-in scene: the bumpy sphere, three views, one tree of every kind.
void BuiltinScene(Scene& s, const Args& args, std::span<const Layout> layouts, const std::string& treeFile) {
    static std::vector<Triangle> mesh = BuiltinMesh();
    s.tris = mesh;
    ComputeTriangleBounds(s.tris, s.boxes);
    s.sceneBounds = OptimalSliceEvaluator::ComputeSceneBounds(s.tris);
    s.axisCandidates = AxisCandidates(s.tris);
    s.poses = BuiltinPoses(s.tris);
    std::vector<std::pair<std::string, std::string>> recipes{
        { "sah", "sah,4,48,16" }, { "sah_b", "copy,sah" }, { "plain", "plain,4,48,16" }, { "sah8", "sah,8,12,16" },
        { "j40", "joined,40,4,16" }, { "j90", "joined,90,4,16" }, { "j0", "joined,0,4,16" }, { "tiny", "tiny" },
        { "root", "rootsplit,1,0.44" }, { "h1", "planes,0,0:1:0.44;1:0:0.5;2:2:0.5" }, { "leaf", "brute" },
    };
    if (!treeFile.empty()) recipes.emplace_back("filed", "file," + treeFile);
    for (const auto& [id, text] : recipes) {
        TreeEntry e;
        const std::vector<std::string> f = SplitOn(text, ',');
        e.spec.id = id;
        e.spec.kind = f[0];
        e.spec.args.assign(f.begin() + 1, f.end());
        s.treeIndex.emplace(id, static_cast<int>(s.trees.size()));
        s.trees.push_back(std::move(e));
    }
    for (std::uint32_t v = 0; v < 3; ++v) {
        ViewGroup g{ v, {} };
        for (const auto& [id, text] : recipes) {
            Arm arm;
            arm.name = id;
            arm.tree = s.treeIndex[id];
            arm.fallback = s.treeIndex["plain"];
            g.arms.push_back(arm);
        }
        s.groups.push_back(std::move(g));
    }
    BuildTrees(s, args, layouts);
}

int RunSelfCheck(const Args& args) {
    CheckLog log;
    // The order rule: every round times every frame once and never the same key twice in a row.
    std::mt19937 rng(20261125u);
    for (const std::vector<int>& keys : { std::vector<int>{ 0, 0, 1, 2 }, std::vector<int>{ 0, 0, 1, 1 }, std::vector<int>{ 0, 1, 2, 3, 0, 1, 2, 3 } }) {
        int previous = kNoKey;
        for (int r = 0; r < 5000; ++r) {
            const std::vector<std::size_t> order = DrawOrder(rng, keys, previous);
            log.Expect(std::set<std::size_t>(order.begin(), order.end()).size() == keys.size(), "a round does not time every frame once");
            for (const std::size_t k : order) {
                log.Expect(keys[k] != previous, "two frames of one tree were timed back to back");
                previous = keys[k];
            }
        }
    }
    const std::vector<Layout> all{ Layout::N32, Layout::N64, Layout::Wide4 };
    // The tree file round trip, then a scene that also loads it.
    const std::string treeFile = (std::filesystem::temp_directory_path() / "x182_self_check_tree.bin").string();
    {
        Scene pre;
        BuiltinScene(pre, args, all, "");
        log.Expect(WriteTreeFile(treeFile, pre.trees[static_cast<std::size_t>(pre.treeIndex["j40"])].tree), "the tree file could not be written");
    }
    Scene s;
    BuiltinScene(s, args, all, treeFile);
    std::remove(treeFile.c_str());
    log.Expect(s.trees[static_cast<std::size_t>(s.treeIndex["j0"])].status == BuildStatus::Rejected, "plane 0 (an empty side) was not rejected");
    log.Expect(s.trees[static_cast<std::size_t>(s.treeIndex["leaf"])].tree.nodes.size() == 1, "the single-leaf tree is not one node");
    const TreeEntry& a = s.trees[static_cast<std::size_t>(s.treeIndex["sah"])];
    const TreeEntry& b = s.trees[static_cast<std::size_t>(s.treeIndex["sah_b"])];
    log.Expect(a.tree.nodes.data() != b.tree.nodes.data() && a.tree.nodes.size() == b.tree.nodes.size(), "the A/A copy is not a separate equal tree");
    const TreeEntry& filed = s.trees[static_cast<std::size_t>(s.treeIndex["filed"])];
    const TreeEntry& j40 = s.trees[static_cast<std::size_t>(s.treeIndex["j40"])];
    log.Expect(filed.tree.nodes.size() == j40.tree.nodes.size() && filed.tree.primIndices == j40.tree.primIndices &&
                   std::memcmp(filed.tree.nodes.data(), j40.tree.nodes.data(), j40.tree.nodes.size() * sizeof(CountedNode)) == 0,
               "a tree read from a file differs from the tree written");

    std::vector<Ray> rays;
    for (const auto& pose : s.poses) {
        std::vector<Ray> grid;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, 32, 1.0f, grid, 0);
        rays.insert(rays.end(), grid.begin(), grid.end());
    }
    std::size_t hits = 0, checked = 0;
    for (const TreeEntry& e : s.trees) {
        if (e.status != BuildStatus::Ok) continue;
        CountedScratch scratch;
        scratch.Reserve(e.tree);
        std::vector<RayHit> ref(rays.size());
        for (std::size_t i = 0; i < rays.size(); ++i) ref[i] = TraverseCountedTree<true>(e.tree, s.tris, rays[i], scratch);
        for (const Layout l : all) {
            PackedTree p;
            std::string why;
            if (!Pack(e.tree, l, p, why)) { log.Expect(false, e.spec.id + ": " + why); continue; }
            log.Expect(p.stackNeed == e.lay[static_cast<int>(l)].stackNeed && p.stackNeed >= 2, e.spec.id + ": stack need not stable");
            MirrorScratch ms;
            ms.Reserve(p);
            bool sameT = true, samePrim = true, sameCounts = true;
            std::uint64_t box = 0, refBox = 0;
            for (std::size_t i = 0; i < rays.size(); ++i) {
                const MirrorHit m = TraceMirror(p, s.tris, rays[i], ms);
                const bool hitRef = ref[i].t >= 0.0f, hitM = m.t >= 0.0f;
                if (hitRef != hitM || (hitRef && FloatBits(ref[i].t) != FloatBits(m.t))) sameT = false;
                if (hitRef && hitM && FloatBits(ref[i].t) != FloatBits(m.t) && ref[i].prim != m.prim) samePrim = false;
                if (m.boxTests != ref[i].boxTests || m.triTests != ref[i].triTests) sameCounts = false;
                box += m.boxTests;
                refBox += ref[i].boxTests;
                if (hitRef) ++hits;
            }
            ++checked;
            log.Expect(sameT, e.spec.id + " as " + LayoutName(l) + ": the mirror's distances differ from the CPU kernel's");
            log.Expect(samePrim, e.spec.id + " as " + LayoutName(l) + ": the mirror hits another triangle at another distance");
            if (l == Layout::N32) log.Expect(sameCounts, e.spec.id + " as n32: the mirror's test counts differ from the CPU kernel's");
            log.Expect(box > 0 && refBox > 0, e.spec.id + ": no box test counted");
        }
    }
    log.Expect(hits > 0, "no ray hit the mesh");
    std::fprintf(stderr, "%s self-check: %zu tree layouts checked on %zu rays, %d failure(s)\n", kTag, checked, rays.size(), log.failures);
    if (log.failures != 0) return 4;
    std::fprintf(stderr, "%s self-check OK\n", kTag);
    return 0;
}

int RunGlCheck(const Args& args) {
    CheckLog log;
    const std::vector<Layout> all{ Layout::N32, Layout::N64, Layout::Wide4 };
    Scene s;
    BuiltinScene(s, args, all, "");
    Window win("nosp_x182_gpu_trace");
    std::fprintf(stderr, "%s renderer: %s (GL %s)\n", kTag, win.renderer.c_str(), win.version.c_str());
    Tracer tr;
    std::string err;
    if (!tr.Init(s.tris, StackFor(s, args, all), err)) Fail(err, 5);
    const std::size_t last = UploadBatch(s, tr, all, 0, std::uint64_t{ 256 } << 20);
    log.Expect(last == s.groups.size(), "the built-in trees do not fit one batch");
    std::ostringstream os;
    os << "what,view,tree,layout,width,height,hit_px,id_diff_px,tie_px,t_diff_px,count_diff_px,file\n";
    std::vector<Ray> rays;
    for (const ViewGroup& group : s.groups) {
        // The winners' ray grid, uploaded: picture and counts.
        rays.clear();
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(s.poses[group.view].camera, 64, 1.0f, rays, group.view);  // jitter 0, 1, 2
        if (!tr.SetTarget(64, 64, err) || !tr.SetRays(rays, err)) Fail(err, 5);
        for (const Arm& arm : group.arms) {
            const TreeEntry& e = s.trees[static_cast<std::size_t>(arm.traced)];
            for (const Layout l : all) {
                const CountRow r = CountOne(e, l, s.tris, rays, tr);
                const std::string name = arm.name + " as " + LayoutName(l) + ", view " + std::to_string(group.view);
                log.Expect(r.diff.Same(), name + ": the GPU picture differs from the CPU kernel's on the uploaded grid");
                log.Expect(r.mirrorPixelDiff == 0, name + ": the GPU test counts differ from the mirror's");
                if (l == Layout::N32) log.Expect(r.gpuBox == r.cpuBox && r.gpuTri == r.cpuTri, name + ": the GPU test counts differ from the CPU kernel's");
                log.Expect(r.diff.hitPx > 0, name + ": nothing was hit");
                os << "grid," << group.view << "," << arm.name << "," << LayoutName(l) << ",64,64," << r.diff.hitPx << "," << r.diff.idDiff << ","
                   << r.diff.ties << "," << r.diff.tDiff << "," << r.mirrorPixelDiff << ",\n";
            }
        }
        // Camera rays at a small 16:9 size: the kernel traces the shader's own rays.
        const int w = 320, h = 180;
        const View view = MakeView(s.poses[group.view].camera, static_cast<float>(w) / static_cast<float>(h));
        if (!tr.SetTarget(w, h, err)) Fail(err, 5);
        tr.SetView(view);
        for (const Arm& arm : group.arms) {
            const TreeEntry& e = s.trees[static_cast<std::size_t>(arm.traced)];
            std::vector<Hit> cpu;
            for (const Layout l : all) {
                const TreeHandle& handle = e.lay[static_cast<int>(l)].handle;
                std::vector<Hit> check, timed;
                std::vector<Vector3> dirs;
                if (!tr.TraceWithRays(handle, check, dirs, err)) Fail(err, 5);
                if (!tr.Prepare(l, RaySource::Camera, err)) Fail(err, 5);
                tr.Dispatch(handle);
                if (!tr.ReadHits(timed, err)) Fail(err, 5);
                if (cpu.empty()) KernelHits(e.tree, s.tris, RaysFrom(view, dirs), cpu);
                const PictureDiff d = ComparePictures(check, cpu);
                const PictureDiff td = ComparePictures(timed, check);
                const std::string name = arm.name + " as " + LayoutName(l) + ", view " + std::to_string(group.view);
                log.Expect(d.Same(), name + ": the GPU picture differs from the CPU kernel's on camera rays");
                log.Expect(td.tDiff == 0 && td.idDiff == 0, name + ": the timed build's picture differs from the checking build's");
                std::string file;
                if (arm.name == "sah" || arm.name == "j40") {
                    file = args.outPrefix + "_v" + std::to_string(group.view) + "_" + arm.name + "_" + LayoutName(l) + ".png";
                    std::uint64_t covered = 0;
                    log.Expect(SaveShaded(file, timed, s.tris, view, w, h, covered) && covered > 0, name + ": the screenshot is empty or was not written");
                    if (l == Layout::N32) log.Expect(SaveDiff(args.outPrefix + "_v" + std::to_string(group.view) + "_" + arm.name + "_diff.png", timed, cpu, w, h), "diff image not written");
                }
                os << "camera," << group.view << "," << arm.name << "," << LayoutName(l) << "," << w << "," << h << "," << d.hitPx << "," << d.idDiff << ","
                   << d.ties << "," << d.tDiff << ",," << file << "\n";
            }
        }
    }
    // The helper idea 181 calls: a few single dispatches with their GPU time (not a measurement here).
    std::vector<std::uint64_t> ns;
    const TreeEntry& sah = s.trees[static_cast<std::size_t>(s.treeIndex["sah"])];
    log.Expect(tr.TimeDispatches(sah.lay[0].handle, RaySource::Camera, 3, ns, err) && ns.size() == 3 && ns[0] > 0, "TimeDispatches returned no time");
    if (!WriteAll(args.outPrefix + "_glcheck.csv", os.str())) return 1;
    tr.Shutdown();
    std::fprintf(stderr, "%s gl-check: %d failure(s) (%s, GL %s)\n", kTag, log.failures, win.renderer.c_str(), win.version.c_str());
    if (log.failures != 0) return 4;
    std::fprintf(stderr, "%s gl-check OK\n", kTag);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    Args args;
    if (!ParseArgs(argc, argv, args)) {
        Usage();
        return 2;
    }
    try {
        if (args.selfCheck) return RunSelfCheck(args);
        if (args.glCheck) return RunGlCheck(args);

        Scene s;
        std::string meshPath = args.meshPath;
        std::string err;
        if (meshPath.empty()) {
            meshPath = nosp::render::ResolveBunnyAssetPath();
            std::string sha, shaErr;
            if (meshPath.empty() || !ComputeFileSha256Hex(meshPath, sha, &shaErr) || sha != nosp::render::kBunnyAssetSha256) {
                Fail("the canonical bunny is missing or does not match its SHA-256");
            }
        }
        s.mesh = nosp::render::LoadObjMesh(meshPath);
        if (!s.mesh.ok || s.mesh.mesh.Empty()) Fail("mesh has no usable triangles: " + meshPath);
        s.tris = std::span<const Triangle>{ s.mesh.mesh.triangles };
        ComputeTriangleBounds(s.tris, s.boxes);
        s.sceneBounds = OptimalSliceEvaluator::ComputeSceneBounds(s.tris);
        if (!args.provenancePath.empty()) {
            DatasetProvenance prov;
            if (!ReadProvenance(args.provenancePath, prov, &err)) Fail("cannot read " + args.provenancePath + ": " + err);
            if (prov.triangleCount != s.tris.size()) Fail("the provenance names " + std::to_string(prov.triangleCount) + " triangles, the mesh has " + std::to_string(s.tris.size()));
            if (!RegenerateCollectorPoses(prov, s.poses, err)) Fail("cannot regenerate the poses: " + err);
            s.sceneBounds = prov.sceneBounds;
            s.minTriangleRatio = prov.minTriangleRatio;
        } else if (!ReadPosesCsv(args.posesPath, s.poses, err) || s.poses.empty()) {
            Fail("cannot read poses " + args.posesPath + ": " + err);
        }
        s.axisCandidates = AxisCandidates(s.tris);
        if (s.axisCandidates.size() != kPlaneCount) Fail("the axis family did not give 153 planes");
        ReadTrees(args.treesPath, s);
        ReadArms(args.armsPath, s, args.maxViews);
        BuildTrees(s, args, args.layouts);

        Window win("nosp_x182_gpu_trace");
        std::fprintf(stderr, "%s renderer: %s (GL %s); %zu triangles, %zu views, mode %s\n", kTag, win.renderer.c_str(), win.version.c_str(),
                     s.tris.size(), s.groups.size(), args.mode.c_str());
        Tracer tr;
        if (!tr.Init(s.tris, StackFor(s, args, args.layouts), err)) Fail(err, 5);
        int code = 0;
        if (args.mode == "count") code = RunCount(s, args, tr, win);
        else if (args.mode == "time") code = RunTime(s, args, tr, win);
        else code = RunVerifyOrShot(s, args, tr, win, args.mode == "shot");
        tr.Shutdown();
        if (code == 1) std::fprintf(stderr, "%s cannot write the outputs under %s\n", kTag, args.outPrefix.c_str());
        return code;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "%s FAILED: %s\n", kTag, e.what());
        return 2;
    }
}
