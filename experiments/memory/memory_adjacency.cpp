#include "memory_adjacency.hpp"
#include "rdf/rdf_value.hpp"
#include "storage/graph.hpp"

#include <algorithm>
#include <deque>
#include <limits>
#include <memory_resource>
#include <stdexcept>
#include <unordered_map>

namespace triplebit::experimental {
namespace {
bool resource_token(std::string_view t) {
    return (t.size()>=3 && t.starts_with('<') && t.ends_with('>') &&
            t.find_first_of(" <>\t\r\n",1)==t.size()-1) ||
           (t.size()>2 && t.starts_with("_:") && t.find_first_of(" \t\r\n<>")==std::string_view::npos);
}
std::string lexical(const detail::Graph& g, Id id) {
    if (!g.on_disk()) return std::string(g.term(id));
    std::pmr::string value;
    g.read_term(id,value);
    return std::string(value);
}
} // namespace

const detail::Graph& MemoryAdjacency::selected_graph() const {
    if (graph_name_.empty()) return *pinned_.default_.graph_;
    const auto named=pinned_.named_.find(graph_name_);
    if (named==pinned_.named_.end()) throw std::invalid_argument("unknown neighbor graph");
    return *named->second.graph_;
}

MemoryAdjacency::MemoryAdjacency(Dataset pinned,std::string version,std::string predicate,std::size_t budget,
                                 std::string graph)
    :MemoryAdjacency(std::move(pinned), std::move(version),
                     std::vector<std::string>{std::move(predicate)}, budget, std::move(graph)) {}

MemoryAdjacency::MemoryAdjacency(Dataset pinned,std::string version,std::vector<std::string> predicates,
                                 std::size_t budget,std::string graph)
    :pinned_(std::move(pinned)),version_(std::move(version)),graph_name_(std::move(graph)),
     predicates_(std::move(predicates)) {
    if (!graph_name_.empty()) {
        if (!resource_token(graph_name_) || !graph_name_.starts_with('<'))
            throw std::invalid_argument("expected a neighbor graph IRI");
        if (auto normalized=detail::canonical_term(graph_name_)) graph_name_=std::move(*normalized);
    }
    const auto& g=selected_graph();
    if (version_.empty() || !g.on_disk())
        throw std::invalid_argument("adjacency requires a pinned disk view");
    if (predicates_.empty() || predicates_.size()>NeighborOptions::max_allowed_predicates)
        throw std::invalid_argument("expected an explicit predicate set");
    std::sort(predicates_.begin(),predicates_.end());
    if (std::adjacent_find(predicates_.begin(),predicates_.end())!=predicates_.end())
        throw std::invalid_argument("duplicate predicate");
    for (const auto& predicate:predicates_) {
        if (!resource_token(predicate) || !predicate.starts_with('<'))
            throw std::invalid_argument("expected an explicit IRI predicate");
        const auto p=g.lookup(predicate);
        // The native explicit scan skips a missing predicate; never scan wildcard ID zero.
        if (!p) continue;
        auto& part=partitions_.emplace_back();
        part.predicate=lexical(g,p);
        Id max_id=0;
        std::uint64_t edges=0;
        detail::Triple row{};
        detail::Graph::Cursor cur;
        cur.reset(g,{0,p,0});
        while(cur.next(row)) {
            max_id=std::max({max_id,row[0],row[2]});
            ++edges;
        }
        const auto slots=std::uint64_t(max_id)+2;
        // Two offset arrays, two edge arrays, and resource mask. Check before allocating.
        if(edges>std::numeric_limits<Id>::max())
            throw std::length_error("memory adjacency index budget exceeded");
        const auto needed=2*sizeof(Id)*(slots+edges)+slots-1;
        if(needed>budget || slots>std::numeric_limits<std::size_t>::max())
            throw std::length_error("memory adjacency index budget exceeded");
        const auto fill_grouped=[&](Csr& csr,bool reversed){
            csr.offset.resize(slots);
            csr.neighbor.reserve(edges);
            detail::Graph::Cursor scan;
            scan.reset(g,{0,p,0},reversed);
            std::uint64_t next_key=0;
            Id last=0;
            while(scan.next(row)){
                const auto key=row[reversed?2:0];
                if(key<last)throw std::logic_error("pinned index is not grouped by endpoint");
                while(next_key<=key)csr.offset[next_key++]=static_cast<Id>(csr.neighbor.size());
                csr.neighbor.push_back(row[reversed?0:2]);
                last=key;
            }
            while(next_key<slots)csr.offset[next_key++]=static_cast<Id>(csr.neighbor.size());
            if(csr.neighbor.size()!=edges)throw std::logic_error("edge count changed in pinned index");
        };
        // A managed disk cursor emits the surviving base rows first, then WAL
        // inserts. Group by endpoint without reordering the rows *within* an
        // endpoint: tie-breaking and edge-budget cutoffs rely on that scan order.
        const auto fill_overlay=[&](Csr& csr,bool reversed){
            csr.offset.resize(slots);
            csr.neighbor.resize(edges);
            detail::Graph::Cursor scan;
            scan.reset(g,{0,p,0},reversed);
            while(scan.next(row)) ++csr.offset[std::size_t(row[reversed?2:0])+1];
            for(std::size_t i=1;i<csr.offset.size();++i) csr.offset[i]+=csr.offset[i-1];
            if(csr.offset.back()!=edges)throw std::logic_error("edge count changed in pinned index");
            scan.reset(g,{0,p,0},reversed);
            while(scan.next(row)) {
                const auto key=row[reversed?2:0];
                csr.neighbor[csr.offset[key]++]=row[reversed?0:2];
            }
            // Restore the prefix offsets after using them as write cursors.
            std::move_backward(csr.offset.begin(),csr.offset.end()-1,csr.offset.end());
            csr.offset.front()=0;
        };
        if(g.has_exact_degrees()) {fill_grouped(part.out,false);fill_grouped(part.in,true);}
        else {fill_overlay(part.out,false);fill_overlay(part.in,true);}
        part.resource.resize(slots-1);
        // RDF subjects are resources. Only terminal objects need a dictionary read to exclude literals.
        for(std::size_t i=1;i<part.resource.size();++i) {
            if(part.out.offset[i]!=part.out.offset[i+1])part.resource[i]=1;
            else if(part.in.offset[i]!=part.in.offset[i+1])part.resource[i]=resource_token(lexical(g,static_cast<Id>(i)));
        }
        if(part.bytes()>budget)throw std::length_error("memory adjacency index budget exceeded");
        budget-=part.bytes();
    }

}
std::size_t MemoryAdjacency::Partition::bytes() const {
    return sizeof(Id)*(out.offset.capacity()+out.neighbor.capacity()+in.offset.capacity()+in.neighbor.capacity())+
           resource.capacity();
}
std::size_t MemoryAdjacency::bytes() const {
    std::size_t total=0;
    for(const auto& part:partitions_)total+=part.bytes();
    return total;
}

ShortestPathResult MemoryAdjacency::shortest_path(std::string_view source,std::string_view target,
        const ShortestPathOptions& options) const {
    const auto& scan=options.traversal;
    const auto fallback=[&]{return pinned_.shortest_path(source,target,options);};
    // Route unsupported scopes to the authoritative implementation, rather than broadening them.
    const bool matches=scan.predicates.empty()
        ? predicates_.size()==1 && scan.predicate==predicates_.front()
        : scan.predicate.empty() && scan.predicates==predicates_;
    if(!scan.graph||*scan.graph!=graph_name_||!matches||
       !resource_token(source)||!resource_token(target)||
       scan.max_edges==0||scan.max_edges>NeighborOptions::max_allowed_edges||
       options.max_hops==0||options.max_hops>ShortestPathOptions::max_allowed_hops||
       (scan.direction!=EdgeDirection::Out&&scan.direction!=EdgeDirection::In&&scan.direction!=EdgeDirection::Both))
        return fallback();
    const auto canon=[](std::string_view term){
        auto normalized=detail::canonical_term(term);
        return normalized ? std::move(*normalized) : std::string(term);
    };
    const auto start_term=canon(source),goal_term=canon(target);
    if(start_term==goal_term)return fallback(); // zero-hop uses all predicates as an existence witness
    const auto& graph=selected_graph();
    const auto start=graph.lookup(start_term),goal=graph.lookup(goal_term);
    using Status=ShortestPathResult::Status;
    ShortestPathResult result;
    struct Step { Id previous=0; EdgeDirection direction=EdgeDirection::Out; std::size_t partition=0; };
    std::unordered_map<Id,Step> predecessor;
    predecessor.try_emplace(start);
    std::deque<std::pair<Id,std::size_t>> queue{{start,0}};
    bool depth_limited=false;
    while(!queue.empty()){
        const auto [node,depth]=queue.front();
        queue.pop_front();
        if(depth==options.max_hops){depth_limited=true;continue;}
        const auto remaining=scan.max_edges-result.examined_edges;
        if(!remaining){result.status=Status::EdgeLimit;return result;}
        if(!node)continue;
        std::size_t seen=0;
        bool clipped=false;
        Id found=0;
        const auto scan_csr=[&](std::size_t index,EdgeDirection dir){
            const auto& part=partitions_[index];
            if(node>=part.resource.size())return;
            const auto& csr=dir==EdgeDirection::Out?part.out:part.in;
            for(auto i=std::uint64_t(csr.offset[node]);i<csr.offset[std::size_t(node)+1];++i){
                const auto dest=csr.neighbor[i];
                if(dir==EdgeDirection::In&&scan.direction==EdgeDirection::Both&&dest==node)continue;
                if(seen==remaining){clipped=true;break;}
                ++seen;
                // Keep counting the entire scanned prefix, even if the first discovery is the goal.
                if(found||!part.resource[dest]||!predecessor.try_emplace(dest,Step{node,dir,index}).second)continue;
                if(dest==goal)found=dest;
                else queue.emplace_back(dest,depth+1);
            }
        };
        // Disk visits all selected predicates in lexical order within each direction.
        if(scan.direction!=EdgeDirection::In)
            for(std::size_t i=0;i<partitions_.size()&&!clipped;++i)scan_csr(i,EdgeDirection::Out);
        if(scan.direction!=EdgeDirection::Out)
            for(std::size_t i=0;i<partitions_.size()&&!clipped;++i)scan_csr(i,EdgeDirection::In);
        result.examined_edges+=seen;
        if(found){
            // Resolve each vertex's RDF spelling once on the returned path, not while expanding the frontier.
            auto next_term=lexical(graph,goal);
            for(auto dest=goal;dest!=start;){
                const auto step=predecessor.at(dest);
                auto prev_term=lexical(graph,step.previous);
                const bool incoming=step.direction==EdgeDirection::In;
                result.edges.push_back({graph_name_,incoming?next_term:prev_term,partitions_[step.partition].predicate,
                    incoming?prev_term:next_term,next_term,step.direction});
                dest=step.previous;
                next_term=std::move(prev_term);
            }
            std::reverse(result.edges.begin(),result.edges.end());
            result.status=Status::Found;
            return result;
        }
        if(clipped){result.status=Status::EdgeLimit;return result;}
    }
    result.status=depth_limited?Status::HopLimit:Status::Unreachable;
    return result;
}
} // namespace triplebit::experimental
