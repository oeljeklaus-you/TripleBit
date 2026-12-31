// Compiler-only paired MDP helper. Current-main execution, identical genuine analyzed constructor, no filesystem or diagnostics.
#include <triplebit.hpp>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cerrno>
#include <limits>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <utility>
#include <unistd.h>
namespace {
using triplebit::Query;
using triplebit::Store;
using Strategy=triplebit::QueryPlan::Strategy;
using Rows=std::vector<std::vector<std::string>>;
using Edges=std::vector<std::pair<std::size_t,std::size_t>>;
bool prework_barrier() noexcept {
  constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
  unsigned char grant=0, extra=0;
  ssize_t k;
  do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
  if(k!=0)return false;
  do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
  if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
  do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
  if(k!=1||grant!='G')return false;
  do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
  return k==0;
}
void need(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
std::string term(const char* kind, std::size_t v) { return "<urn:eeie:" + std::string(kind) + ":" + std::to_string(v) + ">"; }
std::string variable(std::size_t v) { return "v" + std::to_string(v); }
Edges chain(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(i,i+1); return e;
}
Edges star(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(0,i+1); return e;
}
Edges disjoint(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(2*i,2*i+1); return e;
}
Edges cycle(std::size_t n) {
    auto e=chain(n);e.back().second=0;return e;
}
Edges two_hubs(std::size_t n) {
    Edges e; for (std::size_t i=0;i<n;++i) e.emplace_back(i%2,i+2); return e;
}
Edges reversed(std::size_t n) {
    Edges e;for (std::size_t i=0;i<n;++i)e.emplace_back(i%2,1-i%2);return e;
}
Rows bag(Rows r) { std::sort(r.begin(),r.end()); return r; }
std::uint64_t digest(const Rows& r) {
    std::uint64_t h=14695981039346656037ULL;
    auto add=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:r){for(const auto& c:row){for(unsigned char v:c)add(v);add(0);}add(255);}
    return h;
}
struct Fixture {
    Query query;
    std::string data, body;
    Rows expected;
    explicit Fixture(const Edges& edges,bool skew=false) {
        for(std::size_t i=0;i<edges.size();++i) {
            const auto [a,b]=edges[i];
            query.patterns.push_back({{true,variable(a)},{false,term("p",i)},{true,variable(b)}});
            data+=term("v",a)+" "+term("p",i)+" "+term("v",b)+" .\n";
            body+="?"+variable(a)+" "+term("p",i)+" ?"+variable(b)+" . ";
        }
        if(skew) {
            // One p0 subject fans out to 48 dead-end object IDs. Remaining
            // predicates admit only the canonical chain, so exact bag stays 1.
            for(std::size_t j=0;j<48;++j) data+=term("v",edges.front().first)+" "+term("p",0)+" "+term("dead",j)+" .\n";
        }
        // Projection intentionally reverses endpoint order and repeats a slot.
        query.projection={variable(edges.back().second),variable(edges.front().first),variable(edges.front().first)};
        expected={{term("v",edges.back().second),term("v",edges.front().first),term("v",edges.front().first)}};
    }
};

bool same_stats(const std::optional<triplebit::QueryPlan::PatternPlan::EndpointStats>& a,
                const std::optional<triplebit::QueryPlan::PatternPlan::EndpointStats>& b) {
    return bool(a)==bool(b)&&(!a||(a->distinct==b->distinct&&a->peak==b->peak));
}
void same_plan(const triplebit::QueryPlan& a,const triplebit::QueryPlan& b) {
    need(a.strategy==b.strategy&&a.workers==b.workers&&a.first_pattern==b.first_pattern&&a.operators==b.operators,"exact actual public plan routes/operators");
    need(bool(a.estimated_join)==bool(b.estimated_join),"exact estimate presence");
    if(a.estimated_join)need(a.estimated_join->first==b.estimated_join->first&&a.estimated_join->second==b.estimated_join->second&&a.estimated_join->rows==b.estimated_join->rows,"exact ordered seed estimate");
    need(a.patterns.size()==b.patterns.size(),"exact pattern count");
    for(std::size_t i=0;i<a.patterns.size();++i) {
        const auto& x=a.patterns[i];const auto& y=b.patterns[i];
        need(x.estimated_rows==y.estimated_rows&&x.so_chunks==y.so_chunks&&x.os_chunks==y.os_chunks&&same_stats(x.subjects,y.subjects)&&same_stats(x.objects,y.objects),"exact pattern endpoint statistics and estimates");
    }
}

using Clock=std::chrono::steady_clock;
constexpr std::size_t samples=4096,warmup=128;
constexpr std::uint64_t cap_ns=180000000000ULL;
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
    const auto t=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    need(t>0 && static_cast<std::uint64_t>(t)<cap_ns,"bounded positive clock");return static_cast<std::uint64_t>(t);
}
void add(std::uint64_t& total,std::uint64_t x){need(x<cap_ns&&total<cap_ns-x,"bounded sum");total+=x;}
void push32(std::vector<unsigned char>& b,std::uint64_t x){
    need(x>0&&x<=std::numeric_limits<std::uint32_t>::max(),"lossless sample");
    for(unsigned i=0;i<4;++i)b.push_back(static_cast<unsigned char>((x>>(8*i))&255));
}
std::string b64(const std::vector<unsigned char>& b){
    constexpr auto chars="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;out.reserve((b.size()+2)/3*4);
    for(std::size_t i=0;i<b.size();i+=3){
        auto x=(std::uint32_t(b[i])<<16)|(i+1<b.size()?std::uint32_t(b[i+1])<<8:0)|(i+2<b.size()?std::uint32_t(b[i+2]):0);
        out+=chars[(x>>18)&63];out+=chars[(x>>12)&63];out+=i+1<b.size()?chars[(x>>6)&63]:'=';out+=i+2<b.size()?chars[x&63]:'=';
    } return out;
}
std::string hex(const std::string& s){
    constexpr auto a="0123456789abcdef";std::string r;for(unsigned char c:s){r+=a[c>>4];r+=a[c&15];}return r;
}
std::string plan_wire(const triplebit::QueryPlan& p){
    std::ostringstream o;
    o<<static_cast<unsigned>(p.strategy)<<','<<p.workers<<',';
    if(p.first_pattern)o<<*p.first_pattern;else o<<'-';
    o<<',';
    if(p.estimated_join)o<<p.estimated_join->first<<':'<<p.estimated_join->second<<':'<<p.estimated_join->rows;else o<<'-';
    o<<','<<p.patterns.size()<<','<<p.operators.size();
    auto endpoint=[&](const auto& e){if(e)o<<e->distinct<<':'<<e->peak;else o<<'-';};
    for(const auto& x:p.patterns){o<<';'<<x.estimated_rows<<','<<x.so_chunks<<','<<x.os_chunks<<',';endpoint(x.subjects);o<<',';endpoint(x.objects);}
    for(const auto& x:p.operators)o<<';'<<hex(x);
    return o.str();
}
std::string row_wire(const Rows& rows){
    if(rows.empty())return "-";
    std::string out;
    for(const auto& r:rows){if(!out.empty())out+=';';for(std::size_t i=0;i<r.size();++i){if(i)out+=',';out+=hex(r[i]);}}
    return out;
}
struct Scene {const char* label; std::size_t calls; unsigned route; const char* estimate; std::size_t patterns; std::size_t rows; std::uint64_t ordered,bag; const char* exact_plan;};
constexpr Scene groups[][4]={
{{"chain2",262144,6,"0:1:1",2,1,14295492661310828637ULL,14295492661310828637ULL,"6,1,-,0:1:1,2,0;1,0,1,1:1,1:1;1,1,0,1:1,1:1"},{"chain8",131072,5,"0:1:1",8,1,18401262455784810495ULL,18401262455784810495ULL,"5,1,0,0:1:1,8,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"chain15",65536,5,"0:1:1",15,1,11318479799309132233ULL,11318479799309132233ULL,"5,1,0,0:1:1,15,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"}},
{{"chain16",65536,5,"0:1:1",16,1,5043365477244702422ULL,5043365477244702422ULL,"5,1,0,0:1:1,16,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"chain17",65536,5,"0:1:1",17,1,17779555637426739827ULL,17779555637426739827ULL,"5,1,0,0:1:1,17,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"chain31",65536,5,"0:1:1",31,1,14096970404580338015ULL,14096970404580338015ULL,"5,1,0,0:1:1,31,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"chain32",65536,5,"0:1:1",32,1,6925349034094673648ULL,6925349034094673648ULL,"5,1,0,0:1:1,32,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"}},
{{"cycle32",65536,5,"0:1:1",32,1,7222555086483488135ULL,7222555086483488135ULL,"5,1,0,0:1:1,32,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"disjoint32",65536,5,"-",32,1,12307042467116861238ULL,12307042467116861238ULL,"5,1,0,-,32,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"disjoint33-old-cutoff",65536,5,"-",33,1,7297429912387065112ULL,7297429912387065112ULL,"5,1,0,-,33,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"identical-reversed32",262144,6,"-",32,1,7222555086483488135ULL,7222555086483488135ULL,"6,1,-,-,32,0;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1"}},
{{"star16",262144,6,"0:1:1",16,1,5043365477244702422ULL,5043365477244702422ULL,"6,1,-,0:1:1,16,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"star32",262144,6,"0:1:1",32,1,6925349034094673648ULL,6925349034094673648ULL,"6,1,-,0:1:1,32,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"two-hubs32",65536,5,"0:2:1",32,1,12583163669459519125ULL,12583163669459519125ULL,"5,1,0,0:2:1,32,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"dense-repeated-opposite",262144,6,"0:1:1",16,1,14295492661310828637ULL,14295492661310828637ULL,"6,1,-,0:1:1,16,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"}},
{{"skew-chain16",65536,5,"1:0:1",16,1,5043365477244702422ULL,5043365477244702422ULL,"5,1,1,1:0:1,16,0;49,1,0,1:49,49:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"budget-partial",131072,5,"-",16,1,5043365477244702422ULL,5043365477244702422ULL,"5,1,0,-,16,0;1,1,0,1:1,1:1;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-"},{"budget-empty",131072,5,"-",16,1,5043365477244702422ULL,5043365477244702422ULL,"5,1,0,-,16,0;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-"},{"no-stats",131072,5,"-",16,1,5043365477244702422ULL,5043365477244702422ULL,"5,1,0,-,16,0;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-;1,1,0,-,-"}},
{{"known-bound-endpoint",131072,5,"-",16,1,10143073904269499140ULL,10143073904269499140ULL,"5,1,0,-,16,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"variable-predicate",131072,5,"-",16,1,5043365477244702422ULL,5043365477244702422ULL,"5,1,1,-,16,0;16,16,0,-,-;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"repeated-predicate",524288,6,"-",32,1,7222555086483488135ULL,7222555086483488135ULL,"6,1,-,-,32,0;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1;1,1,0,1:1,1:1;1,0,1,1:1,1:1"},{"same-endpoint",131072,5,"-",16,0,14695981039346656037ULL,14695981039346656037ULL,"5,1,0,-,16,0;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"}},
{{"missing",524288,0,"-",16,0,14695981039346656037ULL,14695981039346656037ULL,"0,0,-,-,16,0;0,0,0,-,-;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"}},
{{"star-ratio15",262144,6,"1:0:1",16,1,5043365477244702422ULL,5043365477244702422ULL,"6,1,-,1:0:1,16,0;15,1,0,15:1,15:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"star-ratio16",131072,4,"1:0:1",16,1,5043365477244702422ULL,5043365477244702422ULL,"4,1,1,1:0:1,16,0;16,1,0,16:1,16:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1;1,1,0,1:1,1:1"},{"star-two-key-bag",262144,6,"0:1:2",16,2,16243405436913134052ULL,12282685932780501128ULL,"6,1,-,0:1:2,16,0;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1;2,1,0,2:1,2:1"}}
};
Fixture scene_fixture(const std::string& label){
    if(label=="chain2")return Fixture(chain(2));
    if(label=="chain8")return Fixture(chain(8));
    if(label=="chain15")return Fixture(chain(15));
    if(label=="chain17")return Fixture(chain(17));
    if(label=="chain31")return Fixture(chain(31));
    if(label=="chain32")return Fixture(chain(32));
    if(label=="cycle32")return Fixture(cycle(32));
    if(label=="disjoint32")return Fixture(disjoint(32));
    if(label=="disjoint33-old-cutoff")return Fixture(disjoint(33));
    if(label=="star-ratio15"||label=="star-ratio16"){
        auto f=Fixture(star(16));const auto count=label=="star-ratio15"?15U:16U;
        for(unsigned i=1;i<count;++i)f.data+=term("dead-s",i)+" "+term("p",0)+" "+term("dead-o",i)+" .\n";
        return f;
    }
    if(label=="star-two-key-bag"){
        auto f=Fixture(star(16));
        for(unsigned i=0;i<16;++i)f.data+=term("hub",1)+" "+term("p",i)+" "+term("leaf",i)+" .\n";
        // Real input first-appearance IDs assign v0 before the appended hub.
        f.expected.push_back({term("leaf",15),term("hub",1),term("hub",1)});
        return f;
    }
    if(label=="star16")return Fixture(star(16));
    if(label=="star32")return Fixture(star(32));
    if(label=="two-hubs32")return Fixture(two_hubs(32));
    if(label=="identical-reversed32"||label=="repeated-predicate")return Fixture(reversed(32));
    if(label=="dense-repeated-opposite"){auto e=star(16);e.back().second=e[1].second;return Fixture(e);}
    return Fixture(chain(16),label=="skew-chain16");
}
void bench(const Scene& c){
    const std::string label=c.label;
    auto f=scene_fixture(label);
    const auto predicates=f.query.patterns.size();
    if(label=="missing"){f.query.patterns[0].predicate.text="<urn:eeie:absent>";f.expected.clear();}
    if(label=="known-bound-endpoint"){f.query.patterns[0].subject={false,term("v",0)};f.query.projection={variable(16),variable(1),variable(1)};f.expected={{term("v",16),term("v",1),term("v",1)}};}
    if(label=="variable-predicate")f.query.patterns[0].predicate={true,"pred"};
    if(label=="same-endpoint"){f.query.patterns[0].object=f.query.patterns[0].subject;f.expected.clear();}
    if(label=="repeated-predicate")f.query.patterns[2].predicate=f.query.patterns[0].predicate;
    std::istringstream in(f.data);
    const auto store=label=="no-stats"?Store::build(in):label=="budget-partial"?Store::build_analyzed_budgeted(in,1,1):label=="budget-empty"?Store::build_analyzed_budgeted(in,predicates,2):Store::build_analyzed(in,predicates);
    // Real public plan before timing, exact prior independently verified route/estimate/count.
    const auto expected_plan=store.explain(f.query);
    const auto estimate=expected_plan.estimated_join?std::to_string(expected_plan.estimated_join->first)+":"+std::to_string(expected_plan.estimated_join->second)+":"+std::to_string(expected_plan.estimated_join->rows):"-";
    need(static_cast<unsigned>(expected_plan.strategy)==c.route&&estimate==c.estimate&&expected_plan.patterns.size()==c.patterns&&plan_wire(expected_plan)==c.exact_plan,"exact full source-derived public plan");
    need(f.expected.size()==c.rows&&digest(f.expected)==c.ordered&&digest(bag(f.expected))==c.bag,"exact qualified lexical oracle");
    Rows rows;rows.reserve(f.expected.size()+1);
    const auto emit=[&](const Store::Row& row){need(rows.size()<rows.capacity(),"bounded callback");rows.emplace_back(row.begin(),row.end());};
    const auto profile=store.profile(f.query,emit,1);
    need(profile.actual_strategy==expected_plan.strategy&&profile.workers==expected_plan.workers&&profile.output_rows==c.rows&&rows==f.expected,"exact actual natural profile/rows");
    same_plan(expected_plan,profile.plan);
    auto operation=[&](bool timed,std::uint64_t& api,std::uint64_t& wall){
        rows.clear();const auto start=Clock::now();
        store.select(f.query,emit);const auto end=Clock::now();
        need(rows==f.expected,"all exact SELECT ordered lexical rows");
        if(timed)api=ns(start,end);
        if(timed)wall=ns(start,Clock::now());
    };
    std::uint64_t a=0,w=0,api=0,wall=0;for(std::size_t i=0;i<warmup;++i)operation(false,a,w);
    need(c.calls>=samples&&c.calls%samples==0,"fixed sample strata");
    const auto stride=c.calls/samples;std::vector<unsigned char> wire;wire.reserve(samples*8);
    const auto start=Clock::now();
    for(std::size_t i=0;i<c.calls;++i){operation(true,a,w);need(w>=a,"clock inclusion");add(api,a);add(wall,w);if(i%stride==stride/2){push32(wire,a);push32(wire,w);}}
    const auto direct=ns(start,Clock::now());need(direct>=wall&&wire.size()==samples*8,"direct wall includes all calls and sampling");
    std::cout<<"MDP_BENCH "<<label<<' '<<c.calls<<' '<<samples<<' '<<api<<' '<<wall<<' '<<direct<<' '<<plan_wire(expected_plan)<<' '<<row_wire(f.expected)<<' '<<b64(wire)<<'\n';
}
}
int main(int argc,char** argv){
    if(!prework_barrier())return 125;
    try{
        need(argc==3,"exact mode/group command");const std::string work=argv[1],g=argv[2];
        need(work=="select"&&g.size()==1&&g[0]>='0'&&g[0]<='7',"fixed scope");
        std::size_t count=0;
        for(const auto& c:groups[g[0]-'0']){if(!c.label)break;bench(c);++count;}
        std::cout<<"MDP_BENCH_PASS "<<work<<' '<<g<<' '<<count<<'\n';return 0;
    }catch(const std::exception& e){std::cerr<<"MDP_BENCH_HOLD "<<e.what()<<'\n';return 1;}
}
