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
struct Receipt {
    bool active=false, merge=false, eligible=false, registered=false;
    unsigned requested_workers=0, scans=0, strategy=0, provenance=0, route_calls=0, patterns=0, slots=0;
    bool route_seen=false;
    unsigned preflight=0,header_reads=0,dispatched=0,nested_rows=0;
    std::array<const void*,32> cursors{};
    std::array<unsigned,32> endpoints{};
    std::array<std::uint64_t,32> predicates{};
    std::array<std::uint64_t,CountSize> counts{};
    std::array<Witness,8> witness{};
    unsigned witnesses=0;
    const void* graph=nullptr;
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
