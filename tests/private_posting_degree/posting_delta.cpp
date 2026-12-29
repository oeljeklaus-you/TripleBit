// Private qualification only. Compile all translation units consistently
// with friend-only.patch; no product interface or benchmark.
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include "sparql/syntax.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>
#include <stop_token>

namespace {
using triplebit::Store;
using triplebit::Id;
using triplebit::experimental::MemorySession;
using Lex=std::array<std::string,3>;
using Facts=std::set<Lex>;
using QueryRows=std::vector<std::vector<std::string>>;
void need(bool b,const char* s){if(!b)throw std::runtime_error(s);}
std::string iri(std::string_view k,unsigned i){return "<urn:delta:"+std::string(k)+":"+std::to_string(i)+">";}
std::string nt(const Facts& facts){std::string body;for(auto& r:facts)body+=r[0]+" "+r[1]+" "+r[2]+" .\n";return body;}
std::string update(Store::Edit op,const Facts& f){return std::string(op==Store::Edit::Insert?"INSERT DATA {\n":"DELETE DATA {\n")+nt(f)+"}";}
triplebit::Query query(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
QueryRows rows(const Store& store,const std::string& q){
    QueryRows out;store.select(query(q),[&](const Store::Row& r){std::vector<std::string> v;for(auto x:r)v.emplace_back(x);out.push_back(std::move(v));});std::sort(out.begin(),out.end());return out;
}
Facts all(const Store& store){
    Facts facts;auto v=rows(store,"SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    for(auto& r:v){need(r.size()==3,"full row width");facts.insert({r[0],r[1],r[2]});}
    need(v.size()==facts.size()&&facts.size()==store.size(),"full RDF multiplicity");return facts;
}
Store build(const Facts& f){std::istringstream in(nt(f));return Store::build(in);}
Facts predicates(unsigned n){Facts f;for(unsigned i=0;i<n;++i)f.insert({"<urn:s>",iri("p",i),"<urn:o>"});return f;}
Facts pairs(unsigned first,unsigned count){Facts f;for(unsigned i=first;i<first+count;++i)f.insert({iri("s",i),"<urn:p>",iri("o",i)});return f;}
void refusal(auto action,std::string_view expected){bool refused=false;try{action();}catch(const std::runtime_error& e){refused=e.what()==expected;}need(refused,"exact refusal diagnostic");}
}

namespace triplebit::detail {
struct PostingDeltaTestAccess {
    using Degree=std::map<Id,Id>;
    using Logical=std::map<Id,Degree>;
    static Degree inspect(const Graph::Posting& p){
        Degree out;Graph::Posting::Iterator it;std::uint64_t total=0;Id previous=0;
        for(std::size_t rank=0;rank<p.size();++rank){const auto pred=it.next(p);need(pred>previous,"posting order");
            const auto value=p.bits.empty()?p.entries.at(rank).second:p.counts.at(rank);
            need(value&&p.degree(pred)==value&&out.emplace(pred,value).second,"posting rank/count");total+=value;previous=pred;}
        need(!it.next(p)&&total==p.total,"posting total/iterator end");
        need(!p.degree(0)&&(!out.contains(std::numeric_limits<Id>::max())?p.degree(std::numeric_limits<Id>::max())==0:true),"absent posting degree");return out;
    }
    static Logical logical(const Graph::Postings& source){Logical out;for(auto& [id,p]:source){need(id!=0&&p.size()!=0,"empty/invalid posting");out.emplace(id,inspect(p));}return out;}
    static void cursor_exact(const Graph& graph,const Facts& f,Triple filter){
        Facts want,got;for(const auto& t:f){bool pass=true;for(unsigned i=0;i<3;++i)if(filter[i]&&graph.lookup(t[i])!=filter[i])pass=false;if(pass)want.insert(t);}
        Graph::Cursor cursor;cursor.reset(graph,filter);Triple t;std::size_t n=0;
        while(cursor.next(t)){Lex r{std::string(graph.term(t[0])),std::string(graph.term(t[1])),std::string(graph.term(t[2]))};need(got.insert(r).second,"cursor duplicate");++n;}
        need(got==want&&n==want.size(),"exact SO/OS/unbound predicate cursor");
    }
    static void graph_exact(const Graph& graph,const Facts& f){
        Logical out,in;for(auto& t:f){const auto a=graph.lookup(t[0]),p=graph.lookup(t[1]),z=graph.lookup(t[2]);need(a&&p&&z,"expected dictionary term missing");++out[a][p];++in[z][p];}
        need(logical(graph.outgoing_)==out&&logical(graph.incoming_)==in&&graph.size()==f.size(),"independent outgoing/incoming RDF posting oracle");
        cursor_exact(graph,f,{0,0,0});
        // Exercise first/last full endpoint and each of their exact degrees.
        for(const auto* map:{&out,&in})if(!map->empty()){
            for(auto endpoint:{map->begin()->first,map->rbegin()->first}){
                const bool incoming=map==&in;cursor_exact(graph,f,incoming?Triple{0,0,endpoint}:Triple{endpoint,0,0});
                for(auto [p,n]:map->at(endpoint))need(graph.eager_count(incoming?0:endpoint,p,incoming?endpoint:0)==n,"exact endpoint/predicate degree");
            }
        }
    }
    static Graph graph(const Facts& f){std::istringstream in(nt(f));return Graph::build(in);}
    static bool compressed(const Graph& g,bool incoming,std::string_view term){
        const auto id=g.lookup(term);const auto& map=incoming?g.incoming_:g.outgoing_;const auto it=map.find(id);need(it!=map.end(),"expected endpoint posting absent");return !it->second.bits.empty();
    }
    static void artificial(){
        for(bool sparse:{false,true}){
            Graph::Posting p;Degree expected;
            for(Id i=1;i<=12;++i){const Id id=sparse?i*100000000U:i;const Id n=1+i%5;expected[id]=n;p.entries.emplace_back(id,n);p.total+=n;}
            p.seal();need((!p.bits.empty())!=sparse,"dense/literal representation precondition");need(inspect(p)==expected,"dense/sparse artificial degree oracle");
            need(p.degree(sparse?100000001U:13)==0,"absent predicate rank");
        }
    }
    using Edits=std::vector<std::pair<Store::Edit,Facts>>;
    static Graph delta_case(const Graph& source,const Facts& old,const Edits& ops,bool eligible,std::size_t old_entries_expected=std::numeric_limits<std::size_t>::max()){
        auto next=source,full=source;Facts want=old;Graph::PostingDelta delta;
        const auto old_out=logical(source.outgoing_),old_in=logical(source.incoming_);
        for(const auto& [op,changes]:ops){std::uint64_t count=0;for(auto& t:changes)count+=op==Store::Edit::Insert?want.insert(t).second:want.erase(t);
            std::istringstream a(nt(changes)),b(nt(changes));need(next.apply_changes(a,op,nullptr,{},&delta)==count&&full.apply_changes(b,op)==count,"exact changed row counts");}
        need(logical(next.outgoing_)==old_out&&logical(next.incoming_)==old_in,"collector prematurely modified postings");
        const auto applied=next.apply_posting_delta(delta,{});need(applied==eligible,"deterministic cap outcome");
        if(old_entries_expected!=std::numeric_limits<std::size_t>::max())need(delta.old_entries==old_entries_expected,"exact old posting cap accounting");
        if(!applied){need(logical(next.outgoing_)==old_out&&logical(next.incoming_)==old_in,"cap modified old postings before fallback");next.rebuild_postings();}
        full.rebuild_postings();graph_exact(source,old);graph_exact(next,want);graph_exact(full,want);
        need(logical(next.outgoing_)==logical(full.outgoing_)&&logical(next.incoming_)==logical(full.incoming_),"incremental vs full exact postings");return next;
    }
    static void dense_and_edges(){
        const auto d=predicates(12);auto seed=graph(d);
        need(compressed(seed,false,"<urn:s>")&&compressed(seed,true,"<urn:o>"),"dense graph compressed precondition");
        auto remaining=d;Facts deleted;for(unsigned i=0;i<5;++i){Lex r{"<urn:s>",iri("p",i),"<urn:o>"};deleted.insert(r);remaining.erase(r);}
        auto shrunk=delta_case(seed,d,{{Store::Edit::Delete,deleted}},true,24);
        need(!compressed(shrunk,false,"<urn:s>")&&!compressed(shrunk,true,"<urn:o>"),"7-entry literal transition");
        auto restored=delta_case(shrunk,remaining,{{Store::Edit::Insert,deleted}},true,14);
        need(compressed(restored,false,"<urn:s>")&&compressed(restored,true,"<urn:o>"),"12-entry reseal transition");
        const Facts start{{"<urn:a>","<urn:p>","<urn:b>"},{"<urn:b>","<urn:p>","<urn:c>"}};
        const Facts remove{{"<urn:a>","<urn:p>","<urn:b>"},{"<urn:b>","<urn:p>","<urn:c>"}};
        const Facts add{{"<urn:b>","<urn:q>","<urn:b>"},{"<urn:b>","<urn:q>","<urn:z>"},{"<urn:new>","<urn:r>","<urn:z>"}};
        auto simple=graph(start);auto edited=delta_case(simple,start,{{Store::Edit::Delete,remove},{Store::Edit::Insert,add}},true);
        const auto a=edited.lookup("<urn:a>");need(!edited.outgoing_.contains(a)&&!edited.incoming_.contains(edited.lookup("<urn:c>")),"removed endpoint must erase posting");
        need(!edited.buckets_.contains(edited.lookup("<urn:p>")),"last predicate erased");
        auto net=delta_case(simple,start,{{Store::Edit::Delete,remove},{Store::Edit::Insert,remove}},true,0);graph_exact(net,start);
        // Real sparse graph: filler predicate IDs separate selected predicates.
        Facts sparse;for(unsigned i=0;i<12;++i){sparse.insert({"<urn:ss>",iri("sparse-p",i),"<urn:oo>"});for(unsigned j=0;j<600;++j)sparse.insert({iri("filler",i*600+j),iri("fill-p",i*600+j),iri("fill-o",i*600+j)});}
        // Build in explicit interleaved source order, not lexical set order.
        std::ostringstream text;for(unsigned i=0;i<12;++i){text<<"<urn:ss> "<<iri("sparse-p",i)<<" <urn:oo> .\n";for(unsigned j=0;j<600;++j)text<<iri("filler",i*600+j)<<' '<<iri("fill-p",i*600+j)<<' '<<iri("fill-o",i*600+j)<<" .\n";}
        std::istringstream in(text.str());auto sparse_graph=Graph::build(in);graph_exact(sparse_graph,sparse);need(!compressed(sparse_graph,false,"<urn:ss>")&&!compressed(sparse_graph,true,"<urn:oo>"),"sparse graph literal precondition");
        delta_case(sparse_graph,sparse,{{Store::Edit::Delete,Facts{{"<urn:ss>",iri("sparse-p",0),"<urn:oo>"}}}},true);
    }
    static void caps_and_invalid(){
        for(unsigned n:{4096U,4097U}){const auto f=predicates(n);auto g=graph(f);delta_case(g,f,{{Store::Edit::Delete,Facts{{"<urn:s>",iri("p",0),"<urn:o>"}}}},n==4096,n==4096?8192:4097);}
        const Facts empty;const auto seed=graph(empty);delta_case(seed,empty,{{Store::Edit::Insert,pairs(0,2048)}},true,0);
        delta_case(seed,empty,{{Store::Edit::Insert,pairs(0,2049)}},false,0);
        delta_case(seed,empty,{{Store::Edit::Insert,pairs(0,1025)},{Store::Edit::Insert,pairs(1025,1025)}},false,0);
        Graph bad=seed;Graph::PostingDelta invalid;invalid.size=1;invalid.entries[0]={false,1,2,-1};
        bool underflow=false;try{(void)bad.apply_posting_delta(invalid,{});}catch(const std::logic_error& e){underflow=std::string_view(e.what())=="posting delta degree overflow";}need(underflow,"degree invariant must throw, never fallback");
        const Facts f{{"<urn:s>","<urn:p>","<urn:o>"}};const auto original=graph(f);auto corrupt=original;auto s=corrupt.lookup("<urn:s>");++corrupt.outgoing_.at(s).total;
        Graph::PostingDelta d;d.size=1;d.entries[0]={false,s,corrupt.lookup("<urn:p>"),1};bool total=false;try{(void)corrupt.apply_posting_delta(d,{});}catch(const std::logic_error& e){total=std::string_view(e.what())=="posting delta old total mismatch";}need(total,"bad old total must throw");
        auto cancelled=original;Graph::PostingDelta pending;std::istringstream input("<urn:s> <urn:p> <urn:o> .\n");need(cancelled.apply_changes(input,Store::Edit::Delete,nullptr,{},&pending)==1,"private staged delete");std::stop_source stop;stop.request_stop();refusal([&]{(void)cancelled.apply_posting_delta(pending,stop.get_token());},"query cancelled");graph_exact(original,f);
    }
};
}

namespace {
using Path=MemorySession::PostingPath;
MemorySession::Staged stage(const Store& old,const std::string& body,bool delta,std::stop_token stop={}){std::istringstream in(body);return MemorySession::stage(old,in,stop,delta);}
void control(const Store& old,const Facts& before,const std::string& body,const Facts& expected,std::uint64_t inserted,std::uint64_t deleted,Path want){
    const auto a=stage(old,body,false),b=stage(old,body,true);need(a.posting_path==(inserted||deleted?Path::Full:Path::Unchanged)&&b.posting_path==want,"exact stage path enum");
    for(const auto* x:{&a,&b})need(x->changes.inserted==inserted&&x->changes.deleted==deleted&&all(x->store)==expected,"stage exact counts/graph");
    need(all(old)==before,"old Store pinned across stage") ;
    QueryRows outgoing,incoming,groups,join;
    std::map<std::string,std::uint64_t> counts;
    for(const auto& t:expected){
        ++counts[t[1]];
        if(t[0]=="<urn:s>")outgoing.push_back({t[1],t[2]});
        if(t[2]=="<urn:o>")incoming.push_back({t[0],t[1]});
        if(t[0]=="<urn:s>"&&t[1]=="<urn:p>")for(const auto& z:expected)if(z[0]==t[2]&&z[1]=="<urn:q>")join.push_back({t[2],z[2]});
    }
    for(const auto& [p,n]:counts)groups.push_back({p,"\""+std::to_string(n)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>"});
    const std::array<std::string,4> queries{"SELECT ?p ?o WHERE { <urn:s> ?p ?o }","SELECT ?s ?p WHERE { ?s ?p <urn:o> }","SELECT ?p (COUNT(*) AS ?n) WHERE { ?s ?p ?o } GROUP BY ?p","SELECT ?x ?y WHERE { <urn:s> <urn:p> ?x . ?x <urn:q> ?y }"};
    std::array<QueryRows,4> oracle{std::move(outgoing),std::move(incoming),std::move(groups),std::move(join)};
    for(unsigned i=0;i<oracle.size();++i){std::sort(oracle[i].begin(),oracle[i].end());need(rows(a.store,queries[i])==oracle[i]&&rows(b.store,queries[i])==oracle[i],"independent SELECT/COUNT/group/join oracle");}
    for(auto& f:expected){const auto ask=query("ASK { "+f[0]+" "+f[1]+" "+f[2]+" }");need(a.store.ask(ask)&&b.store.ask(ask),"exact ASK present");if(expected.size()>64)break;}
    need(!a.store.ask(query("ASK { <urn:absent> <urn:p> <urn:o> }"))&&!b.store.ask(query("ASK { <urn:absent> <urn:p> <urn:o> }")),"exact missing ASK");
}
// Exact parser-workspace fixture. Absolute one-letter scheme avoids
// BASE/prefix expansion; one group and template per operation, no paths,
// collections, blanks, nesting, WHERE or variables. Every integer is unique.
constexpr std::string_view compact_subject="<u:s>",compact_predicate="<u:p>";
constexpr std::string_view integer_suffix="\"^^<http://www.w3.org/2001/XMLSchema#integer>";
constexpr std::size_t parser_cap=4*1024*1024;
static_assert(sizeof(triplebit::Query::Step)<=416);
static_assert(sizeof(triplebit::Query::Group)<=64);
static_assert(sizeof(triplebit::detail::UpdateOperation)<=1024);
static_assert(sizeof(triplebit::detail::UpdateTemplate)<=64);
std::string compact_insert(unsigned begin,unsigned count){
    std::string body="INSERT DATA { <u:s> <u:p> ";
    for(unsigned i=begin;i<begin+count;++i){
        if(i!=begin)body+=',';
        body+=std::to_string(i);
    }
    return body+" . }";
}
Facts compact_facts(unsigned count){
    Facts facts;
    for(unsigned i=0;i<count;++i)
        facts.insert({std::string(compact_subject),std::string(compact_predicate),
                      "\""+std::to_string(i)+std::string(integer_suffix)});
    need(facts.size()==count,"unique numeric RDF terms");
    return facts;
}
void compact_workspace(const std::string& body,unsigned pairs,unsigned ops){
    // Exact charge sites: syntax.cpp Lexer::pull (64/byte), updates(),
    // group(), property_list() (one step + subject/predicate text per
    // comma item), collect_update_template() (empty default graph).
    const auto bytes=64*body.size()+pairs*(4*sizeof(triplebit::Query::Step)+
        8*(compact_subject.size()+compact_predicate.size()))+
        ops*(4*sizeof(triplebit::detail::UpdateOperation)+
             4*(sizeof(triplebit::Query::Group)+sizeof(triplebit::Query::Step))+
             2*sizeof(triplebit::detail::UpdateTemplate));
    need(bytes<=parser_cap,"compact fixture exceeds exact parser workspace");
    // Independently parse under the unchanged product cap and assert every
    // operation and typed term shape before any Store mutation.
    std::istringstream in(body);
    const auto parsed=triplebit::detail::parse_updates(in,triplebit::detail::UpdateTargets::SingleGraph,parser_cap);
    need(parsed.size()==ops,"compact parser operation count");
    Facts actual;
    for(const auto& op:parsed){
        need(op.data_clause&&!op.where&&op.writes.size()==1&&op.writes.begin()->first.empty(),
             "compact parser scope");
        const auto& block=op.writes.begin()->second;
        need(block.remove.empty()&&block.insert.size()==pairs/ops,"compact parser per-op count");
        for(const auto& t:block.insert){
            need(!t.subject.variable&&!t.predicate.variable&&!t.object.variable,"ground compact terms");
            need(actual.insert({t.subject.text,t.predicate.text,t.object.text}).second,"duplicate compact term");
        }
    }
    need(actual==compact_facts(pairs),"exact compact parser typed RDF");
}
void parser_refusal(const std::string& body){
    for(bool delta:{false,true}){
        const Store old;
        bool refused=false;
        try{(void)stage(old,body,delta);}catch(const std::runtime_error& e){
            const std::string_view message=e.what();
            refused=message.starts_with("line ")&&message.ends_with(": SPARQL Update request exceeds its parser workspace");
        }
        need(refused&&all(old).empty(),"verbose parser cap or pinned graph changed");
    }
}
void stage_controls(){
    const Facts before{{"<urn:s>","<urn:p>","<urn:o>"},{"<urn:o>","<urn:q>","<urn:z>"}};const auto old=build(before);
    control(old,before,"INSERT DATA { <urn:s> <urn:p> <urn:o> . <urn:s> <urn:p> <urn:o> . }",before,0,0,Path::Unchanged);
    control(old,before,"DELETE DATA { <urn:unknown> <urn:unknown-p> <urn:unknown-o> . }",before,0,0,Path::Unchanged);
    Facts after=before;after.erase({"<urn:s>","<urn:p>","<urn:o>"});after.insert({"<urn:s>","<urn:p>","<urn:s>"});after.insert({"<urn:s>","<urn:p>","<urn:x>"});
    control(old,before,"DELETE DATA { <urn:s> <urn:p> <urn:o> . }; INSERT DATA { <urn:s> <urn:p> <urn:s> . <urn:s> <urn:p> <urn:x> . }",after,2,1,Path::Incremental);
    control(old,before,"DELETE DATA { <urn:s> <urn:p> <urn:o> . }; INSERT DATA { <urn:s> <urn:p> <urn:o> . }",before,1,1,Path::Incremental);
    // Preserve the original rejected verbose requests as parser controls.
    for(unsigned n:{2048U,2049U})parser_refusal(update(Store::Edit::Insert,pairs(0,n)));
    parser_refusal(update(Store::Edit::Insert,pairs(0,1025))+"; "+update(Store::Edit::Insert,pairs(1025,1025)));
    // Same requested-cap edges and cumulative two-operation boundary with
    // compact, independently validated typed terms. No cap is changed.
    for(unsigned n:{2048U,2049U}){
        const auto body=compact_insert(0,n);
        compact_workspace(body,n,1);
        control(Store{},Facts{},body,compact_facts(n),n,0,n==2048?Path::Incremental:Path::RequestedCap);
    }
    {
        const auto body=compact_insert(0,1025)+"; "+compact_insert(1025,1025);
        compact_workspace(body,2050,2);
        control(Store{},Facts{},body,compact_facts(2050),2050,0,Path::RequestedCap);
    }
    for(unsigned n:{4096U,4097U}){const auto before=predicates(n);auto after=before;const Facts del{{"<urn:s>",iri("p",0),"<urn:o>"}};after.erase(*del.begin());control(build(before),before,update(Store::Edit::Delete,del),after,0,1,n==4096?Path::Incremental:Path::EndpointCap);}
    // Numeric shorthand and explicit xsd:integer are the same RDF term;
    // lexical "01" is deliberately distinct, not conflated by value.
    const std::string integer="<http://www.w3.org/2001/XMLSchema#integer>";
    const Facts numeric{{"<urn:s>","<urn:p>","\"1\"^^"+integer},{"<urn:s>","<urn:p>","\"01\"^^"+integer}};
    control(Store{},Facts{},"INSERT DATA { <urn:s> <urn:p> 1 . <urn:s> <urn:p> \"1\"^^"+integer+" . <urn:s> <urn:p> \"01\"^^"+integer+" . }",numeric,2,0,Path::Incremental);
    // Request-local blank labels may differ across arms. Check isomorphism
    // via exact distinct blank identities and stable linked predicates.
    for(bool delta:{false,true}){
        const auto a=stage(Store{},"INSERT DATA { _:same <urn:p> <urn:o> . _:same <urn:q> <urn:z> . }",delta);
        const auto b=stage(a.store,"INSERT DATA { _:same <urn:p> <urn:o> . _:same <urn:q> <urn:z> . }",delta);
        const auto q="SELECT ?s WHERE { ?s <urn:p> <urn:o> . ?s <urn:q> <urn:z> . }";const auto x=rows(a.store,q),y=rows(b.store,q);
        need(a.changes.inserted==2&&b.changes.inserted==2&&x.size()==1&&y.size()==2&&y[0].size()==1&&y[1].size()==1&&y[0]!=y[1]&&y[0][0].starts_with("_:")&&y[1][0].starts_with("_:")&&a.store.size()==2&&b.store.size()==4,"blank scoped node isomorphism");
        need(a.posting_path==(delta?Path::Incremental:Path::Full)&&b.posting_path==(delta?Path::Incremental:Path::Full),"blank stage path");
    }
    for(bool delta:{false,true}){
        bool unsupported=false;try{(void)stage(old,"INSERT DATA { <urn:x> <urn:p> <urn:z> . }; CLEAR DEFAULT",delta);}catch(const std::invalid_argument&){unsupported=true;}need(unsupported&&all(old)==before,"unsupported trailing operation published");
        std::stop_source stop;stop.request_stop();refusal([&]{(void)stage(old,"INSERT DATA { <urn:x> <urn:p> <urn:z> . }",delta,stop.get_token());},"query cancelled");need(all(old)==before,"cancelled stage published");
    }
}
}
int main(){try{
    // Private harness starts only after the supervisor binds the direct pidfd.
    std::array<char,6> admission{};
    need(static_cast<bool>(std::cin.read(admission.data(),admission.size()))&&std::string_view(admission.data(),admission.size())=="START\n","expected START");
    std::cout<<"READY posting-delta-test-v1\n"<<std::flush;
    need(static_cast<bool>(std::cout),"READY write failed");
    triplebit::detail::PostingDeltaTestAccess::artificial();
    triplebit::detail::PostingDeltaTestAccess::dense_and_edges();
    triplebit::detail::PostingDeltaTestAccess::caps_and_invalid();stage_controls();
    std::cout<<"PASS exact posting delta caps, reseal, SO/OS, stage/fallback, pinned, blank, numeric and errors\n"<<std::flush;
    need(static_cast<bool>(std::cout),"PASS write failed");
    std::string gate;need(static_cast<bool>(std::getline(std::cin,gate))&&gate=="EXIT","expected EXIT");
    return 0;
}catch(const std::exception& e){std::cerr<<"posting delta HOLD: "<<e.what()<<'\n';return 1;}}
