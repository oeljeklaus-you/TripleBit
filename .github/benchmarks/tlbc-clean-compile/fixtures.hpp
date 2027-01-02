#pragma once
// Exact public TLBC fixture semantics; no product observer or timing.
#include "triplebit.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <stop_token>
#include <system_error>
#include <vector>
namespace tlbc_clean {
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

enum Mode{Normal,Workers,Profile,CancelPre,CancelAfter,ThrowAfter};
std::uint64_t callbacks=0,case_count=0;
void run(unsigned id,const Store& s,Query q,Rows want,Mode mode=Normal){
    req(id==case_count+1,"exact case order");
    const auto graph_rows=s.size();
    Rows rows; std::stop_source stop; if(mode==CancelPre)stop.request_stop();
    std::string error;
    auto emit=[&](const Store::Row& row){append(rows,row);if(mode==CancelAfter)stop.request_stop();if(mode==ThrowAfter)throw std::runtime_error("tlbc-fixture-callback");};
    try {if(mode==Profile)s.profile(q,emit);else s.select_parallel(q,emit,mode==Workers?2:1,stop.get_token());}
    catch(const std::runtime_error& e){error=e.what();}
    if(mode==CancelPre)req(error=="query cancelled"&&rows.empty(),"pre-cancel");
    else if(mode==CancelAfter||mode==ThrowAfter){
        req(error==(mode==CancelAfter?"query cancelled":"tlbc-fixture-callback")&&rows.size()==1,"callback termination");
        req(std::find(want.begin(),want.end(),rows[0])!=want.end(),"first output row");
    }else{req(error.empty()&&sorted(rows)==sorted(want),"exact lexical bag");}
    req(s.size()==graph_rows,"immutable graph size");
    ++case_count;callbacks+=rows.size();
    // Preserve actual observed order, lexical values and exact termination.
    std::cout<<"CASE "<<id<<' '<<static_cast<unsigned>(mode)<<' '<<graph_rows<<' '<<rows.size()<<' '<<error.size()<<':';hex(error);
    for(const auto& row:rows){std::cout<<" |"<<row.size();for(const auto& t:row){std::cout<<':'<<t.size()<<':';hex(t);}}
    std::cout<<'\n';
}
// The actual focused fixture previously installed statistics through a private
// test hook. Clean role uses only public snapshot/analyze/open on the identical
// 111 triples inside a newly-created private child of the guarded working cwd.
// A future native guard must establish this cwd is freshly owned and empty.
struct Scratch {
    const std::filesystem::path dir=std::filesystem::current_path()/"tlbc-clean-analyzed";
    bool owned=false;
    Scratch(){
        req(std::filesystem::create_directory(dir),"fresh exclusive analyzed scratch");
        owned=true;
    }
    Scratch(const Scratch&)=delete;
    Scratch& operator=(const Scratch&)=delete;
    ~Scratch(){if(owned){std::error_code ec;std::filesystem::remove_all(dir,ec);}}
    std::filesystem::path file()const{return dir/"fixture.tb";}
    void finish(){
        req(owned&&std::filesystem::remove_all(dir)>0,"remove complete analyzed scratch");
        req(!std::filesystem::exists(std::filesystem::symlink_status(dir)),"analyzed scratch absent");
        owned=false;
    }
};
} // namespace tlbc_clean
