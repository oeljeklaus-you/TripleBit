// Prospective fixed diagnostic-only correctness helper: no benchmark, no files.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"
#include "storage/siga_stage1a_diag.hpp"
#include <iostream>
#include <set>
#include <sstream>
#include <string>
#include <vector>
using triplebit::Store;using triplebit::experimental::MemorySession;
using D=triplebit::detail::SigaStage1aDiagnostic;
using Row=std::array<std::string,3>;
using Bag=std::set<Row>;
static std::string iri(std::string_view x){return "<urn:siga:"+std::string(x)+">";}
static std::string pred(unsigned i){return iri("p"+std::to_string(i));}
static Row edge(std::string_view a,const std::string& p,std::string_view b){return {iri(a),p,iri(b)};}
static std::string text(const Row& r){return r[0]+" "+r[1]+" "+r[2]+" .\n";}
static std::vector<Row> seed(){
    std::vector<Row> x;
    for(unsigned i=0;i<12;++i)x.push_back(edge("a",pred(i),"o"));
    x.push_back(edge("anchor",iri("link"),"unused"));
    x.push_back(edge("x",iri("link"),"knownO"));
    x.push_back(edge("knownO",iri("link"),"anchor"));
    return x;
}
static Bag observe(const Store& store){
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    const auto query=triplebit::parse_query(in);Bag result;std::size_t count=0;
    store.select(query,[&](const Store::Row& got){
        D::need(got.size()==3,"SIGA exact row width");Row r{std::string(got[0]),std::string(got[1]),std::string(got[2])};
        D::need(result.insert(std::move(r)).second,"SIGA duplicate public triple");++count;
    });
    D::need(result.size()==count&&count==store.size(),"SIGA actual full row count");return result;
}
static std::vector<D::Key> numeric(const Store& base,const std::vector<Row>& rows){
    std::vector<D::Key> out;out.reserve(rows.size());
    for(const auto& r:rows)out.push_back(D::lexical(D::graph(base),{r[0],r[1],r[2]}));
    D::canonicalize(out);return out;
}
enum class FixedCase { Baseline, DeclineDelta, DeclineIncoming, Boundary24 };
struct Case {
    const char* id;Store::Edit action;std::vector<Row> raw;D::Fault fault=D::Fault::None;
    std::vector<Row> extra{};FixedCase fixed=FixedCase::Baseline;
};
static std::size_t fanout(const Bag& graph,unsigned endpoint,std::string_view term){
    std::set<std::string> predicates;
    for(const auto& row:graph)if(row[endpoint]==term)predicates.insert(row[1]);
    return predicates.size();
}
static void run(const Case& c){
    auto rows=seed();rows.insert(rows.end(),c.extra.begin(),c.extra.end());
    Bag old(rows.begin(),rows.end()),want=old;std::string data;
    D::need(old.size()==rows.size(),"SIGA exact seed cardinality");
    for(const auto& r:rows)data+=text(r);
    std::istringstream input(data);const Store base=Store::build(input);const Store pin=base;
    const auto* old_graph=&D::graph(base);D::need(&D::graph(pin)==old_graph&&observe(base)==old,"SIGA immutable initial owner");
    std::vector<Row> events;
    for(const auto& r:c.raw){
        if(c.action==Store::Edit::Insert){if(want.insert(r).second)events.push_back(r);}
        else if(want.erase(r))events.push_back(r);
    }
    auto expected_events=numeric(base,events);
    const auto old_ids=numeric(base,rows);
    const auto has_pred=[](const std::vector<D::Key>& v,triplebit::Id p){return std::any_of(v.begin(),v.end(),[&](const D::Key& k){return k[0]==p;});};
    D::Trace trace;trace.expected_store=&base;trace.action=c.action;trace.fault=c.fault;
    trace.raw_count=c.raw.size();trace.expected=numeric(base,c.raw);
    std::string request=c.action==Store::Edit::Insert?"INSERT DATA {\n":"DELETE DATA {\n";
    for(const auto& r:c.raw)request+=text(r);request+="}\n";
    bool fault=false;
    {
        D::Arm arm(trace);std::istringstream in(request);
        try{
            auto staged=MemorySession::stage(base,in,{});
            D::need(c.fault==D::Fault::None&&trace.finished&&!trace.fired&&trace.private_graph==nullptr&&trace.before==old_graph,"SIGA stage returned expected");
            D::need(trace.actual==expected_events&&observe(staged.store)==want,"SIGA exact actual delta and public output");
            std::set<triplebit::Id> predicates;for(const auto& k:trace.expected)predicates.insert(k[0]);
            std::size_t zero=0,missing=0;for(auto p:predicates){zero+=!has_pred(expected_events,p);missing+=c.action==Store::Edit::Delete&&!has_pred(old_ids,p);}
            D::need(trace.groups==predicates.size()&&trace.zero_groups==zero&&trace.missing_groups==missing&&trace.mutations==predicates.size()-zero,"SIGA exact independent group classification");
            D::need(staged.changes.inserted==(c.action==Store::Edit::Insert?events.size():0)&&staged.changes.deleted==(c.action==Store::Edit::Delete?events.size():0),"SIGA exact public change result");
            D::need((events.empty())==(&D::graph(staged.store)==old_graph)&&trace.noop==events.empty(),"SIGA true no-op graph identity");
            if(!events.empty())D::need(trace.rebuilds==1&&trace.so_rows==want.size()&&trace.os_rows==want.size()&&trace.touched>0,"SIGA actual 2N rebuild and touched checks");
        }catch(const D::Injected&){
            D::need(c.fault!=D::Fault::None&&trace.fired&&!trace.finished&&trace.private_graph==nullptr&&trace.callbacks==1&&trace.grouped==1,"SIGA exact private fault");
            if(c.fault==D::Fault::Witness)D::need(trace.actual.empty()&&!trace.groups&&!trace.mutations&&!trace.rebuilds,"SIGA fault before first group");
            else if(c.fault==D::Fault::Mutation)D::need(expected_events.size()==2&&trace.actual==std::vector<D::Key>{expected_events.front()}&&trace.groups==1&&trace.mutations==1&&!trace.rebuilds,"SIGA exact first private group prefix");
            else D::need(trace.actual==expected_events&&trace.rebuilds==1&&trace.so_rows==want.size()&&trace.os_rows==want.size()&&trace.touched>0,"SIGA exact post-rebuild private proof");
            fault=true;
        }
        D::need(fault==(c.fault!=D::Fault::None)&&observe(pin)==old&&observe(base)==old&&&D::graph(base)==old_graph,"SIGA retained old store/pin exact after success/failure");
        const bool decline=c.fixed==FixedCase::DeclineDelta||c.fixed==FixedCase::DeclineIncoming;
        const bool fixed_expected=!decline&&!expected_events.empty()&&c.fault!=D::Fault::Witness&&c.fault!=D::Fault::Mutation;
        D::need(trace.fixed.closed()&&trace.fixed.prepared==fixed_expected&&trace.fixed.verified==fixed_expected&&
                trace.fixed.declined==decline&&trace.fixed.count==(fixed_expected?trace.touched:0)&&
                (fixed_expected||trace.fixed.old_entries==0),"SIGA exact pre-rebuild projection or decline closed");
        // Explicit finite controls. Independently derive the capacity condition
        // from lexical old/new graph sets, not the diagnostic admission flag.
        if(c.fixed==FixedCase::DeclineDelta){
            D::need(c.raw.size()==10&&expected_events.size()==9&&old.size()==15&&want.size()==6&&
                    fanout(old,0,iri("a"))==12&&fanout(old,2,iri("o"))==12&&
                    trace.touched==2&&trace.so_rows==6&&trace.os_rows==6,"SIGA exact semantic-delta decline");
        }else if(c.fixed==FixedCase::DeclineIncoming){
            D::need(expected_events.size()==1&&old.size()==20&&want.size()==19&&
                    fanout(old,0,iri("x"))==6&&fanout(old,2,iri("o"))==17&&
                    trace.touched==2&&trace.so_rows==19&&trace.os_rows==19,"SIGA exact high-fanout decline");
        }else if(c.fixed==FixedCase::Boundary24){
            D::need(expected_events.size()==8&&old.size()==27&&want.size()==35&&
                    fanout(old,0,iri("a"))==16&&fanout(old,2,iri("o"))==16&&
                    fanout(want,0,iri("a"))==24&&fanout(want,2,iri("o"))==24&&
                    trace.touched==2&&trace.fixed.old_entries==32&&
                    trace.so_rows==35&&trace.os_rows==35,"SIGA exact fixed entry cap acceptance");
        }
    }
    D::need(D::active==nullptr,"SIGA diagnostic arm closed");
    // Numeric actual events are observed before bucket mutation, not generated
    // from count. Full row oracle already checked success and old pin.
    std::cout<<"SIGA_CASE "<<c.id<<' '<<trace.raw_count<<' '<<trace.expected.size()<<' '<<trace.actual.size()<<' '<<trace.callbacks<<' '<<trace.grouped<<' '<<trace.groups<<' '<<trace.zero_groups<<' '<<trace.missing_groups<<' '<<trace.mutations<<' '<<trace.rebuilds<<' '<<trace.so_rows<<' '<<trace.os_rows<<' '<<trace.touched<<' '<<trace.created<<' '<<trace.removed<<' '<<trace.sparse_before<<' '<<trace.packed_before<<' '<<trace.sparse_after<<' '<<trace.packed_after<<' '<<trace.finished<<' '<<trace.noop<<' '<<fault;
    std::cout<<' '<<trace.fixed.prepared<<' '<<trace.fixed.verified<<' '<<trace.fixed.declined<<' '<<trace.fixed.count<<' '<<trace.fixed.old_entries;
    for(const auto& k:trace.actual)std::cout<<' '<<k[0]<<':'<<k[1]<<':'<<k[2];
    std::cout<<'\n';
}
int main(int argc,char**){
    try{
        D::need(argc==1,"SIGA zero argv");
        using E=Store::Edit;using F=D::Fault;
        std::vector<Row> raw64(64,edge("a",pred(0),"o")),packed_to_sparse;
        for(unsigned i=0;i<6;++i)packed_to_sparse.push_back(edge("a",pred(i),"o"));
        std::vector<Row> delta9,high_incoming,boundary_seed,boundary_new;
        for(unsigned i=0;i<9;++i)delta9.push_back(edge("a",pred(i),"o"));
        delta9.push_back(edge("a",pred(0),"o")); // 10 raw, 9 semantic changes.
        for(unsigned i=12;i<17;++i)high_incoming.push_back(edge("x",pred(i),"o"));
        for(unsigned i=12;i<16;++i)boundary_seed.push_back(edge("a",pred(i),"o"));
        for(unsigned i=16;i<24;++i){
            boundary_seed.push_back(edge("x",pred(i),"knownO"));
            boundary_new.push_back(edge("a",pred(i),"o"));
        }
        const std::vector<Case> cases={
            {"insert_absent",E::Insert,{edge("x",pred(0),"o")}},
            {"delete_present",E::Delete,{edge("a",pred(0),"o")}},
            {"insert_mixed",E::Insert,{edge("a",pred(0),"o"),edge("x",pred(1),"o"),edge("x",pred(2),"x"),edge("x",pred(1),"o")}},
            {"delete_mixed",E::Delete,{edge("a",pred(0),"o"),edge("x",pred(0),"o"),edge("a",pred(1),"o")}},
            {"delete_absent_known",E::Delete,{edge("x",pred(0),"o")}},
            {"insert_noop_raw64",E::Insert,raw64},
            {"delete_missing_bucket",E::Delete,{edge("a",iri("unused"),"o")}},
            {"insert_known_new_bucket",E::Insert,{edge("a",iri("unused"),"o")}},
            {"self_loop_new_out",E::Insert,{edge("unused",pred(0),"unused")}},
            {"delete_last_endpoint",E::Delete,{edge("x",iri("link"),"knownO")}},
            {"packed_to_sparse",E::Delete,packed_to_sparse},
            {"fault_after_witness",E::Insert,{edge("x",pred(0),"o")},F::Witness},
            {"fault_after_mutation",E::Insert,{edge("x",pred(0),"o"),edge("x",pred(1),"o")},F::Mutation},
            {"fault_after_rebuild",E::Delete,{edge("a",pred(0),"o")},F::Rebuilt},
            {"decline_semantic_9",E::Delete,delta9,F::None,{},FixedCase::DeclineDelta},
            {"decline_high_incoming",E::Delete,{edge("x",pred(12),"o")},F::None,high_incoming,FixedCase::DeclineIncoming},
            {"boundary_16_to_24",E::Insert,boundary_new,F::None,boundary_seed,FixedCase::Boundary24}
        };
        std::cout<<"SIGA_FIXED_PROJECTION_START\n";for(const auto& c:cases)run(c);std::cout<<"SIGA_FIXED_PROJECTION_END 17\n";return 0;
    }catch(const std::exception& ex){std::cerr<<"SIGA_FAIL "<<ex.what()<<'\n';return 1;}
}
