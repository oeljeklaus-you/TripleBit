// Fixed nine-scene UMPC public SELECT workload. Compile-only until separately approved.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <bit>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>
#if defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER) || defined(TRIPLEBIT_EXPERIMENTAL_UNMATCHED_MODAL_PEAK) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS)
#error Compile identical nohook helper separately from both core variants.
#endif
namespace {
using triplebit::Store; using triplebit::Query; using triplebit::QueryPlan;
using Strategy=QueryPlan::Strategy;using Dist=std::map<unsigned,unsigned>;
using Clock=std::chrono::steady_clock;
using Row=std::array<std::string,2>;using Triple=std::array<std::string,3>;
constexpr std::string_view ready="B1_WORKLOAD_READY_V1\n";
void need(bool v,const char* message){if(!v)throw std::runtime_error(message);}
bool barrier() noexcept {
    unsigned char c=0,x=0; ssize_t z;
    do{z=::read(STDIN_FILENO,&c,0);}while(z<0&&errno==EINTR);
    if(z!=0)return false;
    do{z=::write(STDOUT_FILENO,ready.data(),ready.size());}while(z<0&&errno==EINTR);
    if(z!=static_cast<ssize_t>(ready.size()))return false;
    do{z=::read(STDIN_FILENO,&c,1);}while(z<0&&errno==EINTR);
    if(z!=1||c!='G')return false;
    do{z=::read(STDIN_FILENO,&x,1);}while(z<0&&errno==EINTR);
    return z==0;
}
std::string iri(unsigned scene,const std::string& s){return "<urn:umpc:"+std::to_string(scene)+":"+s+">";}
std::string key(unsigned scene,unsigned k){return iri(scene,"key:"+std::to_string(k));}
std::string leaf(unsigned scene,unsigned side,unsigned k,unsigned i){return iri(scene,"leaf:"+std::to_string(side)+":"+std::to_string(k)+":"+std::to_string(i));}
std::string pred(unsigned scene,unsigned side){return iri(scene,"predicate:"+std::to_string(side));}
Dist distribution(unsigned mode,unsigned peak,unsigned start,unsigned n){Dist d{{mode,peak}};for(unsigned i=0;i<n;++i)d.emplace(start+i,1);return d;}
struct Scene{Dist a,b;bool old_index,cert;};
std::array<Scene,9> scenes(){
    auto positive=distribution(1,3500,100,512);positive.emplace(0,1);
    Dist dense;for(unsigned i=10;i<3343;++i)dense.emplace(i,1);
    return {{
      {distribution(0,4097,100,777),distribution(1,3073,100,777),true,true},
      {distribution(0,2501,100,800),distribution(1,1601,100,800),true,true},
      {distribution(0,2501,100,64),distribution(0,2,100,2200),true,false},
      {distribution(0,4600,100,2200),distribution(1,3900,100,2200),true,false},
      {distribution(0,3600,100,512),positive,true,false},
      {{{100,1},{101,1}},distribution(1,3000,100,1000),true,false},
      {dense,dense,false,false},
      {distribution(0,4097,100,101),distribution(1,3001,500,101),true,true},
      {{{0,3000},{2,3000},{500,1}},{{1,3000},{2,1},{500,1}},true,false}
    }};
}
unsigned count(const Dist& d){unsigned n=0;for(auto [k,v]:d){(void)k;n+=v;}return n;}
unsigned peak(const Dist& d){unsigned n=0;for(auto [k,v]:d){(void)k;n=std::max(n,v);}return n;}
struct Fixture{
    std::string text;std::vector<Triple> rows;
    void add(const Triple& t,bool duplicate){text+=t[0]+" "+t[1]+" "+t[2]+" .\n";if(duplicate)text+=t[0]+" "+t[1]+" "+t[2]+" .\n";rows.push_back(t);}
};
Fixture fixture(const std::array<Scene,9>& cases){
    Fixture f;
    for(unsigned c=0;c<cases.size();++c){
        auto& s=cases[c];
        for(unsigned side=0;side<2;++side)for(auto [k,n]:side?s.b:s.a)for(unsigned i=0;i<n;++i){
            Triple t{key(c,k),pred(c,side),leaf(c,side,k,i)};
            if(((c%4)>>side)&1u)std::swap(t[0],t[2]);
            f.add(t,i==0);
        }
    }
    for(unsigned i=0;i<8;++i)f.add({iri(9,"subject:"+std::to_string(i)),pred(9,i),iri(9,"object:"+std::to_string(i))},true);
    std::sort(f.rows.begin(),f.rows.end());
    need(f.rows.size()==67197&&std::adjacent_find(f.rows.begin(),f.rows.end())==f.rows.end(),"exact 67197 unique triples");
    return f;
}
Query query(unsigned c){
    Query q;q.projection={"l","r"};
    for(unsigned side=0;side<2;++side){
        Query::Term h{true,"k"},l{true,side?"r":"l"},p{false,pred(c,side)};
        q.patterns.push_back(((c%4)>>side)&1u?Query::Pattern{l,p,h}:Query::Pattern{h,p,l});
    }
    if(c%2)std::swap(q.patterns[0],q.patterns[1]);return q;
}
std::vector<Row> expected(unsigned c,const Scene& s){
    std::vector<Row> v;
    for(auto [k,n]:s.a){auto it=s.b.find(k);if(it==s.b.end())continue;
        for(unsigned i=0;i<n;++i)for(unsigned j=0;j<it->second;++j)v.push_back({leaf(c,0,k,i),leaf(c,1,k,j)});
    }
    std::sort(v.begin(),v.end());need(std::adjacent_find(v.begin(),v.end())==v.end(),"exact unique projected rows");return v;
}
template<std::size_t N> struct Bag{
    const std::vector<std::array<std::string,N>>& oracle;
    std::vector<unsigned char> seen;std::size_t n=0;
    explicit Bag(const std::vector<std::array<std::string,N>>& v):oracle(v),seen(v.size()){}
    void reset(){std::fill(seen.begin(),seen.end(),0);n=0;}
    void emit(const Store::Row& row){
        need(row.size()==N,"exact projected width");
        std::array<std::string_view,N> key{};for(unsigned i=0;i<N;++i)key[i]=row[i];
        const auto it=std::lower_bound(oracle.begin(),oracle.end(),key,[](const auto& a,const auto& b){
            for(unsigned i=0;i<N;++i){std::string_view x=a[i];if(x!=b[i])return x<b[i];}return false;
        });
        need(it!=oracle.end(),"bag lexical member");for(unsigned i=0;i<N;++i)need((*it)[i]==key[i],"bag exact lexical identity");
        auto j=static_cast<std::size_t>(it-oracle.begin());need(seen[j]==0,"unexpected duplicate callback");seen[j]=1;++n;
    }
    void complete()const{need(n==oracle.size(),"exact bag cardinality");}
};
enum Mode{Full,Budget,Default,Partial};
bool selected(Mode m,unsigned c,unsigned side){return m==Full||(m==Budget&&c<9)||(m==Partial&&c==3&&side==0);}
void pattern(const QueryPlan::PatternPlan& p,unsigned c,unsigned side,const std::array<Scene,9>& cases,Mode mode){
    const bool stats=selected(mode,c,side);need(p.subjects.has_value()==stats&&p.objects.has_value()==stats,"exact stats selection");
    const auto n=c==9?1:count(side?cases[c].b:cases[c].a);
    need(p.estimated_rows==n,"exact predicate rows");
    if(stats){
        unsigned d=1,pk=1;if(c<9){auto& dist=side?cases[c].b:cases[c].a;d=dist.size();pk=peak(dist);}
        const bool reverse=c<9&&(((c%4)>>side)&1u);
        need(p.subjects->distinct==(reverse?n:d)&&p.subjects->peak==(reverse?1u:pk)&&p.objects->distinct==(reverse?d:n)&&p.objects->peak==(reverse?pk:1u),"exact endpoint statistics");
    }
}
Store build(Mode m,const Fixture& f,const std::array<Scene,9>& cases){
    std::istringstream input(f.text);
    auto s=m==Full?Store::build_analyzed(input,26):m==Budget?Store::build_analyzed_budgeted(input,18,1):m==Partial?Store::build_analyzed_budgeted(input,1,1):Store::build(input);
    need(s.size()==f.rows.size(),"exact graph row count");
    Query all;all.projection={"s","p","o"};all.patterns.push_back({{true,"s"},{true,"p"},{true,"o"}});
    Bag<3> bag(f.rows);s.select(all,[&](const Store::Row& r){bag.emit(r);});bag.complete();
    for(unsigned c=0;c<=9;++c)for(unsigned side=0;side<(c==9?8:2);++side){
        Query one;one.projection={"s","o"};one.patterns.push_back({{true,"s"},{false,pred(c,side)},{true,"o"}});
        auto p=s.explain(one,1);need(p.strategy==Strategy::SerialScan&&p.workers==1&&p.patterns.size()==1,"exact predicate explain");
        pattern(p.patterns[0],c,side,cases,m);
    }
    return s;
}
bool estimated_equal(const QueryPlan& a,const QueryPlan& b){
    return a.estimated_join.has_value()==b.estimated_join.has_value()&&(!a.estimated_join||(a.estimated_join->first==b.estimated_join->first&&a.estimated_join->second==b.estimated_join->second&&a.estimated_join->rows==b.estimated_join->rows));
}
struct Class{unsigned scene;Mode api;unsigned n;};
std::vector<Class> group(unsigned g){
    switch(g){
    case 0:return {{0,Full,4096},{1,Full,4096},{0,Budget,4096},{1,Budget,4096}};
    case 1:return {{7,Full,4096},{6,Full,2048},{3,Full,2048},{7,Budget,4096},{6,Budget,2048},{3,Budget,2048}};
    case 2:return {{2,Full,1024},{4,Full,2048},{8,Full,2048},{2,Budget,1024},{4,Budget,2048},{8,Budget,2048}};
    case 3:return {{5,Full,65536}};
    case 4:return {{5,Budget,65536}};
    case 5:return {{0,Default,4096},{3,Partial,4096}};
    default:throw std::runtime_error("fixed group");
    }
}
struct Work{std::uint64_t po=0,pr=0,mo=0,mr=0,stream=0,buffer=0;};
Work work(const triplebit::QueryProfile& p){Work w;for(auto& r:p.patterns){w.po+=r.probe.opens;w.pr+=r.probe.rows;w.mo+=r.merge.opens;w.mr+=r.merge.rows;}w.stream=p.merge_streamed_groups;w.buffer=p.merge_peak_buffer_rows;return w;}
bool equal(Work a,Work b){return a.po==b.po&&a.pr==b.pr&&a.mo==b.mo&&a.mr==b.mr&&a.stream==b.stream&&a.buffer==b.buffer;}
void preflight(const Store& s,const std::array<Scene,9>& scenes,Class cl,unsigned i,bool on,const Query& q,Bag<2>& bag){
    auto& scene=scenes[cl.scene];const bool analyzed=cl.api==Full||cl.api==Budget;
    const auto l=count(scene.a),r=count(scene.b);const bool old_index=analyzed?scene.old_index:std::max(l,r)/std::min(l,r)>=16;
    const bool change=on&&analyzed&&scene.cert;const auto strategy=old_index&&!change?Strategy::IndexedJoin:Strategy::MergeJoin;
    auto plan=s.explain(q,1);
    need(plan.strategy==strategy&&plan.workers==1&&plan.estimated_join.has_value()==analyzed&&plan.patterns.size()==2,"exact natural route");
    for(unsigned k=0;k<2;++k)pattern(plan.patterns[k],cl.scene,k^(cl.scene%2),scenes,cl.api);
    bag.reset();auto p=s.profile_runtime(q,[&](const Store::Row& row){bag.emit(row);},1);bag.complete();
    need(p.actual_strategy==strategy&&p.workers==1&&p.output_rows==bag.oracle.size()&&estimated_equal(plan,p.plan),"exact actual runtime route");
    const auto got=work(p);
    bag.reset();s.select(q,[&](const Store::Row& row){bag.emit(row);});bag.complete();
    if(analyzed&&scene.cert){
        bag.reset();auto ix=s.profile_join(q,Store::JoinAlgorithm::Indexed,[&](const Store::Row& row){bag.emit(row);});bag.complete();
        bag.reset();auto me=s.profile_join(q,Store::JoinAlgorithm::Merge,[&](const Store::Row& row){bag.emit(row);});bag.complete();
        need(ix.actual_strategy==Strategy::IndexedJoin&&me.actual_strategy==Strategy::MergeJoin&&estimated_equal(plan,ix.plan)&&estimated_equal(plan,me.plan),"exact forced routes");
        const auto a=work(ix),b=work(me);bool seed_a=l<r||(l==r&&cl.scene%2==0);auto& seed=seed_a?scene.a:scene.b;auto& other=seed_a?scene.b:scene.a;
        std::uint64_t matched=0;for(auto [k,n]:seed)if(other.contains(k))matched+=n;
        need(a.po==1+matched&&a.pr==count(seed)+bag.oracle.size()&&b.mo==2&&b.mr<=l+r&&b.stream==0&&b.buffer<=4096&&equal(got,on?b:a),"exact certified actual work");
    }
    std::cout<<"UMPC_PREFLIGHT "<<i<<' '<<cl.scene<<' '<<cl.api<<' '<<static_cast<unsigned>(plan.strategy)<<' '<<static_cast<unsigned>(p.actual_strategy)<<' '<<p.workers<<' '<<p.output_rows<<' '<<plan.estimated_join.has_value()<<' '<<(plan.estimated_join?plan.estimated_join->rows:0)<<' '<<got.po<<' '<<got.pr<<' '<<got.mo<<' '<<got.mr<<' '<<got.stream<<' '<<got.buffer<<'\n';
}
struct Times{
    std::vector<std::uint64_t> v;std::uint64_t sum=0;explicit Times(unsigned n){v.reserve(n);}
    void add(Clock::time_point a,Clock::time_point b){auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(d>0&&static_cast<std::uint64_t>(d)<=175000000000ULL-sum,"positive bounded duration");v.push_back(d);sum+=d;}
};
struct Gamma{
    std::vector<unsigned char> data;std::uint64_t bits=0;
    void bit(bool b){if(bits%8==0)data.push_back(0);if(b)data.back()|=static_cast<unsigned char>(1u<<(7-bits%8));++bits;}
    void put(std::uint64_t x){unsigned w=std::bit_width(x);for(unsigned i=1;i<w;++i)bit(false);for(unsigned i=w;i>0;--i)bit(bool((x>>(i-1))&1));}
    std::string b64()const{
        constexpr std::string_view a="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        std::string out;out.reserve((data.size()+2)/3*4);
        for(std::size_t i=0;i<data.size();i+=3){unsigned x=data[i],y=i+1<data.size()?data[i+1]:0,z=i+2<data.size()?data[i+2]:0;out+=a[x>>2];out+=a[((x&3)<<4)|(y>>4)];out+=i+1<data.size()?a[((y&15)<<2)|(z>>6)]:'=';out+=i+2<data.size()?a[z&63]:'=';}return out;
    }
};
void receipt(unsigned i,const char* kind,const Times& t){Gamma g;for(auto v:t.v)g.put(v);auto data=g.b64();need(data.size()<=491520,"bounded gamma stream");
    std::cout<<"UMPC_TIME "<<i<<' '<<kind<<' '<<t.v.size()<<' '<<t.sum<<' '<<g.bits<<' '<<data<<'\n';}
}
int main(int argc,char** argv){
    if(!barrier())return 2;
    try{
        need(argc==3,"fixed group and variant");std::string_view g=argv[1],mode=argv[2];need(g.size()==1&&g[0]>='0'&&g[0]<='5'&&(mode=="off"||mode=="on"),"fixed arguments");
        unsigned gi=g[0]-'0';auto all=scenes();auto cls=group(gi);std::array<std::unique_ptr<Store>,4> stores;
        {auto f=fixture(all);for(auto cl:cls)if(!stores[cl.api])stores[cl.api]=std::make_unique<Store>(build(cl.api,f,all));}
        std::vector<Query> queries;std::vector<std::vector<Row>> expected_rows;queries.reserve(cls.size());expected_rows.reserve(cls.size());
        for(auto cl:cls){queries.push_back(query(cl.scene));expected_rows.push_back(expected(cl.scene,all[cl.scene]));}
        std::uint64_t all_api=0,all_wall=0,all_direct=0;
        for(unsigned i=0;i<cls.size();++i){Bag<2> bag(expected_rows[i]);preflight(*stores[cls[i].api],all,cls[i],i,mode=="on",queries[i],bag);}
        std::cout<<"UMPC_START "<<gi<<' '<<mode<<" 67197 26\n";
        for(unsigned i=0;i<cls.size();++i){
            const auto cl=cls[i];const auto& st=*stores[cl.api];const auto& q=queries[i];Bag<2> bag(expected_rows[i]);
            auto emit=[&](const Store::Row& row){bag.emit(row);};
            for(unsigned w=0;w<32;++w){bag.reset();st.select(q,emit);bag.complete();}
            Times api(cl.n),wall(cl.n);const auto start=Clock::now();
            for(unsigned n=0;n<cl.n;++n){
                const auto w0=Clock::now();bag.reset();const auto a0=Clock::now();st.select(q,emit);const auto a1=Clock::now();bag.complete();const auto w1=Clock::now();
                api.add(a0,a1);wall.add(w0,w1);
            }
            const auto dt=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
            need(dt>0&&static_cast<std::uint64_t>(dt)>=wall.sum&&wall.sum>=api.sum&&static_cast<std::uint64_t>(dt)<=175000000000ULL-all_direct,"exact nested clock sum");
            all_direct+=dt;all_wall+=wall.sum;all_api+=api.sum;
            std::cout<<"UMPC_CLASS "<<i<<' '<<cl.n<<' '<<dt<<'\n';receipt(i,"API",api);receipt(i,"WALL",wall);
        }
        need(all_api<=all_wall&&all_wall<=all_direct,"aggregate clock containment");
        std::cout<<"UMPC_END LIVE_STORES\n";std::cout.flush();need(bool(std::cout),"complete receipt");std::_Exit(0);
    }catch(const std::exception& e){std::cerr<<"UMPC_ERROR "<<e.what()<<'\n';return 1;}
}
