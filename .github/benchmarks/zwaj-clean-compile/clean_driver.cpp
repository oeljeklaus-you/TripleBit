// Prospective clean timing helper. No actual compiler/native authority.
#include "fixtures.hpp"
#include <array>
#include <chrono>
#include <cstdint>
#include <functional>
#include <iostream>
#include <limits>
#include <optional>
#include <string>
#include <vector>
#if defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP) && TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP == 1
constexpr std::uint64_t role=1;
#elif !defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP)
constexpr std::uint64_t role=0;
#else
#error unexpected clean role macro
#endif
namespace {
using namespace zwaj_clean;
using Clock=std::chrono::steady_clock;
using U=std::uint64_t;
static_assert(Clock::is_steady);
constexpr U samples=256,clock_samples=1024,classes=21;
constexpr std::array<U,classes> inners{128,128,128,16,16,16,16,16,128,16,16,1,16,1024,128,128,128,128,128,64,16};
static_assert(std::size(zwaj_clean::cases)==classes);
constexpr std::array<U,classes> graph_rows{48,72,96,4144,6192,7224,4192,8288,64,4144,4192,4192,4160,6,48,45,99,48,48,4144,4144};
constexpr U packet_bytes=32+8*clock_samples+classes*(96+8*samples)+32;
static_assert(packet_bytes==53280&&packet_bytes<65536);
U elapsed(Clock::time_point a,Clock::time_point b){
   const auto value=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
   require(value>=0,"steady clock reversal");
   return static_cast<U>(value);
}
void add(U& a,U b){require(b<=std::numeric_limits<U>::max()-a,"counter overflow");a+=b;}
void put(std::ostream& out,U n){
  std::array<unsigned char,8> b{};
  for(unsigned i=0;i<8;++i)b[i]=static_cast<unsigned char>((n>>(8*i))&255U);
  out.write(reinterpret_cast<const char*>(b.data()),b.size());
}
struct Record {
  // 12 exact words then 256 selected individual API latencies.
  std::array<U,12> fixed{};
  std::array<U,samples> sample{};
};
void emit_record(std::ostream& out,const Record& r){
 for(auto v:r.fixed)put(out,v);
 for(auto v:r.sample)put(out,v);
}
}
int main(int argc,char**){
 using namespace zwaj_clean;
 try {
  require(argc==1,"fixed zero args");
  const std::array<char,8> magic{'Z','W','A','J','T','I','M','1'};
  std::array<U,clock_samples> ticks{};
  for(auto& ns:ticks){const auto a=Clock::now();const auto b=Clock::now();ns=elapsed(a,b);}
  // Fixed raw receipt retained in memory, emitted once after all complete.
  // The original guards apply including this receipt's 53,280 bytes.
  std::array<Record,classes> records{};
  U timed_calls=0,timed_rows=0,verified_rows=0;
  for(std::size_t ci=0;ci<classes;++ci){
   const auto& c=cases[ci];const U inner=inners.at(ci);
   const auto setup_start=Clock::now();
   auto g=counts(c);auto store=build(c,g);const auto n=store.size();auto query=make_query(c);
   require(n==graph_rows.at(ci),"fixed graph cardinality");
   const auto cols=projection(c).size();
   require(cols>0&&cols<=4&&c.callbacks<=16643,"fixed lexical reference bounds");
   // Only Dataset control needs a Dataset. Same immutable Store graph in every call.
   std::optional<Dataset> dataset;
   const std::string_view mode=c.mode;
   if(mode=="dataset")dataset.emplace(store);
   using Callback=std::function<void(const Store::Row&)>;
   const auto invoke=[&](const Callback& cb){
    if(mode=="select")store.select(query,cb);
    else if(mode=="dataset")dataset->select(query,cb,1);
    else store.select_parallel(query,cb,mode=="worker2"?2:1);
   };
   const auto setup_ns=elapsed(setup_start,Clock::now());
   std::vector<std::string> reference;
   reference.reserve(static_cast<std::size_t>(c.callbacks)*cols);
   // Capture only independently verified rows, with owned strings and exact
   // order. No dangling product views or allocations in timed callback.
   const auto pre_start=Clock::now();Expected expected{c,g};
   const Callback capture=[&](const Store::Row& row){
      expected.compare(row);
      for(const auto& term:row)reference.emplace_back(term);
   };
   invoke(capture);
   require(expected.observed==c.callbacks&&reference.size()==c.callbacks*cols&&store.size()==n,"pre exact public semantic receipt");
   const auto pre_ns=elapsed(pre_start,Clock::now());
   U cursor=0,observed_calls=0,observed_rows=0,api_ns=0;
   const Callback sink=[&](const Store::Row& row){
      require(row.size()==cols&&cursor<c.callbacks,"timed exact callback shape/count");
      const auto base=static_cast<std::size_t>(cursor)*cols;
      for(std::size_t i=0;i<cols;++i)
        require(row[i]==std::string_view(reference[base+i]),"timed exact lexical sequence");
      ++cursor;
   };
   auto& rec=records[ci];
   const auto wall_start=Clock::now();
   for(U samp=0;samp<samples;++samp){
     // Rotating predetermined individual call; no latency-dependent sampling.
     const U selected=(samp*131+ci)%inner;
     for(U r=0;r<inner;++r){
      cursor=0;
      const auto a=Clock::now();invoke(sink);const auto b=Clock::now();
      const U ns=elapsed(a,b);add(api_ns,ns);
      require(cursor==c.callbacks,"timed exact callback final count");
      add(observed_rows,cursor);++observed_calls;
      if(r==selected)rec.sample[samp]=ns;
     }
   }
   const auto wall_ns=elapsed(wall_start,Clock::now());
   require(observed_calls==samples*inner&&observed_rows==observed_calls*c.callbacks&&api_ns<=wall_ns,"complete timed scope");
   // Independent full oracle after timing, plus exact captured reference.
   const auto post_start=Clock::now();Expected after{c,g};cursor=0;
   const Callback verify=[&](const Store::Row& row){after.compare(row);sink(row);};
   invoke(verify);
   require(after.observed==c.callbacks&&cursor==c.callbacks&&store.size()==n,"post exact public semantic receipt");
   const auto post_ns=elapsed(post_start,Clock::now());
   rec.fixed={ci,inner,observed_calls,observed_rows,api_ns,wall_ns,n,expected.observed,after.observed,setup_ns,pre_ns,post_ns};
   add(timed_calls,observed_calls);add(timed_rows,observed_rows);add(verified_rows,expected.observed+after.observed);
  }
  require(timed_calls==610560&&timed_rows==16155392&&verified_rows==38348,"fixed total workload");
  std::cout.write(magic.data(),magic.size());put(std::cout,role);put(std::cout,classes);put(std::cout,packet_bytes);
  for(auto ns:ticks)put(std::cout,ns);
  for(const auto& rec:records)emit_record(std::cout,rec);
  put(std::cout,timed_calls);put(std::cout,timed_rows);put(std::cout,verified_rows);put(std::cout,packet_bytes);
  std::cout.flush();require(bool(std::cout),"complete binary output");
  return 0;
 }catch(const std::exception& e){std::cerr<<"ZWAJ clean timing failure: "<<e.what()<<"\n";return 2;}
}
