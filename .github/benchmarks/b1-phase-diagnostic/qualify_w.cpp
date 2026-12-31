// HARD source-only W qualification. No compiler, runtime or ref authority.
#error "HARD HOLD: B1 phase diagnostic W is nonlaunchable"
#include "diagnostic_common.hpp"
int main(int argc,char**) {
 if(argc!=1)return 2;
 try {
  {
   auto f=fixture();Rows rs=f.rows;
   std::vector<Rows> oracle{rs};std::vector<Store> pinned{build(f)};
   unsigned i=0;
   for(const auto& op:operations()) {
    ++i;auto n=step(pinned.back(),rs,op,"O"+std::to_string(i));
    pinned.push_back(std::move(n));oracle.push_back(rs);
   }
   need(i==10&&pinned.size()==11&&oracle.size()==11,"original retained generations");
   precancel(pinned.back(),rs,"O_CANCEL");
   for(unsigned j=0;j<pinned.size();++j)
    std::cout<<"B1P_PIN O"<<j<<' '<<oracle[j].size()<<' '<<exact_graph(pinned[j],oracle[j])<<'\n';
  }
  for(unsigned k=1;k<=8;++k) {
   const auto label="W"+std::to_string(k);
   auto f=k==2?parameter_fixture(8192,1024,1):k==3?parameter_fixture(4097,512,1):fixture();
   Rows rs=f.rows;auto g=build(f);g=step(g,rs,trigger(),label+"_FREEZE");
   if(k==6)g=step(g,rs,{row(2,2),std::nullopt},label+"_LOW");
   const auto start=rs;auto pin=g;
   if(k<=6) {
    Triple x=row(511,511),y=row(512,511,true);
    if(k==2){x=row(4095,4095);y=row(4094,4095,true);}
    if(k==3){x=row(4096,4096);y=row(4096,4096,true);}
    if(k==4)y=row(511,1025,true);
    if(k==5)y=row(1025,511,true);
    g=step(g,rs,swap(x,y),label+"_F");
    g=step(g,rs,swap(y,x),label+"_R");
   } else if(k==7) {
    g=step(g,rs,{row(2,2),std::nullopt},label+"_F");
    g=step(g,rs,{std::nullopt,row(2,2)},label+"_R");
   } else {
    g=step(g,rs,swap(row(123,123,true),row(0,0)),label+"_F");
    g=step(g,rs,swap(row(123,123,true),row(0,0)),label+"_R");
   }
   need(rs==start&&exact_graph(g,start)==exact_graph(pin,start),"exact round trip and retained start");
  }
  std::cout<<"B1P_TERMINAL W "<<b1<<" 36 11 0\n";
  return std::cout?0:2;
 } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
