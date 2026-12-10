#include "memory_adjacency.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <iostream>
#include <stdexcept>

namespace {
using namespace triplebit;
constexpr std::size_t wire_limit=8192;

// Private pipe protocol, one bounded frame per request. The HTTP parent does not expose it as a socket.
bool line(std::string& value) {
    value.clear();
    for (char c; std::cin.get(c);) {
        if (c=='\n') return true;
        if (value.size()==wire_limit) throw std::runtime_error("oversized pipe frame");
        value.push_back(c);
    }
    if (!value.empty()) throw std::runtime_error("truncated pipe frame");
    return false;
}
std::array<std::string_view,6> fields(std::string_view value) {
    std::array<std::string_view,6> out;
    for (std::size_t i=0;i+1<out.size();++i) {
        const auto sep=value.find('\t');
        if (sep==value.npos) throw std::invalid_argument("incomplete pipe frame");
        out[i]=value.substr(0,sep);
        value.remove_prefix(sep+1);
    }
    if (value.find('\t')!=value.npos) throw std::invalid_argument("unexpected pipe field");
    out.back()=value;
    return out;
}
std::size_t number(std::string_view value,std::size_t limit) {
    std::size_t n=0;
    const auto [end,error]=std::from_chars(value.data(),value.data()+value.size(),n);
    if (error!=std::errc{}||end!=value.data()+value.size()||n==0||n>limit)
        throw std::invalid_argument("invalid pipe bounds");
    return n;
}
void string_json(std::string_view value) {
    std::cout.put('"');
    static constexpr char hex[]="0123456789abcdef";
    for (const unsigned char c:value) {
        if (c=='"'||c=='\\') { std::cout.put('\\');std::cout.put(static_cast<char>(c)); }
        else if (c<0x20) std::cout<<"\\u00"<<hex[c>>4]<<hex[c&0xf];
        else std::cout.put(static_cast<char>(c));
    }
    std::cout.put('"');
}
void reply(const ShortestPathResult& r,std::string_view version) {
    const std::array status{"found","unreachable","edge_limit","hop_limit"};
    std::cout<<"{\"status\":\""<<status.at(static_cast<unsigned>(r.status))<<"\",\"examined_edges\":"
             <<r.examined_edges<<",\"edges\":[";
    bool first=true;
    for (const auto& e:r.edges) {
        if (!first) std::cout.put(',');
        first=false;
        std::cout<<"{\"graph\":";
        if (e.graph.empty()) std::cout<<"null"; else string_json(e.graph);
        std::cout<<",\"subject\":";string_json(e.subject);
        std::cout<<",\"predicate\":";string_json(e.predicate);
        std::cout<<",\"object\":";string_json(e.object);
        std::cout<<",\"neighbor\":";string_json(e.neighbor);
        std::cout<<",\"direction\":\""<<(e.direction==EdgeDirection::Out?"out":"in")<<"\"}";
    }
    std::cout<<"],\"version\":";string_json(version);std::cout<<"}\n"<<std::flush;
}
} // namespace

int main(int argc,char** argv) try {
    if (argc<4||argc>4+static_cast<int>(NeighborOptions::max_allowed_predicates)) throw std::invalid_argument("usage: memory_worker <dataset> <predicate> <index-MiB> [graph [predicate ...]]");
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    const std::filesystem::path dataset=argv[1];
    std::vector<std::string> predicates{argv[2]};
    for(int i=5;i<argc;++i)predicates.emplace_back(argv[i]);
    std::sort(predicates.begin(),predicates.end());
    const auto cap=number(argv[3],4096)*(std::size_t{1}<<20);
    const std::string graph=argc>=5?argv[4]:"";
    auto [view,version]=DatasetStore::open_versioned_disk(dataset,1U<<20,{});
    experimental::MemoryAdjacency adjacency(std::move(view),version,predicates,cap,graph);
    std::cout<<"READY\t"<<version<<'\n'<<std::flush;
    std::string frame;
    while (line(frame)) {
        const auto [source,target,direction,max_edges,max_hops,expected]=fields(frame);
        ShortestPathOptions options;
        if(predicates.size()==1)options.traversal.predicate=predicates.front();
        else options.traversal.predicates=predicates;
        options.traversal.graph=graph;
        options.traversal.max_edges=number(max_edges,1000);
        options.max_hops=number(max_hops,64);
        if (direction=="out") options.traversal.direction=EdgeDirection::Out;
        else if (direction=="in") options.traversal.direction=EdgeDirection::In;
        else if (direction=="both") options.traversal.direction=EdgeDirection::Both;
        else throw std::invalid_argument("invalid pipe direction");
        // Validate under the same committed-catalog read boundary used by versioned CLI.
        // A concurrent later commit is fine: this request is already pinned to a coherent old view.
        if ((expected!="-"&&expected!=version)||DatasetStore::committed_version(dataset)!=version) {
            std::cout<<"FALLBACK\n"<<std::flush;
            continue;
        }
        reply(adjacency.shortest_path(source,target,options),version);
    }
    return 0;
} catch (const triplebit::experimental::IndexBudgetExceeded& e) {
    // Bounded boot frame for the loopback supervisor. Keep the numerical exit
    // code for the race where the parent notices process exit before pipe data.
    std::cout<<"UNAVAILABLE\tINDEX_BUDGET\n"<<std::flush;
    std::cerr<<"memory_worker: "<<e.what()<<'\n';
    return 3;
} catch (const std::exception& e) {
    std::cerr<<"memory_worker: "<<e.what()<<'\n';
    return 1;
}
