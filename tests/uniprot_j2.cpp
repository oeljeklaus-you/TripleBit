// Fixed UniProt 2026_04 J2 analyzed-vs-ordinary paired helper. No graph or
// parser before exact R/D/C/close/G+EOF. Fixed two classes only, no path or network.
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
#ifndef TB_FIXED_DB_TIMING_ANALYZED
#error required fixed helper mode
#endif
static_assert(TB_FIXED_DB_TIMING_ANALYZED==0||TB_FIXED_DB_TIMING_ANALYZED==1);
constexpr bool analyzed_mode=TB_FIXED_DB_TIMING_ANALYZED==1;
constexpr int input_fd=198;
constexpr std::size_t payload_bytes=14470954,chunk_bytes=65536,expected_lf=98643;
constexpr char ready[]="TB_DB_CORPUS_READY_V1\n";
constexpr char digest_complete[]="TB_DB_CORPUS_DIGEST_COMPLETE_V1\n";
constexpr char closed[]="TB_DB_CORPUS_CLOSED_V1\n";
constexpr char done_on[]="TB_DB_CORRECTNESS_PASS_V1 count=91174\n";
constexpr char done_off[]="TB_DB_OFF_CORRECTNESS_PASS_V1 count=91174\n";
constexpr char timing_done[]="TB_DB_J2_TIMING_COMPLETE_V1\n";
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
constexpr std::size_t measured_calls=64,warmups=16;
constexpr std::uint64_t nano_cap=180000000000ULL;
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
    auto n=std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
    need(n>0&&static_cast<std::uint64_t>(n)<nano_cap);return static_cast<std::uint64_t>(n);
}
void u64(std::vector<std::uint8_t>&v,std::uint64_t n){for(unsigned i=0;i<8;++i)append(v,static_cast<std::uint8_t>(n>>(8*i)));}
constexpr std::uint64_t absent_number=std::numeric_limits<std::uint64_t>::max();
// Exact fixed full canonical public plan, no opaque implementation or forced route.
std::pair<std::size_t,std::size_t> endpoint(const Indexes& ix,Cell pred,std::size_t k){
    auto [a,b]=ix.range(1,pred);std::vector<Cell> terms;exact_reserve(terms,static_cast<std::size_t>(b-a));
    for(;a!=b;++a)append(terms,ix.rows[*a][k]);
    need(!terms.empty());std::sort(terms.begin(),terms.end());
    std::size_t distinct=0,peak=0,run=0;Cell old{};
    for(auto t:terms){if(t!=old){old=t;++distinct;run=0;}peak=std::max(peak,++run);}
    return {distinct,peak};
}
std::vector<std::uint8_t> plan_bytes(const triplebit::Store& store,const triplebit::Query&q,const Case&c,const Indexes& ix){
    const auto p=store.explain(q,1);
    const bool pair_expected=analyzed_mode&&c.pattern_count==2;
    const bool indexed=p.strategy==triplebit::QueryPlan::Strategy::IndexedJoin;
    const bool merged=p.strategy==triplebit::QueryPlan::Strategy::MergeJoin;
    // Exact source: class4 has bound disease and excludes costed_pair; both classes
    // have a common merge key. Legacy ratio is <16, so only analyzed class5 can index.
    need(p.workers==1&&p.patterns.size()==c.pattern_count&&(merged||(pair_expected&&indexed))&&p.operators.empty());
    need(indexed?(p.first_pattern&&*p.first_pattern==1):!p.first_pattern);
    need(p.estimated_join.has_value()==pair_expected);
    if(pair_expected)need(p.estimated_join->first==1&&p.estimated_join->second==0&&p.estimated_join->rows<=std::uint64_t{28980}*16488);
    std::vector<std::uint8_t> v;exact_reserve(v,4096);
    u64(v,static_cast<unsigned>(p.strategy));u64(v,p.workers);u64(v,p.first_pattern?*p.first_pattern:absent_number);
    need(!p.first_pattern||*p.first_pattern<c.pattern_count);
    if(p.estimated_join){need(p.estimated_join->first<c.pattern_count&&p.estimated_join->second<c.pattern_count&&p.estimated_join->first!=p.estimated_join->second);u64(v,p.estimated_join->first);u64(v,p.estimated_join->second);u64(v,p.estimated_join->rows);}
    else {u64(v,absent_number);u64(v,absent_number);u64(v,absent_number);}
    if constexpr(!analyzed_mode)need(!p.estimated_join);
    u64(v,p.patterns.size());
    for(std::size_t k=0;k<p.patterns.size();++k){
        const auto& x=p.patterns[k];const auto& pat=c.patterns[k];
        auto [lo,hi]=ix.range(1,pat[1].constant);
        const auto pred_rows=static_cast<std::uint64_t>(hi-lo);auto estimate=pred_rows;
        for(auto e:{0u,2u})if(pat[e].var<0){
            const auto degree=static_cast<std::uint64_t>(std::count_if(lo,hi,[&](auto n){return ix.rows[n][e]==pat[e].constant;}));
            estimate=std::min(estimate,degree);
        }
        const auto chunks=(pred_rows+1023)/1024,minimum=(estimate+1023)/1024;
        const bool object_order=(pat[2].var<0)||(c.pattern_count==2&&k==0&&merged);
        need(estimate>0&&x.estimated_rows==estimate&&minimum>0);
        need(object_order?(x.so_chunks==0&&x.os_chunks>=minimum&&x.os_chunks<=chunks)
                         :(x.os_chunks==0&&x.so_chunks>=minimum&&x.so_chunks<=chunks));
        // Static finite fixed corpus values are independently derived above.
        constexpr std::array<std::uint64_t,3> star_estimates={6990,6990,6990};
        constexpr std::array<std::uint64_t,3> star_rows={6991,6990,6990};
        constexpr std::array<std::uint64_t,2> path_rows={28980,16488};
        need(c.pattern_count==3?(estimate==star_estimates[k]&&pred_rows==star_rows[k]):(estimate==path_rows[k]&&pred_rows==path_rows[k]));
        u64(v,x.estimated_rows);u64(v,x.so_chunks);u64(v,x.os_chunks);
        for(std::size_t e=0;e<2;++e){
            const auto& z=e==0?x.subjects:x.objects;
            const auto expected_stats=endpoint(ix,c.patterns[k][1].constant,e==0?0:2);
            if constexpr(analyzed_mode){need(z&&z->distinct==expected_stats.first&&z->peak==expected_stats.second);u64(v,z->distinct);u64(v,z->peak);}
            else {need(!z);u64(v,absent_number);u64(v,absent_number);}
        }
    }
    u64(v,p.operators.size());
    for(const auto& op:p.operators){need(!op.empty()&&op.size()<=128);u64(v,op.size());for(unsigned char c0:op){need(c0>=32&&c0<127);append(v,c0);}}
    need(v.size()<=4096);return v;
}
class Capture {
    const std::vector<Row>& expected_rows;std::size_t width,used=0,cells=0;
    std::vector<char> data;std::vector<std::size_t> offsets;std::vector<std::uint8_t> seen;
public:
    Capture(const std::vector<Row>& rows,std::size_t w):expected_rows(rows),width(w){
        need(width==3&&!rows.empty()&&rows.size()<=graph_rows&&std::is_sorted(rows.begin(),rows.end()));
        std::size_t bytes=0;constexpr std::size_t limit=16u*1024u*1024u;
        for(const auto& row:rows)for(std::size_t i=0;i<width;++i){
            auto x=row[i];const auto n=x.size()+(iri(x)?0:xsd_suffix.size());
            need(n>0&&n<=limit-bytes);bytes+=n;
        }
        exact_reserve(data,bytes);data.resize(bytes);
        const auto n=rows.size()*width+1;exact_reserve(offsets,n);offsets.resize(n);
        exact_reserve(seen,(rows.size()+7)/8);seen.resize((rows.size()+7)/8);
    }
    void clear(){used=0;cells=0;offsets[0]=0;std::fill(seen.begin(),seen.end(),0);}
    void copy(const triplebit::Store::Row& row){
        need(row.size()==width&&cells+width<offsets.size());
        for(const auto& x:row){need(!x.empty()&&x.size()<=data.size()-used);std::memcpy(data.data()+used,x.data(),x.size());used+=x.size();offsets[++cells]=used;}
    }
    void verify(){
        need(cells+1==offsets.size()&&offsets[cells]==used);
        for(std::size_t i=0;i<expected_rows.size();++i){
            Row row{};for(std::size_t c=0;c<width;++c){auto j=i*width+c;need(offsets[j]<offsets[j+1]&&offsets[j+1]<=used);row[c]=normalize(Cell(data.data()+offsets[j],offsets[j+1]-offsets[j]));}
            auto hit=std::lower_bound(expected_rows.begin(),expected_rows.end(),row);
            while(hit!=expected_rows.end()&&*hit==row){const auto ordinal=static_cast<std::size_t>(hit-expected_rows.begin());if(!(seen[ordinal/8]&(1u<<(ordinal%8))))break;++hit;}
            need(hit!=expected_rows.end()&&*hit==row);const auto ordinal=static_cast<std::size_t>(hit-expected_rows.begin());seen[ordinal/8]|=static_cast<std::uint8_t>(1u<<(ordinal%8));
        }
        for(std::size_t i=0;i<expected_rows.size();++i)need(seen[i/8]&(1u<<(i%8)));
    }
};
void run_class(const triplebit::Store& store,const Indexes& ix,std::size_t id,std::vector<std::uint8_t>&timing){
    need(id==4||id==5);const auto& c=cases[id-1];auto q=parse_fixed(c.text,c.projection,c.width);need(q.aggregates.empty());
    auto rows=reference_bag(ix,c);check_prior_bag(rows,c.width,c.digest);Capture capture(rows,c.width);
    auto before=plan_bytes(store,q,c,ix);
    const std::function<void(const triplebit::Store::Row&)> emit=[&](const auto& row){capture.copy(row);};
    for(std::size_t i=0;i<warmups;++i){capture.clear();store.select(q,emit);capture.verify();}
    std::array<std::uint64_t,measured_calls> samples{};std::uint64_t sum=0;
    const auto wb=Clock::now();
    for(auto& sample:samples){
        capture.clear();const auto a=Clock::now();store.select(q,emit);const auto b=Clock::now();
        sample=ns(a,b);need(sample<=nano_cap-sum);sum+=sample;
        capture.verify();
    }
    auto wall=ns(wb,Clock::now());need(wall>=sum&&sum<nano_cap);
    const auto after=plan_bytes(store,q,c,ix);need(before==after);
    u64(timing,id);u64(timing,rows.size());u64(timing,warmups);u64(timing,measured_calls);u64(timing,sum);u64(timing,wall);
    u64(timing,before.size());for(auto byte:before)append(timing,byte);
    for(auto sample:samples)u64(timing,sample);
}

bool db_correctness(char* data){
    // Only call after exact G and real stdin EOF.
    MemoryInput streambuf(data,payload_bytes);std::istream input(&streambuf);
    const auto b0=Clock::now();
    const auto store=[&](){if constexpr(analyzed_mode)return triplebit::Store::build_analyzed(input,8);else return triplebit::Store::build(input);}();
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
    std::vector<std::uint8_t> timing;exact_reserve(timing,16384);
    for(unsigned char b:Cell("TBJ2TIME"))append(timing,b);
    u64(timing,1);u64(timing,analyzed_mode?1:0);u64(timing,build_ns);u64(timing,2);
    run_class(store,ix,4,timing);run_class(store,ix,5,timing);
    need(timing.size()<=16384);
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
