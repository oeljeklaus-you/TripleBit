// TLBC clean compiler-only helper; do not invoke during static preflight.
#include "fixtures.hpp"
#if defined(TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS) && TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS == 1
constexpr const char* role="ON";
#elif !defined(TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS)
constexpr const char* role="OFF";
#else
#error unexpected clean role macro
#endif
int main(int argc,char**){
  try {
    using namespace tlbc_clean;
    req(argc==1,"zero native arguments");
    std::cout<<"TLBC_CLEAN_V1 "<<role<<" 23\n";
    std::string nt; for(char s='a';s<='c';++s){
      for(char x='d';x<='e';++x)nt+=iri(s)+" <urn:p> "+iri(x)+" .\n";
      for(char y='f';y<='g';++y)nt+=iri(s)+" <urn:q> "+iri(y)+" .\n";
    }
    nt+=iri('a')+" <urn:v> "+val("02")+" .\n"+iri('b')+" <urn:v> "+val("not-an-integer")+" .\n"+iri('c')+" <urn:v> \"hi\"@en .\n";
    const auto s=build(nt); req(s.size()==15,"fixed graph");
    auto ab=repeat('a',4); auto cc=repeat('c',4); ab.insert(ab.end(),cc.begin(),cc.end());
    run(1,s,parse(query("?s","FILTER(?v > 1)")),repeat('a',4));
    run(2,s,parse(query("?s","FILTER(?v > 1 || sameTerm(?v,\"hi\"@en))")),ab);
    run(3,s,parse(query("?s","FILTER(!(sameTerm(?v,\"hi\"@en)) && ?v > 1)")),repeat('a',4));
    run(4,s,parse(query("?s ?v","FILTER(sameTerm(?v,"+val("02")+"))")),Rows(4,{iri('a'),val("02")}));
    auto dup=parse(query("?s","FILTER(?v > 1)"));dup.projection.push_back("s");
    run(5,s,dup,Rows(4,{iri('a'),iri('a')}));
    auto unknown=parse(query("?s","FILTER(?v > 1)"));unknown.projection.push_back("absent");
    run(6,s,unknown,Rows(4,{iri('a'),""}));
    run(7,s,parse(query("?s","FILTER(BOUND(?v))")),all());
    Rows xs;for(int i=0;i<2;++i){xs.push_back({iri('a'),iri('d')});xs.push_back({iri('a'),iri('e')});}
    run(8,s,parse(query("?s ?x","FILTER(?v > 1)")),xs);
    run(9,s,parse(query("DISTINCT ?s","FILTER(?v > 1)")),repeat('a',1));
    run(10,s,parse(query("?s","FILTER(?v > 1)","ORDER BY ?s")),repeat('a',4));
    run(11,s,parse(query("?s","FILTER(?v > 1)")),repeat('a',4),Workers);
    run(12,s,parse(query("?s","FILTER(?v > 1)")),repeat('a',4),Profile);
    run(13,s,parse(query("?s","FILTER(?v > 1)")),{},CancelPre);
    // Cancellation/callback throw uses a single root with no filtered misses before first output.
    auto allq=parse(query("?s","FILTER(sameTerm(?s,?s))"));
    run(14,s,allq,all(),CancelAfter);
    run(15,s,allq,all(),ThrowAfter);
    run(16,s,parse("SELECT ?s { ?s <urn:p> ?x . ?s <urn:missing> ?y . FILTER(sameTerm(?s,?s)) }"),{});
    run(17,s,parse(query("?s","FILTER(sameTerm(?s,?s))")),all());
    // A real analyzed resident pre-seed. 32 extra distinct subjects make
    // savings positive even with two selected matches per predicate.
    std::string large=nt;
    for(int i=0;i<32;++i){
      auto a="<urn:seed"+std::to_string(i)+">";
      large+=a+" <urn:p> <urn:seedx> .\n"+a+" <urn:q> <urn:seedy> .\n"+a+" <urn:v> "+val("04")+" .\n";
    }
    Scratch scratch;
    {
    std::istringstream analyzed_input(large);
    const auto made=Store::build_snapshot(analyzed_input,scratch.file());
    req(made==111,"exact public snapshot rows");
    const auto predicates=Store::analyze(scratch.file());
    req(predicates==3,"exact public analyzed predicates");
    const auto analyzed=Store::open(scratch.file());
    req(analyzed.size()==111,"analyzed resident fixture");
    const auto seed=parse(query("?s","FILTER(sameTerm(?s,<urn:a>))"));
    Rows witnessed;auto profile=analyzed.profile(seed,[&](const auto& row){append(witnessed,row);});
    req(profile.algebra.filter_index_bindings==1&&sorted(witnessed)==repeat('a',4),"actual pre-binding positive");
    std::cout<<"ANALYZED "<<analyzed.size()<<' '<<predicates<<' '<<profile.algebra.filter_index_bindings<<' '<<witnessed.size()<<'\n';
    run(18,analyzed,seed,repeat('a',4)); // all live prebound: deliberate fallback
    auto seedLive=parse(query("?s ?v","FILTER(sameTerm(?s,<urn:a>))"));
    run(19,analyzed,seedLive,Rows(4,{iri('a'),val("02")}));
    }
    scratch.finish();
    std::cout<<"SCRATCH_ABSENT 1\n";
    run(20,s,parse(query("?s","FILTER(?v > 1)","LIMIT 0")),{});
    run(21,s,parse(query("?s","FILTER(sameTerm(?s,?s))","OFFSET 12")),{});
    run(22,s,parse("SELECT ?s { ?s <urn:p> ?x . ?s <urn:q> ?y . ?s <urn:v> ?v . }"),all());
    // Explicit anonymous RDF node as data, not an anonymous query variable.
    auto blank=build("<urn:a> <urn:p> <urn:d> .\n<urn:a> <urn:q> <urn:f> .\n<urn:a> <urn:v> _:shared .\n");
    run(23,blank,parse(query("?v","FILTER(sameTerm(?v,?v))")),Rows{{"_:shared"}});
    req(case_count==23&&callbacks==92,"exact complete clean roster");
    std::cout<<"DONE "<<case_count<<' '<<callbacks<<'\n';
    std::cout.flush();req(bool(std::cout),"complete clean receipt");
    return 0;
  }catch(const std::exception& e){std::cerr<<"TLBC clean verification failure: "<<e.what()<<'\n';return 2;}
}
