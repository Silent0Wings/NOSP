// ---------------------------------------------------------------------------
// Minimal, faithful reproduction of the Tracy C API "enabled" surface
// (public/tracy/TracyC.h) used ONLY to syntax-check ProfilingHooks.{hpp,cpp}
// against the real macro/function signatures. Not part of the repository.
// ---------------------------------------------------------------------------
#ifndef __TRACYC_HPP__
#define __TRACYC_HPP__

#include <stddef.h>
#include <stdint.h>

#ifndef TRACY_API
#  define TRACY_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef struct ___tracy_source_location_data
{
    const char* name;
    const char* function;
    const char* file;
    uint32_t line;
    uint32_t color;
} ___tracy_source_location_data;

typedef struct ___tracy_c_zone_context
{
    uint32_t id;
    int active;
} ___tracy_c_zone_context;

typedef ___tracy_c_zone_context TracyCZoneCtx;

TRACY_API void ___tracy_set_thread_name( const char* name );

TRACY_API TracyCZoneCtx ___tracy_emit_zone_begin( const struct ___tracy_source_location_data* srcloc, int active );
TRACY_API void ___tracy_emit_zone_end( TracyCZoneCtx ctx );
TRACY_API void ___tracy_emit_zone_value( TracyCZoneCtx ctx, uint64_t value );

TRACY_API void ___tracy_emit_memory_alloc( const void* ptr, size_t size, int secure );
TRACY_API void ___tracy_emit_memory_free( const void* ptr, int secure );

TRACY_API void ___tracy_emit_frame_mark( const char* name );

#ifdef __cplusplus
}
#endif

#define TracyConcat(x,y) TracyConcatImpl(x,y)
#define TracyConcatImpl(x,y) x##y

#ifndef TracyFunction
#  define TracyFunction __FUNCTION__
#endif

#ifndef TracyFile
#  define TracyFile __FILE__
#endif

#ifndef TracyLine
#  define TracyLine __LINE__
#endif

#define TracyCSetThreadName( name ) ___tracy_set_thread_name( name )

#define TracyCZone( ctx, name, active ) static const struct ___tracy_source_location_data TracyConcat(__tracy_source_location,__LINE__) = { name, __FUNCTION__,  __FILE__, (uint32_t)__LINE__, 0 }; TracyCZoneCtx ctx = ___tracy_emit_zone_begin( &TracyConcat(__tracy_source_location,__LINE__), active );
#define TracyCZoneEnd( ctx ) ___tracy_emit_zone_end( ctx );
#define TracyCZoneValue( ctx, value ) ___tracy_emit_zone_value( ctx, value );

#define TracyCAlloc( ptr, size ) ___tracy_emit_memory_alloc( ptr, size, 0 )
#define TracyCFree( ptr ) ___tracy_emit_memory_free( ptr, 0 )

#define TracyCFrameMarkNamed( name ) ___tracy_emit_frame_mark( name )

#endif /* __TRACYC_HPP__ */
