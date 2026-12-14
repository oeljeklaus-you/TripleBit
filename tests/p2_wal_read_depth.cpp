#include <triplebit.hpp>
#include <chrono>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
using namespace triplebit;
using Clock = std::chrono::steady_clock;
constexpr const char* hot="<urn:mix:hot>";
constexpr std::size_t workspace=64*1024*1024;
auto parse(const char* s) {
    std::istringstream stream(s);
    return parse_query(stream);
}
int main(int argc,char**argv) {
    if (argc != 5) {
        std::cerr << "usage: wal-read-depth <catalog> <version> <normal|graph|protocol> <samples>\n";
        return 2;
    }
    const std::filesystem::path path(argv[1]);
    const std::string version(argv[2]), mode(argv[3]);
    const auto n = std::stoi(argv[4]);
    if (n < 1 || n > 1000 || (mode != "normal" && mode != "graph" && mode != "protocol")) return 2;
    const auto point=parse("SELECT ?v { GRAPH <urn:mix:hot> { <urn:mix:point:7> <urn:mix:value> ?v } }");
    const auto join=parse("SELECT ?v ?label { GRAPH <urn:mix:hot> { <urn:mix:point:7> <urn:mix:group> ?g . ?g <urn:mix:label> ?label . <urn:mix:point:7> <urn:mix:value> ?v } }");
    const auto run = [&](const Query& q, bool is_join, int round) {
        const auto start=Clock::now();
        auto dataset = [&]() {
            if (mode == "protocol") {
                return DatasetStore::open_protocol_sources(path,{}, {hot},workspace);
            }
            if (mode == "graph") {
                auto [selected,id]=DatasetStore::open_versioned_disk_graph(path,hot,workspace,version);
                Dataset d(Store{});
                d.add_graph(hot,std::move(selected));
                if (id != version) throw std::runtime_error("unexpected pinned graph version");
                return d;
            }
            return DatasetStore::open_versioned_disk(path,workspace,version).first;
        }();
        const auto opened=Clock::now();
        std::vector<std::vector<std::string>> rows;
        dataset.select(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
        const auto done=Clock::now();
        std::vector<std::string> row{"<urn:mix:value:7>"};
        if (is_join) row.push_back("\"group\"@en");
        if (rows.size() != 1 || rows.front() != row) throw std::runtime_error("query result bag mismatch");
        if (round >= 0) {
            const auto open=std::chrono::duration_cast<std::chrono::nanoseconds>(opened-start).count();
            const auto query=std::chrono::duration_cast<std::chrono::nanoseconds>(done-opened).count();
            std::cout << (is_join?"join":"point") << "\t" << open << "\t" << query << '\n';
        }
    };
    for (int i = -6; i < n; ++i) {
        if (i % 2 == 0) {
            run(point, false, i);
            run(join, true, i);
        } else {
            run(join, true, i);
            run(point, false, i);
        }
    }
}
