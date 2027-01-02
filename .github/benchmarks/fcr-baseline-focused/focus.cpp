// FCR baseline-only natural route diagnostic. Fixed binary stdout, no files/timing.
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
constexpr std::size_t wire_size=header_size+cases*summary_size+event_count*event_size+row_count*row_size+trailer_size;
static_assert(wire_size==63712&&wire_size<=65536);
void need(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
std::string iri(std::string s){return "<urn:fcr:"+s+">";}
std::string a(unsigned i){return iri("a:"+std::to_string(i));}
std::string b(unsigned i){return iri("b:"+std::to_string(i));}
std::string c(unsigned i){return iri("c:"+std::to_string(i));}
std::string z(unsigned i,unsigned j){return iri("z:"+std::to_string(i)+":"+std::to_string(j));}
enum Kind:fd::Word{Missing=1,Positive=2,Alternating=3,Mixed=4,DatasetSuppressed=5,FilterFalse=6};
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
        if(kind==Positive||kind==Mixed){
            for(unsigned i=kind==Positive?1:2;i<=2;++i)for(unsigned j=0;j<f;++j)
                expected.push_back({lookup(a(i)),lookup(b(i)),lookup(c(i)),lookup(z(i,j))});
        }
    }
};
struct Packet {
    std::array<fd::Summary,cases> summaries{};
    std::array<fd::Event,event_count> events{};
    std::array<Row,row_count> rows{};
    std::size_t next_case=0,next_event=0,next_row=0;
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
             observer.s[44]==0&&observer.s[47]==0&&observer.s[48]==0&&observer.s[49]==0&&
             observer.s[50]==0&&observer.s[51]==0&&observer.s[61]==0,"diagnostic incomplete/fault");
        if(kind==DatasetSuppressed)need(observer.s[5]==2&&observer.s[53]==1&&observer.s[52]==0,"Dataset arm suppression");
        else if(kind==FilterFalse)need(observer.s[5]==3&&observer.s[54]==1&&observer.s[52]==1,"algebra arm rejection");
        else need(observer.s[5]==1&&observer.s[52]==1&&observer.s[53]==0&&observer.s[54]==0,"admitted actual route");
        summaries[next_case++]=observer.s;
        for(std::size_t i=0;i<observer.count;++i)events[next_event++]=observer.events[i];
    }
    void output(){
        need(next_case==cases&&next_event==event_count&&next_row==row_count,"packet count closure");
        std::array<unsigned char,wire_size> out{};
        const auto put=[&](std::size_t at,fd::Word value){need(at+1<out.size(),"binary bounds");out[at]=value&255;out[at+1]=value>>8;};
        const auto ascii=[&](std::size_t at,std::string_view s){need(at+s.size()<=out.size(),"ascii bounds");for(char ch:s)out[at++]=static_cast<unsigned char>(ch);};
        ascii(0,"FCRB0001");put(8,1);put(10,cases);put(12,event_count);put(14,row_count);put(16,wire_size);
        put(18,event_size);put(20,summary_size);put(22,row_size);put(24,1);put(26,0);
        constexpr std::string_view hash="cfd777b2c6974fd1a13cf3fc3f55daa74c527c5cb8c6829aa7837d8710d1d83b";
        const auto hex=[](char ch)->unsigned{return ch<='9'?ch-'0':ch-'a'+10;};
        for(std::size_t i=0;i<32;++i)out[28+i]=static_cast<unsigned char>(16*hex(hash[2*i])+hex(hash[2*i+1]));
        put(60,header_size);put(62,trailer_size);
        std::size_t at=header_size;
        for(const auto& s:summaries)for(auto word:s){put(at,word);at+=2;}
        for(const auto& e:events)for(auto word:e){put(at,word);at+=2;}
        for(const auto& r:rows)for(auto word:r){put(at,word);at+=2;}
        need(at==wire_size-trailer_size,"wire closure");
        ascii(at,"FCR_BASELINE_CLOSED_V1");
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
        packet.output();return 0;
    }catch(const std::exception& e){std::cerr<<"FCR diagnostic rejected: "<<e.what()<<'\n';return 1;}
}
