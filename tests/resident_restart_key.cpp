// Correctness and consumed-byte witness only. No wall-clock timing.
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <iostream>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace {
using triplebit::Id;
using triplebit::Pair;
void require(bool ok, const char* where) {
    if (!ok) throw std::runtime_error(where);
}
std::uint64_t width(std::uint64_t n) {
    std::uint64_t count = 1;
    for (; n >= 128; n /= 128) ++count;
    return count;
}
void append(std::vector<std::uint8_t>& bytes, std::uint64_t n, unsigned role) {
    do { bytes.push_back(static_cast<std::uint8_t>(n % 128 + role)); n /= 128; } while (n);
}
}

namespace triplebit::detail {
struct ResidentRestartKeyTestAccess {
    static void direct() {
#ifdef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
        require(!Graph::Block::word_decoder_enabled(), "scalar override linked");
#else
        require(Graph::Block::word_decoder_enabled() == (std::endian::native == std::endian::little),
                "ordinary decoder policy linked");
#endif
        // Direct canonical encoder/restart anchors, including every ID width
        // transition and the largest valid zigzag magnitudes in both roles.
        const std::array<Id,15> keys{
            1,2,126,127,128,129,16383,16384,2097151,2097152,
            268435455,268435456,4294967293U,4294967294U,4294967295U};
        std::vector<Pair> pairs;
        for (Id k : keys) for (Id v : keys) pairs.emplace_back(k,v);
        for (Id v=1; v<=2051; ++v) pairs.emplace_back(777U,v);
        std::sort(pairs.begin(),pairs.end());
        pairs.erase(std::unique(pairs.begin(),pairs.end()),pairs.end());
        for (bool os : {false,true}) {
            const auto direction=Graph::encode(pairs,os);
            require(direction.blocks.size()>=3,"direct multiple fixed chunks");
            std::size_t first=0;
            for (const auto& block:direction.blocks) {
                require(block.object_first==os && block.size<=1024,"direct orientation and chunk");
                require(block.restarts.size()==(block.size+7)/8,"exact restart count");
                for (std::size_t a=0;a<block.restarts.size();++a) {
                    const auto expected=pairs.at(first+a*8);
                    QueryProfile::Scan full{};
                    require(block.at(a*8,&full)==expected,"ordinary pair restart");
#ifdef TRIPLEBIT_TEST_RESIDENT_RESTART_KEY
                    QueryProfile::Scan fast{};
                    require(block.resident_restart_key(a,&fast)==expected.first,"key-only exact restart");
                    require(fast.decoded_bytes==width(expected.first)&&fast.decoded_bytes<full.decoded_bytes,
                            "key-only logical consumed bytes");
#endif
                }
                first+=block.size;
            }
            require(first==pairs.size(),"complete direct chunk coverage");

            // Complete decode remains the validator. A malformed opposite
            // endpoint must be rejected, even when its key is well formed.
            const auto role=os?128U:0U;
            std::vector<std::vector<std::uint8_t>> bad;
            std::vector<std::uint8_t> b;
            append(b,1,role); bad.push_back(b); // missing opposite role
            append(b,0,role^128U); b.push_back(static_cast<std::uint8_t>(role^128U));
            bad.push_back(b); // noncanonical delta
            b.clear();append(b,1,role);append(b,1,role^128U);bad.push_back(b); // invalid zero value
            b.clear();append(b,1,role);append(b,2ULL*std::numeric_limits<Id>::max()+1,role^128U);bad.push_back(b);
            b.clear();append(b,0,role);append(b,0,role^128U);bad.push_back(b); // zero key
            b.clear();append(b,1,role);for(int i=0;i<6;++i)b.push_back(static_cast<std::uint8_t>(127+(role^128U)));
            bad.push_back(b); // overlong opposite role
            for(const auto& bytes:bad) {
                Graph::Block block; block.object_first=os; block.bytes=bytes;
                bool rejected=false; std::size_t offset=0;
                try {(void)block.decode(offset);}
                catch(const std::runtime_error&) { rejected=true; }
                require(rejected,"malformed complete pair rejection");
            }
        }
    }
};
} // namespace triplebit::detail

namespace {
using triplebit::detail::Graph;
using triplebit::detail::Triple;
using triplebit::QueryProfile;

std::uint64_t pair_width(Pair p) {
    const auto d=static_cast<std::int64_t>(p.second)-p.first;
    const auto z=d<0 ? -2*d-1 : 2*d;
    return width(p.first)+width(static_cast<std::uint64_t>(z));
}

// Independent decoded-work oracle: operates on sorted decoded pair vectors
// and radix-length counts, with no compressed data, Block, or read_id access.
struct Work { std::uint64_t baseline=0, candidate=0, anchors=0; };
Work counter(const std::vector<Pair>& pairs, Id k) {
    Work w;
    constexpr std::size_t R=8,B=1024;
    for(std::size_t first=0;first<pairs.size();first+=B) {
        const auto n=std::min(B,pairs.size()-first);
        const auto at=[&](std::size_t i){return pairs.at(first+i);};
        if(k<at(0).first||k>at(n-1).first)continue;
        const auto consume=[&](std::size_t lo,std::size_t hi) {
            for(;lo<hi;++lo){const auto p=pair_width(at(lo));w.baseline+=p;w.candidate+=p;}
        };
        const auto seek=[&](std::size_t lo,std::size_t hi,bool upper){
            if(lo==hi)return lo;
            const auto before=[&](Id key){return upper?key<=k:key<k;};
            auto a=(lo+R-1)/R,b=(hi+R-1)/R;
            while(a<b){
                const auto m=a+(b-a)/2;
                const auto p=at(m*R);
                w.baseline+=pair_width(p);w.candidate+=width(p.first);++w.anchors;
                if(before(p.first))a=m+1;else b=m;
            }
            const auto finish=std::min(hi,a*R);
            auto row=a==0?lo:std::max(lo,(a-1)*R);
            if(row==finish)return finish;
            consume(row/R*R,row);
            for(;row<finish;++row){
                consume(row,row+1);
                if(!before(at(row).first))break;
            }
            return row;
        };
        auto row=std::size_t{0},end=n;
        if(at(0).first<k)row=seek(row,end,false);
        if(at(n-1).first>k)end=seek(row,end,true);
        const auto expected_lo=std::lower_bound(pairs.begin()+first,pairs.begin()+first+n,k,
            [](Pair p,Id key){return p.first<key;})-(pairs.begin()+first);
        const auto expected_hi=std::upper_bound(pairs.begin()+first,pairs.begin()+first+n,k,
            [](Id key,Pair p){return key<p.first;})-(pairs.begin()+first);
        require(row==static_cast<std::size_t>(expected_lo)&&end==static_cast<std::size_t>(expected_hi),
                "counter model independent bisect bounds");
        if(row<end)consume(row/R*R,end); // Cursor reopens matching restart prefix, then emits
    }
    return w;
}

std::string iri(const char* ns,unsigned i){return "<urn:rkey:"+std::string(ns)+":"+std::to_string(i)+">";}
struct Raw {std::string s,p,o;};
std::vector<Triple> query(Graph::Cursor& cursor,const Graph& graph,Triple pattern,QueryProfile::Scan* stats=nullptr) {
    cursor.reset(graph,pattern,false,stats);
    std::vector<Triple> actual; Triple t{};
    while(cursor.next(t))actual.push_back(t);
    std::sort(actual.begin(),actual.end());
    return actual;
}
std::vector<Triple> expected(const std::vector<Triple>& triples,Triple p){
    std::vector<Triple> out;
    for(const auto& t:triples)if((!p[0]||p[0]==t[0])&&(!p[1]||p[1]==t[1])&&(!p[2]||p[2]==t[2]))
        out.push_back(t);
    return out;
}
std::vector<Pair> direction(const std::vector<Triple>& triples,Id p,bool os){
    std::vector<Pair> rows;
    for(const auto& t:triples)if(t[1]==p)rows.emplace_back(t[os?2:0],t[os?0:2]);
    std::sort(rows.begin(),rows.end());return rows;
}
std::uint64_t work_base=0,work_candidate=0,work_actual=0,probes=0,controls=0;

void fixture(bool os) {
    constexpr unsigned limit=2100,heavy=1000;
    const std::string p="<urn:rkey:target>",same="<urn:rkey:same>",seed="<urn:rkey:seed>",seed2="<urn:rkey:seed2>";
    std::ostringstream input;std::vector<Raw> raw;
    const auto add=[&](std::string k,const std::string& pred,std::string v){
        if(os)std::swap(k,v);
        input<<k<<' '<<pred<<' '<<v<<" .\n";
        raw.push_back({std::move(k),pred,std::move(v)});
    };
    // Intern both key and value vocabularies through disjoint predicates.
    // Odd keys remain present elsewhere but absent from the target bucket.
    for(unsigned i=0;i<=limit;++i)add(iri("k",i),seed,"<urn:rkey:seed-hub>");
    for(unsigned i=0;i<=4400;++i)add("<urn:rkey:seed2-hub>",seed2,iri("v",i));
    for(unsigned i=0;i<=limit;i+=2)add(iri("k",i),p,iri("v",i));
    for(unsigned i=0;i<1300;++i)add(iri("k",heavy),p,iri("v",3000+i));
    add(iri("k",heavy),p,iri("v",3000)); // RDF duplicate must remain one row
    for(unsigned i=0;i<1033;++i)add(iri("k",heavy),same,iri("v",i));
    const std::array<unsigned,11> sizes{1,7,8,9,15,16,17,1023,1024,1025,1033};
    for(unsigned n:sizes)for(unsigned i=0;i<n;++i)add(iri("k",2*i),iri("tiny",n),iri("v",i));
    std::istringstream source(input.str());const auto graph=Graph::build(source);
    require(!graph.on_disk(),"resident graph");
    std::set<Triple> unique;
    for(const auto& r:raw){
        Triple t{graph.lookup(r.s),graph.lookup(r.p),graph.lookup(r.o)};
        require(t[0]&&t[1]&&t[2],"fixture ID exists");
        unique.insert(t);
    }
    const std::vector<Triple> triples(unique.begin(),unique.end());
    require(graph.size()==triples.size(),"graph duplicate semantics");
    Graph::Cursor cursor;
    const auto one=[&](Id pred,Id k,const std::vector<Pair>& pairs,bool low_benefit=false){
        const Triple f=os?Triple{0,pred,k}:Triple{k,pred,0};
        QueryProfile::Scan stats{};
        const auto actual=query(cursor,graph,f,&stats);
        require(actual==expected(triples,f),"single bound exact sorted bag");
        const auto model=counter(pairs,k);
#ifdef TRIPLEBIT_TEST_RESIDENT_RESTART_KEY
        require(stats.decoded_bytes==model.candidate,"candidate exact decoded-byte witness");
#else
        require(stats.decoded_bytes==model.baseline,"default exact full-anchor byte witness");
#endif
        require(model.candidate<=model.baseline,"logical byte count cannot grow");
        if(low_benefit)require(model.anchors==0&&model.candidate==model.baseline,"all-same-key no-anchor control");
        work_base+=model.baseline;work_candidate+=model.candidate;work_actual+=stats.decoded_bytes;++probes;
        // Also independently exercise the batch wrapper for one repeated-key span.
        if(actual.size()>1024) {
            cursor.reset(graph,f,false);Graph::Cursor::Batch batch;std::vector<Triple> b;
            while(cursor.next_batch(batch,63))for(std::size_t j=0;j<batch.size;++j)
                b.push_back({batch.columns[0][j],batch.columns[1][j],batch.columns[2][j]});
            std::sort(b.begin(),b.end());require(b==actual,"batch exact duplicate-key span");
        }
    };
    const auto main=graph.lookup(p),all=graph.lookup(same);
    const auto pairs=direction(triples,main,os),same_pairs=direction(triples,all,os);
    require(pairs.size()==2351,"main count including heavy span");
    for(unsigned k:{0U,1U,2U,7U,8U,9U,15U,16U,17U,998U,999U,1000U,1001U,1022U,1023U,1024U,1025U,1026U,2046U,2047U,2048U,2049U,2099U,2100U})
        one(main,graph.lookup(iri("k",k)),pairs);
    for(unsigned k=0;k<=limit;k+=37)one(main,graph.lookup(iri("k",k)),pairs);
    one(all,graph.lookup(iri("k",heavy)),same_pairs,true);
    for(unsigned n:sizes) {
        const auto pred=graph.lookup(iri("tiny",n));const auto rows=direction(triples,pred,os);
        for(unsigned k:{0U,1U,2U,7U,8U,9U,2*(n-1),2*n-1})
            one(pred,graph.lookup(iri("k",k)),rows);
    }
    require(query(cursor,graph,{0,main,0})==expected(triples,{0,main,0}),"full scan control");++controls;
    // Both-bound exact hit/miss and missing key. Regardless of orientation
    // choice, the implementation must retain complete lexicographic comparison.
    for(const auto kv:std::array<Pair,9>{{{0,0},{0,1},{7,7},{998,998},{1000,3000},{1000,4299},
                                          {1000,2999},{2100,2100},{2100,2099}}}){
        const auto k=graph.lookup(iri("k",kv.first)),v=graph.lookup(iri("v",kv.second));
        const Triple f=os?Triple{v,main,k}:Triple{k,main,v};
        require(query(cursor,graph,f)==expected(triples,f),"both-bound exact hit/miss");++controls;
    }
    // Variable predicate and missing key must not change selected bags.
    for(unsigned k:{1U,1000U,2100U}){
        const auto id=graph.lookup(iri("k",k));const Triple f=os?Triple{0,0,id}:Triple{id,0,0};
        require(query(cursor,graph,f)==expected(triples,f),"variable predicate exact bag");++controls;
    }
}
} // namespace

int main(){
    triplebit::detail::ResidentRestartKeyTestAccess::direct();
    fixture(false);fixture(true);
    require(work_base>work_candidate&&probes>300,"fixture exercises real anchor savings");
    std::cout<<"Resident restart key correctness; single_bound_probes="<<probes
             <<" controls="<<controls<<" baseline_model_decoded_bytes="<<work_base
             <<" candidate_model_decoded_bytes="<<work_candidate<<" actual_decoded_bytes="<<work_actual
#ifdef TRIPLEBIT_TEST_RESIDENT_RESTART_KEY
             <<" policy=key-only"
#else
             <<" policy=full-pair"
#endif
             <<" (not timing)\n";
}
