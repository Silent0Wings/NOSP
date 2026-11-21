// The few OpenGL 4.3 calls rlgl lacks. See include/nosp/render/gl/GlApi.hpp.
#include "nosp/render/gl/GlApi.hpp"

#include "rlgl.h"

namespace nosp::render::gl {

Api api;

namespace {
template <typename Fn>
bool LoadOne(Fn& slot, const char* name, std::string& error) {
    slot = reinterpret_cast<Fn>(rlGetProcAddress(name));
    if (slot == nullptr) {
        error = std::string("GL entry point unavailable: ") + name;
        return false;
    }
    return true;
}
} // namespace

bool Load(std::string& error) {
    if (api.loaded) return true;
    if (rlGetVersion() != RL_OPENGL_43) {
        error = "raylib's context is not OpenGL 4.3 (rlGetVersion " + std::to_string(rlGetVersion()) +
                "); the winners need compute shaders and indirect draws: build raylib with OPENGL_VERSION 4.3";
        return false;
    }
    if (!LoadOne(api.BindBuffer, "glBindBuffer", error)) return false;
    if (!LoadOne(api.MultiDrawElementsIndirect, "glMultiDrawElementsIndirect", error)) return false;
    if (!LoadOne(api.MemoryBarrier, "glMemoryBarrier", error)) return false;
    if (!LoadOne(api.GenQueries, "glGenQueries", error)) return false;
    if (!LoadOne(api.DeleteQueries, "glDeleteQueries", error)) return false;
    if (!LoadOne(api.BeginQuery, "glBeginQuery", error)) return false;
    if (!LoadOne(api.EndQuery, "glEndQuery", error)) return false;
    if (!LoadOne(api.GetQueryObjectiv, "glGetQueryObjectiv", error)) return false;
    if (!LoadOne(api.GetQueryObjectui64v, "glGetQueryObjectui64v", error)) return false;
    if (!LoadOne(api.TexParameteri, "glTexParameteri", error)) return false;
    std::string ignored;
    if (!LoadOne(api.MultiDrawElementsIndirectCount, "glMultiDrawElementsIndirectCount", ignored) &&
        !LoadOne(api.MultiDrawElementsIndirectCount, "glMultiDrawElementsIndirectCountARB", error)) {
        error = "the driver has neither glMultiDrawElementsIndirectCount nor the ARB version";
        return false;
    }
    api.loaded = true;
    return true;
}

GpuTimer::~GpuTimer() {
    if (created_ && api.DeleteQueries != nullptr) api.DeleteQueries(kRing, queries_);
}

void GpuTimer::Begin() {
    if (!api.loaded) return;
    if (!created_) {
        api.GenQueries(kRing, queries_);
        created_ = true;
    }
    (void)LastMicroseconds();     // read back finished spans first, so a slot is free to reuse
    if (pending_[next_]) return;  // every slot still in flight: skip this span rather than stall
    api.BeginQuery(kTimeElapsed, queries_[next_]);
    open_ = true;
}

void GpuTimer::End() {
    if (!open_) return;
    api.EndQuery(kTimeElapsed);
    open_ = false;
    pending_[next_] = true;
    next_ = (next_ + 1) % kRing;
}

double GpuTimer::LastMicroseconds() {
    if (!created_) return lastUs_;
    for (int k = 0; k < kRing; ++k) {
        const int slot = (next_ + k) % kRing; // oldest first
        if (!pending_[slot]) continue;
        GLint available = 0;
        api.GetQueryObjectiv(queries_[slot], kQueryResultAvailable, &available);
        if (available == 0) break;
        std::uint64_t ns = 0;
        api.GetQueryObjectui64v(queries_[slot], kQueryResult, &ns);
        lastUs_ = static_cast<double>(ns) / 1000.0;
        pending_[slot] = false;
    }
    return lastUs_;
}

} // namespace nosp::render::gl
