#version 330

// Gaussian splat quad vertex shader (nosp_splat_viewer_demo).
//
// The CPU projects each splat's 2D covariance and emits its 3-sigma quad in
// pixel space (raylib's ortho screen projection supplies `mvp`). The corner
// coordinates in [-1, 1]^2 travel as texture coordinates to the fragment
// shader, where they index the Gaussian.

in vec3 vertexPosition;
in vec2 vertexTexCoord;
in vec4 vertexColor;

uniform mat4 mvp;

out vec2 fragUV;
out vec4 fragColor;

void main()
{
    fragUV = vertexTexCoord;
    fragColor = vertexColor;
    gl_Position = mvp * vec4(vertexPosition, 1.0);
}
