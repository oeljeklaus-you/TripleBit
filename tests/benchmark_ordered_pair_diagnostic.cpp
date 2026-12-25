// Profile actual BGP scans in paired old/new workers. Only candidate build
// defines TB_ORDERED_DIAGNOSTIC to enable the private ordered-probe counters.
#include <triplebit.hpp>
#ifdef TB_ORDERED_DIAGNOSTIC
#include "storage/ordered_probe_test.hpp"
#endif
#include <algorithm>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
#ifdef TB_ORDERED_DIAGNOSTIC
thread_local std::uint64_t pairs=0, keys=0, reuse=0, seeks=0;
void observe(triplebit::detail::OrderedProbeStage stage) {
    using Stage=triplebit::detail::OrderedProbeStage;
    if (stage==Stage::Pair) ++pairs;
    if (stage==Stage::Key) ++keys;
    if (stage==Stage::BlockReuse) ++reuse;
    if (stage==Stage::ChunkSeek) ++seeks;
}
#endif
}
int main(int argc,char** argv) {
    try {
        if (argc!=2) throw std::invalid_argument("expected snapshot path");
        const auto store=triplebit::Store::open_disk(argv[1],64*1024*1024);
        std::cout<<"READY\n"<<std::flush;
        std::string text;
        while (std::getline(std::cin,text)) {
            std::istringstream input(text);
            const auto query=triplebit::parse_query(input);
            if (query.form!=triplebit::Query::Form::Select) throw std::invalid_argument("expected SELECT");
            std::vector<std::vector<std::string>> rows;
#ifdef TB_ORDERED_DIAGNOSTIC
            pairs=keys=reuse=seeks=0;
            triplebit::detail::ordered_probe_test_hook=&observe;
#endif
            const auto profile=store.profile_runtime(query,[&](const triplebit::Store::Row& row) {
                rows.emplace_back(row.begin(),row.end());
            });
#ifdef TB_ORDERED_DIAGNOSTIC
            triplebit::detail::ordered_probe_test_hook=nullptr;
#endif
            auto scan=profile.algebra.scans;
            for (const auto& p:profile.patterns) {
                for (const auto* s:{&p.probe,&p.reduction,&p.merge,&p.parallel}) {
                    scan.opens+=s->opens; scan.rows+=s->rows; scan.chunks+=s->chunks;
                    scan.disk_reads+=s->disk_reads; scan.disk_hits+=s->disk_hits;
                    scan.decoded_bytes+=s->decoded_bytes;
                }
            }
            std::sort(rows.begin(),rows.end());
            std::cout<<"OK "<<scan.opens<<' '<<scan.rows<<' '<<scan.chunks<<' '
                     <<scan.disk_reads<<' '<<scan.disk_hits<<' '<<scan.decoded_bytes<<' ';
#ifdef TB_ORDERED_DIAGNOSTIC
            std::cout<<pairs<<' '<<keys<<' '<<reuse<<' '<<seeks<<' ';
#else
            std::cout<<"0 0 0 0 ";
#endif
            std::cout<<rows.size()<<'\n';
            for (const auto& row:rows) {
                bool first=true;
                for (const auto& term:row) {
                    if (!first) std::cout<<'\t';
                    first=false;
                    std::cout<<term;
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
