// Clean actual product public-path correctness; no diagnostic hooks or timers.
#include "fixtures.hpp"
#include <iostream>
#include <stop_token>
#if defined(TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE) && TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE == 1
constexpr unsigned role=1;
#elif !defined(TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE)
constexpr unsigned role=0;
#else
#error unexpected role
#endif
int main(int argc,char**){
 using namespace tbc_clean;
 try {
  need(argc==1,"fixed zero args");
  const auto cases=roster();need(cases.size()==16,"fixed roster");
  std::cout<<"TBC_CLEAN_START "<<role<<'\n';
  for(const auto& c:cases){
   const auto before=seed(c.n);const auto e=expect(c,before);
   const Store base=build(before),pin=base;
   need(observe(base)==before&&observe(pin)==before,"exact pre snapshot");
   std::istringstream in(e.request);auto staged=MemorySession::stage(base,in,std::stop_token{});
   exact(staged.store,e,staged.changes.inserted,staged.changes.deleted);
   need(observe(base)==before&&observe(pin)==before,"exact retained snapshot");
   std::stop_source stop;stop.request_stop();
   bool cancelled=false;
   try {std::istringstream again(e.request);(void)MemorySession::stage(base,again,stop.get_token());}
   catch(const std::runtime_error& error){need(std::string_view(error.what())=="query cancelled","exact cancellation");cancelled=true;}
   need(cancelled&&observe(base)==before&&observe(pin)==before,"pre-cancel leaves both snapshots");
   std::cout<<"TBC_CASE "<<c.id<<' '<<c.n<<' '<<e.operations<<' '<<e.raw<<' '<<e.inserted<<' '<<e.deleted<<' '<<before.size()<<' '<<e.after.size()<<" 1\n";
  }
  std::cout<<"TBC_CLEAN_END "<<cases.size()<<'\n';return 0;
 }catch(const std::exception& e){std::cerr<<"TBC clean failed: "<<e.what()<<'\n';return 2;}
}
