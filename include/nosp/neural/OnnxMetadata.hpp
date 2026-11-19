#pragma once

// Reading one `nosp.*` metadata stamp from ONNX bytes without ONNX Runtime
// (dataset-fingerprint-chain). Shared by the training replay example and the
// runtime replay runner.

#include <cstddef>
#include <fstream>
#include <iterator>
#include <string>

namespace nosp::neural {

/// A minimal, documented protobuf field scan for ONNX `metadata_props`:
/// ModelProto.metadata_props is field 14, each entry a StringStringEntryProto
/// with key = field 1 (tag 0x0A) and value = field 2 (tag 0x12), both
/// length-delimited. Returns the value of `key`, or "" when absent. Values
/// shorter than 128 bytes only (a sha256 hex stamp is 64).
[[nodiscard]] inline std::string ReadOnnxMetadataStamp(const std::string& bytes, const std::string& key) {
    std::size_t pos = bytes.find(key);
    while (pos != std::string::npos) {
        const std::size_t afterKey = pos + key.size();
        if (afterKey + 2 <= bytes.size() && static_cast<unsigned char>(bytes[afterKey]) == 0x12) {
            const unsigned char length = static_cast<unsigned char>(bytes[afterKey + 1]);
            const std::size_t valueStart = afterKey + 2;
            if (length < 0x80 && valueStart + length <= bytes.size()) return bytes.substr(valueStart, length);
        }
        pos = bytes.find(key, pos + 1);
    }
    return {};
}

/// Cheap "is this an ONNX ModelProto at all" check, without ONNX Runtime: a
/// serialized ModelProto starts with field 1 `ir_version` (varint, tag 0x08),
/// which every exporter writes first. Separates "not a model / not loadable"
/// from "a model without a stamp" (RuntimeReplay exit 2 vs 4). Heuristic only;
/// the session load remains the real validation.
[[nodiscard]] inline bool LooksLikeOnnxModelFile(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    char first = 0;
    return static_cast<bool>(in) && in.get(first) && static_cast<unsigned char>(first) == 0x08;
}

/// The same for a file; "" when the file cannot be read or has no such key.
[[nodiscard]] inline std::string ReadOnnxMetadataStampFromFile(const std::string& path, const std::string& key) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return {};
    const std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    return ReadOnnxMetadataStamp(bytes, key);
}

} // namespace nosp::neural
