#version 430
// Idea 154: the draw of every arm. A position and a baked vertex colour (the fixed light, or a group id in the labels mode).
layout(location = 0) in vec3 vertexPosition;
layout(location = 1) in vec4 vertexColor;
uniform mat4 mvp;
out vec4 fragColor;
void main() {
    fragColor = vertexColor;
    gl_Position = mvp * vec4(vertexPosition, 1.0);
}
