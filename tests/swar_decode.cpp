// Permanent direct decoder oracle. No public API, timing or benchmark.
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace triplebit::detail {
struct SwarDecodeOutcome {
    std::optional<Pair> pair;
    std::string error;
    std::size_t offset = 0;
    bool operator==(const SwarDecodeOutcome&) const = default;
};

struct SwarDecodeTestAccess {
    static bool word_decoder_enabled() noexcept { return Graph::Block::word_decoder_enabled(); }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
    template<class Check>
    static void check_rebase(const std::vector<Pair>& pairs,bool reversed,bool relative,const Check& check){
        const auto raw=Graph::encode(pairs,reversed,false);
        const auto opt=Graph::encode(pairs,reversed,true);
        check(raw.blocks.size()==1&&opt.blocks.size()==1,"BKR fixed one block");
        const auto& a=raw.blocks.front();const auto& b=opt.blocks.front();
        check(!a.bkr_relative&&b.bkr_relative==relative&&a.size==b.size&&
              a.min_key==b.min_key&&a.max_key==b.max_key&&a.object_first==b.object_first,
              "BKR unchanged headers and admission");
        if(relative){
            check(!b.bytes.empty()&&b.bytes.front()==(reversed?0x80U:0U),"BKR relative first key exactly zero in both roles");
            const auto copy=b.bytes;
            check(b.bytes.size()+b.size<=a.bytes.size()&&b.legacy_bytes()==a.bytes&&b.bytes==copy,
                  "BKR guaranteed per-row saving and exact nonmutating legacy bytes");
        }else check(a.bytes==b.bytes&&a.restarts==b.restarts,"BKR fallback raw identical");
        std::size_t ao=0,bo=0;
        for(std::size_t i=0;i<pairs.size();++i){
            check(a.decode(ao)==pairs[i]&&b.decode(bo)==pairs[i]&&b.at(i)==pairs[i],
                  "BKR both orientations sequential and restart exact");
        }
        check(ao==a.bytes.size()&&bo==b.bytes.size(),"BKR exact EOF");
        if(relative){
            auto bad=b;bad.min_key=0;std::size_t off=0;bool failed=false;
            try{(void)bad.decode(off);}catch(const std::runtime_error&){failed=true;}
            check(failed,"BKR zero base rejected");
            bad=b;bad.restarts[0]=1;failed=false;
            try{(void)bad.legacy_bytes();}catch(const std::logic_error&){failed=true;}
            check(failed,"BKR malformed restart rejected before persistence");
            bad=b;bad.max_key=bad.min_key-1;off=0;failed=false;
            try{(void)bad.decode(off);}catch(const std::runtime_error&){failed=true;}
            check(failed,"BKR invalid range rejected before addition");
        }
    }
#endif
    static SwarDecodeOutcome decode(bool object_first, const std::vector<std::uint8_t>& bytes,
                                    std::size_t offset) {
        Graph::Block block;
        block.object_first = object_first;
        block.bytes = bytes;
        SwarDecodeOutcome out;
        try { out.pair = block.decode(offset); }
        catch (const std::runtime_error& e) { out.error = e.what(); }
        out.offset = offset;
        return out;
    }
    template<class Check, class Encode>
    static std::size_t direction(const std::vector<Pair>& pairs, bool object_first,
                                 const Check& check, const Encode& encode) {
        const auto direction = Graph::encode(pairs, object_first);
        std::size_t first = 0;
        const auto expected_blocks = (pairs.size() + 1023) / 1024;
        check(direction.blocks.size() == expected_blocks, "fixed 1024-row chunks");
        for (const auto& block : direction.blocks) {
            std::vector<std::uint8_t> expected;
            std::vector<std::uint16_t> restarts;
            std::vector<std::size_t> ends;
            const auto last = first + std::min<std::size_t>(1024, pairs.size() - first);
            check(block.size == last - first && block.object_first == object_first &&
                  block.min_key == pairs[first].first && block.max_key == pairs[last-1].first,
                  "direction block identity");
            for (auto i = first; i < last; ++i) {
                if ((i-first) % 8 == 0) restarts.push_back(static_cast<std::uint16_t>(expected.size()));
                const auto [key,value] = pairs[i];
                const auto role = object_first ? 128U : 0U;
                encode(expected,key,role);
                const auto diff = static_cast<std::int64_t>(value)-key;
                const auto zigzag = diff < 0 ?
                    static_cast<std::uint64_t>(-diff)*2-1 : static_cast<std::uint64_t>(diff)*2;
                encode(expected,zigzag,role^128U);
                ends.push_back(expected.size());
            }
            check(block.bytes == expected && block.restarts == restarts, "exact byte/restart format");
            std::size_t offset = 0;
            for (auto i = first; i < last; ++i) {
                const auto row = i-first;
                check(block.decode(offset) == pairs[i] && offset == ends[row], "sequential decode/offset");
                QueryProfile::Scan profile{};
                check(block.at(row,&profile) == pairs[i] &&
                      profile.decoded_bytes == ends[row]-restarts[row/8], "restart seek and exact bytes");
            }
            check(offset == block.bytes.size(), "exact block EOF");
            first = last;
        }
        check(first == pairs.size(), "full chunk count");
        return first;
    }
};
}  // namespace triplebit::detail

namespace {
using triplebit::Id;
using triplebit::Pair;
using triplebit::detail::SwarDecodeOutcome;
using triplebit::detail::SwarDecodeTestAccess;
using Bytes = std::vector<std::uint8_t>;

void require(bool passed, const char* message) {
    if (!passed) throw std::runtime_error(message);
}

// Independent role-run reader: determine run length first, then reconstruct
// value using radix powers (not word load/masks or scalar product loop).
std::uint64_t reference_id(const Bytes& bytes, std::size_t& off, unsigned role) {
    if (off == bytes.size() || (bytes[off] / 128U) * 128U != role)
        throw std::runtime_error("invalid Triple Matrix ID encoding");
    std::size_t end = off;
    while (end < bytes.size() && (bytes[end] / 128U) * 128U == role && end - off <= 5) ++end;
    const auto length = end - off;
    if (length > 5) {
        off += 5;
        throw std::runtime_error("invalid Triple Matrix ID encoding");
    }
    std::uint64_t result = 0, factor = 1;
    for (auto i=off; i<end; ++i) {
        result += (bytes[i] % 128U) * factor;
        factor *= 128;
    }
    off = end;
    if (length > 1 && bytes[end-1] % 128U == 0)
        throw std::runtime_error("invalid Triple Matrix ID value");
    return result;
}
SwarDecodeOutcome reference(bool object_first, const Bytes& bytes, std::size_t offset) {
    SwarDecodeOutcome out;
    try {
        const auto role = object_first ? 128U : 0U;
        const auto key = reference_id(bytes,offset,role);
        const auto zig = reference_id(bytes,offset,role^128U);
        constexpr auto max = std::numeric_limits<Id>::max();
        if (key == 0 || key > max || zig > 2*std::uint64_t{max})
            throw std::runtime_error("invalid Triple Matrix ID value");
        const auto diff = zig % 2 == 0 ?
            static_cast<std::int64_t>(zig/2) : -static_cast<std::int64_t>((zig+1)/2);
        const auto value = static_cast<std::int64_t>(key) + diff;
        if (value <= 0 || value > max)
            throw std::runtime_error("invalid Triple Matrix ID delta");
        out.pair = Pair{static_cast<Id>(key),static_cast<Id>(value)};
    } catch (const std::runtime_error& e) { out.error = e.what(); }
    out.offset = offset;
    return out;
}
void encode(Bytes& bytes, std::uint64_t number, unsigned role) {
    do {
        bytes.push_back(static_cast<std::uint8_t>(number % 128U + role));
        number /= 128U;
    } while (number != 0);
}
std::uint64_t checked_cases = 0, accepted = 0, rejected = 0;
void check(bool object_first, const Bytes& bytes, std::size_t start) {
    require(start <= bytes.size(), "fixture start bounds");
    const auto a = reference(object_first,bytes,start);
    const auto b = SwarDecodeTestAccess::decode(object_first,bytes,start);
    require(a == b, "exact reference pair/error/offset");
    ++checked_cases;
    if (a.pair) ++accepted;
    else ++rejected;
}
void boundary_matrix() {
    constexpr std::array<std::uint64_t,20> keys{
        0,1,2,63,126,127,128,129,16383,16384,16385,2097151,2097152,2097153,
        268435455,268435456,268435457,4294967295ULL,4294967296ULL,(1ULL<<35)-1};
    constexpr std::array<std::uint64_t,22> deltas{
        0,1,2,3,126,127,128,129,16383,16384,16385,2097151,2097152,2097153,
        268435455,268435456,268435457,4294967295ULL,4294967296ULL,
        8589934589ULL,8589934590ULL,8589934591ULL};
    for (bool object_first : {false,true}) {
        const auto role = object_first ? 128U : 0U;
        for (auto key:keys) for(auto delta:deltas)
            for(std::size_t prefix=0;prefix<8;++prefix)
                for(std::size_t suffix=0;suffix<=9;++suffix) {
                    Bytes bytes(prefix,0x55);
                    encode(bytes,key,role);
                    encode(bytes,delta,role^128U);
                    // A following key's first byte terminates the delta.
                    // Suffix covers 0..9 available bytes beyond the pair.
                    for(std::size_t i=0;i<suffix;++i)
                        bytes.push_back(static_cast<std::uint8_t>((i+3)%128+role));
                    check(object_first,bytes,prefix);
                }
    }
}
void malformed_matrix() {
    // Explicit nonminimal runs, overlength runs, wrong/missing roles,
    // and pair ending in every tail length (including offset==size).
    for(bool object_first:{false,true}) {
        const auto role=object_first ? 128U : 0U;
        for(std::size_t prefix=0;prefix<8;++prefix)
            for(std::size_t run=0;run<=9;++run)
                for(std::size_t suffix=0;suffix<=9;++suffix) {
                    for(bool malformed_delta:{false,true}) {
                        Bytes bytes(prefix,0x5a);
                        if(malformed_delta)encode(bytes,1,role);
                        const auto bad_role=malformed_delta ? role^128U : role;
                        for(std::size_t i=0;i<run;++i)
                            bytes.push_back(static_cast<std::uint8_t>((i+1==run ? 0 : 1)+bad_role));
                        for(std::size_t i=0;i<suffix;++i)
                            bytes.push_back(static_cast<std::uint8_t>((i+1)%128+(bad_role^128U)));
                        check(object_first,bytes,prefix);
                    }
                }
    }
    std::mt19937 random(0x5a17U);
    for(std::size_t i=0;i<16384;++i) {
        Bytes bytes(random()%25U);
        for(auto& byte:bytes)byte=static_cast<std::uint8_t>(random()&0xffU);
        const auto prefix=static_cast<std::size_t>(random()%(bytes.size()+1));
        check(false,bytes,prefix);
        check(true,bytes,prefix);
    }
}
}  // namespace

int main() {
    try {
#ifdef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
        constexpr bool expected_word = false;
#else
        constexpr bool expected_word = std::endian::native == std::endian::little;
#endif
        // The witness lives in storage.cpp, not in this test TU. In
        // particular, a forced-scalar test accidentally linked with the
        // default storage object fails on the little-endian CI hosts.
        require(SwarDecodeTestAccess::word_decoder_enabled() == expected_word, "linked decoder policy");
        boundary_matrix();
        malformed_matrix();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_BKR_KEY_REBASE
        for(bool reverse:{false,true}){
            std::vector<Pair> dense,low,tiny,scatter,wide;
            constexpr Id max=std::numeric_limits<Id>::max();
            for(Id i=0;i<1024;++i){
                dense.emplace_back(1000000+i,1000001+i);
                low.emplace_back(1+i,2+i);
                scatter.emplace_back(1+i*1000000,2+i);
                wide.emplace_back(max-1023+i,i+1);
                if(i<32)tiny.emplace_back(1000000+i,1000001+i);
            }
            SwarDecodeTestAccess::check_rebase(dense,reverse,true,require);
            SwarDecodeTestAccess::check_rebase(low,reverse,false,require);
            SwarDecodeTestAccess::check_rebase(scatter,reverse,false,require);
            SwarDecodeTestAccess::check_rebase(tiny,reverse,false,require);
            SwarDecodeTestAccess::check_rebase(wide,reverse,true,require);
        }
        std::cout<<"PASS BKR role codec, widened maximum IDs, relative zero, raw transcode, restart/error/fallback\n";
#endif
        require(accepted>0&&rejected>0&&checked_cases==106368,"exact differential case inventory");
        std::vector<Pair> pairs;
        for(Id i=1;i<=2051;++i)
            pairs.emplace_back(i,i%2 ? std::numeric_limits<Id>::max()-i : 1);
        std::vector<Pair> inverse;
        for(auto [s,o]:pairs)inverse.emplace_back(o,s);
        std::sort(inverse.begin(),inverse.end());
        require(SwarDecodeTestAccess::direction(pairs,false,require,encode)==2051&&
                SwarDecodeTestAccess::direction(inverse,true,require,encode)==2051,"SO/OS exact row inventory");
#ifdef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
        std::cout << "PASS forced-scalar";
#else
        std::cout << (expected_word ? "PASS default-word" : "PASS portable-scalar");
#endif
        std::cout << " cases=" << checked_cases << " accepted=" << accepted
                  << " rejected=" << rejected << " SO=2051 OS=2051\n";
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
