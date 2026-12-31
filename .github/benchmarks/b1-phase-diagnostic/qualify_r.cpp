// HARD source-only R pre-stage and off-clock MCS0 qualification.
#error "HARD HOLD: B1 phase diagnostic R is nonlaunchable"
#include "diagnostic_common.hpp"
#ifndef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
#error "R pre-stage diagnostic requires B1=1; no implicit OFF timing mirror"
#endif
namespace {
void read_check(const Store& g,const Rows& rs,unsigned scene) {
 const std::array<std::string,5> clauses={"COUNT(?h)","COUNT(?a)","COUNT(?b)","COUNT(*)","COUNT(DISTINCT ?a)"};
 for(unsigned ori=0;ori<2;++ori) {
  const auto bgp=ori?" WHERE { ?a "+p+" ?h . ?h "+r+" ?b . }":" WHERE { ?h "+p+" ?a . ?h "+q+" ?b . }";
  const auto want=join_oracle(rs,ori);
  need(select(g,query("SELECT ?h ?a ?b"+bgp))==want,"exact typed ordinary bag");
  std::cout<<"B1P_BAG R"<<scene<<' '<<ori<<' '<<want.size()<<' '<<checksum(want)<<'\n';
  std::set<std::string> leaves;for(const auto& row:want)leaves.insert(row[1]);
  const std::vector<unsigned> kinds=scene<=2?std::vector<unsigned>{0,1,2,3,4}:scene==3?std::vector<unsigned>{0,3,4}:std::vector<unsigned>{0};
  for(unsigned k:kinds) {
   auto qq=query("SELECT ("+clauses[k]+" AS ?n)"+bgp);
   const auto value=k==4?leaves.size():want.size();
   const Bag exact{{number(value)}};Bag output;
   auto pr=g.profile(qq,[&](const auto& row){std::vector<std::string> v;for(const auto& cell:row)v.emplace_back(cell);output.push_back(std::move(v));},1);
   need(select(g,qq)==exact&&output==exact&&pr.output_rows==1,"exact typed query scalar");
   const auto expected_route=k==3?1U:0U;
   need(route(g.explain(qq,1))==expected_route&&route(pr.plan)==expected_route,"exact MCS0 off-clock natural query route");
   const auto batches=expected_route==0&&k<4?(want.size()/64+(want.size()%64!=0)):0;
   need(pr.algebra.aggregate_input_rows==want.size()&&pr.algebra.aggregate_groups==1&&pr.algebra.count_batches==batches,"exact logical input/group/batches");
   if(expected_route==1)need(pr.bgp_subplans==0&&pr.bgp_rows==0,"factor route BGP bypass");
   else need(pr.bgp_subplans==1&&pr.bgp_rows==want.size(),"generic exact BGP rows");
   const auto& scan=pr.algebra.scans;
   need(scan.opens>0&&scan.rows>0&&scan.chunks>0&&scan.decoded_bytes>0&&scan.disk_reads==0&&scan.disk_hits==0,"resident query control");
   std::cout<<"B1P_COUNT R"<<scene<<' '<<ori<<' '<<k<<' '<<value<<' '<<expected_route<<' '<<want.size()<<' '<<batches<<'\n';
  }
 }
}
}
int main(int argc,char**) {
 if(argc!=1)return 2;
 try {
  for(unsigned k=1;k<=5;++k) {
   auto f=k==1?fixture():k==2?parameter_fixture(8192,1024,8):
              k==3?parameter_fixture(4096,257,1):k==4?parameter_fixture(4096,256,1):parameter_fixture(4096,127,1);
   Rows rs=f.rows;auto g=build(f);const auto label="R"+std::to_string(k);
   g=step(g,rs,trigger(),label+"_FREEZE");
   const auto i=k<=2?511U:k<=4?127U:63U;
   g=step(g,rs,swap(row(i,i),row(i+1,i,true)),label+"_STAGE");
   read_check(g,rs,k);
  }
  std::cout<<"B1P_TERMINAL R 1 10 0 30\n";
  return std::cout?0:2;
 } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
