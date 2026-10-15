# NOSP Camera Viewpoint Sampling Specification
## Optimal Viewpoint Distribution for Neural Spatial Partitioning

> **Core Problem**: How to distribute $N$ camera training viewpoints across a bounding sphere such that points are non-collinear, evenly distributed, and maximally spaced apart (Tammes & Thomson problem).
>
> **Design intent note:** this method (**Fibonacci seed + repulsion relaxation**, §3) is the deliberate **upgrade** over the latitude-ring viewpoint layout drawn in panel ② of the author's model/view figure. It is the one place where the specification intentionally overrides the figure; the panel's *concept* (sphere around the object, every viewpoint measured) still stands. See [design_intent.md](file:///c:/Users/silent/Github/NOSP-/.ignore/design_intent.md) §2.

---

## 1. Mathematical Problem Formulation

When collecting ground-truth training data for NOSP, the camera must observe the target 3D mesh from an exhaustive, unbiased variety of perspectives. If camera poses are sampled naively (such as standard latitude/longitude grids), two major issues emerge:
1. **Polar Clustering**: Latitude/longitude grids severely over-sample the poles while under-sampling the equator.
2. **Collinear Trajectories**: Points sampled along simple rings cause neural networks to overfit to circular paths and fail to interpolate diagonally across views.

To train the neural spatial partitioner effectively, viewpoints must satisfy:
- **Non-collinearity**: No large sets of viewpoints lie along common lines or simple planar orbits.
- **Max-Min Distance Maximization (Tammes Problem)**: The minimum distance between any pair of sampled cameras is maximized.
- **Uniform Energy Minimization (Thomson Problem)**: The electrostatic potential energy of points repelling on the sphere surface is minimized.

While no closed-form analytical solution exists for arbitrary $N$, two proven numerical methods provide optimal distributions for computer graphics and scientific computing.

---

## 2. Sampling Approaches

### 2.1. Fast Deterministic Option: Fibonacci Sphere Lattice

The **Fibonacci Sphere** uses the golden angle ($\phi \approx 2.399963229728653\text{ rad}$) to spiral points smoothly from pole to pole.
- **Complexity**: $\mathcal{O}(N)$ instant calculation.
- **Properties**: Deterministic, zero pole clustering, guarantees non-collinear coverage, and yields near-uniform area per sample.

```cpp
#include <vector>
#include <cmath>
#include <algorithm>

struct Vec3 { double x, y, z; };

std::vector<Vec3> fibonacciSphere(int samples, double radius = 1.0) {
    std::vector<Vec3> points;
    points.reserve(samples);
    const double goldenAngle = M_PI * (3.0 - std::sqrt(5.0)); // ~2.399963 rad

    for (int i = 0; i < samples; ++i) {
        // Linear height mapping from 1.0 (top pole) to -1.0 (bottom pole)
        double y = 1.0 - (2.0 * i) / (samples - 1); 
        double r = std::sqrt(std::max(0.0, 1.0 - y * y));
        double theta = goldenAngle * i;
        double x = std::cos(theta) * r;
        double z = std::sin(theta) * r;
        points.push_back({x * radius, y * radius, z * radius});
    }
    return points;
}
```

---

### 2.2. High-Quality Option: Repulsion Relaxation (as implemented)

> Rewritten 2026-10-14 (`orbit-repulsion-relaxation`, `spec-text-matches-kernel`) to match `RelaxAngles` in `src/camera/OrbitRig.cpp`, verified line by line against the code. The earlier all-pairs inverse-square / 0.98-cooling text is kept below as history; it was never what shipped.

Starting from the Fibonacci lattice of §2.1 (N unit directions, ideal spacing $s = \sqrt{4\pi / N}$):

1. **Symmetry breaking:** each point gets a seeded jitter of $10^{-3}\,s$ per axis (`OrbitParams::relaxSeed`, default 1337).
2. **Truncated kernel:** only neighbours closer than the cutoff $r_c = \min(2,\, 3s)$ interact. The pair force along $\mathbf{u} = \mathbf{p}_i - \mathbf{p}_j$, $d = \|\mathbf{u}\|$, has magnitude
   $$w(d) = \frac{1}{d^2} - \frac{1}{r_c^2}, \qquad \mathbf{F}_i = \sum_{j:\,d<r_c} w(d)\,\frac{\mathbf{u}}{d},$$
   which falls to zero at the cutoff, so there is no force discontinuity.
3. **Neighbour search:** a uniform 3D grid over $[-1,1]^3$ with cell edge $\ge r_c$ (own plus 26 adjacent cells), rebuilt each step by a deterministic counting sort. Cost is roughly $O(N\,k)$ per step, independent of N's square.
4. **Tangential projection:** the radial component $(\mathbf{F}_i\cdot\mathbf{p}_i)\,\mathbf{p}_i$ is removed, because re-projection would undo it anyway.
5. **Linear anneal, normalised by the largest force:** all forces are computed first (Jacobi update), then every point moves by
   $$\Delta\mathbf{p}_i = \mathbf{F}_i \cdot \frac{0.5\,s\,(1 - k/K)}{\max_j \|\mathbf{F}_j\|}, \qquad k = 0 \ldots K-1,$$
   so the fastest point moves at most $0.5\,s$ at step 0, shrinking linearly to 0. The loop stops early if every force is zero.
6. **Re-projection:** each point is renormalised onto the unit sphere and clamped into the elevation band $[\text{elevMinDeg}, \text{elevMaxDeg}]$.

Everything runs in double precision with a fixed iteration order, so the output is bit-deterministic for a given (N, K, seed, band). **Default $K$ = `relaxSteps` = 50.** Measured as the best of {50, 75, 100} for minimum nearest-neighbour spacing and min/mean ratio in 9/9 (seed, N) cells over seeds {1337, 7, 2027} and N ∈ {256, 1024, 4096}: `.ignore/benchmark_results/orbit_relaxation_stats.md`. `nosp_datagen` logs raw vs relaxed spacing every run and refuses to collect if relaxation lowers the minimum.

<details><summary>History: the original §2.2 text (all-pairs inverse-square, ×0.98 cooling, never implemented)</summary>

When true max-min point spacing is required (preventing any two camera samples from having correlated slice predictions), a physical electrostatic repulsion simulation is executed:
- Points repel each other with an inverse-square force:
  $$\mathbf{F}_i = \sum_{j \ne i} \frac{\mathbf{p}_i - \mathbf{p}_j}{\|\mathbf{p}_i - \mathbf{p}_j\|^3 + \epsilon}$$
- Each iteration moves points along their net force vector and re-projects them onto the unit sphere:
  $$\mathbf{p}_i \leftarrow \frac{\mathbf{p}_i + \mathbf{F}_i \cdot \alpha}{\|\mathbf{p}_i + \mathbf{F}_i \cdot \alpha\|}$$
- Step size $\alpha$ anneals over time (simulated annealing cooling schedule $\alpha \leftarrow \alpha \times 0.98$).

```cpp
void relaxSpherePoints(std::vector<Vec3>& pts, int iterations = 100, double stepSize = 0.05) {
    int n = static_cast<int>(pts.size());
    for (int iter = 0; iter < iterations; ++iter) {
        std::vector<Vec3> force(n, {0.0, 0.0, 0.0});

        // Compute pairwise electrostatic repulsion forces
        for (int i = 0; i < n; ++i) {
            for (int j = 0; j < n; ++j) {
                if (i == j) continue;
                Vec3 d { pts[i].x - pts[j].x, pts[i].y - pts[j].y, pts[i].z - pts[j].z };
                double dist2 = d.x*d.x + d.y*d.y + d.z*d.z + 1e-6;
                double invDist3 = 1.0 / (dist2 * std::sqrt(dist2)); // Inverse-cube force
                force[i].x += d.x * invDist3;
                force[i].y += d.y * invDist3;
                force[i].z += d.z * invDist3;
            }
        }

        // Apply force displacement and re-project onto sphere
        for (int i = 0; i < n; ++i) {
            pts[i].x += force[i].x * stepSize;
            pts[i].y += force[i].y * stepSize;
            pts[i].z += force[i].z * stepSize;
            double len = std::sqrt(pts[i].x*pts[i].x + pts[i].y*pts[i].y + pts[i].z*pts[i].z);
            pts[i].x /= len;
            pts[i].y /= len;
            pts[i].z /= len;
        }

        // Anneal step size
        stepSize *= 0.98;
    }
}
```

</details>

---

## 3. Comparison & Strategy Recommendation

| Approach | Computational Speed | Spherical Optimality | Best Used For |
|---|---|---|---|
| **Fibonacci Sphere** | $\mathcal{O}(N)$ instant | Near-uniform, quasi-optimal | Real-time viewport generation, large $N \ge 4096$, fast interactive debug |
| **Pure Repulsion Relaxation** | $\mathcal{O}(N^2)$ per step | Converges near Tammes-optimal | Small $N \le 128$, but sensitive to random initialization |
| **Fibonacci Seed + Repulsion Relaxation (Recommended)** | Fast convergence ($\approx 50\text{–}100$ steps) | **Strong local optimum (near-ideal max-min spacing)** | **Default NOSP training dataset generation** |

### Why the Hybrid is the Recommended Default:
1. Seeding with the Fibonacci lattice guarantees zero collinearity and provides an already even initial distribution across the entire sphere.
2. Running 50–100 relaxation steps relaxes local anisotropic irregularities, maximizing the margin between adjacent camera viewpoints.
3. This guarantees that every sample in the training set provides maximal independent informational entropy to the neural network.

---

## 4. Pipeline Integration in NOSP Engine (`OrbitRig.cpp`)

```mermaid
flowchart TD
    Mesh["Target Mesh / Model\n(e.g., Stanford Bunny)"] --> AABB["Compute Tight Bounding Box\n(b_min, b_max)"]
    AABB --> Sphere["Enclosing Bounding Sphere\nCenter: c, Radius: R"]
    Sphere --> FibSeed["Fibonacci Sphere Sampler\nN Points on Unit Sphere"]
    FibSeed --> Relax["Repulsion Relaxation\n50–100 Annealed Steps"]
    Relax --> ScaledPose["World Camera Positions\nP_i = c + R_orbit * S_i"]
    ScaledPose --> RaylibCam["Construct Raylib Camera3D\n- Position: P_i\n- Target: c\n- Up: (0, 1, 0) adjusted\n- Quaternion: q_i"]
    RaylibCam --> SplitDataset["Ground Truth Slicing & Profiling\n(Pose_i -> Slice_i)"]
```

### Camera Pose Parameterization:
1. **Bounding Center**: $\mathbf{c} = \frac{1}{2}(\mathbf{b}_{\min} + \mathbf{b}_{\max})$
2. **Orbit Distance**: $R_{\text{orbit}} = \frac{1}{2} \|\mathbf{b}_{\max} - \mathbf{b}_{\min}\| \times \text{distanceMultiplier}$ (default multiplier $= 1.5$ to $2.0$)
3. **Camera Position**: $\mathbf{p}_i = \mathbf{c} + R_{\text{orbit}} \cdot \hat{\mathbf{s}}_i$
4. **Orientation**: Look-at vector $\hat{\mathbf{f}}_i = \frac{\mathbf{c} - \mathbf{p}_i}{\|\mathbf{c} - \mathbf{p}_i\|}$, Up vector $\hat{\mathbf{u}}$ with Gram-Schmidt orthogonalization to handle pole singularities.
5. **Quaternion Encoding**: View rotation serialized as $[q_w, q_x, q_y, q_z]$ alongside position $[p_x, p_y, p_z]$ for network input.

---

## 5. Dataset Train / Validation / Test Splitting Strategies

To test generalization for Model 1 (Continuous Generalizer), camera viewpoints must be split thoughtfully:

1. **Interleaved Stratified Split (Recommended for Interpolation Testing)**:
   - Since Fibonacci indices spiral continuously from north to south pole, taking every 5th point for validation (`indices % 5 == 0`) ensures validation poses are evenly interleaved between training poses.
   - Measures how accurately the Fourier-MLP interpolates between adjacent camera poses.
2. **Spherical Cap Holdout (Extrapolation Testing)**:
   - Hold out all viewpoints with $y > 0.7$ (a top-down cone).
   - Tests model behavior when the camera enters viewing angles not present in the training set.

---

## 6. Academic References & Literature

1. [Tammes Problem - Wikipedia](https://en.wikipedia.org/wiki/Tammes_problem)
2. [Spherical Codes and Packings - Henry Cohn (MIT)](https://cohn.mit.edu/spherical-codes/)
3. [StackOverflow: Evenly Distributing N Points on a Sphere](https://stackoverflow.com/questions/9600801/evenly-distributing-n-points-on-a-sphere)
4. [Codemia Knowledge Hub: Evenly Distributing N Points on a Sphere](https://codemia.io/knowledge-hub/path/evenly_distributing_n_points_on_a_sphere)
5. [Alexander Pruss: The Tammes Problem and Numerical Optimization](http://alexanderpruss.blogspot.com/2017/01/the-tammes-problem.html)
6. [Discrete Mathematics / ScienceDirect: Spherical Point Distributions](https://www.sciencedirect.com/science/article/pii/S0166218X26002982)
7. [Math.StackExchange: Is the Fibonacci Lattice the Very Best Way to Distribute Points?](https://math.stackexchange.com/questions/1358046/is-the-fibonacci-lattice-the-very-best-way-to-evenly-distribute-n-points-on-a-sp)
8. [DiVA Portal: Numerical Solutions to the Thomson and Tammes Problems](https://www.diva-portal.org/smash/get/diva2:558519/FULLTEXT01.pdf)
9. [The Tammes Problem for N=14 (Musin & Tarasov)](https://www.semanticscholar.org/paper/The-Tammes-Problem-for-N-=-14-Musin-Tarasov/ea0b3edc52cd94e4b6cfeb44ef9cab1a8ae24428)
10. [MathOverflow: Distributing Points Evenly on a Sphere](https://mathoverflow.net/questions/212550/distributing-points-evenly-on-a-sphere)
11. [DesignCoding: Fibonacci Sphere Geometry](https://www.designcoding.net/fibonacci-sphere/)
12. [OpenProcessing: Spherical Fibonacci Lattice](https://openprocessing.org/@jbum/41142)
13. [John D. Cook: Fibonacci Lattices on the Sphere](https://www.johndcook.com/blog/2023/08/12/fibonacci-lattice/)
14. [Python 3 Implementation: Evenly Distributing Points on a Sphere](https://dnmtechs.com/python-3-implementation-evenly-distributing-points-on-a-sphere/)
15. [arXiv:2411.16038: Optimal Point Configurations on Spheres](https://arxiv.org/html/2411.16038v1)
