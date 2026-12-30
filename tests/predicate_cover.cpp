// Independent synthetic exact PCM correctness. No timing or production data.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/predicate_cover.hpp"
#include "storage/predicate_cover_test.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <limits>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

using triplebit::Id;
using Store=triplebit::Store;
using Graph=triplebit::detail::Graph;
using Session=triplebit::experimental::MemorySession;
using Kind=triplebit::detail::PcmPostingKind;
using Rows=std::vector<std::vector<std::string>>;
using Triple=std::array<std::string,3>;
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_PREDICATE_COVER
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
#ifndef TRIPLEBIT_PCM_DIAGNOSTIC
#error exact focused fixture requires uniform PCM diagnostics
#endif
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string term(const char* prefix,unsigned n){return std::string("<urn:")+prefix+std::to_string(n)+">";}
std::string hub(unsigned n){return term("hub",n);}
std::string pred(unsigned n){return term("p",n);}
std::string val(unsigned p,unsigned v){return "<urn:v"+std::to_string(p)+"-"+std::to_string(v)+">";}
const std::string seed="<urn:seed>",yes="<urn:yes>",ok="<urn:ok>",end="<urn:end>",order="<urn:order>",marker="<urn:marker>";
triplebit::Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
thread_local std::map<Id,Kind> observations;
thread_local bool expected_incoming=false;
void observe(Id id,bool incoming,Kind kind){
    need(incoming==expected_incoming,"actual grouped posting orientation");
    need(observations.emplace(id,kind).second,"one actual metadata cover per candidate");
}
struct ObservationScope {
    explicit ObservationScope(bool incoming){observations.clear();expected_incoming=incoming;triplebit::detail::pcm_posting_observer=observe;}
    ~ObservationScope(){triplebit::detail::pcm_posting_observer=nullptr;}
};
using Bytes=std::vector<std::uint8_t>;
bool kernel(std::uint64_t group,const Bytes& bits,const std::vector<Id>& req,std::stop_token stop={}){
    return triplebit::detail::compressed_predicate_cover(group,bits,req,stop);
}
void kernel_cases(){
    const auto M=std::numeric_limits<Id>::max();
    need(kernel(1,{0xc0|63,0xc0|63,0x80|1,0x09},{7,13,14,447,448,888,896,899}),"literal/fill and two run boundaries");
    need(!kernel(1,{0xc0|63,0xc0|63,0x80|1,0x09},{7,889}),"zero fill miss");
    need(!kernel(1,{0xc0|63},{6}),"implicit leading zero");
    need(!kernel(1,{0xc0|63},{448}),"implicit trailing zero");
    need(kernel(M/7U,{static_cast<std::uint8_t>((1U<<(M%7U+1))-1U)},{M-3,M}),"max uint32 literal");
    need(!kernel(M/7U,{1},{M}),"max uint32 absent bit");
    need(kernel(0,{0x7e},{1,6}),"first group avoids zero sentinel");
    need(kernel(0,{},{}),"empty cover");
    bool invalid=false;try{kernel(1,{0x80},{7});}catch(const std::logic_error&){invalid=true;}
    need(invalid,"zero fill rejected");
    std::stop_source stop;stop.request_stop();bool cancelled=false;
    try{kernel(1,{0x7f},{7},stop.get_token());}catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
    need(cancelled,"kernel pre-cancel");
    std::mt19937 rng(0x50434d);
    for(unsigned trial=0;trial<1200;++trial){
        const std::uint64_t first=trial%2==0?1+rng()%100000:std::uint64_t(M/7U)-100;
        std::uint64_t g=first;Bytes bits;std::set<Id> set;
        for(unsigned i=0;i<16;++i){
            unsigned mode=rng()%3,run=mode==0?1:1+rng()%4;
            unsigned literal=mode==0?rng()%128:mode==1?0:127;
            bits.push_back(static_cast<std::uint8_t>(mode==0?literal:(mode==1?0x80:0xc0)|run));
            for(unsigned j=0;j<run;++j,++g)for(unsigned bit=0;bit<7;++bit)if(literal&(1U<<bit))set.insert(static_cast<Id>(g*7+bit));
        }
        std::vector<Id> existing(set.begin(),set.end());
        for(unsigned i=0;i<8;++i){
            std::vector<Id> req;for(unsigned j=0;j<i;++j)req.push_back(!existing.empty()&&rng()%3?existing[rng()%existing.size()]:static_cast<Id>((first+rng()%(g-first+2))*7+rng()%7));
            std::sort(req.begin(),req.end());req.erase(std::unique(req.begin(),req.end()),req.end());
            const bool want=std::all_of(req.begin(),req.end(),[&](Id id){return set.contains(id);});
            need(kernel(first,bits,req)==want,"random independent exact membership");
        }
    }
    std::cout<<"PCM kernel exact 9600 randomized + explicit boundaries\n";
}
struct Data {
    bool incoming=false;
    unsigned hubs=128,targets=4;
    std::vector<Triple> facts;
    std::set<Triple> unique;
    void add(std::string a,std::string p,std::string b){Triple t{std::move(a),std::move(p),std::move(b)};if(unique.insert(t).second)facts.push_back(std::move(t));}
    void edge(unsigned h,unsigned p,unsigned v){auto a=hub(h),b=val(p,v);if(incoming)std::swap(a,b);add(a,pred(p),b);}
    Data(bool in,bool packed,unsigned n=128,unsigned k=4,bool all=false,bool first_single=false,bool generations=false):incoming(in),hubs(n),targets(k){
        // Seed dictionary with predicate terms in compact known order
        // (Graph::build interns in input order), even for incoming case.
        for(unsigned p=0;p<k;++p)add("<urn:root>",order,pred(p));
        for(unsigned p=0;p<8;++p)add("<urn:root>",order,term("f",p));
        for(unsigned h=0;h<n;++h)add(hub(h),seed,yes);
        add(yes,end,ok);add(yes,marker,ok);
        for(unsigned h=0;h<n;++h){
            for(unsigned p=0;p<k;++p){
                if(all||h<n/2||p!=h%k){
                    edge(h,p,0);if(!(first_single&&h==0&&p==0))edge(h,p,1);
                }
            }
            if(packed)for(unsigned p=0;p<8;++p){
                if(incoming)add(val(90,p),term("f",p),hub(h));
                else add(hub(h),term("f",p),val(90,p));
            }
        }
        if(generations)for(unsigned i=0;i<8192;++i)add(term("bulk-a",i),"<urn:bulk>",term("bulk-b",i));
    }
    std::string input()const{std::ostringstream s;for(const auto& t:facts)s<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";return s.str();}
    Store store()const{std::istringstream s(input());return Store::build(s);}
    Graph graph()const{std::istringstream s(input());return Graph::build(s);}
    std::string chain()const{return "?hub <urn:seed> ?z . ?z <urn:end> <urn:ok> . ";}
    std::string leaf(unsigned p,const std::string& other)const{
        return incoming?other+" "+pred(p)+" ?hub . ":"?hub "+pred(p)+" "+other+" . ";
    }
    std::string bgp()const{auto s=chain();for(unsigned p=0;p<targets;++p)s+=leaf(p,"?l"+std::to_string(p));return s;}
    Rows bag(bool full=false)const{
        Rows out;
        for(unsigned h=0;h<hubs;++h){
            Rows current{{hub(h)}};
            for(unsigned p=0;p<targets;++p){
                Rows next;
                for(unsigned v=0;v<2;++v){
                    Triple t=incoming?Triple{val(p,v),pred(p),hub(h)}:Triple{hub(h),pred(p),val(p,v)};
                    if(!unique.contains(t))continue;
                    for(auto row:current){if(full)row.push_back(val(p,v));next.push_back(std::move(row));}
                }
                current=std::move(next);
            }
            out.insert(out.end(),current.begin(),current.end());
        }
        std::sort(out.begin(),out.end());return out;
    }
};
std::string full_query(const Data& d){
    auto q=std::string("SELECT ?hub");for(unsigned p=0;p<d.targets;++p)q+=" ?l"+std::to_string(p);
    return q+" { "+d.bgp()+" }";
}
triplebit::QueryProfile run(const Store& store,const std::string& text,const Rows& want,bool incoming,bool forced=false){
    ObservationScope scope(incoming);Rows actual;
    auto emit=[&](const Store::Row& row){actual.emplace_back(row.begin(),row.end());};
    const auto q=parse(text);
    auto p=forced?store.profile_join(q,Store::JoinAlgorithm::Candidate,emit):store.profile_runtime(q,emit);
    std::sort(actual.begin(),actual.end());need(actual==want,"exact projected RDF multiset");
    return p;
}
void target_profile(const triplebit::QueryProfile& p,unsigned targets,bool grouped){
    need(p.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,"actual natural/forced SemiJoin");
    need(p.patterns.size()==targets+2,"exact profile inventory");
    for(unsigned i=2;i<p.patterns.size();++i){
        const auto& scan=p.patterns[i].reduction;
        if(grouped)need(scan.opens==0&&scan.decoded_bytes==0,"metadata path no physical cursor/decode");
        else need(scan.opens>0,"legacy target physical cursor open");
    }
}
void exact_positive(bool incoming,bool packed){
    Data d(incoming,packed);auto st=d.store();
    for(bool forced:{false,true}){
        auto p=run(st,full_query(d),d.bag(true),incoming,forced);target_profile(p,4,enabled);
        if(enabled){
            need(observations.size()==128,"one native metadata cover per seed");
            for(auto [id,k]:observations){(void)id;need(k==(packed?Kind::Packed:Kind::Sparse),"actual posting representation, no inferred packing");}
        }else{
            need(observations.empty(),"no PCM calls when OFF");
            for(unsigned i=0;i<4;++i)need(p.patterns[i+2].reduction.opens==128-16*i,"exact baseline per-edge candidate count");
        }
    }
    auto distinct=d.bag();distinct.erase(std::unique(distinct.begin(),distinct.end()),distinct.end());
    auto p=run(st,"SELECT DISTINCT ?hub { "+d.bgp()+" }",distinct,incoming);target_profile(p,4,enabled);
    // A single projected seed constant permits exact LIMIT/OFFSET oracle
    // independent of final join iteration order.
    run(st,"SELECT ?z { "+d.bgp()+" } LIMIT 5 OFFSET 3",Rows(5,{yes}),incoming);
    {
        ObservationScope scope(incoming);
        auto ask=st.profile_runtime(parse("ASK { "+d.bgp()+" }"),[](const Store::Row&){});
        need(ask.output_rows==1,"ASK existence");
    }
    std::cout<<"PCM natural "<<(incoming?"OS":"SO")<<" "<<(packed?"packed":"sparse")<<" exact "<<d.bag(true).size()<<" rows\n";
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_PREDICATE_COVER
    auto g=d.graph();std::vector<Id> req;for(unsigned i=0;i<4;++i)req.push_back(g.lookup(pred(i)));
    std::sort(req.begin(),req.end());need(req.front()!=0,"known predicate IDs");
    for(unsigned h=0;h<128;++h){
        const auto id=g.lookup(hub(h));
        for(unsigned k=1;k<=4;++k){
            const auto view=std::span<const Id>(req.data(),k);
            const bool expected=std::all_of(view.begin(),view.end(),[&](Id p){return (incoming?g.eager_count(0,p,id):g.eager_count(id,p,0))>0;});
            need(g.eager_predicate_cover(id,incoming,view,{})==expected,"actual direct resolver vs exact degree");
        }
    }
    need(g.eager_predicate_cover(g.lookup(hub(0)),incoming,{},{}),"empty direct cover");
    need(!g.eager_predicate_cover(g.lookup(incoming?"<urn:root>":ok),incoming,req,{}),"absent posting exact");
    if(packed){
        auto eight=req;for(unsigned i=0;i<4;++i)eight.push_back(g.lookup(term("f",i)));
        std::sort(eight.begin(),eight.end());
        need(g.eager_predicate_cover(g.lookup(hub(0)),incoming,eight,{}),"actual exact eight packed requirements");
    }
    for(const auto bad:{std::vector<Id>{0},std::vector<Id>{req[0],req[0]},std::vector<Id>{req[1],req[0]},std::vector<Id>(9,req[0])}){
        bool refused=false;try{g.eager_predicate_cover(g.lookup(hub(0)),incoming,bad,{});}catch(const std::logic_error&){refused=true;}need(refused,"invalid direct cover rejected");
    }
#endif
}
void negative(){
    Data d(false,true);auto st=d.store();
    const auto projection="SELECT ?z { "+d.chain();
    auto zero=[&](const std::string& body){auto p=run(st,projection+body+" }",{},false);need(observations.empty(),"disqualifying shape no metadata cover");(void)p;};
    zero("?hub <urn:p0> ?hub . ?hub <urn:p1> ?a . ");
    zero("?hub <urn:p0> ?a . ?hub <urn:p1> ?a . ");
    zero("?a <urn:p0> ?hub . ?hub <urn:p1> ?b . ");
    {
        run(st,projection+"?hub <urn:p0> ?a . ?hub <urn:p1> ?b . ?hub <urn:p1> ?c . }",Rows(768,{yes}),false);
        need(observations.empty(),"duplicate required predicate fallback");
    }
    {
        run(st,projection+"?hub <urn:p0> ?a . ?hub <urn:p1> <urn:v1-0> . }",Rows(192,{yes}),false);
        need(observations.empty(),"constant opposite fallback");
    }
    {
        unsigned total=0;
        for(unsigned h=0;h<128;++h)if(h<64||h%4!=1){
            const auto n=std::count_if(d.facts.begin(),d.facts.end(),[&](const auto& t){return t[0]==hub(h);});
            total+=2*n;
        }
        run(st,projection+"?hub <urn:p1> ?a . ?hub ?p ?b . }",Rows(total,{yes}),false);
        need(observations.empty(),"variable predicate fallback");
    }
    {
        run(st,"SELECT ?z { "+d.bgp()+" ?w <urn:f0> ?x . ?w <urn:f1> ?y . } LIMIT 5",Rows(5,{yes}),false);
        need(observations.empty(),"non-final shared slot fallback");
    }
    {
        Data many(false,false,16,9,true);auto p=run(many.store(),"SELECT ?z { "+many.bgp()+" } LIMIT 5",Rows(5,{yes}),false);
        need(p.patterns[2].reduction.opens==16,"first edge of >8 group stays legacy");
        if(enabled){need(observations.size()==16,"exact tail8 admitted");for(auto [id,k]:observations){(void)id;need(k==Kind::Packed,"actual packed tail8");}}
        else need(observations.empty(),"OFF tail8 untouched");
    }
    {
        Data broad(false,false,4095,3,true);
        auto p=run(broad.store(),"SELECT ?z { "+broad.bgp()+" } LIMIT 5",Rows(5,{yes}),false);
        need(observations.empty(),"budget disallows partial group");
        need(p.patterns[2].reduction.opens==4095&&p.patterns[3].reduction.opens==4095&&p.patterns[4].reduction.opens==0,"exact legacy budget debit");
    }
    {
        std::stop_source stop;stop.request_stop();bool cancelled=false;
        try{st.profile_runtime(parse(full_query(d)),[](const Store::Row&){},1,stop.get_token());}catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
        need(cancelled,"query pre-cancel");
    }
    {
        std::stop_source stop;bool cancelled=false;unsigned rows=0;
        try{st.profile_join(parse(full_query(d)),Store::JoinAlgorithm::Candidate,[&](const Store::Row&){if(++rows==3)stop.request_stop();},stop.get_token());}
        catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
        need(cancelled&&rows==3,"query callback cancellation");
    }
}
void wide_sparse(){
#ifdef TRIPLEBIT_EXPERIMENTAL_MEMORY_PREDICATE_COVER
    for(bool incoming:{false,true}){
        std::ostringstream raw;
        auto edge=[&](unsigned i){if(incoming)raw<<val(i,0)<<' '<<pred(i)<<' '<<hub(0)<<" .\n";else raw<<hub(0)<<' '<<pred(i)<<' '<<val(i,0)<<" .\n";};
        for(unsigned i=0;i<7;++i)edge(i);
        for(unsigned i=0;i<8192;++i)raw<<term("wide-a",i)<<" <urn:wide> "<<term("wide-b",i)<<" .\n";
        edge(7);
        raw<<"<urn:root> <urn:order> <urn:absent-p> .\n";
        std::istringstream in(raw.str());auto g=Graph::build(in);
        std::vector<Id> required;for(unsigned i=0;i<8;++i)required.push_back(g.lookup(pred(i)));
        std::sort(required.begin(),required.end());
        const auto h=g.lookup(hub(0));
        {
            ObservationScope scope(incoming);
            need(g.eager_predicate_cover(h,incoming,required,{}),"exact wide sparse eight");
            need(observations.at(h)==Kind::Sparse,"actual seal budget sparse fallback");
        }
        required.back()=g.lookup("<urn:absent-p>");std::sort(required.begin(),required.end());
        need(!g.eager_predicate_cover(h,incoming,required,{}),"wide sparse late absent");
    }
#endif
}
Session::Staged stage(const Store& store,const std::string& request){std::istringstream in(request);return Session::stage(store,in,{});}
std::string data_update(const Triple& remove,const Triple& add){
    return "DELETE DATA { "+remove[0]+" "+remove[1]+" "+remove[2]+" . }; INSERT DATA { "+add[0]+" "+add[1]+" "+add[2]+" . }";
}
void generations(bool incoming){
    Data d(incoming,true,128,4,false,true,true);auto base=d.store();
    auto init=stage(base,"INSERT DATA { <urn:ok> <urn:marker> <urn:ok> . }");
    need(init.changes.deleted==0&&init.changes.inserted==1,"existing-ID freeze-eligible positive receipt");
    auto old=init.store;const auto before=d.bag(true);
    run(old,full_query(d),before,incoming);
    Triple remove=incoming?Triple{val(0,0),pred(0),hub(0)}:Triple{hub(0),pred(0),val(0,0)};
    Triple add=incoming?Triple{val(0,0),pred(0),hub(64)}:Triple{hub(64),pred(0),val(0,0)};
    auto changed=stage(old,data_update(remove,add));
    need(changed.changes.deleted==1&&changed.changes.inserted==1,"exact generation mutation receipt");
    need(d.unique.erase(remove)==1&&d.unique.insert(add).second,"independent generation oracle");
    const auto after=d.bag(true);need(after!=before,"actual output bag changes");
    run(old,full_query(d),before,incoming);run(changed.store,full_query(d),after,incoming);
    // Same subject/incoming singleton move separately exercises actual
    // absent/sparse resolution while old generations remain pinned.
    if(incoming){
        Data small(true,false,128,2,false,false,true);
        small.add(hub(128),seed,yes);small.add(hub(129),seed,yes);
        small.add(val(0,0),pred(0),hub(128));
        auto root=small.store();auto pinned=stage(root,"INSERT DATA { <urn:ok> <urn:marker> <urn:ok> . }");
        auto g=small.graph();const Id a=g.lookup(hub(128)),b=g.lookup(hub(129));
        const auto want=small.bag(true);
        run(pinned.store,full_query(small),want,true);
        if(enabled)need(observations.at(a)==Kind::Sparse&&observations.at(b)==Kind::Missing,"old singleton and absent posting resolution");
        auto newer=stage(pinned.store,data_update({val(0,0),pred(0),hub(128)},{val(0,0),pred(0),hub(129)}));
        need(newer.changes.deleted==1&&newer.changes.inserted==1,"same subject singleton move receipt");
        run(newer.store,full_query(small),want,true);
        if(enabled)need(observations.at(a)==Kind::Missing&&observations.at(b)==Kind::Sparse,"current singleton/absence resolve exactly");
        run(pinned.store,full_query(small),want,true);
        if(enabled)need(observations.at(a)==Kind::Sparse&&observations.at(b)==Kind::Missing,"pinned old resolver unchanged");
    }
}
void disk_fallback(){
    Data d(false,true);auto st=d.store();
    struct Temp{std::filesystem::path path;Temp(){std::random_device r;for(unsigned i=0;i<16;++i){path=std::filesystem::temp_directory_path()/("tb-pcm-"+std::to_string(r())+"-"+std::to_string(r()));if(std::filesystem::create_directory(path))return;}throw std::runtime_error("temporary scratch");}~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}} tmp;
    auto file=tmp.path/"graph.tb";st.save(file);
    std::istringstream extra(hub(64)+" "+pred(0)+" "+val(0,0)+" .\n");
    need(Store::edit_snapshot(file,extra,Store::Edit::Insert,64*1024*1024)==1,"WAL exact insert");
    d.unique.insert({hub(64),pred(0),val(0,0)});
    auto disk=Store::open_disk(file,64*1024*1024);
    auto p=run(disk,full_query(d),d.bag(true),false);
    need(p.actual_strategy!=triplebit::QueryPlan::Strategy::SemiJoin&&observations.empty(),"disk/WAL no PCM");
}
int main(){
    try{
        kernel_cases();
        for(bool incoming:{false,true}){exact_positive(incoming,true);exact_positive(incoming,false);generations(incoming);}
        negative();wide_sparse();disk_fallback();
        std::cout<<"PCM exact native focused qualification (not timing)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
