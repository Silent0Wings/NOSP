#include "Common.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <limits>
#include <sstream>

namespace nosp::tools::svm_surface {

Args::Args(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a.rfind("--", 0) != 0) {
            kv_["_positional" + std::to_string(i)] = a;
            continue;
        }
        a = a.substr(2);
        if (i + 1 < argc && std::string(argv[i + 1]).rfind("--", 0) != 0) {
            kv_[a] = argv[++i];
        } else {
            kv_[a] = "1";
        }
    }
}

bool Args::Has(const std::string& key) const {
    used_[key] = true;
    return kv_.count(key) != 0;
}

std::string Args::Str(const std::string& key, const std::string& def) const {
    used_[key] = true;
    const auto it = kv_.find(key);
    return it == kv_.end() ? def : it->second;
}

long long Args::Int(const std::string& key, long long def) const {
    const std::string s = Str(key);
    return s.empty() ? def : std::stoll(s);
}

double Args::Num(const std::string& key, double def) const {
    const std::string s = Str(key);
    return s.empty() ? def : std::stod(s);
}

std::vector<std::string> Args::Unused() const {
    std::vector<std::string> out;
    for (const auto& [k, v] : kv_) {
        if (!used_.count(k)) out.push_back(k);
    }
    return out;
}

double Percentile(std::vector<double> v, double q) {
    if (v.empty()) return std::numeric_limits<double>::quiet_NaN();
    std::sort(v.begin(), v.end());
    const double pos = std::clamp(q, 0.0, 1.0) * double(v.size() - 1);
    const auto lo = static_cast<std::size_t>(std::floor(pos));
    const std::size_t hi = std::min(lo + 1, v.size() - 1);
    const double t = pos - double(lo);
    return v[lo] * (1.0 - t) + v[hi] * t;
}

double Median(const std::vector<double>& v) { return Percentile(v, 0.5); }

namespace {

std::string Quote(const std::string& s) {
    std::string o = "\"";
    for (const char c : s) {
        if (c == '"' || c == '\\') {
            o += '\\';
            o += c;
        } else if (c == '\n') {
            o += "\\n";
        } else {
            o += c;
        }
    }
    return o + "\"";
}

} // namespace

JsonObject& JsonObject::Num(const std::string& k, double v) {
    if (!std::isfinite(v)) {
        items_.push_back({ k, "null" });
        return *this;
    }
    char buf[64];
    std::snprintf(buf, sizeof(buf), "%.9g", v);
    items_.push_back({ k, buf });
    return *this;
}

JsonObject& JsonObject::Int(const std::string& k, long long v) {
    items_.push_back({ k, std::to_string(v) });
    return *this;
}

JsonObject& JsonObject::Str(const std::string& k, const std::string& v) {
    items_.push_back({ k, Quote(v) });
    return *this;
}

JsonObject& JsonObject::Bool(const std::string& k, bool v) {
    items_.push_back({ k, v ? "true" : "false" });
    return *this;
}

JsonObject& JsonObject::Raw(const std::string& k, const std::string& json) {
    items_.push_back({ k, json });
    return *this;
}

std::string JsonObject::Dump(int indent) const {
    const std::string pad(std::size_t(std::max(indent, 0)), ' ');
    std::ostringstream o;
    o << "{\n";
    for (std::size_t i = 0; i < items_.size(); ++i) {
        o << pad << Quote(items_[i].first) << ": " << items_[i].second
          << (i + 1 < items_.size() ? ",\n" : "\n");
    }
    o << "}";
    return o.str();
}

bool WriteText(const std::filesystem::path& path, const std::string& text) {
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out << text;
    return bool(out);
}

std::string PowerStatusLine() {
#ifdef _WIN32
    FILE* pipe = _popen("powershell -NoProfile -Command \"(Get-CimInstance Win32_Battery).BatteryStatus\" 2>nul", "r");
    if (!pipe) return "unknown";
    char buf[64]{};
    std::string out;
    while (std::fgets(buf, sizeof(buf), pipe)) out += buf;
    _pclose(pipe);
    while (!out.empty() && (out.back() == '\n' || out.back() == '\r' || out.back() == ' ')) out.pop_back();
    return out.empty() ? "no-battery" : "BatteryStatus=" + out;
#else
    return "unknown";
#endif
}

} // namespace nosp::tools::svm_surface
