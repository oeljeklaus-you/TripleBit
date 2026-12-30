#pragma once
#include "apc_payload_pool_reference.hpp"
#include "storage/graph.hpp"
#include <algorithm>
#include <iostream>
#include <vector>
namespace triplebit::detail {
struct ApcBlockCodecTestAccess {
    struct Wire {std::vector<std::uint8_t> bytes;std::vector<std::uint16_t> restarts;};
    static Wire vector_wire(const std::vector<Pair>& rows,bool os){
        auto d=Graph::encode(rows,os);
        if(d.blocks.size()!=1)throw std::runtime_error("APC exact vector one block");
        const auto& b=d.blocks.front();
        if(b.size!=rows.size()||b.min_key!=rows.front().first||b.max_key!=rows.back().first||b.object_first!=os)
            throw std::runtime_error("APC exact vector metadata");
        for(std::size_t i=0;i<rows.size();++i)if(b.at(i)!=rows[i])throw std::runtime_error("APC exact vector rows");
        return {b.bytes,b.restarts};
    }
};
}
namespace triplebit::experimental::apc_pool_reference {
inline void exact_block_codec_trial(){
    namespace c=triplebit::detail::apc_block_codec;
    using A=triplebit::detail::ApcBlockCodecTestAccess;
    constexpr Id max=std::numeric_limits<Id>::max();
    auto output=std::make_shared<Outcome>();auto pool=Pool::create(output);
    unsigned blocks=0,checks=0,invalid=0;
    std::optional<Pool::CodecSlice> stale;
    for(const auto size:{1u,7u,8u,9u,1023u,1024u})for(bool os:{false,true}){
        std::vector<Pair> rows;rows.reserve(size);
        for(unsigned i=0;i<size;++i){
            const Pair v{i+1u,i%2?i+1u:max-i};
            rows.push_back(os?Pair{v.second,v.first}:v);
        }
        // Extreme negative delta and positive delta represented naturally by
        // the two orientations; exact max ID in the first row.
        std::sort(rows.begin(),rows.end());
        const auto wire=A::vector_wire(rows,os);
        // Independent canonical byte oracle: division by 128, not shared sink.
        std::vector<std::uint8_t> expected;std::vector<std::uint16_t> restarts;
        const auto id=[&](std::uint64_t v,unsigned role){do{expected.push_back(static_cast<std::uint8_t>(v%128+role));v/=128;}while(v);};
        for(std::size_t i=0;i<rows.size();++i){
            if(i%8==0)restarts.push_back(static_cast<std::uint16_t>(expected.size()));
            const auto [a,b]=rows[i];
            id(a,os?128:0);
            id(b>=a?2ull*(std::uint64_t(b)-a):2ull*(std::uint64_t(a)-b)-1,os?0:128);
        }
        need(wire.bytes==expected&&wire.restarts==restarts,"APC independent canonical vector wire");
        auto t=pool->reserve();auto slice=t.build_codec(rows,os);
        t.seal();auto lease=t.publish();
        lease->verify_codec(slice,rows,os,expected,restarts);
        if(stale){bool refused=false;try{lease->verify_codec(*stale,rows,os,expected,restarts);}catch(const Invalid&){refused=true;}
            need(refused,"APC exact stale codec epoch");++invalid;}
        stale.emplace(slice);++blocks;checks+=static_cast<unsigned>(rows.size());
    }
    {
        auto t=pool->reserve();bool refused=false;
        try{(void)t.build_codec({},false);}catch(const std::length_error&){refused=true;}need(refused,"APC empty block refusal");++invalid;
        std::array<Pair,1025> oversized{};refused=false;
        try{(void)t.build_codec(oversized,false);}catch(const std::length_error&){refused=true;}need(refused,"APC oversized block refusal");++invalid;
        std::array<Pair,2> duplicate{{{1,2},{1,2}}};refused=false;
        try{(void)t.build_codec(duplicate,false);}catch(const std::invalid_argument&){refused=true;}need(refused,"APC duplicate block refusal");++invalid;
        std::array<Pair,1> zero{{{0,1}}};refused=false;
        try{(void)t.build_codec(zero,false);}catch(const std::invalid_argument&){refused=true;}need(refused,"APC zero ID refusal");++invalid;
        std::stop_source stopped;stopped.request_stop();std::array<Pair,1> ok{{{1,1}}};refused=false;
        try{(void)t.build_codec(ok,false,stopped.get_token());}catch(const std::runtime_error&){refused=true;}
        need(refused&&pool->snapshot().phases[t.token().slot()]==Pool::Phase::Reserved,"APC pre-cancel before payload allocation");++invalid;
    }
    {
        auto t=pool->reserve();(void)t.allocate(pool->slab()-1,1,1);
        std::array<Pair,1> ok{{{1,1}}};bool refused=false;
        try{(void)t.build_codec(ok,false);}catch(const Bound&){refused=true;}
        need(refused,"APC exact slab exhaustion before placement");++invalid;
    }
    {
        std::array<Pair,1> ok{{{1,1}}};std::array<std::uint8_t,2> wire{{1,128}};
        std::array<std::uint16_t,1> restarts{{0}};
        auto a=pool->reserve();auto first=a.build_codec(ok,false);a.seal();auto pin=a.publish();
        auto b=pool->reserve();auto second=b.build_codec(ok,false);b.seal();auto other=b.publish();
        bool refused=false;
        try{pin->verify_codec(second,ok,false,wire,restarts);}catch(const Invalid&){refused=true;}
        need(refused,"APC distinct live physical ownership");++invalid;
        other->verify_codec(second,ok,false,wire,restarts);pin->verify_codec(first,ok,false,wire,restarts);
    }
    // Exact malformed bytes and offsets; never probe memory faults.
    const auto malformed=[&](std::initializer_list<std::uint8_t> xs,std::size_t expected){
        std::size_t off=0;bool refused=false;
        try{(void)c::decode({xs.begin(),xs.size()},off,false);}catch(const std::runtime_error&){refused=true;}
        need(refused&&off==expected,"APC strict malformed byte offset");++invalid;
    };
    malformed({0x81},0); // wrong initial role
    malformed({1},1); // missing delta
    malformed({1,0x00,0x81},2); // noncanonical zero high key byte
    malformed({1,1,1,1,1,1,0x81},5); // too many key bytes
    malformed({1,0x81},2); // delta would produce zero
    malformed({0,0x80},2); // key zero
    malformed({0x7f,0x7f,0x7f,0x7f,0x1f,0x80},6); // key exceeds uint32
    c::FixedSink<std::uint8_t,1> fixed;fixed.push_back(1);bool refused=false;
    try{fixed.push_back(2);}catch(const std::length_error&){refused=true;}
    need(refused&&fixed.size()==1&&fixed.data[0]==1,"APC capacity no overwrite");++invalid;
    need(pool->snapshot().reserved==0&&pool->snapshot().retained==0&&pool->snapshot().tickets==0,"APC codec final pool credits");
    pool.reset();need(output->unmap_ok==1&&output->unmap_error==0,"APC codec final unmap");
    std::cout<<"APC_BLOCK_CODEC_REFERENCE "<<blocks<<' '<<checks<<' '<<invalid<<' '<<sizeof(c::Payload)<<' '<<alignof(c::Payload)
             <<" private block codec only; no owner publication or timing\n";
}
}
