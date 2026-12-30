// W0+S3 fixed four graph lanes, 128 measured edits per lane; full retained fixture; private build-only.
#include "storage/memory_graph_set.hpp"
#include <openssl/sha.h>
#include <array>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <iostream>
#include <mutex>
#include <set>
#include <thread>
#include <cerrno>
#include <unistd.h>

using Set=triplebit::experimental::MemoryGraphSet;
using Clock=std::chrono::steady_clock;
using Token=Set::Version;
constexpr unsigned lanes=4, rows=8192, seeds=16, warm=16, timed=256;
// Keep fixture and Event capacity exactly as the full control; execute only this prefix.
constexpr unsigned measured=128;
static_assert(measured<timed);
constexpr const char* short_final[4]={
  "0f98c90a722982a847c0f1a09fd684d9a44f9957873174e50c81d8db21e29bb7",
  "f3138e86fa7f0ba5ab3e20f90488f604145692b5ead1ffc018e5b79da86c11fc",
  "22e419012619ee5ccf0d384a469dbac248587910f17b26496a064376c03e07ea",
  "af5d3e4b3d778dc73985de8baa4846d8f04855d1ff4860d35be39e520d45c8c4"
};
constexpr const char* expected[4][4]={
{"ee89c4345e19609c042518ba8ae3754e6de5cb7fc9f558a8ccd8896c80cf1c04","9dee754febfc2bef080ad787dce9862b712a15506287377e17ea5af4169cda04","ee51d138cefffc4e0ef007ae85c43a6bdb055b654a603195e90740167a56db62","8c872894793c88967bb1722d6db6f20b1389173a593bd91de653075379b5b73c"},
{"421939b21323262523864489d919d9baa21a9e26c91f920963b8302f9caf90a4","5246ed1ec3ef927cabf8180e06e5d0c8c7715f4a1d291798758944fe48127156","a8b343fdfc64ec5ffbf0cd0f250f279f0ccabc960dcce2999525a7bedf6d5e34","a8595785b89c1569794a9c57be1a2d347cec749ff3563384e229a6d28f314882"},
{"7f2a3e894c3a906f9e11fc2052cde528b778dfce72bf1c01c7d25bec29d34d7c","430e98ebcac27d2b92f902f48801359cdee273c0cc5b70f0b81f2a4ee1f9e5c0","a3a50c2c34424805763b90675c3110254f6189e163ee20d3e5fa3a2f04f771a7","ced497b36b87ad4aad84898a86b14f607390dee3d96478d6120fe3d3f22838a9"},
{"ac74b3e96bcfb6a54742fc2fee3eb15b649b1470024b1deb5c43d878e227f0c9","285cf42e22e592aa315e188efbbf9c2bcd5a3578b83540a585db5f8a068611f2","baed4ae2a6c766abeff7e09149941bca2e913c17e8da308b0bb537675264e91e","ce49a75fd786ec4dc727101dd8969c7e73a2ca4a62f2449b70f9c5502a11e48e"}};
void need(bool b,const char* s){if(!b)throw std::runtime_error(s);}
std::string digest(std::string_view s){
  unsigned char h[SHA256_DIGEST_LENGTH]; need(SHA256(reinterpret_cast<const unsigned char*>(s.data()),s.size(),h)!=nullptr,"sha256");
  constexpr char hex[]="0123456789abcdef"; std::string out;
  for(auto v:h){out+=hex[v>>4];out+=hex[v&15];} return out;
}
std::string iri(unsigned l,char kind,unsigned i){
  char b[40]; std::snprintf(b,sizeof b,"<urn:w0:l%u:%c%05u>",l,kind,i); return b;
}
std::string triple(unsigned l,unsigned s,unsigned o){
  return iri(l,'s',s)+" <urn:w0:l"+std::to_string(l)+":p00> "+iri(l,'o',o)+" .";
}
using Requests=std::array<std::array<std::string,seeds+warm+timed>,lanes>;
Requests fixture(){
  Requests r;
  for(unsigned l=0;l<lanes;++l){
    for(unsigned k=0;k<seeds;++k){
      auto& q=r[l][k];q="INSERT DATA { ";
      for(unsigned i=k*512;i<(k+1)*512;++i){if(i!=k*512)q+=' ';q+=triple(l,i,i);}
      q+=" }";
    }
    for(unsigned j=0;j<warm+timed;++j){
      unsigned t=2*((31*j)%4096);
      r[l][seeds+j]="DELETE DATA { "+triple(l,t,t)+" }; INSERT DATA { "+triple(l,t,t+1)+" }";
    }
    std::string hashes;size_t bytes=0;
    for(auto& q:r[l]){bytes+=q.size();hashes+=digest(q);}
    need(bytes==498160&&digest(hashes)==expected[l][3],"request fixture mismatch");
  }return r;
}
void bag(Set& s,unsigned l,Token t,unsigned phase){
  {
    auto p=s.pin(l); need(p.version()==t&&p.size()==rows,"bag revision/count");
    std::set<std::array<std::string,3>> actual;
    size_t emitted=0;
    p.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const triplebit::Store::Row& r){
       need(r.size()==3,"row shape");++emitted;
       need(actual.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])}).second,"duplicate row");
    });
    need(emitted==rows&&actual.size()==rows,"full bag size");
    std::string joined;
    for(auto& r:actual){if(!joined.empty())joined+='\n';joined+=r[0]+'\t'+r[1]+'\t'+r[2];}
    need(digest(joined)==(phase==2?short_final[l]:expected[l][phase]),"RDF bag mismatch");
  }need(s.version(l)==t,"read changed revision");
}
void receipt(const Set::Commit& r,Token t,unsigned delta,unsigned del){
  need(r.previous==t&&r.current.lane==t.lane&&r.current.generation.epoch==t.generation.epoch&&
       r.current.generation.revision==t.generation.revision+1&&r.changes.inserted==delta&&r.changes.deleted==del,"receipt mismatch");
}
long long ns(Clock::duration d){return std::chrono::duration_cast<std::chrono::nanoseconds>(d).count();}
struct Event{bool issued=false,returned=false,valid=false;long long elapsed=0;unsigned long long revision=0;};
struct Gate{
  std::mutex m;std::condition_variable cv;unsigned phase=0,ready=0,warmed=0;
  std::atomic<bool> failed{false};std::stop_source stop;Clock::time_point start;
  std::array<std::atomic<const char*>,5> errors{};
  void fail(unsigned worker,const char* what){
    errors[worker].store(what);{std::lock_guard lk(m);failed.store(true);}
    stop.request_stop();cv.notify_all();
  }
  bool await(unsigned target){
    std::unique_lock lk(m);cv.wait(lk,[&]{return failed.load()||phase>=target;});
    return !failed.load();
  }
  void open(unsigned p){std::lock_guard lk(m);phase=p;if(p==2)start=Clock::now();cv.notify_all();}
};
int run(unsigned n){
  auto req=fixture();Set s(std::vector<Set::LaneLimits>(lanes,{2,2,rows,1024*1024}));
  std::array<Token,lanes> tok{};
  for(unsigned l=0;l<lanes;++l){
    tok[l]=s.version(l);need(tok[l].lane==l&&tok[l].generation.revision==0,"initial version");
    for(unsigned k=0;k<seeds;++k){auto r=s.update(l,req[l][k],tok[l]);receipt(r,tok[l],512,0);tok[l]=r.current;}
    need(tok[l].generation.revision==16,"seed revision");bag(s,l,tok[l],0);
  }
  std::array<std::array<Event,timed>,lanes> events{};
  std::array<Clock::time_point,4> ends{};
  std::atomic<unsigned> active{0},peak{0};
  Gate g;
  std::vector<std::jthread> th;th.reserve(n);
  auto worker=[&](unsigned w){
    try{
      {std::lock_guard lk(g.m);++g.ready;g.cv.notify_all();}
      if(!g.await(1))return;
      for(unsigned j=0;j<warm&&!g.failed.load();++j)for(unsigned l=w;l<lanes&&!g.failed.load();l+=n){
        auto r=s.update(l,req[l][seeds+j],tok[l],g.stop.get_token());receipt(r,tok[l],1,1);tok[l]=r.current;
      }
      {std::lock_guard lk(g.m);++g.warmed;g.cv.notify_all();}
      if(!g.await(2))return;
      for(unsigned j=0;j<measured&&!g.failed.load();++j)for(unsigned l=w;l<lanes&&!g.failed.load();l+=n){
        auto& e=events[l][j]; e.issued=true;
        unsigned a=active.fetch_add(1)+1;auto p=peak.load();while(a>p&&!peak.compare_exchange_weak(p,a)){}
        auto begin=Clock::now();
        try {
          auto r=s.update(l,req[l][seeds+warm+j],tok[l],g.stop.get_token());
          auto finish=Clock::now();active.fetch_sub(1);
          e.returned=true;e.elapsed=ns(finish-begin);e.revision=r.current.generation.revision;
          receipt(r,tok[l],1,1);tok[l]=r.current;e.valid=true;
        } catch(...) {
          if(!e.returned)active.fetch_sub(1);
          throw;
        }
      }
      ends[w]=Clock::now();
    }catch(const Set::Busy&){g.fail(w,"BUSY");}catch(const Set::Stale&){g.fail(w,"STALE");}
    catch(const std::bad_alloc&){g.fail(w,"OOM");}catch(const std::exception&){g.fail(w,"EXCEPTION");}
    catch(...){g.fail(w,"UNKNOWN");}
  };
  try{
    for(unsigned w=0;w<n;++w)th.emplace_back(worker,w);
    {std::unique_lock lk(g.m);g.cv.wait(lk,[&]{return g.failed.load()||g.ready==n;});}
    if(!g.failed.load())g.open(1);
    {std::unique_lock lk(g.m);g.cv.wait(lk,[&]{return g.failed.load()||g.warmed==n;});}
    if(!g.failed.load()){
      for(unsigned l=0;l<lanes;++l){need(tok[l].generation.revision==32,"warm revision");bag(s,l,tok[l],1);}
      g.open(2);
    }
  } catch(...){g.fail(4,"SETUP");}
  for(auto& t:th)t.join();
  unsigned issued=0,returned=0,valid=0;
  for(unsigned l=0;l<lanes;++l)for(auto& e:events[l]){issued+=e.issued;returned+=e.returned;valid+=e.valid;}
  std::cout<<"ACCOUNT "<<n<<" "<<lanes*measured<<" "<<issued<<" "<<returned<<" "<<valid<<" "<<peak.load()<<"\n";
  if(g.failed.load()||issued!=lanes*measured||returned!=lanes*measured||valid!=lanes*measured){
    for(unsigned w=0;w<5;++w)if(auto error=g.errors[w].load())std::cout<<"ERROR "<<w<<" "<<error<<"\n";
    return 2;
  }
  auto end=ends[0];for(unsigned w=1;w<n;++w)end=std::max(end,ends[w]);
  need(active.load()==0&&end>g.start,"invalid timed interval");
  for(unsigned l=0;l<lanes;++l){
    need(tok[l].generation.revision==seeds+warm+measured,"final revision");bag(s,l,tok[l],2);
    std::cout<<"LANE "<<l;for(auto v:tok[l].generation.epoch)std::cout<<" "<<v;
    std::cout<<" "<<tok[l].generation.revision<<" "<<short_final[l]<<"\n";
    for(unsigned j=0;j<measured;++j){auto& e=events[l][j];need(e.valid&&e.elapsed>0&&e.revision==33+j,"ordered receipt");std::cout<<"EVENT "<<l<<" "<<j<<" "<<e.revision<<" "<<e.elapsed<<"\n";}
  }
  std::cout<<"PASS "<<ns(end-g.start)<<"\n";return 0;
}
// Source-pinned CI-only pre-work protocol. No graph, fixture or worker exists yet.
// A zero-length read resolves the POSIX read path without consuming input.
// The exact READY frame is atomic on a blocking pipe; any partial write fails.
// The only accepted grant is one ASCII G followed by EOF, before run() begins.
static bool prework_barrier() noexcept {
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
int main(int argc,char** argv){
  if(!prework_barrier())return 2;
  try{need(argc==2,"usage: benchmark 1|2|4");std::string_view arg=argv[1];
    need(arg=="1"||arg=="2"||arg=="4","worker count");return run(unsigned(arg[0]-'0'));
  }catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 2;}
}
