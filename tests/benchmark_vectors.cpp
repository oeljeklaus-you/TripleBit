#include <triplebit_search.hpp>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>

namespace {
using Clock = std::chrono::steady_clock;
double micros(Clock::time_point begin) {
    return std::chrono::duration<double, std::micro>(Clock::now() - begin).count();
}
double p95(std::vector<double> observations) {
    std::sort(observations.begin(), observations.end());
    return observations[(observations.size() * 95 + 99) / 100 - 1];
}
}

int main() {
    try {
        constexpr std::size_t count = 4096, width = 16, centers = 32, probes = 160, k = 10;
        std::mt19937 random(20261202);
        // Derive samples directly from standardized mt19937 outputs, including held-out queries.
        const auto noise = [&] { return 2.0F * static_cast<float>(random() >> 8) / 16777216.0F - 1.0F; };
        std::vector<std::vector<float>> means(centers, std::vector<float>(width));
        for (auto& mean : means) for (auto& x : mean) x = noise();
        const auto vector = [&](std::size_t id, bool independent) {
            auto result = means[id % centers];
            for (auto& x : result) x = independent ? noise() : x + 0.25F * noise();
            return result;
        };
        std::ostringstream data;
        data << std::setprecision(9);
        for (std::size_t i = 0; i < count; ++i) {
            data << "<doc" << i << "> <v> \"[";
            const auto components = vector(i, false);
            for (std::size_t j = 0; j < width; ++j) {
                if (j) data << ',';
                data << components[j];
            }
            data << "]\"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .\n";
        }
        std::istringstream source(data.str());
        const auto store = triplebit::Store::build(source);
        const auto before = Clock::now();
        const triplebit::VectorIndex index(store, "<v>");
        std::cout << "vector_matrix_build_ms " << micros(before) / 1000 << '\n';
        std::vector<std::vector<float>> queries;
        std::vector<std::set<std::string>> expected;
        std::vector<double> exact_times;
        for (std::size_t i = 0; i < probes; ++i) {
            queries.push_back(vector(i, i % 5 == 0));
            const auto start = Clock::now();
            const auto exact = index.nearest(queries.back(), k);
            exact_times.push_back(micros(start));
            if (exact.hits.size() != k || exact.examined != count) throw std::runtime_error("incorrect exact baseline");
            auto& hits = expected.emplace_back();
            for (const auto& hit : exact.hits) hits.insert(hit.resource);
        }
        const auto first = Clock::now();
        index.nearest_approximate(queries.front(), k, 64);
        std::cout << "first_approximate_ms " << micros(first) / 1000 << "\nexact_p95_us " << p95(exact_times)
                  << "\ncandidates\trecall_at_10\tp95_us\n";
        double previous = 0;
        for (std::size_t budget : {16, 64, 256, 1024, 4096}) {
            std::size_t matches = 0;
            std::vector<double> times;
            for (std::size_t i = 0; i < probes; ++i) {
                const auto start = Clock::now();
                const auto found = index.nearest_approximate(queries[i], k, budget);
                times.push_back(micros(start));
                if (found.examined != budget || found.hits.size() != k) throw std::runtime_error("candidate budget mismatch");
                for (const auto& hit : found.hits) matches += expected[i].contains(hit.resource);
            }
            const double recall = static_cast<double>(matches) / (probes * k);
            if (recall < previous || (budget == count && matches != probes * k) || (budget == 1024 && recall < 0.90))
                throw std::runtime_error("recall regression");
            previous = recall;
            std::cout << budget << '\t' << recall << '\t' << p95(times) << '\n';
        }
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
