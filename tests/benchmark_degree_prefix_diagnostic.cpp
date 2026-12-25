// Candidate-only instrumentation. Timed baseline and candidate workers use
// benchmark_restart_anchor_seek.cpp with the observation hook disabled.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/recovery_test.hpp"
#include <algorithm>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
thread_local std::uint64_t reads=0, reuses=0;
void observe(triplebit::detail::RecoveryStage stage) {
    if (stage == triplebit::detail::RecoveryStage::DiskDegreeUpperRead) ++reads;
    if (stage == triplebit::detail::RecoveryStage::DiskDegreeUpperReuse) ++reuses;
}
}

int main(int argc,char** argv) {
    try {
        if (argc != 2) throw std::invalid_argument("expected snapshot path");
        const auto store=triplebit::Store::open_disk(argv[1],64*1024*1024);
        std::cout<<"READY "<<sizeof(triplebit::detail::Graph::DegreeCache)<<"\n"<<std::flush;
        std::string text;
        while (std::getline(std::cin,text)) {
            std::istringstream input(text);
            const auto query=triplebit::parse_query(input);
            if (query.form != triplebit::Query::Form::Select)
                throw std::invalid_argument("diagnostic only accepts SELECT");
            std::vector<std::vector<std::string>> rows;
            reads = reuses = 0;
            triplebit::detail::recovery_test_hook = &observe;
            store.select(query,[&](const triplebit::Store::Row& row) {
                rows.emplace_back(row.begin(),row.end());
            });
            triplebit::detail::recovery_test_hook=nullptr;
            std::sort(rows.begin(),rows.end());
            std::cout<<"OK "<<reads<<' '<<reuses<<' '<<rows.size()<<'\n';
            for (const auto& row:rows) {
                bool first=true;
                for (const auto& value:row) {
                    if (!first) std::cout<<'\t';
                    first=false;
                    std::cout<<value;
                }
                std::cout<<'\n';
            }
            std::cout<<std::flush;
        }
    } catch (const std::exception& error) {
        std::cerr<<error.what()<<'\n';
        return 1;
    }
}
