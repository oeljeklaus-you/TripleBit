// Optional paired benchmark worker. Builds one resident or bounded disk
// Dataset, then measures the public path operation, not parse/startup/output.
// Build the same source twice for timing; only the candidate diagnostic build
// enables the private observation hooks.
#include <triplebit.hpp>
#ifdef TB_PATH_DIAGNOSTIC
#include "query/path_test.hpp"
#endif
#include <chrono>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {
#ifdef TB_PATH_DIAGNOSTIC
thread_local std::uint64_t reads=0,reuses=0,witnesses=0;
void observe(triplebit::detail::PathStage stage) {
    using Stage=triplebit::detail::PathStage;
    if (stage==Stage::TermRead) ++reads;
    if (stage==Stage::TermReuse) ++reuses;
    if (stage==Stage::WitnessRead) ++witnesses;
}
#endif
const char* direction(triplebit::EdgeDirection value) {
    return value==triplebit::EdgeDirection::In ? "in" : "out";
}
}

int main(int argc,char** argv) {
    try {
        using namespace triplebit;
        if (argc!=3) throw std::invalid_argument("expected snapshot, resident|disk");
        const std::string mode=argv[2];
        if (mode!="resident" && mode!="disk") throw std::invalid_argument("invalid mode");
        Dataset dataset(mode=="resident" ? Store::open(argv[1]) : Store::open_disk(argv[1],64*1024*1024));
        std::cout<<"READY\n"<<std::flush;
        std::string line;
        while (std::getline(std::cin,line)) {
            std::istringstream input(line);
            std::string source,target,dir,predicate,extra;
            ShortestPathOptions opts;
            if (!(input>>source>>target>>dir>>predicate>>opts.max_hops>>opts.traversal.max_edges) || input>>extra)
                throw std::invalid_argument("invalid synthetic path request");
            if (dir=="out") opts.traversal.direction=EdgeDirection::Out;
            else if (dir=="in") opts.traversal.direction=EdgeDirection::In;
            else if (dir=="both") opts.traversal.direction=EdgeDirection::Both;
            else throw std::invalid_argument("invalid direction");
            if (predicate=="p") opts.traversal.predicate="<urn:p>";
            else if (predicate=="pq") opts.traversal.predicates={"<urn:q>","<urn:p>"};
            else if (predicate!="*") throw std::invalid_argument("invalid predicate subset");
#ifdef TB_PATH_DIAGNOSTIC
            reads=reuses=witnesses=0;
            detail::path_test_hook=&observe;
#endif
            const auto begin=std::chrono::steady_clock::now();
            const auto result=dataset.shortest_path(source,target,opts);
            const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(
                std::chrono::steady_clock::now()-begin).count();
#ifdef TB_PATH_DIAGNOSTIC
            detail::path_test_hook=nullptr;
#endif
            std::cout<<"OK "<<elapsed<<' '<<static_cast<unsigned>(result.status)<<' '
                     <<result.examined_edges<<' '<<result.edges.size();
#ifdef TB_PATH_DIAGNOSTIC
            std::cout<<' '<<reads<<' '<<reuses<<' '<<witnesses<<'\n';
#else
            std::cout<<" 0 0 0\n";
#endif
            for (const auto& edge:result.edges)
                std::cout<<edge.graph<<'\t'<<edge.subject<<'\t'<<edge.predicate<<'\t'
                         <<edge.object<<'\t'<<edge.neighbor<<'\t'<<direction(edge.direction)<<'\n';
            std::cout<<std::flush;
        }
    } catch (const std::exception& error) {
        std::cerr<<error.what()<<'\n';
        return 1;
    }
}
