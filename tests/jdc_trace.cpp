#include <triplebit.hpp>
#ifdef TRIPLEBIT_JDC_TRACE
#include "query/jdc_trace.hpp"
#endif
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <iterator>
#include <tuple>
#include <string_view>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
namespace {
using triplebit::Store;using triplebit::Query;using triplebit::Id;
using Row=std::array<std::string,3>;using Data=std::vector<Row>;using Bag=std::vector<std::vector<std::string>>;
using Binding=std::map<std::string,std::string>;
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string iri(std::string prefix,unsigned i){return "<urn:jdc:"+std::move(prefix)+std::to_string(i)+">";}
std::string p(unsigned i){return iri("p",i);}
std::string var(unsigned i){return "?v"+std::to_string(i);}
void filler(Data& d,const std::string& hub,bool incoming,unsigned label){
    for(unsigned i=0;i<64;++i){auto other=iri("filler"+std::to_string(label)+":",i);
        d.push_back(incoming?Row{other,iri("f",i),hub}:Row{hub,iri("f",i),other});}
}
Data star(bool incoming,bool cheap,bool early){
    Data d;
    auto targets=[&]{for(unsigned h=0;h<8;++h)for(unsigned j=0;j<4;++j)for(unsigned k=0;k<5;++k){
        auto hub=iri("hub",h),o=iri("leaf"+std::to_string(j)+":"+std::to_string(h)+":",k);
        d.push_back(incoming?Row{o,p(j),hub}:Row{hub,p(j),o});}};
    if(early)targets();
    if(!cheap)for(unsigned h=0;h<8;++h)filler(d,iri("hub",h),incoming,h);
    if(!early)targets();
    return d;
}
std::string star_query(bool incoming,unsigned patterns=4){
    std::string q="SELECT ?hub";for(unsigned j=0;j<patterns;++j)q+=" "+var(j);q+=" WHERE { ";
    for(unsigned j=0;j<patterns;++j)q+=(incoming?var(j)+" "+p(j)+" ?hub":"?hub "+p(j)+" "+var(j))+" . ";
    return q+"}";
}
Data chain(){
    Data d;
    for(unsigned h=0;h<64;++h){filler(d,iri("b",h),false,h);filler(d,iri("c",h),false,100+h);}
    for(unsigned h=0;h<64;++h){d.push_back({iri("a",h),p(0),iri("b",h)});d.push_back({iri("b",h),p(1),iri("c",h)});d.push_back({iri("c",h),p(2),iri("d",h)});}
    return d;
}
std::string chain_query(){return "SELECT ?a ?b ?c ?d WHERE { ?a "+p(0)+" ?b . ?b "+p(1)+" ?c . ?c "+p(2)+" ?d }";}
Data zero_star(){
    Data d;for(unsigned h=0;h<4;++h)filler(d,iri("hub",h),false,h);
    for(unsigned h=0;h<4;++h)for(unsigned j=0;j<4;++j)for(unsigned k=0;k<(j==0?24:3);++k)
        if(!(h>=2&&j==3))d.push_back({iri("hub",h),p(j),iri("zero"+std::to_string(j)+":"+std::to_string(h)+":",k)});
    return d;
}
Data cycle(){
    Data d;for(unsigned i=0;i<16;++i)for(unsigned j=0;j<4;++j){
        d.push_back({iri("a",i),p(0),iri("b",(i+j)%16)});
        d.push_back({iri("b",i),p(1),iri("c",(i+j)%16)});
        d.push_back({iri("c",i),p(2),iri("a",(i+j)%16)});}
    return d;
}
std::string cycle_query(){return "SELECT ?a ?b ?c WHERE { ?a "+p(0)+" ?b . ?b "+p(1)+" ?c . ?c "+p(2)+" ?a }";}
Query parse(const std::string& q){std::istringstream in(q);return triplebit::parse_query(in);}
Store build(const Data& d){std::ostringstream text;for(const auto& t:d)text<<t[0]<<" "<<t[1]<<" "<<t[2]<<" .\n";std::istringstream in(text.str());return Store::build(in);}
Bag oracle(const Data& data,const Query& q){
    const std::set<Row> unique(data.begin(),data.end());
    std::vector<Binding> states(1);
    for(const auto& pat:q.patterns){
        const std::array terms{pat.subject,pat.predicate,pat.object};
        std::vector<const Row*> candidates;
        for(const auto& t:unique){bool ok=true;for(unsigned k=0;k<3;++k)if(!terms[k].variable&&terms[k].text!=t[k])ok=false;
            if(ok)candidates.push_back(&t);}
        std::vector<Binding> next;
        for(const auto& state:states)for(const auto* t:candidates){
            auto b=state;bool ok=true;for(unsigned k=0;k<3;++k)if(terms[k].variable){
                auto [i,added]=b.emplace(terms[k].text,(*t)[k]);if(!added&&i->second!=(*t)[k])ok=false;}
            if(ok)next.push_back(std::move(b));}
        states=std::move(next);need(states.size()<100000,"bounded diagnostic oracle");
    }
    Bag out;for(const auto& b:states){std::vector<std::string> row;for(const auto& v:q.projection)row.push_back(b.at(v));out.push_back(std::move(row));}
    std::sort(out.begin(),out.end());return out;
}
std::uint64_t fingerprint(const Bag& bag){
    std::uint64_t h=14695981039346656037ULL;
    auto one=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& r:bag){for(const auto& v:r){for(unsigned char c:v)one(c);one(0);}one(0xff);}
    return h;
}
void ids(const Data& d,std::ostream& out){
    std::map<std::string,Id> terms;Id next=1;std::set<std::array<Id,3>> rows;
    for(const auto& t:d){std::array<Id,3> row{};for(unsigned n=0;n<3;++n){
        auto [it,added]=terms.try_emplace(t[n],next);if(added)++next;row[n]=it->second;}rows.insert(row);}
    for(const auto& row:rows)out<<"R "<<row[0]<<" "<<row[1]<<" "<<row[2]<<"\n";
}
void one(const std::string& name,const Store& store,const Data& d,const std::string& qs,bool forced,bool disk,std::ostream& summary,std::ostream& raw){
    const auto q=parse(qs);const auto wanted=oracle(d,q);Bag actual;
    auto emit=[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());};
    const auto run=[&]{return forced?store.profile_join(q,Store::JoinAlgorithm::Indexed,emit):store.profile_runtime(q,emit,1);};
    // Same compiled diagnostic binary with trace inactive, then actual capture.
    const auto before=run();std::sort(actual.begin(),actual.end());need(actual==wanted,"exact baseline bag");actual.clear();
#ifdef TRIPLEBIT_JDC_TRACE
    triplebit::detail::jdc_trace::Trace trace;
    const auto after=[&]{triplebit::detail::jdc_trace::Capture capture(trace);return run();}();
    need(!trace.overflow,"bounded complete diagnostic trace");
#else
    const auto after=run();
#endif
    std::sort(actual.begin(),actual.end());
    need(actual==wanted&&before.actual_strategy==after.actual_strategy,"exact independent bag and unchanged actual strategy");
    if(forced&&!wanted.empty())need(after.actual_strategy==triplebit::QueryPlan::Strategy::IndexedJoin,"actual forced indexed route");
    summary<<name<<" "<<forced<<" "<<disk<<" "<<static_cast<unsigned>(after.actual_strategy)<<" "<<actual.size()<<" "<<fingerprint(actual)<<"\n";
#ifdef TRIPLEBIT_JDC_TRACE
    if(disk)need(trace.degrees.empty()&&trace.estimates.empty()&&trace.choices.empty(),"disk trace strictly excluded");
    if(name=="two-pattern"||name=="variable-predicate")need(trace.degrees.empty()&&trace.estimates.empty(),"ineligible join shape excluded");
    raw<<"CASE "<<name<<" "<<forced<<" "<<disk<<" "<<static_cast<unsigned>(after.actual_strategy)<<" "<<actual.size()<<" "<<fingerprint(actual)<<" "<<trace.joins<<" "<<trace.eligible<<" "<<trace.disk<<" "<<trace.shape<<" "<<trace.groups<<" "<<trace.forced<<" "<<trace.calls<<"\n";
    ids(d,raw);
    for(const auto& x:trace.degrees)raw<<"D "<<x.join<<" "<<x.call<<" "<<x.pattern<<" "<<x.incoming<<" "<<x.present<<" "<<x.endpoint<<" "<<x.predicate<<" "<<x.value<<" "<<x.compressed_bytes<<" "<<x.code_visits<<"\n";
    for(const auto& x:trace.estimates)raw<<"E "<<x.join<<" "<<x.call<<" "<<x.pattern<<" "<<x.values[0]<<" "<<x.values[1]<<" "<<x.values[2]<<" "<<x.count<<"\n";
    for(const auto& x:trace.choices)raw<<"C "<<x.join<<" "<<x.call<<" "<<x.pattern<<" "<<x.pattern_count<<"\n";
    raw<<"END\n";
#else
    (void)raw;
#endif
}
Data load(const std::filesystem::path& pth){
    std::ifstream in(pth);Data d;std::string s,p,o,dot;
    while(in>>s>>p>>o>>dot){need(dot=="."&&!s.empty()&&s.front()=='<'&&p.front()=='<'&&o.front()=='<',"exact shipped IRI fixture");d.push_back({s,p,o});}
    need(in.eof()&&d.size()==25,"complete shipped LUBM IRI fixture");return d;
}
std::string file(const std::filesystem::path& p){std::ifstream in(p);need(bool(in),"query file");return std::string(std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>());}
}
int main(int argc,char** argv){
    try{
        need(argc==4,"usage: output-directory LUBM-fixture-directory fresh-disk-path");
        std::filesystem::path out=argv[1],lubm=argv[2],disk=argv[3];need(!std::filesystem::exists(disk),"fresh disk fixture");
        std::ofstream summary(out/"bags.txt"),raw(out/"trace.tsv");need(bool(summary)&&bool(raw),"output files");
        for(const auto& x:std::array{std::tuple{"hot-out",false,false,false},std::tuple{"hot-in",true,false,false},std::tuple{"cheap-star",false,true,false},std::tuple{"early-target",false,false,true}}){
            const auto& [name,incoming,cheap,early]=x;const auto d=star(incoming,cheap,early);const auto s=build(d);
            one(name,s,d,star_query(incoming),true,false,summary,raw);
            if(std::string_view(name)=="hot-out")one("hot-natural",s,d,star_query(false),false,false,summary,raw);
        }
        const auto c=chain();one("low-hit-chain",build(c),c,chain_query(),true,false,summary,raw);
        const auto z=zero_star();one("zero-prune",build(z),z,star_query(false),true,false,summary,raw);
        const auto y=cycle();const auto ys=build(y);
        one("cycle-forced",ys,y,cycle_query(),true,false,summary,raw);
        one("cycle-natural",ys,y,cycle_query(),false,false,summary,raw);
        const auto tiny=star(false,true,false);const auto ts=build(tiny);
        one("two-pattern",ts,tiny,star_query(false,2),true,false,summary,raw);
        one("variable-predicate",ts,tiny,"SELECT ?hub ?p ?a ?b WHERE { ?hub ?p ?a . ?hub "+p(1)+" ?b . ?hub "+p(2)+" ?c }",true,false,summary,raw);
        const auto l=load(lubm/"fixture.nt");const auto ls=build(l);
        for(const auto* name:{"q2","q9","q9-bag"}){
            const auto q=file(lubm/(std::string(name)+".rq"));
            one(std::string("lubm-")+name+"-forced",ls,l,q,true,false,summary,raw);
            one(std::string("lubm-")+name+"-natural",ls,l,q,false,false,summary,raw);
        }
        ts.save(disk);const auto ds=Store::open_disk(disk,2*1024*1024);
        one("disk-excluded",ds,tiny,star_query(false),true,true,summary,raw);
        need(bool(summary)&&bool(raw),"complete diagnostics output");
        std::cout<<"PASS exact JDC native bags/route controls (trace-only, no timing/cache activation)\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
