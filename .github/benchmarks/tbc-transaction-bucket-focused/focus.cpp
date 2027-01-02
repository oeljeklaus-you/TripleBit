// Exact focused correctness only; fixed synthetic graphs and update roster, no timing/files.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"
#include "storage/tbc_diag.hpp"
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
#include <map>
#include <set>
using triplebit::Store;using triplebit::experimental::MemorySession;
using D=triplebit::detail::TbcDiagnostic;using Row=D::Row;using Bag=D::Bag;
#if defined(TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE) && TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE
static constexpr bool mode=true;
#else
static constexpr bool mode=false;
#endif
static std::string term(std::string_view x){if(x.starts_with('"'))return std::string(x);return "<urn:tbc:"+std::string(x)+">";}
static Row row(std::string_view s,std::string_view p,std::string_view o){return {term(s),term(p),term(o)};}
static std::string text(const Row& r){return r[0]+" "+r[1]+" "+r[2]+" .\n";}
struct Step {bool insert;std::vector<Row> rows;};
struct Case {std::string id;unsigned n;bool admit;D::Fault fault;std::vector<Step> steps;};
static Bag observe(const Store& store){
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");auto q=triplebit::parse_query(in);Bag bag;
    store.select(q,[&](const Store::Row& r){D::need(r.size()==3,"TBC exact public width");D::need(bag.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])}).second,"TBC duplicate public row");});
    D::need(bag.size()==store.size(),"TBC exact public size");return bag;
}
static Bag seed(unsigned n){
    Bag b;
    for(unsigned i=0;i<n;++i)b.insert(row("s"+std::to_string(i/256),"p","o"+std::to_string(i%256)));
    for(unsigned i=0;i<=256;++i)b.insert(row("s"+std::to_string(i),"q","o"+std::to_string(i)));
    b.insert(row("r","q","anchor"));
    D::need(b.size()==n+258,"TBC exact seed count");return b;
}
static void run(const Case& c){
    auto old=seed(c.n),want=old;std::ostringstream data;
    for(const auto& r:old)data<<text(r);
    std::istringstream input(data.str());const Store base=Store::build(input);const Store pin=base;
    D::need(&D::graph(base)==&D::graph(pin)&&observe(base)==old,"TBC exact initial old graph pin");D::verify(base,old);
    std::ostringstream request;std::vector<std::uint64_t> expected;std::uint64_t inserted=0,deleted=0;
    std::size_t raw=0;
    for(const auto& step:c.steps){
        request<<(step.insert?"INSERT DATA {\n":"DELETE DATA {\n");
        std::uint64_t changed=0;
        for(const auto& r:step.rows){
            request<<text(r);++raw;
            if(step.insert){if(want.insert(r).second)++changed;}else if(want.erase(r))++changed;
        }
        request<<"};\n";expected.push_back(changed);
        if(step.insert)inserted+=changed;else deleted+=changed;
    }
    D::Trace t;t.old=&D::graph(base);t.fault=c.fault;std::stop_source stop;t.stop=&stop;
    std::string terminal="success";
    {
        D::Arm arm(t);std::istringstream in(request.str());
        try{
            auto staged=MemorySession::stage(base,in,stop.get_token());
            D::need(c.fault==D::Fault::None&&t.finished&&!t.fired&&!t.next,"TBC exact success closure");
            D::need(staged.changes.inserted==inserted&&staged.changes.deleted==deleted,"TBC exact transaction counts");
            D::need(observe(staged.store)==want,"TBC exact full lexical after stage");D::verify(staged.store,want);
            D::need((&D::graph(staged.store)==t.old)==(inserted==0&&deleted==0)&&t.noop==(inserted==0&&deleted==0),"TBC exact no-op identity");
        }catch(const D::Injected&){
            D::need(c.fault==D::Fault::Callback||c.fault==D::Fault::Encode||c.fault==D::Fault::Rebuild,"TBC expected injected fault");terminal="fault";
        }catch(const std::runtime_error& e){
            D::need(c.fault==D::Fault::Cancel&&std::string_view(e.what())=="query cancelled"&&stop.stop_requested(),"TBC exact cancelled message");terminal="cancel";
        }
        D::need(!t.next&&t.entered&&t.admitted==(mode&&c.admit)&&t.fired==(c.fault!=D::Fault::None)&&t.finished==(c.fault==D::Fault::None),"TBC exact admission/terminal/lease");
        const bool helper=mode&&c.steps.size()>=3&&c.steps.size()<=16;
        D::need(!t.helper_active&&t.helper_calls==unsigned(helper)&&t.helper_declines==unsigned(helper&&!c.admit),"TBC exact helper close and route");
        D::need((terminal=="success")==t.finished&&t.completed<=expected.size()&&t.started<=expected.size(),"TBC callback closure");
        if(c.fault==D::Fault::None||c.fault==D::Fault::Rebuild)D::need(t.completed==expected.size()&&t.started==expected.size(),"TBC exact complete callbacks");
        if(c.fault==D::Fault::Callback||c.fault==D::Fault::Cancel)D::need(t.started==2&&t.completed==1,"TBC exact callback fault prefix");
        if(c.fault==D::Fault::Encode)D::need(mode?(t.completed==expected.size()&&t.started==expected.size()):(t.started==1&&t.completed==0),"TBC role-specific encoder fault prefix");
        for(std::size_t i=0;i<t.started;++i){
            D::need(t.actions[i]==(c.steps[i].insert?Store::Edit::Insert:Store::Edit::Delete),"TBC exact callback action");
            if(i<t.completed)D::need(t.changes[i]==expected[i],"TBC exact per callback count");
        }
        D::need(observe(pin)==old&&observe(base)==old&& &D::graph(pin)==t.old&& &D::graph(base)==t.old,"TBC exact retained old graph after success or failure");D::verify(pin,old);
        std::cout<<"TBC_CASE "<<c.id<<' '<<c.n<<' '<<c.steps.size()<<' '<<raw<<' '<<t.admitted<<' '<<terminal<<' '<<t.started<<' '<<t.completed<<' '<<t.decodes<<' '<<t.decoded_rows<<' '<<t.encodes<<' '<<t.encoded<<' '<<t.rebuilds<<' '<<t.noop<<' '<<t.helper_calls<<' '<<t.helper_declines;
        for(std::size_t i=0;i<t.completed;++i)std::cout<<' '<<t.changes[i];
        std::cout<<'\n';
    }
    D::need(!D::active,"TBC arm closed");
}
int main(int argc,char**){
    try{
        D::need(argc==1,"zero argv");
        const std::vector<Case> cases={
            {"three_netzero",4096,true,D::Fault::None,{{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s20","p","o0")}}}},
            {"four_changed",4096,true,D::Fault::None,{{false,{row("s0","p","o0"),row("s0","p","o1")}},{true,{row("s20","p","o0"),row("s20","p","o1")}},{false,{row("s0","p","o2")}},{true,{row("s20","p","o2")}}}},
            {"three_noop",4096,true,D::Fault::None,{{false,{row("s20","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s20","p","o1")}}}},
            {"sixteen_toggle",4096,true,D::Fault::None,{{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}}}},
            {"seventeen_decline",4096,false,D::Fault::None,{{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s0","p","o0")}}}},
            {"raw32_duplicate",4096,true,D::Fault::None,{{false,{row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0")}},{true,{row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0")}},{false,{row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0")}}}},
            {"raw33_decline",4096,false,D::Fault::None,{{false,{row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0")}},{true,{row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0"),row("s0","p","o0")}},{false,{row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0"),row("s20","p","o0")}}}},
            {"bucket4095",4095,false,D::Fault::None,{{false,{row("s0","p","o0"),row("s0","p","o1")}},{true,{row("s20","p","o0"),row("s20","p","o1")}},{false,{row("s0","p","o2")}},{true,{row("s20","p","o2")}}}},
            {"bucket65536_plus32",65536,true,D::Fault::None,{{true,{row("s256","p","o1"),row("s256","p","o2"),row("s256","p","o3"),row("s256","p","o4"),row("s256","p","o5"),row("s256","p","o6"),row("s256","p","o7"),row("s256","p","o8"),row("s256","p","o9"),row("s256","p","o10"),row("s256","p","o11")}},{true,{row("s256","p","o12"),row("s256","p","o13"),row("s256","p","o14"),row("s256","p","o15"),row("s256","p","o16"),row("s256","p","o17"),row("s256","p","o18"),row("s256","p","o19"),row("s256","p","o20"),row("s256","p","o21"),row("s256","p","o22")}},{true,{row("s256","p","o23"),row("s256","p","o24"),row("s256","p","o25"),row("s256","p","o26"),row("s256","p","o27"),row("s256","p","o28"),row("s256","p","o29"),row("s256","p","o30"),row("s256","p","o31"),row("s256","p","o32")}}}},
            {"bucket65537",65537,false,D::Fault::None,{{false,{row("s0","p","o0")}},{true,{row("s0","p","o0")}},{false,{row("s256","p","o1")}}}},
            {"missing_bucket",4096,false,D::Fault::None,{{true,{row("s20","r","o0")}},{false,{row("s20","r","o0")}},{true,{row("s20","r","o1")}}}},
            {"multiple_predicates",4096,false,D::Fault::None,{{false,{row("s0","p","o0"),row("s0","q","o0")}},{true,{row("s0","p","o0"),row("s0","q","o0")}},{false,{row("s20","p","o0")}}}},
            {"unknown_insert",4096,false,D::Fault::None,{{true,{row("new","p","o0")}},{false,{row("new","p","o0")}},{true,{row("s20","p","o1")}}}},
            {"literal_insert",4096,false,D::Fault::None,{{true,{row("s0","p","\"lit\"")}},{false,{row("s0","p","\"lit\"")}},{true,{row("s20","p","o1")}}}},
            {"one_operation",4096,false,D::Fault::None,{{false,{row("s0","p","o0"),row("s0","p","o1")}}}},
            {"two_operations",4096,false,D::Fault::None,{{false,{row("s0","p","o0"),row("s0","p","o1")}},{true,{row("s20","p","o0"),row("s20","p","o1")}}}},
            {"callback_fault",4096,true,D::Fault::Callback,{{false,{row("s0","p","o0"),row("s0","p","o1")}},{true,{row("s20","p","o0"),row("s20","p","o1")}},{false,{row("s0","p","o2")}},{true,{row("s20","p","o2")}}}},
            {"cancel_before_second",4096,true,D::Fault::Cancel,{{false,{row("s0","p","o0"),row("s0","p","o1")}},{true,{row("s20","p","o0"),row("s20","p","o1")}},{false,{row("s0","p","o2")}},{true,{row("s20","p","o2")}}}},
            {"encoder_fault",4096,true,D::Fault::Encode,{{false,{row("s0","p","o0"),row("s0","p","o1")}},{true,{row("s20","p","o0"),row("s20","p","o1")}},{false,{row("s0","p","o2")}},{true,{row("s20","p","o2")}}}},
            {"rebuild_fault",4096,true,D::Fault::Rebuild,{{false,{row("s0","p","o0"),row("s0","p","o1")}},{true,{row("s20","p","o0"),row("s20","p","o1")}},{false,{row("s0","p","o2")}},{true,{row("s20","p","o2")}}}}
        };
        std::cout<<"TBC_FOCUSED_START "<<mode<<'\n';
        for(const auto& c:cases)run(c);
        std::cout<<"TBC_FOCUSED_END "<<cases.size()<<'\n';return 0;
    }catch(const std::exception& e){std::cerr<<"TBC rejected: "<<e.what()<<'\n';return 1;}
}
