# Draft issue for the Maya Gaussian splatting viewport plugin (not filed)

Status: discarded by the owner on 2026-11-06 (`.ignore/owner_decisions.md`, round 3). Nothing was posted, and nothing will be. Kept only as a record of the measurement.

Before filing:

- Compare with the plugin's current `src/shaders/gaussian.vert`. The copy this was read from is no longer in `external/`, so the shader excerpt below comes from our notes (`plan_gaussian_splat_view_culling.md`) and wasn't re-checked.
- Check how Maya uploads `u_wvm`. A row-major upload would explain the result, and the test below doesn't model it.
- Add the repository link and the commit you checked.

---

**Title:** Possible transposed Jacobian in the splat covariance projection (`gaussian.vert`)

Hi, and thanks for the plugin. While using it as a reference, we think the screen-space covariance in `src/shaders/gaussian.vert` (around lines 146-157) may be transposed. We may be misreading a matrix convention, so please treat this as a question.

**What the shader appears to do**

```glsl
T = J_glsl * mat3(u_wvm);
cov = T * Sigma * transpose(T);
```

Using GLSL's column-major constructors, we read this as `Jᵀ W Σ Wᵀ J`. The standard perspective projection of a covariance is `J W Σ Wᵀ Jᵀ`, where `J` is the Jacobian of the perspective map and `W` is the world-to-view rotation.

**What we measured**

We wrote both forms out in C++ and compared each with a finite-difference Jacobian of the perspective map, on 10,000 random splats:

| Form | Matches finite differences |
|---|---|
| `J W Σ Wᵀ Jᵀ` (standard, as in splatview's `shader.vs`) | 10,000 / 10,000 |
| Literal reading of `gaussian.vert` | 66 / 10,000 |

A match means a relative Frobenius error below 1e-3.

**What this doesn't show**

This tests our transcription of the shader, not the plugin running in Maya. If Maya uploads `u_wvm` row-major, or another step compensates, the shader may be correct. We haven't compared rendered images.

**Question**

Is the matrix upload convention different from what we assumed? If not, swapping the order may fix elongated or misoriented splats away from the screen centre, where the two forms differ most.

The transcription is in `tests/render/test_splat_rasterizer_ref.cpp` (`MayaDonor` and the `splatview` form) in our repository. We can share it if useful.
