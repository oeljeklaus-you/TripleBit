// Fixed private memo + public Store SELECT experiment. Not a CLI/session/transport.
#include <triplebit.hpp>
#include "cli/volatile_query_ast.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>
#include <unistd.h>
namespace {
using triplebit::Store;
using triplebit::Query;
using Memo=triplebit::detail::VolatileQueryAstMemo;
using Rows=std::vector<std::vector<std::string>>;
using Edge=std::array<unsigned,3>;
using Clock=std::chrono::steady_clock;
constexpr unsigned warm=256, long_samples=131072, shape_samples=16384, cycles=61440;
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
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
#include "scope.inc"
std::string v(unsigned n){auto s=std::to_string(n);need(s.size()<=6,"vertex bound");return "<urn:ast:v"+std::string(6-s.size(),'0')+s+">";}
std::string p(unsigned n){need(n<8,"predicate bound");return "<urn:ast:p"+std::to_string(n)+">";}
std::string line(const Edge& e){return v(e[0])+" "+p(e[1])+" "+v(e[2])+" .\n";}
std::string point(unsigned k){return "SELECT ?o WHERE { "+v(k)+" "+p(0)+" ?o . }";}
std::string path(){return "SELECT ?m ?e WHERE { "+v(0)+" "+p(0)+" ?m . ?m "+p(1)+" ?e . }";}
std::vector<Edge> fixture(unsigned group){
    std::vector<Edge> e;
    if(group<4){for(unsigned i=0;i<8;++i)e.push_back({i,0,8+i});return e;}
    if(group==4){for(unsigned i=0;i<8192;++i)e.push_back({i,i%8,(i+1)%8192});}
    if(group==5){for(unsigned layer=0;layer<2;++layer)for(unsigned a=0;a<64;++a)for(unsigned b=0;b<64;++b)e.push_back({layer*64+a,b%8,(1-layer)*64+b});}
    if(group==6){for(unsigned h=0;h<8;++h)for(unsigned i=0;i<512;++i){auto l=8+h*512+i;e.push_back({h,i%8,l});e.push_back({l,(i+1)%8,h});}}
    need(e.size()==(group==7?0u:8192u),"exact fixed graph shape");return e;
}
Rows select_rows(const Store& store,const Query& query){
    Rows rows;
    store.select(query,[&](const Store::Row& row){
        // Fixed fixture query and graph witness cap; complete callback copies are timed.
        need(rows.size()<8192&&row.size()>=1&&row.size()<=3,"bounded full row materialization");
        need(std::all_of(row.begin(),row.end(),[](const auto& col){return col.size()<=64;}),"bounded lexical term");
        rows.emplace_back(row.begin(),row.end());
    });return rows;
}
Store build(const std::vector<Edge>& edges){
    std::string data;Rows expected;
    for(const auto& e:edges){data+=line(e);expected.push_back({v(e[0]),p(e[1]),v(e[2])});}
    std::istringstream in(std::move(data));auto store=Store::build(in);
    std::istringstream query("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }");const auto q=triplebit::parse_query(query);
    auto actual=select_rows(store,q);std::sort(expected.begin(),expected.end());std::sort(actual.begin(),actual.end());
    need(store.size()==edges.size()&&actual==expected&&std::adjacent_find(expected.begin(),expected.end())==expected.end(),"full exact graph membership and no duplicates");
    return store;
}
Rows expected_path(const std::vector<Edge>& e){
    Rows rows;
    std::array<bool,8192> matched{};
    for(const auto& edge:e)if(edge[0]==0&&edge[1]==0){need(edge[2]<matched.size(),"bounded anchor key");matched[edge[2]]=true;}
    for(const auto& r:e)if(r[1]==1&&r[0]<matched.size()&&matched[r[0]])rows.push_back({v(r[0]),v(r[2])});
    std::sort(rows.begin(),rows.end());return rows;
}
Rows read_once(const Store& current,std::optional<Memo>& ast_memo,std::string body){
    const char header[]={'Q'};const auto size=body.size();
    #include "preclear.inc"
    try{
        if(ast_memo){
            std::optional<Query> parsed;
            #include "lookup.inc"
            need(memory_query_allowed(*query),"fixed SELECT scope");
            auto rows=select_rows(current,*query);
            #include "admit.inc"
            return rows;
        }
        std::istringstream request(std::move(body));
        #include "off_parse.inc"
        need(memory_query_allowed(query),"fixed SELECT scope");
        return select_rows(current,query);
    }catch(...){if(ast_memo)ast_memo->clear();throw;}
}
Store::UpdateResult update_once(Store& current,std::optional<Memo>& ast_memo,const std::string& raw,std::uint64_t& version){
    const char header[]={'U'};const auto size=raw.size();
    #include "preclear.inc"
    try{
        std::istringstream request(raw);
        auto staged=triplebit::experimental::MemorySession::stage(current,request,{});
        auto counts=staged.changes;
        if(counts.inserted||counts.deleted){
            need(version<std::numeric_limits<std::uint64_t>::max(),"fixed revision bound");
            static_assert(std::is_nothrow_move_assignable_v<Store>);
            current=std::move(staged.store);++version;
        }
        return counts;
    }catch(...){if(ast_memo)ast_memo->clear();throw;}
}
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
    auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    need(d>0&&d<180'000'000'000LL,"bounded exact monotonic clock");
    return static_cast<std::uint64_t>(d);
}
void add_time(std::vector<unsigned char>& wire,std::uint64_t value){
    need(value>0&&value<=10'000'000'000ULL,"positive bounded call timing");
    do{auto b=static_cast<unsigned char>(value&127);value>>=7;if(value)b|=128;wire.push_back(b);}while(value);
    need(wire.size()<=921600,"raw timing cap");
}
struct Digest{
    std::uint64_t h=14695981039346656037ULL;
    void byte(unsigned char c){h^=c;h*=1099511628211ULL;}
    void rows(const Rows& rows){for(const auto& row:rows){for(const auto& col:row){for(unsigned char c:col)byte(c);byte(0);}byte(255);}byte(254);}
    void integer(std::uint64_t n){for(unsigned i=0;i<8;++i){byte(static_cast<unsigned char>(n&255));n>>=8;}}
};
unsigned key(unsigned group,unsigned i,std::uint32_t& state){
    if(group==0||group>=4)return 0;
    if(group==1)return i%2;
    if(group==3)return i;
    state^=state<<13;state^=state>>17;state^=state<<5;
    auto r=state%255;
    for(unsigned k=0,w=128;k<8;++k,w/=2){if(r<w)return k;r-=w;}
    throw std::logic_error("fixed zipf");
}
void emit_wire(unsigned group,std::string_view mode,unsigned samples,unsigned warmups,const std::array<std::uint64_t,4>& sums,std::uint64_t direct,const Digest& digest,std::uint64_t version,std::uint64_t row_count,std::uint64_t changes,const std::vector<unsigned char>& wire){
    need(sums[0]+sums[1]+sums[2]+sums[3]>0&&sums[0]+sums[1]+sums[2]+sums[3]<=direct&&direct<175000000000ULL,"exact sum within direct interval");
    std::cout<<"AST_API_V1 "<<group<<' '<<mode<<' '<<samples<<' '<<warmups<<' '<<sums[0]<<' '<<sums[1]<<' '<<sums[2]<<' '<<sums[3]<<' '<<direct<<' '<<digest.h<<' '<<version<<' '<<row_count<<' '<<changes<<' '<<wire.size()<<'\n';
    std::cout.write(reinterpret_cast<const char*>(wire.data()),static_cast<std::streamsize>(wire.size()));
    std::cout<<"\nAST_API_PASS\n"<<std::flush;need(bool(std::cout),"raw receipt");
}
void run(unsigned group,std::string_view mode){
    auto edges=fixture(group);auto store=build(edges);
    std::optional<Memo> ast_memo;if(mode=="ON")ast_memo.emplace();
    std::vector<unsigned char> wire;wire.reserve(921600);
    std::array<std::uint64_t,4> sums{};Digest digest;
    std::uint64_t row_count=0,changes=0,version=0;
    Clock::time_point class_start{};
    if(group<7){
        const unsigned samples=group==5||group==6?shape_samples:long_samples;
        Rows path_rows;if(group>=4){path_rows=expected_path(edges);need(path_rows.size()==(group==4?1u:64u),"independent path counts");std::istringstream r(path());auto q=triplebit::parse_query(r);auto plan=store.explain(q);need(plan.strategy==triplebit::QueryPlan::Strategy::IndexedJoin&&plan.workers==1,"natural unforced indexed path");}
        std::uint32_t state=0x625fd1b7u;
        for(unsigned i=0;i<warm+samples;++i){
            const bool timed=i>=warm;if(i==warm)class_start=Clock::now();
            const unsigned k=key(group,i,state);
            const unsigned anchor=group==3?0:k;
            auto body=group>=4?path():point(anchor);
            if(group==3)body+=" #"+std::to_string(k)+"\n";
            const auto start=Clock::now();auto rows=read_once(store,ast_memo,std::move(body));const auto finish=Clock::now();
            Rows expected=group>=4?path_rows:Rows{{v(8+anchor)}};
            need(rows==expected,"exact per-call projected ordered lexical results");
            if(timed){auto dt=ns(start,finish);sums[0]+=dt;add_time(wire,dt);digest.rows(rows);row_count+=rows.size();}
        }
        const auto direct=ns(class_start,Clock::now());
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
        if(ast_memo){const auto c=ast_memo->counters();std::cerr<<"AST_API_DIAG "<<c.lookups<<' '<<c.hits<<' '<<c.parse_attempts<<' '<<c.admitted<<' '<<c.evicted<<'\n';}
#endif
        emit_wire(group,mode,samples,warm,sums,direct,digest,0,row_count,0,wire);return;
    }
    const std::string insert="INSERT DATA { "+line({0,0,8})+" }";
    const std::string erase="DELETE DATA { "+line({0,0,8})+" }";
    bool active=false;
    for(unsigned i=0;i<warm+cycles;++i){
        const bool timed=i>=warm;if(i==warm)class_start=Clock::now();
        const bool target=i%4<2,changed=target!=active;
        const auto before=version;
        auto start=Clock::now();const auto delta=update_once(store,ast_memo,target?insert:erase,version);auto finish=Clock::now();
        need(delta.inserted==unsigned(changed&&target)&&delta.deleted==unsigned(changed&&!target)&&version==before+unsigned(changed)&&store.size()==unsigned(target),"exact independently expected update and revision");
        active=target;
        if(timed){auto dt=ns(start,finish);sums[changed?0:1]+=dt;add_time(wire,dt);digest.integer(version);digest.integer(delta.inserted);digest.integer(delta.deleted);changes+=changed;}
        for(unsigned j=0;j<2;++j){
            auto q=point(0);start=Clock::now();auto rows=read_once(store,ast_memo,std::move(q));finish=Clock::now();
            need(rows==(active?Rows{{v(8)}}:Rows{}),"exact read after changed/no-op");
            if(timed){auto dt=ns(start,finish);sums[2+j]+=dt;add_time(wire,dt);digest.rows(rows);row_count+=rows.size();}
        }
    }
    need(!active&&store.size()==0&&version==30848&&changes==30720,"exact final graph and revision");
    const auto direct=ns(class_start,Clock::now());
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
    if(ast_memo){const auto c=ast_memo->counters();std::cerr<<"AST_API_DIAG "<<c.lookups<<' '<<c.hits<<' '<<c.parse_attempts<<' '<<c.admitted<<' '<<c.evicted<<'\n';}
#endif
    emit_wire(group,mode,cycles*3,warm*3,sums,direct,digest,version,row_count,changes,wire);
}
}
int main(int argc,char** argv){
    if(!prework_barrier())return 125;
    try{
        need(argc==3&&std::string_view(argv[1]).size()==1&&argv[1][0]>='0'&&argv[1][0]<='7',"exact group");
        const std::string_view mode(argv[2]);need(mode=="OFF"||mode=="ON","exact runtime memo mode");
        run(unsigned(argv[1][0]-'0'),mode);
        return 0;
    }catch(const std::exception&){return 2;}catch(...){return 2;}
}
