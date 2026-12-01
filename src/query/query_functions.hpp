#pragma once

#include "algebra.hpp"
#include "rdf/rdf_value.hpp"

#include <chrono>
#include <cstdio>
#include <ctime>
#include <limits>
#include <random>
#include <stdexcept>

namespace triplebit::detail {

inline std::random_device& function_random() {
    static thread_local std::random_device random;
    return random;
}

inline std::string uuid_v4() {
    constexpr char hex[] = "0123456789abcdef";
    std::array<unsigned char, 16> bytes;
    std::uniform_int_distribution<std::uint32_t> word;
    for (std::size_t i = 0; i < bytes.size(); i += 4) {
        const auto value = word(function_random());
        for (unsigned j = 0; j < 4; ++j) bytes[i + j] = static_cast<unsigned char>(value >> (8 * j));
    }
    bytes[6] = static_cast<unsigned char>((bytes[6] & 15) | 64);
    bytes[8] = static_cast<unsigned char>((bytes[8] & 63) | 128);
    std::string result;
    result.reserve(36);
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        if (i == 4 || i == 6 || i == 8 || i == 10) result += '-';
        result += hex[bytes[i] >> 4];
        result += hex[bytes[i] & 15];
    }
    return result;
}

// Nested algebra subqueries share the enclosing evaluation. A public query
// started in a result callback installs its own context until it returns.
class QueryFunctions {
public:
    QueryFunctions(const Graph& graph, std::span<const NamedGraphView> named)
        : graph_(graph), named_(named), previous_(active_) { active_ = this; }
    ~QueryFunctions() { active_ = previous_; }
    QueryFunctions(const QueryFunctions&) = delete;
    QueryFunctions& operator=(const QueryFunctions&) = delete;

    static QueryFunctions& current() { return *active_; }

    Text now(std::pmr::memory_resource* memory) const {
        using namespace std::chrono;
        const auto second = floor<seconds>(start_);
        const auto time = system_clock::to_time_t(second);
        std::tm utc{};
        if (!::gmtime_r(&time, &utc)) throw std::runtime_error("cannot read current UTC date");
        char text[48];
        const auto micros = duration_cast<microseconds>(start_ - second).count();
        const auto count = std::snprintf(text, sizeof(text), "%04d-%02d-%02dT%02d:%02d:%02d.%06ldZ",
            utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec,
            static_cast<long>(micros));
        if (count <= 0 || static_cast<std::size_t>(count) >= sizeof(text)) throw std::runtime_error("invalid UTC date");
        return literal(text, "dateTime", memory);
    }

    Text blank(std::uint64_t& scope, std::string_view key, std::pmr::memory_resource* memory) {
        if (prefix_.empty()) prefix_ = "_:bn" + uuid_v4() + "_";
        if (!scope) {
            if (sequence_ == std::numeric_limits<std::uint64_t>::max()) throw std::length_error("blank scope exhausted");
            scope = ++sequence_;
        }
        Text term(prefix_, memory);
        term += std::to_string(scope);
        term += '_';
        constexpr char hex[] = "0123456789abcdef";
        for (unsigned char c : key) { term += hex[c >> 4]; term += hex[c & 15]; }
        const auto exists = [&] {
            if (graph_.lookup(term)) return true;
            for (const auto& named : named_) if (named.graph->lookup(term)) return true;
            return false;
        };
        while (exists()) term += '_';
        return term;
    }

private:
    inline static thread_local QueryFunctions* active_ = nullptr;
    const Graph& graph_;
    std::span<const NamedGraphView> named_;
    std::chrono::system_clock::time_point start_ = std::chrono::system_clock::now();
    std::uint64_t sequence_ = 0;
    std::string prefix_;
    QueryFunctions* previous_;
};

}  // namespace triplebit::detail
