#pragma once

#include "rdf/rdf_value.hpp"

#include <algorithm>
#include <cctype>

namespace triplebit::detail {

// Character productions in SPARQL 1.1 Query, section 19.8.
inline bool pn_base(unsigned c) {
    const auto in = [&](unsigned a, unsigned b) { return a <= c && c <= b; };
    return in('A','Z') || in('a','z') || in(0xc0,0xd6) || in(0xd8,0xf6) || in(0xf8,0x2ff) ||
           in(0x370,0x37d) || in(0x37f,0x1fff) || in(0x200c,0x200d) || in(0x2070,0x218f) ||
           in(0x2c00,0x2fef) || in(0x3001,0xd7ff) || in(0xf900,0xfdcf) || in(0xfdf0,0xfffd) ||
           in(0x10000,0xeffff);
}

inline bool name_start(unsigned c) {
    return c == '_' || (c >= '0' && c <= '9') || pn_base(c);
}

inline bool name_char(unsigned c) {
    return name_start(c) || c == 0xb7 || (0x300 <= c && c <= 0x36f) || c == 0x203f || c == 0x2040;
}

enum class NameKind { Prefix, Variable, Blank };

inline bool valid_name(std::string_view text, NameKind kind) {
    if (text.empty()) return kind == NameKind::Prefix;
    unsigned c;
    if (!next_scalar(text, c) || !(kind == NameKind::Prefix ? pn_base(c) : name_start(c))) return false;
    while (!text.empty()) {
        if (!next_scalar(text, c)) return false;
        if (name_char(c)) continue;
        if (kind == NameKind::Variable || (c != '-' && (c != '.' || text.empty()))) return false;
    }
    return true;
}

inline std::optional<std::string> local_name(std::string_view text) {
    constexpr std::string_view escapes = "_~.-!$&'()*+,;=/?#@%";
    std::string result;
    bool first = true;
    while (!text.empty()) {
        const auto original = text;
        unsigned c;
        if (!next_scalar(text, c)) return {};
        if (c == '\\') {
            if (text.empty() || escapes.find(text.front()) == escapes.npos) return {};
            result += text.front();
            text.remove_prefix(1);
        } else if (c == '%') {
            if (text.size() < 2 || !std::isxdigit(static_cast<unsigned char>(text[0])) ||
                !std::isxdigit(static_cast<unsigned char>(text[1]))) return {};
            result.append(original.substr(0, 3));
            text.remove_prefix(2);
        } else {
            const bool legal = first ? name_start(c) : name_char(c) || c == '-' || (c == '.' && !text.empty());
            if (c != ':' && !legal) return {};
            result.append(original.substr(0, original.size() - text.size()));
        }
        first = false;
    }
    return result;
}

}  // namespace triplebit::detail
