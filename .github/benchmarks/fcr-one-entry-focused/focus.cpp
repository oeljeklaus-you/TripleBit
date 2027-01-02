// FCR matched focused correctness only. Fixed binary stdout, no files/timing.
#include <triplebit.hpp>
#include "observer.hpp"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>

namespace {
using triplebit::Store;
namespace fd=triplebit::detail::fcr_diag;
using Row=std::array<fd::Word,4>;
using Pair=std::array<std::string,2>;
constexpr std::size_t cases=14,event_count=3360,row_count=1008;
constexpr std::size_t header_size=64,summary_size=128,event_size=16,row_size=8,trailer_size=32;
constexpr std::size_t bitmap_size=(event_count+7)/8,control_count=8,control_size=64;
constexpr std::size_t wire_size=header_size+cases*summary_size+event_count*event_size+row_count*row_size+
                                3*bitmap_size+control_count*control_size+trailer_size;
static_assert(wire_size==65484&&wire_size<=65536);
#if defined(TRIPLEBIT_EXPERIMENTAL_FCR_ONE_ENTRY) && TRIPLEBIT_EXPERIMENTAL_FCR_ONE_ENTRY == 1
constexpr fd::Word mode=1;
#else
constexpr fd::Word mode=0;
#endif
using Control=std::array<fd::Word,32>;
void need(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::string iri(std::string s){return "<urn:fcr:"+s+">";}
std::string a(unsigned i){return iri("a:"+std::to_string(i));}
std::string b(unsigned i){return iri("b:"+std::to_string(i));}
std::string c(unsigned i){return iri("c:"+std::to_string(i));}
std::string z(unsigned i,unsigned j){return iri("z:"+std::to_string(i)+":"+std::to_string(j));}
enum Kind:fd::Word{Missing=1,Positive=2,Alternating=3,Mixed=4,DatasetSuppressed=5,FilterFalse=6,InnerMixed=7};
struct Fixture {
    std::vector<std::string> terms{""};
    std::map<std::string,fd::Word,std::less<>> ids;
    std::array<fd::Word,4> pred{};
    std::ostringstream input;
    std::vector<Row> expected;
    unsigned rows=0;
    fd::Word intern(const std::string& name){
        if(const auto it=ids.find(name);it!=ids.end())return it->second;
        need(terms.size()<=fd::na,"term id overflow");
        const auto id=static_cast<fd::Word>(terms.size());
        terms.push_back(name);ids.emplace(name,id);return id;
    }
    fd::Word lookup(std::string_view name)const{
        const auto it=ids.find(name);need(it!=ids.end(),"lexical term outside fixture");return it->second;
    }
    void add(const Pair& pair,unsigned i){
        constexpr std::array<const char*,4> pn{"p","q","r","l"};
        const auto p=iri(pn[i]);intern(pair[0]);pred[i]=intern(p);intern(pair[1]);
        input<<pair[0]<<' '<<p<<' '<<pair[1]<<" .\n";++rows;
    }
    Fixture(unsigned f,Kind kind){
        const Kind graph_kind=kind==DatasetSuppressed?Missing:kind==FilterFalse?Positive:kind;
        std::array<std::vector<Pair>,4> patterns;
        patterns[0]={{a(1),b(1)},{a(2),b(2)}};
        patterns[1]={{a(1),c(1)},{a(2),c(2)}};
        if(graph_kind==Positive)patterns[2]={{b(1),c(1)},{b(2),c(2)}};
        else if(graph_kind==Mixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(2),c(2)}};
        else if(graph_kind==InnerMixed)patterns[2]={{b(1),c(2)},{b(2),c(1)},{b(1),c(1)}};
        else patterns[2]={{b(1),c(2)},{b(2),c(1)}};
        if(graph_kind==Alternating){
            patterns[1].push_back({a(1),c(3)});patterns[1].push_back({a(2),c(4)});
            patterns[2].push_back({b(1),c(4)});patterns[2].push_back({b(2),c(3)});
        }
        for(unsigned i=1;i<=2;++i)for(unsigned j=0;j<f;++j)patterns[3].push_back({a(i),z(i,j)});
        for(unsigned i=0;i<3;++i)while(patterns[i].size()<2*f+2+i){
            const auto n=std::to_string(patterns[i].size()),p=std::to_string(i);
            patterns[i].push_back({iri("decoy:s:"+p+":"+n),iri("decoy:o:"+p+":"+n)});
        }
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        need(rows==8*f+9&&terms.size()<=fd::na,"fixture row/term count");
        if(kind==Positive||kind==Mixed||kind==InnerMixed){
            for(unsigned i=kind==Mixed?2:1;i<=(kind==InnerMixed?1:2);++i)for(unsigned j=0;j<f;++j)
                expected.push_back({lookup(a(i)),lookup(b(i)),lookup(c(i)),lookup(z(i,j))});
        }
    }
    explicit Fixture(const std::array<std::vector<Pair>,4>& patterns,const std::vector<std::array<std::string,4>>& output){
        for(unsigned i=0;i<4;++i)for(const auto& pair:patterns[i])add(pair,i);
        for(const auto& row:output)expected.push_back({lookup(row[0]),lookup(row[1]),lookup(row[2]),lookup(row[3])});
    }
};
struct Packet {
    std::array<fd::Summary,cases> summaries{};
    std::array<fd::Event,event_count> events{};
    std::array<Row,row_count> rows{};
    std::array<std::array<unsigned char,bitmap_size>,3> bitmaps{};
    std::array<Control,control_count> controls{};
    std::size_t next_case=0,next_event=0,next_row=0,next_control=0;
    void run(unsigned f,Kind kind){
        need(next_case<cases,"case cap");
        Fixture fixture(f,kind);
        std::istringstream input(fixture.input.str());
        auto store=Store::build(input);
        need(store.size()==fixture.rows,"actual fixture graph row count");
        std::string query_text="SELECT ?a ?b ?c ?z WHERE { ?a <urn:fcr:p> ?b . ?a <urn:fcr:q> ?c . ?b <urn:fcr:r> ?c . ?a <urn:fcr:l> ?z . ";
        if(kind==FilterFalse)query_text+="FILTER(false) ";
        query_text+="}";
        std::istringstream query_input(query_text);
        const auto query=triplebit::parse_query(query_input);
        need(query.form==triplebit::Query::Form::Select&&query.projection.size()==4,"parsed SELECT");
        if(kind==FilterFalse)need(static_cast<bool>(query.group),"actual algebra FILTER root");
        else need(!query.group&&query.patterns.size()==4,"actual plain BGP");
        fd::Observer observer;
        observer.init(static_cast<fd::Word>(next_case),kind,static_cast<fd::Word>(f),
                      static_cast<fd::Word>(store.size()),fixture.pred,
                      static_cast<fd::Word>(next_event),static_cast<fd::Word>(next_row));
        std::size_t called=0;
        const auto accept=[&](const Store::Row& row){
            need(called<fixture.expected.size()&&next_row<rows.size()&&row.size()==4,"callback count or width");
            Row actual{};
            for(std::size_t i=0;i<4;++i){
                const auto want=fixture.expected[called][i];
                need(row[i]==fixture.terms[want],"exact ordered lexical row differs");
                actual[i]=fixture.lookup(row[i]);need(actual[i]==want,"lexical id differs");
            }
            rows[next_row++]=actual;++called;
        };
        {
            fd::Arm arm(observer);
            if(kind==DatasetSuppressed){triplebit::Dataset dataset(std::move(store));dataset.select(query,accept,1);}
            else store.select(query,accept);
        }
        need(fd::armed==nullptr&&called==fixture.expected.size(),"arm or callback closure");
        observer.finished(called,true);
        const std::size_t expected_events=kind==DatasetSuppressed||kind==FilterFalse?0:
                                          kind==Alternating?4*f:2*f;
        need(observer.count==expected_events&&observer.count<=events.size()-next_event&&
             observer.s[44]==0&&observer.s[48]==0&&
             observer.s[50]==0&&observer.s[51]==0&&observer.s[61]==0,"diagnostic incomplete/fault");
        const std::size_t skipped=mode?(kind==Missing?2*(f-1):kind==Mixed?f-1:0):0;
        need(observer.s[47]==skipped&&observer.s[37]+skipped==expected_events&&
             observer.s[38]+skipped==expected_events&&observer.s[49]+skipped==observer.s[40]&&
             observer.positive_clear==(mode?observer.s[39]:0),"exact actual physical/skip conservation");
        if(kind==DatasetSuppressed)need(observer.s[5]==2&&observer.s[53]==1&&observer.s[52]==0,"Dataset arm suppression");
        else if(kind==FilterFalse)need(observer.s[5]==3&&observer.s[54]==1&&observer.s[52]==1,"algebra arm rejection");
        else need(observer.s[5]==1&&observer.s[52]==1&&observer.s[53]==0&&observer.s[54]==0,"admitted actual route");
        summaries[next_case++]=observer.s;
        for(std::size_t i=0;i<observer.count;++i){
            events[next_event]=observer.events[i];
            const unsigned char bit=static_cast<unsigned char>(1U<<(next_event%8));
            if(observer.skip_bits[i])bitmaps[0][next_event/8]|=bit;
            if(observer.reset_bits[i])bitmaps[1][next_event/8]|=bit;
            if(observer.first_bits[i])bitmaps[2][next_event/8]|=bit;
            ++next_event;
        }
    }
    static triplebit::Query query(std::string text){
        std::istringstream in(text);return triplebit::parse_query(in);
    }
    static std::string plain(std::string projection="?a ?b ?c ?z",std::string r="r",std::string suffix=""){
        return "SELECT "+projection+" WHERE { ?a <urn:fcr:p> ?b . ?a <urn:fcr:q> ?c . ?b <urn:fcr:"+r+"> ?c . ?a <urn:fcr:l> ?z . } "+suffix;
    }
    static Store make_store(const Fixture& fixture,bool analyzed=false){
        std::istringstream in(fixture.input.str());
        auto store=analyzed?Store::fcr_focus_build_analyzed(in):Store::build(in);
        need(store.size()==fixture.rows,"control actual fixture graph rows");
        return store;
    }
    struct Deliberate final:std::exception {const char* what()const noexcept override{return "FCR deliberate callback";}};
    struct ControlResult {
        std::vector<Row> output;
        std::array<fd::Observer*,3> seen{};
        unsigned n=0,terminal=0,nested_distinct=0,second=0;
        void attach(fd::Observer& o){need(n<seen.size(),"control observer count");seen[n++]=&o;}
        void callback(const Fixture& f,const Store::Row& row,std::size_t index){
            need(index<f.expected.size()&&row.size()==4&&output.size()<2,"control exact output bound");
            Row actual{};
            for(std::size_t j=0;j<4;++j){actual[j]=f.lookup(row[j]);need(row[j]==f.terms[f.expected[index][j]]&&actual[j]==f.expected[index][j],"control lexical output order");}
            output.push_back(actual);
        }
        Control words(unsigned id){
            Control out{};out[0]=static_cast<fd::Word>(id);out[1]=static_cast<fd::Word>(terminal);
            const auto add=[&](unsigned i,unsigned v){need(v<=fd::na-out[i],"control word overflow");out[i]=static_cast<fd::Word>(out[i]+v);};
            need(n&&n<=3&&fd::armed==nullptr&&!fd::direct_marker,"control ownership closure");
            out[5]=seen[0]->s[8];out[24]=seen[0]->s[15];out[25]=seen[0]->pair_root;
            for(unsigned k=0;k<n;++k){
                const auto& o=*seen[k];
                need(o.s[52]==1&&o.s[53]==0&&o.s[44]==0&&o.s[48]==0&&o.s[50]==0&&o.s[51]==0&&o.s[61]==0,"control actual callback/physical fault");
                need(o.s[37]+o.s[47]==o.s[36]&&o.s[38]+o.s[47]==o.s[36]&&o.s[49]+o.s[47]==o.s[40]&&o.s[56]==o.count,"control physical conservation");
                need(o.s[8]==out[5],"control both actual routes equal");
                add(2,o.s[52]);add(3,o.direct);add(4,o.s[5]==1);add(6,o.s[36]);add(7,o.s[37]);add(8,o.s[38]);add(9,o.s[47]);
                add(10,o.wrong);add(11,o.sentinel);add(12,o.s[46]);add(15,o.actual_route);add(26,o.s[10]);add(27,o.actual_wrong_disarm);
                add(28,o.reaudit);add(29,o.positive_clear);
            }
            need(out[12]==output.size()&&output.size()<=2,"control exact callback closure");
            out[13]=static_cast<fd::Word>(terminal);out[14]=1;out[30]=static_cast<fd::Word>(nested_distinct);out[31]=static_cast<fd::Word>(second);
            for(std::size_t i=0;i<output.size();++i)for(std::size_t j=0;j<4;++j)out[16+4*i+j]=output[i][j];
            return out;
        }
    };
    static void init_control(fd::Observer& o,const Fixture& f,unsigned id){
        o.init(static_cast<fd::Word>(id),0,0,static_cast<fd::Word>(f.rows),f.pred,0,0,true);
    }
    void controls_run(){
        for(unsigned id=1;id<=5;++id){
            Fixture fixture(16,id==4?Positive:Missing);
            auto store=make_store(fixture,id==2);
            auto q=query(id==3?plain("?b ?a ?c ?z"):id==4?plain("?a ?b ?c ?z","r","LIMIT 1"):id==5?plain("?a ?b ?c ?z","missing"):plain());
            fd::Observer o;init_control(o,fixture,id);ControlResult result;result.attach(o);std::size_t called=0;
            const auto emit=[&](const Store::Row& row){result.callback(fixture,row,called++);};
            {fd::Arm arm(o);if(id==1)store.select_parallel(q,emit,1);else store.select(q,emit);}
            need(called==(id==4?1U:0U),"control fixed callback count");
            o.finished(called,true,id==4);
            controls[next_control++]=result.words(id);
        }
        {
            const std::string z0=iri("z:s");
            const std::array<std::vector<Pair>,4> edges{{
                {{a(1),b(2)},{a(1),b(3)},{a(2),b(2)}},
                {{a(1),c(2)},{a(2),c(1)},{a(2),c(2)},{a(3),c(3)}},
                {{b(1),c(2)},{b(1),c(3)},{b(2),c(1)},{b(2),c(3)},{b(3),c(2)}},
                {{a(1),z0},{a(2),z0},{a(3),z0}}
            }};
            Fixture fixture(edges,{{a(1),b(3),c(2),z0},{a(2),b(2),c(1),z0}});
            auto store=make_store(fixture);auto q=query(plain());
            fd::Observer o;init_control(o,fixture,6);ControlResult result;result.attach(o);std::size_t called=0;
            {fd::Arm arm(o);store.select(q,[&](const Store::Row& row){result.callback(fixture,row,called++);});}
            need(called==2,"wrong-final two callbacks");o.finished(called,true);
            controls[next_control++]=result.words(6);
        }
        {
            Fixture positive(1,Mixed),missing(16,Missing);
            auto old=make_store(positive);auto fresh=make_store(missing);auto q=query(plain());
            fd::Observer a,b,c;init_control(a,positive,7);init_control(b,positive,7);init_control(c,missing,7);ControlResult result;
            result.attach(a);std::size_t called=0;
            try{fd::Arm arm(a);old.select(q,[&](const Store::Row& row){result.callback(positive,row,called++);throw Deliberate{};});}
            catch(const Deliberate& e){need(std::string_view(e.what())=="FCR deliberate callback","exact deliberate exception");result.terminal=1;}
            need(result.terminal==1&&called==1&&fd::armed==nullptr&&!fd::direct_marker,"callback throw exact closure");
            a.finished(called,true,true);result.attach(b);std::size_t old_recheck=0;
            {fd::Arm arm(b);old.select(q,[&](const Store::Row& row){result.callback(positive,row,old_recheck++);});}
            need(old_recheck==1&&a.graph&&a.graph==b.graph,"same old pinned graph complete recheck");
            b.finished(old_recheck,true);result.attach(c);std::size_t fresh_recheck=0;
            {fd::Arm arm(c);fresh.select(q,[&](const Store::Row&){++fresh_recheck;});}
            need(fresh_recheck==0&&c.graph&&c.graph!=a.graph,"distinct fresh missing graph complete recheck");
            c.finished(fresh_recheck,true);result.nested_distinct=1;result.second=2;
            controls[next_control++]=result.words(7);
        }
        {
            Fixture old_fixture(1,Mixed),inner_fixture(1,InnerMixed);
            auto old=make_store(old_fixture);auto inner=make_store(inner_fixture);auto q=query(plain());
            fd::Observer outer,nested;init_control(outer,old_fixture,8);init_control(nested,inner_fixture,8);
            ControlResult result;result.attach(outer);std::size_t called=0,inner_called=0;
            {fd::Arm arm(outer);old.select(q,[&](const Store::Row& row){
                result.callback(old_fixture,row,called++);need(called==1,"single outer reentry");
                result.attach(nested);
                {fd::Arm nested_arm(nested);inner.select(q,[&](const Store::Row& inner_row){result.callback(inner_fixture,inner_row,inner_called++);});}
                need(inner_called==1&&outer.graph&&nested.graph&&outer.graph!=nested.graph,"distinct actual reentrant graph pins");
                nested.finished(inner_called,true);result.nested_distinct=1;
            });}
            need(called==1&&inner_called==1,"outer resumed exact callbacks");outer.finished(called,true);result.second=1;
            controls[next_control++]=result.words(8);
        }
        need(next_control==control_count,"fixed control roster closure");
    }
    void output(){
        need(next_case==cases&&next_event==event_count&&next_row==row_count&&next_control==control_count,"packet count closure");
        std::array<unsigned char,wire_size> out{};
        const auto put=[&](std::size_t at,fd::Word value){need(at+1<out.size(),"binary bounds");out[at]=value&255;out[at+1]=value>>8;};
        const auto ascii=[&](std::size_t at,std::string_view s){need(at+s.size()<=out.size(),"ascii bounds");for(char ch:s)out[at++]=static_cast<unsigned char>(ch);};
        ascii(0,"FCRF0002");put(8,2);put(10,cases);put(12,event_count);put(14,row_count);put(16,wire_size);
        put(18,event_size);put(20,summary_size);put(22,row_size);put(24,1);put(26,mode);
        constexpr std::string_view hash="c1d0b5089e1e93006918fca7d7b0e1ecfb2c7aaa6301e822134501b63d2953a6";
        const auto hex=[](char ch)->unsigned{return ch<='9'?ch-'0':ch-'a'+10;};
        for(std::size_t i=0;i<32;++i)out[28+i]=static_cast<unsigned char>(16*hex(hash[2*i])+hex(hash[2*i+1]));
        put(60,header_size);put(62,trailer_size);
        std::size_t at=header_size;
        for(const auto& s:summaries)for(auto word:s){put(at,word);at+=2;}
        for(const auto& e:events)for(auto word:e){put(at,word);at+=2;}
        for(const auto& r:rows)for(auto word:r){put(at,word);at+=2;}
        for(const auto& bits:bitmaps)for(auto byte:bits){need(at<out.size(),"bitmap bound");out[at++]=byte;}
        for(const auto& control:controls)for(auto word:control){put(at,word);at+=2;}
        need(at==wire_size-trailer_size,"wire closure");
        ascii(at,"FCR_FOCUSED_CLOSED_V2");
        std::cout.write(reinterpret_cast<const char*>(out.data()),static_cast<std::streamsize>(out.size()));
        need(static_cast<bool>(std::cout),"raw stdout write");
    }
};
}
int main(int argc,char**){
    try{
        need(argc==1,"zero argv");
        Packet packet;
        for(unsigned f:{16U,64U,256U})for(Kind kind:{Missing,Positive,Alternating,Mixed})packet.run(f,kind);
        packet.run(16,DatasetSuppressed);packet.run(16,FilterFalse);
        packet.controls_run();packet.output();return 0;
    }catch(const std::exception& e){std::cerr<<"FCR diagnostic rejected: "<<e.what()<<'\n';return 1;}
}
