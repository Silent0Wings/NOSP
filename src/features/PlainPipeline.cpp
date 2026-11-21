// The plain pipeline (the winners' obj_frustum baseline). See include/nosp/features/PlainPipeline.hpp.
#include "nosp/features/PlainPipeline.hpp"

#include "nosp/render/FrustumExtractor.hpp"
#include "raymath.h"
#include "rlgl.h"

#include <chrono>
#include <cstring>

namespace nosp::features {

namespace {

// Instanced per-object data: model matrix (column-major) and tint. 80 bytes.
constexpr int kInstanceFloats = 20;

constexpr const char* kVertexShader = R"(#version 430
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec4 aM0;
layout(location = 2) in vec4 aM1;
layout(location = 3) in vec4 aM2;
layout(location = 4) in vec4 aM3;
layout(location = 5) in vec4 aTint;
uniform mat4 uVp;
out vec3 vWorld;
out vec3 vTint;
void main() {
    vec4 w = mat4(aM0, aM1, aM2, aM3) * vec4(aPos, 1.0);
    vWorld = w.xyz;
    vTint = aTint.rgb;
    gl_Position = uVp * w;
}
)";

constexpr const char* kFragmentShader = R"(#version 430
in vec3 vWorld;
in vec3 vTint;
uniform vec3 uEye;
out vec4 fragColor;
void main() {
    vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
    if (dot(n, uEye - vWorld) < 0.0) n = -n;
    const vec3 light = normalize(vec3(0.45, 0.8, 0.35));
    float d = max(dot(n, light), 0.0);
    fragColor = vec4(vTint * (0.22 + 0.78 * d), 1.0);
}
)";

// One tint per mesh (nine meshes; repeats past nine).
constexpr float kTints[9][3] = {
    { 0.90f, 0.62f, 0.40f }, { 0.55f, 0.75f, 0.95f }, { 0.65f, 0.88f, 0.55f },
    { 0.95f, 0.85f, 0.45f }, { 0.80f, 0.55f, 0.85f }, { 0.50f, 0.85f, 0.82f },
    { 0.92f, 0.50f, 0.55f }, { 0.75f, 0.75f, 0.72f }, { 0.60f, 0.62f, 0.95f },
};

} // namespace

PlainPipeline::~PlainPipeline() { Unload(); }

Matrix PlainPipeline::ViewProjection(const Camera3D& camera, float aspect) noexcept {
    return render::ComputeViewProjection(camera, aspect, kNear, kFar);
}

Camera3D PlainPipeline::PathCamera(const scene::PathFrame& frame) noexcept {
    Camera3D c{};
    c.position = frame.eye;
    c.target = Vector3Add(frame.eye, frame.view);
    c.up = Vector3{ 0.0f, 1.0f, 0.0f };
    c.fovy = kFovyDeg;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

void PlainPipeline::KeepObjects(std::span<const scene::SceneObject> objects, const math::Frustum& frustum,
                                std::vector<std::uint32_t>& kept) {
    kept.clear();
    for (std::size_t i = 0; i < objects.size(); ++i) {
        if (frustum.Intersects(objects[i].world)) kept.push_back(static_cast<std::uint32_t>(i));
    }
}

bool PlainPipeline::Load(const scene::WinnerScene& scene, std::string& error) {
    Unload();
    if (!render::gl::api.loaded) {
        error = "the OpenGL 4.3 helpers are not loaded (gl::Load)";
        return false;
    }
    if (scene.meshes.empty() || scene.file.objects.empty()) {
        error = "the scene has no meshes or no objects";
        return false;
    }

    // One vertex and one index buffer for every mesh; per mesh its index range and base vertex.
    std::size_t vertexFloats = 0, indexCount = 0;
    for (const auto& m : scene.meshes) {
        vertexFloats += m.grouped.positions.size();
        indexCount += m.grouped.indices.size();
    }
    if (vertexFloats * sizeof(float) > 0x7FFFFFFFu || indexCount * sizeof(std::uint32_t) > 0x7FFFFFFFu) {
        error = "the scene's buffers exceed 2 GB";
        return false;
    }
    std::vector<float> positions;
    std::vector<std::uint32_t> indices;
    positions.reserve(vertexFloats);
    indices.reserve(indexCount);
    meshes_.clear();
    for (const auto& m : scene.meshes) {
        MeshRange r;
        r.firstIndex = static_cast<std::uint32_t>(indices.size());
        r.indexCount = static_cast<std::uint32_t>(m.grouped.indices.size());
        r.baseVertex = static_cast<std::int32_t>(positions.size() / 3);
        r.groups = static_cast<std::uint32_t>(m.groupCount);
        positions.insert(positions.end(), m.grouped.positions.begin(), m.grouped.positions.end());
        indices.insert(indices.end(), m.grouped.indices.begin(), m.grouped.indices.end());
        meshes_.push_back(r);
    }

    objects_ = scene.file.objects;
    std::vector<float> instances(objects_.size() * kInstanceFloats);
    for (std::size_t i = 0; i < objects_.size(); ++i) {
        const float16 m = MatrixToFloatV(objects_[i].model); // column-major
        std::memcpy(&instances[i * kInstanceFloats], m.v, 16 * sizeof(float));
        const float* tint = kTints[objects_[i].mesh % 9];
        instances[i * kInstanceFloats + 16] = tint[0];
        instances[i * kInstanceFloats + 17] = tint[1];
        instances[i * kInstanceFloats + 18] = tint[2];
        instances[i * kInstanceFloats + 19] = 1.0f;
    }

    program_ = rlLoadShaderProgram(kVertexShader, kFragmentShader);
    if (program_ == 0 || program_ == rlGetShaderIdDefault()) {
        program_ = 0;
        error = "the plain pipeline's shader failed to build (see the log above)";
        return false;
    }
    vpLoc_ = rlGetLocationUniform(program_, "uVp");
    eyeLoc_ = rlGetLocationUniform(program_, "uEye");

    vao_ = rlLoadVertexArray();
    rlEnableVertexArray(vao_);
    positionVbo_ = rlLoadVertexBuffer(positions.data(), static_cast<int>(positions.size() * sizeof(float)), false);
    rlSetVertexAttribute(0, 3, RL_FLOAT, false, 12, 0);
    rlEnableVertexAttribute(0);
    instanceVbo_ = rlLoadVertexBuffer(instances.data(), static_cast<int>(instances.size() * sizeof(float)), false);
    for (unsigned int a = 0; a < 5; ++a) {
        rlSetVertexAttribute(1 + a, 4, RL_FLOAT, false, kInstanceFloats * 4, static_cast<int>(a * 16));
        rlEnableVertexAttribute(1 + a);
        rlSetVertexAttributeDivisor(1 + a, 1);
    }
    ebo_ = rlLoadVertexBufferElement(indices.data(), static_cast<int>(indices.size() * sizeof(std::uint32_t)), false);
    rlDisableVertexArray();
    render::gl::api.BindBuffer(render::gl::kElementBuffer, 0);

    commandBuffer_ = rlLoadShaderBuffer(static_cast<unsigned int>(objects_.size() * sizeof(DrawCommand)), nullptr,
                                        RL_DYNAMIC_DRAW);
    if (vao_ == 0 || positionVbo_ == 0 || instanceVbo_ == 0 || ebo_ == 0 || commandBuffer_ == 0) {
        error = "GPU buffer creation failed";
        Unload();
        return false;
    }
    kept_.reserve(objects_.size());
    commands_.reserve(objects_.size());
    stats_ = FrameStats{};
    stats_.objectsTotal = objects_.size();
    loaded_ = true;
    return true;
}

void PlainPipeline::Unload() {
    if (commandBuffer_ != 0) rlUnloadShaderBuffer(commandBuffer_);
    if (ebo_ != 0) rlUnloadVertexBuffer(ebo_);
    if (instanceVbo_ != 0) rlUnloadVertexBuffer(instanceVbo_);
    if (positionVbo_ != 0) rlUnloadVertexBuffer(positionVbo_);
    if (vao_ != 0) rlUnloadVertexArray(vao_);
    if (program_ != 0) rlUnloadShaderProgram(program_);
    commandBuffer_ = ebo_ = instanceVbo_ = positionVbo_ = vao_ = program_ = 0;
    objects_.clear();
    meshes_.clear();
    kept_.clear();
    commands_.clear();
    loaded_ = false;
}

void PlainPipeline::Decide(const Camera3D& camera, float aspect) {
    const auto t0 = std::chrono::steady_clock::now();
    viewProj_ = ViewProjection(camera, aspect);
    eye_ = camera.position;
    KeepObjects(objects_, render::FrustumFromViewProjection(viewProj_), kept_);
    commands_.clear();
    std::size_t groups = 0;
    std::uint64_t tris = 0;
    for (const std::uint32_t id : kept_) {
        const MeshRange& r = meshes_[objects_[id].mesh];
        commands_.push_back(DrawCommand{ r.indexCount, 1, r.firstIndex, r.baseVertex, id });
        groups += r.groups;
        tris += r.indexCount / 3;
    }
    stats_.decideUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
    stats_.objectsKept = kept_.size();
    stats_.objectsTotal = objects_.size();
    stats_.groupsDrawn = groups;
    stats_.trianglesDrawn = tris;
}

void PlainPipeline::Submit() {
    if (!loaded_) return;
    using namespace render::gl;
    rlDrawRenderBatchActive(); // raylib's own batch first, so the order of draws stays as written
    timer_.Begin();
    if (!commands_.empty()) {
        rlUpdateShaderBuffer(commandBuffer_, commands_.data(),
                             static_cast<unsigned int>(commands_.size() * sizeof(DrawCommand)), 0);
        rlEnableDepthTest();
        rlEnableBackfaceCulling();
        rlEnableShader(program_);
        rlSetUniformMatrix(vpLoc_, viewProj_);
        const float eye[3] = { eye_.x, eye_.y, eye_.z };
        rlSetUniform(eyeLoc_, eye, RL_SHADER_UNIFORM_VEC3, 1);
        rlEnableVertexArray(vao_);
        api.BindBuffer(kIndirectBuffer, commandBuffer_);
        api.MultiDrawElementsIndirect(kTriangles, kUnsignedInt, nullptr, static_cast<GLsizei>(commands_.size()),
                                      static_cast<GLsizei>(sizeof(DrawCommand)));
        api.BindBuffer(kIndirectBuffer, 0);
        rlDisableVertexArray();
        rlDisableShader();
    }
    timer_.End();
    stats_.gpuUs = timer_.LastMicroseconds();
}

} // namespace nosp::features
