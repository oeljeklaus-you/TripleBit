// W0 warm-only allocation diagnostic; not a benchmark or production API.
#include "storage/memory_graph_set.hpp"
#include "storage/w0_warm_diagnostic.hpp"
#include <sys/resource.h>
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
    need(digest(joined)==expected[l][phase],"RDF bag mismatch");
  }need(s.version(l)==t,"read changed revision");
}
void receipt(const Set::Commit& r,Token t,unsigned delta,unsigned del){
  need(r.previous==t&&r.current.lane==t.lane&&r.current.generation.epoch==t.generation.epoch&&
       r.current.generation.revision==t.generation.revision+1&&r.changes.inserted==delta&&r.changes.deleted==del,"receipt mismatch");
}
namespace wd=triplebit::experimental::warm_diag;
enum class Error : unsigned { None, Busy, Stale, OOM, Cancelled, Exception, Unknown, Setup };
constexpr const char* errors[]{"none","busy","stale","oom","cancelled","exception","unknown","setup"};
struct Worker {
  wd::Probe probe;
  std::uintptr_t stack_anchor=0; // process-local, never emitted
  unsigned calls=0,last_lane=4,last_j=warm;
  std::uint64_t before=0;
  Error error=Error::None;
  wd::Status failure{};
};
struct Gate {
  std::mutex m;std::condition_variable cv;unsigned ready=0,done=0;
  bool go=false,release=false;std::atomic<bool> failed{false};std::stop_source stop;
  void fail() noexcept {
    {std::lock_guard lk(m);failed.store(true);}
    stop.request_stop();cv.notify_all();
  }
};
struct MainSample {const char* label=nullptr;wd::Status status;wd::Maps maps;};
MainSample sample(const char* label,const std::array<std::uintptr_t,4>& anchors={}) noexcept {
  return {label,wd::status(),wd::maps(anchors)};
}
void line(const char* format,auto... args){
  char buf[768];
  int n=std::snprintf(buf,sizeof buf,format,args...);
  need(n>0&&std::size_t(n)<sizeof buf,"diagnostic output bound");
  std::size_t sent=0;
  while(sent<std::size_t(n)){
    auto k=::write(STDOUT_FILENO,buf+sent,std::size_t(n)-sent);
    if(k<0&&errno==EINTR)continue;
    need(k>0,"diagnostic write failed");sent+=std::size_t(k);
  }
}
void report(MainSample x){
  auto a=x.status;auto m=x.maps;
  line("MAIN %s %u %llu %llu %llu %u %u %llu %llu %llu %llu %llu %llu %llu %llu\n",x.label,
       unsigned(a.valid),(unsigned long long)a.size,(unsigned long long)a.peak,(unsigned long long)a.rss,
       unsigned(m.valid),m.lines,(unsigned long long)m.bytes,(unsigned long long)m.anon_none,
       (unsigned long long)m.anon_rw,(unsigned long long)m.largest_none,
       (unsigned long long)m.stack_spans[0],(unsigned long long)m.stack_spans[1],
       (unsigned long long)m.stack_spans[2],(unsigned long long)m.stack_spans[3]);
}
// Independently check exact partial prefix without allocating a sorted bag.
// Within each lane, warm edits are fixed, distinct even-subject substitutions.
bool prefix(Set& s,unsigned l,Token t,unsigned done){
  std::array<bool,rows> seen{};std::array<bool,rows> changed{};
  for(unsigned j=0;j<done;++j)changed[2*((31*j)%4096)]=true;
  char expect_pred[40];
  int pred_n=std::snprintf(expect_pred,sizeof expect_pred,"<urn:w0:l%u:p00>",l);
  need(pred_n>0&&std::size_t(pred_n)<sizeof expect_pred,"predicate format");
  auto p=s.pin(l);
  need(p.version()==t&&p.size()==rows,"partial prefix revision/count");
  unsigned count=0;bool good=true;
  p.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const triplebit::Store::Row& r){
    if(r.size()!=3||r[1]!=std::string_view(expect_pred,std::size_t(pred_n))){good=false;return;}
    // fixed lexical spelling "<urn:w0:l0:s00000>" (18 bytes).
    if(r[0].size()!=18||r[0].substr(0,9)!="<urn:w0:l"||r[0][9]!=char('0'+l)||
       r[0][10]!=':'||r[0][11]!='s'||r[0][17]!='>'){good=false;return;}
    unsigned idx=0;
    for(unsigned i=12;i<17;++i){if(r[0][i]<'0'||r[0][i]>'9'){good=false;return;}idx=idx*10+unsigned(r[0][i]-'0');}
    if(idx>=rows||seen[idx]){good=false;return;}
    char out[40];const int n=std::snprintf(out,sizeof out,"<urn:w0:l%u:o%05u>",l,idx+unsigned(changed[idx]));
    if(n<=0||std::size_t(n)>=sizeof out||r[2]!=std::string_view(out,std::size_t(n))){good=false;return;}
    seen[idx]=true;++count;
  });
  return good&&count==rows&&s.version(l)==t;
}
int run(unsigned n){
  // Fixture intentionally retains all timed request bytes, reproducing the
  // original allocation shape, but no timed update is executed.
  const auto req=fixture();Set s(std::vector<Set::LaneLimits>(lanes,{2,2,rows,1024*1024}));
  std::array<Token,lanes> tok{};
  std::array<unsigned,lanes> complete{};
  for(unsigned l=0;l<lanes;++l){
    tok[l]=s.version(l);need(tok[l].lane==l&&tok[l].generation.revision==0,"initial version");
    for(unsigned k=0;k<seeds;++k){auto r=s.update(l,req[l][k],tok[l]);receipt(r,tok[l],512,0);tok[l]=r.current;}
    need(tok[l].generation.revision==16,"seed revision");bag(s,l,tok[l],0);
  }
  std::array<MainSample,5> summaries{};
  // Main snapshots: all seeds verified, all writers ready, warm gate done or
  // first failure, all workers quiesced, joined. The third sample is advisory; other workers may
  // still be unwinding. VmPeak is the process high-water virtual size.
  summaries[0]=sample("seeded");
  Gate g;std::array<Worker,4> workers{};std::array<std::uintptr_t,4> anchors{};
  std::vector<std::jthread> th;th.reserve(n);
  auto worker=[&](unsigned w){
    auto& q=workers[w];
    char local=0;
    wd::active=&q.probe;
    auto fail=[&](Error e){
      q.error=e;g.fail();
      q.failure=wd::status(); // after unwinding: not failing allocation site
    };
    try{
      {std::lock_guard lk(g.m);q.stack_anchor=reinterpret_cast<std::uintptr_t>(&local);++g.ready;g.cv.notify_all();}
      {std::unique_lock lk(g.m);g.cv.wait(lk,[&]{return g.failed.load()||g.go;});}
      for(unsigned j=0;j<warm&&!g.failed.load();++j)for(unsigned l=w;l<lanes&&!g.failed.load();l+=n){
        q.last_lane=l;q.last_j=j;q.before=tok[l].generation.revision;
        q.probe.begin(q.calls==0);++q.calls;
        const auto r=s.update(l,req[l][seeds+j],tok[l],g.stop.get_token());
        receipt(r,tok[l],1,1);tok[l]=r.current;++complete[l];
      }
    }catch(const Set::Busy&){fail(Error::Busy);}catch(const Set::Stale&){fail(Error::Stale);}
    catch(const std::bad_alloc&){fail(Error::OOM);}catch(const std::exception& e){
      fail(g.stop.stop_requested()&&std::string_view(e.what())=="query cancelled"?Error::Cancelled:Error::Exception);
    }
    catch(...){fail(Error::Unknown);}
    wd::active=nullptr;
    {std::unique_lock lk(g.m);++g.done;g.cv.notify_all();g.cv.wait(lk,[&]{return g.release;});}
  };
  bool setup_error=false;
  try{
    for(unsigned w=0;w<n;++w)th.emplace_back(worker,w);
    {std::unique_lock lk(g.m);g.cv.wait(lk,[&]{return g.failed.load()||g.ready==n;});
     for(unsigned w=0;w<n;++w)anchors[w]=workers[w].stack_anchor;
     summaries[1]=sample("ready",anchors);g.go=true;g.cv.notify_all();}
    {std::unique_lock lk(g.m);g.cv.wait(lk,[&]{return g.failed.load()||g.done==n;});
     summaries[2]=sample("warm_or_failed",anchors);
     g.cv.wait(lk,[&]{return g.done==n;});
     summaries[3]=sample("quiesced",anchors);g.release=true;g.cv.notify_all();}
  }catch(...){setup_error=true;g.fail();std::lock_guard lk(g.m);g.release=true;g.cv.notify_all();}
  for(auto& t:th)t.join();
  summaries[4]=sample("joined",anchors);
  line("WARM_DIAG 1 %u\n",n);
  for(auto m:summaries){if(m.label)report(m);}
  bool proof=!setup_error;
  for(unsigned w=0;w<n;++w){
    const auto& q=workers[w];const auto f=q.failure;
    line("WORKER %u %u %u %u %llu %s %s %u %llu %llu %llu\n",w,q.calls,q.last_lane,q.last_j,
         (unsigned long long)q.before,errors[static_cast<unsigned>(q.error)],
         wd::names[static_cast<unsigned>(q.probe.current)],unsigned(f.valid),
         (unsigned long long)f.size,(unsigned long long)f.peak,(unsigned long long)f.rss);
    for(unsigned i=0;i<wd::phase_count;++i)if(q.probe.visited[i]){
      const auto a=q.probe.first[i];
      line("SAMPLE %u %s %u %llu %llu %llu\n",w,wd::names[i],unsigned(a.valid),
           (unsigned long long)a.size,(unsigned long long)a.peak,(unsigned long long)a.rss);
    }
  }
  unsigned committed=0;
  for(unsigned l=0;l<lanes;++l){
    bool valid=false;
    const auto observed=s.version(l);
    try{valid=observed==tok[l]&&observed.generation.revision==16+complete[l]&&prefix(s,l,tok[l],complete[l]);}
    catch(...){valid=false;}
    proof=proof&&valid;committed+=complete[l];
    line("LANE %u %u %llu %u\n",l,complete[l],(unsigned long long)observed.generation.revision,unsigned(valid));
  }
  for(const auto& m:summaries)proof=proof&&m.label&&m.status.valid&&m.maps.valid;
  const bool success=!setup_error&&!g.failed.load()&&committed==lanes*warm;
  // A verified partial-prefix is diagnostic evidence, not a passing 4-writer arm.
  line("FINAL %s %u %u %u\n",!proof?"HOLD":success?"WARM_COMPLETE":"WARM_FAILED",
       committed,unsigned(proof),unsigned(setup_error));
  return proof?(success?0:2):3;
}
int main(int argc,char** argv){
  try{
    need(argc==2,"usage: warm diagnostic 1|2|4");
    std::string_view arg=argv[1];need(arg=="1"||arg=="2"||arg=="4","worker count");
    struct rlimit r{};need(::getrlimit(RLIMIT_AS,&r)==0&&r.rlim_cur==256ULL*1024*1024&&
                          r.rlim_max==1024ULL*1024*1024,"diagnostic requires original AS cap");
    return run(unsigned(arg[0]-'0'));
  }catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 3;}
}
