#pragma once

// FileUtil — the one file-reading helper every example model shares.
//
// Hoisted (audit_20261006-182259, B1) after HeadroomAuditModel.cpp called a
// `ReadTextFile` that existed only file-locally in TrainingReplayModel.cpp and
// so never compiled.

#include <fstream>
#include <sstream>
#include <string>

namespace nosp::render::example {

/// Read a whole file byte-for-byte (binary mode: no newline translation).
/// Returns false when the file cannot be opened or a read error occurs.
[[nodiscard]] inline bool ReadTextFile(const std::string& path, std::string& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in.is_open()) return false;
    std::ostringstream buffer;
    buffer << in.rdbuf();
    if (in.bad()) return false;
    out = buffer.str();
    return true;
}

/// Remove every '\r'. Tools in this repo write text files through text-mode
/// std::ofstream, which yields CRLF on Windows and LF elsewhere; comparing a
/// file against an in-memory "\n" rendering must ignore that difference
/// (audit_20261006-182259, B3), and nothing else.
[[nodiscard]] inline std::string StripCarriageReturns(std::string text) {
    std::string out;
    out.reserve(text.size());
    for (char c : text) {
        if (c != '\r') out.push_back(c);
    }
    return out;
}

} // namespace nosp::render::example
