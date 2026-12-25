#include <triplebit.hpp>

#include <algorithm>
#include <chrono>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using Rows = std::vector<std::vector<std::string>>;
using Clock = std::chrono::steady_clock;
triplebit::Query parse(const std::string& text) {
    std::istringstream input(text);
    return triplebit::parse_query(input);
}
std::string integer(std::uint64_t n) {
    return "\"" + std::to_string(n) + "\"^^<http://www.w3.org/2001/XMLSchema#integer>";
}
struct Case {
    std::string name, query;
    Rows expected;
};
}

int main(int argc, char** argv) try {
    if (argc != 3) throw std::invalid_argument("usage: triplebit_eager_count_bench <rows> <repetitions>");
    const auto rows = std::stoull(argv[1]), repetitions = std::stoull(argv[2]);
    if (rows == 0 || rows > 10000000 || rows % 64 || repetitions < 20 || repetitions > 1000)
        throw std::invalid_argument("rows must be positive multiples of 64 (max 10M), repetitions 20..1000");
    const auto store = [&] {
        std::ostringstream nt;
        for (std::uint64_t i = 0; i < rows / 2; ++i) {
            const auto p = i % 32;
            nt << "<urn:hub> <urn:p" << p << "> <urn:o" << i << "> .\n";
            nt << "<urn:s" << i << "> <urn:p" << p << "> <urn:target> .\n";
        }
        std::istringstream input(nt.str());
        return triplebit::Store::build(input);
    }();
    if (store.size() != rows) throw std::runtime_error("fixture size mismatch");
    Rows grouped, endpoint_grouped;
    for (unsigned p = 0; p < 32; ++p) {
        const auto predicate = "<urn:p" + std::to_string(p) + ">";
        grouped.push_back({predicate, integer(rows / 32)});
        endpoint_grouped.push_back({predicate, integer(rows / 64)});
    }
    // ORDER BY compares the IRI contents, not rendered angle brackets.
    const auto iri_precedes = [](const auto& a, const auto& b) {
        const auto iri = [](const std::string& term) {
            return std::string_view(term).substr(1, term.size() - 2);
        };
        return iri(a.front()) < iri(b.front());
    };
    std::sort(grouped.begin(), grouped.end(), iri_precedes);
    std::sort(endpoint_grouped.begin(), endpoint_grouped.end(), iri_precedes);
    const std::vector<Case> cases{
        {"global", "SELECT (COUNT(*) AS ?n) { ?s ?p ?o }", {{integer(rows)}}},
        {"predicate", "SELECT (COUNT(*) AS ?n) { ?s <urn:p1> ?o }", {{integer(rows / 32)}}},
        {"subject", "SELECT (COUNT(*) AS ?n) { <urn:hub> ?p ?o }", {{integer(rows / 2)}}},
        {"object-predicate", "SELECT (COUNT(*) AS ?n) { ?s <urn:p1> <urn:target> }", {{integer(rows / 64)}}},
        {"predicate-group", "SELECT ?p (COUNT(*) AS ?n) { ?s ?p ?o } GROUP BY ?p ORDER BY ?p", grouped},
        {"subject-predicate-group", "SELECT ?p (COUNT(*) AS ?n) { <urn:hub> ?p ?o } GROUP BY ?p ORDER BY ?p", endpoint_grouped},
        {"repeated-control", "SELECT (COUNT(*) AS ?n) { ?s ?p ?s }", {{integer(0)}}},
    };
    // Qualify every case before emitting any timing samples.
    for (const auto& item : cases) {
        Rows result;
        store.select_parallel(parse(item.query), [&](const auto& row) { result.emplace_back(row.begin(), row.end()); }, 1);
        if (result != item.expected) throw std::runtime_error("incorrect ordered preflight result for " + item.name);
    }
    std::cerr << "All " << cases.size() << " ordered preflight results match analytic expectations\n";
    std::cout << "query\trows\trepetitions\tp50_ns\tp95_ns\tmetadata_count\tdecoded_rows\n";
    for (const auto& item : cases) {
        const auto query = parse(item.query);
        const auto run = [&] {
            Rows result;
            const auto start = Clock::now();
            store.select_parallel(query, [&](const auto& row) { result.emplace_back(row.begin(), row.end()); }, 1);
            const auto us = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
            if (result != item.expected) throw std::runtime_error("incorrect ordered result for " + item.name);
            return us;
        };
        for (unsigned warmup = 0; warmup < 3; ++warmup) run();
        std::vector<long long> times;
        for (std::uint64_t i = 0; i < repetitions; ++i) times.push_back(run());
        std::sort(times.begin(), times.end());
        const auto profile = store.profile(query, [](const auto&) {});
        const auto metadata = std::find(profile.plan.operators.begin(), profile.plan.operators.end(), "eager-index-count")
            != profile.plan.operators.end();
        const auto quantile = [&](unsigned percent) {
            return times.at((times.size() * percent + 99) / 100 - 1);
        };
        std::cout << item.name << '\t' << rows << '\t' << repetitions << '\t'
                  << quantile(50) << '\t' << quantile(95) << '\t' << metadata << '\t'
                  << profile.algebra.scans.rows << '\n';
    }
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
