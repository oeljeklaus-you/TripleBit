#include <triplebit.hpp>
#include <algorithm>
#include <map>
#include <tuple>
#include <compare>
#include <chrono>
#include <functional>
#include <array>
#include <limits>
#include <memory>
#include <new>
#include <string>
#include <utility>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <streambuf>
#include <string_view>
#include <vector>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
namespace {
constexpr int input_fd=198;
constexpr std::size_t payload_bytes=20343535,chunk_bytes=65536,expected_lf=82424;
constexpr char ready[]="TB_DB_CORPUS_READY_V1\n";
constexpr char digest_complete[]="TB_DB_CORPUS_DIGEST_COMPLETE_V1\n";
constexpr char closed[]="TB_DB_CORPUS_CLOSED_V1\n";
constexpr char done[]="TB_RIVERBENCH_TYPED_CORRECTNESS_PASS_V1 count=82424\n";
constexpr std::array<std::uint8_t,32> expected={0xc5,0x9c,0xdd,0x42,0x7a,0x86,0x9a,0xd4,0x70,0x8e,0xd0,0x69,0x21,0x4b,0x75,0xd6,0x28,0x5a,0xd3,0x9d,0xb9,0x76,0x99,0x46,0x26,0xa1,0xfa,0xb1,0xf1,0x54,0xaa,0xd7};
constexpr std::array<std::uint32_t,8> initial={0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};
// Standard SHA-256 FIPS 180-4 round constants. Fixed arithmetic, no external provider.
constexpr std::array<std::uint32_t,64> K={
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
    0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
    0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
    0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
    0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u};
constexpr std::uint32_t rr(std::uint32_t v,unsigned n) noexcept {return (v>>n)|(v<<(32u-n));}
class Sha256 {
    std::array<std::uint32_t,8> h_=initial;
    std::array<std::uint8_t,64> block_{};
    std::size_t used_=0;
    std::uint64_t total_=0;
    std::uint64_t limit_;
    void transform() noexcept {
        std::array<std::uint32_t,64> w{};
        for(std::size_t i=0;i<16;++i) {
            const auto j=4*i;
            w[i]=(std::uint32_t(block_[j])<<24)|(std::uint32_t(block_[j+1])<<16)|
                 (std::uint32_t(block_[j+2])<<8)|std::uint32_t(block_[j+3]);
        }
        for(std::size_t i=16;i<64;++i) {
            const auto x=w[i-15],y=w[i-2];
            const auto s0=rr(x,7)^rr(x,18)^(x>>3);
            const auto s1=rr(y,17)^rr(y,19)^(y>>10);
            w[i]=w[i-16]+s0+w[i-7]+s1;
        }
        auto a=h_[0],b=h_[1],c=h_[2],d=h_[3],e=h_[4],f=h_[5],g=h_[6],h=h_[7];
        for(std::size_t i=0;i<64;++i) {
            const auto t1=h+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^((~e)&g))+K[i]+w[i];
            const auto t2=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c));
            h=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;
        }
        h_[0]+=a;h_[1]+=b;h_[2]+=c;h_[3]+=d;h_[4]+=e;h_[5]+=f;h_[6]+=g;h_[7]+=h;
    }
public:
    explicit Sha256(std::uint64_t limit=payload_bytes) noexcept :limit_(limit) {}
    bool update(const std::uint8_t* input,std::size_t n) noexcept {
        if(n>limit_-total_)return false;
        total_+=n;
        while(n) {
            const auto room=block_.size()-used_;
            const auto take=n<room?n:room;
            std::memcpy(block_.data()+used_,input,take);
            used_+=take;input+=take;n-=take;
            if(used_==block_.size()){transform();used_=0;}
        }
        return true;
    }
    std::array<std::uint8_t,32> finish() noexcept {
        // Fixed admitted bounds are at most 32 MiB, so bit length cannot overflow uint64.
        const auto bits=total_*8u;
        block_[used_++]=0x80u;
        if(used_>56) {
            while(used_<64)block_[used_++]=0;
            transform();used_=0;
        }
        while(used_<56)block_[used_++]=0;
        for(unsigned i=0;i<8;++i)block_[56+i]=static_cast<std::uint8_t>(bits>>(56u-8u*i));
        transform();
        std::array<std::uint8_t,32> result{};
        for(std::size_t i=0;i<8;++i)
            for(unsigned j=0;j<4;++j)result[4*i+j]=static_cast<std::uint8_t>(h_[i]>>(24u-8u*j));
        return result;
    }
    bool exact_finish() noexcept {return total_==payload_bytes && finish()==expected;}
};
ssize_t rd(int fd,void* p,std::size_t n) noexcept {
    ssize_t got; do {got=::read(fd,p,n);} while(got<0 && errno==EINTR);
    return got;
}
template <std::size_t N> bool frame(const char (&s)[N]) noexcept {
    ssize_t n; do {n=::write(STDOUT_FILENO,s,N-1);} while(n<0 && errno==EINTR);
    return n==static_cast<ssize_t>(N-1);
}
bool fixed_input() noexcept {
    struct stat st{};
    const int flags=::fcntl(input_fd,F_GETFL),fdflags=::fcntl(input_fd,F_GETFD),seals=::fcntl(input_fd,F_GET_SEALS);
    constexpr int required=F_SEAL_SEAL|F_SEAL_SHRINK|F_SEAL_GROW|F_SEAL_WRITE|0x20;
    // Linux LP64 kernel O_LARGEFILE may appear as 0x8000 despite libc macro 0.
    return ::fstat(input_fd,&st)==0 && S_ISREG(st.st_mode) && st.st_size==static_cast<off_t>(payload_bytes) &&
        (st.st_mode&07777)==0400 && (flags==O_RDONLY || flags==(O_RDONLY|0x8000)) &&
        fdflags==0 && seals==required && ::lseek(input_fd,0,SEEK_CUR)==0;
}
bool exact_read(char* retained) noexcept {
    if(retained==nullptr)return false;
    Sha256 sha;
    std::size_t total=0,lf=0;
    std::uint8_t last=0;
    while(total<payload_bytes) {
        const auto remaining=payload_bytes-total;
        const auto request=remaining<chunk_bytes?remaining:chunk_bytes;
        auto* chunk=reinterpret_cast<std::uint8_t*>(retained+total);
        const auto got=rd(input_fd,chunk,request);
        if(got<=0 || static_cast<std::size_t>(got)>request)return false;
        const auto n=static_cast<std::size_t>(got);
        if(!sha.update(chunk,n))return false;
        for(std::size_t i=0;i<n;++i)if(chunk[i]=='\n')++lf;
        if(lf>expected_lf)return false;
        last=chunk[n-1];total+=n;
    }
    std::uint8_t extra=0;
    if(rd(input_fd,&extra,1)!=0 || total!=payload_bytes || lf!=expected_lf || last!='\n' || !sha.exact_finish())return false;
    return ::lseek(input_fd,0,SEEK_CUR)==static_cast<off_t>(payload_bytes);
}
bool exact_close() noexcept {
    // Close is never retried. Both size/hash and descriptor deletion are mandatory.
    if(::close(input_fd)!=0)return false;
    errno=0;
    return ::fcntl(input_fd,F_GETFD)==-1 && errno==EBADF;
}

using Cell=std::string_view;
void need(bool x){if(!x)throw std::runtime_error("fixed typed correctness rejection");}
bool utf8(Cell x){
    const auto* s=reinterpret_cast<const unsigned char*>(x.data());std::size_t i=0;
    while(i<x.size()){
        const auto b=s[i++];if(b<128)continue;
        unsigned n=0,code=0,min=0;
        if(b>=0xc2&&b<=0xdf){n=1;code=b&31u;min=0x80;}
        else if(b>=0xe0&&b<=0xef){n=2;code=b&15u;min=0x800;}
        else if(b>=0xf0&&b<=0xf4){n=3;code=b&7u;min=0x10000;}
        else return false;
        if(n>x.size()-i)return false;
        while(n--){const auto z=s[i++];if((z&0xc0)!=0x80)return false;code=(code<<6)|(z&63u);}
        if(code<min||code>0x10ffff||(code>=0xd800&&code<=0xdfff))return false;
    }
    return true;
}
bool alpha(unsigned char c){return (c>='A'&&c<='Z')||(c>='a'&&c<='z');}
bool iri(Cell x){
    if(x.size()<4||x.front()!='<'||x.back()!='>'||!alpha(x[1]))return false;
    auto body=x.substr(1,x.size()-2);auto colon=body.find(':');
    if(colon==Cell::npos||colon==0)return false;
    for(std::size_t i=0;i<colon;++i){const auto c=static_cast<unsigned char>(body[i]);if(!(alpha(c)||(i&&((c>='0'&&c<='9')||c=='+'||c=='-'||c=='.'))))return false;}
    for(const unsigned char c:body)if(c<=32||c==127||Cell("<>\"{}|^\x60\\").find(static_cast<char>(c))!=Cell::npos)return false;
    return true;
}

constexpr Cell xs="http://www.w3.org/2001/XMLSchema#string";
struct Term {
    char kind='?';std::string value,datatype;
    auto operator<=>(const Term&) const=default;
};
using Row=std::array<Term,3>;
Term I(Cell x){return {'I',std::string(x),{}};}
void append_scalar(std::string& s,unsigned n){
    need(n<=0x10ffff&&!(n>=0xd800&&n<=0xdfff));
    if(n<0x80)s+=static_cast<char>(n);
    else if(n<0x800){s+=static_cast<char>(0xc0|(n>>6));s+=static_cast<char>(0x80|(n&63));}
    else if(n<0x10000){s+=static_cast<char>(0xe0|(n>>12));s+=static_cast<char>(0x80|((n>>6)&63));s+=static_cast<char>(0x80|(n&63));}
    else{s+=static_cast<char>(0xf0|(n>>18));s+=static_cast<char>(0x80|((n>>12)&63));s+=static_cast<char>(0x80|((n>>6)&63));s+=static_cast<char>(0x80|(n&63));}
}
unsigned hex_digit(unsigned char c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;need(false);return 0;}
std::string read_token(Cell& in,bool is_iri){
    const char end=is_iri?'>':'"';
    need(!in.empty()&&in.front()==(is_iri?'<':'"'));in.remove_prefix(1);
    std::string out;
    while(!in.empty()){
        const char c=in.front();in.remove_prefix(1);
        if(c==end){need(utf8(out));return out;}
        if(c=='\\'){
            need(!in.empty());const char k=in.front();in.remove_prefix(1);
            if(k=='u'||k=='U'){
                const unsigned w=k=='u'?4:8;need(in.size()>=w);unsigned n=0;
                for(unsigned i=0;i<w;++i)n=(n<<4)|hex_digit(static_cast<unsigned char>(in[i]));
                in.remove_prefix(w);append_scalar(out,n);
            }else{
                need(!is_iri);switch(k){case 't':out+='\t';break;case 'b':out+='\b';break;case 'n':out+='\n';break;case 'r':out+='\r';break;case 'f':out+='\f';break;case '"':out+='"';break;case '\'':out+='\'';break;case '\\':out+='\\';break;default:need(false);}
            }
        }else{
            const auto b=static_cast<unsigned char>(c);need(b>=32);
            if(is_iri)need(b>32&&b!=127&&Cell("<>\"{}|^\x60").find(c)==Cell::npos);
            out+=c;
        }
    }
    need(false);return {};
}
std::string read_iri(Cell& s){
    auto v=read_token(s,true);
    need(iri("<"+v+">")&&v.find(':')+1<v.size());
    for(std::size_t i=0;i<v.size();++i)if(v[i]=='%'){need(i+2<v.size());(void)hex_digit(v[i+1]);(void)hex_digit(v[i+2]);}
    return v;
}
Term term(Cell& s,bool iri_only=false){
    need(!s.empty());
    if(s.front()=='<')return {'I',read_iri(s),{}};
    need(!iri_only);auto v=read_token(s,false);std::string datatype(xs);
    if(s.starts_with("^^")){s.remove_prefix(2);datatype=read_iri(s);}
    return {'L',std::move(v),std::move(datatype)};
}
Term normalize(Cell s,bool iri_only=false){auto t=term(s,iri_only);need(s.empty());return t;}
void ws(Cell& x,bool required){auto n=x.size();while(!x.empty()&&(x.front()==' '||x.front()=='\t'))x.remove_prefix(1);need(!required||x.size()<n);}
Row input_row(Cell x){
    ws(x,false);auto s=term(x,true);ws(x,true);auto p=term(x,true);ws(x,true);auto o=term(x);
    ws(x,false);need(!x.empty()&&x.front()=='.');x.remove_prefix(1);ws(x,false);
    need(x.empty()||x.front()=='#');return {std::move(s),std::move(p),std::move(o)};
}
std::string json(Cell s){
    std::string out="\"";constexpr char h[]="0123456789abcdef";
    for(unsigned char c:s){switch(c){case '"':out+="\\\"";break;case '\\':out+="\\\\";break;case '\b':out+="\\b";break;case '\f':out+="\\f";break;case '\n':out+="\\n";break;case '\r':out+="\\r";break;case '\t':out+="\\t";break;default:if(c<32){out+="\\u00";out+=h[c>>4];out+=h[c&15];}else out+=static_cast<char>(c);}}
    out+='"';return out;
}
std::string term_json(const Term& t){return "["+json(std::string(1,t.kind))+","+json(t.value)+","+json(t.datatype)+"]";}
std::string graph_json(const Row& r){return "["+json(r[0].value)+","+json(r[1].value)+","+json(std::string(1,r[2].kind))+","+json(r[2].value)+","+json(r[2].datatype)+"]\n";}
std::string bag_json(const Row& r,std::size_t width){std::string s="[";for(std::size_t i=0;i<width;++i){if(i)s+=',';s+=term_json(r[i]);}return s+"]\n";}
void update(Sha256& h,Cell s){need(h.update(reinterpret_cast<const std::uint8_t*>(s.data()),s.size()));}
std::string hex_digest(Sha256& h){std::string out;constexpr char d[]="0123456789abcdef";for(auto x:h.finish()){out+=d[x>>4];out+=d[x&15];}return out;}
constexpr std::size_t graph_rows=82424,wire_cap=1024*1024-4096;
std::vector<Row> independent_graph(Cell raw){
    need(raw.size()==payload_bytes&&utf8(raw)&&raw.back()=='\n');
    std::vector<Row> g;g.reserve(graph_rows);Sha256 ordered(32u*1024u*1024u);
    while(!raw.empty()){auto p=raw.find('\n');need(p!=Cell::npos&&p>0&&p<=311&&g.size()<graph_rows);auto line=raw.substr(0,p);need(line.find('\r')==Cell::npos&&line.find('\0')==Cell::npos);raw.remove_prefix(p+1);auto r=input_row(line);update(ordered,graph_json(r));g.push_back(std::move(r));}
    need(g.size()==graph_rows&&hex_digest(ordered)=="5a62421d22142e6c6c23d029cffc6adf96740f05c000ec26e52fcf678ba2d7b9");
    std::sort(g.begin(),g.end());need(std::adjacent_find(g.begin(),g.end())==g.end());
    Sha256 digest(32u*1024u*1024u);for(const auto& r:g)update(digest,graph_json(r));
    need(hex_digest(digest)=="b118486b0e7ead0132b70a2359787c435af6f51b8d80b9ab47dcf2845a8ad177");
    return g;
}
constexpr Cell TYPE="http://www.w3.org/1999/02/22-rdf-syntax-ns#type";
constexpr Cell OBS="http://purl.org/linked-data/cube#Observation";
constexpr Cell DS="http://purl.org/linked-data/cube#dataSet";
constexpr Cell DATASET="http://semantic.digital-agenda-data.eu/dataset/digital-agenda-scoreboard-key-indicators";
constexpr Cell AREA="http://semantic.digital-agenda-data.eu/def/property/ref-area";
constexpr Cell TIME="http://semantic.digital-agenda-data.eu/def/property/time-period";
constexpr Cell NOTE="http://semantic.digital-agenda-data.eu/def/property/note";
constexpr Cell ANCHOR="http://semantic.digital-agenda-data.eu/data/digital-agenda-scoreboard-key-indicators/2011/at/bb_fttpcov//2011";
using Ref=std::array<const Term*,3>;
using Bag=std::vector<Ref>;
struct Case{Cell text;std::array<Cell,3> projection;std::size_t width;};
constexpr std::array<Case,6> cases={{
    {"SELECT ?s ?p ?o WHERE { ?s ?p ?o . }",{"s","p","o"},3},
    {"SELECT ?s WHERE { ?s <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://purl.org/linked-data/cube#Observation> . }",{"s","",""},1},
    {"SELECT ?s ?area ?time WHERE { ?s <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://purl.org/linked-data/cube#Observation> . ?s <http://purl.org/linked-data/cube#dataSet> <http://semantic.digital-agenda-data.eu/dataset/digital-agenda-scoreboard-key-indicators> . ?s <http://semantic.digital-agenda-data.eu/def/property/ref-area> ?area . ?s <http://semantic.digital-agenda-data.eu/def/property/time-period> ?time . }",{"s","area","time"},3},
    {"SELECT ?p ?v WHERE { <http://semantic.digital-agenda-data.eu/data/digital-agenda-scoreboard-key-indicators/2011/at/bb_fttpcov//2011> ?p ?v . }",{"p","v",""},2},
    {"SELECT ?t ?area WHERE { <http://semantic.digital-agenda-data.eu/data/digital-agenda-scoreboard-key-indicators/2011/at/bb_fttpcov//2011> <http://semantic.digital-agenda-data.eu/def/property/ref-area> ?area . ?t <http://semantic.digital-agenda-data.eu/def/property/ref-area> ?area . }",{"t","area",""},2},
    {"SELECT ?s ?v WHERE { ?s <http://semantic.digital-agenda-data.eu/def/property/note> ?v . }",{"s","v",""},2},
}};
bool equal_iri(const Term& t,Cell v){return t.kind=='I'&&t.value==v;}
int cmp(const Term& a,const Term& b){return a<b?-1:b<a?1:0;}
bool less_ref(const Ref& a,const Ref& b,std::size_t w){for(std::size_t i=0;i<w;++i){const int c=cmp(*a[i],*b[i]);if(c)return c<0;}return false;}
bool less_row(const Ref& a,const Row& b,std::size_t w){for(std::size_t i=0;i<w;++i){const int c=cmp(*a[i],b[i]);if(c)return c<0;}return false;}
bool same_ref(const Ref& a,const Row& b,std::size_t w){for(std::size_t i=0;i<w;++i)if(*a[i]!=b[i])return false;return true;}
std::array<Bag,6> reference_bags(const std::vector<Row>& g){
    std::array<Bag,6> bags;std::size_t remaining=(wire_cap-10-6*38)/4;
    auto add=[&](std::size_t k,Ref r){need(remaining>0);--remaining;bags[k].push_back(r);};
    std::vector<const Term*> anchor_areas;
    for(const auto& r:g){
        add(0,{&r[0],&r[1],&r[2]});
        if(equal_iri(r[1],TYPE)&&equal_iri(r[2],OBS))add(1,{&r[0],nullptr,nullptr});
        if(equal_iri(r[0],ANCHOR)){add(3,{&r[1],&r[2],nullptr});if(equal_iri(r[1],AREA))anchor_areas.push_back(&r[2]);}
        if(equal_iri(r[1],NOTE))add(5,{&r[0],&r[2],nullptr});
    }
    for(std::size_t start=0;start<g.size();){
        std::size_t end=start+1;while(end<g.size()&&g[end][0]==g[start][0])++end;
        bool typ=false,ds=false;std::vector<const Term*> areas,times;
        for(std::size_t i=start;i<end;++i){const auto& r=g[i];
            if(equal_iri(r[1],TYPE)&&equal_iri(r[2],OBS))typ=true;
            if(equal_iri(r[1],DS)&&equal_iri(r[2],DATASET))ds=true;
            if(equal_iri(r[1],AREA))areas.push_back(&r[2]);
            if(equal_iri(r[1],TIME))times.push_back(&r[2]);
        }
        if(typ&&ds)for(auto a:areas)for(auto t:times)add(2,{&g[start][0],a,t});
        start=end;
    }
    for(const auto* a:anchor_areas)for(const auto& r:g)if(equal_iri(r[1],AREA)&&r[2]==*a)add(4,{&r[0],a,nullptr});
    for(std::size_t i=0;i<bags.size();++i){auto w=cases[i].width;auto& bag=bags[i];std::sort(bag.begin(),bag.end(),[w](const auto& a,const auto& b){return less_ref(a,b,w);});}
    need(bags[0].size()==graph_rows&&!bags[1].empty()&&!bags[2].empty()&&!bags[3].empty()&&!bags[4].empty());return bags;
}
triplebit::Query parse_fixed(const Case& c){
    std::istringstream input{std::string(c.text)};auto q=triplebit::parse_query(input);
    need(q.form==triplebit::Query::Form::Select&&q.projection.size()==c.width&&!q.distinct&&!q.limit&&q.offset==0&&q.order.empty()&&!q.has_dataset_clause());
    for(std::size_t i=0;i<c.width;++i)need(q.projection[i]==c.projection[i]);return q;
}
void put(std::vector<std::uint8_t>& out,std::uint64_t v,unsigned bytes){
    need((bytes==2||bytes==4)&&v<(std::uint64_t{1}<<(8*bytes))&&bytes<=wire_cap-out.size());for(unsigned i=0;i<bytes;++i)out.push_back(static_cast<std::uint8_t>(v>>(8*i)));
}
void match_bag(const triplebit::Store& store,const Case& c,const Bag& expected,std::size_t id,std::vector<std::uint8_t>& out){
    const auto w=c.width,n=expected.size();auto q=parse_fixed(c);need(q.aggregates.empty());
    Sha256 digest(32u*1024u*1024u);for(const auto& ref:expected){Row row{};for(std::size_t j=0;j<w;++j)row[j]=*ref[j];update(digest,bag_json(row,w));}
    put(out,id,2);put(out,n,4);need(32<=wire_cap-out.size());for(auto b:digest.finish())out.push_back(b);
    std::vector<std::uint8_t> seen((n+7)/8);std::size_t matched=0;
    store.select(q,[&](const triplebit::Store::Row& raw){
        need(raw.size()==w&&matched<n);Row row{};for(std::size_t j=0;j<w;++j)row[j]=normalize(raw[j],id==0&&j<2);
        auto hit=std::lower_bound(expected.begin(),expected.end(),row,[w](const auto& a,const auto& b){return less_row(a,b,w);});
        while(hit!=expected.end()&&same_ref(*hit,row,w)){auto o=static_cast<std::size_t>(hit-expected.begin());if(!(seen[o/8]&(1u<<(o%8))))break;++hit;}
        need(hit!=expected.end()&&same_ref(*hit,row,w));auto o=static_cast<std::size_t>(hit-expected.begin());seen[o/8]|=static_cast<std::uint8_t>(1u<<(o%8));++matched;put(out,o,4);
    });
    need(matched==n);for(std::size_t i=0;i<n;++i)need(seen[i/8]&(1u<<(i%8)));
}
class MemoryInput final:public std::streambuf{public:explicit MemoryInput(char* b,std::size_t n){setg(b,b,b+n);}bool exhausted()const noexcept{return gptr()==egptr();}};
bool write_all(const std::vector<std::uint8_t>& bytes) noexcept{
    std::size_t off=0;while(off<bytes.size()){auto req=std::min(chunk_bytes,bytes.size()-off);ssize_t n;do{n=::write(STDOUT_FILENO,bytes.data()+off,req);}while(n<0&&errno==EINTR);if(n<=0||static_cast<std::size_t>(n)>req)return false;off+=static_cast<std::size_t>(n);}return true;
}

// Frozen historical comparator: one immutable parsed Query per class; no
// parser timing, plan forcing, retiming, candidate tuning, or data access.
// Each captured lexical occurrence is copied under the original bounded scope.
constexpr std::array<std::size_t,6> timed_rows={82424,9993,9993,9,2880,2722};
constexpr std::array<std::size_t,6> warmup_calls={4,16,16,256,16,16};
constexpr std::array<std::size_t,6> timed_calls={16,64,64,32768,128,128};
constexpr std::size_t capture_cap=32u*1024u*1024u;
constexpr std::size_t timed_total=33168,warmup_total=324,timed_row_total=3609856,warmup_row_total=741408;
constexpr std::size_t timing_header_bytes=10, timing_class_header_bytes=2+4*3+8*2+32*2;
constexpr std::size_t timing_wire_bytes=timing_header_bytes+6*timing_class_header_bytes+8*timed_total;
constexpr char timing_done[]="TB_RIVERBENCH_TYPED_TIMING_COMPLETE_V1\n";
static_assert(timing_wire_bytes+432526+sizeof(timing_done)-1<=1024*1024);
static_assert(std::chrono::steady_clock::is_steady);
using Clock=std::chrono::steady_clock;
using U64=std::uint64_t;
void add_checked(U64& a,U64 b){need(b<=std::numeric_limits<U64>::max()-a);a+=b;}
U64 ns(Clock::time_point a,Clock::time_point b){
    auto v=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();need(v>0);return static_cast<U64>(v);
}
struct LexSpan{std::uint32_t offset=0,length=0;};
using LexRow=std::array<LexSpan,3>;
static_assert(sizeof(LexSpan)==8 && sizeof(LexRow)==24);
// Deterministic allocation derived only from the exact common typed bag.
// A lexical representation can use a ten-byte \\Uxxxxxxxx escape per
// decoded byte, plus delimiters; cap remains 32MiB without role tuning.
std::size_t capture_capacity(const Bag& bag,std::size_t width){
    std::size_t cap=0;
    for(const auto& r:bag)for(std::size_t j=0;j<width;++j){
        const auto& t=*r[j]; for(const auto n:{t.value.size(),t.datatype.size()}){
            if(n>(capture_cap-cap)/10)return capture_cap;cap+=n*10;
        }
        if(16>capture_cap-cap)return capture_cap;cap+=16;
    }
    need(cap>0&&cap<=capture_cap);return cap;
}
class Capture{
    std::unique_ptr<char[]> bytes_;
    std::vector<LexRow> rows_;
    std::size_t width_,limit_,count_=0,used_=0;
public:
    Capture(std::size_t n,std::size_t w,std::size_t limit):bytes_(new char[limit]),rows_(n),width_(w),limit_(limit){need(n>0&&n<=graph_rows&&w>0&&w<=3&&limit>0&&limit<=capture_cap);}
    void reset() noexcept{count_=used_=0;}
    void add(const triplebit::Store::Row& raw){
        need(raw.size()==width_&&count_<rows_.size());
        for(std::size_t j=0;j<width_;++j){
            auto x=raw[j];need(!x.empty()&&x.size()<=limit_-used_);
            rows_[count_][j]={static_cast<std::uint32_t>(used_),static_cast<std::uint32_t>(x.size())};
            std::memcpy(bytes_.get()+used_,x.data(),x.size());used_+=x.size();
        }++count_;
    }
    void verify(const Bag& expected,std::size_t id,std::vector<std::uint8_t>& seen) const{
        const auto n=expected.size(),w=width_;need(count_==n&&rows_.size()==n&&seen.size()==(n+7)/8);
        std::fill(seen.begin(),seen.end(),0);
        // Every callback lexical occurrence is independently normalized and
        // consumed once against the sorted exact expected typed multiset.
        for(std::size_t i=0;i<n;++i){
            Row row{};
            for(std::size_t j=0;j<w;++j){
                const auto x=rows_[i][j];need(x.length>0&&x.offset<=used_&&x.length<=used_-x.offset);
                row[j]=normalize(Cell(bytes_.get()+x.offset,x.length),id==0&&j<2);
            }
            auto hit=std::lower_bound(expected.begin(),expected.end(),row,[w](const auto& a,const auto& b){return less_row(a,b,w);});
            while(hit!=expected.end()&&same_ref(*hit,row,w)){const auto o=static_cast<std::size_t>(hit-expected.begin());if(!(seen[o/8]&(1u<<(o%8))))break;++hit;}
            need(hit!=expected.end()&&same_ref(*hit,row,w));const auto o=static_cast<std::size_t>(hit-expected.begin());
            need(!(seen[o/8]&(1u<<(o%8))));seen[o/8]|=static_cast<std::uint8_t>(1u<<(o%8));
        }
        for(std::size_t i=0;i<n;++i)need(seen[i/8]&(1u<<(i%8)));
    }
};
void timing_put(std::vector<std::uint8_t>& out,U64 v,unsigned bytes){
    need((bytes==2||bytes==4||bytes==8)&&out.size()<=timing_wire_bytes&&bytes<=timing_wire_bytes-out.size());
    if(bytes<8)need(v<(U64{1}<<(8*bytes)));
    for(unsigned i=0;i<bytes;++i)out.push_back(static_cast<std::uint8_t>(v>>(8*i)));
}
void timing_digest(std::vector<std::uint8_t>& out,const std::array<std::uint8_t,32>& digest){
    need(out.size()<=timing_wire_bytes&&digest.size()<=timing_wire_bytes-out.size());
    out.insert(out.end(),digest.begin(),digest.end());
}
bool timed_read(const triplebit::Store& store,const std::array<Bag,6>& bags){
    std::vector<std::uint8_t> wire;wire.reserve(timing_wire_bytes);
    for(const unsigned char c:Cell("TBRVTIM1"))wire.push_back(c);timing_put(wire,6,2);
    U64 count_warm=0,count_timed=0,rows_warm=0,rows_timed=0;
    for(std::size_t id=0;id<cases.size();++id){
        const auto n=timed_rows[id],w=cases[id].width;
        need(bags[id].size()==n);
        const auto q=parse_fixed(cases[id]);need(q.aggregates.empty());
        // Only one class capture at a time, fixed maximum 32MiB lexical bytes,
        // no full graph duplicate or retained timed results across calls.
        Capture cap(n,w,capture_capacity(bags[id],w));std::vector<std::uint8_t> seen((n+7)/8);
        std::vector<std::uint8_t> canonical;canonical.reserve(n*4);
        for(std::size_t rank=0;rank<n;++rank)for(unsigned j=0;j<4;++j)canonical.push_back(static_cast<std::uint8_t>(rank>>(8*j)));
        Sha256 warm_digest(32u*1024u*1024u),timed_digest(32u*1024u*1024u);
        for(std::size_t r=0;r<warmup_calls[id];++r){
            cap.reset();store.select(q,[&](const triplebit::Store::Row& raw){cap.add(raw);});
            cap.verify(bags[id],id,seen);need(warm_digest.update(canonical.data(),canonical.size()));
            add_checked(count_warm,1);add_checked(rows_warm,n);
        }
        std::vector<U64> samples;samples.reserve(timed_calls[id]);U64 api_sum=0;
        const auto wall_start=Clock::now();
        for(std::size_t r=0;r<timed_calls[id];++r){
            cap.reset();
            const auto a=Clock::now();
            store.select(q,[&](const triplebit::Store::Row& raw){cap.add(raw);});
            const auto b=Clock::now();const U64 delta=ns(a,b);
            samples.push_back(delta);add_checked(api_sum,delta);
            cap.verify(bags[id],id,seen);need(timed_digest.update(canonical.data(),canonical.size()));
            add_checked(count_timed,1);add_checked(rows_timed,n);
        }
        const U64 wall=ns(wall_start,Clock::now());
        need(samples.size()==timed_calls[id]&&api_sum>0&&wall>=api_sum);
        timing_put(wire,id,2);timing_put(wire,n,4);timing_put(wire,warmup_calls[id],4);timing_put(wire,timed_calls[id],4);
        timing_put(wire,api_sum,8);timing_put(wire,wall,8);
        timing_digest(wire,warm_digest.finish());timing_digest(wire,timed_digest.finish());
        for(const auto x:samples)timing_put(wire,x,8);
    }
    need(count_warm==warmup_total&&count_timed==timed_total&&rows_warm==warmup_row_total&&rows_timed==timed_row_total&&wire.size()==timing_wire_bytes);
    // 100ms adequacy is an independent post-collection gate. Never retime,
    // discard samples or suppress an inadequate native class receipt.
    return write_all(wire)&&frame(timing_done);
}

constexpr char count_frame[]="TB_RIVERBENCH_COUNT_V1 \"82424\"^^<http://www.w3.org/2001/XMLSchema#integer>\n";
bool db_correctness(char* data){
    // Original protocol grants G and actual EOF before any parser/oracle/Store.
    const auto graph=independent_graph(Cell(data,payload_bytes));const auto bags=reference_bags(graph);
    MemoryInput buf(data,payload_bytes);std::istream input(&buf);const auto store=triplebit::Store::build(input);
    need(buf.exhausted()&&!input.bad()&&input.eof()&&store.size()==graph_rows);
    std::vector<std::uint8_t> wire;wire.reserve(wire_cap);for(const unsigned char c:Cell("TBRVORD1"))wire.push_back(c);put(wire,6,2);
    for(std::size_t i=0;i<cases.size();++i)match_bag(store,cases[i],bags[i],i,wire);
    auto count=parse_fixed({"SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o . }",{"count","",""},1});
    need(count.aggregates.size()==1&&count.aggregates[0].kind==triplebit::Query::Aggregate::Kind::Count&&count.aggregates[0].star&&!count.aggregates[0].distinct);
    std::size_t scalars=0;store.select(count,[&](const triplebit::Store::Row& raw){need(scalars==0&&raw.size()==1&&raw[0]=="\"82424\"^^<http://www.w3.org/2001/XMLSchema#integer>");++scalars;});need(scalars==1);
    return write_all(wire)&&frame(count_frame)&&frame(done)&&timed_read(store,bags);
}
}
int main(){
    unsigned char grant=0,extra=0;
    if(rd(STDIN_FILENO,&grant,0)!=0||!fixed_input()||!frame(ready))return 2;
    if(rd(STDIN_FILENO,&grant,1)!=1||grant!='R')return 2;
    // Sole fixed allocation after R, before reading; no product or reference parsing.
    auto retained=std::unique_ptr<char[]>(new(std::nothrow) char[payload_bytes]);
    if(!retained||!exact_read(retained.get())||!frame(digest_complete))return 2;
    if(rd(STDIN_FILENO,&grant,1)!=1||grant!='C')return 2;
    if(!exact_close()||!frame(closed))return 2;
    if(rd(STDIN_FILENO,&grant,1)!=1||grant!='G'||rd(STDIN_FILENO,&extra,1)!=0)return 2;
    try{return db_correctness(retained.get())?0:2;}
    catch(...){return 2;}
}
