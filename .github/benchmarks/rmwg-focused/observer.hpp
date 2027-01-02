#pragma once
// Diagnostic-only header. Never part of clean product source or timing.
#include <array>
#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <stop_token>

namespace triplebit::detail::rmwg_focus_hook {
enum class Stage : unsigned { None, Header, ProofAnchor, SearchAnchor, Prefix, Finish, FinalNext };
enum Count : unsigned { Seq, Attempt, Decline, Admit, Exhaust, Skip, Header,
    ProofAnchor, ProofBytes, SearchAnchor, SearchBytes, PrefixDecode, PrefixBytes,
    FinishDecode, FinishBytes, NextRow, NextBytes, CountSize };
struct Witness {
    std::uint64_t scan, held, target, selected, skip;
    std::uint64_t old_block,old_row,old_end,old_offset,new_block,new_row,new_end,new_offset;
};
struct State {
    const void* graph;
    const void* direction;
    std::uint64_t predicate, block_index, block_end, row, end, offset;
    std::array<std::uint64_t,3> triple,filter;
    std::uint64_t key_filter,value_filter;
    bool reverse, object_order,bucket_consumed;
    friend bool operator==(const State&,const State&) = default;
};
struct RootHeader {
    std::uint64_t stream,index,minimum,maximum,rows,object_first,bytes,restarts;
};
struct RootInput {
    std::uint64_t predicate,minimum,maximum,rows,upper,total,successor,reverse;
};
struct Receipt {
    bool active=false, merge=false, eligible=false, registered=false;
    unsigned requested_workers=0, scans=0, strategy=0, provenance=0, route_calls=0, patterns=0, slots=0;
    bool route_seen=false;
    unsigned root_inputs=0,root_headers=0,root_group_events=0,root_header_stream=0;
    std::uint64_t root_group_hash=14695981039346656037ULL;
    std::array<RootHeader,12> root_header{};
    std::array<RootInput,3> root_input{};
    std::array<std::uint64_t,3> root_bucket_counts{};
    unsigned preflight=0,header_reads=0,dispatched=0,nested_rows=0;
    std::array<const void*,32> cursors{};
    std::array<unsigned,32> endpoints{};
    std::array<std::uint64_t,32> predicates{};
    std::array<std::uint64_t,CountSize> counts{};
    std::array<Witness,8> witness{};
    unsigned witnesses=0;
    const void* graph=nullptr;
    const void* public_graph=nullptr;
    bool root_graph_matches=false;
    void (*verify_graph)(const void*)=nullptr;
    unsigned dictionary_checks=0;
    Stage stage=Stage::None,inject=Stage::None;
    std::stop_source* stop=nullptr;
    unsigned injected=0;
};
inline thread_local Receipt r;
inline void require(bool ok){if(!ok)throw std::logic_error("RMWG focus invariant");}
inline void bump(Count n,std::uint64_t v=1){if(r.active)r.counts[n]+=v;}
inline bool has_cursor(const void* p){
    if(!r.active||!r.registered)return false;
    for(unsigned i=0;i<r.scans;++i)if(r.cursors[i]==p)return true;
    return false;
}
inline unsigned cursor_index(const void* p){
    require(r.active&&r.registered);
    for(unsigned i=0;i<r.scans;++i)if(r.cursors[i]==p)return i;
    throw std::logic_error("RMWG unknown cursor");
}
inline void mark(Stage s){
    if(!r.active)return;
    r.stage=s;
    if(r.inject==s&&!r.injected){
        require(r.stop!=nullptr);
        ++r.injected;
        r.stop->request_stop();
    }
}
inline void anchor_bytes(std::uint64_t n){
    if(!r.active)return;
    if(r.stage==Stage::ProofAnchor)bump(ProofBytes,n);
    else if(r.stage==Stage::SearchAnchor)bump(SearchBytes,n);
}
inline void clear_stage(){if(r.active)r.stage=Stage::None;}
inline void record_seek(unsigned i,const State& before,const State& after,
                        std::uint64_t target,bool used,std::uint64_t logical){
    if(!r.active)return;
    require(i<r.scans && before.block_index>0 && before.row>0);
    if(!used){require(before==after);bump(Decline);return;}
    require(before.graph==after.graph&&before.direction==after.direction&&
      before.predicate==after.predicate&&before.block_end==after.block_end&&
      before.reverse==after.reverse&&before.object_order==after.object_order&&
      before.filter==after.filter&&before.key_filter==after.key_filter&&
      before.value_filter==after.value_filter&&before.bucket_consumed==after.bucket_consumed);
    const auto held=(before.block_index-1)*1024+before.row-1;
    require(logical>held && logical-held-1>=64);
    const unsigned endpoint=r.endpoints[i];
    if(after.triple[endpoint]==0){require(after.row==after.end&&after.block_index==after.block_end);bump(Exhaust);}
    else require(after.triple[endpoint]>=target &&
                 after.triple[1]==before.predicate &&
                 logical==(after.block_index-1)*1024+after.row-1);
    bump(Admit);bump(Skip,logical-held-1);
    if(r.witnesses<r.witness.size())r.witness[r.witnesses++]={i,held,target,logical,logical-held-1,
        before.block_index,before.row,before.end,before.offset,after.block_index,after.row,after.end,after.offset};
}
inline void root_add_header(std::uint64_t index,std::uint64_t minimum,std::uint64_t maximum,
                            std::uint64_t rows,bool object_first,std::uint64_t bytes,std::uint64_t restarts){
    if(!r.active)return;require(r.root_headers<r.root_header.size());
    r.root_header[r.root_headers++]={r.root_header_stream,index,minimum,maximum,rows,
        static_cast<std::uint64_t>(object_first),bytes,restarts};
}
inline void root_add_input(std::uint64_t predicate,std::uint64_t minimum,std::uint64_t maximum,
                           std::uint64_t rows,std::uint64_t upper,std::uint64_t total,bool successor,bool reverse){
    if(!r.active)return;require(r.root_inputs<r.root_input.size());
    r.root_input[r.root_inputs++]={predicate,minimum,maximum,rows,upper,total,static_cast<std::uint64_t>(successor),static_cast<std::uint64_t>(reverse)};
}
inline void root_group(std::uint64_t target,std::size_t k,const std::array<std::size_t,3>& sizes,
                       const std::array<std::size_t,3>& order){
    if(!r.active)return;require(k>=2&&k<=3&&r.root_inputs==k&&r.root_graph_matches&&r.graph==r.public_graph);
    auto word=[](std::uint64_t n){for(unsigned j=0;j<8;++j){r.root_group_hash^=(n>>(8*j))&255U;r.root_group_hash*=1099511628211ULL;}};
    word(target);word(k);for(std::size_t i=0;i<k;++i){require(sizes[i]>0&&sizes[i]<=r.root_input[i].upper);word(sizes[i]);}
    for(std::size_t i=0;i<k;++i)word(order[i]);++r.root_group_events;
}
struct Registration {
    Registration()=default;
    Registration(Registration const&)=delete;
    Registration& operator=(Registration const&)=delete;
    ~Registration(){if(r.active){r.registered=false;r.cursors.fill(nullptr);}}
};
struct Pause {
    Pause(){require(r.active);r.active=false;}
    Pause(Pause const&)=delete;
    Pause& operator=(Pause const&)=delete;
    ~Pause(){r.active=true;}
};
struct Session {
    explicit Session(Stage inject=Stage::None,std::stop_source* stop=nullptr){
        require(!r.active);r=Receipt{};r.active=true;r.inject=inject;r.stop=stop;
    }
    Session(Session const&)=delete;
    Session& operator=(Session const&)=delete;
    ~Session(){r.active=false;r.stage=Stage::None;r.stop=nullptr;}
};
} // namespace triplebit::detail::rmwg_focus_hook
