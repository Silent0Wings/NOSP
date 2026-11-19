// Idea 117 (a learned search radius per cell for nearby-object queries): the label and timing tool.
// Plan: .ignore/implementation/plan_proximity_query_radius.md, sections 3 and 4.
//
// Standalone: no engine library is linked (the work is CPU only), so the build needs no build/nosp_core.lib. It is
// configured and built by cpp/build_tool.bat into build-variants/x117. The objects are the vertices of an OBJ mesh; the
// grid is a uniform grid built once; a query is a radius query on that grid.
//
// Modes
//   --self-check                      brute-force parity on a small lattice; exit 0 when it holds
//   --mode labels --mesh OBJ --queries CSV --radius-frac F --cell-frac C --out PREFIX
//                                     per query: its path, step, grid cell and the farthest object within the radius as a
//                                     fraction of the radius (0 when there is none) -> PREFIX_labels.csv
//   --mode timing --mesh OBJ --queries CSV --radius-frac F --cell-frac C --arm NAME=baseline|NAME=learned:TABLE ...
//                 --warmup W --repeats R --order-seed S --out PREFIX
//                                     per path and arm: the counts, the median and minimum CPU time over the repeats, the
//                                     learned reach per view (mean, smallest, largest, as a fraction of the radius), and
//                                     per path the oracle's queries that find nothing -> PREFIX_timing.csv
// Exit codes: 0 ok, 1 error, 2 usage.

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace nosp::x117 {

struct Vec3 {
    double c[3] = {0.0, 0.0, 0.0};
};

// A uniform grid over the objects: cell size cell, n[a] cells per axis, objects grouped by cell (CSR: start, items).
struct Grid {
    Vec3 lo;
    Vec3 hi;
    double cell = 1.0;
    int n[3] = {1, 1, 1};
    std::vector<Vec3> objects;
    std::vector<int> start;
    std::vector<int> items;

    int cells() const { return n[0] * n[1] * n[2]; }
};

struct ScanStats {
    long long cells = 0;
    long long objects = 0;
    long long found = 0;
};

// One timed arm: the exact radius query (learned == false) or the learned one, whose per-cell radius table is read from a
// float32 file with one value per cell in the grid's flat order.
struct Arm {
    std::string name;
    bool learned = false;
    std::string table;
    std::vector<float> radius;
};

// Query positions in path order; pathBegin holds paths + 1 offsets into pos.
struct Queries {
    std::vector<Vec3> pos;
    std::vector<int> pathBegin;
};

struct Options {
    bool selfCheck = false;
    std::string mode;
    std::string mesh;
    std::string queries;
    std::string out;
    double radiusFrac = 0.03;
    double cellFrac = 0.5;
    int warmup = 5;
    int repeats = 20;
    unsigned orderSeed = 0;
    std::vector<std::string> armSpecs;
};

inline int axisIndex(double v, double lo, double cell, int n) {
    const double f = std::floor((v - lo) / cell);
    if (f < 0.0) {
        return 0;
    }
    if (f >= static_cast<double>(n - 1)) {
        return n - 1;
    }
    return static_cast<int>(f);
}

inline int cellOf(const Grid& g, const Vec3& p) {
    const int ix = axisIndex(p.c[0], g.lo.c[0], g.cell, g.n[0]);
    const int iy = axisIndex(p.c[1], g.lo.c[1], g.cell, g.n[1]);
    const int iz = axisIndex(p.c[2], g.lo.c[2], g.cell, g.n[2]);
    return (ix * g.n[1] + iy) * g.n[2] + iz;
}

double bboxDiagonal(const std::vector<Vec3>& objects, Vec3& lo, Vec3& hi) {
    lo = objects.front();
    hi = objects.front();
    for (const Vec3& o : objects) {
        for (int a = 0; a < 3; ++a) {
            lo.c[a] = std::min(lo.c[a], o.c[a]);
            hi.c[a] = std::max(hi.c[a], o.c[a]);
        }
    }
    double s = 0.0;
    for (int a = 0; a < 3; ++a) {
        s += (hi.c[a] - lo.c[a]) * (hi.c[a] - lo.c[a]);
    }
    return std::sqrt(s);
}

// The grid of the objects at cell size radius * cellFrac. Built once per mesh, before any timing.
Grid buildGrid(std::vector<Vec3> objects, double radius, double cellFrac) {
    if (objects.empty()) {
        throw std::runtime_error("the mesh has no vertices");
    }
    Grid g;
    bboxDiagonal(objects, g.lo, g.hi);
    g.cell = radius * cellFrac;
    long long total = 1;
    for (int a = 0; a < 3; ++a) {
        const double span = (g.hi.c[a] - g.lo.c[a]) / g.cell;
        g.n[a] = std::max(1, static_cast<int>(std::floor(span)) + 1);
        total *= g.n[a];
    }
    if (total > 50000000LL) {
        throw std::runtime_error("the grid has too many cells; raise --cell-frac");
    }
    g.objects = std::move(objects);
    const int cells = static_cast<int>(total);
    g.start.assign(static_cast<size_t>(cells) + 1, 0);
    std::vector<int> cellOfObject(g.objects.size());
    for (size_t i = 0; i < g.objects.size(); ++i) {
        const int c = cellOf(g, g.objects[i]);
        cellOfObject[i] = c;
        ++g.start[static_cast<size_t>(c) + 1];
    }
    for (int c = 0; c < cells; ++c) {
        g.start[static_cast<size_t>(c) + 1] += g.start[static_cast<size_t>(c)];
    }
    g.items.assign(g.objects.size(), 0);
    std::vector<int> cursor(g.start.begin(), g.start.end() - 1);
    for (size_t i = 0; i < g.objects.size(); ++i) {
        g.items[static_cast<size_t>(cursor[static_cast<size_t>(cellOfObject[i])]++)] = static_cast<int>(i);
    }
    return g;
}

// The radius query. The cells whose box lies within `reach` of p are scanned and their objects tested against `radius`.
// With reach == radius this is the usual engine query; with a learned reach it is the learned query. `farthest2`, when
// not null, takes the largest squared distance of a found object.
void scan(const Grid& g, const Vec3& p, double radius, double reach, ScanStats& st, double* farthest2) {
    const double reach2 = reach * reach;
    const double radius2 = radius * radius;
    int lo[3];
    int hi[3];
    for (int a = 0; a < 3; ++a) {
        lo[a] = axisIndex(p.c[a] - reach, g.lo.c[a], g.cell, g.n[a]);
        hi[a] = axisIndex(p.c[a] + reach, g.lo.c[a], g.cell, g.n[a]);
    }
    for (int ix = lo[0]; ix <= hi[0]; ++ix) {
        const double x0 = g.lo.c[0] + ix * g.cell;
        const double dx = std::max(0.0, std::max(x0 - p.c[0], p.c[0] - (x0 + g.cell)));
        for (int iy = lo[1]; iy <= hi[1]; ++iy) {
            const double y0 = g.lo.c[1] + iy * g.cell;
            const double dy = std::max(0.0, std::max(y0 - p.c[1], p.c[1] - (y0 + g.cell)));
            for (int iz = lo[2]; iz <= hi[2]; ++iz) {
                const double z0 = g.lo.c[2] + iz * g.cell;
                const double dz = std::max(0.0, std::max(z0 - p.c[2], p.c[2] - (z0 + g.cell)));
                if (dx * dx + dy * dy + dz * dz > reach2) {
                    continue;
                }
                const int c = (ix * g.n[1] + iy) * g.n[2] + iz;
                ++st.cells;
                for (int k = g.start[static_cast<size_t>(c)]; k < g.start[static_cast<size_t>(c) + 1]; ++k) {
                    ++st.objects;
                    const Vec3& o = g.objects[static_cast<size_t>(g.items[static_cast<size_t>(k)])];
                    const double ox = o.c[0] - p.c[0];
                    const double oy = o.c[1] - p.c[1];
                    const double oz = o.c[2] - p.c[2];
                    const double d2 = ox * ox + oy * oy + oz * oz;
                    if (d2 <= radius2) {
                        ++st.found;
                        if (farthest2 && d2 > *farthest2) {
                            *farthest2 = d2;
                        }
                    }
                }
            }
        }
    }
}

inline double reachFor(const Grid& g, const Arm& arm, const Vec3& p, double radius) {
    if (!arm.learned) {
        return radius;
    }
    return std::min(static_cast<double>(arm.radius[static_cast<size_t>(cellOf(g, p))]), radius);
}

void runPath(const Grid& g, const Queries& q, int path, const Arm& arm, double radius, ScanStats& st) {
    for (int i = q.pathBegin[static_cast<size_t>(path)]; i < q.pathBegin[static_cast<size_t>(path) + 1]; ++i) {
        const Vec3& p = q.pos[static_cast<size_t>(i)];
        scan(g, p, radius, reachFor(g, arm, p, radius), st, nullptr);
    }
}

// The learned reach of one path as a fraction of the radius, over its queries (per view: mean, smallest, largest). The
// exact arm's reach is 1 everywhere. Untimed; the flow's network guard reads it.
struct ReachStats {
    double mean = 1.0;
    double lo = 1.0;
    double hi = 1.0;
};

ReachStats reachStats(const Grid& g, const Queries& q, int path, const Arm& arm, double radius) {
    ReachStats s;
    const int b = q.pathBegin[static_cast<size_t>(path)];
    const int e = q.pathBegin[static_cast<size_t>(path) + 1];
    double sum = 0.0;
    s.lo = 1e300;
    s.hi = -1e300;
    for (int i = b; i < e; ++i) {
        const double f = reachFor(g, arm, q.pos[static_cast<size_t>(i)], radius) / radius;
        sum += f;
        s.lo = std::min(s.lo, f);
        s.hi = std::max(s.hi, f);
    }
    s.mean = sum / static_cast<double>(e - b);
    return s;
}

std::vector<Vec3> readObjVertices(const std::string& path) {
    std::ifstream in(path);
    if (!in) {
        throw std::runtime_error("cannot open " + path);
    }
    std::vector<Vec3> out;
    std::string line;
    while (std::getline(in, line)) {
        if (line.size() < 2 || line[0] != 'v' || line[1] != ' ') {
            continue;
        }
        Vec3 v;
        if (std::sscanf(line.c_str() + 2, "%lf %lf %lf", &v.c[0], &v.c[1], &v.c[2]) == 3) {
            out.push_back(v);
        }
    }
    if (out.empty()) {
        throw std::runtime_error("no vertices in " + path);
    }
    return out;
}

Queries readQueries(const std::string& path) {
    std::ifstream in(path);
    if (!in) {
        throw std::runtime_error("cannot open " + path);
    }
    Queries q;
    std::string line;
    int lastPath = -1;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == 'p' || line[0] == '#') {
            continue;  // the header "path,step,x,y,z"
        }
        int pathId = 0;
        int step = 0;
        Vec3 p;
        if (std::sscanf(line.c_str(), "%d,%d,%lf,%lf,%lf", &pathId, &step, &p.c[0], &p.c[1], &p.c[2]) != 5) {
            throw std::runtime_error("bad query line: " + line);
        }
        if (pathId != lastPath) {
            if (pathId != static_cast<int>(q.pathBegin.size())) {
                throw std::runtime_error("query paths must be numbered 0, 1, ... in order");
            }
            q.pathBegin.push_back(static_cast<int>(q.pos.size()));
            lastPath = pathId;
        }
        q.pos.push_back(p);
    }
    if (q.pos.empty()) {
        throw std::runtime_error("no queries in " + path);
    }
    q.pathBegin.push_back(static_cast<int>(q.pos.size()));
    return q;
}

Arm parseArm(const std::string& spec) {
    const size_t eq = spec.find('=');
    if (eq == std::string::npos) {
        throw std::runtime_error("arm must be NAME=baseline or NAME=learned:TABLE: " + spec);
    }
    Arm a;
    a.name = spec.substr(0, eq);
    const std::string kind = spec.substr(eq + 1);
    if (kind == "baseline") {
        return a;
    }
    if (kind.rfind("learned:", 0) == 0) {
        a.learned = true;
        a.table = kind.substr(8);
        return a;
    }
    throw std::runtime_error("unknown arm kind: " + kind);
}

void loadTable(Arm& a, int cells) {
    std::ifstream in(a.table, std::ios::binary);
    if (!in) {
        throw std::runtime_error("cannot open table " + a.table);
    }
    in.seekg(0, std::ios::end);
    const std::streamoff bytes = in.tellg();
    in.seekg(0, std::ios::beg);
    if (bytes != static_cast<std::streamoff>(cells) * 4) {
        throw std::runtime_error("table " + a.table + " has " + std::to_string(bytes) + " bytes, expected " +
                                 std::to_string(static_cast<long long>(cells) * 4));
    }
    a.radius.resize(static_cast<size_t>(cells));
    in.read(reinterpret_cast<char*>(a.radius.data()), bytes);
    if (!in) {
        throw std::runtime_error("cannot read table " + a.table);
    }
}

const char* processorName() {
    const char* name = std::getenv("PROCESSOR_IDENTIFIER");
    return name ? name : "unknown";
}

void writeHeader(std::ofstream& out, const Grid& g, double radius, const Queries& q, const std::string& mesh) {
    out << std::setprecision(17);
    out << "# tool,nosp_x117_proximity_query_radius\n";
    out << "# mesh," << mesh << "\n";
    out << "# processor," << processorName() << "\n";
    out << "# objects," << g.objects.size() << "\n";
    out << "# dims," << g.n[0] << "," << g.n[1] << "," << g.n[2] << "\n";
    out << "# lo," << g.lo.c[0] << "," << g.lo.c[1] << "," << g.lo.c[2] << "\n";
    out << "# cell_size," << g.cell << "\n";
    out << "# radius," << radius << "\n";
    out << "# paths," << q.pathBegin.size() - 1 << "\n";
    out << "# queries," << q.pos.size() << "\n";
}

// Per path: the cell, the farthest object within the radius (labels) for the training paths.
int runLabels(const Options& o, const Grid& g, double radius, const Queries& q) {
    std::ofstream out(o.out + "_labels.csv");
    if (!out) {
        throw std::runtime_error("cannot write " + o.out + "_labels.csv");
    }
    writeHeader(out, g, radius, q, o.mesh);
    out << "path,step,cell,need_frac\n";
    out << std::setprecision(9);
    const int paths = static_cast<int>(q.pathBegin.size()) - 1;
    for (int path = 0; path < paths; ++path) {
        for (int i = q.pathBegin[static_cast<size_t>(path)]; i < q.pathBegin[static_cast<size_t>(path) + 1]; ++i) {
            const Vec3& p = q.pos[static_cast<size_t>(i)];
            ScanStats st;
            double far2 = 0.0;
            scan(g, p, radius, radius, st, &far2);
            const double need = std::sqrt(far2) / radius;
            out << path << "," << (i - q.pathBegin[static_cast<size_t>(path)]) << "," << cellOf(g, p) << "," << need << "\n";
        }
    }
    std::printf("labels: %zu queries -> %s_labels.csv\n", q.pos.size(), o.out.c_str());
    return 0;
}

// Timing. One round runs every arm on every path, the arms in an order drawn from mt19937(order seed + round index).
// The order rule (idea 80): no arm starts a round right after it ended the previous one, warm-up rounds included; the
// order is redrawn until it holds. Every sample buffer is sized before the first round; a round allocates nothing.
void timeArms(const Grid& g, const Queries& q, const std::vector<Arm>& arms, double radius, int warmup, int repeats,
              unsigned orderSeed, std::vector<double>& medians, std::vector<double>& minima, long long& sink) {
    const int paths = static_cast<int>(q.pathBegin.size()) - 1;
    const size_t A = arms.size();
    const size_t P = static_cast<size_t>(paths);
    std::vector<double> samples(static_cast<size_t>(repeats) * A * P, 0.0);
    std::vector<int> order(A);
    ScanStats acc;
    int prevLast = -1;
    auto runRound = [&](unsigned index, int rep, bool record) {
        std::iota(order.begin(), order.end(), 0);
        std::mt19937 rng(orderSeed + index);
        do {
            std::shuffle(order.begin(), order.end(), rng);
        } while (A > 1 && order[0] == prevLast);
        prevLast = order[A - 1];
        for (int a : order) {
            for (int p = 0; p < paths; ++p) {
                const auto t0 = std::chrono::steady_clock::now();
                runPath(g, q, p, arms[static_cast<size_t>(a)], radius, acc);
                const auto t1 = std::chrono::steady_clock::now();
                if (record) {
                    samples[(static_cast<size_t>(rep) * A + static_cast<size_t>(a)) * P + static_cast<size_t>(p)] =
                        std::chrono::duration<double, std::nano>(t1 - t0).count();
                }
            }
        }
    };
    for (int w = 0; w < warmup; ++w) {
        runRound(static_cast<unsigned>(w), w, false);
    }
    for (int r = 0; r < repeats; ++r) {
        runRound(static_cast<unsigned>(warmup + r), r, true);
    }
    sink = acc.found;  // read after the timing, so the scans cannot be dropped as dead code
    medians.assign(A * P, 0.0);
    minima.assign(A * P, 0.0);
    std::vector<double> tmp(static_cast<size_t>(repeats));
    for (size_t a = 0; a < A; ++a) {
        for (size_t p = 0; p < P; ++p) {
            for (size_t r = 0; r < static_cast<size_t>(repeats); ++r) {
                tmp[r] = samples[(r * A + a) * P + p];
            }
            std::sort(tmp.begin(), tmp.end());
            const size_t n = tmp.size();
            medians[a * P + p] = (n % 2 == 1) ? tmp[n / 2] : 0.5 * (tmp[n / 2 - 1] + tmp[n / 2]);
            minima[a * P + p] = tmp[0];
        }
    }
}

int runTiming(const Options& o, const Grid& g, double radius, const Queries& q) {
    std::vector<Arm> arms;
    for (const std::string& spec : o.armSpecs) {
        arms.push_back(parseArm(spec));
        if (arms.back().learned) {
            loadTable(arms.back(), g.cells());
        }
    }
    if (arms.empty()) {
        throw std::runtime_error("no --arm given");
    }
    const int paths = static_cast<int>(q.pathBegin.size()) - 1;
    const size_t A = arms.size();
    const size_t P = static_cast<size_t>(paths);

    // The counts are exact and deterministic: one untimed pass per arm (with the learned reach per view), and the exact
    // oracle (reach = radius) per path, with the number of its queries that find nothing.
    std::vector<ScanStats> counts(A * P);
    std::vector<ReachStats> reach(A * P);
    std::vector<long long> oracle(P, 0);
    std::vector<long long> oracleEmpty(P, 0);
    for (size_t a = 0; a < A; ++a) {
        for (int p = 0; p < paths; ++p) {
            runPath(g, q, p, arms[a], radius, counts[a * P + static_cast<size_t>(p)]);
            reach[a * P + static_cast<size_t>(p)] = reachStats(g, q, p, arms[a], radius);
        }
    }
    for (int p = 0; p < paths; ++p) {
        for (int i = q.pathBegin[static_cast<size_t>(p)]; i < q.pathBegin[static_cast<size_t>(p) + 1]; ++i) {
            ScanStats one;
            scan(g, q.pos[static_cast<size_t>(i)], radius, radius, one, nullptr);
            oracle[static_cast<size_t>(p)] += one.found;
            if (one.found == 0) {
                ++oracleEmpty[static_cast<size_t>(p)];
            }
        }
    }

    std::vector<double> medians;
    std::vector<double> minima;
    long long sink = 0;
    timeArms(g, q, arms, radius, o.warmup, o.repeats, o.orderSeed, medians, minima, sink);

    std::ofstream out(o.out + "_timing.csv");
    if (!out) {
        throw std::runtime_error("cannot write " + o.out + "_timing.csv");
    }
    writeHeader(out, g, radius, q, o.mesh);
    out << "# warmup," << o.warmup << "\n";
    out << "# repeats," << o.repeats << "\n";
    out << "# order_seed," << o.orderSeed << "\n";
    out << "# sink," << sink << "\n";
    out << "path,arm,queries,cells_scanned,objects_tested,found,oracle_found,ns_median,ns_min,reach_mean_frac,"
           "reach_min_frac,reach_max_frac,oracle_empty\n";
    out << std::setprecision(9);
    for (int p = 0; p < paths; ++p) {
        const long long n = q.pathBegin[static_cast<size_t>(p) + 1] - q.pathBegin[static_cast<size_t>(p)];
        for (size_t a = 0; a < A; ++a) {
            const size_t k = a * P + static_cast<size_t>(p);
            const ScanStats& st = counts[k];
            const ReachStats& rs = reach[k];
            out << p << "," << arms[a].name << "," << n << "," << st.cells << "," << st.objects << "," << st.found << ","
                << oracle[static_cast<size_t>(p)] << "," << medians[k] << "," << minima[k] << "," << rs.mean << ","
                << rs.lo << "," << rs.hi << "," << oracleEmpty[static_cast<size_t>(p)] << "\n";
        }
    }
    std::printf("timing: %d paths, %zu arms, %d repeats -> %s_timing.csv\n", paths, A, o.repeats, o.out.c_str());
    return 0;
}

// Brute-force parity on a 10 x 10 x 10 lattice: the exact query must find what brute force finds, and a learned table
// that holds the full radius everywhere must give the same counts.
int selfCheck() {
    std::vector<Vec3> objects;
    for (int i = 0; i < 10; ++i) {
        for (int j = 0; j < 10; ++j) {
            for (int k = 0; k < 10; ++k) {
                Vec3 v;
                v.c[0] = 0.1 * i;
                v.c[1] = 0.1 * j;
                v.c[2] = 0.1 * k;
                objects.push_back(v);
            }
        }
    }
    const double radius = 0.25;
    const Grid g = buildGrid(objects, radius, 0.5);
    Arm full;
    full.learned = true;
    full.radius.assign(static_cast<size_t>(g.cells()), static_cast<float>(radius));
    std::mt19937 rng(1);
    std::uniform_real_distribution<double> u(-0.1, 1.1);
    for (int t = 0; t < 200; ++t) {
        Vec3 p;
        for (int a = 0; a < 3; ++a) {
            p.c[a] = u(rng);
        }
        long long brute = 0;
        for (const Vec3& o : g.objects) {
            const double d2 = (o.c[0] - p.c[0]) * (o.c[0] - p.c[0]) + (o.c[1] - p.c[1]) * (o.c[1] - p.c[1]) +
                              (o.c[2] - p.c[2]) * (o.c[2] - p.c[2]);
            if (d2 <= radius * radius) {
                ++brute;
            }
        }
        ScanStats exact;
        scan(g, p, radius, radius, exact, nullptr);
        ScanStats learned;
        scan(g, p, radius, reachFor(g, full, p, radius), learned, nullptr);
        if (exact.found != brute || learned.found != brute || learned.cells != exact.cells) {
            std::fprintf(stderr, "self-check: query %d found %lld / %lld, brute force %lld\n", t, exact.found,
                         learned.found, brute);
            return 1;
        }
    }
    std::printf("self-check ok: 200 queries, exact and full-radius learned query match brute force\n");
    return 0;
}

Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) {
                throw std::invalid_argument("missing value after " + a);
            }
            return argv[++i];
        };
        if (a == "--self-check") {
            o.selfCheck = true;
        } else if (a == "--mode") {
            o.mode = next();
        } else if (a == "--mesh") {
            o.mesh = next();
        } else if (a == "--queries") {
            o.queries = next();
        } else if (a == "--out") {
            o.out = next();
        } else if (a == "--radius-frac") {
            o.radiusFrac = std::atof(next().c_str());
        } else if (a == "--cell-frac") {
            o.cellFrac = std::atof(next().c_str());
        } else if (a == "--warmup") {
            o.warmup = std::atoi(next().c_str());
        } else if (a == "--repeats") {
            o.repeats = std::atoi(next().c_str());
        } else if (a == "--order-seed") {
            o.orderSeed = static_cast<unsigned>(std::strtoul(next().c_str(), nullptr, 10));
        } else if (a == "--arm") {
            o.armSpecs.push_back(next());
        } else {
            throw std::invalid_argument("unknown argument " + a);
        }
    }
    return o;
}

}  // namespace nosp::x117

int main(int argc, char** argv) {
    using namespace nosp::x117;
    try {
        const Options o = parseArgs(argc, argv);
        if (o.selfCheck) {
            return selfCheck();
        }
        if (o.mode.empty() || o.mesh.empty() || o.queries.empty() || o.out.empty()) {
            std::fprintf(stderr, "usage: --self-check | --mode labels|timing --mesh OBJ --queries CSV --out PREFIX "
                                 "[--radius-frac F] [--cell-frac C] [--arm NAME=KIND ...] [--warmup W] [--repeats R] "
                                 "[--order-seed S]\n");
            return 2;
        }
        if (o.radiusFrac <= 0.0 || o.cellFrac <= 0.0 || o.repeats < 1 || o.warmup < 0) {
            std::fprintf(stderr, "nosp_x117: radius fraction and cell fraction must be positive, repeats at least 1\n");
            return 2;
        }
        const std::vector<Vec3> objects = readObjVertices(o.mesh);
        Vec3 lo;
        Vec3 hi;
        const double radius = o.radiusFrac * bboxDiagonal(objects, lo, hi);
        const Grid g = buildGrid(objects, radius, o.cellFrac);
        const Queries q = readQueries(o.queries);
        if (o.mode == "labels") {
            return runLabels(o, g, radius, q);
        }
        if (o.mode == "timing") {
            return runTiming(o, g, radius, q);
        }
        std::fprintf(stderr, "nosp_x117: unknown mode %s\n", o.mode.c_str());
        return 2;
    } catch (const std::invalid_argument& e) {
        std::fprintf(stderr, "nosp_x117: %s\n", e.what());
        return 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "nosp_x117: %s\n", e.what());
        return 1;
    }
}
