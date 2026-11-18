#version 430
// Idea 154: the baked vertex colour, unchanged.
in vec4 fragColor;
out vec4 finalColor;
void main() {
    finalColor = fragColor;
}
