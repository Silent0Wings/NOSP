#version 430
// Idea 216, shadow map arm: the depth pass. The whole statue is drawn from the light (one triangle soup, positions as
// vec4 per vertex). The light view-projection is fitted to the statue's box on the host, outside timing.
layout(location = 0) in vec4 aPos;
uniform mat4 uLightViewProj;
void main() {
    gl_Position = uLightViewProj * vec4(aPos.xyz, 1.0);
}
