// Fixed resident-only WEN matched timing helper over BCE ON. Compile-only until separately qualified.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <unistd.h>

#if defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS) || defined(TRIPLEBIT_TEST_BGP_CHUNK_ENVELOPE)
#error Timing helper must be nohook
#endif
namespace {
using Store=triplebit::Store;
using Rows=std::vector<std::string>;
using Query=triplebit::Query;
constexpr char p[]="<urn:bce:p>",q[]="<urn:bce:q>",r[]="<urn:bce:r>",t[]="<urn:bce:t>";
constexpr unsigned warmups=32;
// Fixed new WEN question (not a BCE OFF/ON retest); the first two fast
// classes have an exact narrower duration wire, with all-arm HOLD on overflow.
constexpr std::array<unsigned,16> fixture_ids{8,9,7,11,12,18,19,20,21,0,1,2,3,14,17,10};
constexpr std::array<unsigned,16> samples{145408,145408,2048,4096,2048,2048,2048,16384,2048,2048,2048,2048,2048,2048,1024,1024};
constexpr unsigned sample_total=333824;
constexpr auto sum_samples(){unsigned n=0;for(auto s:samples)n+=s;return n;}
static_assert(sum_samples()==sample_total);
constexpr unsigned frame_bytes=76; // four u32, strategy u32, seven u64
constexpr auto duration_bytes(){unsigned n=0;for(unsigned c=0;c<samples.size();++c)n+=samples[c]*(c<2?3:4);return n;}
constexpr unsigned wire_bytes=8+8+samples.size()*frame_bytes+duration_bytes()+16;
constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
static_assert(wire_bytes+sizeof(ready)-1==1045749);
static_assert(wire_bytes+sizeof(ready)-1<1024*1024);
void need(bool x,const char* why){if(!x)throw std::runtime_error(why);}
bool barrier() noexcept {
 unsigned char grant=0,extra=0;ssize_t k;
 do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
 if(k!=0)return false;
 do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
 if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
 do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
 if(k!=1||grant!='G')return false;
 do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
 return k==0;
}
bool send(const std::vector<unsigned char>& data) noexcept {
 std::size_t pos=0;
 while(pos<data.size()){
  ssize_t n;
  do{n=::write(STDOUT_FILENO,data.data()+pos,data.size()-pos);}while(n<0&&errno==EINTR);
  if(n<=0)return false;pos+=static_cast<std::size_t>(n);
 }
 return true;
}
void u24(std::vector<unsigned char>& out,std::uint32_t x){need(x<=0xFFFFFFU,"complete arm duration exceeds exact 24-bit wire");for(unsigned i=0;i<3;++i)out.push_back(static_cast<unsigned char>(x>>(8*i)));}
void u32(std::vector<unsigned char>& out,std::uint32_t x){for(unsigned i=0;i<4;++i)out.push_back(static_cast<unsigned char>(x>>(8*i)));}
void u64(std::vector<unsigned char>& out,std::uint64_t x){for(unsigned i=0;i<8;++i)out.push_back(static_cast<unsigned char>(x>>(8*i)));}
void tag(std::vector<unsigned char>& out,const char* s){out.insert(out.end(),s,s+8);}
std::string hub(unsigned n){return "<urn:bce:h"+std::to_string(n)+">";}
std::string leaf(unsigned e,unsigned n){return "<urn:bce:l"+std::to_string(e)+":"+std::to_string(n)+">";}
std::string triple(const std::string& a,const std::string& b,const std::string& c){return a+" "+b+" "+c+" .\n";}
std::string prelude(unsigned n){std::string d;for(unsigned i=1;i<=n;++i)d+=triple(hub(i),"<urn:bce:seed>","<urn:bce:seed-o>");return d;}
void edge(std::string& d,unsigned e,const char* pred,unsigned first,unsigned last,bool reverse){
 for(unsigned i=first;i<=last;++i){const auto h=hub(i),l=leaf(e,i);d+=reverse?triple(l,pred,h):triple(h,pred,l);}
}
std::string pattern(const char* pred,const std::string& var,bool reverse){return reverse?var+" "+pred+" ?h . ":"?h "+std::string(pred)+" "+var+" . ";}
std::string query(bool a=false,bool b=false){return "SELECT ?h WHERE { "+pattern(p,"?a",a)+pattern(q,"?b",b)+" }";}
Rows expected(unsigned first,unsigned last){Rows v;for(unsigned i=first;i<=last;++i)v.push_back(hub(i));return v;}
Query parse(const std::string& sql){std::istringstream in(sql);return triplebit::parse_query(in);}
struct Fixture {std::string data,sql;Rows want;bool unordered=false;};
Fixture fixture(unsigned c){
 Fixture f;
 if(c<4){
  f.data=prelude(10240);edge(f.data,0,p,1,8192,c&1);edge(f.data,1,q,7169,10240,c&2);f.sql=query(c&1,c&2);f.want=expected(7169,8192);
 }else if(c==4){
  f.data=prelude(8192);edge(f.data,0,p,1,4096,false);edge(f.data,1,q,4097,8192,true);f.sql=query(false,true);
 }else if(c==5){
  f.data=prelude(4096);edge(f.data,0,p,1,1024,false);edge(f.data,0,p,3073,4096,false);edge(f.data,1,q,1537,2560,true);f.sql=query(false,true);
 }else if(c==6){
  f.data=prelude(8192);edge(f.data,0,p,1,8192,false);edge(f.data,1,q,1,1024,false);f.sql=query();f.want=expected(1,1024);
 }else if(c==7){
  f.data=prelude(4096);edge(f.data,0,p,1,4096,false);edge(f.data,1,q,1,4096,true);f.sql=query(false,true);f.want=expected(1,4096);
 }else if(c==8||c==9){
  f.data=prelude(4);edge(f.data,0,p,1,4,false);edge(f.data,1,q,1,4,true);f.sql=query(false,true);if(c==9)f.sql+=" LIMIT 4";f.want=expected(1,4);
 }else if(c==10){
  f.data=prelude(8192);edge(f.data,0,p,1,8192,false);edge(f.data,1,q,2049,8192,true);edge(f.data,2,r,4097,8192,false);edge(f.data,3,t,6145,8192,true);
  f.sql="SELECT ?h WHERE { "+pattern(p,"?a",false)+pattern(q,"?b",true)+pattern(r,"?c",false)+pattern(t,"?d",true)+" }";f.want=expected(6145,8192);
 }else if(c==11){
  f.data=prelude(4096);for(unsigned i=1;i<=4096;++i){if(i%2)edge(f.data,0,p,i,i,false);else edge(f.data,1,q,i,i,true);}f.sql=query(false,true);
 }else if(c==12){
  f.data=prelude(4096);for(unsigned i=0;i<2051;++i)f.data+=triple(hub(2048),p,leaf(7,i));edge(f.data,0,p,1,1023,false);edge(f.data,1,q,2048,3071,true);
  f.sql=query(false,true);f.want=Rows(2051,hub(2048));
 }else if(c==13){
  f.data=prelude(4096);for(unsigned i=1;i<=4096;++i)f.data+=triple(hub(i),p,hub(i));edge(f.data,1,q,1,4096,true);
  f.sql="SELECT ?h WHERE { ?h <urn:bce:p> ?h . ?b <urn:bce:q> ?h . }";f.want=expected(1,4096);f.unordered=true;
 }else if(c==14){
  f.data=prelude(4096);for(unsigned i=1;i<=4096;++i)f.data+=triple(hub(i),p,"<urn:bce:bound>");edge(f.data,1,q,1,4096,true);
  f.sql="SELECT ?h WHERE { ?h <urn:bce:p> <urn:bce:bound> . ?b <urn:bce:q> ?h . }";f.want=expected(1,4096);f.unordered=true;
 }else if(c==16){
  // Equal-width decimal suffixes make lexical IRI order unambiguous.
  f.data=prelude(14095);edge(f.data,0,p,10000,14095,false);edge(f.data,1,q,10000,14095,true);
  f.sql=query(false,true)+" ORDER BY ?h";f.want=expected(10000,14095);
 }else if(c==15||c==17){
  f.data=prelude(4096);edge(f.data,0,p,1,4096,false);edge(f.data,1,q,1,4096,true);f.want=expected(1,4096);
  if(c==15){f.sql="SELECT DISTINCT ?h WHERE { "+pattern(p,"?a",false)+pattern(q,"?b",true)+" }";f.unordered=true;}
  else{f.sql="SELECT ?h WHERE { "+pattern(p,"?a",false)+" OPTIONAL { "+pattern(q,"?b",true)+" } }";f.unordered=true;}
 }else if(c==18||c==19){
  const unsigned n=c==18?3:4;f.data=prelude(1024);const std::array<const char*,4> predicates{p,q,r,t};f.sql="SELECT ?h WHERE { ";
  for(unsigned i=0;i<n;++i){edge(f.data,i,predicates[i],1,1024,i%2!=0);f.sql+=pattern(predicates[i],"?w"+std::to_string(i),i%2!=0);}
  f.sql+=" }";f.want=expected(1,1024);
 }else if(c==20){
  f.data=prelude(2047);edge(f.data,0,p,1,1018,false);for(unsigned i=0;i<10;++i)f.data+=triple(hub(1024),p,leaf(9,i));
  edge(f.data,1,q,1024,2047,true);f.sql=query(false,true);f.want=Rows(10,hub(1024));
 }else if(c==21){
  f.data=prelude(4096);edge(f.data,0,p,1,4096,false);edge(f.data,1,q,2049,4096,true);edge(f.data,2,r,2049,4096,false);
  f.sql="SELECT ?h WHERE { "+pattern(p,"?a",false)+pattern(q,"?b",true)+pattern(r,"?c",false)+" }";f.want=expected(2049,4096);
 }else throw std::logic_error("unknown fixture");
 if(f.unordered)std::sort(f.want.begin(),f.want.end());
 return f;
}
std::uint64_t fingerprint(const Rows& rows){
 std::uint64_t h=14695981039346656037ULL;
 const auto add=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
 for(const auto& row:rows){for(unsigned char c:row)add(c);add(0);}return h;
}
void verify(Rows& got,const Fixture& f){if(f.unordered)std::sort(got.begin(),got.end());need(got==f.want,"exact complete lexical result");}
struct Frame {
 std::uint32_t count=0,strategy=0;std::uint64_t hash=0,opens=0,rows=0,chunks=0,bytes=0,wall=0,sum=0;
 std::vector<std::uint32_t> duration;
};
Frame run_class(unsigned c){
 const auto fixture_id=fixture_ids[c];auto f=fixture(fixture_id);std::istringstream input(f.data);const auto store=Store::build(input);
 const auto parsed=parse(f.sql);Frame frame;frame.count=static_cast<std::uint32_t>(f.want.size());frame.hash=fingerprint(f.want);
 Rows observed;const auto prof=store.profile(parsed,[&](const Store::Row& out){need(out.size()==1,"one projected ID");observed.emplace_back(out[0]);});
 verify(observed,f);need(prof.output_rows==f.want.size(),"exact profile rows");frame.strategy=static_cast<std::uint32_t>(prof.actual_strategy);
 for(const auto& x:prof.patterns){frame.opens+=x.merge.opens;frame.rows+=x.merge.rows;frame.chunks+=x.merge.chunks;frame.bytes+=x.merge.decoded_bytes;}
 if(fixture_id<13||fixture_id>=18)need(prof.actual_strategy==triplebit::QueryPlan::Strategy::MergeJoin,"natural resident merge");
 for(unsigned i=0;i<warmups;++i){
  Rows got;store.select(parsed,[&](const Store::Row& out){need(out.size()==1,"one projected term");got.emplace_back(out[0]);});verify(got,f);
 }
 frame.duration.resize(samples[c]);
 using clock=std::chrono::steady_clock;const auto wall_start=clock::now();
 for(unsigned i=0;i<samples[c];++i){
  Rows got;
  const auto start=clock::now();
  store.select(parsed,[&](const Store::Row& out){need(out.size()==1,"one projected term");got.emplace_back(out[0]);});
  const auto end=clock::now();
  verify(got,f);
  const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
  const std::uint64_t maximum=c<2?0xFFFFFFU:std::numeric_limits<std::uint32_t>::max();
  // Fail the entire arm, before any receipt body is sent, for an overflow.
  need(ns>0&&static_cast<std::uint64_t>(ns)<=maximum,"untruncated positive duration within fixed exact wire");
  frame.duration[i]=static_cast<std::uint32_t>(ns);frame.sum+=frame.duration[i];
 }
 const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(clock::now()-wall_start).count();
 need(elapsed>0&&static_cast<std::uint64_t>(elapsed)>=frame.sum,"serial class wall includes exact API time");
 frame.wall=static_cast<std::uint64_t>(elapsed);
 return frame;
}
}
int main(){
 if(!barrier())return 2;
 try{
  using clock=std::chrono::steady_clock;const auto start=clock::now();
  std::array<Frame,samples.size()> frames;
  for(unsigned c=0;c<samples.size();++c)frames[c]=run_class(c);
  const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(clock::now()-start).count();
  need(elapsed>0,"positive total wall");
  std::vector<unsigned char> output;output.reserve(wire_bytes);
  tag(output,"WENBIN1\n");u32(output,static_cast<std::uint32_t>(samples.size()));u32(output,sample_total);
  for(unsigned c=0;c<samples.size();++c){
   const auto& f=frames[c];u32(output,c);u32(output,samples[c]);u32(output,warmups);u32(output,f.count);u32(output,f.strategy);
   u64(output,f.hash);u64(output,f.opens);u64(output,f.rows);u64(output,f.chunks);u64(output,f.bytes);u64(output,f.wall);u64(output,f.sum);
   for(auto d:f.duration){if(c<2)u24(output,d);else u32(output,d); }
  }
  tag(output,"WENDONE\n");u64(output,static_cast<std::uint64_t>(elapsed));
  need(output.size()==wire_bytes,"exact fixed wire bound");
  return send(output)?0:2;
 }catch(const std::exception&){return 2;}
}
