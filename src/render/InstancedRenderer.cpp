#include "nosp/render/InstancedRenderer.hpp"

#include "nosp/benchmark/ProfilingHooks.hpp"

#include <algorithm>
#include <chrono>

namespace nosp::render {

namespace {

static const char* kInstancingVertexShader = R"(#version 330
in vec3 vertexPosition;
in vec2 vertexTexCoord;
in vec3 vertexNormal;
in vec4 vertexColor;
in mat4 instanceTransform;

uniform mat4 mvp;

out vec3 fragPosition;
out vec2 fragTexCoord;
out vec4 fragColor;
out vec3 fragNormal;

void main()
{
    mat4 model = instanceTransform;
    vec4 worldPos = model * vec4(vertexPosition, 1.0);
    fragPosition = vec3(worldPos);
    fragTexCoord = vertexTexCoord;
    fragColor = vertexColor;
    fragNormal = normalize(vec3(model * vec4(vertexNormal, 0.0)));
    gl_Position = mvp * vec4(fragPosition, 1.0);
}
)";

static const char* kInstancingFragmentShader = R"(#version 330
in vec3 fragPosition;
in vec2 fragTexCoord;
in vec4 fragColor;
in vec3 fragNormal;

uniform vec4 colDiffuse;

out vec4 finalColor;

void main()
{
    vec3 lightDir = normalize(vec3(0.5, 1.0, 0.3));
    float diff = max(dot(fragNormal, lightDir), 0.2);
    vec3 baseCol = colDiffuse.rgb * fragColor.rgb;
    finalColor = vec4(baseCol * diff, colDiffuse.a * fragColor.a);
}
)";

} // namespace

InstancedRenderer::InstancedRenderer(const InstancedRendererConfig& config)
    : m_config(config)
{
    if (m_config.initialCapacity > 0) {
        m_gatherBuffer.reserve(m_config.initialCapacity);
    }
}

InstancedRenderer::~InstancedRenderer() {
    UnloadGpuResources();
}

InstancedRenderer::InstancedRenderer(InstancedRenderer&& other) noexcept
    : m_config(other.m_config)
    , m_gatherBuffer(std::move(other.m_gatherBuffer))
    , m_material(other.m_material)
    , m_shader(other.m_shader)
    , m_gpuResourcesLoaded(other.m_gpuResourcesLoaded)
    , m_lastStats(other.m_lastStats)
{
    other.m_gpuResourcesLoaded = false;
    other.m_material = {};
    other.m_shader = {};
}

InstancedRenderer& InstancedRenderer::operator=(InstancedRenderer&& other) noexcept {
    if (this != &other) {
        UnloadGpuResources();
        m_config = other.m_config;
        m_gatherBuffer = std::move(other.m_gatherBuffer);
        m_material = other.m_material;
        m_shader = other.m_shader;
        m_gpuResourcesLoaded = other.m_gpuResourcesLoaded;
        m_lastStats = other.m_lastStats;

        other.m_gpuResourcesLoaded = false;
        other.m_material = {};
        other.m_shader = {};
    }
    return *this;
}

bool InstancedRenderer::InitializeGpuResources() {
    if (m_gpuResourcesLoaded) {
        return true;
    }
    if (!IsWindowReady()) {
        return false;
    }

    m_shader = LoadShaderFromMemory(kInstancingVertexShader, kInstancingFragmentShader);
    m_material = LoadMaterialDefault();
    m_material.shader = m_shader;
    m_material.maps[MATERIAL_MAP_DIFFUSE].color = m_config.diffuseColor;

    // Direct binding for hardware transform matrix stream
    m_material.shader.locs[SHADER_LOC_MATRIX_MODEL] = GetShaderLocationAttrib(m_shader, "instanceTransform");

    m_gpuResourcesLoaded = true;
    return true;
}

void InstancedRenderer::UnloadGpuResources() {
    if (m_gpuResourcesLoaded && IsWindowReady()) {
        UnloadShader(m_shader);
    }
    m_gpuResourcesLoaded = false;
    m_material = {};
    m_shader = {};
}

void InstancedRenderer::Reserve(std::size_t capacity) {
    if (m_gatherBuffer.capacity() < capacity) {
        m_gatherBuffer.reserve(capacity);
    }
}

void InstancedRenderer::GatherTransforms(std::span<const std::size_t> visibleIds, std::span<const Matrix> allTransforms) {
    m_gatherBuffer.clear();
    if (m_gatherBuffer.capacity() < visibleIds.size()) {
        m_gatherBuffer.reserve(visibleIds.size());
    }

    for (const std::size_t id : visibleIds) {
        if (id < allTransforms.size()) {
            m_gatherBuffer.push_back(allTransforms[id]);
        }
    }
}

void InstancedRenderer::SetTransforms(std::span<const Matrix> transforms) {
    m_gatherBuffer.clear();
    if (m_gatherBuffer.capacity() < transforms.size()) {
        m_gatherBuffer.reserve(transforms.size());
    }
    m_gatherBuffer.insert(m_gatherBuffer.end(), transforms.begin(), transforms.end());
}

void InstancedRenderer::Submit(const Mesh& mesh) {
    NOSP_PROFILE_ZONE("Instance Submission");

    const auto startTime = std::chrono::high_resolution_clock::now();

    m_lastStats.gatheredInstances = m_gatherBuffer.size();
    m_lastStats.batchCount = 0;

    if (m_gatherBuffer.empty()) {
        const auto endTime = std::chrono::high_resolution_clock::now();
        m_lastStats.submissionCpuTimeUs = std::chrono::duration<double, std::micro>(endTime - startTime).count();
        return;
    }

    if (!m_gpuResourcesLoaded && IsWindowReady()) {
        InitializeGpuResources();
    }

    std::size_t submitted = 0;
    const std::size_t total = m_gatherBuffer.size();
    const std::size_t batchLimit = (m_config.maxBatchSize > 0) ? m_config.maxBatchSize : 8192;

    while (submitted < total) {
        const std::size_t chunkSize = std::min(batchLimit, total - submitted);
        if (m_gpuResourcesLoaded && IsWindowReady()) {
            DrawMeshInstanced(mesh, m_material, m_gatherBuffer.data() + submitted, static_cast<int>(chunkSize));
        }
        submitted += chunkSize;
        m_lastStats.batchCount++;
    }

    const auto endTime = std::chrono::high_resolution_clock::now();
    m_lastStats.submissionCpuTimeUs = std::chrono::duration<double, std::micro>(endTime - startTime).count();
}

std::span<const Matrix> InstancedRenderer::GetGatheredTransforms() const noexcept {
    return m_gatherBuffer;
}

} // namespace nosp::render
