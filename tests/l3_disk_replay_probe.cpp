#include "triplebit.hpp"
#include <chrono>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>

using namespace triplebit;
using Clock = std::chrono::steady_clock;
constexpr auto budget = 4 * 1024 * 1024;
constexpr auto named = "<urn:other>";
std::string row(unsigned i) {
    return "<urn:measure:marker> <urn:measure:version> <urn:measure:v:" + std::to_string(i) + "> .\n";
}
auto ns(Clock::time_point a, Clock::time_point b) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
}
int main(int argc, char** argv) try {
    if (argc != 3) throw std::invalid_argument("dataset path, transaction count");
    const auto count = std::stoul(argv[2]);
    for (unsigned i = 1; i <= count; ++i) {
        const auto first = Clock::now();
        auto txn = DatasetStore::begin_graph_edits(argv[1], budget);
        const auto begun = Clock::now();
        const auto apply = [&](std::string_view graph, unsigned version, Store::Edit edit){
            std::istringstream input(row(version));
            txn.apply(graph, input, edit);
        };
        for (const auto* graph : {"", named}) apply(graph, i - 1, Store::Edit::Delete);
        for (const auto* graph : {"", named}) apply(graph, i, Store::Edit::Insert);
        const auto prepared = Clock::now();
        const auto ack = txn.commit();
        const auto done = Clock::now();
        if (ack.inserted != 2 || ack.deleted != 2) throw std::runtime_error("incorrect acknowledged edit count");
        std::cout << i << ',' << ns(first,begun) << ',' << ns(begun,prepared)
                  << ',' << ns(prepared,done) << ',' << ns(first,done) << '\n';
    }
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
