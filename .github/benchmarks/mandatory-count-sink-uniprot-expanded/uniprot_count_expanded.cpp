// Hard source-only draft: new predeclared UniProt U0-U5 correctness/timing candidate.
// Exact original sealed FD198 R/D/C/close/G+EOF donor; no graph/path/network before grant.
#error "HARD HOLD: expanded UniProt COUNT runtime requires independent review and exact authority"
#include <triplebit.hpp>
#include <algorithm>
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
constexpr bool analyzed_mode=false;
constexpr int input_fd=198;
constexpr std::size_t payload_bytes=14470954,chunk_bytes=65536,expected_lf=98643;
constexpr char ready[]="TB_DB_CORPUS_READY_V1\n";
constexpr char digest_complete[]="TB_DB_CORPUS_DIGEST_COMPLETE_V1\n";
constexpr char closed[]="TB_DB_CORPUS_CLOSED_V1\n";
constexpr char done_on[]="TB_DB_CORRECTNESS_PASS_V1 count=91174\n";
constexpr char done_off[]="TB_DB_OFF_CORRECTNESS_PASS_V1 count=91174\n";
constexpr char timing_done[]="TB_DB_COUNT_PATH_TIMING_COMPLETE_V3\n";
constexpr std::array<std::uint8_t,32> expected={
    0x8d,0x35,0x72,0xcc,0xb8,0x5c,0x21,0xba,0x59,0x16,0xec,0x22,0x4b,0x97,0x17,0xc1,
    0xcf,0xf0,0x8f,0x43,0x87,0x6e,0xbd,0x44,0x1c,0x74,0xd1,0x06,0xbe,0x93,0xe0,0x1b};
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
        // Both fixed admitted bounds are less than 16 MiB, so bit length cannot overflow uint64.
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
using Row=std::array<Cell,3>;
static_assert(sizeof(Cell)==16 && sizeof(Row)==48 && sizeof(std::uint32_t)==4);
constexpr std::size_t graph_rows=91174, max_join=200000, wire_bytes=627658;
constexpr Cell xsd_suffix="^^<http://www.w3.org/2001/XMLSchema#string>";
void need(bool ok){if(!ok)throw std::runtime_error("fixed academic correctness rejection");}
template<class T> void exact_reserve(std::vector<T>& v,std::size_t n){
    need(v.empty());v.reserve(n);need(v.capacity()==n);
}
template<class T> void append(std::vector<T>&v,T x){need(v.size()<v.capacity());v.push_back(x);}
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
Cell normalize(Cell x,bool iri_only=false){
    need(utf8(x));
    if(iri(x))return x;
    need(!iri_only);
    if(x.ends_with(xsd_suffix))x.remove_suffix(xsd_suffix.size());
    need(x.size()>=2&&x.front()=='"'&&x.back()=='"');
    for(const unsigned char c:x.substr(1,x.size()-2))need(c>=32&&c!=127&&c!='"'&&c!='\\');
    return x;
}
std::vector<Row> independent_graph(Cell all){
    need(all.size()==payload_bytes&&all.back()=='\n'&&utf8(all));
    std::vector<Row> v;exact_reserve(v,expected_lf);
    while(!all.empty()){
        const auto end=all.find('\n');need(end!=Cell::npos&&end<=1707);
        auto line=all.substr(0,end);all.remove_prefix(end+1);need(line.ends_with(" ."));line.remove_suffix(2);
        const auto s=line.find(' ');need(s!=Cell::npos);const auto first=line.substr(0,s);line.remove_prefix(s+1);
        const auto p=line.find(' ');need(p!=Cell::npos);const auto pred=line.substr(0,p);line.remove_prefix(p+1);
        append(v,Row{normalize(first,true),normalize(pred,true),normalize(line)});
    }
    need(v.size()==expected_lf);
    std::sort(v.begin(),v.end());v.erase(std::unique(v.begin(),v.end()),v.end());
    need(v.size()==graph_rows);return v;
}
constexpr Cell pred_type="<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
constexpr Cell pred_label="<http://www.w3.org/2004/02/skos/core#prefLabel>";
constexpr Cell pred_alt="<http://www.w3.org/2004/02/skos/core#altLabel>";
constexpr Cell pred_mnemonic="<http://purl.uniprot.org/core/mnemonic>";
constexpr Cell pred_see="<http://www.w3.org/2000/01/rdf-schema#seeAlso>";
constexpr Cell pred_db="<http://purl.uniprot.org/core/database>";
constexpr Cell pred_comment="<http://www.w3.org/2000/01/rdf-schema#comment>";
constexpr Cell pred_imports="<http://www.w3.org/2002/07/owl#imports>";
constexpr std::array<Cell,8> predicates={pred_db,pred_mnemonic,pred_type,pred_comment,pred_see,pred_imports,pred_alt,pred_label};
constexpr std::array<std::size_t,8> predicate_counts={16488,6990,6991,13834,28980,1,10900,6990};
struct Indexes{
    const std::vector<Row>& rows;
    std::array<std::vector<std::uint32_t>,3> index;
    explicit Indexes(const std::vector<Row>& r):rows(r){
        const std::array<std::size_t,3> distinct={23479,8,46878};
        for(std::size_t k=0;k<3;++k){
            auto& ix=index[k];exact_reserve(ix,graph_rows);ix.resize(graph_rows);
            std::iota(ix.begin(),ix.end(),std::uint32_t{0});
            std::sort(ix.begin(),ix.end(),[&](auto a,auto b){return rows[a][k]<rows[b][k]||(rows[a][k]==rows[b][k]&&a<b);});
            Cell prior{};std::size_t count=0;for(auto id:ix)if(rows[id][k]!=prior){prior=rows[id][k];++count;}
            need(count==distinct[k]);
        }
        std::array<std::size_t,8> counts{};
        for(const auto& r0:rows){auto i=std::find(predicates.begin(),predicates.end(),r0[1]);need(i!=predicates.end());++counts[static_cast<std::size_t>(i-predicates.begin())];}
        need(counts==predicate_counts);
    }
    using It=std::vector<std::uint32_t>::const_iterator;
    std::pair<It,It> range(std::size_t k,Cell v) const {
        const auto& ix=index[k];
        auto lo=std::lower_bound(ix.begin(),ix.end(),v,[&](auto a,Cell b){return rows[a][k]<b;});
        auto hi=std::upper_bound(lo,ix.end(),v,[&](Cell a,auto b){return a<rows[b][k];});return {lo,hi};
    }
};
struct Term{int var;Cell constant;};
constexpr Term V(int n){return {n,{}};}
constexpr Term Kt(Cell x){return {-1,x};}
using Pattern=std::array<Term,3>;
constexpr Pattern P(Term a,Term b,Term c){return {a,b,c};}
struct Case{
    Cell text;std::array<Cell,3> projection;std::size_t width;
    std::array<Pattern,3> patterns;std::size_t pattern_count;
    std::size_t count;Cell digest;
};
constexpr Cell disease="<http://purl.uniprot.org/core/Disease>";
constexpr Cell sample_subject="<http://purl.uniprot.org/diseases/4240>";
constexpr Cell med="<http://purl.uniprot.org/database/MedGen>";
constexpr Cell keyword="<http://purl.uniprot.org/keywords/991>";
constexpr Cell absent="<urn:triplebit:benchmark:absent>";
constexpr Pattern unused{};
constexpr std::array<Case,9> cases={{
    {"SELECT ?d WHERE { ?d <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://purl.uniprot.org/core/Disease> . }",{"d","",""},1,{P(V(0),Kt(pred_type),Kt(disease)),unused,unused},1,6990,"ff134eef1ad08cb099aa1e78002040e858812415e5365c8dabbcd3b95687f317"},
    {"SELECT ?p ?o WHERE { <http://purl.uniprot.org/diseases/4240> ?p ?o . }",{"p","o",""},2,{P(Kt(sample_subject),V(0),V(1)),unused,unused},1,8,"03f31d0e8e03fa2d2280cbba6d75d9c802daf83b56a1837b7be46b394d2d7abe"},
    {"SELECT ?x WHERE { ?x <http://www.w3.org/2000/01/rdf-schema#comment> \"phenotype\" . }",{"x","",""},1,{P(V(0),Kt(pred_comment),Kt("\"phenotype\"")),unused,unused},1,6841,"34ee154a56139428bafbaa0a6089ed247a1b5cc010e1216e1105e52bc3d39b3e"},
    {"SELECT ?d ?name ?code WHERE { ?d <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://purl.uniprot.org/core/Disease> . ?d <http://www.w3.org/2004/02/skos/core#prefLabel> ?name . ?d <http://purl.uniprot.org/core/mnemonic> ?code . }",{"d","name","code"},3,{P(V(0),Kt(pred_type),Kt(disease)),P(V(0),Kt(pred_label),V(1)),P(V(0),Kt(pred_mnemonic),V(2))},3,6990,"a55f835dfbf3185e318b07b584b3cc87391af5afc83e758159ee6b361c9248a3"},
    {"SELECT ?d ?xref ?db WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <http://purl.uniprot.org/core/database> ?db . }",{"d","xref","db"},3,{P(V(0),Kt(pred_see),V(1)),P(V(1),Kt(pred_db),V(2)),unused},2,23811,"96d5b1be5c10625d238ddb77361605a5eaf35889531accae731e022c2b6a42d0"},
    {"SELECT ?d ?xref ?name WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <http://purl.uniprot.org/core/database> <http://purl.uniprot.org/database/MedGen> . ?d <http://www.w3.org/2004/02/skos/core#prefLabel> ?name . }",{"d","xref","name"},3,{P(V(0),Kt(pred_see),V(1)),P(V(1),Kt(pred_db),Kt(med)),P(V(0),Kt(pred_label),V(2))},3,8569,"23233a7508e527ac04d481323a5fd2a5518235debed9afdb3e880fb9ee4ba355"},
    {"SELECT ?d ?alias ?name WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> <http://purl.uniprot.org/keywords/991> . ?d <http://www.w3.org/2004/02/skos/core#altLabel> ?alias . ?d <http://www.w3.org/2004/02/skos/core#prefLabel> ?name . }",{"d","alias","name"},3,{P(V(0),Kt(pred_see),Kt(keyword)),P(V(0),Kt(pred_alt),V(1)),P(V(0),Kt(pred_label),V(2))},3,592,"510c180a16a85783f81445ce55a50cd3e559e7fa1ba7d498f17a72f3d965a6c9"},
    {"SELECT ?d ?z ?alias WHERE { ?d <http://www.w3.org/2004/02/skos/core#altLabel> ?alias . ?z <http://www.w3.org/2004/02/skos/core#altLabel> ?alias . }",{"d","z","alias"},3,{P(V(0),Kt(pred_alt),V(2)),P(V(1),Kt(pred_alt),V(2)),unused},2,11922,"40062d493345d47a3ef6821a023a70ab7fa40f19bca11434d28dadc524193ba9"},
    {"SELECT ?d WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> <urn:triplebit:benchmark:absent> . }",{"d","",""},1,{P(V(0),Kt(pred_see),Kt(absent)),unused,unused},1,0,"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
}};
std::vector<Row> reference_bag(const Indexes& ix,const Case& q){
    std::vector<Row> cur,next;
    exact_reserve(cur,max_join);exact_reserve(next,max_join);append(cur,Row{});
    for(std::size_t step=0;step<q.pattern_count;++step){
        next.clear();const auto& pat=q.patterns[step];
        for(const auto& binding:cur){
            auto lo=ix.index[0].begin(),hi=ix.index[0].end();
            for(std::size_t k=0;k<3;++k){
                const auto& t=pat[k];need(t.var>=-1&&t.var<=2);
                const auto bound=t.var<0?t.constant:binding[static_cast<std::size_t>(t.var)];
                if(bound.empty())continue;
                const auto r=ix.range(k,bound);
                if(r.second-r.first<hi-lo){lo=r.first;hi=r.second;}
            }
            for(auto i=lo;i!=hi;++i){
                const auto& actual=ix.rows[*i];auto out=binding;bool ok=true;
                for(std::size_t k=0;k<3;++k){
                    const auto& t=pat[k];const auto cell=actual[k];
                    if(t.var<0){if(cell!=t.constant){ok=false;break;}}
                    else{auto& v=out[static_cast<std::size_t>(t.var)];if(!v.empty()&&v!=cell){ok=false;break;}v=cell;}
                }
                if(ok)append(next,out);
            }
        }
        cur.swap(next);
    }
    need(cur.size()==q.count);
    for(const auto& row:cur){
        for(std::size_t k=0;k<3;++k)need((k<q.width)==!row[k].empty());
    }
    std::sort(cur.begin(),cur.end());return cur;
}
Cell hex(const std::array<std::uint8_t,32>& h,std::array<char,64>& out){
    constexpr char digits[]="0123456789abcdef";
    for(std::size_t i=0;i<h.size();++i){out[2*i]=digits[h[i]>>4];out[2*i+1]=digits[h[i]&15];}
    return {out.data(),out.size()};
}
void check_prior_bag(const std::vector<Row>& rows,std::size_t width,Cell want){
    Sha256 hash(16u*1024u*1024u);
    for(const auto& row:rows)for(std::size_t i=0;i<width;++i){
        const auto s=row[i];std::array<std::uint8_t,8> len{};const auto n=static_cast<std::uint64_t>(s.size());
        for(unsigned j=0;j<8;++j)len[j]=static_cast<std::uint8_t>(n>>(56u-8u*j));
        need(hash.update(len.data(),len.size())&&hash.update(reinterpret_cast<const std::uint8_t*>(s.data()),s.size()));
    }
    std::array<char,64> text{};need(hex(hash.finish(),text)==want);
}
void put(std::vector<std::uint8_t>& v,std::uint64_t n,unsigned bytes){
    need((bytes==2||bytes==4)&&n<(std::uint64_t{1}<<(8*bytes)));
    for(unsigned i=0;i<bytes;++i)append(v,static_cast<std::uint8_t>(n>>(8*i)));
}
void frame_start(std::vector<std::uint8_t>& v,std::size_t cls,std::size_t n){put(v,cls,2);put(v,n,4);}
triplebit::Query parse_fixed(Cell text,const std::array<Cell,3>& projection,std::size_t width){
    std::istringstream input{std::string(text)};
    auto q=triplebit::parse_query(input);
    need(q.form==triplebit::Query::Form::Select&&q.projection.size()==width&&!q.distinct&&!q.limit&&q.offset==0&&q.order.empty()&&!q.has_dataset_clause());
    for(std::size_t i=0;i<width;++i)need(q.projection[i]==projection[i]);
    return q;
}
constexpr std::array<std::size_t,5> ranges={0,22793,45587,68380,91174};
void match_bag(const triplebit::Store& store,const triplebit::Query& q,const std::vector<Row>& expected_rows,std::size_t width,
               bool graph,std::size_t id,std::vector<std::uint8_t>& wire){
    need(std::is_sorted(expected_rows.begin(),expected_rows.end()));
    std::vector<std::uint8_t> seen;const auto n=expected_rows.size();exact_reserve(seen,(n+7)/8);seen.resize((n+7)/8);
    std::size_t matched=0;std::array<std::size_t,4> partition{};
    frame_start(wire,id,n);
    store.select(q,[&](const triplebit::Store::Row& raw){
        need(raw.size()==width&&matched<n);Row row{};
        for(std::size_t i=0;i<width;++i)row[i]=normalize(raw[i],graph&&i<2);
        auto hit=std::lower_bound(expected_rows.begin(),expected_rows.end(),row);
        while(hit!=expected_rows.end()&&*hit==row){
            const auto ordinal=static_cast<std::size_t>(hit-expected_rows.begin());
            if(!(seen[ordinal/8]&(1u<<(ordinal%8))))break;
            ++hit;
        }
        need(hit!=expected_rows.end()&&*hit==row);
        const auto ordinal=static_cast<std::size_t>(hit-expected_rows.begin());
        seen[ordinal/8]|=static_cast<std::uint8_t>(1u<<(ordinal%8));++matched;
        if(graph){
            auto k=std::upper_bound(ranges.begin(),ranges.end(),ordinal);
            need(k!=ranges.begin()&&k!=ranges.end());
            ++partition[static_cast<std::size_t>(k-ranges.begin()-1)];
        }
        // Exact complete lexical equality above is mandatory before an ordinal is emitted.
        put(wire,ordinal,4);
    });
    need(matched==n);
    for(std::size_t k=0;k<n;++k)need((seen[k/8]&(1u<<(k%8)))!=0);
    if(graph)for(std::size_t k=0;k<4;++k)need(partition[k]==ranges[k+1]-ranges[k]);
}
class MemoryInput final:public std::streambuf{
public:
    explicit MemoryInput(char* bytes,std::size_t len){setg(bytes,bytes,bytes+len);}
    bool exhausted() const noexcept{return gptr()==egptr();}
};
bool write_all(const std::vector<std::uint8_t>& bytes) noexcept{
    std::size_t off=0;
    while(off<bytes.size()){
        const auto request=std::min(chunk_bytes,bytes.size()-off);
        ssize_t n;do{n=::write(STDOUT_FILENO,bytes.data()+off,request);}while(n<0&&errno==EINTR);
        if(n<=0||static_cast<std::size_t>(n)>request)return false;
        off+=static_cast<std::size_t>(n);
    }return true;
}
constexpr char count_frame[]="TB_DB_COUNT_V1 \"91174\"^^<http://www.w3.org/2001/XMLSchema#integer>\n";
using Clock=std::chrono::steady_clock;
constexpr std::size_t measured_calls=768,warmups=16;
constexpr std::uint64_t nano_cap=180000000000ULL;
// Build and both class walls are disjoint intervals inside the native guard.
constexpr std::uint64_t aggregate_cap=175000000000ULL;
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    need(n>0&&static_cast<std::uint64_t>(n)<nano_cap);return static_cast<std::uint64_t>(n);
}
void u64(std::vector<std::uint8_t>&v,std::uint64_t n){for(unsigned i=0;i<8;++i)append(v,static_cast<std::uint8_t>(n>>(8*i)));}
void text_bytes(std::vector<std::uint8_t>&v,std::string_view s){
    need(!s.empty()&&s.size()<=128);u64(v,s.size());
    for(unsigned char b:s){need(b>=32&&b<127);append(v,b);}
}
// IDs 10..15 are U0..U5; identical path geometry on U0..U3 and U5.
struct CountCase { Cell text; Cell variable; Cell lexical; std::size_t rows; bool star; bool distinct; };
constexpr Cell path_count_lexical="\"23811\"^^<http://www.w3.org/2001/XMLSchema#integer>";
constexpr Cell alt_count_lexical="\"11922\"^^<http://www.w3.org/2001/XMLSchema#integer>";
constexpr std::size_t path_rows=23811;
constexpr std::array<CountCase,6> count_cases={{
    {"SELECT (COUNT(*) AS ?count) WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <http://purl.uniprot.org/core/database> ?db . }",{},path_count_lexical,23811,true,false},
    {"SELECT (COUNT(?d) AS ?count) WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <http://purl.uniprot.org/core/database> ?db . }","d",path_count_lexical,23811,false,false},
    {"SELECT (COUNT(?xref) AS ?count) WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <http://purl.uniprot.org/core/database> ?db . }","xref",path_count_lexical,23811,false,false},
    {"SELECT (COUNT(?db) AS ?count) WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <http://purl.uniprot.org/core/database> ?db . }","db",path_count_lexical,23811,false,false},
    {"SELECT (COUNT(?d) AS ?count) WHERE { ?d <http://www.w3.org/2004/02/skos/core#altLabel> ?alias . ?z <http://www.w3.org/2004/02/skos/core#altLabel> ?alias . }","d",alt_count_lexical,11922,false,false},
    {"SELECT (COUNT(DISTINCT *) AS ?count) WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <http://purl.uniprot.org/core/database> ?db . }",{},path_count_lexical,23811,true,true}
}};
struct UntimedCase { Cell text; Cell lexical; };
constexpr std::array<UntimedCase,3> untimed_cases={{
    {"SELECT (COUNT(DISTINCT ?d) AS ?count) WHERE { ?d <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <http://purl.uniprot.org/core/Disease> . }","\"6990\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"SELECT (COUNT(*) AS ?count) WHERE { ?s <http://www.w3.org/2002/07/owl#imports> ?o . }","\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"SELECT (COUNT(?d) AS ?count) WHERE { ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref . ?xref <urn:triplebit:benchmark:absent> ?db . }","\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}
}};
void check_untimed(const triplebit::Store& store,std::vector<std::uint8_t>& timing){
    u64(timing,untimed_cases.size());
    for(std::size_t i=0;i<untimed_cases.size();++i){
        const auto& c=untimed_cases[i];auto q=parse_fixed(c.text,{"count","",""},1);
        need(q.aggregates.size()==1&&q.aggregates[0].kind==triplebit::Query::Aggregate::Kind::Count);
        std::size_t seen=0;
        store.select(q,[&](const triplebit::Store::Row& row){need(seen==0&&row.size()==1&&row[0]==c.lexical);++seen;});
        need(seen==1);u64(timing,20+i);text_bytes(timing,c.lexical);
    }
}
unsigned count_plan(const triplebit::QueryPlan& p,bool factor_class){
    using Strategy=triplebit::QueryPlan::Strategy;
    need(p.strategy==Strategy::Algebra&&p.workers==1&&!p.first_pattern&&!p.estimated_join&&p.patterns.empty());
    const std::vector<std::string> fallback{"basic-graph-pattern","aggregate","select-expression"};
    const std::vector<std::string> factor{"factorized-star-count","basic-graph-pattern","aggregate","select-expression"};
    const std::vector<std::string> sink{"mandatory-count-sink","basic-graph-pattern","aggregate","select-expression"};
    if(factor_class){need(p.operators==factor);return 1;}
    if(p.operators==fallback)return 0;
    need(p.operators==sink);return 2;
}
void append_count_plan(std::vector<std::uint8_t>& timing,const triplebit::QueryPlan& p,bool target){
    const unsigned route=count_plan(p,target);
    u64(timing,static_cast<unsigned>(p.strategy));u64(timing,p.workers);u64(timing,route);
    u64(timing,p.operators.size());
    for(const auto& op:p.operators)text_bytes(timing,op);
}
triplebit::Query prepare_count_query(std::size_t id){
    need(id>=10&&id<16);const auto& c=count_cases[id-10];
    auto q=parse_fixed(c.text,{"count","",""},1);
    need(q.aggregates.size()==1&&q.aggregates[0].kind==triplebit::Query::Aggregate::Kind::Count&&
         q.aggregates[0].star==c.star&&q.aggregates[0].distinct==c.distinct&&q.group_by.empty()&&
         q.group_expressions.empty()&&q.having.empty()&&!q.trailing_values&&q.select_expressions.size()==1);
    if(!c.star){
        const auto& e=q.aggregates[0].expression;
        need(e.op==triplebit::Query::Expression::Op::Term&&e.term.variable&&e.term.text==c.variable&&e.args.empty()&&!e.pattern);
    }
    return q;
}
std::vector<triplebit::Query> prepare_count_queries(const triplebit::Store& store){
    std::vector<triplebit::Query> qs;exact_reserve(qs,count_cases.size());
    unsigned mandatory_route=3;
    for(std::size_t id=10;id<16;++id){
        auto q=prepare_count_query(id);const auto& c=count_cases[id-10];
        const unsigned route=count_plan(store.explain(q,1),id==10);
        if(id>=11&&id<=13){need(route==0||route==2);if(mandatory_route==3)mandatory_route=route;else need(route==mandatory_route);}
        else need(route==(id==10?1u:0u));
        // All six exact typed scalars are proved before the first timed call.
        // Common helper remains role-neutral; the raw receiver binds 0/2 to
        // the externally authenticated OFF/ON role, not a new input channel.
        std::size_t seen=0;
        store.select(q,[&](const triplebit::Store::Row& row){need(seen==0&&row.size()==1&&row[0]==c.lexical);++seen;});
        need(seen==1&&qs.size()<qs.capacity());qs.push_back(std::move(q));
    }
    return qs;
}
std::uint64_t run_count_class(const triplebit::Store& store,std::size_t id,const triplebit::Query& q,std::vector<std::uint8_t>&timing){
    need(id>=10&&id<16);const auto& c=count_cases[id-10];
    const bool factor_class=id==10,mandatory_class=id>=11&&id<=13;
    const auto before=store.explain(q,1);
    const unsigned planned_route=count_plan(before,factor_class);
    need(factor_class?planned_route==1:mandatory_class?(planned_route==0||planned_route==2):planned_route==0);
    need(c.lexical.size()==path_count_lexical.size());
    std::size_t scalars=0;
    std::array<char,path_count_lexical.size()> observed{};
    const std::function<void(const triplebit::Store::Row&)> emit=[&](const auto& row){
        need(scalars==0&&row.size()==1&&row[0]==c.lexical);
        std::copy(row[0].begin(),row[0].end(),observed.begin());++scalars;
    };
    const auto reset=[&]{scalars=0;observed.fill('\0');};
    const auto verify=[&]{need(scalars==1&&std::string_view(observed.data(),observed.size())==c.lexical);};
    for(std::size_t i=0;i<warmups;++i){reset();store.select(q,emit);verify();}
    std::array<std::uint64_t,measured_calls> samples{};std::uint64_t sum=0;
    const auto wb=Clock::now();
    for(auto& sample:samples){
        reset();const auto a=Clock::now();store.select(q,emit);const auto b=Clock::now();
        sample=ns(a,b);need(sample<=nano_cap-sum);sum+=sample;verify();
    }
    const auto wall=ns(wb,Clock::now());need(wall>=sum&&sum<nano_cap);
    const auto after=store.explain(q,1);
    need(count_plan(after,factor_class)==planned_route&&after.operators==before.operators);
    // One natural public PROFILE after all clocks. Counters are diagnostics,
    // not timed call samples, not an assertion of equivalent measured work.
    reset();const auto profile=store.profile(q,emit,1);verify();
    need(profile.actual_strategy==triplebit::QueryPlan::Strategy::Algebra&&profile.workers==1&&
         profile.output_rows==1&&profile.algebra.aggregate_input_rows==c.rows&&
         profile.algebra.aggregate_groups==1&&count_plan(profile.plan,factor_class)==planned_route&&
         profile.plan.operators==before.operators);
    const auto& scan=profile.algebra.scans;
    // Exact factor path reads ordered unbound cursors only. Every emitted
    // row decodes two IDs of 1..5 bytes; each chunk has at most 1024 rows.
    need(scan.disk_reads==0&&scan.disk_hits==0);
    if(planned_route==1){
        need(profile.bgp_subplans==0&&profile.bgp_rows==0&&profile.algebra.count_batches==0);
    }else{
        need(profile.bgp_subplans==1&&profile.bgp_rows==c.rows);
        const auto batches=(planned_route==0&&!c.distinct)?(c.rows+63)/64:0;
        need(profile.algebra.count_batches==batches);
    }
    if(id<=13){
        // Actual prior U0/U1 physical counters are fixed; the two alias
        // targets must reproduce that same work, not assume success.
        need(scan.opens==2&&scan.rows==45468&&scan.chunks==46&&scan.decoded_bytes==210446);
    }else{
        // New control physical counters are not invented: bound their natural
        // resident cursors now, then enforce exact same-role-pair equality.
        need(scan.opens>0&&scan.opens<=2+28980+16488&&scan.chunks>0&&
             scan.chunks<=29*scan.opens&&scan.rows>0&&scan.rows<=1024*scan.chunks&&
             scan.decoded_bytes>=2*scan.rows&&scan.decoded_bytes<=65536*scan.chunks);
    }
    u64(timing,id);u64(timing,c.rows);u64(timing,warmups);u64(timing,measured_calls);u64(timing,sum);u64(timing,wall);
    append_count_plan(timing,before,factor_class);
    u64(timing,static_cast<unsigned>(profile.actual_strategy));u64(timing,profile.workers);
    u64(timing,profile.output_rows);u64(timing,profile.algebra.aggregate_input_rows);u64(timing,profile.algebra.aggregate_groups);
    u64(timing,scan.opens);u64(timing,scan.rows);u64(timing,scan.chunks);u64(timing,scan.decoded_bytes);
    u64(timing,scan.disk_reads);u64(timing,scan.disk_hits);
    u64(timing,profile.bgp_subplans);u64(timing,profile.bgp_rows);u64(timing,profile.algebra.count_batches);
    text_bytes(timing,std::string_view(observed.data(),observed.size()));
    for(auto sample:samples)u64(timing,sample);
    return wall;
}

bool db_correctness(char* data){
    // Only call after exact G and real stdin EOF.
    MemoryInput streambuf(data,payload_bytes);std::istream input(&streambuf);
    const auto b0=Clock::now();
    const auto store=triplebit::Store::build(input);
    const auto build_ns=ns(b0,Clock::now());
    need(streambuf.exhausted()&&!input.bad()&&input.eof()&&store.size()==graph_rows);
    const auto graph=independent_graph(Cell(data,payload_bytes));const Indexes ix(graph);
    check_prior_bag(graph,3,"fd5af7c19eda1a3dea6b02f37132638b4f3247dcc56342c2cbd027d37cb802d8");
    std::vector<std::uint8_t> wire;exact_reserve(wire,wire_bytes);
    for(const unsigned char b:Cell("TBDBORD1"))append(wire,b);
    put(wire,10,2);
    auto all=parse_fixed("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }",{"s","p","o"},3);
    need(all.aggregates.empty());match_bag(store,all,graph,3,true,0,wire);
    for(std::size_t i=0;i<cases.size();++i){
        const auto& c=cases[i];const auto expected_rows=reference_bag(ix,c);
        check_prior_bag(expected_rows,c.width,c.digest);
        if(i+1==5){need(expected_rows.size()==path_rows);need(std::adjacent_find(expected_rows.begin(),expected_rows.end())==expected_rows.end());}
        if(i+1==8)need(expected_rows.size()==11922);
        auto q=parse_fixed(c.text,c.projection,c.width);need(q.aggregates.empty());
        match_bag(store,q,expected_rows,c.width,false,i+1,wire);
    }
    auto count=parse_fixed("SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o . }",{"count","",""},1);
    need(count.aggregates.size()==1&&count.aggregates[0].kind==triplebit::Query::Aggregate::Kind::Count&&count.aggregates[0].star&&!count.aggregates[0].distinct);
    std::size_t scalars=0;
    store.select(count,[&](const triplebit::Store::Row& raw){need(scalars==0&&raw.size()==1&&raw[0]=="\"91174\"^^<http://www.w3.org/2001/XMLSchema#integer>");++scalars;});
    need(scalars==1&&wire.size()==wire_bytes);
    // No data text, graph/row copy or hash-only acceptance. Emit only exact complete
    // bounded occurrence ordinal stream; scalar proven above; guard checks all raw.
    // Fixed six-class internal envelope (<64 KiB), not a raised external
    // 1 MiB raw output or guard cap. Old prefix is byte-exact.
    constexpr std::size_t expanded_frame_cap=49152;
    std::vector<std::uint8_t> timing;exact_reserve(timing,expanded_frame_cap);
    for(unsigned char b:Cell("TBCNT003"))append(timing,b);
    u64(timing,3);u64(timing,analyzed_mode?1:0);u64(timing,build_ns);u64(timing,count_cases.size());
    check_untimed(store,timing);
    const auto count_queries=prepare_count_queries(store);
    need(count_queries.size()==count_cases.size());
    need(build_ns<=aggregate_cap);auto accumulated=build_ns;
    for(std::size_t id=10;id<16;++id){
        const auto wall=run_count_class(store,id,count_queries[id-10],timing);
        need(wall<=aggregate_cap-accumulated);accumulated+=wall;
    }
    need(timing.size()<=expanded_frame_cap);
    return write_all(wire)&&frame(count_frame)&&(analyzed_mode?frame(done_on):frame(done_off))&&write_all(timing)&&frame(timing_done);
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
