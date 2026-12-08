#include "memory_adjacency.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <sys/resource.h>

namespace {
using namespace triplebit;
using triplebit::experimental::MemoryAdjacency;
using Clock=std::chrono::steady_clock;
using Ms=std::chrono::duration<double,std::milli>;
constexpr auto predicate="<urn:snap:patent:cites>";
constexpr auto budget=256ULL<<20;

void require(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}

std::string signature(const ShortestPathResult& r){
    std::ostringstream out;
    out<<int(r.status)<<'\t'<<r.examined_edges<<'\t'<<r.edges.size();
    for(const auto& e:r.edges)out<<'\t'<<e.graph<<'\t'<<e.subject<<'\t'<<e.predicate<<'\t'<<e.object
        <<'\t'<<e.neighbor<<'\t'<<int(e.direction);
    return out.str();
}
double p95(std::vector<double>& x){
    std::sort(x.begin(),x.end());
    return x[std::size_t(std::ceil(0.95*x.size()))-1];
}
std::string node(std::string_view n){return "<urn:snap:patent:"+std::string(n)+">";}

void verify_small(const std::filesystem::path& dir) {
    std::istringstream input(
        "<urn:a> <urn:snap:patent:cites> <urn:b> .\n"
        "<urn:a> <urn:snap:patent:cites> <urn:c> .\n"
        "<urn:b> <urn:snap:patent:cites> <urn:d> .\n"
        "<urn:c> <urn:snap:patent:cites> <urn:d> .\n"
        "<urn:b> <urn:snap:patent:cites> <urn:b> .\n"
        "<urn:d> <urn:snap:patent:cites> \"literal\" .\n"
        "<urn:d> <urn:other> <urn:z> .\n"
        "<urn:q> <urn:snap:patent:cites> <urn:r> .\n");
    DatasetStore::create(dir,Dataset(Store::build(input)));
    auto [disk,token]=DatasetStore::open_versioned_disk(dir,1U<<20,{});
    MemoryAdjacency index(disk,token,predicate,budget);
    std::size_t n=0;
    for(auto a:{"<urn:a>","<urn:b>","<urn:c>","<urn:d>","<urn:z>","<urn:r>","<urn:missing>"})
      for(auto b:{"<urn:a>","<urn:b>","<urn:d>","<urn:z>","<urn:r>","<urn:missing>"})
       for(auto direction:{EdgeDirection::In,EdgeDirection::Out,EdgeDirection::Both})
        for(std::size_t hops:{1,2,4})
         for(std::size_t edges:{1,2,3,9,100}){
            ShortestPathOptions opts;opts.traversal.predicate=predicate;opts.traversal.direction=direction;
            opts.traversal.max_edges=edges;opts.max_hops=hops;
            require(signature(index.shortest_path(a,b,opts))==signature(disk.shortest_path(a,b,opts)),"synthetic traversal differed");
            ++n;
         }
    ShortestPathOptions other;other.traversal.predicate="<urn:other>";other.traversal.graph=std::nullopt;
    require(signature(index.shortest_path("<urn:d>","<urn:z>",other))==
            signature(disk.shortest_path("<urn:d>","<urn:z>",other)),"scope fallback differed");
    bool rejected=false;
    try{MemoryAdjacency too_small(disk,token,predicate,8);}catch(const std::length_error&){rejected=true;}
    require(rejected,"index exceeded configured budget");
    std::cout<<"synthetic_checks="<<n+2<<" version="<<token<<"\n";
}
} // namespace

int main(int argc,char** argv) try {
    if(argc<3)throw std::invalid_argument("probe seed directory input.nt | verify directory | loaded|disk|csr directory cases.tsv signatures");
    const std::string mode=argv[1];
    const std::filesystem::path directory=argv[2];
    if(mode=="verify"){verify_small(directory);return 0;}
    if(mode=="seed"){
        require(argc==4,"seed requires an RDF input");
        std::ifstream in(argv[3]);
        require(in.good(),"could not read RDF input");
        DatasetStore::create(directory,Dataset(Store::build(in)));
        return 0;
    }
    require((argc==5||argc==6) && (mode=="loaded"||mode=="disk"||mode=="csr"),"invalid mode or arguments");
    const auto edge_budget=argc==6?std::stoul(argv[5]):2000;
    require(edge_budget>0&&edge_budget<=NeighborOptions::max_allowed_edges,"invalid traversal edge budget");
    const auto open_start=Clock::now();
    std::optional<Dataset> disk_or_loaded;
    std::optional<MemoryAdjacency> csr;
    std::string version;
    if(mode=="loaded"){
        version=DatasetStore::committed_version(directory);
        disk_or_loaded.emplace(DatasetStore::open(directory));
        require(version==DatasetStore::committed_version(directory),"dataset changed during loaded open");
    }else {
        auto snapshot=DatasetStore::open_versioned_disk(directory,1U<<20,{});
        version=snapshot.second;
        disk_or_loaded.emplace(std::move(snapshot.first));
    }
    const auto opened=Clock::now();
    if(mode=="csr")csr.emplace(*disk_or_loaded,version,predicate,budget);
    const auto built=Clock::now();
    struct Case {std::string a,b;std::size_t hops;bool expected_found;};
    std::vector<Case> cases;
    std::ifstream input(argv[3]);
    for(std::string kind,a,b;input>>kind>>a>>b;){
        std::size_t hops=0;input>>hops;
        cases.push_back({node(a),node(b),hops,kind=="found"});
    }
    require(cases.size()>=100,"too few cases");
    std::vector<double> samples,positive,negative;
    std::ofstream evidence(argv[4]);
    require(evidence.good(),"could not write signatures");
    std::size_t exact_hits=0, misses=0;
    auto run=[&](const Case& c){
        ShortestPathOptions opts;
        opts.max_hops=c.hops;
        opts.traversal.predicate=predicate;
        opts.traversal.max_edges=edge_budget;
        const auto start=Clock::now();
        auto result=csr?csr->shortest_path(c.a,c.b,opts):disk_or_loaded->shortest_path(c.a,c.b,opts);
        return std::pair{std::move(result),Ms(Clock::now()-start).count()};
    };
    // Explicitly measure steady state after one warm-up pass on the same immutable view.
    for(const auto& c:cases)(void)run(c);
    for(int rep=0;rep<7;++rep)for(const auto& c:cases){
        const auto [result,elapsed]=run(c);
        const auto found=result.status==ShortestPathResult::Status::Found;
        samples.push_back(elapsed);
        (found?positive:negative).push_back(elapsed);
        if(rep==0){
            if(c.expected_found&&found&&result.edges.size()==c.hops)++exact_hits;
            if(!found)++misses;
            evidence<<c.a<<'\t'<<c.b<<'\t'<<c.hops<<'\t'<<signature(result)<<'\n';
        }
    }
    require(!positive.empty()&&!negative.empty(),"insufficient outcome coverage");
    struct rusage usage{};
    require(getrusage(RUSAGE_SELF,&usage)==0,"cannot read RSS");
    std::uint64_t rss=usage.ru_maxrss;
#ifndef __APPLE__
    rss*=1024;
#endif
    std::cout<<"mode="<<mode<<" version="<<version<<" edge_budget="<<edge_budget<<" cases="<<cases.size()<<" exact_2_to_4_hop_hits="<<exact_hits<<" misses="<<misses
        <<" samples="<<samples.size()<<" p95_ms="<<p95(samples)<<" found_p95_ms="<<p95(positive)<<" miss_p95_ms="<<p95(negative)
        <<" open_ms="<<Ms(opened-open_start).count()<<" index_ms="<<Ms(built-opened).count()
        <<" index_bytes="<<(csr?csr->bytes():0)<<" peak_rss_bytes="<<rss<<"\n";
} catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
