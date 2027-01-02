// Diagnostic-only validation of c488 authoritative stage/rebuild. Never product write path.
#pragma once
#include "graph.hpp"
#include "sparql/syntax.hpp"
#include <algorithm>
#include <array>
#include <limits>
#include <map>
#include <stdexcept>
#include <vector>
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY)
#error "SIGA diagnostic first role requires P1/B1/S2 absent (including =0)"
#endif
namespace triplebit::detail {
struct SigaStage1aDiagnostic {
    using Key=std::array<Id,3>; // predicate, subject, object
    enum class Fault { None, Witness, Mutation, Rebuilt };
    struct Injected final : std::runtime_error { Injected():std::runtime_error("SIGA diagnostic fault"){} };
    struct Trace {
        const Store* expected_store=nullptr;
        const Graph* before=nullptr;
        const Graph* private_graph=nullptr;
        Store::Edit action=Store::Edit::Insert;
        Fault fault=Fault::None;
        std::vector<Key> expected,actual;
        std::size_t raw_count=0,callbacks=0,grouped=0,groups=0,zero_groups=0,missing_groups=0,mutations=0;
        std::size_t so_rows=0,os_rows=0,rebuilds=0,touched=0,created=0,removed=0,sparse_before=0,packed_before=0,sparse_after=0,packed_after=0;
        bool entered=false,finished=false,noop=false,fired=false;
    };
    static inline thread_local Trace* active=nullptr;
    static void need(bool x,const char* msg){if(!x)throw std::logic_error(msg);}
    static const Graph& graph(const Store& s){return *s.graph_;}
    static Key lexical(const Graph& g,const std::array<std::string_view,3>& term){
        Key ids{};
        const std::array<unsigned,3> order{1,0,2};
        for(unsigned i=0;i<3;++i){
            const auto v=term[order[i]];
            need(v.size()>=3&&v.size()<=256&&v.front()=='<'&&v.back()=='>',"SIGA strict known IRI");
            need(std::all_of(v.begin()+1,v.end()-1,[](unsigned char c){return c>32&&c<127&&std::string_view("<>\\\"{}|^`").find(static_cast<char>(c))==std::string_view::npos;}),"SIGA exact ASCII IRI spelling");
            const Id id=g.lookup(v);need(id!=0&&id<g.dictionary_view().size()&&g.term(id)==v,"SIGA exact known lexical ID");ids[i]=id;
        }return ids;
    }
    static void canonicalize(std::vector<Key>& v){std::sort(v.begin(),v.end());v.erase(std::unique(v.begin(),v.end()),v.end());}
    struct Arm {
        explicit Arm(Trace& t){need(active==nullptr&&t.expected_store&&!t.entered&&!t.private_graph&&t.raw_count>0&&t.raw_count<=64&&!t.expected.empty()&&t.expected.size()<=t.raw_count,"SIGA exact fixture arm");active=&t;}
        ~Arm(){active=nullptr;}
        Arm(const Arm&)=delete; Arm& operator=(const Arm&)=delete;
    };
    static bool eager(const Graph& g){
        return !g.on_disk()&&!g.has_dataset_blanks()&&g.canonical_terms_&&g.wal_terms_.size()==0&&g.disk_changes_.size()==0&&g.disk_insertions_==0&&!g.overlay_estimates_;
    }
    struct Lease {
        Trace* t=nullptr;
        Lease(const Store& current,const Graph& base,Graph& next,const std::vector<UpdateOperation>& ops){
            auto* a=active;if(!a)return;
            need(a->expected_store==&current&&!a->entered&&!a->private_graph&&&base!=&next&&eager(base)&&eager(next),"SIGA bound private stage");
            need(ops.size()==1&&ops[0].action==UpdateOperation::Action::Modify&&ops[0].scope==UpdateOperation::Scope::Graph&&!ops[0].silent&&ops[0].data_clause&&!ops[0].where&&ops[0].read_graph.empty()&&!ops[0].reads_named&&ops[0].writes.size()==1&&ops[0].writes.begin()->first.empty(),"SIGA exact single DATA");
            const auto& block=ops[0].writes.begin()->second;
            const bool ins=a->action==Store::Edit::Insert;
            const auto& rows=ins?block.insert:block.remove;
            need((ins?block.remove:block.insert).empty()&&rows.size()==a->raw_count&&rows.size()<=64,"SIGA one raw side cardinality");
            std::vector<Key> expected;expected.reserve(rows.size());
            for(const auto& r:rows){
                need(!r.subject.variable&&!r.predicate.variable&&!r.object.variable,"SIGA ground data");
                expected.push_back(lexical(base,{r.subject.text,r.predicate.text,r.object.text}));
            }
            canonicalize(expected);need(expected==a->expected,"SIGA independent complete parsed set");
            for(const auto& k:expected){
                for(auto d:{false,true}){const auto* p=base.posting(d?base.incoming_:base.outgoing_,k[d?2:1]);need(!p||p->size()<=4096,"SIGA bounded old posting fanout");}
            }
            need(base.dictionary_view()==next.dictionary_view()&&base.ids_==next.ids_&&base.size()==next.size(),"SIGA private initial dictionary/count");
            a->before=&base;a->private_graph=&next;a->entered=true;t=a;
        }
        ~Lease(){if(t)t->private_graph=nullptr;}
        Lease(const Lease&)=delete;Lease& operator=(const Lease&)=delete;
    };
    static Trace* for_graph(const Graph& g){
        return active&&active->private_graph==&g?active:nullptr;
    }
    static void inject(Trace& t,Fault f){if(t.fault==f){t.fired=true;throw Injected{};}}
    static void callback(Graph& g,Store::Edit edit,std::string_view name){
        if(auto* t=for_graph(g)){need(name.empty()&&edit==t->action&&t->callbacks==0,"SIGA exact callback");++t->callbacks;}
    }
    static void groups(Graph& g,const Graph::TripleGroups& groups,Store::Edit edit,const std::ostream* journal,bool encoder){
        if(auto* t=for_graph(g)){
            need(t->callbacks==1&&t->grouped==0&&edit==t->action&&!journal&&!encoder,"SIGA private no journal/blank encoder");
            std::vector<Key> actual;actual.reserve(t->expected.size());
            for(const auto& [p,rows]:groups)for(const auto& [s,o]:rows){need(actual.size()<64,"SIGA grouped bound");actual.push_back({p,s,o});}
            need(actual==t->expected&&g.dictionary_view()==t->before->dictionary_view()&&g.ids_==t->before->ids_,"SIGA complete grouped witness before mutation");
            ++t->grouped;inject(*t,Fault::Witness);
        }
    }
    static void missing(Graph& g,Id,const std::vector<Pair>& rows){
        if(auto* t=for_graph(g)){need(t->grouped==1&&t->action==Store::Edit::Delete&&!rows.empty(),"SIGA exact missing bucket");++t->groups;++t->missing_groups;++t->zero_groups;}
    }
    static void group(Graph& g,Id p,const std::vector<Pair>& requested,const std::vector<Pair>& old,const std::vector<Pair>& next){
        if(auto* t=for_graph(g)){
            need(t->grouped==1&&std::adjacent_find(old.begin(),old.end(),std::greater_equal<>{})==old.end()&&std::adjacent_find(next.begin(),next.end(),std::greater_equal<>{})==next.end(),"SIGA sorted original/merged rows");
            ++t->groups;
            const bool ins=t->action==Store::Edit::Insert;
            need(ins?next.size()>=old.size():old.size()>=next.size(),"SIGA exact edit sign");
            auto count=ins?next.size()-old.size():old.size()-next.size(), prior=t->actual.size();
            for(const auto& [s,o]:requested){
                const Pair row{s,o};const bool present=std::binary_search(old.begin(),old.end(),row);
                if(present==!ins){need(t->actual.size()<64,"SIGA actual delta bound");t->actual.push_back({p,s,o});}
            }
            need(t->actual.size()-prior==count,"SIGA exact group cardinality");if(!count)++t->zero_groups;
        }
    }
    static void mutated(Graph& g){if(auto* t=for_graph(g)){++t->mutations;inject(*t,Fault::Mutation);}}
    static void rebuilt_block(Graph& g,bool outgoing,std::size_t n){if(auto* t=for_graph(g)){auto& total=outgoing?t->so_rows:t->os_rows;need(n<=std::numeric_limits<std::size_t>::max()-total,"SIGA row sum");total+=n;}}
    static void rebuilt(Graph& g){if(auto* t=for_graph(g)){need(t->rebuilds++==0,"SIGA one authoritative rebuild");}}
    static void result(Graph& g,const Store::UpdateResult& result){
        if(auto* t=for_graph(g)){
            const auto n=t->actual.size();const bool ins=t->action==Store::Edit::Insert;
            need(t->grouped==1&&t->callbacks==1&&t->groups>0&&t->groups==t->zero_groups+t->mutations&&result.inserted==(ins?n:0)&&result.deleted==(ins?0:n),"SIGA exact actual result");
            need(ins?n<=std::numeric_limits<std::uint64_t>::max()-t->before->size():n<=t->before->size(),"SIGA checked old count");
            need(g.size()==(ins?t->before->size()+n:t->before->size()-n),"SIGA exact new count");
            if(!n){need(!t->rebuilds&&!t->so_rows&&!t->os_rows,"SIGA true no-op before rebuild");t->noop=true;t->finished=true;}
        }
    }
    static std::vector<Pair> decode(const Graph::Posting* p){
        if(!p)return {};
        need(p->size()>0&&p->size()<=4160,"SIGA bounded posting fanout");
        std::vector<Pair> out;out.reserve(p->size());
        std::uint64_t sum=0;Id previous=0;
        auto emit=[&](std::uint64_t key,Id count){
            need(key>previous&&key<=std::numeric_limits<Id>::max()&&count&&count<=std::numeric_limits<std::uint64_t>::max()-sum,"SIGA exact posting ID/count");
            previous=static_cast<Id>(key);sum+=count;out.emplace_back(previous,count);
        };
        if(p->bits.empty()){
            need(p->counts.empty()&&p->first_group==0,"SIGA sparse shape");
            for(auto [id,count]:p->entries)emit(id,count);
        }else{
            need(p->entries.empty()&&p->counts.size()>=8&&p->bits.size()<p->counts.size()*sizeof(Id),"SIGA compressed shape");
            constexpr auto max_group=std::uint64_t{std::numeric_limits<Id>::max()}/7;
            std::uint64_t group=p->first_group;std::size_t rank=0;
            auto literal=[&](unsigned bits){
                need(bits&&group<=max_group,"SIGA exact group");
                for(unsigned bit=0;bit<7;++bit)if(bits&(1u<<bit)){need(rank<p->counts.size(),"SIGA checked rank");emit(group*7+bit,p->counts[rank++]);}
                ++group;
            };
            for(unsigned code:p->bits){
                if(code<0x80u)literal(code);
                else{
                    const auto run=code&0x3fu;need(run&&group<=max_group&&run<=max_group+1-group,"SIGA checked fill");
                    if(code&0x40u){need(std::size_t(run)*7<=p->counts.size()-rank,"SIGA checked one fill");for(unsigned i=0;i<run;++i)literal(127);}
                    else group+=run;
                }
            }
            need(rank==p->counts.size(),"SIGA exact consumed rank");
        }
        need(out.size()==p->size()&&sum==p->total,"SIGA exact posting total");
        Graph::Posting::Iterator it;
        for(auto [id,count]:out)need(it.next(*p)==id&&p->degree(id)==count,"SIGA iterator and degree equality");
        need(it.next(*p)==0,"SIGA exact iterator exhaustion");return out;
    }
    static void finish(Graph& g){
        if(auto* t=for_graph(g)){
            need(!t->actual.empty()&&t->rebuilds==1&&t->so_rows==g.size()&&t->os_rows==g.size(),"SIGA authoritative full 2N rebuild");
            std::map<std::pair<bool,Id>,std::map<Id,std::int64_t>> changes;
            const std::int64_t delta=t->action==Store::Edit::Insert?1:-1;
            for(auto k:t->actual){changes[{false,k[1]}][k[0]]+=delta;changes[{true,k[2]}][k[0]]+=delta;}
            need(changes.size()<=128,"SIGA bounded touched endpoints");
            for(const auto& [endpoint,edits]:changes){
                const auto [incoming,id]=endpoint;
                const auto* old=t->before->posting(incoming?t->before->incoming_:t->before->outgoing_,id);
                const auto* now=g.posting(incoming?g.incoming_:g.outgoing_,id);
                auto old_rows=decode(old);std::map<Id,std::int64_t> counts;
                for(auto [p,n]:old_rows)counts[p]=n;
                for(auto [p,n]:edits)counts[p]+=n;
                Graph::Posting expected;
                for(auto [p,n]:counts){need(n>=0&&n<=std::numeric_limits<Id>::max(),"SIGA exact count range");if(n){expected.entries.emplace_back(p,static_cast<Id>(n));expected.total+=static_cast<std::uint64_t>(n);}}
                const auto rows=decode(now);
                need(expected.entries==rows&&bool(now)==!rows.empty()&&(!now||now->total==expected.total),"SIGA exact touched posting vs authoritative rebuild");
                if(now){expected.seal();need(expected.entries==now->entries&&expected.counts==now->counts&&expected.bits==now->bits&&expected.first_group==now->first_group,"SIGA canonical seal raw equality");}
                ++t->touched;if(!old&&now)++t->created;if(old&&!now)++t->removed;
                if(old)(old->bits.empty()?t->sparse_before:t->packed_before)++;
                if(now)(now->bits.empty()?t->sparse_after:t->packed_after)++;
            }
            inject(*t,Fault::Rebuilt);t->finished=true;
        }
    }
};
} // namespace triplebit::detail
