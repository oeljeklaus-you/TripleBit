// Frozen dictionary novel256 regression: existing warm, unique novel timed objects, full retained fixture.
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

using Set=triplebit::experimental::MemoryGraphSet;
using Clock=std::chrono::steady_clock;
using Token=Set::Version;
constexpr unsigned lanes=4, rows=8192, seeds=16, warm=16, timed=256;
// Keep fixture and Event capacity exactly as the full control; execute only this prefix.
constexpr unsigned measured=64;
static_assert(measured<timed);
constexpr const char* short_final[4]={
  "0b8c4c3de4db03ceccb3a3498fc0a3f18f6b1a067958b26e7e7160ce4fded70b",
  "25fa51c12207cfb2a15f1da458ee8d0ad8879ee9527eedb245d679d39f2e7d42",
  "d08fccb6b461064e7b356da3f5ba13b8cf2eb3076f08311b2385e66ca54243c1",
  "4cfcae1ae9aa51425b899db2276c542567cf2996de37b51bd4ad6afa7fde2563"
};
constexpr const char* expected[4][4]={
{"ee89c4345e19609c042518ba8ae3754e6de5cb7fc9f558a8ccd8896c80cf1c04","9dee754febfc2bef080ad787dce9862b712a15506287377e17ea5af4169cda04","5ec86f38c65bb40c31bce971e2fecaac96a04058532de62d50b637dc52deb5e4","684e6e569b5e62414d11a7a800b0c0c921db9855c2579a822872cc44c9945a15"},
{"421939b21323262523864489d919d9baa21a9e26c91f920963b8302f9caf90a4","5246ed1ec3ef927cabf8180e06e5d0c8c7715f4a1d291798758944fe48127156","3ad87bd108bfbb3078300160a697efdedb2f315b9cdde4b1a2a548a76028c36a","bd941a9d44387c277f0457b2f7f11069472a5a059918c8fa4d87513011ea78b6"},
{"7f2a3e894c3a906f9e11fc2052cde528b778dfce72bf1c01c7d25bec29d34d7c","430e98ebcac27d2b92f902f48801359cdee273c0cc5b70f0b81f2a4ee1f9e5c0","de68e7fdf1f71589b9753f97e99651a1b8e9727e1e0b3bc0e5b3b99997094f8b","fc246456017b29f1a90bb2eb8deb9a4312ffe039f7e5b86a193c6f74036365fb"},
{"ac74b3e96bcfb6a54742fc2fee3eb15b649b1470024b1deb5c43d878e227f0c9","285cf42e22e592aa315e188efbbf9c2bcd5a3578b83540a585db5f8a068611f2","9937ba3053931921dba30051106745e9ecfafff7303426525064d71b0d48d79a","a8d43abf9d28290f4ba3acbffdbd4cd407039851da08b44c0a6f85259eca6019"}};
void need(bool b,const char* s){if(!b)throw std::runtime_error(s);}
std::string digest(std::string_view s){
  unsigned char h[SHA256_DIGEST_LENGTH]; need(SHA256(reinterpret_cast<const unsigned char*>(s.data()),s.size(),h)!=nullptr,"sha256");
  constexpr char hex[]="0123456789abcdef"; std::string out;
  for(auto v:h){out+=hex[v>>4];out+=hex[v&15];} return out;
}
std::string iri(unsigned l,char kind,unsigned i){
  char b[40]; std::snprintf(b,sizeof b,"<urn:w0:l%u:%c%05u>",l,kind,i); return b;
}
std::string triple(unsigned l,unsigned s,unsigned o,char kind='o'){
  return iri(l,'s',s)+" <urn:w0:l"+std::to_string(l)+":p00> " +iri(l,kind,o)+" .";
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
      r[l][seeds+j]="DELETE DATA { "+triple(l,t,t)+" }; INSERT DATA { "+triple(l,t,j<warm?t+1:t,j<warm?'o':'n')+" }";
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
    for(unsigned j=0;j<measured;++j){auto& e=events[l][j];need(e.valid&&e.elapsed>0&&e.revision==33+j,"ordered receipt");std::cout<<"EVENT "<<l<<" "<<j<<" "<<e.revision<<" "<<e.elapsed<<" NOVEL1 "<<digest(req[l][seeds+warm+j])<<"\n";}
  }
  std::cout<<"PASS "<<ns(end-g.start)<<"\n";return 0;
}
int main(int argc,char** argv){
  try{need(argc==2,"usage: benchmark 1|2|4");std::string_view arg=argv[1];
    need(arg=="1"||arg=="2"||arg=="4","worker count");return run(unsigned(arg[0]-'0'));
  }catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 2;}
}
