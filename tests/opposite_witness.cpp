// Exact independent opposite-degree witness qualification; no latency assertion.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "query/opposite_witness_test.hpp"
#include <cstdint>
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <map>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>

using Store=triplebit::Store;using Query=triplebit::Query;
using Triple=std::array<std::string,3>;using Rows=std::vector<std::vector<std::string>>;
#ifdef TRIPLEBIT_EXPERIMENTAL_OPPOSITE_DEGREE_WITNESS
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
void require(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string id(const char* p,unsigned n){return std::string("<urn:")+p+std::to_string(n)+">";}
Query parse(const std::string& q){std::istringstream s(q);return triplebit::parse_query(s);}
struct Fixture{
    explicit Fixture(bool reverse):incoming(reverse){}
    bool incoming;
    std::set<Triple> triples;
    std::string input;
    std::set<std::string> as,bs;
    std::set<std::pair<std::string,std::string>> edges;
    void add(std::string a,std::string p,std::string b){
        if(triples.insert({a,p,b}).second)input+=a+" "+p+" "+b+" .\n";
    }
    void edge(const std::string& a,const std::string& b){
        edges.emplace(a,b);
        if(incoming)add(a,"<urn:join>",b);else add(b,"<urn:join>",a);
    }
    std::string query()const{
        return std::string("SELECT ?a { ?a <urn:a-seed> <urn:yes> . ?b <urn:b-seed> <urn:yes> . ")+
            (incoming?"?a <urn:join> ?b }":"?b <urn:join> ?a }");
    }
    Rows expected()const{
        Rows result;for(const auto& [a,b]:edges)if(as.contains(a)&&bs.contains(b))result.push_back({a});
        std::sort(result.begin(),result.end());return result; // projection multiplicity preserved
    }
};
enum class Shape{Cluster,Sparse,Broad,Boundary};
Fixture old_fixture(bool incoming,Shape shape,bool omit_some_sparse_candidates=false,bool split_absent=false){
    Fixture f{incoming};
    unsigned nblocks=shape==Shape::Cluster?16:shape==Shape::Sparse?8:shape==Shape::Broad?4:2;
    const auto n=nblocks*1024;
    // Reserve B endpoint IDs in exactly ascending input order. Predicate and
    // dummy IDs only interrupt the first insertion, not B key ordering.
    for(unsigned j=0;j<n;++j)f.add(id("b",j),"<urn:id-seed>","<urn:dummy>");
    // A split-boundary B hub has over one block of false witnesses before
    // its late true witness. Intern outside IDs before the eight true A IDs.
    if(shape==Shape::Boundary)for(unsigned j=0;j<1500;++j)
        f.add(id("outside",j),"<urn:id-seed>","<urn:dummy>");
    for(unsigned j=0;j<8;++j){
        auto a=id("a",j);f.as.insert(a);f.add(a,"<urn:a-seed>","<urn:yes>");
    }
    for(unsigned j=0;j<n;++j){
        auto b=id("b",j);
        if(omit_some_sparse_candidates&&shape==Shape::Sparse&&j%1024==100)continue;
        f.edge(j%2==0&&!(shape==Shape::Boundary&&j==0)?id("a",(j/2)%8):"<urn:outsider>",b);
    }
    if(shape==Shape::Boundary){
        for(unsigned j=0;j<1500;++j)f.edge(id("outside",j),id("b",0));
        if(!split_absent)f.edge(id("a",0),id("b",0));
    }
    const auto candidate=[&](unsigned i){auto b=id("b",i);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");};
    for(unsigned j=0;j<nblocks;++j){
        if(shape==Shape::Cluster)for(unsigned k=128;k<256;++k)candidate(j*1024+k);
        if(shape==Shape::Sparse)for(unsigned k=0;k<8;++k)candidate(j*1024+100+64*k);
        if(shape==Shape::Broad)for(unsigned k=0;k<16;++k)candidate(j*1024+16+63*k);
    }
    if(shape==Shape::Boundary){candidate(0);for(unsigned j=20;j<83;++j)candidate(j);}
    return f;
}

using S=triplebit::detail::OppositeWitnessStage;
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
thread_local std::array<std::size_t,static_cast<unsigned>(S::EraseCheck)+1> counters{};
thread_local std::stop_source* cancel_probe=nullptr;
thread_local S cancel_stage=S::PostingCheck;
std::size_t c(S stage){return counters.at(static_cast<unsigned>(stage));}
struct Hook{
    decltype(triplebit::detail::opposite_witness_test_hook) old;
    Hook():old(triplebit::detail::opposite_witness_test_hook){
        counters.fill(0);
        triplebit::detail::opposite_witness_test_hook=[](S stage,std::size_t n){
            counters.at(static_cast<unsigned>(stage))+=n;
            if(cancel_probe&&stage==cancel_stage)cancel_probe->request_stop();
        };
    }
    ~Hook(){triplebit::detail::opposite_witness_test_hook=old;cancel_probe=nullptr;}
};
using Work=decltype(counters);
void require_work(const Work& expected){require(counters==expected,"exact physical route work");}
void emit_work(const char* kind,unsigned cls,bool incoming,std::size_t rows){
    std::cout<<kind<<" "<<cls<<" orientation "<<incoming<<" rows "<<rows
      <<" point "<<c(S::PointProbe)<<" posting "<<c(S::PostingCheck)<<" degree "<<c(S::DegreeRead)
      <<" decline "<<c(S::Decline)<<" admitted "<<c(S::Admitted)<<" reverse_open "<<c(S::ReverseOpen)
      <<" reverse_rows "<<c(S::ReverseRow)<<" membership "<<c(S::CurrentMembership)
      <<" unique "<<c(S::WitnessUnique)<<" erase "<<c(S::EraseCheck)<<"\n";
}
#endif

// Both orientations use the production runtime strategy, not a forced plan.
void shape_check(const Fixture& f,const char* kind,unsigned cls,std::size_t expected_rows,
                 std::array<std::size_t,10> on,std::array<std::size_t,10> off){
    std::istringstream in(f.input);const auto store=Store::build(in);const auto query=parse(f.query());
    const auto expected=f.expected();require(expected.size()==expected_rows,"structured fixture exact expected bag size");
    Rows result;
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
    {
        Hook hook;
#endif
        const auto profile=store.profile_runtime(query,[&](const Store::Row& r){result.emplace_back(r.begin(),r.end());});
        std::sort(result.begin(),result.end());
        require(result==expected && profile.actual_strategy==triplebit::QueryPlan::Strategy::SemiJoin,
                "normal SemiJoin exact independent projected bag");
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
        require_work(enabled?on:off);
        emit_work(kind,cls,f.incoming,result.size());
    }
    {
        Hook hook;
#endif
        result.clear();
        store.select(query,[&](const Store::Row& r){result.emplace_back(r.begin(),r.end());});
        std::sort(result.begin(),result.end());require(result==expected,"normal unprofiled exact bag");
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
        require_work(enabled?on:off);
    }
#endif
}

void old_checks(bool incoming){
    const std::array<Shape,6> shapes{Shape::Cluster,Shape::Sparse,Shape::Broad,Shape::Boundary,Shape::Sparse,Shape::Boundary};
    const std::array<unsigned,6> rows{1024,64,32,33,56,32};
    for(unsigned i=0;i<shapes.size();++i){
        auto f=old_fixture(incoming,shapes[i],i==4,i==5);
        const auto points=8+f.bs.size();
        shape_check(f,"old",i,rows[i],{points,1,1,1,0,0,0,0,0,0},{points,0,0,0,0,0,0,0,0,0});
    }
}
enum class NewShape{Positive,Outside,Duplicate,Cap30,Cap31,Cap48,Cap49,Cap64,Cap65,LargePosting,Tiny};
struct NewSpec{unsigned current,opposite,degree,unique,rows;bool admit,compressed;};
constexpr std::array<NewSpec,11> specs{{
    {64,8,8,8,8,true,false},
    {64,8,8,0,0,true,false},
    {128,8,16,2,16,true,false},
    {64,1,30,30,30,true,false},
    {64,1,31,31,31,false,false},
    {128,8,48,48,48,true,false},
    {128,8,49,49,49,false,false},
    {2048,8,64,64,64,true,false},
    {2048,8,65,65,65,false,false},
    {64,8,8,8,8,false,true},
    {63,8,8,8,8,false,false},
}};
Fixture positive_fixture(bool incoming,NewShape shape){
    Fixture f{incoming};const auto spec=specs[static_cast<unsigned>(shape)];
    for(unsigned j=0;j<spec.current;++j){auto b=id("b",j);f.bs.insert(b);f.add(b,"<urn:b-seed>","<urn:yes>");f.edge("<urn:outsider>",b);}
    for(unsigned j=0;j<spec.opposite;++j){auto a=id("a",j);f.as.insert(a);f.add(a,"<urn:a-seed>","<urn:yes>");
        if(spec.compressed)for(unsigned p=0;p<9;++p){
            if(incoming)f.add(a,id("extra-p",p),"<urn:x>");
            else f.add("<urn:x>",id("extra-p",p),a);
        }
    }
    for(unsigned j=0;j<spec.degree;++j){
        auto b=shape==NewShape::Outside?id("outside-b",j):id("b",shape==NewShape::Duplicate?j/spec.opposite:j);
        f.edge(id("a",j%spec.opposite),b);
    }
    return f;
}
void new_checks(bool incoming){
    for(unsigned i=0;i<specs.size();++i){
        const auto s=specs[i];auto f=positive_fixture(incoming,static_cast<NewShape>(i));
        const auto points=s.current+s.opposite;
        const bool tiny=s.current<64;
        const std::size_t checks=tiny?0:s.compressed?1:s.opposite;
        const std::size_t degrees=tiny||s.compressed?0:s.opposite;
        std::array<std::size_t,10> on{points,checks,degrees,tiny?0u:1u,0,0,0,0,0,0};
        if(s.admit)on={s.opposite,checks,degrees,0,1,s.opposite,s.degree,s.degree,s.unique,s.current};
        shape_check(f,"new",i,s.rows,on,{points,0,0,0,0,0,0,0,0,0});
    }
}
// Simple independent BGP multiset oracle for small negative-shape fixtures.
Rows oracle(const std::set<Triple>& triples,const Query& q){
    using Binding=std::map<std::string,std::string>;std::vector<Binding> states(1);
    for(const auto& p:q.patterns){
        std::vector<Binding> next;const std::array terms{p.subject,p.predicate,p.object};
        for(const auto& b:states)for(const auto& t:triples){
            auto copy=b;bool good=true;
            for(unsigned i=0;i<3;++i){
                if(!terms[i].variable)good=good&&terms[i].text==t[i];
                else{auto [pos,inserted]=copy.emplace(terms[i].text,t[i]);good=good&&(inserted||pos->second==t[i]);}
                if(!good)break;
            }
            if(good)next.push_back(std::move(copy));
        }
        states=std::move(next);
    }
    Rows result;for(const auto& b:states){auto& r=result.emplace_back();for(const auto& x:q.projection)r.push_back(b.at(x));}
    std::sort(result.begin(),result.end());return result;
}
void fallback_check(const Store& store,const Fixture& f,const std::string& text,bool disk=false){
    Query q=parse(text);Rows rows;
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
    Hook hook;
#endif
    auto emit=[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());};
    if(disk)store.profile_runtime(q,emit);else store.profile_join(q,Store::JoinAlgorithm::Candidate,emit);
    std::sort(rows.begin(),rows.end());require(rows==oracle(f.triples,q),"exact negative shape/disk bag");
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
    require(c(S::PostingCheck)==0&&c(S::DegreeRead)==0&&c(S::Admitted)==0&&c(S::ReverseRow)==0,
            "nonadmitted shape leaves original route");
#endif
}
void helper_check(){
#ifdef TRIPLEBIT_EXPERIMENTAL_OPPOSITE_DEGREE_WITNESS
    std::string triples="<urn:s> <urn:p> <urn:o> .\n<urn:s> <urn:p> <urn:x> .\n<urn:t> <urn:q> <urn:o> .\n";
    for(unsigned i=0;i<9;++i){triples+="<urn:h> "+id("hp",i)+" <urn:v> .\n";triples+="<urn:v> "+id("ip",i)+" <urn:h> .\n";}
    std::istringstream in(triples);const auto graph=triplebit::detail::Graph::build(in);
    const auto p=graph.lookup("<urn:p>"),s=graph.lookup("<urn:s>"),o=graph.lookup("<urn:o>"),h=graph.lookup("<urn:h>"),t=graph.lookup("<urn:t>");
    require(graph.eager_small_posting_degree(s,p,false)==2&&graph.eager_count(s,p,0)==2,"exact SO helper");
    require(graph.eager_small_posting_degree(o,p,true)==1&&graph.eager_count(0,p,o)==1,"exact OS helper");
    require(graph.eager_small_posting_degree(t,p,false)==0&&graph.eager_small_posting_degree(t,p,true)==0,
            "exact absent predicate and absent endpoint posting zero");
    require(!graph.eager_small_posting_degree(h,p,false)&&!graph.eager_small_posting_degree(h,p,true),
            "large or compressed posting declines without degree scan");
    require(!graph.eager_small_posting_degree(0,p,false)&&!graph.eager_small_posting_degree(s,0,false),
            "unbound helper decline");
#endif
}
int main(){
    try{
        for(bool incoming:{false,true}){old_checks(incoming);new_checks(incoming);}
        helper_check();
        auto f=positive_fixture(false,NewShape::Positive);std::istringstream in(f.input);const auto store=Store::build(in);
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> <urn:a0> }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> ?b }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b ?p ?a }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:missing> ?a }");
        fallback_check(store,f,"SELECT ?b { ?b <urn:b-seed> <urn:yes> . ?b <urn:join> ?a }");
        struct Temp{
            std::filesystem::path p;
            Temp(){auto root=std::filesystem::temp_directory_path();std::random_device rd;
                for(unsigned i=0;i<16;++i){auto t=root/("triplebit-ods-audit-"+std::to_string(rd())+"-"+std::to_string(i));
                    if(std::filesystem::create_directory(t)){p=std::move(t);return;}}
                throw std::runtime_error("scratch directory creation");}
            ~Temp(){std::error_code e;std::filesystem::remove_all(p,e);}
        } temp;
        auto path=temp.p/"graph.tb";store.save(path);
        std::istringstream change("<urn:b0> <urn:join> <urn:a1> .\n");
        require(Store::edit_snapshot(path,change,Store::Edit::Insert,64*1024*1024)==1,"actual overlay insertion");
        f.edge("<urn:a1>","<urn:b0>");const auto disk=Store::open_disk(path,64*1024*1024);
        fallback_check(disk,f,f.query(),true);
        auto positive=positive_fixture(false,NewShape::Positive);
        auto outside=positive_fixture(false,NewShape::Outside);
        std::istringstream pin(positive.input),oin(outside.input),empty("");
        const auto graph=Store::build(pin),nonmatch=Store::build(oin);
        triplebit::Dataset dataset(Store::build(empty));dataset.add_graph("<urn:g>",graph);dataset.add_graph("<urn:h>",nonmatch);
        const auto body=positive.query().substr(positive.query().find('{'));
        for(auto name:{"<urn:g>","<urn:h>","<urn:absent>"}){
            Rows rows;auto q=parse(std::string("SELECT ?a { GRAPH ")+name+" "+body+" }");
            dataset.select(q,[&](const Store::Row& r){rows.emplace_back(r.begin(),r.end());});
            std::sort(rows.begin(),rows.end());require(rows==(std::string_view(name)=="<urn:g>"?positive.expected():Rows{}),
                "named graph scope exact bag, no cross-graph witness");
        }
        const auto q=parse(positive.query());
        auto check_cancel=[&](std::stop_source& token){
            bool cancelled=false;std::size_t emitted=0;
            try{graph.select_parallel(q,[&](const Store::Row&){++emitted;},1,token.get_token());}
            catch(const std::runtime_error& e){cancelled=std::string(e.what())=="query cancelled";}
            require(cancelled&&emitted==0,"cancellation before output");
        };
        std::stop_source before;before.request_stop();check_cancel(before);
#ifdef TRIPLEBIT_OPPOSITE_WITNESS_WORK_COUNTERS
        if(enabled)for(auto stage:{S::PostingCheck,S::DegreeRead,S::Admitted,S::ReverseOpen,S::ReverseRow,S::CurrentMembership,S::WitnessUnique,S::EraseCheck}){
            Hook hook;std::stop_source during;cancel_probe=&during;cancel_stage=stage;check_cancel(during);
            require(c(stage)>0,"exact cancellation boundary reached");
        }
#endif
        std::cout<<"opposite degree witness exact qualification passed (no latency assertion)\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
