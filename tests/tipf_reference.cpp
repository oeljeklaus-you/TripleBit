#include "storage/memory_session.hpp"
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <tuple>
namespace {
using triplebit::Store;
using Session=triplebit::experimental::MemorySession;
using Edge=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Edge>;
void require(bool yes,const char* why){if(!yes)throw std::runtime_error(why);}
std::string s(unsigned i){return "<urn:tipf:s"+std::to_string(i)+">";}
std::string p(unsigned i){return "<urn:tipf:p"+std::to_string(i)+">";}
std::string o(unsigned i){return "<urn:tipf:o"+std::to_string(i)+">";}
std::string rdf(const Edge& e){return std::get<0>(e)+" "+std::get<1>(e)+" "+std::get<2>(e)+" .";}
std::string swap(const Edge& a,const Edge& b){return "DELETE DATA { "+rdf(a)+" }; INSERT DATA { "+rdf(b)+" }";}
Session::Staged stage(const Store& base,const std::string& r){std::istringstream in(r);return Session::stage(base,in,{});}
Rows all(const Store& store){
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    Rows found;std::size_t count=0;
    store.select(triplebit::parse_query(in),[&](const Store::Row& row){
        require(row.size()==3,"row width");found.emplace(row[0],row[1],row[2]);++count;
    });
    require(count==found.size()&&count==store.size(),"exact RDF bag multiplicity");return found;
}
Rows change(Rows before,const Edge& a,const Edge& b){require(before.erase(a)==1,"exact oracle delete");require(before.insert(b).second,"exact oracle insert");return before;}
void receipt(const Session::Staged& st){require(st.changes.deleted==1&&st.changes.inserted==1,"exact swap receipt");}
Store seed(Rows& rows,bool cross=false){
    for(unsigned i=0;i<10000;++i){const unsigned pi=i<4096?0:i<8192?1:2+(i-8192)/226;
        rows.emplace(i==4096?(cross?o(0):s(0)):s(i),p(pi),o(i));}
    for(unsigned pi=2;pi<10;++pi)rows.emplace(s(8189),p(pi),o(0));
    // Graph::build interns in input order, NOT lexicographic term order.
    // Emit existing rows first to assign p2..p9 contiguous IDs, guaranteeing
    // the nine-to-eight incoming membership remains WAH-compressible.
    Rows prefix{{s(0),p(0),o(0)},{cross?o(0):s(0),p(1),o(4096)}};
    for(unsigned pi=2;pi<10;++pi)prefix.emplace(s(8189),p(pi),o(0));
    std::ostringstream text;
    // p2..p9 have same S/O, and each is new predicate. Emit in ascending pi
    // explicitly, not set lexical order; this introduces no new RDF rows.
    const auto emit=[&](const Edge& e){require(rows.contains(e),"prefix exists");text<<rdf(e)<<'\n';};
    emit({s(0),p(0),o(0)});emit({cross?o(0):s(0),p(1),o(4096)});
    for(unsigned pi=2;pi<10;++pi)emit({s(8189),p(pi),o(0)});
    for(const auto& e:rows)if(!prefix.contains(e))emit(e);
    std::istringstream in(text.str());auto initial=Store::build(in);
    const Edge extra{s(9999),p(9),o(10000)};
    auto frozen=stage(initial,"INSERT DATA { "+rdf(extra)+" }");
    require(frozen.changes.inserted==1&&frozen.changes.deleted==0,"freeze seed receipt");
    rows.insert(extra);require(all(frozen.store)==rows,"exact frozen seed");return std::move(frozen.store);
}
void trial(bool reverse,bool cross=false){
    Rows expected;auto base=seed(expected,cross);const auto original=Session::reference_payload(base);
    require(Session::reference_incoming_compressed(base,o(0)),"actual compressed incoming witness");
    const Edge a{s(0),p(0),o(0)},b{s(0),p(0),o(9000)};
    const Edge c{cross?o(0):s(0),p(1),o(4096)},d{cross?o(0):s(0),p(1),o(9001)};
    const auto first=reverse?swap(c,d):swap(a,b),second=reverse?swap(a,b):swap(c,d);
    const auto first_rows=reverse?change(expected,c,d):change(expected,a,b);
    const auto final_rows=reverse?change(first_rows,a,b):change(first_rows,c,d);
    std::string first_payload,final_payload;
    {
        auto pair=Session::pair_reference(base,first,second,{});
        receipt(pair.first);receipt(pair.second);
        require(all(base)==expected&&all(pair.first.store)==first_rows&&all(pair.second.store)==final_rows,"pair base/intermediate/final RDF");
        require(Session::reference_payload(base)==original,"base physical unchanged");
        require(Session::reference_incoming_compressed(pair.second.store,o(0)),"patched compressed incoming witness");
        first_payload=Session::reference_payload(pair.first.store);
        final_payload=Session::reference_payload(pair.second.store);
    } // Release both private images before independently staging serial oracle.
    auto expected_first=stage(base,first);receipt(expected_first);
    require(Session::reference_payload(expected_first.store)==first_payload,"first exact encoded payload");
    auto expected_second=stage(expected_first.store,second);receipt(expected_second);
    require(Session::reference_payload(expected_second.store)==final_payload,"patched exact encoded payload");
    require(all(base)==expected&&all(expected_first.store)==first_rows&&all(expected_second.store)==final_rows,"independent serial oracle");
}
template<class E,class Fn>void rejects(Fn fn,const char* why){bool caught=false;try{fn();}catch(const E&){caught=true;}require(caught,why);}
void negative(){
    Rows rows;auto base=seed(rows);const auto saved=Session::reference_payload(base);
    const Edge a{s(0),p(0),o(0)},b{s(0),p(0),o(9000)},c{s(0),p(1),o(4096)},d{s(0),p(1),o(9001)};
    const auto first=swap(a,b),second=swap(c,d);
    const auto invalid=[&](const std::string& other){rejects<std::invalid_argument>([&]{(void)Session::pair_reference(base,first,other,{});},"unsupported pair");};
    invalid(swap(c,Edge{s(0),p(1),o(9000)})); // shared incoming key
    invalid(swap(Edge{s(1),p(0),o(1)},Edge{s(1),p(0),o(9001)})); // same predicate
    invalid(swap(c,Edge{s(0),p(1),"<urn:tipf:novel>"}));
    invalid(swap(c,c)); // no-op
    invalid(swap(Edge{s(0),p(1),o(4097)},d)); // absent old
    invalid(swap(c,Edge{s(1),p(1),o(9001)})); // changed subject
    invalid(swap(c,Edge{s(0),p(1),"\"literal\""}));
    const auto unsupported=[&](const std::string& other){
        rejects<std::exception>([&]{(void)Session::pair_reference(base,first,other,{});},"unsupported scope");
        require(Session::reference_payload(base)==saved,"unsupported leaves base unchanged");
    };
    unsupported(swap(c,Edge{s(0),p(1),"_:blank"}));
    unsupported("DELETE WHERE { "+s(0)+" "+p(1)+" ?o }");
    unsupported("INSERT DATA { GRAPH <urn:tipf:named> { "+rdf(d)+" } }");
    for(auto fault:{Session::PairFault::AfterFirst,Session::PairFault::BeforePatch,Session::PairFault::AfterBucket}){
        rejects<std::bad_alloc>([&]{(void)Session::pair_reference(base,first,second,{},fault);},"injected private allocation fault");
        require(Session::reference_payload(base)==saved,"fault leaves base unchanged");
    }
    std::stop_source cancel;cancel.request_stop();
    rejects<std::runtime_error>([&]{(void)Session::pair_reference(base,first,second,cancel.get_token());},"pre-cancelled pair");
    rejects<std::length_error>([&]{(void)Session::pair_reference(base,std::string(16385,'x'),second,{});},"request cap");
    require(all(base)==rows&&Session::reference_payload(base)==saved,"negative exact pinned base");
    auto noop=stage(base,"INSERT DATA { "+rdf(a)+" }");
    require(noop.changes.inserted==0&&noop.changes.deleted==0&&Session::reference_payload(noop.store)==saved,"strict no-op preserved");
    auto normal=stage(base,first);receipt(normal);require(all(normal.store)==change(rows,a,b),"strict stage fallback untouched");
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
void prepared_probe(){
    Rows rows;auto base=seed(rows);const auto saved=Session::reference_payload(base);
    const Store different; // distinct empty identity, not a third populated image
    const Edge a{s(0),p(0),o(0)},b{s(0),p(0),o(9000)};
    const auto request=swap(a,b);
    // Before a private Graph can exist, second scope overlap must beat the
    // fault injected after first stage. This tests admission ordering itself.
    rejects<std::invalid_argument>([&]{(void)Session::pair_reference(base,request,request,{},Session::PairFault::AfterFirst);},"both scopes before first private image");
    std::string staged_payload;
    {
        auto prepared=Session::prepared_reference_probe(base,request,different,{});
        receipt(prepared);require(all(prepared.store)==change(rows,a,b),"prepared RDF result");
        staged_payload=Session::reference_payload(prepared.store);
    }
    auto serial=stage(base,request);receipt(serial);
    require(Session::reference_payload(serial.store)==staged_payload,"prepared encoded serial oracle");
    rejects<std::runtime_error>([&]{(void)Session::prepared_reference_probe(base,request,different,{},Session::PreparedFault::CancelAfterPrepare);},"prepared cancellation");
    rejects<std::bad_alloc>([&]{(void)Session::prepared_reference_probe(base,request,different,{},Session::PreparedFault::BadAllocAfterPrepare);},"prepared allocation fault");
    rejects<std::invalid_argument>([&]{(void)Session::prepared_reference_probe(base,swap(a,a),different,{});},"prepared no-op unsupported");
    rejects<std::invalid_argument>([&]{(void)Session::prepared_reference_probe(base,swap(a,Edge{s(0),p(0),"<urn:tipf:novel>"}),different,{});},"prepared novel term unsupported");
    const auto noop=stage(base,"INSERT DATA { "+rdf(a)+" }");
    require(noop.changes.inserted==0&&noop.changes.deleted==0&&Session::reference_payload(noop.store)==saved,"strict no-op exact");
    require(all(base)==rows&&Session::reference_payload(base)==saved,"prepared failures preserve base");
    std::cout<<"TIPF_PREPARED exact identity, consumed request, post-parse cancellation/fault, serial payload; no owner\n";
}
#endif
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
int main(){try{trial(false);trial(true);trial(false,true);negative();
    prepared_probe();
    std::cout<<"TIPF_REFERENCE exact two orders, encoded payload, old RDF, rejection/fault controls; serial reference only\n";return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}}
#else
int main(){try{trial(false);trial(true);trial(false,true);negative();std::cout<<"TIPF_REFERENCE exact two orders, encoded payload, old RDF, rejection/fault controls; serial reference only\n";return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}}
#endif
