#version 330

// Gaussian splat fragment shader (nosp_splat_viewer_demo).
//
// Form: the quad spans the 3-sigma eigen-axes of the projected covariance, so
// uv = d / (3 sigma) along each axis and exp(-4.5 |uv|^2) == exp(-1/2 d^T S'^-1 d).
// This follows the Maya plugin's gaussian.frag (MIT, (c) 2026 chordee), with the
// same 3-sigma quad and the same discard rules.
//
// Output is premultiplied (rgb * alpha, alpha) and is composited back to front
// with blend factors (ONE, ONE_MINUS_SRC_ALPHA).

in vec2 fragUV;
in vec4 fragColor; // rgb = splat colour, a = splat opacity

out vec4 finalColor;

void main()
{
    float r2 = dot(fragUV, fragUV);
    if (r2 > 1.0) discard;

    // Clamped to 0.99 like the CPU reference (SplatRasterizerRef kSplatMaxAlpha).
    float alpha = min(0.99, fragColor.a * exp(-4.5 * r2));
    if (alpha < 1.0 / 255.0) discard;

    finalColor = vec4(fragColor.rgb * alpha, alpha);
}
