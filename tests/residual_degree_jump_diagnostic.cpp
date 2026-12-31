// Isolated validation-only diagnostic source candidate; not compiled or executed.
// Requires the two uniform friend declarations in Store and Graph described in DESIGN-V2.md.
// No product execution call site, no result returned to planner or executor.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include <algorithm>
#include <cstdint>
#include <cmath>
#include <istream>
#include <limits>
#include <memory>
#include <optional>
#include <stdexcept>
#include <utility>
#include <array>
#include <string>
#include <string_view>
#include <vector>
#include <iostream>
#include <sstream>

// Preserve exact existing calibration fixture and its original 26-scene implementation.
#define main residual_overlap_calibration_unused_main
#include "residual_overlap_calibration.cpp"
#undef main

namespace triplebit::detail {
struct ResidualDegreeJumpDiagnostic {
    using U = std::uint64_t;
    using GraphPtr = std::shared_ptr<const Graph>;
    static constexpr auto maxu = std::numeric_limits<U>::max();
    static_assert(sizeof(Id) == 4);
    static_assert(Graph::block_rows == 1024);
    static_assert(Graph::Block::restart_interval == 8);

    enum class Status { Unknown, Exact };
    enum class Refusal { None, Scope, MissingStats, InvalidStats, Admission, Geometry, Budget, Posting, Degree, Overflow, Coverage };
    static const char* reason(Refusal r) {
        switch(r) {
        case Refusal::None:return "NONE"; case Refusal::Scope:return "SCOPE";
        case Refusal::MissingStats:return "MISSING_STATS"; case Refusal::InvalidStats:return "INVALID_STATS";
        case Refusal::Admission:return "ADMISSION"; case Refusal::Geometry:return "GEOMETRY";
        case Refusal::Budget:return "BUDGET"; case Refusal::Posting:return "POSTING";
        case Refusal::Degree:return "DEGREE"; case Refusal::Overflow:return "OVERFLOW";
        case Refusal::Coverage:return "COVERAGE"; }
        throw std::logic_error("unknown diagnostic reason");
    }
    struct Counters {
        U jumps=0, decoded_pairs=0, headers=0, bucket_attempts=0, bucket_calls=0;
        U endpoint_eq=0, endpoint_advance=0, endpoint_end=0;
        U predicate_lt=0, predicate_eq=0;
    };
    struct Result {
        Status status=Status::Unknown;
        Refusal refusal=Refusal::Scope;
        U rows=0; // never interpreted unless status == Exact; no executor action
        Counters counters{};
    };
    struct FreshOwner {
        const Store store;
        const GraphPtr pin;
        explicit FreshOwner(std::istream& is, std::size_t exact_predicate_cap,
                            std::stop_token stop)
            : store(Store::build_analyzed(is, exact_predicate_cap, stop)),
              pin(store.graph_) {
            require_same();
        }
        void require_same() const {
            if (!pin || store.graph_.get() != pin.get() ||
                store.graph_.owner_before(pin) || pin.owner_before(store.graph_))
                throw std::logic_error("diagnostic owner changed");
        }
    };

    static void cancellation(std::stop_token stop) {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    }
    static bool take(U& value, U maximum, U n=1) {
        if (value > maximum || n > maximum-value) return false;
        value += n;
        return true;
    }
    // Id{0} = exact absent; nullopt = Unknown. Never derive absence from cap.
    static std::optional<Id> bounded_degree(const Graph::Postings& m, Id key,
                                            Id predicate, Counters& c,
                                            std::stop_token stop) {
        cancellation(stop);
        if (!key || !predicate || !take(c.bucket_attempts,80)) return {};
        if (m.empty()) return Id{0};
        if (!m.bucket_count() || !take(c.bucket_calls,80)) return {};
        const auto bucket = m.bucket(key);
        if (bucket >= m.bucket_count()) return {};
        auto it = m.cbegin(bucket);
        const auto end = m.cend(bucket);
        const Graph::Posting* entry = nullptr;
        for (unsigned inspected=0;;) {
            if (!take(c.endpoint_end,720)) return {};
            if (it == end) return Id{0};
            if (inspected == 8) return {}; // no ninth dereference or equality
            cancellation(stop);
            ++inspected;
            if (!take(c.endpoint_eq,640)) return {};
            if (it->first == key) {
                entry = &it->second;
                break;
            }
            if (!take(c.endpoint_advance,640)) return {};
            ++it;
        }
        // V2 rejects every WAH record, not just long compressed ones.
        if (!entry || !entry->bits.empty() || entry->entries.size()>8 ||
            entry->entries.empty() || !entry->counts.empty())
            return {};
        std::size_t lo=0, hi=entry->entries.size();
        while (lo<hi) {
            if (!take(c.predicate_lt,320)) return {};
            const auto mid=lo+(hi-lo)/2;
            if (entry->entries[mid].first < predicate) lo=mid+1;
            else hi=mid;
        }
        if (lo==entry->entries.size()) return Id{0};
        if (!take(c.predicate_eq,80)) return {};
        if (entry->entries[lo].first != predicate) return Id{0};
        if (!entry->entries[lo].second) return {};
        return entry->entries[lo].second;
    }
    static bool valid_stats(const Graph::PredicateStats& s,
                            const Graph::EndpointStats& e,
                            const Graph::Bucket& b, Id predicate) {
        return s.predicate==predicate && s.rows==b.size && b.size>0 &&
               e.mode>0 && e.distinct>0 && e.distinct<=b.size &&
               e.peak>0 && e.peak<=b.size &&
               // Positive support: remaining distinct keys require one row each.
               U{e.distinct}-1 <= b.size-U{e.peak};
    }
    static bool direction_count(const Graph::Direction& d, U n) {
        return n>0 &&
               d.blocks.size()==n/Graph::block_rows+(n%Graph::block_rows!=0);
    }

    static bool touched_geometry(const Graph::Block& block, bool role, U expected_size,
                                 std::size_t row) {
        if (block.size!=expected_size || row>=block.size ||
            block.object_first!=role || !block.min_key ||
            block.min_key>block.max_key || block.bytes.empty()) return false;
        const auto restart_count=block.size/Graph::Block::restart_interval+
            (block.size%Graph::Block::restart_interval!=0);
        if (block.restarts.size()!=restart_count) return false;
        const auto restart=row/Graph::Block::restart_interval;
        return restart<block.restarts.size() &&
               block.restarts[restart]<block.bytes.size();
    }
    static bool geometry_controls() {
        Graph::Block block;
        block.size=1; block.object_first=false; block.min_key=1; block.max_key=1;
        block.bytes={0x01,0x80}; block.restarts={0};
        if (!touched_geometry(block,false,1,0)) return false;
        if (touched_geometry(block,true,1,0) || touched_geometry(block,false,2,0) ||
            touched_geometry(block,false,1,1)) return false;
        block.min_key=0;
        if (touched_geometry(block,false,1,0)) return false;
        block.min_key=2;
        if (touched_geometry(block,false,1,0)) return false;
        block.min_key=1; block.restarts.clear();
        if (touched_geometry(block,false,1,0)) return false;
        block.restarts={2};
        if (touched_geometry(block,false,1,0)) return false;
        block.restarts={0}; block.bytes.clear();
        return !touched_geometry(block,false,1,0);
    }

    // Only the separate fresh-owner fixture invokes this on admitted pair roles.
    // Caller gate verifies plain worker1 analyzed 3/4-BGP with no hub and
    // precisely one shared endpoint slot. Pair scope parameters are IDs
    // resolved from the same FreshOwner pin, never supplied statistics.
    static Result intersection(const FreshOwner& owner,
                               Id left, bool left_object,
                               Id right, bool right_object,
                               std::stop_token stop) {
        Result out{};
        const auto refuse=[&](Refusal why) { out.refusal=why; return out; };
        owner.require_same();
        cancellation(stop);
        const auto& g=*owner.pin;
        if (g.disk_ || !left || !right) return out;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        if (g.frozen_endpoints_ || !g.incoming_overrides_.empty()) return out;
#endif
        const auto* ls=g.statistics(left);
        const auto* rs=g.statistics(right);
        if (!ls || !rs) return refuse(Refusal::MissingStats);
        const auto li=g.buckets_.find(left), ri=g.buckets_.find(right);
        if (li==g.buckets_.end() || ri==g.buckets_.end()) return refuse(Refusal::InvalidStats);
        const auto* lb=&li->second;
        const auto* rb=&ri->second;
        const auto* l=left_object ? &ls->objects : &ls->subjects;
        const auto* r=right_object ? &rs->objects : &rs->subjects;
        if (!valid_stats(*ls,*l,*lb,left) || !valid_stats(*rs,*r,*rb,right)) return refuse(Refusal::InvalidStats);
        if (r->distinct<l->distinct) {
            std::swap(left,right); std::swap(left_object,right_object);
            std::swap(lb,rb); std::swap(l,r);
        }
        const U n=lb->size;
        if (l->distinct>40 || n/U{l->distinct}<8) return refuse(Refusal::Admission);
        const auto& source=left_object?lb->os:lb->so;
        const auto& target=right_object?rb->os:rb->so;
        if (!direction_count(source,n)||!direction_count(target,rb->size)) return refuse(Refusal::Geometry);
        const auto& source_postings=left_object?g.incoming_:g.outgoing_;
        const auto& target_postings=right_object?g.incoming_:g.outgoing_;
        U pos=0, answer=0;
        Id prior=0;
        while (pos<n) {
            cancellation(stop);
            if (!take(out.counters.jumps,40)) return refuse(Refusal::Budget);
            const U bi=pos/Graph::block_rows, row64=pos%Graph::block_rows;
            if (bi>=source.blocks.size()) return refuse(Refusal::Geometry);
            const auto row=static_cast<std::size_t>(row64);
            const auto& block=source.blocks[static_cast<std::size_t>(bi)];
            const auto remaining_from_block=n-(pos-row64);
            const U expected_size=std::min<U>(Graph::block_rows,remaining_from_block);
            if (!touched_geometry(block,left_object,expected_size,row))
                return refuse(Refusal::Geometry);
            Id key;
            if (row==0) {
                ++out.counters.headers;
                key=block.min_key;
            } else {
                const U units=row%Graph::Block::restart_interval+1;
                if (!take(out.counters.decoded_pairs,320,units)) return refuse(Refusal::Budget);
                key=block.at(row).first;
            }
            // Fresh eager encoding + exact source degree proves contiguous run.
            // Never swallow decoder exceptions as absence.
            if (key<=prior || key<block.min_key || key>block.max_key) return refuse(Refusal::Geometry);
            const auto d=bounded_degree(source_postings,key,left,out.counters,stop);
            if (!d) return refuse(Refusal::Posting);
            if (!*d || *d>n-pos || *d>l->peak) return refuse(Refusal::Degree);
            const auto e=bounded_degree(target_postings,key,right,out.counters,stop);
            if (!e) return refuse(Refusal::Posting);
            if (*e>r->peak) return refuse(Refusal::Degree);
            if (*e && U{*d}>maxu/U{*e}) return refuse(Refusal::Overflow);
            const U product=U{*d}*U{*e};
            if (product>maxu-answer) return refuse(Refusal::Overflow);
            answer+=product;
            pos+=*d;
            prior=key;
        }
        cancellation(stop);
        owner.require_same();
        if (pos!=n || out.counters.jumps!=l->distinct) return refuse(Refusal::Coverage);
        out.status=Status::Exact;
        out.refusal=Refusal::None;
        out.rows=answer;
        return out;
    }


    struct PairIds { Id first=0, second=0; bool first_object=false, second_object=false; U seed=0; };
    static bool plain_shape(const Query& q, std::size_t workers) {
        if (workers!=1 || q.form!=Query::Form::Select || q.group || q.has_dataset_clause() ||
            !q.order.empty() || !q.aggregates.empty() || !q.group_by.empty() ||
            !q.group_expressions.empty() || !q.having.empty() || q.trailing_values ||
            !q.select_expressions.empty() || !q.construct_template.empty() ||
            !q.describe_iris.empty() || q.distinct || q.limit || q.offset ||
            q.patterns.size()<3 || q.patterns.size()>4) return false;
        for(const auto& p:q.patterns)
            if(!p.subject.variable || !p.object.variable || p.predicate.variable ||
               p.subject.text==p.object.text) return false;
        // No common endpoint shared by every pattern (universal hub).
        for(const auto* v:{&q.patterns.front().subject,&q.patterns.front().object}) {
            bool hub=true;
            for(const auto& p:q.patterns)
                if(p.subject.text!=v->text && p.object.text!=v->text) { hub=false; break; }
            if(hub) return false;
        }
        return true;
    }
    static std::optional<PairIds> pair_ids(const FreshOwner& owner, const Query& q,
                                            std::size_t a, std::size_t b,
                                            const QueryPlan& plan) {
        owner.require_same();
        if(a>=q.patterns.size() || b>=q.patterns.size() || a==b ||
           a>=plan.patterns.size() || b>=plan.patterns.size()) return {};
        const auto& x=q.patterns[a]; const auto& y=q.patterns[b];
        const auto common=[&](const std::string& v) {
            return v==y.subject.text || v==y.object.text;
        };
        const bool cs=common(x.subject.text), co=common(x.object.text);
        if(cs==co) return {};
        const auto& shared=co?x.object.text:x.subject.text;
        const bool bo=shared==y.object.text;
        const auto& g=*owner.pin;
        if(g.on_disk())return {};
        const Id first=g.lookup(x.predicate.text),second=g.lookup(y.predicate.text);
        if(!first||!second)return {};
        const U A=g.eager_count(0,first,0),B=g.eager_count(0,second,0);
        if(!A||!B||A!=plan.patterns[a].estimated_rows||B!=plan.patterns[b].estimated_rows)return {};
        return PairIds{first,second,co,bo,std::min(A,B)};
    }
    static std::optional<U> sum(U x,U y) {
        if(y>maxu-x)return {};
        return x+y;
    }
    struct Once {
        unsigned attempts=0;
        Result run(const FreshOwner& owner,const PairIds& ids,std::stop_token stop={}) {
            if(attempts!=0) throw std::logic_error("second challenger refused");
            ++attempts;
            return intersection(owner,ids.first,ids.first_object,ids.second,ids.second_object,stop);
        }
    };
    static void counter_wire(const Counters& c) {
        std::cout<<c.jumps<<':'<<c.decoded_pairs<<':'<<c.headers<<':'<<c.bucket_attempts<<':'<<c.bucket_calls
            <<':'<<c.endpoint_eq<<':'<<c.endpoint_advance<<':'<<c.endpoint_end<<':'<<c.predicate_lt<<':'<<c.predicate_eq;
    }
    static bool counters_bounded(const Counters& c) {
        return c.jumps<=40&&c.decoded_pairs<=320&&c.headers<=c.jumps&&
            c.bucket_attempts<=80&&c.bucket_calls<=c.bucket_attempts&&
            c.endpoint_eq<=640&&c.endpoint_advance<=c.endpoint_eq&&c.endpoint_end<=720&&
            c.predicate_lt<=320&&c.predicate_eq<=80;
    }
    static bool actual_wah_source(const FreshOwner& owner,Id key) {
        owner.require_same();
        const auto& g=*owner.pin;
        const auto* record=g.posting(g.outgoing_,key); // diagnostic control only, not bounded path
        return record && !record->bits.empty();
    }
    static bool posting_controls() {
        // Test-only local containers, not a live graph; exact end vs cap at 8/9.
        Graph::Postings m;
        m.max_load_factor(1000.f); m.rehash(2);
        const Id missing=1;
        const auto bucket=m.bucket(missing), before=m.bucket_count();
        std::vector<Id> keys;
        for(Id k=2;k<10000&&keys.size()<9;++k) if(m.bucket(k)==bucket)keys.push_back(k);
        if(keys.size()!=9)return false;
        Graph::Posting entry; entry.total=1; entry.entries={{7,1}};
        for(unsigned i=0;i<8;++i)m.emplace(keys[i],entry);
        if(m.bucket_count()!=before)return false;
        Counters first;
        const auto absent=bounded_degree(m,missing,7,first,{});
        if(!absent||*absent||first.bucket_attempts!=1||first.bucket_calls!=1||
           first.endpoint_eq!=8||first.endpoint_advance!=8||first.endpoint_end!=9)return false;
        m.emplace(keys[8],entry);
        if(m.bucket_count()!=before)return false;
        Counters second;
        const auto unknown=bounded_degree(m,missing,7,second,{});
        if(unknown||second.bucket_attempts!=1||second.bucket_calls!=1||
           second.endpoint_eq!=8||second.endpoint_advance!=8||second.endpoint_end!=9)return false;
        Graph::Postings empty;
        Counters ec;
        const auto absent_empty=bounded_degree(empty,missing,7,ec,{});
        if(!absent_empty||*absent_empty||ec.bucket_attempts!=1||ec.bucket_calls!=0)return false;
        Graph::Postings raw;
        Graph::Posting small;small.total=8;
        for(Id k=1;k<=8;++k)small.entries.emplace_back(k,1);
        raw.emplace(1,small); Counters r8;
        const auto hit8=bounded_degree(raw,1,8,r8,{});
        if(!hit8||*hit8!=1||r8.predicate_lt>4||r8.predicate_eq!=1)return false;
        small.entries.emplace_back(9,1);small.total=9;raw.at(1)=small;
        Counters r9;
        if(bounded_degree(raw,1,9,r9,{})||r9.predicate_lt||r9.predicate_eq)return false;
        return true;
    }
};
} // namespace triplebit::detail

namespace {
using DJ=triplebit::detail::ResidualDegreeJumpDiagnostic;
using U=std::uint64_t;
using QP=triplebit::QueryPlan;
void dj_prefix(const Fixture& f,bool three,bool swapped,bool analyzed) {
    std::cout<<"DEGREE_JUMP "<<f.overlap<<' '<<f.inverse<<' '<<three<<' '<<swapped<<' '<<analyzed<<' ';
}
void bypass(const Fixture& f,bool three,bool swapped,bool analyzed,const char* why) {
    DJ::Once once;
    need(once.attempts==0,"no challenger on bypass");
    dj_prefix(f,three,swapped,analyzed);
    std::cout<<"UNKNOWN BYPASS "<<why<<" 0 NO_COMPARISON - - - - - - - - - ";
    DJ::counter_wire({});
    std::cout<<'\n';
}
void diagnostic(const DJ::FreshOwner& owner,const Fixture& f,bool swapped) {
    const auto query=f.chain(true,swapped);
    owner.require_same();
    const auto plan=owner.store.explain(query,1);
    owner.require_same();
    need(DJ::plain_shape(query,1)&&!DJ::plain_shape(query,2),"only natural worker1 plain no-hub 3/4 shape");
    const unsigned pi=swapped?1:0,qi=swapped?0:1;
    need(plan.strategy==Strategy::SemiJoin&&plan.workers==1&&plan.estimated_join&&
         plan.estimated_join->first==qi&&plan.estimated_join->second==2&&
         plan.first_pattern==qi&&plan.estimated_join->rows==1057,
         "baseline rounded EXPLAIN incumbent and planned first");
    const auto challenge=DJ::pair_ids(owner,query,pi,qi,plan);
    const auto incumbent=DJ::pair_ids(owner,query,qi,2,plan);
    need(challenge&&incumbent&&challenge->first==owner.pin->lookup(p)&&
         challenge->second==owner.pin->lookup(q)&&incumbent->first==challenge->second&&
         incumbent->second==owner.pin->lookup(r)&&
         challenge->first_object==!f.inverse&&challenge->second_object==f.inverse&&
         incumbent->first_object==!f.inverse&&incumbent->second_object==false&&
         challenge->seed==1057&&incumbent->seed==1057,"actual resolved pair IDs, roles and exact bucket seed");
    DJ::Once once;
    const auto result=once.run(owner,*challenge);
    need(once.attempts==1&&DJ::counters_bounded(result.counters),"single bounded challenger");
    owner.require_same();
    const auto expected=f.expected(true);
    // On these exact fixture domains, success is mandatory, not optional fallback.
    need(result.status==DJ::Status::Exact&&result.refusal==DJ::Refusal::None&&
         result.rows==expected.size()&&result.rows==1024ULL*f.overlap,"exact fresh owner weighted intersection");
    const auto& c=result.counters;
    need(c.jumps==33&&c.decoded_pairs==64&&c.headers==1&&c.bucket_attempts==66&&
         c.bucket_calls==66,"exact ordinal and attempted/actual bucket count");
    const auto challenge_cost=DJ::sum(challenge->seed,result.rows);
    const auto incumbent_cost=DJ::sum(incumbent->seed,plan.estimated_join->rows);
    need(challenge_cost&&incumbent_cost&&*incumbent_cost==2114&&
         *challenge_cost==1057+1024ULL*f.overlap,"checked integer comparison with rounded EXPLAIN");
    const bool hypothetical=*challenge_cost<*incumbent_cost;
    need(hypothetical==(f.overlap<32),"hypothetical strict comparison, no execution effect");
    dj_prefix(f,true,swapped,true);
    // Native exact pair IDs/roles and actual bucket-derived seeds; incumbent estimate
    // is explicitly rounded EXPLAIN value (not internal unrounded planner cost).
    std::cout<<"EXACT NATIVE NONE "<<once.attempts<<" ROUNDED_EXPLAIN_HYPOTHETICAL "
        <<challenge->first<<':'<<challenge->second<<':'<<challenge->first_object<<':'<<challenge->second_object<<' '
        <<incumbent->first<<':'<<incumbent->second<<':'<<incumbent->first_object<<':'<<incumbent->second_object<<' '
        <<challenge->seed<<' '<<incumbent->seed<<' '<<result.rows<<' '
        <<plan.estimated_join->rows<<' '<<*challenge_cost<<' '<<*incumbent_cost<<' '<<hypothetical<<' ';
    DJ::counter_wire(c);
    std::cout<<'\n';
}
void primitive(const char* label,unsigned degree1,unsigned degree2,unsigned target_degree,
               bool compressed,bool want_exact,DJ::Refusal reason) {
    const std::string h1="<urn:dj:h1>",h2="<urn:dj:h2>",
        pred1="<urn:dj:p>",pred2="<urn:dj:q>";
    std::ostringstream stream;
    Rows expected;
    auto add=[&](const std::string& s,const std::string& p,const std::string& o){stream<<s<<' '<<p<<' '<<o<<" .\n";};
    for(unsigned x=0;x<2;++x) {
        const auto& h=x?h2:h1;
        const unsigned d=x?degree2:degree1;
        if(!d)continue;
        for(unsigned i=0;i<d;++i)add(h,pred1,term(x?"dj-a2":"dj-a1",i));
        for(unsigned j=0;j<target_degree;++j)add(h,pred2,term(x?"dj-b2":"dj-b1",j));
        for(unsigned i=0;i<d;++i)for(unsigned j=0;j<target_degree;++j)
            expected.push_back({h,term(x?"dj-a2":"dj-a1",i),term(x?"dj-b2":"dj-b1",j)});
    }
    if(compressed)for(unsigned i=0;i<8;++i)add(h1,term("dj-extra",i),term("dj-v",i));
    std::istringstream input(stream.str());
    const DJ::FreshOwner owner(input,compressed?10:2,{});
    Query query;
    query.patterns={{{true,"h"},{false,pred1},{true,"a"}},
                    {{true,"h"},{false,pred2},{true,"b"}}};
    query.projection={"h","a","b"};
    Rows real,profiled;
    owner.require_same();
    owner.store.select_parallel(query,[&](const auto& x){capture(real,x);},1);
    const auto profile=owner.store.profile(query,[&](const auto& x){capture(profiled,x);},1);
    owner.require_same();
    need(real==profiled&&bag(real)==bag(expected)&&profile.output_rows==expected.size(),
         "primitive exact independent lexical bag and callback order");
    const DJ::PairIds ids{owner.pin->lookup(pred1),owner.pin->lookup(pred2),false,false,0};
    if(compressed) need(DJ::actual_wah_source(owner,owner.pin->lookup(h1)),"actual WAH source posting");
    DJ::Once once;
    const auto result=once.run(owner,ids);
    need(once.attempts==1&&DJ::counters_bounded(result.counters),"primitive bound");
    bool refused_second=false;
    try { (void)once.run(owner,ids); } catch(const std::logic_error&) { refused_second=true; }
    need(refused_second&&once.attempts==1,"second challenger rejected before native helper");
    need((result.status==DJ::Status::Exact)==want_exact&&result.refusal==reason,"primitive explicit refusal/exact");
    if(want_exact) {
        need(result.rows==expected.size()&&result.counters.jumps==2&&
             result.counters.bucket_attempts==4&&result.counters.bucket_calls==4,
             "primitive exact split run");
        if(degree1==1024)need(result.counters.headers==2&&result.counters.decoded_pairs==0,"exact boundary");
        if(degree1==1025)need(result.counters.headers==1&&result.counters.decoded_pairs==2,"split run crossing boundary");
    } else {
        need(result.rows==0,"Unknown no partial row count");
        if(reason==DJ::Refusal::Admission)need(result.counters.jumps==0&&result.counters.bucket_attempts==0,"early native refusal before work");
        if(compressed)need(result.counters.jumps==1&&result.counters.headers==1&&result.counters.decoded_pairs==0&&
                           result.counters.bucket_attempts==1&&result.counters.bucket_calls==1,"native WAH refusal before target probe");
    }
    std::cout<<"DEGREE_JUMP_PRIMITIVE "<<label<<' '<<(want_exact?"EXACT":"UNKNOWN")
        <<' '<<(want_exact?"NATIVE":"NATIVE_REFUSAL")<<' '<<DJ::reason(reason)
        <<' '<<expected.size()<<' '<<result.rows<<' '<<once.attempts<<' ';
    DJ::counter_wire(result.counters);std::cout<<'\n';
}
}
int main() {
    try {
        unsigned cases=0;
        for(unsigned overlap:{0U,1U,32U})for(bool inverse:{false,true}){
            const Fixture f(overlap,inverse);
            std::istringstream input(f.data);
            const DJ::FreshOwner owner(input,4,{});
            const auto& store=owner.store;
            need(store.size()==f.triples.size(),"exact resident graph size");
            Query all;all.patterns.push_back({{true,"s"},{true,"p"},{true,"o"}});all.projection={"s","p","o"};
            Rows graph;store.select(all,[&](const auto& row){capture(graph,row);});
            need(bag(std::move(graph))==f.triples,"actual entire graph membership");
            one_bound(store,p,!inverse,0,33);one_bound(store,p,!inverse,1,0);
            one_bound(store,q,inverse,1,33);one_bound(store,q,inverse,0,0);
            one_bound(store,p,!inverse,2,32);one_bound(store,q,inverse,2,overlap?32:0);
            for(bool three:{false,true})for(bool swapped:{false,true}){
                owner.require_same();
                run(store,f,three,swapped,true); // unchanged original 26-scene frame
                owner.require_same();
                if(three)diagnostic(owner,f,swapped);
                else bypass(f,three,swapped,true,"TWO_PATTERN");
                ++cases;
            }
            if(overlap==1&&!inverse){
                std::istringstream plain(f.data);auto ordinary=Store::build(plain);
                for(bool three:{false,true}){
                    run(ordinary,f,three,false,false);
                    bypass(f,three,false,false,"NO_STATS");
                    ++cases;
                }
            }
        }
        need(cases==26,"exact original scene count");
        std::cout<<"CALIBRATION_END "<<cases<<'\n';
        std::cout<<"DEGREE_JUMP_END "<<cases<<'\n';
        need(DJ::geometry_controls(),"invalid geometry conservative");
        need(DJ::posting_controls(),"bounded raw posting geometry/iteration");
        need(!DJ::sum(std::numeric_limits<U>::max(),1)&&DJ::sum(1,2)==3,
             "checked hypothetical cost arithmetic");
        std::cout<<"DEGREE_JUMP_PURE geometry posting arithmetic PASS\n";
        primitive("boundary",1024,8,1,false,true,DJ::Refusal::None);
        primitive("split",1025,8,1,false,true,DJ::Refusal::None);
        primitive("sparse",1,1,1,false,false,DJ::Refusal::Admission);
        primitive("wah",8,8,1,true,false,DJ::Refusal::Posting);
        std::cout<<"DEGREE_JUMP_PRIMITIVE_END 4\n";
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
