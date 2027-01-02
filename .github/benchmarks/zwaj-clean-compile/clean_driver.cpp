// ZWAJ clean compiler-only helper; generated executable is never invoked by preflight.
#include "fixtures.hpp"
#include <iostream>
#include <stop_token>
#if defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP) && TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP == 1
constexpr const char* role="ON";
#elif !defined(TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP)
constexpr const char* role="OFF";
#else
#error unexpected clean role macro
#endif
int main(int argc,char**){
 using namespace zwaj_clean;
 try {
    require(argc==1,"fixed zero arguments");
    std::cout<<"ZWAJ_CLEAN_V1 "<<role<<" 21\n";
    std::uint64_t callbacks=0,full=0;
    for(const auto& c:cases){
      auto g=counts(c);auto store=build(c,g);const auto n=store.size();auto query=make_query(c);
      Expected expected{c,g};const auto callback=[&](const Store::Row& row){expected.compare(row);};
      const std::string_view mode=c.mode;
      if(mode=="select")store.select(query,callback);
      else if(mode=="dataset"){Dataset ds(store);ds.select(query,callback,1);}
      else store.select_parallel(query,callback,mode=="worker2"?2:1);
      require(expected.observed==c.callbacks&&store.size()==n,"exact clean callback count and graph size");
      callbacks+=expected.observed;full+=c.full;
      std::cout<<"CASE "<<c.id<<" "<<n<<" "<<expected.observed;
      for(auto k:expected.by_h)std::cout<<" "<<k;
      std::cout<<"\n";
    }
    require(callbacks==19174&&full==19432,"exact finite workload totals");
    std::cout<<"DONE 21 "<<callbacks<<" "<<full<<"\n";
    return 0;
 }catch(const std::exception& e){std::cerr<<"ZWAJ clean verification failure: "<<e.what()<<"\n";return 2;}
}
