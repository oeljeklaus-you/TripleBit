#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#ifndef TRIPLEBIT_PRIVATE_INITIAL_BUILD_GROUP_MEMO
#error exact initial group memo mode required
#endif
static_assert(TRIPLEBIT_PRIVATE_INITIAL_BUILD_GROUP_MEMO==0||TRIPLEBIT_PRIVATE_INITIAL_BUILD_GROUP_MEMO==1);
namespace triplebit::detail {
struct SwarDecodeTestAccess {
    using Row=std::array<std::string,3>;
    struct Fixture { std::vector<Row> raw,canonical; };
    static void need(bool x){if(!x)throw std::runtime_error("group fixture mismatch");}
    static void add(Fixture& f,Row raw,Row canonical){ f.raw.push_back(std::move(raw));f.canonical.push_back(std::move(canonical)); }
    static void same(Fixture& f,Row row){add(f,row,row);}
    static void valid(unsigned k,Fixture f) {
        need(f.raw.size()==f.canonical.size());
        std::ostringstream text;
        std::vector<std::string> dictionary{""};
        std::map<std::string,Id> ids;
        std::map<Id,std::vector<Pair>> groups;
        auto intern=[&](const std::string& term){ auto it=ids.find(term);if(it!=ids.end())return it->second;auto id=static_cast<Id>(dictionary.size());dictionary.push_back(term);ids.emplace(term,id);return id;};
        std::size_t repeats=0;Id last=0;
        for(std::size_t i=0;i<f.raw.size();++i){
            auto& r=f.raw[i];auto& q=f.canonical[i];
            text<<r[0]<<' '<<r[1]<<' '<<r[2]<<" .\n";
            Id s=intern(q[0]),p=intern(q[1]),o=intern(q[2]);
            repeats+=(p==last);last=p;groups[p].emplace_back(s,o);
        }
        std::istringstream stream(text.str());auto graph=Graph::build(stream);
        need(stream.eof()&&!stream.bad()&&graph.dictionary_==dictionary&&graph.ids_.size()==ids.size()&&graph.buckets_.size()==groups.size());
        for(const auto& [word,id]:ids) need(graph.lookup(word)==id&&graph.term(id)==word);
        std::uint64_t total=0;
        std::map<Id,std::map<Id,Id>> outgoing,incoming;
        auto check_direction=[&](const Graph::Direction& dir,const std::vector<Pair>& expected,bool object_first){
            std::vector<Pair> actual;
            for(const auto& b:dir.blocks){need(b.object_first==object_first);std::size_t offset=0;for(std::size_t row=0;row<b.size;++row)actual.push_back(b.decode(offset));need(offset==b.bytes.size());}
            need(actual==expected);
        };
        for(auto& [p,rows]:groups){
            std::sort(rows.begin(),rows.end());rows.erase(std::unique(rows.begin(),rows.end()),rows.end());
            auto it=graph.buckets_.find(p);need(it!=graph.buckets_.end()&&it->second.size==rows.size());total+=rows.size();
            check_direction(it->second.so,rows,false);
            for(auto& [s,o]:rows){++outgoing[s][p];++incoming[o][p];std::swap(s,o);}
            std::sort(rows.begin(),rows.end());check_direction(it->second.os,rows,true);
        }
        auto check_postings=[&](const Graph::Postings& actual,const auto& expected){
            need(actual.size()==expected.size());
            for(const auto& [id,by_predicate]:expected){
                auto it=actual.find(id);need(it!=actual.end()&&it->second.size()==by_predicate.size());
                std::uint64_t sum=0;
                for(const auto& [p,deg]:by_predicate){need(it->second.degree(p)==deg);sum+=deg;}
                need(it->second.total==sum);
            }
        };
        check_postings(graph.outgoing_,outgoing);check_postings(graph.incoming_,incoming);
        need(graph.size()==total);
        std::cout<<"group "<<k<<' '<<f.raw.size()<<' '<<total<<' '<<groups.size()<<' '<<dictionary.size()-1<<' '<<repeats<<"\n";
    }
    static int run(){
        for(unsigned k=0;k<14;++k){
            Fixture f;
            switch(k){
                case 0:break;
                case 1:same(f,{"<s>","<p>","<o>"});break;
                case 2:for(unsigned i=0;i<16;++i)same(f,{"<s"+std::to_string(i)+">","<p>","<o>"});break;
                case 3:for(unsigned i=0;i<17;++i)same(f,{"<s"+std::to_string(i)+">","<p"+std::to_string(i%2)+">","<o>"});break;
                case 4:for(unsigned i=0;i<12;++i)same(f,{"<s>","<p"+std::to_string(i%3)+">","<o>"});break;
                case 5:for(unsigned i=0;i<8;++i)same(f,{"<s>","<p>","<o>"});break;
                case 6:same(f,{"<s>","<p>","<o>"});same(f,{"<o>","<q>","<s>"});same(f,{"<s>","<p>","<o>"});break;
                case 7:add(f,{"<s>","<p\\u0031>","<o>"},{"<s>","<p1>","<o>"});same(f,{"<s2>","<p1>","<o2>"});break;
                case 8:add(f,{"<s>","<p>","\"hello\"@EN"},{"<s>","<p>","\"hello\"@en"});same(f,{"<s>","<p>","\"hello\"@en"});break;
                case 9:add(f,{"<s>","<p>","\"x\"^^<http://www.w3.org/2001/XMLSchema#string>"},{"<s>","<p>","\"x\""});same(f,{"<s>","<p>","\"x\""});break;
                case 10:for(unsigned i=0;i<1030;++i)same(f,{"<s"+std::to_string(i)+">","<p>","<o"+std::to_string(i%11)+">"});break;
                case 11:for(unsigned i=0;i<20;++i)same(f,{"<s>","<p"+std::to_string(i)+">","<o>"});break;
                case 12:for(unsigned i=0;i<17;++i)same(f,{"_:b"+std::to_string(i%3),"<p"+std::to_string(i/6)+">","_:c"});break;
                case 13:for(unsigned i=0;i<4000;++i)same(f,{"<s"+std::to_string(i)+">","<p"+std::to_string(i/1000)+">","<o"+std::to_string(i%37)+">"});break;
            }
            valid(k,std::move(f));
        }
        const std::array<std::string,6> bad={"<s> <p> .\n","<s> <p> <o>\n","<s> <p> \"unterminated\n","?s <p> <o> .\n","\"literal\" <p> <o> .\n","<s> <p\n> <o> .\n"};
        for(unsigned k=0;k<bad.size();++k){
            bool rejected=false;try{std::istringstream stream(bad[k]);(void)Graph::build(stream);}catch(const std::runtime_error&){rejected=true;}
            need(rejected);std::cout<<"invalid "<<14+k<<" rejected\n";
        }
        return 0;
    }
};
}
int main(){try{return triplebit::detail::SwarDecodeTestAccess::run();}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
