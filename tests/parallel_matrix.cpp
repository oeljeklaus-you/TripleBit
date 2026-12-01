#include <triplebit.hpp>

#include <algorithm>
#include <chrono>
#include <fstream>
#include <future>
#include <iostream>
#include <latch>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using Clock = std::chrono::steady_clock;
struct Sample {
    std::uint64_t latency;
    std::size_t workers, workspace;
};

std::vector<std::string> read_expected(const char* path) {
    std::ifstream file(path);
    if (!file) throw std::runtime_error("cannot read expected rows");
    std::vector<std::string> rows;
    for (std::string row; std::getline(file, row);) rows.push_back(std::move(row));
    std::sort(rows.begin(), rows.end());
    return rows;
}
}

int main(int argc, char** argv) {
    try {
        if (argc != 8) throw std::invalid_argument("expected snapshot query expected workers clients repetitions memory_MiB");
        const auto workers = std::stoul(argv[4]), clients = std::stoul(argv[5]), repetitions = std::stoul(argv[6]);
        const auto budget = std::stoul(argv[7]) * 1024 * 1024;
        if (!clients || clients > 64 || !repetitions) throw std::invalid_argument("invalid benchmark dimensions");
        const auto store = budget ? triplebit::Store::open_disk(argv[1], budget) : triplebit::Store::open(argv[1]);
        std::ifstream input(argv[2]);
        const auto query = triplebit::parse_query(input);
        const auto expected = read_expected(argv[3]);
        const auto sample = [&] {
            std::vector<std::string> rows;
            const auto profile = store.profile(query, [&](const auto& row) {
                auto& line = rows.emplace_back();
                for (std::size_t col = 0; col < row.size(); ++col) {
                    if (col) line += '\t';
                    line += row[col];
                }
            }, workers);
            std::sort(rows.begin(), rows.end());
            if (rows != expected) throw std::runtime_error("query returned a different multiset");
            if (!profile.workers || profile.workers > workers) throw std::runtime_error("invalid admission count");
            if (budget && (profile.workers != 1 || profile.algebra.peak_workspace_bytes > budget))
                throw std::runtime_error("bounded reader exceeded its resource limits");
            return Sample{profile.timing.elapsed_ns, profile.workers, profile.algebra.peak_workspace_bytes};
        };
        sample();
        std::promise<void> go;
        const auto start = go.get_future().share();
        std::latch ready(clients);
        std::vector<std::future<std::vector<Sample>>> tasks;
        try {
            for (std::size_t i = 0; i < clients; ++i) {
                tasks.push_back(std::async(std::launch::async, [&] {
                    ready.count_down();
                    start.wait();
                    std::vector<Sample> samples;
                    for (std::size_t j = 0; j < repetitions; ++j) samples.push_back(sample());
                    return samples;
                }));
            }
        } catch (...) {
            go.set_value();
            throw;
        }
        ready.wait();
        const auto begin = Clock::now();
        go.set_value();
        std::vector<std::uint64_t> latency;
        std::size_t minimum = workers, maximum = 0, peak = 0;
        for (auto& task : tasks) {
            for (const auto& observation : task.get()) {
                latency.push_back(observation.latency);
                minimum = std::min(minimum, observation.workers);
                maximum = std::max(maximum, observation.workers);
                peak = std::max(peak, observation.workspace);
            }
        }
        const auto seconds = std::chrono::duration<double>(Clock::now() - begin).count();
        std::sort(latency.begin(), latency.end());
        const auto p95 = latency[(latency.size() * 95 + 99) / 100 - 1];
        std::cout << minimum << '\t' << maximum << '\t' << peak << '\t' << latency.size() / seconds
                  << '\t' << p95 / 1e6 << '\n';
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
