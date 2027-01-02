#include "triplebit.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#if !defined(TRIPLEBIT_TEST_TLBC_FOCUSED) || TRIPLEBIT_TEST_TLBC_FOCUSED != 1
#error focused diagnostics required
#endif
namespace triplebit::detail {
void tlbc_reset_focused() noexcept;
std::array<std::uint64_t,6> tlbc_read_focused() noexcept;
}
using triplebit::Store;
using triplebit::Query;
using Rows=std::vector<std::vector<std::string>>;
void req(bool x,const char* why){if(!x)throw std::runtime_error(why);}
Query parse(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
Store build(const std::string& s){std::istringstream in(s);return Store::build(in);}
Rows sorted(Rows a){std::sort(a.begin(),a.end());return a;}
void append(Rows& out,const Store::Row& row){out.emplace_back(row.begin(),row.end());}
std::string iri(char c){return std::string("<urn:")+c+">";}
std::string val(const std::string& x){return "\""+x+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
const std::string body="?s <urn:p> ?x . ?s <urn:q> ?y . ?s <urn:v> ?v . ";
std::string query(std::string_view select,std::string_view filter,std::string_view extra=""){
    return "SELECT "+std::string(select)+" { "+body+std::string(filter)+" } "+std::string(extra);
}
Rows repeat(char c,size_t n){return Rows(n,{iri(c)});}
Rows all(){auto r=repeat('a',4);auto b=repeat('b',4),c=repeat('c',4);r.insert(r.end(),b.begin(),b.end());r.insert(r.end(),c.begin(),c.end());return r;}
void hex(std::string_view val){static constexpr char h[]="0123456789abcdef";for(unsigned char c:val){std::cout<<h[c>>4]<<h[c&15];}}
constexpr bool on=
#if defined(TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS) && TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS == 1
true;
#else
false;
#endif
void receipt(unsigned id,const Rows& rows,const std::array<std::uint64_t,6>& d){
    std::cout<<id<<' '<<rows.size();
    for(auto c:d)std::cout<<' '<<c;
    for(const auto& row:rows){std::cout<<" |"<<row.size();for(const auto& s:row){std::cout<<':'<<s.size()<<':';hex(s);}}
    std::cout<<'\n';
}
enum Mode{Normal,Workers,Profile,CancelPre,CancelAfter,ThrowAfter};
void run(unsigned id,const Store& s,Query q,Rows want,std::array<std::uint64_t,6> off,std::array<std::uint64_t,6> yes,Mode mode=Normal){
    triplebit::detail::tlbc_reset_focused();
    Rows rows; std::stop_source stop; if(mode==CancelPre)stop.request_stop();
    std::string error;
    auto emit=[&](const Store::Row& row){append(rows,row);if(mode==CancelAfter)stop.request_stop();if(mode==ThrowAfter)throw std::runtime_error("tlbc-fixture-callback");};
    try {if(mode==Profile)s.profile(q,emit);else s.select_parallel(q,emit,mode==Workers?2:1,stop.get_token());}
    catch(const std::runtime_error& e){error=e.what();}
    auto d=triplebit::detail::tlbc_read_focused();
    req(d==(on?yes:off),"wrong focused route/materialization witness");
    if(mode==CancelPre)req(error=="query cancelled"&&rows.empty(),"pre-cancel");
    else if(mode==CancelAfter||mode==ThrowAfter){
        req(error==(mode==CancelAfter?"query cancelled":"tlbc-fixture-callback")&&rows.size()==1,"callback termination");
        req(std::find(want.begin(),want.end(),rows[0])!=want.end(),"first output row");
    }else{req(error.empty()&&sorted(rows)==sorted(want),"exact lexical bag");}
    receipt(id,rows,d);
}
using D=std::array<std::uint64_t,6>;
D d(size_t before,size_t after,size_t n,size_t roots=0){return {1,before,after,n,after*n,roots};}
int main(int argc,char**){
    req(argc==1,"zero native arguments");
    std::string nt; for(char s='a';s<='c';++s){
      for(char x='d';x<='e';++x)nt+=iri(s)+" <urn:p> "+iri(x)+" .\n";
      for(char y='f';y<='g';++y)nt+=iri(s)+" <urn:q> "+iri(y)+" .\n";
    }
    nt+=iri('a')+" <urn:v> "+val("02")+" .\n"+iri('b')+" <urn:v> "+val("not-an-integer")+" .\n"+iri('c')+" <urn:v> \"hi\"@en .\n";
    const auto s=build(nt); req(s.size()==15,"fixed graph");
    auto ab=repeat('a',4); auto cc=repeat('c',4); ab.insert(ab.end(),cc.begin(),cc.end());
    run(1,s,parse(query("?s","FILTER(?v > 1)")),repeat('a',4),d(4,4,12),d(4,2,12,1));
    run(2,s,parse(query("?s","FILTER(?v > 1 || sameTerm(?v,\"hi\"@en))")),ab,d(4,4,12),d(4,2,12,1));
    run(3,s,parse(query("?s","FILTER(!(sameTerm(?v,\"hi\"@en)) && ?v > 1)")),repeat('a',4),d(4,4,12),d(4,2,12,1));
    run(4,s,parse(query("?s ?v","FILTER(sameTerm(?v,"+val("02")+"))")),Rows(4,{iri('a'),val("02")}),d(4,4,12),d(4,2,12,1));
    auto dup=parse(query("?s","FILTER(?v > 1)"));dup.projection.push_back("s");
    run(5,s,dup,Rows(4,{iri('a'),iri('a')}),d(4,4,12),d(4,2,12,1));
    auto unknown=parse(query("?s","FILTER(?v > 1)"));unknown.projection.push_back("absent");
    run(6,s,unknown,Rows(4,{iri('a'),""}),d(4,4,12),d(4,4,12));
    run(7,s,parse(query("?s","FILTER(BOUND(?v))")),all(),d(4,4,12),d(4,4,12,1));
    Rows xs;for(int i=0;i<2;++i){xs.push_back({iri('a'),iri('d')});xs.push_back({iri('a'),iri('e')});}
    run(8,s,parse(query("?s ?x","FILTER(?v > 1)")),xs,d(4,4,12),d(4,4,12,1));
    run(9,s,parse(query("DISTINCT ?s","FILTER(?v > 1)")),repeat('a',1),d(4,4,12),d(4,4,12));
    run(10,s,parse(query("?s","FILTER(?v > 1)","ORDER BY ?s")),repeat('a',4),d(4,4,12),d(4,4,12));
    run(11,s,parse(query("?s","FILTER(?v > 1)")),repeat('a',4),d(4,4,12),d(4,4,12),Workers);
    run(12,s,parse(query("?s","FILTER(?v > 1)")),repeat('a',4),d(4,4,12),d(4,4,12),Profile);
    run(13,s,parse(query("?s","FILTER(?v > 1)")),{},D{},D{},CancelPre);
    // Cancellation/callback throw uses a single root with no filtered misses before first output.
    auto allq=parse(query("?s","FILTER(sameTerm(?s,?s))"));
    run(14,s,allq,all(),d(4,4,1),d(4,1,1,1),CancelAfter);
    run(15,s,allq,all(),d(4,4,1),d(4,1,1,1),ThrowAfter);
    run(16,s,parse("SELECT ?s { ?s <urn:p> ?x . ?s <urn:missing> ?y . FILTER(sameTerm(?s,?s)) }"),{},d(3,3,0),d(3,1,0,1));
    run(17,s,parse(query("?s","FILTER(sameTerm(?s,?s))")),all(),d(4,4,12),d(4,1,12,1));
    // A real analyzed resident pre-seed. 32 extra distinct subjects make
    // savings positive even with two selected matches per predicate.
    std::string large=nt;
    for(int i=0;i<32;++i){
      auto a="<urn:seed"+std::to_string(i)+">";
      large+=a+" <urn:p> <urn:seedx> .\n"+a+" <urn:q> <urn:seedy> .\n"+a+" <urn:v> "+val("04")+" .\n";
    }
    std::istringstream analyzed_input(large);
    const auto analyzed=Store::tlbc_focused_build_analyzed(analyzed_input);
    req(analyzed.size()==111,"analyzed resident fixture");
    const auto seed=parse(query("?s","FILTER(sameTerm(?s,<urn:a>))"));
    Rows witnessed;auto profile=analyzed.profile(seed,[&](const auto& row){append(witnessed,row);});
    req(profile.algebra.filter_index_bindings==1&&sorted(witnessed)==repeat('a',4),"actual pre-binding positive");
    run(18,analyzed,seed,repeat('a',4),d(3,3,4),d(3,3,4,1)); // all live prebound: deliberate fallback
    auto seedLive=parse(query("?s ?v","FILTER(sameTerm(?s,<urn:a>))"));
    run(19,analyzed,seedLive,Rows(4,{iri('a'),val("02")}),d(3,3,4),d(3,1,4,1));
    run(20,s,parse(query("?s","FILTER(?v > 1)","LIMIT 0")),{},D{},D{});
    run(21,s,parse(query("?s","FILTER(sameTerm(?s,?s))","OFFSET 12")),{},d(4,4,12),d(4,4,12));
    run(22,s,parse("SELECT ?s { ?s <urn:p> ?x . ?s <urn:q> ?y . ?s <urn:v> ?v . }"),all(),D{},D{});
    // Explicit anonymous RDF node as data, not an anonymous query variable.
    auto blank=build("<urn:a> <urn:p> <urn:d> .\n<urn:a> <urn:q> <urn:f> .\n<urn:a> <urn:v> _:shared .\n");
    run(23,blank,parse(query("?v","FILTER(sameTerm(?v,?v))")),Rows{{"_:shared"}},d(4,4,1),d(4,1,1,1));
    return 0;
}
