#include "triplebit.hpp"

#include <charconv>
#include <chrono>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>

namespace {

using Clock = std::chrono::steady_clock;

double elapsed(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc != 3 && argc != 4) {
            std::cerr << "Usage: triplebit_bench <triples.nt> <new-snapshot.tb> [threads]\n";
            return 2;
        }
        std::size_t threads = 1;
        if (argc == 4) {
            const std::string_view value = argv[3];
            const auto end = value.data() + value.size();
            const auto parsed = std::from_chars(value.data(), end, threads);
            if (parsed.ec != std::errc{} || parsed.ptr != end ||
                threads == 0 || threads > triplebit::Store::max_query_workers) {
                throw std::invalid_argument("thread count must be in 1..64");
            }
        }
        const std::filesystem::path path(argv[2]);
        if (std::filesystem::exists(path)) throw std::runtime_error("snapshot output already exists");
        std::ifstream input(argv[1]);
        if (!input) throw std::runtime_error("cannot open benchmark input");
        {
            auto start = Clock::now();
            const auto store = triplebit::Store::build(input);
            std::cout << "triples " << store.size() << '\n'
                      << "build_s " << elapsed(start) << '\n';
            start = Clock::now();
            store.save(path);
            std::cout << "save_s " << elapsed(start) << '\n'
                      << "snapshot_bytes " << std::filesystem::file_size(path) << '\n';
        }
        auto start = Clock::now();
        const auto store = triplebit::Store::open(path);
        std::cout << "open_s " << elapsed(start) << '\n'
                  << "query_threads " << threads << '\n';

        constexpr int repetitions = 5;
        const std::pair<std::string_view, std::string_view> workloads[]{
            {"scan", "SELECT * { ?s ?p ?o }"},
            {"point", "SELECT * { <u500> <p> <v500> }"},
            {"star", "SELECT * { ?u <p> ?v . ?u <q> ?w }"},
            {"chain", "SELECT * { ?u <p> ?v . ?v <r> ?w }"},
            {"cycle", "SELECT * { ?u <p> ?v . ?v <r> ?w . ?w <s> ?u }"},
        };
        for (const auto& [name, query_text] : workloads) {
            std::istringstream query_input{std::string(query_text)};
            const auto query = triplebit::parse_query(query_input);
            std::uint64_t expected = 0;
            store.select(query, [&](const auto&) { ++expected; });
            const auto profile = store.profile(query, [](const auto&) {}, threads);
            if (profile.output_rows != expected) throw std::runtime_error("parallel row count differs from serial");
            start = Clock::now();
            for (int run = 0; run < repetitions; ++run) {
                std::uint64_t rows = 0;
                store.select_parallel(query, [&](const auto&) { ++rows; }, threads);
                if (rows != expected) throw std::runtime_error("unstable row count");
            }
            std::cout << name << "_rows " << expected << '\n'
                      << name << "_workers " << profile.workers << '\n'
                      << name << "_mean_s " << elapsed(start) / repetitions << '\n';
        }
    } catch (const std::exception& error) {
        std::cerr << "triplebit_bench: " << error.what() << '\n';
        return 1;
    }
}
