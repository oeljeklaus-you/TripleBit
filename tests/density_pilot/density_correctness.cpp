// One fixed synthetic graph per guarded process. Correctness/resource accounting,
// not timing. No external input, file open, profile, candidate feature or query hint.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <sys/resource.h>
#include <unistd.h>
#if !defined(__linux__)
#error Linux ru_maxrss in KiB only; no cross-platform unit assumption
#endif
namespace {
using triplebit::Store;
using Edge=std::pair<unsigned,unsigned>;
constexpr unsigned max_edges=8192, max_rows=8192;
constexpr std::size_t receipt_cap=1024*1024;
constexpr std::array<std::string_view,8> graph_ids{
 "eqE4096-ring4096","eqE4096-regular256d16","eqE4096-complete-bipartite64x64",
 "eqE4096-hot64x64-on256","fixedV128-regular-degree2","fixedV128-regular-degree8",
 "fixedV128-regular-degree32","fixedV128-regular-degree64"};
constexpr std::array<std::string_view,7> query_ids{
 "out","in","hit","miss_known","chain2_bag","chain2_distinct","broad"};
constexpr std::string_view pred="<urn:tb-density:p0>";
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
bool gate() noexcept{
 constexpr char s[]="B1_WORKLOAD_READY_V1\n";
 ssize_t n;unsigned char g=0,e=0;
 do{n=::write(STDOUT_FILENO,s,sizeof(s)-1);}while(n<0&&errno==EINTR);
 if(n!=static_cast<ssize_t>(sizeof(s)-1))return false;
 do{n=::read(STDIN_FILENO,&g,1);}while(n<0&&errno==EINTR);
 if(n!=1||g!='G')return false;
 do{n=::read(STDIN_FILENO,&e,1);}while(n<0&&errno==EINTR);
 return n==0;
}
std::string iri(unsigned x){
 need(x<=4095,"vertex bound");auto t=std::to_string(x);
 return "<urn:tb-density:v"+std::string(4-t.size(),'0')+t+">";
}
std::uint64_t fnv(std::string_view s){
 std::uint64_t h=14695981039346656037ULL;
 for(unsigned char c:s){h^=c;h*=1099511628211ULL;}return h;
}
long hwm(){struct rusage u{};need(::getrusage(RUSAGE_SELF,&u)==0&&u.ru_maxrss>0,"Linux self high-water RSS");return u.ru_maxrss;}
struct Receipt{
 std::size_t bytes=0;
 void write(std::string_view x){
  need(x.size()<=receipt_cap-bytes,"receipt cap");
  std::cout.write(x.data(),static_cast<std::streamsize>(x.size()));need(bool(std::cout),"receipt output");bytes+=x.size();
 }
 template<class... T>void line(const T&... xs){std::ostringstream s;(s<<...<<xs);s<<'\n';write(s.str());}
};
std::vector<Edge> graph(unsigned cls){
 std::vector<Edge> es;es.reserve(max_edges);
 auto regular=[&](unsigned n,unsigned d){for(unsigned a=0;a<n;++a)for(unsigned j=1;j<=d;++j)es.emplace_back(a,(a+j)%n);};
 if(cls==0)regular(4096,1);
 else if(cls==1)regular(256,16);
 else if(cls==2){for(unsigned a=0;a<64;++a)for(unsigned b=64;b<128;++b)es.emplace_back(a,b);}
 else if(cls==3){for(unsigned a=0;a<64;++a)for(unsigned j=0;j<64;++j)es.emplace_back(a,(a+1+4*j)%256);}
 else {need(cls<8,"fixed class");regular(128,std::array<unsigned,4>{2,8,32,64}.at(cls-4));}
 std::sort(es.begin(),es.end());need(!es.empty()&&es.size()<=max_edges&&std::adjacent_find(es.begin(),es.end())==es.end(),"unique bounded synthetic graph");
 return es;
}
std::array<std::string,7> queries(const std::vector<Edge>& es){
 auto [a,b]=es.front();std::array<bool,4096> active{},out{};
 for(auto [x,y]:es){active[x]=active[y]=true;if(x==a)out[y]=true;}
 unsigned m=0;while(m<active.size()&&(!active[m]||out[m]))++m;
 need(m<active.size(),"known missing edge");
 const auto s=iri(a),o=iri(b),miss=iri(m),p=std::string(pred);
 return {"SELECT ?o WHERE { "+s+" "+p+" ?o }","SELECT ?s WHERE { ?s "+p+" "+o+" }",
 "SELECT ?p WHERE { "+s+" ?p "+o+" }","SELECT ?p WHERE { "+s+" ?p "+miss+" }",
 "SELECT ?y WHERE { "+s+" "+p+" ?x . ?x "+p+" ?y }",
 "SELECT DISTINCT ?y WHERE { "+s+" "+p+" ?x . ?x "+p+" ?y }",
 "SELECT ?s ?o WHERE { ?s "+p+" ?o }"};
}
void run(unsigned cls){
 Receipt rec;rec.bytes=sizeof("B1_WORKLOAD_READY_V1\n")-1;
 rec.line("DENSITY_V1 ",cls," ",graph_ids.at(cls));
 const auto initial=hwm();rec.line("HWM start ",initial);
 std::array<std::string,7> qs;std::uint64_t input_hash=0;std::size_t input_bytes=0,edges=0;long before=0,after=0;
 // All fixture vectors, both string buffers including istringstream, and logical
 // oracle construction are released before query. High-water marks include them.
 Store store=[&]{
  const auto es=graph(cls);edges=es.size();qs=queries(es);
  std::string nt;nt.reserve(edges*68);
  for(auto [a,b]:es){need(a!=b,"loop-free graph");nt+=iri(a)+" "+std::string(pred)+" "+iri(b)+" .\n";}
  input_bytes=nt.size();need(input_bytes<=557056,"fixture input cap");
  input_hash=fnv(nt);
  std::istringstream src(std::move(nt));
  before=hwm();auto built=Store::build(src);after=hwm();
  need(built.size()==edges,"exact input graph cardinality");return built;
 }();
 rec.line("INPUT ",edges," ",input_bytes," ",input_hash);
 rec.line("HWM prebuild ",before);rec.line("HWM built ",after);rec.line("HWM fixture_released ",hwm());
 for(unsigned i=0;i<qs.size();++i){
  long query_peak=0;
  {
   std::istringstream src(qs[i]);const auto q=triplebit::parse_query(src);
   std::vector<std::string> rows;rows.reserve(max_rows);
   const unsigned cols=i==6?2:1;
   store.select_parallel(q,[&](const Store::Row& row){
    need(row.size()==cols&&rows.size()<max_rows,"callback cardinality");std::string packed;
    for(unsigned c=0;c<cols;++c){
     const auto t=row[c];need(!t.empty()&&t.size()<=32&&t.find_first_of("\t\r\n")==std::string_view::npos,"lexical cell");
     if(c)packed+='\t';packed+=t;
    }
    rows.emplace_back(std::move(packed));
   },1);
   std::sort(rows.begin(),rows.end());
   std::size_t n=0;for(const auto& r:rows)n+=r.size()+1;
   need(n<=376832,"one bag byte bound");
   rec.line("Q ",i," ",query_ids.at(i)," ",qs[i].size()," ",rows.size()," ",n);
   rec.write(qs[i]);rec.write("\n");
   for(const auto& r:rows){rec.write(r);rec.write("\n");}
   rec.write("\n");query_peak=hwm();
  }
  rec.line("HWM query ",i," ",query_peak," ",hwm());
 }
 need(store.size()==edges,"read-only graph size");
 rec.line("DONE ",cls," 7 ",edges," ",hwm());std::cout<<std::flush;need(bool(std::cout),"complete receipt");
}
}
int main(int argc,char** argv){
 if(!gate())return 2;
 try{
  need(argc==2&&std::string_view(argv[1]).size()==1&&argv[1][0]>='0'&&argv[1][0]<='7',"one fixed graph ID");
  run(static_cast<unsigned>(argv[1][0]-'0'));return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 2;}
}
