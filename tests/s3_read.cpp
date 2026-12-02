#include <triplebit.hpp>

#include <chrono>
#include <fstream>
#include <iostream>
#include <sstream>

int main(int argc, char** argv) {
    try {
        if (argc != 4) throw std::invalid_argument("expected snapshot, query and sample count");
        std::ifstream input(argv[2]);
        if (!input) throw std::runtime_error("cannot read query");
        std::ostringstream buffer;
        buffer << input.rdbuf();
        const auto text = buffer.str();
        const auto db = triplebit::Store::open_disk(argv[1], 64 * 1024 * 1024);
        const int samples = std::stoi(argv[3]);
        for (int i = 0; i < samples; ++i) {
            const auto start = std::chrono::steady_clock::now();
            std::istringstream source(text);
            const auto query = triplebit::parse_query(source);
            std::vector<std::string> iris;
            db.select(query, [&](const auto& row) { iris.emplace_back(row.at(0)); });
            const auto elapsed = std::chrono::steady_clock::now() - start;
            std::cout << std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed).count();
            for (const auto& iri : iris) std::cout << '\t' << iri;
            std::cout << '\n';
        }
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
