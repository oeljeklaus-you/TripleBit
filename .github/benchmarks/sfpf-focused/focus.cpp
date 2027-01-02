// Exact synthetic matched public scan correctness; no timing.
#include <triplebit.hpp>
#include "observer.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <functional>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
using triplebit::Store;using triplebit::Query;
using Triple=std::array<std::string,3>;
using Row=std::vector<std::string>;
using Rows=std::vector<Row>;
using Pattern=std::array<std::string,3>;
namespace {
#if defined(TRIPLEBIT_PRIVATE_SCAN_FILTER_PROJECT_FUSION) && TRIPLEBIT_PRIVATE_SCAN_FILTER_PROJECT_FUSION == 1
constexpr unsigned mode=1;
#elif !defined(TRIPLEBIT_PRIVATE_SCAN_FILTER_PROJECT_FUSION)
constexpr unsigned mode=0;
#else
#error fixed matched roles only
#endif
void need(bool ok,const char* why){if(!ok)throw std::logic_error(why);}
std::string iri(std::string_view s){return "<urn:sfp:"+std::string(s)+">";}
std::string e(unsigned i){std::ostringstream x;x<<'e'<<std::setw(5)<<std::setfill('0')<<i;return iri(x.str());}
const auto p=iri("p"),q=iri("q"),anchor=iri("anchor");
struct Fixture {
    std::vector<Triple> raw,unique;
    std::map<std::string,unsigned> ids;
    explicit Fixture(std::vector<Triple> rows):raw(std::move(rows)){
        std::set<Triple> seen;
        for(const auto& t:raw){
            for(const auto& x:t)if(!ids.contains(x))ids.emplace(x,static_cast<unsigned>(ids.size()+1));
            if(seen.insert(t).second)unique.push_back(t);
        }
    }
    Store store()const{
        std::ostringstream text;for(const auto& t:raw)text<<t[0]<<' '<<t[1]<<' '<<t[2]<<" .\n";
        std::istringstream in(text.str());auto s=Store::build(in);
        need(s.size()==unique.size(),"exact independent graph cardinality");return s;
    }
};
Fixture make(bool sparse){
    std::vector<Triple> rows;
    for(unsigned i=1;i<=(sparse?2048u:260u);++i)rows.push_back({e(i),anchor,e(i)});
    if(sparse){
        for(unsigned i=0;i<130;++i)rows.push_back({e(4*i+1),p,e(1024+i)});
        for(unsigned i=0;i<64;++i)rows.push_back({e(4*i+1),p,e(4*i+1)});
    }else for(unsigned i=1;i<=130;++i)for(unsigned j=1;j<=3;++j)rows.push_back({e(i),p,e(j)});
    rows.insert(rows.end(),{{p,p,e(1)},{e(1),p,p},{p,p,p},{e(2),q,q},{q,p,q}});
    rows.push_back(rows.front());return Fixture(std::move(rows));
}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
std::string where(const Pattern& a){return a[0]+" "+a[1]+" "+a[2]+" .";}
Query query(const Pattern& a,const std::vector<std::string>& projection,
            std::uint64_t offset=0,std::optional<std::uint64_t> limit={}){
    std::string text="SELECT ";std::set<std::string> seen;
    for(const auto& x:projection)if(seen.insert(x).second)text+='?'+x+" ";
    text+="WHERE { "+where(a)+" }";
    if(offset)text+=" OFFSET "+std::to_string(offset);
    if(limit)text+=" LIMIT "+std::to_string(*limit);
    auto result=parse(text);result.projection=projection;return result;
}
bool variable(const std::string& x){return !x.empty()&&x.front()=='?';}
Rows oracle(const Fixture& f,const Pattern& a,const std::vector<std::string>& projection,
            std::uint64_t offset=0,std::optional<std::uint64_t> limit={}){
    std::vector<Triple> matches;
    for(const auto& t:f.unique){
        bool ok=true;
        for(unsigned i=0;i<3;++i){
            if(!variable(a[i])&&a[i]!=t[i])ok=false;
            for(unsigned j=0;j<i;++j)if(variable(a[i])&&a[i]==a[j]&&t[i]!=t[j])ok=false;
        }
        if(ok)matches.push_back(t);
    }
    const bool reversed=variable(a[0])&&!variable(a[2]);
    const auto key=[&](const Triple& t){return std::array{f.ids.at(t[1]),f.ids.at(t[reversed?2:0]),f.ids.at(t[reversed?0:2])};};
    std::sort(matches.begin(),matches.end(),[&](const auto& x,const auto& y){return key(x)<key(y);});
    Rows result;
    for(const auto& t:matches){
        if(offset){--offset;continue;}if(limit&&*limit==0)break;
        Row row;
        for(const auto& x:projection){
            const auto v=std::find(a.begin(),a.end(),"?"+x);
            need(v!=a.end(),"oracle bound projection");row.push_back(t[static_cast<std::size_t>(v-a.begin())]);
        }
        result.push_back(std::move(row));if(limit)--*limit;
    }
    return result;
}
struct Exact {
    Rows want,got;
    bool bag=false;
    Exact(Rows rows,bool unordered=false):want(std::move(rows)),bag(unordered){}
    void add(const Store::Row& row){
        need(got.size()<want.size(),"exact callback cardinality");
        Row own;for(auto x:row)own.emplace_back(x);
        if(!bag)need(own==want[got.size()],"exact lexical row and order");
        got.push_back(std::move(own));
    }
    void finish(){
        if(bag){std::sort(want.begin(),want.end());std::sort(got.begin(),got.end());}
        need(got==want,"exact full lexical row sequence/bag multiplicity");
    }
};
struct Deliberate final:std::exception{const char* what()const noexcept override{return "SFPF deliberate callback";}};
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    const auto byte=[&](unsigned char v){h^=v;h*=1099511628211ULL;};
    const auto word=[&](std::size_t n){need(n<=0xffffffffULL,"bounded fingerprint field");for(unsigned j=0;j<4;++j)byte(static_cast<unsigned char>(n>>(8*j)));};
    for(const auto& row:rows){word(row.size());for(const auto& x:row){word(x.size());for(unsigned char ch:x)byte(ch);}}
    return h;
}
void result(std::string_view id,const sfpf_diag::Trace& t,const Rows& rows,unsigned terminal){
    std::cout<<"SFPF_CASE "<<id<<' '<<t.fused<<' '<<t.serial<<' '<<t.requests<<' '<<t.input<<' '<<t.selected<<' '<<t.staged<<' '<<t.lexical<<' '<<rows.size()<<' '<<terminal<<' '<<fingerprint(rows)<<'\n';
}
void primary(std::string_view id,const Fixture& f,const Store& s,const Pattern& a,
             const std::vector<std::string>& proj,std::uint64_t offset=0,std::optional<std::uint64_t> limit={},
             unsigned terminal=0,std::size_t at=0,bool dataset=false){
    auto expected=oracle(f,a,proj,offset,limit);auto qr=query(a,proj,offset,limit);
    if(terminal==1)expected.clear(); // pre-cancel
    if(terminal==2||terminal==3){need(at<=expected.size(),"exact prefix");expected.resize(at);}
    Exact out(std::move(expected));sfpf_diag::Trace t;std::stop_source stop;
    if(terminal==1)stop.request_stop();
    unsigned ended=0;
    {
        sfpf_diag::Arm arm(t);
        const auto cb=[&](const Store::Row& row){
            out.add(row);
            if(out.got.size()==at){
                if(terminal==2)stop.request_stop();
                if(terminal==3)throw Deliberate{};
            }
        };
        try{
            if(dataset){triplebit::Dataset d(s);d.select(qr,cb,1,stop.get_token());}
            else s.select_parallel(qr,cb,1,stop.get_token());
        }catch(const Deliberate& x){need(terminal==3&&std::string_view(x.what())=="SFPF deliberate callback","exact callback exception");ended=3;}
         catch(const std::runtime_error& x){need((terminal==1||terminal==2)&&std::string_view(x.what())=="query cancelled","exact cancellation");ended=terminal;}
    }
    need(sfpf_diag::active==nullptr&&ended==terminal,"exact terminal and trace closure");out.finish();result(id,t,out.got,ended);
}
void reenter(const Fixture& a,const Store& outer,const Fixture& b,const Store& inner){
    const Pattern x{"?s",p,"?o"};const std::vector<std::string> proj{"s","o"};const auto qr=query(x,proj);
    Exact out(oracle(a,x,proj)),in(oracle(b,x,proj));sfpf_diag::Trace to,ti;
    {
        sfpf_diag::Arm hold(to);
        outer.select(qr,[&](const Store::Row& row){
            out.add(row);
            if(out.got.size()==1){sfpf_diag::Arm nested(ti);inner.select(qr,[&](const Store::Row& nested_row){in.add(nested_row);});}
            need(sfpf_diag::active==&to,"outer trace lifetime after nested public select");
        });
    }
    need(sfpf_diag::active==nullptr,"nested trace closure");out.finish();in.finish();
    result("T22_outer",to,out.got,0);result("T22_inner",ti,in.got,0);
}
void control(std::string_view id,Rows want,const std::function<void(const std::function<void(const Store::Row&)>&)>& invoke,bool bag=false){
    Exact out(std::move(want),bag);sfpf_diag::Trace t;
    {sfpf_diag::Arm arm(t);invoke([&](const Store::Row& row){out.add(row);});}
    need(t.fused==0&&sfpf_diag::active==nullptr,"fallback never enters fusion");out.finish();
    std::cout<<"SFPF_CONTROL "<<id<<' '<<out.got.size()<<" 0 "<<fingerprint(out.got)<<'\n';
}
}
int main(int argc,char**){
    try{
        need(argc==1,"zero argv");std::cout<<"SFPF_START "<<mode<<'\n';
        auto df=make(false),sf=make(true);auto dense=df.store(),sparse=sf.store();
        const Pattern scan{"?s",p,"?o"};const std::vector<std::string> so{"s","o"};
        primary("T01",df,dense,scan,so);primary("T02",df,dense,scan,{"o","s"});
        primary("T03",df,dense,scan,{"o"});primary("T04",df,dense,scan,{"s","s","o"});
        primary("T05",df,dense,{e(1),"?p","?o"},{"p","o"});
        primary("T06",df,dense,{"?s","?p",e(1)},{"p","s"});
        primary("T07",df,dense,{e(1),"?p",e(1)},{"p"});
        primary("T08",df,dense,{"?s",p,"?s"},{"s"});
        primary("T09",df,dense,{"?x","?x","?o"},{"x","o"});
        primary("T10",df,dense,{"?s","?x","?x"},{"s","x"});
        primary("T11",df,dense,{"?x","?x","?x"},{"x"});
        primary("T12",sf,sparse,scan,so,63,65);
        primary("T13",sf,sparse,scan,so,64,1);
        primary("T14",sf,sparse,scan,so,1000,1);
        primary("T15",sf,sparse,scan,so,0,0);
        primary("T16",sf,sparse,{"?s",iri("missing"),"?o"},so);
        primary("T17",sf,sparse,{e(2),p,"?o"},{"o"});
        primary("T18",df,dense,scan,so,0,{},0,0,true);
        primary("T19",df,dense,scan,so,0,{},1);
        primary("T20",df,dense,scan,so,0,{},2,65);
        primary("T21",df,dense,scan,so,0,{},3,65);
        // After callback throw, prove exact complete repeat on same immutable owner.
        primary("T21_repeat",df,dense,scan,so);
        reenter(df,dense,sf,sparse);
        auto distinct=query(scan,{"o"});distinct.distinct=true;Rows distinct_rows;std::set<Row> seen;
        for(auto r:oracle(df,scan,{"o"}))if(seen.insert(r).second)distinct_rows.push_back(std::move(r));
        control("C23",std::move(distinct_rows),[&](const auto& cb){dense.select(distinct,cb);});
        auto scan_q=query(scan,so);const auto all=oracle(df,scan,so);
        control("C24",all,[&](const auto& cb){dense.select_parallel(scan_q,cb,2);},true);
        control("C25_profile",all,[&](const auto& cb){const auto profile=dense.profile(scan_q,cb,1);
            need(profile.plan.strategy==triplebit::QueryPlan::Strategy::SerialScan&&profile.actual_strategy==triplebit::QueryPlan::Strategy::SerialScan&&profile.column_input_rows==all.size()&&profile.column_selected_rows==all.size()&&profile.column_batches==(all.size()+63)/64,"exact public profile scan counters");});
        control("C25_explain",{},[&](const auto&){auto plan=dense.explain(scan_q,1);need(plan.strategy==triplebit::QueryPlan::Strategy::SerialScan&&plan.workers==1,"exact Explain strategy");});
        const std::vector<std::string> broad{"s","o","s","o"};auto broad_q=query(scan,broad);
        control("C26_broad",oracle(df,scan,broad),[&](const auto& cb){dense.select(broad_q,cb);});
        const Pattern bound{e(1),p,"?o"};auto order_q=parse("SELECT ?o WHERE { "+where(bound)+" } ORDER BY DESC(?o)");auto order_rows=oracle(df,bound,{"o"});
        std::sort(order_rows.begin(),order_rows.end(),std::greater<>{});control("C26_order",std::move(order_rows),[&](const auto& cb){dense.select(order_q,cb);});
        auto filter_q=parse("SELECT ?s ?o WHERE { "+where(scan)+" FILTER(?s = "+e(1)+") }");auto filter_rows=all;
        std::erase_if(filter_rows,[](const Row& r){return r[0]!=e(1);});
        control("C26_algebra",std::move(filter_rows),[&](const auto& cb){dense.select(filter_q,cb);},true);
        auto ask_q=parse("ASK WHERE { "+where(scan)+" }");control("C26_ask",{},[&](const auto&){need(dense.ask(ask_q),"exact true ASK");});
        auto join_q=parse("SELECT ?s ?o WHERE { "+where(scan)+" ?s "+anchor+" ?s . }");
        auto join_rows=all;std::erase_if(join_rows,[&](const Row& r){return std::find(df.unique.begin(),df.unique.end(),Triple{r[0],anchor,r[0]})==df.unique.end();});
        control("C26_join",std::move(join_rows),[&](const auto& cb){dense.select(join_q,cb);},true);
        triplebit::Dataset ds(dense);const auto named=iri("n");ds.add_graph(named,sparse);
        auto named_q=parse("SELECT ?s ?o WHERE { GRAPH "+named+" { "+where(scan)+" } }");
        control("C26_named",oracle(sf,scan,so),[&](const auto& cb){ds.select(named_q,cb);},true);
        // Tiny synthetic, self-contained disk control; exact private directory
        // removed before output inventory; no external corpus or persistent file.
        const std::filesystem::path scratch="sfp_disk_control";need(std::filesystem::create_directory(scratch),"fresh exact disk control directory");
        {
            Fixture tiny({{e(1),p,e(2)},{e(2),p,e(1)},{e(1),anchor,e(1)}});
            auto tiny_store=tiny.store();const auto path=scratch/"graph.tb";tiny_store.save(path);
            auto disk=Store::open_disk(path,1024*1024);
            control("C26_disk",oracle(tiny,scan,so),[&](const auto& cb){disk.select(scan_q,cb);},true);
        }
        need(std::filesystem::remove_all(scratch)>0&&!std::filesystem::exists(scratch),"exact synthetic disk cleanup");
        std::cout<<"SFPF_END 35\n";return 0;
    }catch(const std::exception& x){std::cerr<<"SFPF_FAIL "<<x.what()<<'\n';return 1;}
}
