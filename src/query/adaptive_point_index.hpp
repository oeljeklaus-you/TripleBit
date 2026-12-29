#pragma once
// Private, opt-in eager generation adaptive point membership. No durable index.
#include "storage/graph.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <limits>
#include <memory>
#include <mutex>
#include <new>
#include <optional>
#include <stop_token>
#include <stdexcept>
#include <utility>

namespace triplebit::detail::adaptive_point {
constexpr std::size_t min_rows=1024,max_rows=8192,max_slots=2*max_rows;
constexpr unsigned max_tables=4, probe_limit=16;
constexpr std::uint64_t sat_add(std::uint64_t a,std::uint64_t b) noexcept {
    return b>std::numeric_limits<std::uint64_t>::max()-a?
        std::numeric_limits<std::uint64_t>::max():a+b;
}
constexpr std::uint64_t sat_mul(std::uint64_t a,std::uint64_t b) noexcept {
    return a&&b>std::numeric_limits<std::uint64_t>::max()/a?
        std::numeric_limits<std::uint64_t>::max():a*b;
}
constexpr std::uint64_t mix(std::uint64_t x) noexcept {
    x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;return x^(x>>31);
}
constexpr std::uint64_t key(Id s,Id o) noexcept {return (std::uint64_t{s}<<32)|o;}
struct Budget {
    std::atomic<unsigned> tables{0};
    bool acquire() noexcept {
        auto n=tables.load(std::memory_order_relaxed);
        while(n<max_tables)if(tables.compare_exchange_weak(n,n+1,std::memory_order_acq_rel,
                                                          std::memory_order_relaxed))return true;
        return false;
    }
    void release() noexcept {tables.fetch_sub(1,std::memory_order_acq_rel);}
};
enum class Answer : unsigned char { Unknown, Hit, Miss };
struct Index {
    const Id predicate;
    const std::size_t rows, slots;
    const std::uint64_t estimated_cold_bytes;
    const Graph* const graph;
    std::shared_ptr<Budget> budget;
    std::unique_ptr<std::uint64_t[]> entries;
    Index(Id p,std::size_t n,std::uint64_t mean,const Graph& g,std::shared_ptr<Budget> cap)
        : predicate(p),rows(n),slots(std::bit_ceil(2*n)),estimated_cold_bytes(mean),graph(&g),
          budget(std::move(cap)),entries(std::make_unique<std::uint64_t[]>(slots)) {}
    ~Index(){entries.reset();budget->release();}
    Index(const Index&)=delete;
    Index& operator=(const Index&)=delete;
    bool insert(Id s,Id o) noexcept {
        if(!s||!o)return false;
        const auto k=key(s,o);auto i=static_cast<std::size_t>(mix(k))&(slots-1);
        for(unsigned j=0;j<probe_limit;++j,i=(i+1)&(slots-1)){
            if(entries[i]==k)return false;
            if(!entries[i]){entries[i]=k;return true;}
        }
        return false;
    }
    Answer contains(Id s,Id o) const noexcept {
        if(!s||!o)return Answer::Unknown;
        const auto k=key(s,o);auto i=static_cast<std::size_t>(mix(k))&(slots-1);
        for(unsigned j=0;j<probe_limit;++j,i=(i+1)&(slots-1)){
            if(entries[i]==k)return Answer::Hit;
            if(!entries[i])return Answer::Miss;
        }
        return Answer::Unknown; // a capped miss must not become a false negative.
    }
};
struct Heat {
    Id predicate=0;
    std::uint64_t rows=0,probes=0,samples=0,bytes=0,distinct=0,queries=0;
    std::uint64_t hits=0,misses=0,unknown=0;
    std::uint64_t mean() const noexcept {return samples?bytes/samples:0;}
    std::uint64_t score() const noexcept {return sat_mul(probes,mean());}
    bool qualified() const noexcept {
        return predicate&&rows>=min_rows&&rows<=max_rows&&queries>=8&&probes>=512&&
               samples&&mean()>=24&&std::popcount(distinct)>=32&&score()>=64*rows;
    }
};
struct Diagnostics {
    std::uint64_t builds=0,build_failures=0,build_rows=0,build_bytes=0,evictions=0;
    std::uint64_t hits=0,misses=0,unknown=0,probes=0,sampled=0,sampled_bytes=0;
};
struct State {
    explicit State(std::shared_ptr<Budget> value):budget(std::move(value)){}
    const std::shared_ptr<Budget> budget;
    std::mutex mutex; // try-lock only: losing observation/build is harmless.
    std::atomic<bool> building{false};
    const Graph* graph=nullptr;
    std::shared_ptr<const Index> index;
    std::array<Heat,8> current{},previous{};
    unsigned query_count=0;
    std::uint64_t window=0,last_attempt=0,last_publish=0;
    Heat pending{};
    Diagnostics counters{};
    static const Heat* find(const std::array<Heat,8>& a,Id p) noexcept {
        for(const auto& h:a)if(h.predicate==p)return &h;return nullptr;
    }
    void merge(const Heat& local) noexcept {
        if(!local.predicate||!local.probes)return;
        Heat* dest=nullptr;
        for(auto& h:current)if(h.predicate==local.predicate){dest=&h;break;}
        if(!dest)for(auto& h:current)if(!h.predicate){dest=&h;break;}
        if(!dest)return; // bounded exact slots; loss of heat only.
        if(!dest->predicate){dest->predicate=local.predicate;dest->rows=local.rows;}
        if(dest->rows!=local.rows)return;
        dest->probes=sat_add(dest->probes,local.probes);dest->samples=sat_add(dest->samples,local.samples);
        dest->bytes=sat_add(dest->bytes,local.bytes);dest->distinct|=local.distinct;
        dest->queries=sat_add(dest->queries,1);
        counters.probes=sat_add(counters.probes,local.probes);
        counters.sampled=sat_add(counters.sampled,local.samples);
        counters.sampled_bytes=sat_add(counters.sampled_bytes,local.bytes);
        counters.hits=sat_add(counters.hits,local.hits);counters.misses=sat_add(counters.misses,local.misses);
        counters.unknown=sat_add(counters.unknown,local.unknown);
    }
    std::uint64_t indexed_score(const std::array<Heat,8>& a) const noexcept {
        if(!index)return 0;
        const auto* h=find(a,index->predicate);
        return h?sat_mul(h->probes,index->estimated_cold_bytes):0;
    }
    void complete_window() noexcept {
        window=sat_add(window,1);pending={};
        const auto stale=[&](const std::array<Heat,8>& a){
            const auto* h=find(a,index->predicate);
            return !h||h->probes<std::max<std::uint64_t>(128,index->rows/8);
        };
        if(index&&window-last_publish>=2&&stale(current)&&stale(previous)){
            index.reset();counters.evictions=sat_add(counters.evictions,1);
        }
        if(window>=2&&(!last_attempt||window-last_attempt>=2)&&(!index||window-last_publish>=2)){
            for(const auto& h:current){
                const auto* old=find(previous,h.predicate);
                if(!h.qualified()||!old||!old->qualified()||old->rows!=h.rows||
                   sat_add(h.samples,old->samples)<64||(index&&index->predicate==h.predicate))continue;
                if(index&&(h.score()<sat_mul(2,indexed_score(current))||
                           old->score()<sat_mul(2,indexed_score(previous))))continue;
                if(!pending.predicate||h.score()>pending.score()||
                   (h.score()==pending.score()&&h.predicate<pending.predicate))pending=h;
            }
        }
        previous=current;current={};query_count=0;
    }
};
class Scope;
inline thread_local Scope* active_scope=nullptr;
struct Probe {
    Scope* scope=nullptr;
    Heat* heat=nullptr;
    Triple values{};
    QueryProfile::Scan sample{};
    Answer answer=Answer::Unknown;
    bool sampled=false,done=false;
    // unknown lookup is still routed through stock and may be sampled.
    bool looked_up=false;
    bool handled() const noexcept {return answer!=Answer::Unknown;}
};
class Scope {
public:
    Scope(State& s,std::stop_token stop) noexcept:state_(s),stop_(stop),previous_(active_scope) {
        // Broad/ineligible queries never touch the sidecar mutex or index.
        active_scope=this;
    }
    Scope(const Scope&)=delete;
    Scope& operator=(const Scope&)=delete;
    ~Scope(){active_scope=previous_;}
    void prepare(const Graph& g,Triple values,Probe& probe) {
        if(g.on_disk()||g.has_dataset_blanks()||!values[0]||!values[1]||!values[2])return;
        // A scope cannot silently switch graphs, even if a nested query does.
        if(!seen_graph_)seen_graph_=&g;
        if(seen_graph_!=&g)return;
        Heat* h=nullptr;
        for(auto& local:local_)if(local.predicate==values[1]){h=&local;break;}
        if(!h){
            for(auto& local:local_)if(!local.predicate){
                const auto n=g.estimate(0,values[1],0);
                // Remember ineligible predicate in the bounded slot: avoid re-estimation.
                local.predicate=values[1];local.rows=n;h=&local;break;
            }
        }
        if(!h||h->rows<min_rows||h->rows>max_rows)return;
        if(!graph_){
            // Capture the current index once, lazily, only on an eligible probe.
            if(bind_failed_)return;
            try {
                std::unique_lock lock(state_.mutex,std::try_to_lock);
                if(!lock.owns_lock()||(state_.graph&&state_.graph!=&g)){bind_failed_=true;return;}
                state_.graph=&g;graph_=&g;index_=state_.index;
            }catch(...){bind_failed_=true;return;}
        }
        if(!index_||index_->predicate!=values[1])maybe_build(g,*h);
        probe.scope=this;probe.heat=h;probe.values=values;
        if(index_&&index_->graph==&g&&index_->predicate==values[1]){
            probe.looked_up=true;probe.answer=index_->contains(values[0],values[2]);
        }
        if(!probe.handled())probe.sampled=(h->probes%16)==0;
    }
    void record(Probe& p) noexcept {
        if(!p.heat||p.done)return;
        p.done=true;
        auto& h=*p.heat;
        h.probes=sat_add(h.probes,1);
        h.distinct|=std::uint64_t{1}<<(mix(key(p.values[0],p.values[2]))&63);
        if(p.sampled){h.samples=sat_add(h.samples,1);h.bytes=sat_add(h.bytes,p.sample.decoded_bytes);}
        if(p.looked_up){
            if(p.answer==Answer::Hit)h.hits=sat_add(h.hits,1);
            else if(p.answer==Answer::Miss)h.misses=sat_add(h.misses,1);
            else h.unknown=sat_add(h.unknown,1);
        }
    }
    void finish() noexcept {
        if(stop_.stop_requested()||!graph_)return;
        if(std::none_of(local_.begin(),local_.end(),[](const Heat& h){return h.probes!=0;}))return;
        try{
            std::unique_lock lock(state_.mutex,std::try_to_lock);
            if(!lock.owns_lock()||state_.graph!=graph_)return;
            for(const auto& h:local_)state_.merge(h);
            if(++state_.query_count==64)state_.complete_window();
        }catch(...){}
    }
private:
    void maybe_build(const Graph& g,const Heat& h) {
        // At most one admission check per predicate per query (including busy/failure).
        for(const auto p:attempted_)if(p==h.predicate)return;
        for(auto& p:attempted_)if(!p){p=h.predicate;break;}
        Heat candidate;std::uint64_t attempt_window=0;
        try{
            std::unique_lock lock(state_.mutex,std::try_to_lock);
            if(!lock.owns_lock()||state_.graph!=&g||state_.pending.predicate!=h.predicate||
               state_.pending.rows!=h.rows||state_.building.exchange(true,std::memory_order_acq_rel))return;
            candidate=state_.pending;state_.pending={};state_.last_attempt=state_.window;attempt_window=state_.window;
        }catch(...){return;}
        struct BuilderRelease {State& s;~BuilderRelease(){s.building.store(false,std::memory_order_release);}} done{state_};
        std::shared_ptr<Index> built;
        QueryProfile::Scan scanned;
        if(state_.budget->acquire()){
            struct Token {Budget& b;bool owns=true;~Token(){if(owns)b.release();}} token{*state_.budget};
            try {
                built=std::make_shared<Index>(h.predicate,static_cast<std::size_t>(h.rows),
                                              candidate.mean(),g,state_.budget);
                token.owns=false;
                Graph::Cursor cursor;cursor.reset(g,{0,h.predicate,0},false,&scanned);
                Triple t{};std::size_t rows=0;
                while(cursor.next(t)){
                    if((rows&127)==0&&stop_.stop_requested())throw std::runtime_error("query cancelled");
                    if(t[1]!=h.predicate||rows>=h.rows||!built->insert(t[0],t[2])){built.reset();break;}
                    ++rows;
                }
                if(built&&rows!=h.rows)built.reset();
            }catch(const std::bad_alloc&){built.reset();}
            catch(...){built.reset();if(stop_.stop_requested())throw;}
        }
        if(stop_.stop_requested())throw std::runtime_error("query cancelled");
        try{
            std::unique_lock lock(state_.mutex,std::try_to_lock);
            if(!lock.owns_lock()||state_.graph!=&g||state_.window!=attempt_window)return;
            state_.counters.build_rows=sat_add(state_.counters.build_rows,scanned.rows);
            state_.counters.build_bytes=sat_add(state_.counters.build_bytes,scanned.decoded_bytes);
            if(!built){state_.counters.build_failures=sat_add(state_.counters.build_failures,1);return;}
            if(state_.index)state_.counters.evictions=sat_add(state_.counters.evictions,1);
            state_.index=built;index_=std::move(built);state_.last_publish=state_.window;
            state_.counters.builds=sat_add(state_.counters.builds,1);
        }catch(...){}
    }
    State& state_;
    std::stop_token stop_;
    Scope* previous_;
    const Graph* seen_graph_=nullptr;
    const Graph* graph_=nullptr;
    bool bind_failed_=false;
    std::shared_ptr<const Index> index_;
    std::array<Heat,4> local_{};
    std::array<Id,4> attempted_{};
};
static_assert(sizeof(State)<2048);
} // namespace triplebit::detail::adaptive_point
