// Matched clean write timing. No diagnostic or private product reads.
#include "fixtures.hpp"
#include <chrono>
#include <iostream>
#include <stop_token>
#include <limits>
#if defined(TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE) && TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE == 1
constexpr tbc_clean::U role=1;
#elif !defined(TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE)
constexpr tbc_clean::U role=0;
#else
#error unexpected role
#endif
namespace {
using namespace tbc_clean;
using Clock=std::chrono::steady_clock;
static_assert(Clock::is_steady);
constexpr U samples=256,clock_samples=1024,classes=16;
constexpr U packet_bytes=32+8*clock_samples+classes*(112+8*samples)+32;
static_assert(packet_bytes==42816&&packet_bytes<65536);
U elapsed(Clock::time_point a,Clock::time_point b){
 const auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(n>=0,"steady clock reversal");return static_cast<U>(n);
}
void add(U& a,U b){need(b<=std::numeric_limits<U>::max()-a,"counter overflow");a+=b;}
void put(std::ostream& out,U n){std::array<unsigned char,8> b{};for(unsigned i=0;i<8;++i)b[i]=static_cast<unsigned char>(n>>(8*i));out.write(reinterpret_cast<const char*>(b.data()),b.size());}
struct Record {std::array<U,14> fixed{};std::array<U,samples> sample{};};
// Untimed exact qualification of the same binary's public stage route.
// All three independent stages start at the same immutable old base. No clocks.
int qualify(){
 const auto cases=roster();need(cases.size()==classes,"fixed roster");
 std::cout<<"TBC_QUAL_START "<<role<<'\n';
 U done=0,raw=0,changes=0;
 for(const auto& c:cases){
  const auto before=seed(c.n);const auto e=expect(c,before);
  const Store base=build(before),pin=base;
  need(observe(base)==before&&observe(pin)==before,"exact qualification pre snapshots");
  for(unsigned phase=0;phase<3;++phase){
   // Same public stage API and request as the timed entry. Full public
   // lexical graph comparison here is untimed and stronger than counts.
   {std::istringstream in(e.request);const auto staged=MemorySession::stage(base,in,std::stop_token{});exact(staged.store,e,staged.changes.inserted,staged.changes.deleted);}
   need(observe(base)==before&&observe(pin)==before,"exact qualification retained snapshots");
   add(done,1);add(raw,e.raw);add(changes,e.inserted);add(changes,e.deleted);
  }
  std::stop_source stop;stop.request_stop();bool cancelled=false;
  try{std::istringstream again(e.request);(void)MemorySession::stage(base,again,stop.get_token());}
  catch(const std::runtime_error& error){need(std::string_view(error.what())=="query cancelled","exact cancellation");cancelled=true;}
  need(cancelled&&observe(base)==before&&observe(pin)==before,"exact pre-cancel no publication");
  std::cout<<"TBC_QUAL_CASE "<<c.id<<' '<<c.n<<' '<<e.operations<<' '<<e.raw<<' '<<e.inserted<<' '<<e.deleted<<' '<<before.size()<<' '<<e.after.size()<<" 1 1 1 1\n";
 }
 need(done==48,"exact qualification stage count");
 std::cout<<"TBC_QUAL_END "<<cases.size()<<' '<<done<<' '<<raw<<' '<<changes<<" 16\n";
 std::cout.flush();need(bool(std::cout),"complete qualification receipt");return 0;
}
}
int main(int argc,char** argv){
 using namespace tbc_clean;
 try {
  if(argc==2&&std::string_view(argv[1])=="--qualify")return qualify();
  need(argc==1,"fixed zero args or exact --qualify");
  const auto cases=roster();need(cases.size()==classes,"fixed roster");
  const std::array<char,8> magic{'T','B','C','T','I','M','0','1'};
  std::array<U,clock_samples> ticks{};
  for(auto& ns:ticks){const auto a=Clock::now();const auto b=Clock::now();ns=elapsed(a,b);}
  std::array<Record,classes> records{};
  U total_calls=0,total_raw=0,total_changes=0;
  for(std::size_t ci=0;ci<classes;++ci){
   const auto& c=cases[ci];
   const auto setup_start=Clock::now();
   const auto before=seed(c.n);const auto e=expect(c,before);
   const Store base=build(before),pin=base;
   const auto setup_ns=elapsed(setup_start,Clock::now());
   const auto pre_start=Clock::now();
   need(observe(base)==before&&observe(pin)==before,"exact pre retained snapshots");
   {std::istringstream in(e.request);const auto staged=MemorySession::stage(base,in,std::stop_token{});exact(staged.store,e,staged.changes.inserted,staged.changes.deleted);}
   const auto pre_ns=elapsed(pre_start,Clock::now());
   U calls=0,raw=0,changes=0,api_ns=0;
   auto& rec=records[ci];
   const auto wall_start=Clock::now();
   for(U samp=0;samp<samples;++samp){
    const U selected=(samp*131+ci)%c.inner;
    for(U r=0;r<c.inner;++r){
     std::istringstream in(e.request);
     const auto a=Clock::now();const auto staged=MemorySession::stage(base,in,std::stop_token{});const auto b=Clock::now();
     const auto ns=elapsed(a,b);add(api_ns,ns);
     verify(staged.store,e,staged.changes.inserted,staged.changes.deleted);
     need(base.size()==before.size()&&pin.size()==before.size(),"timed retained cardinality");
     ++calls;add(raw,e.raw);add(changes,staged.changes.inserted);add(changes,staged.changes.deleted);
     if(r==selected)rec.sample[samp]=ns;
    }
   }
   const auto wall_ns=elapsed(wall_start,Clock::now());
   need(calls==samples*c.inner&&raw==calls*e.raw&&changes==calls*(e.inserted+e.deleted)&&api_ns<=wall_ns,"complete timed workload");
   const auto post_start=Clock::now();
   {std::istringstream in(e.request);const auto staged=MemorySession::stage(base,in,std::stop_token{});exact(staged.store,e,staged.changes.inserted,staged.changes.deleted);}
   need(observe(base)==before&&observe(pin)==before,"exact post retained snapshots");
   const auto post_ns=elapsed(post_start,Clock::now());
   rec.fixed={ci,c.inner,calls,raw,changes,api_ns,wall_ns,before.size(),e.after.size(),e.inserted,e.deleted,setup_ns,pre_ns,post_ns};
   add(total_calls,calls);add(total_raw,raw);add(total_changes,changes);
  }
  need(total_calls==13568&&total_raw==92160&&total_changes==52224,"fixed total workload");
  std::cout.write(magic.data(),magic.size());put(std::cout,role);put(std::cout,classes);put(std::cout,packet_bytes);
  for(auto v:ticks)put(std::cout,v);
  for(const auto& rec:records){for(auto v:rec.fixed)put(std::cout,v);for(auto v:rec.sample)put(std::cout,v);}
  put(std::cout,total_calls);put(std::cout,total_raw);put(std::cout,total_changes);put(std::cout,packet_bytes);
  std::cout.flush();need(bool(std::cout),"complete receipt");return 0;
 }catch(const std::exception& e){std::cerr<<"TBC write timing failed: "<<e.what()<<'\n';return 2;}
}
