// Optional benchmark worker: query directly against one resident or pinned
// bounded Store. Input is one single-line SELECT/ASK per request. Parsing and
// presentation are outside the measured engine+consumer interval.
#include <triplebit.hpp>
#include <algorithm>
#include <chrono>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

int main(int argc, char** argv) {
    try {
        if (argc != 4) throw std::invalid_argument("expected snapshot, resident|disk, timing|diagnostic");
        const std::string mode = argv[2], measurement = argv[3];
        if ((mode != "resident" && mode != "disk") ||
            (measurement != "timing" && measurement != "diagnostic")) throw std::invalid_argument("invalid mode");
        const auto store = mode == "resident" ? triplebit::Store::open(argv[1]) :
            triplebit::Store::open_disk(argv[1], 64 * 1024 * 1024);
        std::cout << "READY\n" << std::flush;
        std::string text;
        while (std::getline(std::cin,text)) {
            std::istringstream input(text);
            const auto query = triplebit::parse_query(input);
            const bool ask = query.form == triplebit::Query::Form::Ask;
            if (!ask && query.form != triplebit::Query::Form::Select)
                throw std::invalid_argument("benchmark only accepts SELECT and ASK");
            std::vector<std::vector<std::string>> rows;
            const auto collect = [&](const triplebit::Store::Row& row) {
                if (!ask) rows.emplace_back(row.begin(),row.end());
            };
            bool matched = false;
            std::uint64_t decoded = 0, disk_reads = 0;
            const auto begin = std::chrono::steady_clock::now();
            if (measurement == "diagnostic") {
                const auto profile = store.profile_runtime(query,collect);
                matched = profile.output_rows != 0;
                for (const auto& pattern : profile.patterns) {
                    for (const auto* scan : {&pattern.probe,&pattern.reduction,&pattern.merge,&pattern.parallel}) {
                        decoded += scan->decoded_bytes;
                        disk_reads += scan->disk_reads;
                    }
                }
            } else if (ask) matched = store.ask(query);
            else store.select(query,collect);
            const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
                std::chrono::steady_clock::now() - begin).count();
            if (ask) rows.push_back({matched ? "true" : "false"});
            std::sort(rows.begin(),rows.end());
            std::cout << "OK " << elapsed << ' ' << decoded << ' ' << disk_reads << ' ' << rows.size() << '\n';
            for (const auto& row : rows) {
                bool first = true;
                for (const auto& value : row) {
                    if (!first) std::cout << '\t';
                    first = false;
                    std::cout << value;
                }
                std::cout << '\n';
            }
            std::cout << std::flush;
        }
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
