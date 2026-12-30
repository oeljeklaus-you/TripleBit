// Original WRI versus compact WRI resident-only public SELECT helper. Compile-only; distinct cursor-state question.
#include <triplebit.hpp>
#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>

#ifdef TRIPLEBIT_PRIVATE_WAH_RUN_INTERSECTION_COUNTERS
#error Timing helper must be nohook
#endif
namespace {
using Store=triplebit::Store;
using Query=triplebit::Query;
using Rows=std::vector<std::string>;
using Lex=std::array<std::string,3>;
constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
constexpr unsigned warmups=32;
struct Case {unsigned id,samples;};
constexpr std::array<Case,6> group0{{{1,4096},{2,8192},{3,8192},{4,4096},{5,4096},{10,8192}}};
constexpr std::array<Case,3> group1{{{6,32768},{12,49152},{23,32768}}};
constexpr std::array<Case,1> group2{{{7,172032}}};
constexpr std::array<Case,1> group3{{{17,126976}}};
constexpr std::array<Case,1> group4{{{18,126976}}};
constexpr std::array<Case,3> group5{{{19,32768},{20,32768},{22,49152}}};
constexpr std::array<Case,1> group6{{{21,172032}}};
struct Bundle {const Case* cases;unsigned count,width;};
constexpr std::array<Bundle,7> bundles{{
    {group0.data(),static_cast<unsigned>(group0.size()),4},
    {group1.data(),static_cast<unsigned>(group1.size()),4},
    {group2.data(),static_cast<unsigned>(group2.size()),3},
    {group3.data(),static_cast<unsigned>(group3.size()),4},
    {group4.data(),static_cast<unsigned>(group4.size()),4},
    {group5.data(),static_cast<unsigned>(group5.size()),4},
    {group6.data(),static_cast<unsigned>(group6.size()),3}}};
constexpr unsigned frame_bytes=88;
constexpr unsigned total(const Bundle& b){unsigned n=0;for(unsigned i=0;i<b.count;++i)n+=b.cases[i].samples;return n;}
constexpr unsigned wire(const Bundle& b){return 24+b.count*frame_bytes+total(b)*2*b.width+16;}
constexpr bool bounded(){for(const auto& b:bundles)if(wire(b)+sizeof(ready)-1>=1024*1024)return false;return true;}
static_assert(bounded());
static_assert(wire(bundles[0])+sizeof(ready)-1==295501);
static_assert(wire(bundles[1])+sizeof(ready)-1==917829);
static_assert(wire(bundles[2])+sizeof(ready)-1==1032341);
static_assert(wire(bundles[3])+sizeof(ready)-1==1015957);
static_assert(wire(bundles[4])+sizeof(ready)-1==1015957);
static_assert(wire(bundles[5])+sizeof(ready)-1==917829);
static_assert(wire(bundles[6])+sizeof(ready)-1==1032341);
void need(bool v,const char* why){if(!v)throw std::runtime_error(why);}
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
void integer(std::vector<unsigned char>& out,std::uint64_t n,unsigned width){
    need(width>=3&&width<=8,"fixed wire width");
    if(width<8)need(n<(std::uint64_t{1}<<(8*width)),"integer wire overflow");
    for(unsigned i=0;i<width;++i)out.push_back(static_cast<unsigned char>(n>>(8*i)));
}
void tag(std::vector<unsigned char>& out,const char* s){out.insert(out.end(),s,s+8);}
std::string term(std::string_view x){return "<urn:wri-bench:"+std::string(x)+">";}
std::string pred(unsigned i){
    auto s=std::to_string(i);need(s.size()<=5,"predicate width");
    return term("p"+std::string(5-s.size(),'0')+s);
}
struct Fixture {std::string data,sql;Rows want;};
struct Builder {
    std::set<Lex> rows;
    std::string data;
    void add(const std::string& s,const std::string& p,const std::string& o){
        rows.insert({s,p,o});data+=s+" "+p+" "+o+" .\n";
    }
};
Fixture fixture(unsigned c){
    Builder b;const auto subject=term("s"),object=term("o"),extra_s=term("extra-s"),extra_o=term("extra-o");
    if(c!=22&&c!=23)for(unsigned i=0;i<16384;++i)b.add(term("seed-s"),pred(i),term("seed-o"));
    if(c==0||c==1||c==3||c==4||c==5||c==9||c==10){
        for(unsigned i=7;i<2048;++i){
            const bool direct=c==1||c==9||(c==10&&i==2047)||(c!=3&&c!=10&&i%11!=0);
            if(direct)b.add(subject,pred(i),object);
            else{b.add(subject,pred(i),extra_o);b.add(extra_s,pred(i),object);}
            if(i%3==0)b.add(subject,pred(i),term("degree-o"));
            if(i%3==1)b.add(term("degree-s"),pred(i),object);
        }
        if(c!=3&&c!=10)b.add(subject,pred(7),object); // duplicate lexical input
    }else if(c==2){
        for(unsigned i=5000;i<6500;++i){
            if(i<6000)b.add(subject,pred(i),i>=5500?object:extra_o);
            if(i>=6000)b.add(extra_s,pred(i),object);
        }
    }else if(c==6){
        for(unsigned i=3000;i<5000;++i){
            if(i%2==0)b.add(subject,pred(i),extra_o);else b.add(extra_s,pred(i),object);
        }
    }else if(c==7){
        for(unsigned i=9000;i<9500;++i)b.add(subject,pred(i),extra_o);
        for(unsigned i=12000;i<12500;++i)b.add(subject,pred(i),extra_o);
        for(unsigned i=10200;i<10700;++i)b.add(extra_s,pred(i),object);
        for(unsigned i=13500;i<14000;++i)b.add(extra_s,pred(i),object);
    }else if(c==8){
        for(unsigned i=9000;i<10000;++i)b.add(subject,pred(i),extra_o);
        for(unsigned i=12000;i<13000;++i)b.add(extra_s,pred(i),object);
    }else if(c==11||c==15||c==16){
        for(unsigned i=7000;i<7008;++i)b.add(subject,pred(i),object);
    }else if(c==12){
        for(unsigned i=0;i<16;++i)b.add(subject,pred(i*500+7),object);
    }else if(c==13){
        for(unsigned i=0;i<8;++i)b.add(subject,pred(i*2000+7),object);
    }else if(c==14){
        for(unsigned i=7;i<7168;++i)b.add(extra_s,pred(i),object);
        for(unsigned i=7000;i<7008;++i)b.add(subject,pred(i),object);
    }else if(c>=17&&c<=20){
        const unsigned n=c<=18?8U:128U;
        for(unsigned i=0;i<n;++i){
            b.add(subject,pred(7000+i),object);
            if(i%4==0){b.add(subject,pred(7000+i),extra_o);b.add(extra_s,pred(7000+i),object);}
        }
    }else if(c==21){
        b.add(subject,pred(7000),object); // known subject and known other predicate, absent pair
    }else if(c==22){
        for(unsigned i=0;i<32;++i)b.add(term("k"+std::to_string(i)),pred(7000+i%4),term("v"+std::to_string(i)));
    }else if(c==23){
        for(unsigned i=0;i<32;++i)b.add(subject,pred(7000),term("v"+std::to_string(i)));
    }else throw std::logic_error("unknown fixture");
    Fixture f;
    f.data=std::move(b.data);
    if(c==4||c==16||c==17||c==19){
        f.sql="SELECT ?p { "+subject+" ?p ?o . }";
        for(const auto& t:b.rows)if(t[0]==subject)f.want.push_back(t[1]);
    }else if(c==5||c==18||c==20){
        f.sql="SELECT ?p { ?s ?p "+object+" . }";
        for(const auto& t:b.rows)if(t[2]==object)f.want.push_back(t[1]);
    }else if(c==15||c==21||c==23){
        const auto fixed=pred(c==21?7001:7000);
        f.sql="SELECT ?o { "+subject+" "+fixed+" ?o . }";
        for(const auto& t:b.rows)if(t[0]==subject&&t[1]==fixed)f.want.push_back(t[2]);
    }else if(c==22){
        f.sql="SELECT ?p { ?s ?p ?o . }";
        for(const auto& t:b.rows)f.want.push_back(t[1]);
    }else{
        f.sql="SELECT ?p { "+subject+" ?p "+object+" . }";
        for(const auto& t:b.rows)if(t[0]==subject&&t[2]==object)f.want.push_back(t[1]);
    }
    std::sort(f.want.begin(),f.want.end());
    if(c==9||c==10){
        need(!f.want.empty(),"LIMIT fixture nonempty");
        f.sql+=" LIMIT 1";f.want.resize(1); // zero-padded predicate order equals first seeded ID
    }
    return f;
}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
std::uint64_t hash(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    const auto add=[&](unsigned char c){h^=c;h*=1099511628211ULL;};
    for(const auto& row:rows){for(unsigned char ch:row)add(ch);add(0);}
    return h;
}
void verify(Rows& rows,const Rows& expected){std::sort(rows.begin(),rows.end());need(rows==expected,"complete exact lexical bag");}
struct Sample {std::uint32_t api=0,wall=0;};
struct Frame {
    std::uint32_t count=0,strategy=0;
    std::uint64_t bag_hash=0,opens=0,rows=0,chunks=0,bytes=0,api_sum=0,wall_sum=0,class_wall=0;
    std::vector<Sample> samples;
};
Frame run_class(Case c,unsigned width){
    auto f=fixture(c.id);
    auto store=[&]{std::istringstream in(f.data);return Store::build(in);}();
    std::string{}.swap(f.data); // no retained lexical input buffer during timing
    const auto query=parse(f.sql);
    Frame frame;frame.count=static_cast<std::uint32_t>(f.want.size());frame.bag_hash=hash(f.want);
    Rows observed;
    auto profile=store.profile(query,[&](const Store::Row& row){need(row.size()==1,"one projected term");observed.emplace_back(row[0]);});
    verify(observed,f.want);
    need(profile.actual_strategy==triplebit::QueryPlan::Strategy::SerialScan&&profile.patterns.size()==1&&profile.output_rows==frame.count,"natural one-pattern resident SerialScan");
    frame.strategy=static_cast<std::uint32_t>(profile.actual_strategy);
    const auto& scan=profile.patterns.front().probe;
    frame.opens=scan.opens;frame.rows=scan.rows;frame.chunks=scan.chunks;frame.bytes=scan.decoded_bytes;
    need(frame.opens==1&&frame.rows==frame.count,"exact profile scan output");
    Rows{}.swap(observed);
    for(unsigned w=0;w<warmups;++w){
        Rows got;store.select(query,[&](const Store::Row& row){need(row.size()==1,"one projected term");got.emplace_back(row[0]);});verify(got,f.want);
    }
    frame.samples.resize(c.samples);
    using clock=std::chrono::steady_clock;
    const auto class_start=clock::now();
    const std::uint64_t maximum=width==3?0xFFFFFFU:std::numeric_limits<std::uint32_t>::max();
    for(unsigned i=0;i<c.samples;++i){
        const auto wall_start=clock::now();
        std::int64_t api=0;
        {
            Rows got;
            const auto api_start=clock::now();
            // Actual public SELECT + owned lexical materialization is timed.
            store.select(query,[&](const Store::Row& row){need(row.size()==1,"one projected term");got.emplace_back(row[0]);});
            const auto api_end=clock::now();
            api=std::chrono::duration_cast<std::chrono::nanoseconds>(api_end-api_start).count();
            verify(got,f.want); // exact lexical bag outside API interval, within per-call wall
        } // row/string destruction also within per-call wall
        const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(clock::now()-wall_start).count();
        need(api>0&&wall>=api&&static_cast<std::uint64_t>(wall)<=maximum,"complete arm untruncated durations");
        frame.samples[i]={static_cast<std::uint32_t>(api),static_cast<std::uint32_t>(wall)};
        frame.api_sum+=frame.samples[i].api;frame.wall_sum+=frame.samples[i].wall;
    }
    const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(clock::now()-class_start).count();
    need(elapsed>0&&static_cast<std::uint64_t>(elapsed)>=frame.wall_sum&&frame.wall_sum>=frame.api_sum,"exact nonoverlapping class wall");
    frame.class_wall=static_cast<std::uint64_t>(elapsed);return frame;
}
}
int main(int argc,char** argv){
    if(!barrier())return 2;
    try{
        need(argc==2&&argv[1][0]>='0'&&argv[1][0]<='6'&&argv[1][1]=='\0',"one exact bundle argument");
        const auto index=static_cast<unsigned>(argv[1][0]-'0');const auto b=bundles[index];
        using clock=std::chrono::steady_clock;
        const auto start=clock::now();
        std::vector<Frame> frames;frames.reserve(b.count);
        for(unsigned i=0;i<b.count;++i)frames.push_back(run_class(b.cases[i],b.width));
        const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(clock::now()-start).count();
        need(elapsed>0&&elapsed<180000000000LL,"positive bounded total wall");
        std::vector<unsigned char> out;out.reserve(wire(b));
        tag(out,"WRICMP2\n");integer(out,index,4);integer(out,b.count,4);integer(out,total(b),4);integer(out,b.width,4);
        for(unsigned i=0;i<b.count;++i){
            const auto c=b.cases[i];const auto& f=frames[i];
            integer(out,c.id,4);integer(out,c.samples,4);integer(out,warmups,4);integer(out,f.count,4);integer(out,f.strategy,4);integer(out,b.width,4);
            for(auto value:{f.bag_hash,f.opens,f.rows,f.chunks,f.bytes,f.api_sum,f.wall_sum,f.class_wall})integer(out,value,8);
            for(auto sample:f.samples){integer(out,sample.api,b.width);integer(out,sample.wall,b.width);}
        }
        tag(out,"WRICEND\n");integer(out,static_cast<std::uint64_t>(elapsed),8);
        need(out.size()==wire(b),"exact fixed wire size");
        return send(out)?0:2;
    }catch(const std::exception&){return 2;}
}
