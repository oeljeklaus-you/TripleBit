#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <vector>
#ifndef TRIPLEBIT_PRIVATE_INITIAL_BUILD_RESTART_RESERVE
#error exact initial restart reserve mode required
#endif
static_assert(TRIPLEBIT_PRIVATE_INITIAL_BUILD_RESTART_RESERVE==0||TRIPLEBIT_PRIVATE_INITIAL_BUILD_RESTART_RESERVE==1);
namespace triplebit::detail {
struct SwarDecodeTestAccess {
    static void need(bool x){if(!x)throw std::runtime_error("restart fixture mismatch");}
    static void append(std::vector<std::uint8_t>& out,std::uint64_t n,unsigned role){do{out.push_back(static_cast<std::uint8_t>((n%128U)|role));n/=128U;}while(n);}
    static void validate(unsigned k,std::vector<Pair> rows,bool object_first){
        if(object_first){for(auto& [s,o]:rows)std::swap(s,o);std::sort(rows.begin(),rows.end());}
        auto legacy=Graph::encode(rows,object_first),candidate=Graph::encode_initial(rows,object_first);
        need(legacy.blocks.size()==candidate.blocks.size()&&candidate.blocks.size()==rows.size()/1024+(rows.size()%1024!=0));
        std::size_t cursor=0,restart_count=0,encoded_count=0;
        for(std::size_t i=0;i<candidate.blocks.size();++i){
            auto& a=legacy.blocks[i];auto& b=candidate.blocks[i];const auto take=std::min<std::size_t>(1024,rows.size()-cursor);
            need(a.min_key==b.min_key&&a.max_key==b.max_key&&b.min_key==rows[cursor].first&&b.max_key==rows[cursor+take-1].first&&a.size==b.size&&b.size==take&&a.object_first==b.object_first&&b.object_first==object_first);
            std::vector<std::uint8_t> bytes;std::vector<std::uint16_t> restarts;
            unsigned role=object_first?128U:0U;
            for(std::size_t j=0;j<take;++j){
                if(j%8==0){need(bytes.size()<=std::numeric_limits<std::uint16_t>::max());restarts.push_back(static_cast<std::uint16_t>(bytes.size()));}
                auto [key,value]=rows[cursor+j];append(bytes,key,role);
                auto d=static_cast<std::int64_t>(value)-key;append(bytes,static_cast<std::uint64_t>(d<0?-2*d-1:2*d),role^128U);
            }
            need(a.bytes==b.bytes&&b.bytes==bytes&&a.restarts==b.restarts&&b.restarts==restarts&&b.restarts.size()==take/8+(take%8!=0)&&b.restarts.capacity()>=b.restarts.size());
            std::size_t off=0;for(std::size_t j=0;j<take;++j)need(b.decode(off)==rows[cursor+j]);need(off==bytes.size());
            cursor+=take;restart_count+=restarts.size();encoded_count+=bytes.size();
        }
        need(cursor==rows.size()&&legacy.index.size()==candidate.index.size());
        for(std::size_t i=0;i<legacy.index.size();++i){
            auto& a=legacy.index[i];auto& b=candidate.index[i];need(a.count==b.count);
            for(std::size_t j=0;j<a.count;++j){auto& x=a.segments[j];auto& y=b.segments[j];need(x.last_key==y.last_key&&x.first==y.first&&x.end==y.end&&x.origin==y.origin&&x.slope==y.slope&&x.intercept==y.intercept&&x.min_error==y.min_error&&x.max_error==y.max_error);}
        }
        for(Id key: {Id{1},Id{2},Id{1024},std::numeric_limits<Id>::max()})need(legacy.chunk_range(key)==candidate.chunk_range(key));
        std::cout<<"restart "<<k<<' '<<rows.size()<<' '<<object_first<<' '<<candidate.blocks.size()<<' '<<restart_count<<' '<<encoded_count<<"\n";
    }
    static int run(){
        // Include >=8 chunks to exercise learned chunk indexes as well as partial/restart edges.
        const std::array<unsigned,12> counts={0,1,7,8,9,127,128,129,1023,1024,1025,2049};
        for(unsigned i=0;i<counts.size();++i){
            std::vector<Pair> rows;for(unsigned j=0;j<counts[i];++j)rows.emplace_back(static_cast<Id>(j+1),j%3==0?std::numeric_limits<Id>::max():static_cast<Id>(1+(j*17)%4096));
            validate(i*2,rows,false);validate(i*2+1,rows,true);
        }
        std::vector<Pair> learned;
        for(unsigned j=0;j<8193;++j)learned.emplace_back(static_cast<Id>(j+1),j%3==0?std::numeric_limits<Id>::max():static_cast<Id>(1+(j*17)%4096));
        validate(24,learned,false);validate(25,learned,true);
        // Actual natural fresh build route, not only the direct encode test.
        std::ostringstream text;for(unsigned i=0;i<1025;++i)text<<"<s"<<i<<"> <p> <o"<<i%7<<"> .\n";
        std::istringstream input(text.str());auto graph=Graph::build(input);need(graph.size()==1025&&graph.buckets_.size()==1);
        auto& bucket=graph.buckets_.begin()->second;need(bucket.so.blocks.size()==2&&bucket.os.blocks.size()==2&&bucket.so.blocks[0].restarts.size()==128&&bucket.so.blocks[1].restarts.size()==1&&bucket.os.blocks[0].restarts.size()==128&&bucket.os.blocks[1].restarts.size()==1);
        std::cout<<"natural 1025 2 2 129 129\n";return 0;
    }
};
}
int main(){try{return triplebit::detail::SwarDecodeTestAccess::run();}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
