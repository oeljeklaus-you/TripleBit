// Isolated source-pinned retained-RSS measurement helper. Build wall is diagnostic only.
// Never run as an ordinary test. Only the reviewed owned prework guard may admit main.
#include <triplebit.hpp>
#include <array>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <streambuf>
#include <string>
#include <string_view>
#include <unistd.h>

#if defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS)
#error exact default nohook stack only
#endif

#include <bit>
#include <vector>

namespace {
using triplebit::Query; using triplebit::Store; using triplebit::QueryPlan;
using Strategy=QueryPlan::Strategy;
using Clock=std::chrono::steady_clock;
constexpr unsigned total=33120;
constexpr std::array<unsigned,8> result_rows{64,1024,64,96,1,1,0,0};
constexpr std::array<unsigned,8> samples{4096,4096,16384,16384,16384,16384,4096,65536};
constexpr std::string_view ready="B1_WORKLOAD_READY_V1\n";
void need(bool ok,const char* v){if(!ok)throw std::runtime_error(v);}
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
std::string term(std::string_view prefix,unsigned i){return "<urn:bq:"+std::string(prefix)+std::to_string(i)+">";}
std::string pred(unsigned i){return term("p",i);}
struct Triple {std::string s,p,o;};
constexpr unsigned rows(unsigned p){
    return p<2?3136:p<4?1024:p==4?512:p<256?96:p==256?32:p<259?64:32;
}
Triple triple(unsigned p,unsigned i){
    need(p<260&&i<rows(p),"fixture domain");
    if(p<2)return {i<3072?term(p==0?"hp":"hq",0):term("k",i-3072),pred(p),term(p==0?"hl":"hr",i)};
    if(p<4)return {term("dk",i),pred(p),term(p==2?"dl":"dr",i)};
    if(p==4)return {term("fh",i),pred(p),term("fo",i%8)};
    if(p==5)return {term("common",0),pred(p),term("mix",i)};
    if(p<256)return {term("fs",i),pred(p),term("fo",i)};
    if(p==256)return {i==0?term("common",0):term("cs",i),pred(p),term("cl",i)};
    if(p==257)return {term("common",0),pred(p),term("cr",i)};
    if(p==258)return {term("cf",i),pred(p),term("cfo",i%8)};
    return {term("other",i),pred(p),term("othero",i)};
}
class Input final:public std::streambuf {
    unsigned p_=0,i_=0,n_=0; std::string line_;
public: unsigned generated()const{return n_;}
protected:
    int_type underflow()override{
        if(gptr()&&gptr()<egptr())return traits_type::to_int_type(*gptr());
        if(p_==260)return traits_type::eof();
        auto t=triple(p_,i_);line_=t.s+" "+t.p+" "+t.o+" .\n";
        ++n_;if(++i_==rows(p_)){++p_;i_=0;}
        setg(line_.data(),line_.data(),line_.data()+line_.size());
        return traits_type::to_int_type(*gptr());
    }
};
class Text final:public std::streambuf {
    std::string s_;
public: explicit Text(std::string s):s_(std::move(s)){setg(s_.data(),s_.data(),s_.data()+s_.size());}
};
unsigned id(std::string_view v,std::string_view prefix,unsigned limit){
    need(v.starts_with("<urn:bq:")&&v.ends_with('>'),"lexical IRI");
    v.remove_prefix(8);v.remove_suffix(1);
    need(v.starts_with(prefix),"lexical prefix");v.remove_prefix(prefix.size());
    need(!v.empty()&&(v.size()==1||v[0]!='0'),"decimal canonical");
    unsigned i=0;auto z=std::from_chars(v.data(),v.data()+v.size(),i);
    need(z.ec==std::errc{}&&z.ptr==v.data()+v.size()&&i<limit,"lexical ID bounds");return i;
}
Query query(unsigned c){
    Query q;
    if(c==4||c==5){
        Text text("SELECT ?s ?o WHERE { ?s "+pred(c==4?4:258)+" ?o . FILTER(sameTerm(?s, "+term(c==4?"fh":"cf",0)+")) }");
        std::istream input(&text);return triplebit::parse_query(input);
    }
    q.projection=c==6||c==7?std::vector<std::string>{"s","o"}:std::vector<std::string>{"l","r"};
    auto add=[&](unsigned p,std::string o){q.patterns.push_back({{true,"s"},{false,pred(p)},{true,std::move(o)}});};
    if(c==0){add(0,"l");add(1,"r");}
    if(c==1){add(2,"l");add(3,"r");}
    if(c==2){add(256,"l");add(257,"r");}
    if(c==3){add(256,"l");add(5,"r");}
    if(c==6){add(2,"o");add(3,"o");}
    if(c==7)add(260,"o");
    return q;
}
struct Bag {
    unsigned c,count=0;std::array<std::uint64_t,16> bits{};
    void emit(const Store::Row& row){
        need(row.size()==2,"projection width"); unsigned i=0;
        switch(c){
        case 0:{const auto l=id(row[0],"hl",3136),r=id(row[1],"hr",3136);need(l>=3072&&l==r,"skew exact");i=l-3072;break;}
        case 1:{const auto l=id(row[0],"dl",1024),r=id(row[1],"dr",1024);need(l==r,"dense exact");i=l;break;}
        case 2:need(row[0]==term("cl",0),"cold left");i=id(row[1],"cr",64);break;
        case 3:need(row[0]==term("cl",0),"mixed left");i=id(row[1],"mix",96);break;
        case 4:need(row[0]==term("fh",0)&&row[1]==term("fo",0),"hot filter exact");break;
        case 5:need(row[0]==term("cf",0)&&row[1]==term("cfo",0),"cold filter exact");break;
        default:throw std::runtime_error("unexpected zero-result callback");
        }
        need(i<result_rows[c],"bag index");auto mask=std::uint64_t{1}<<(i%64);
        need(!(bits[i/64]&mask),"duplicate bag row");bits[i/64]|=mask;++count;
    }
    void complete()const{
        need(count==result_rows[c],"exact bag cardinality");
        // Unique canonical rows in a finite domain with exact cardinality prove completeness.
        for(unsigned i=0;i<bits.size();++i){const unsigned left=result_rows[c]>64*i?result_rows[c]-64*i:0;
            const auto mask=left>=64?~std::uint64_t{0}:left==0?0:(std::uint64_t{1}<<left)-1;
            need(bits[i]==mask,"exact bag membership");}
    }
};
bool selected(std::string_view api,unsigned p){return api=="full"||(api=="budget"&&p<256);}
Strategy strategy(unsigned c,std::string_view api){
    if(c==4||c==5)return Strategy::Algebra;
    if(c==7)return Strategy::Empty;
    if((c==0&&api!="default")||((c==2||c==3)&&api=="full"))return Strategy::IndexedJoin;
    return Strategy::MergeJoin;
}
unsigned filter(unsigned c,std::string_view api){return (c==4&&api!="default")||(c==5&&api=="full");}
std::array<unsigned,4> endpoints(unsigned p){
    if(p<2)return {65,3072,3136,1};
    if(p<4)return {1024,1,1024,1};
    if(p==4)return {512,1,8,64};
    if(p==5||p==257)return {1,rows(p),rows(p),1};
    if(p<256)return {96,1,96,1};
    if(p==258)return {64,1,8,8};
    return {32,1,32,1};
}
void pattern(const QueryPlan::PatternPlan& x,unsigned p,std::string_view api){
    if(p==260){need(!x.estimated_rows&&!x.subjects&&!x.objects&&!x.so_chunks&&!x.os_chunks,"unknown predicate");return;}
    need(x.estimated_rows==rows(p),"exact estimated rows");
    need(x.subjects.has_value()==selected(api,p)&&x.objects.has_value()==selected(api,p),"exact stats presence");
    if(selected(api,p)){auto e=endpoints(p);need(x.subjects->distinct==e[0]&&x.subjects->peak==e[1]&&x.objects->distinct==e[2]&&x.objects->peak==e[3],"exact endpoint stats");}
}
void plan(const QueryPlan& x,unsigned c,std::string_view api){
    need(x.strategy==strategy(c,api)&&x.workers==(c==7?0u:1u),"exact natural explain route");
    if(c==4||c==5){
        unsigned found=0;
        for(const auto& op:x.operators)if(op=="filter-index-probe ?s")++found;
        need(found==filter(c,api)&&!x.estimated_join,"exact algebra filter explain");return;
    }
    constexpr std::array<std::array<unsigned,2>,8> ps{{{0,1},{2,3},{256,257},{256,5},{4,4},{258,258},{2,3},{260,260}}};
    need(x.patterns.size()==(c==7?1u:2u),"pattern inventory");
    for(unsigned i=0;i<x.patterns.size();++i)pattern(x.patterns[i],ps[c][i],api);
    bool pair=(c<=3)&&selected(api,ps[c][0])&&selected(api,ps[c][1]);
    need(x.estimated_join.has_value()==pair,"exact stats pair availability");
    if(pair)need(x.estimated_join->first==0&&x.estimated_join->second==1&&x.estimated_join->rows==result_rows[c],"exact pair estimate");
}
void graph_check(const Store& store,std::string_view api){
    need(store.size()==total,"exact graph count");
    // Independently compare every emitted triple with its canonical lexical row,
    // not a digest-only oracle. Predicate-local exact bitmap.
    std::array<std::uint64_t,(total+63)/64> bits{}; std::array<unsigned,261> start{};
    for(unsigned p=0;p<260;++p)start[p+1]=start[p]+rows(p);
    need(start[260]==total,"fixture sum");
    Query q;q.projection={"s","p","o"};q.patterns.push_back({{true,"s"},{true,"p"},{true,"o"}});
    unsigned count=0;
    store.select(q,[&](const Store::Row& row){
        need(row.size()==3,"graph projection");unsigned p=id(row[1],"p",260),i=0;
        if(p<2)i=id(row[2],p==0?"hl":"hr",rows(p));
        else if(p<4)i=id(row[2],p==2?"dl":"dr",rows(p));
        else if(p==4)i=id(row[0],"fh",rows(p));
        else if(p==5)i=id(row[2],"mix",rows(p));
        else if(p<256)i=id(row[0],"fs",rows(p));
        else if(p==256)i=id(row[2],"cl",rows(p));
        else if(p==257)i=id(row[2],"cr",rows(p));
        else if(p==258)i=id(row[0],"cf",rows(p));
        else i=id(row[0],"other",rows(p));
        auto t=triple(p,i);need(row[0]==t.s&&row[1]==t.p&&row[2]==t.o,"exact graph lexical triple");
        unsigned j=start[p]+i;auto mask=std::uint64_t{1}<<(j%64);need(!(bits[j/64]&mask),"graph duplicate");bits[j/64]|=mask;++count;
    });
    need(count==total,"graph all rows");
    for(unsigned p=0;p<260;++p){Query one;one.projection={"s","o"};one.patterns.push_back({{true,"s"},{false,pred(p)},{true,"o"}});auto x=store.explain(one,1);need(x.strategy==Strategy::SerialScan&&x.workers==1&&x.patterns.size()==1,"single predicate plan");pattern(x.patterns[0],p,api);}
}
struct Times {
    std::vector<std::uint64_t> v;std::uint64_t sum=0;
    explicit Times(unsigned n){v.reserve(n);}
    void add(Clock::time_point a,Clock::time_point b){
        auto d=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
        need(d>0&&static_cast<std::uint64_t>(d)<=175000000000ULL-sum,"positive bounded duration");v.push_back(d);sum+=d;
    }
};
struct Gamma {
    std::vector<unsigned char> data;std::uint64_t bits=0;
    void bit(bool b){if(bits%8==0)data.push_back(0);if(b)data.back()|=static_cast<unsigned char>(1u<<(7-bits%8));++bits;}
    void put(std::uint64_t x){unsigned w=std::bit_width(x);for(unsigned i=1;i<w;++i)bit(false);for(unsigned i=w;i>0;--i)bit(bool((x>>(i-1))&1));}
    std::string b64()const{
        constexpr std::string_view alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        std::string out;out.reserve((data.size()+2)/3*4);
        for(std::size_t i=0;i<data.size();i+=3){unsigned a=data[i],b=i+1<data.size()?data[i+1]:0,c=i+2<data.size()?data[i+2]:0;
            out+=alphabet[a>>2];out+=alphabet[((a&3)<<4)|(b>>4)];out+=i+1<data.size()?alphabet[((b&15)<<2)|(c>>6)]:'=';out+=i+2<data.size()?alphabet[c&63]:'=';}
        return out;
    }
};
void receipt(unsigned c,const char* type,const Times& t){
    Gamma g;for(auto v:t.v)g.put(v);
    auto encoded=g.b64();need(encoded.size()<=491520,"bounded encoded stream");
    std::cout<<"BQ_TIME "<<c<<' '<<type<<' '<<t.v.size()<<' '<<t.sum<<' '<<g.bits<<' '<<encoded<<'\n';
}
}
int main(int argc,char** argv){
    if(!barrier())return 2;
    try{
        need(argc==3,"fixed group and contrast");std::string_view g=argv[1],mode=argv[2];
        need(g.size()==1&&g[0]>='0'&&g[0]<='7'&&(mode=="off"||mode=="on"),"fixed selector");
        unsigned group=g[0]-'0';std::string_view api=mode=="on"?"budget":group<4?"full":"default";
        Store store=[&]{Input buf;std::istream in(&buf);auto s=api=="budget"?Store::build_analyzed_budgeted(in,256,1):api=="full"?Store::build_analyzed(in,260):Store::build(in);
            need(buf.generated()==total&&in.eof()&&!in.bad(),"fixture exhaustion");return s;}();
        graph_check(store,api);
        std::array<Query,8> queries;for(unsigned c=0;c<8;++c){queries[c]=query(c);const auto& q=queries[c];
            auto ex=store.explain(q,1);plan(ex,c,api);
            Bag p{c};auto profile=store.profile_runtime(q,[&](const Store::Row& r){p.emit(r);},1);p.complete();plan(profile.plan,c,api);
            need(profile.actual_strategy==strategy(c,api)&&profile.workers==(c==7?0u:1u)&&profile.output_rows==result_rows[c]&&profile.algebra.filter_index_bindings==filter(c,api),"exact native profile route");
            Bag b{c};store.select(q,[&](const Store::Row& r){b.emit(r);});b.complete();
            std::cout<<"BQ_PREFLIGHT "<<c<<' '<<static_cast<unsigned>(ex.strategy)<<' '<<static_cast<unsigned>(profile.actual_strategy)<<' '<<profile.workers<<' '<<profile.output_rows<<' '<<profile.algebra.filter_index_bindings<<' '<<ex.estimated_join.has_value()<<' '<<(ex.estimated_join?ex.estimated_join->rows:0)<<'\n';
        }
        std::cout<<"BQ_START "<<group<<' '<<mode<<' '<<api<<' '<<store.size()<<'\n';
        auto measure=[&](unsigned c,bool explain,unsigned n){
            Times api_times(n),wall_times(n);const auto& q=queries[c];
            const auto class_begin=Clock::now();
            for(unsigned i=0;i<n;++i){
                auto a=Clock::now();Bag b{c};auto begin=Clock::now();
                if(explain){auto x=store.explain(q,1);auto end=Clock::now();plan(x,c,api);api_times.add(begin,end);}
                else{store.select(q,[&](const Store::Row& row){b.emit(row);});auto end=Clock::now();b.complete();api_times.add(begin,end);}
                auto z=Clock::now();wall_times.add(a,z);
                need(api_times.v.back()<=wall_times.v.back(),"nested clock");
            }
            const auto class_end=Clock::now();
            const auto class_elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(class_end-class_begin).count();
            need(class_elapsed>0&&static_cast<std::uint64_t>(class_elapsed)>=wall_times.sum&&class_elapsed<=175000000000LL,"direct class wall bound");
            std::cout<<"BQ_CLASS "<<c<<' '<<n<<' '<<class_elapsed<<'\n';
            receipt(c,"API",api_times);receipt(c,"WALL",wall_times);
        };
        switch(group%4){
        case 0:measure(0,true,32768);measure(2,true,32768);break;
        case 1:for(unsigned c:{0u,1u,6u})measure(c,false,samples[c]);break;
        case 2:for(unsigned c:{2u,3u,4u,5u})measure(c,false,samples[c]);break;
        case 3:measure(7,false,samples[7]);break;
        }
        std::cout<<"BQ_END LIVE_STORE\n";std::cout.flush();need(bool(std::cout),"complete receipt");std::_Exit(0);
    }catch(const std::exception& e){std::cerr<<"BQ_ERROR "<<e.what()<<'\n';return 2;}
}
