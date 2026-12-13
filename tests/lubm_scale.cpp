#include <triplebit.hpp>

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/resource.h>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
using Rows = std::vector<std::vector<std::string>>;

auto ns(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
}

unsigned number(std::string_view text, unsigned maximum) {
    unsigned value = 0;
    const auto result = std::from_chars(text.data(), text.data() + text.size(), value);
    if (result.ec != std::errc{} || result.ptr != text.data() + text.size() || value == 0 || value > maximum)
        throw std::invalid_argument("expected a bounded positive integer");
    return value;
}

std::uint64_t peak_rss() {
#ifdef __linux__
    // VmHWM is for the current executable, unlike ru_maxrss which can retain
    // the pre-exec high-water mark of a forked benchmark harness.
    std::ifstream status("/proc/self/status");
    for (std::string line; std::getline(status, line);) {
        if (!line.starts_with("VmHWM:")) continue;
        const auto first = line.find_first_not_of(" \t", 6);
        if (first == std::string::npos) break;
        const auto end = line.find_first_of(" \t", first);
        if (end == std::string::npos || line.find("kB", end) == std::string::npos) break;
        return number(std::string_view(line).substr(first, end - first), 1U << 30U) * std::uint64_t{1024};
    }
    throw std::runtime_error("cannot read VmHWM from /proc/self/status");
#else
    rusage usage{};
    if (getrusage(RUSAGE_SELF, &usage) != 0 || usage.ru_maxrss <= 0)
        throw std::runtime_error("cannot measure peak process RSS");
#ifdef __APPLE__
    return static_cast<std::uint64_t>(usage.ru_maxrss);
#else
    return static_cast<std::uint64_t>(usage.ru_maxrss) * 1024;
#endif
#endif
}
}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc != 6) throw std::invalid_argument("expected snapshot query mode disk-workspace-MiB samples");
        const std::string_view mode(argv[3]);
        if (mode != "eager" && mode != "disk") throw std::invalid_argument("expected eager or disk");
        const auto budget = number(argv[4], 1024) * std::size_t{1024 * 1024};
        const auto samples = number(argv[5], 2000);
        std::ifstream source(argv[2]);
        if (!source) throw std::runtime_error("cannot open query");
        const auto query = triplebit::parse_query(source);
        auto start = Clock::now();
        const auto db = mode == "disk" ? triplebit::Store::open_disk(argv[1], budget) : triplebit::Store::open(argv[1]);
        const auto open_ns = ns(start);
        std::vector<std::int64_t> elapsed;
        Rows reference;
        for (unsigned i = 0; i <= samples; ++i) {
            Rows rows;
            start = Clock::now();
            db.select(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
            const auto execution_ns = ns(start);
            std::sort(rows.begin(), rows.end());
            if (i == 0) reference = std::move(rows);  // warm-up excluded
            else {
                if (rows != reference) throw std::runtime_error("measured query changed the RDF result bag");
                elapsed.push_back(execution_ns);
            }
        }
        std::cout << "meta\t" << db.size() << '\t' << open_ns << '\t' << peak_rss() << '\n';
        for (const auto duration : elapsed) std::cout << "sample\t" << duration << '\n';
        for (const auto& row : reference) {
            std::cout << "row";
            for (const auto& term : row) std::cout << '\t' << term;
            std::cout << '\n';
        }
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
