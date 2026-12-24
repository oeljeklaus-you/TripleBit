#define ReplayTermCache LinearReplayTermCache
#include "linear-replay-term-cache.hpp"
#undef ReplayTermCache
#include "storage/replay_term_cache.hpp"
#include <algorithm>
#include <chrono>
#include <ctime>
#include <iostream>
#include <random>
#include <string>
#include <vector>
#include <stdexcept>

struct Result { std::uint64_t hits=0, checksum=0; bool operator==(const Result&) const=default; };
template<class Cache>
Result bench(const std::vector<std::string>& keys,const std::vector<unsigned>& trace,std::string_view mode,std::string_view arm) {
    const auto start=std::chrono::steady_clock::now();const auto cpu=std::clock();
    Cache cache; Result result;
    for(auto k:trace){
        const auto& key=keys[k];const auto id=static_cast<triplebit::Id>(k+1);
        auto* slot=cache.managed_writer_slot(key);
        if(slot->matches(key)){if(slot->id!=id)throw std::runtime_error("wrong exact ID");++result.hits;}
        else {std::copy(key.begin(),key.end(),slot->key.begin());slot->length=key.size();slot->id=id;}
        result.checksum+=slot->id;
    }
    const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
    const auto cpu_s=double(std::clock()-cpu)/CLOCKS_PER_SEC;
    std::cout<<"{\"mode\":\""<<mode<<"\",\"arm\":\""<<arm<<"\",\"requests\":"<<trace.size()
             <<",\"hits\":"<<result.hits<<",\"checksum\":"<<result.checksum<<",\"wall_ns\":"<<ns
             <<",\"cpu_seconds\":"<<cpu_s<<",\"cache_bytes\":"<<sizeof(Cache)<<"}\n";
    return result;
}
int main(){
 std::vector<std::string> keys;
 for(unsigned i=0;i<65536;++i)keys.push_back("<urn:replay:lexical:key:"+std::to_string(i)+">");
 std::vector<unsigned> trace;trace.reserve(1<<20);
 for(auto mode:{"hot-novel","rotating","uniform-cold"}){
  trace.clear();std::mt19937 random(12345);
  for(unsigned i=0;i<(1U<<20);++i){
   unsigned k=0;
   if(std::string_view(mode)=="hot-novel") k=i%32==31?1024+(i/32)%64000:i%17;
   else if(std::string_view(mode)=="rotating") k=i%3==0?64:i%3==1?(i/48%4)*16+(i/3)%16:65+(i/48)%16;
   else k=random()%512;
   trace.push_back(k);
  }
  auto a=bench<triplebit::detail::LinearReplayTermCache>(keys,trace,mode,"baseline-a");
  auto b=bench<triplebit::detail::ReplayTermCache>(keys,trace,mode,"candidate-a");
  auto c=bench<triplebit::detail::ReplayTermCache>(keys,trace,mode,"candidate-b");
  auto d=bench<triplebit::detail::LinearReplayTermCache>(keys,trace,mode,"baseline-b");
  if(a!=b||a!=c||a!=d)throw std::runtime_error("LRU semantics diverged");
 }
}
