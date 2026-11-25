// Idea 182: copy of winner 149's small OpenGL layer (through idea 180's copy), with the entry points and constants the
// tracer needs added at the end of each list (texture read-back, pixel store, flush, deletes). Never edited in place
// in the winner.
// Idea 149: a small OpenGL layer. Every entry point is loaded by name through GLFW (linked inside raylib).
#pragma once

#include <cstddef>
#include <cstdint>
#include <initializer_list>
#include <string>
#include <utility>

namespace nosp::x149 {

using GLenum = unsigned int;
using GLuint = unsigned int;
using GLint = int;
using GLsizei = int;
using GLbitfield = unsigned int;
using GLboolean = unsigned char;
using GLfloat = float;
using GLchar = char;
using GLintptr = std::ptrdiff_t;
using GLsizeiptr = std::ptrdiff_t;

// X(return type, name without the gl prefix, argument list)
#define X149_GL_FUNCTIONS(X) \
    X(void, Finish, (void)) \
    X(const unsigned char*, GetString, (GLenum)) \
    X(void, GetIntegerv, (GLenum, GLint*)) \
    X(void, Viewport, (GLint, GLint, GLsizei, GLsizei)) \
    X(void, Clear, (GLbitfield)) \
    X(void, ClearColor, (GLfloat, GLfloat, GLfloat, GLfloat)) \
    X(void, Enable, (GLenum)) \
    X(void, Disable, (GLenum)) \
    X(void, DepthFunc, (GLenum)) \
    X(void, DepthMask, (GLboolean)) \
    X(void, CullFace, (GLenum)) \
    X(void, FrontFace, (GLenum)) \
    X(void, DrawElements, (GLenum, GLsizei, GLenum, const void*)) \
    X(void, DrawArrays, (GLenum, GLint, GLsizei)) \
    X(void, GenBuffers, (GLsizei, GLuint*)) \
    X(void, DeleteBuffers, (GLsizei, const GLuint*)) \
    X(void, BindBuffer, (GLenum, GLuint)) \
    X(void, BufferData, (GLenum, GLsizeiptr, const void*, GLenum)) \
    X(void, BufferSubData, (GLenum, GLintptr, GLsizeiptr, const void*)) \
    X(void, GetBufferSubData, (GLenum, GLintptr, GLsizeiptr, void*)) \
    X(void, BindBufferBase, (GLenum, GLuint, GLuint)) \
    X(void, ClearBufferData, (GLenum, GLenum, GLenum, GLenum, const void*)) \
    X(void, ClearBufferSubData, (GLenum, GLenum, GLintptr, GLsizeiptr, GLenum, GLenum, const void*)) \
    X(void, GenVertexArrays, (GLsizei, GLuint*)) \
    X(void, BindVertexArray, (GLuint)) \
    X(void, VertexAttribPointer, (GLuint, GLint, GLenum, GLboolean, GLsizei, const void*)) \
    X(void, EnableVertexAttribArray, (GLuint)) \
    X(GLuint, CreateShader, (GLenum)) \
    X(void, ShaderSource, (GLuint, GLsizei, const GLchar* const*, const GLint*)) \
    X(void, CompileShader, (GLuint)) \
    X(void, GetShaderiv, (GLuint, GLenum, GLint*)) \
    X(void, GetShaderInfoLog, (GLuint, GLsizei, GLsizei*, GLchar*)) \
    X(void, DeleteShader, (GLuint)) \
    X(GLuint, CreateProgram, (void)) \
    X(void, AttachShader, (GLuint, GLuint)) \
    X(void, LinkProgram, (GLuint)) \
    X(void, GetProgramiv, (GLuint, GLenum, GLint*)) \
    X(void, GetProgramInfoLog, (GLuint, GLsizei, GLsizei*, GLchar*)) \
    X(void, UseProgram, (GLuint)) \
    X(GLint, GetUniformLocation, (GLuint, const GLchar*)) \
    X(void, Uniform1i, (GLint, GLint)) \
    X(void, Uniform1ui, (GLint, GLuint)) \
    X(void, Uniform1f, (GLint, GLfloat)) \
    X(void, Uniform2f, (GLint, GLfloat, GLfloat)) \
    X(void, Uniform3f, (GLint, GLfloat, GLfloat, GLfloat)) \
    X(void, Uniform4f, (GLint, GLfloat, GLfloat, GLfloat, GLfloat)) \
    X(void, Uniform4fv, (GLint, GLsizei, const GLfloat*)) \
    X(void, UniformMatrix4fv, (GLint, GLsizei, GLboolean, const GLfloat*)) \
    X(void, DispatchCompute, (GLuint, GLuint, GLuint)) \
    X(void, MemoryBarrier, (GLbitfield)) \
    X(void, GenQueries, (GLsizei, GLuint*)) \
    X(void, BeginQuery, (GLenum, GLuint)) \
    X(void, EndQuery, (GLenum)) \
    X(void, GetQueryObjectui64v, (GLuint, GLenum, std::uint64_t*)) \
    X(void, GenTextures, (GLsizei, GLuint*)) \
    X(void, BindTexture, (GLenum, GLuint)) \
    X(void, TexStorage2D, (GLenum, GLsizei, GLenum, GLsizei, GLsizei)) \
    X(void, TexParameteri, (GLenum, GLenum, GLint)) \
    X(void, ActiveTexture, (GLenum)) \
    X(void, BindImageTexture, (GLuint, GLuint, GLint, GLboolean, GLint, GLenum, GLenum)) \
    X(void, GenFramebuffers, (GLsizei, GLuint*)) \
    X(void, BindFramebuffer, (GLenum, GLuint)) \
    X(void, FramebufferTexture2D, (GLenum, GLenum, GLenum, GLuint, GLint)) \
    X(GLenum, CheckFramebufferStatus, (GLenum)) \
    X(void, ClearBufferuiv, (GLenum, GLint, const GLuint*)) \
    X(void, MultiDrawElementsIndirect, (GLenum, GLenum, const void*, GLsizei, GLsizei)) \
    X(void, GetTexImage, (GLenum, GLint, GLenum, GLenum, void*)) \
    X(void, PixelStorei, (GLenum, GLint)) \
    X(void, Flush, (void)) \
    X(void, DeleteTextures, (GLsizei, const GLuint*)) \
    X(void, DeleteQueries, (GLsizei, const GLuint*)) \
    X(void, DeleteProgram, (GLuint)) \
    X(void, Uniform2i, (GLint, GLint, GLint)) \
    X(GLenum, GetError, (void))

struct Gl {
#define X149_DECL(ret, name, args) ret (*name) args = nullptr;
    X149_GL_FUNCTIONS(X149_DECL)
#undef X149_DECL
    // GL 4.6 core or ARB_indirect_parameters; null when the driver has neither.
    void (*MultiDrawElementsIndirectCount)(GLenum, GLenum, const void*, GLintptr, GLsizei, GLsizei) = nullptr;
};

extern Gl gl;

/// Loads every entry point. False, with the first missing name in \p error.
bool LoadGl(std::string& error);

/// Compiles and links a program from (stage, source) pairs. 0 on failure, the log in \p error.
GLuint MakeProgram(std::initializer_list<std::pair<GLenum, std::string>> stages, std::string& error);

/// The shader source with "#define ..." lines put after its #version line.
std::string WithDefines(const char* source, const std::string& defines);

inline constexpr GLenum kVendor = 0x1F00, kRenderer = 0x1F01, kMajor = 0x821B, kMinor = 0x821C;
inline constexpr GLenum kTimeElapsed = 0x88BF, kQueryResult = 0x8866;
inline constexpr GLenum kArrayBuffer = 0x8892, kElementBuffer = 0x8893, kStorageBuffer = 0x90D2;
inline constexpr GLenum kIndirectBuffer = 0x8F3F, kParameterBuffer = 0x80EE;
inline constexpr GLenum kStaticDraw = 0x88E4, kDynamicCopy = 0x88EA;
inline constexpr GLenum kFloat = 0x1406, kUnsignedInt = 0x1405, kTriangles = 0x0004;
inline constexpr GLenum kVertexShader = 0x8B31, kFragmentShader = 0x8B30, kComputeShader = 0x91B9;
inline constexpr GLenum kCompileStatus = 0x8B81, kLinkStatus = 0x8B82;
inline constexpr GLbitfield kStorageBarrier = 0x2000, kCommandBarrier = 0x40, kFetchBarrier = 0x8, kFramebufferBarrier = 0x400;
inline constexpr GLenum kTexture2D = 0x0DE1, kTexture0 = 0x84C0;
inline constexpr GLenum kR32F = 0x822E, kR32UI = 0x8236, kRGBA8 = 0x8058, kDepth32F = 0x8CAC;
inline constexpr GLenum kRed = 0x1903, kRedInteger = 0x8D94;
inline constexpr GLenum kMinFilter = 0x2801, kMagFilter = 0x2800, kWrapS = 0x2802, kWrapT = 0x2803;
inline constexpr GLenum kNearest = 0x2600, kNearestMipNearest = 0x2700, kClampToEdge = 0x812F;
inline constexpr GLenum kBaseLevel = 0x813C, kMaxLevel = 0x813D;
inline constexpr GLenum kFramebuffer = 0x8D40, kColorAttachment0 = 0x8CE0, kDepthAttachment = 0x8D00;
inline constexpr GLenum kFramebufferComplete = 0x8CD5;
inline constexpr GLbitfield kColorBit = 0x4000, kDepthBit = 0x100;
inline constexpr GLenum kDepthTest = 0x0B71, kCullFaceCap = 0x0B44, kBack = 0x0405, kCcw = 0x0901, kLess = 0x0201;
inline constexpr GLenum kColor = 0x1800;

// idea 182: the tracer's images and read-backs
inline constexpr GLenum kRG32UI = 0x823C, kRGBA32F = 0x8814, kRgInteger = 0x8228, kRgba = 0x1908;
inline constexpr GLenum kPackAlignment = 0x0D05, kWriteOnly = 0x88B9, kDynamicDraw = 0x88E8;
inline constexpr GLbitfield kImageAccessBarrier = 0x20, kTextureUpdateBarrier = 0x100, kAllBarriers = 0xFFFFFFFF;

} // namespace nosp::x149
