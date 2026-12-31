#include "storage/memory_session.hpp"
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_PAYLOAD_POOL_REFERENCE
#include "apc_payload_pool_trial.hpp"
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
#include "apc_block_codec_trial.hpp"
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
#include "apc_block_view_trial.hpp"
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
#include "apc_resident_block_view_trial.hpp"
#endif
#endif
#endif
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
void apc_trial(bool reverse,bool cross=false,bool absent_post=false,bool faults=false,
               bool owner_mode=false,bool reverse_actor=false,bool q3_mode=false,bool bridge_mode=false){
#else
void apc_trial(bool reverse,bool cross=false,bool absent_post=false,bool faults=false,
               bool owner_mode=false,bool reverse_actor=false,bool q3_mode=false){
#endif
#else
void apc_trial(bool reverse,bool cross=false,bool absent_post=false,bool faults=false,
               bool owner_mode=false,bool reverse_actor=false){
#endif
#else
void apc_trial(bool reverse,bool cross=false,bool absent_post=false,bool faults=false){
#endif
    Rows expected;auto base=seed(expected,cross);const auto saved=Session::reference_payload(base);
    require(Session::reference_incoming_compressed(base,o(0)),"APC actual compressed original posting");
    const Edge a{s(0),p(0),o(0)},b{s(0),p(0),o(9000)};
    const Edge c{cross?o(0):s(0),p(1),o(4096)},d{cross?o(0):s(0),p(1),absent_post?s(9998):o(9001)};
    const auto first=reverse?swap(c,d):swap(a,b),second=reverse?swap(a,b):swap(c,d);
    const auto first_rows=reverse?change(expected,c,d):change(expected,a,b);
    const auto final_rows=reverse?change(first_rows,a,b):change(first_rows,c,d);
    // Materialized original serial comparison images are outside the APC
    // reference. At most base + first + final full Graphs; APC adds local capsules.
    auto serial_first=stage(base,first);receipt(serial_first);
    auto serial_final=stage(serial_first.store,second);receipt(serial_final);
    require(all(base)==expected&&all(serial_first.store)==first_rows&&all(serial_final.store)==final_rows,
            "APC independent lexical oracle and exact receipts");
    const auto first_saved=Session::reference_payload(serial_first.store);
    const auto final_saved=Session::reference_payload(serial_final.store);
    const auto prove_unchanged=[&]{
        require(Session::reference_payload(base)==saved&&
                Session::reference_payload(serial_first.store)==first_saved&&
                Session::reference_payload(serial_final.store)==final_saved,
                "APC no mutation or premature destruction of materialized oracle pins");
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    const auto ok=Session::apc_reference(base,first,second,serial_first.store,serial_final.store,{},
        Session::ApcFault::None,owner_mode,reverse_actor,!owner_mode&&!bridge_mode,q3_mode,bridge_mode);
#else
    const auto ok=Session::apc_reference(base,first,second,serial_first.store,serial_final.store,{},
        Session::ApcFault::None,owner_mode,reverse_actor,!owner_mode,q3_mode);
#endif
#else
    const auto ok=Session::apc_reference(base,first,second,serial_first.store,serial_final.store,{},
        Session::ApcFault::None,owner_mode,reverse_actor,!owner_mode);
#endif
#else
    const auto ok=Session::apc_reference(base,first,second,serial_first.store,serial_final.store,{},
        Session::ApcFault::None,owner_mode,reverse_actor);
#endif
#else
    const auto ok=Session::apc_reference(base,first,second,serial_first.store,serial_final.store,{});
#endif
    require(ok.capsules==2&&ok.replacement_rows==8192&&ok.root_checks==5&&ok.cold_bucket_checks==46&&
            ok.cold_posting_checks==(absent_post?49998u:49997u)&&ok.outgoing_checks==(cross?50000u:49995u)&&ok.tombstone_checks==(reverse?3u:1u),
            "APC bounded root and exact tombstone/cold identity receipts");
    for(std::size_t i=0;i<2;++i)require(ok.retained_payload_capacity[i]>0&&ok.retained_payload_capacity[i]<=1024*1024&&
        ok.row_scratch_capacity[i]>=4096*2*sizeof(triplebit::Id)&&ok.row_scratch_capacity[i]<=1024*1024,
        "APC logical vector capacity receipt");
    prove_unchanged();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE
    // Existing serial fixtures only; qualified owner cases remain unchanged.
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    if(!owner_mode&&!bridge_mode){
#else
    if(!owner_mode){
#endif
        require(ok.read_roots==5&&ok.read_masks==5*8*2*6&&ok.read_scalar_rows==ok.read_batch_rows&&
                ok.read_batches>0&&ok.read_metadata==840&&ok.read_chunks==160&&ok.read_queries==60&&
                ok.read_refusals==5*13&&ok.read_pins==5&&ok.read_row_limit_checks==1&&ok.read_accounting_checks==1,"APC exact serial read shell coverage");
        std::cout<<"APC_READ_REFERENCE "<<reverse<<' '<<cross<<' '<<absent_post<<' '<<ok.read_roots<<' '
            <<ok.read_masks<<' '<<ok.read_scalar_rows<<' '<<ok.read_batches<<' '<<ok.read_batch_rows<<' '
            <<ok.read_metadata<<' '<<ok.read_chunks<<' '<<ok.read_queries<<' '<<ok.read_refusals<<' '
            <<ok.read_pins<<' '<<ok.read_row_limit_checks<<' '<<ok.read_accounting_checks<<" private serial read only; no concurrent reader or timing\n";
    }
#endif
    if(faults){
        const auto invalid=[&](const std::string& other){rejects<std::invalid_argument>([&]{
            (void)Session::apc_reference(base,first,other,serial_first.store,serial_final.store,{});
        },"APC exact refusal before private capsule");
        rejects<std::invalid_argument>([&]{(void)Session::apc_reference(base,first,other,
            serial_first.store,serial_final.store,{},Session::ApcFault::AfterPrepare);},
            "APC scope refusal precedes synthetic allocation fault");prove_unchanged();};
        invalid(swap(c,Edge{std::get<0>(c),p(1),o(9000)})); // shared incoming target
        invalid(swap(Edge{s(1),p(0),o(1)},Edge{s(1),p(0),o(9001)})); // same predicate
        invalid(swap(c,Edge{std::get<0>(c),p(1),"<urn:tipf:novel>"}));
        invalid(swap(c,c));
        invalid(swap(Edge{std::get<0>(c),p(1),o(4097)},d));
        invalid(swap(c,Edge{s(1),p(1),std::get<2>(d)})); // distinct subject unsupported
        const auto unsupported=[&](const std::string& other){
            rejects<std::exception>([&]{(void)Session::apc_reference(base,first,other,
                serial_first.store,serial_final.store,{});},"APC unsupported syntax/scope");
            prove_unchanged();
        };
        unsupported(swap(c,Edge{std::get<0>(c),p(1),"_:blank"}));
        unsupported("DELETE WHERE { "+s(0)+" "+p(1)+" ?o }");
        unsupported("INSERT DATA { GRAPH <urn:tipf:named> { "+rdf(d)+" } }");
        for(auto f:{Session::ApcFault::AfterPrepare,Session::ApcFault::AfterRows,
                    Session::ApcFault::AfterBucket,Session::ApcFault::AfterFirstPosting,
                    Session::ApcFault::BeforeRoot,Session::ApcFault::AfterFirstRoot}){
            rejects<std::bad_alloc>([&]{(void)Session::apc_reference(base,first,second,
                serial_first.store,serial_final.store,{},f);},"APC exact private failure");prove_unchanged();
        }
        std::stop_source cancel;cancel.request_stop();
        rejects<std::runtime_error>([&]{(void)Session::apc_reference(base,first,second,
            serial_first.store,serial_final.store,cancel.get_token());},"APC initial cancellation");
        rejects<std::runtime_error>([&]{(void)Session::apc_reference(base,first,second,
            serial_first.store,serial_final.store,{},Session::ApcFault::CancelAfterPrepare);},"APC post-prepare cancellation");
        rejects<std::length_error>([&]{(void)Session::apc_reference(base,std::string(16385,'x'),second,
            serial_first.store,serial_final.store,{});},"APC request bound");
        prove_unchanged();
    }
    require(all(base)==expected&&all(serial_first.store)==first_rows&&all(serial_final.store)==final_rows,
            "APC independent lexical old/intermediate/final unchanged");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    if(bridge_mode){
        require(ok.bv_overlap==1&&ok.bv_published==2&&ok.bv_stale==3&&ok.bv_delayed==3&&
                ok.bv_routes==9&&ok.bv_caps==12&&ok.bv_conflicts==2&&ok.bv_cancel==3&&ok.bv_faults==1&&
                ok.bv_old_rows==10009&&ok.bv_first_rows==10009&&ok.bv_final_rows==10009&&ok.bv_post_owner==3&&ok.bv_reclaimed==2&&ok.bv_generation_reclaimed==3&&ok.bv_changed_asks==24&&ok.bv_read_controls==3&&ok.bv_overflow==1&&ok.bv_cleanup==5&&ok.bv_success_cleanup==1&&ok.bv_credit_refused==1,
                "APC strict actual owner bridge exact source receipt");
        std::cout<<"APC_VERSION_BRIDGE_REFERENCE "<<reverse<<' '<<reverse_actor<<' '<<ok.bv_overlap<<' '
            <<ok.bv_published<<' '<<ok.bv_stale<<' '<<ok.bv_delayed<<' '<<ok.bv_routes<<' '<<ok.bv_caps<<' '
            <<ok.bv_conflicts<<' '<<ok.bv_cancel<<' '<<ok.bv_faults<<' '<<ok.bv_old_rows<<' '<<ok.bv_first_rows<<' '
            <<ok.bv_final_rows<<' '<<ok.bv_post_owner<<' '<<ok.bv_reclaimed<<' '<<ok.bv_generation_reclaimed<<' '<<ok.bv_changed_asks<<' '<<ok.bv_read_controls<<' '<<ok.bv_overflow<<' '<<ok.bv_cleanup<<' '<<ok.bv_success_cleanup<<' '<<ok.bv_credit_refused
            <<" private strict Version reference only; no production or timing\n";
        return;
    }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
    if(owner_mode){
        require(!faults&&ok.owner_overlap==1&&ok.owner_publications==2&&ok.owner_first_actor==(reverse_actor?1u:0u)&&
                ok.owner_retained==3&&ok.owner_committed_input==first.size()+second.size()&&
                ok.owner_published_logical_credit==2*(10*1024*1024+2*16*1024)&&
                ok.owner_refusals==12&&ok.owner_credit_checks==12&&ok.owner_fault_checks==2&&
                ok.owner_reclaimed_roots==3,"APC actual private owner exact reference receipt");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
        if(q3_mode){
            require(ok.q3_reader_overlap==1&&ok.q3_distinct_threads==3&&ok.q3_first_capture==1&&ok.q3_publications==2&&
                    ok.q3_old_rows==10009&&ok.q3_first_rows==10009&&ok.q3_final_rows==10009&&ok.q3_post_owner_pins==3&&ok.q3_post_owner_asks==12&&
                    ok.q3_weak_expiry==3&&ok.q3_cancel_controls==2,"APC exact concurrent reader root custody receipt");
            std::cout<<"APC_CONCURRENT_READ_REFERENCE "<<reverse<<' '<<reverse_actor<<' '<<ok.q3_reader_overlap<<' '
                <<ok.q3_distinct_threads<<' '<<ok.q3_first_capture<<' '<<ok.q3_publications<<' '
                <<ok.q3_old_rows<<' '<<ok.q3_first_rows<<' '<<ok.q3_final_rows<<' '<<ok.q3_post_owner_pins<<' '<<ok.q3_post_owner_asks<<' '
                <<ok.q3_weak_expiry<<' '<<ok.q3_cancel_controls<<" private reader and two-caller reference only; no production or timing\n";
            return;
        }
#endif
        std::cout<<"APC_OWNER_REFERENCE "<<reverse<<' '<<reverse_actor<<' '<<ok.owner_overlap<<' '
            <<ok.owner_publications<<' '<<ok.owner_first_actor<<' '<<ok.owner_retained<<' '
            <<ok.owner_committed_input<<' '<<ok.owner_published_logical_credit<<' '
            <<ok.owner_refusals<<' '<<ok.owner_credit_checks<<' '<<ok.owner_fault_checks<<' '
            <<ok.owner_reclaimed_roots<<' '<<ok.root_checks
            <<" private two-caller reference only; no production or timing\n";
        return;
    }
#endif
    std::cout<<"APC_REFERENCE "<<reverse<<' '<<cross<<' '<<absent_post<<' '<<ok.capsules<<' '<<ok.replacement_rows
        <<' '<<ok.root_checks<<' '<<ok.cold_bucket_checks<<' '<<ok.cold_posting_checks<<' '<<ok.outgoing_checks
        <<' '<<ok.tombstone_checks<<' '<<ok.retained_payload_capacity[0]<<' '<<ok.retained_payload_capacity[1]
        <<' '<<ok.row_scratch_capacity[0]<<' '<<ok.row_scratch_capacity[1]
        <<" serial correctness only; no owner or physical memory measurement\n";
}
void apc_frame_boundary(){
    const auto long_iri=[](std::string label,std::size_t n){
        std::string prefix="<urn:apc:"+label+":";
        require(prefix.size()+1<=n,"APC boundary IRI construction");
        prefix.append(n-prefix.size()-1,'x');prefix.push_back('>');
        require(prefix.size()==n,"APC exact IRI bytes");return prefix;
    };
    const auto s256=long_iri("s256",256),p256=long_iri("p256",256);
    const auto old256=long_iri("old256",256),new256=long_iri("new256",256);
    const auto s257=long_iri("s257",257),p257=long_iri("p257",257),o257=long_iri("o257",257);
    const auto map_term=[&](const std::string& x)->std::string{
        if(x==s(0))return s256;
        if(x==p(0))return p256;
        if(x==o(0))return old256;
        if(x==o(9000))return new256;
        if(x==s(1))return s257;
        if(x==p(2))return p257;
        if(x==o(9001))return o257;
        return x;
    };
    const auto mapped=[&](const Edge& e)->Edge{
        return {map_term(std::get<0>(e)),map_term(std::get<1>(e)),map_term(std::get<2>(e))};
    };
    Rows source;
    for(unsigned i=0;i<10000;++i){
        const unsigned pi=i<4096?0:i<8192?1:2+(i-8192)/226;
        source.emplace(i==4096?s(0):s(i),p(pi),o(i));
    }
    for(unsigned pi=2;pi<10;++pi)source.emplace(s(8189),p(pi),o(0));
    Rows prefix{{s(0),p(0),o(0)},{s(0),p(1),o(4096)}};
    for(unsigned pi=2;pi<10;++pi)prefix.emplace(s(8189),p(pi),o(0));
    std::ostringstream text;
    const auto emit=[&](const Edge& e){require(source.contains(e),"APC boundary prefix");text<<rdf(mapped(e))<<'\n';};
    emit({s(0),p(0),o(0)});emit({s(0),p(1),o(4096)});
    for(unsigned pi=2;pi<10;++pi)emit({s(8189),p(pi),o(0)});
    for(const auto& e:source)if(!prefix.contains(e))emit(e);
    Rows expected;for(const auto& e:source)require(expected.insert(mapped(e)).second,"APC boundary injective remap");
    const auto extra=mapped({s(9999),p(9),o(10000)});
    // Seed and first freeze are independently materialized, not inside APC.
    auto base=[&]{
        std::istringstream input(text.str());auto initial=Store::build(input);
        auto frozen=stage(initial,"INSERT DATA { "+rdf(extra)+" }");
        require(frozen.changes.inserted==1&&frozen.changes.deleted==0,"APC boundary seed receipt");
        return std::move(frozen.store);
    }();
    expected.insert(extra);require(expected.size()==10009&&all(base)==expected,"APC boundary exact seeded RDF");
    const Edge a{s256,p256,old256},b{s256,p256,new256};
    const auto c=mapped({s(0),p(1),o(4096)}),d=mapped({s(0),p(1),o(9002)});
    require(rdf(a).size()+1==773&&rdf(b).size()+1==773,"APC maximum actual canonical frame");
    const auto first=swap(a,b),second=swap(c,d);
    const auto first_rows=change(expected,a,b),final_rows=change(first_rows,c,d);
    auto serial_first=stage(base,first);receipt(serial_first);
    auto serial_final=stage(serial_first.store,second);receipt(serial_final);
    require(all(serial_first.store)==first_rows&&all(serial_final.store)==final_rows,
            "APC boundary independent lexical oracle");
    const auto saved=Session::reference_payload(base),one=Session::reference_payload(serial_first.store),
               two=Session::reference_payload(serial_final.store);
    const auto ok=Session::apc_reference(base,first,second,serial_first.store,serial_final.store,{});
    require(ok.max_callback_frame_bytes==773&&ok.capsules==2&&ok.root_checks==5&&
            ok.replacement_rows==8192&&ok.cold_bucket_checks==46&&ok.cold_posting_checks==49997&&
            ok.outgoing_checks==49995&&ok.tombstone_checks==1,"APC max canonical frame exact native receipt");
    const auto unchanged=[&]{
        require(Session::reference_payload(base)==saved&&Session::reference_payload(serial_first.store)==one&&
                Session::reference_payload(serial_final.store)==two,"APC boundary refusal preserves immutable pins");
    };
    // 257-byte terms really occur in original RDF, not novel-ID rejection.
    const auto bad_s_a=mapped({s(1),p(0),o(1)}),
        bad_s_b=mapped({s(1),p(0),o(9002)});
    const auto bad_p_a=mapped({s(8192),p(2),o(8192)}),
        bad_p_b=mapped({s(8192),p(2),o(9002)});
    const auto bad_o_a=mapped({s(9001),p(5),o(9001)}),
        bad_o_b=mapped({s(9001),p(5),o(9002)});
    const Edge bad_new{std::get<0>(c),std::get<1>(c),o257};
    require(std::get<0>(bad_s_a).size()==257&&std::get<1>(bad_p_a).size()==257&&
            std::get<2>(bad_o_a).size()==257&&std::get<2>(bad_new).size()==257&&
            expected.contains(bad_s_a)&&expected.contains(bad_p_a)&&expected.contains(bad_o_a),
            "APC 257 existing lexical scope, independent membership");
    const auto reject=[&](const std::string& x,const std::string& y){
        require(x.size()<16384&&y.size()<16384,"APC original request cap unaffected");
        rejects<std::invalid_argument>([&]{(void)Session::apc_reference(base,x,y,
            serial_first.store,serial_final.store,{},Session::ApcFault::AfterPrepare);},
            "APC original 257 IRI admission refuses before allocation");
        unchanged();
    };
    reject(swap(bad_s_a,bad_s_b),second);
    reject(swap(bad_p_a,bad_p_b),second);
    reject(swap(bad_o_a,bad_o_b),second);
    reject(first,swap(c,bad_new));
    require(all(base)==expected&&all(serial_first.store)==first_rows&&all(serial_final.store)==final_rows,
            "APC boundary all three lexical pins unchanged");
    std::cout<<"APC_FRAME_BOUNDARY 256 773 257 4 10009 serial correctness only\n";
}
#endif
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED
int main(){try{trial(false);trial(true);trial(false,true);negative();
    prepared_probe();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_REFERENCE
    apc_trial(false,false,false,true);
    apc_trial(true);
    apc_trial(false,true,true,false);
    apc_frame_boundary();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
    apc_trial(false,false,false,false,true,false);
    apc_trial(true,false,false,false,true,true);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE
    apc_trial(false,false,false,false,true,false,true);
    apc_trial(true,false,false,false,true,true,true);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    apc_trial(false,false,false,false,false,false,false,true);
    apc_trial(true,false,false,false,false,true,false,true);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_PAYLOAD_POOL_REFERENCE
    triplebit::experimental::apc_pool_reference::exact_pool_trial();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
    triplebit::experimental::apc_pool_reference::exact_block_codec_trial();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
    triplebit::detail::ApcBlockViewTestAccess::exact_trial();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
    triplebit::detail::ApcResidentBlockViewTestAccess::exact_trial();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
    triplebit::detail::ApcResidentBlockViewTestAccess::typed_owner_trial();
#endif
#endif
#endif
#endif
#endif
#endif
#endif
#endif
#endif
    std::cout<<"TIPF_REFERENCE exact two orders, encoded payload, old RDF, rejection/fault controls; serial reference only\n";return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}}
#else
int main(){try{trial(false);trial(true);trial(false,true);negative();std::cout<<"TIPF_REFERENCE exact two orders, encoded payload, old RDF, rejection/fault controls; serial reference only\n";return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}}
#endif
