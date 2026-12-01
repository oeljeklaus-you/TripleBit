#pragma once

#include <algorithm>
#include <optional>
#include <string>
#include <string_view>

namespace triplebit::detail {

inline std::string_view iri_scheme(std::string_view iri) {
    const auto end = iri.find(':');
    if (end == std::string_view::npos || end == 0) return {};
    const auto letter = [](char ch) { return (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z'); };
    const auto scheme = iri.substr(0, end);
    if (!letter(scheme.front()) || !std::all_of(scheme.begin() + 1, scheme.end(), [&](char ch) {
            return letter(ch) || (ch >= '0' && ch <= '9') || ch == '+' || ch == '-' || ch == '.';
        })) return {};
    return scheme;
}

struct IriReference {
    std::string_view scheme, path;
    std::optional<std::string_view> authority, query, fragment;

    explicit IriReference(std::string_view iri) : scheme(iri_scheme(iri)) {
        if (!scheme.empty()) iri.remove_prefix(scheme.size() + 1);
        if (const auto at = iri.find('#'); at != std::string_view::npos) {
            fragment = iri.substr(at + 1);
            iri = iri.substr(0, at);
        }
        if (const auto at = iri.find('?'); at != std::string_view::npos) {
            query = iri.substr(at + 1);
            iri = iri.substr(0, at);
        }
        if (iri.starts_with("//")) {
            iri.remove_prefix(2);
            const auto end = iri.find('/');
            authority = iri.substr(0, end);
            iri.remove_prefix(authority->size());
        }
        path = iri;
    }
};

// RFC 3986 section 5.2.4. Work on path segments only; escaped dots,
// the query and the fragment are left intact.
inline std::string remove_dot_segments(std::string_view path) {
    std::string output;
    while (!path.empty()) {
        if (path.starts_with("../")) path.remove_prefix(3);
        else if (path.starts_with("./")) path.remove_prefix(2);
        else if (path.starts_with("/./")) path.remove_prefix(2);
        else if (path == "/.") path = "/";
        else if (path.starts_with("/../") || path == "/..") {
            if (const auto last = output.rfind('/'); last != std::string::npos) output.resize(last);
            else output.clear();
            path = path == "/.." ? std::string_view("/") : path.substr(3);
        } else if (path == "." || path == "..") {
            break;
        } else {
            const auto segment = path.substr(0, path.find('/', path.starts_with('/') ? 1 : 0));
            output += segment;
            path.remove_prefix(segment.size());
        }
    }
    return output;
}

inline std::string resolve_relative_iri(std::string_view base, std::string_view reference) {
    const IriReference source(base), relative(reference);
    if (!relative.scheme.empty()) return std::string(reference);
    const auto authority = relative.authority ? relative.authority : source.authority;
    auto query = relative.query;
    std::string path;
    if (relative.authority || relative.path.starts_with('/')) {
        path = remove_dot_segments(relative.path);
    } else if (relative.path.empty()) {
        path = source.path;
        if (!query) query = source.query;
    } else {
        std::string merged;
        if (source.authority && source.path.empty()) merged = '/';
        else if (const auto slash = source.path.rfind('/'); slash != std::string_view::npos) {
            merged = source.path.substr(0, slash + 1);
        }
        merged += relative.path;
        path = remove_dot_segments(merged);
    }
    std::string result(source.scheme);
    result += ':';
    if (authority) { result += "//"; result += *authority; }
    result += path;
    if (query) { result += '?'; result += *query; }
    if (relative.fragment) { result += '#'; result += *relative.fragment; }
    return result;
}

}  // namespace triplebit::detail
