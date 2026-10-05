#pragma once

#include "nosp/Core.hpp"
#include <vector>
#include <span>
#include <cstddef>
#include <chrono>

namespace nosp::render {

/// Configuration for Raylib hardware instanced renderer.
struct InstancedRendererConfig {
    std::size_t initialCapacity = 16384;   ///< Initial pre-allocated matrix capacity
    std::size_t maxBatchSize = 8192;       ///< Maximum instance count per DrawMeshInstanced GPU call
    Color diffuseColor{ 200, 205, 215, 255 }; ///< Default instance tint color
};

/// Telemetry metrics for instanced submission pass.
struct InstancedSubmissionStats {
    std::size_t gatheredInstances = 0;     ///< Number of instances gathered for submission
    std::size_t batchCount = 0;            ///< Number of GPU DrawMeshInstanced calls dispatched
    double submissionCpuTimeUs = 0.0;      ///< CPU duration in microseconds for gather and submit
};

/// Zero-allocation Raylib hardware instanced mesh submitter.
///
/// Responsibilities:
/// - Pre-allocates contiguous `std::vector<Matrix>` buffer to eliminate per-frame heap allocations.
/// - Gathers visible instance transforms from arbitrary `visibleIds` into packed memory.
/// - Partitions large instance batches exceeding GPU attribute limits into chunks of `maxBatchSize`.
/// - Encapsulates GLSL 330 instancing shader and Raylib `Material` with deterministic RAII lifetime.
/// - Safe in headless tests: no-ops GPU dispatches when `!IsWindowReady()`.
class InstancedRenderer {
public:
    explicit InstancedRenderer(const InstancedRendererConfig& config = {});
    ~InstancedRenderer();

    InstancedRenderer(const InstancedRenderer&) = delete;
    InstancedRenderer& operator=(const InstancedRenderer&) = delete;
    InstancedRenderer(InstancedRenderer&& other) noexcept;
    InstancedRenderer& operator=(InstancedRenderer&& other) noexcept;

    /// Initialize GLSL instancing shader and Raylib Material. Safe to call multiple times.
    bool InitializeGpuResources();

    /// Deterministically free GPU shaders and materials via Raylib Unload* API.
    void UnloadGpuResources();

    /// Reserve capacity in the internal matrix buffer. Call during startup to guarantee zero-alloc in frame loop.
    void Reserve(std::size_t capacity);

    /// Gather transforms of visible instances into contiguous memory.
    /// Hot path: Zero dynamic allocations if capacity was pre-reserved.
    void GatherTransforms(std::span<const std::size_t> visibleIds, std::span<const Matrix> allTransforms);

    /// Direct gather of all transforms (un-culled fallback).
    void SetTransforms(std::span<const Matrix> transforms);

    /// Submit visible instances to GPU using chunked DrawMeshInstanced calls.
    /// Hot path: Zero dynamic allocations.
    void Submit(const Mesh& mesh);

    /// Read-only access to gathered matrix buffer.
    [[nodiscard]] std::span<const Matrix> GetGatheredTransforms() const noexcept;

    /// Read-only telemetry for the most recent submission.
    [[nodiscard]] const InstancedSubmissionStats& GetLastStats() const noexcept { return m_lastStats; }

    /// Query buffer capacity and size.
    [[nodiscard]] std::size_t GetCapacity() const noexcept { return m_gatherBuffer.capacity(); }
    [[nodiscard]] std::size_t GetGatheredCount() const noexcept { return m_gatherBuffer.size(); }
    [[nodiscard]] bool IsGpuReady() const noexcept { return m_gpuResourcesLoaded; }

private:
    InstancedRendererConfig m_config;
    std::vector<Matrix> m_gatherBuffer;
    Material m_material{};
    Shader m_shader{};
    bool m_gpuResourcesLoaded = false;
    InstancedSubmissionStats m_lastStats{};
};

} // namespace nosp::render
