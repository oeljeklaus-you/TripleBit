#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <stdexcept>
#include <vector>
#include <utility>
namespace triplebit::detail::fcr_cycle_diag {
using Word=std::uint16_t;
constexpr Word na=65535;
using DomainCopy=std::vector<std::pair<std::size_t,std::vector<std::uint32_t>>>;
struct Trace {
 unsigned force=0,generic=0,special=0,proof=0,gate=0,probes=0,present=0,absent=0,unknown=0,budget=0,staged=0,committed=0,erased=0,complete=0,unchanged=0,kept=0;
 std::array<unsigned,3> before{},after{};
 unsigned bound=0,per_bound=0;
 const void* graph=nullptr;
 DomainCopy original,current;
 std::vector<std::uint32_t> dead;
};
inline thread_local Trace* active=nullptr;
inline void require(bool x,const char* m){if(!x)throw std::logic_error(m);}
struct Arm {Trace* previous;explicit Arm(Trace& t):previous(active){active=&t;}~Arm(){active=previous;}Arm(const Arm&)=delete;Arm& operator=(const Arm&)=delete;};
inline void entry(const void* g,bool special){if(active){require(!active->graph||active->graph==g,"one owner per observed invocation");active->graph=g;if(special)++active->special;else ++active->generic;}}
template<class Domains> DomainCopy snapshot(const Domains& d){
 DomainCopy x;for(const auto& [slot,values]:d){require(values.size()<=8192,"bounded diagnostic domain snapshot");auto& a=x.emplace_back(slot,std::vector<std::uint32_t>{}).second;for(auto v:values)a.push_back(v);std::sort(a.begin(),a.end());}
 std::sort(x.begin(),x.end());return x;
}
template<class D> void begin(const D& d){if(active){require(active->proof==0,"one proof per query");++active->proof;active->original=snapshot(d);for(unsigned i=0;i<3;++i)active->before[i]=d.contains(i)?unsigned(d.at(i).size()):0;}}
inline void admitted(std::size_t bound,std::size_t per){if(active){++active->gate;active->bound=unsigned(bound);active->per_bound=unsigned(per);}}
inline std::size_t probe_bound(std::size_t original,std::size_t probes,std::size_t dead){if(active&&active->force==2&&dead){++active->budget;return probes;}return original;}
inline bool force_unknown(std::size_t dead){if(active&&active->force==1&&dead){++active->unknown;return true;}return false;}
inline void mark_probe(){if(active)++active->probes;}
inline void point_result(bool value){if(active){if(value)++active->present;else ++active->absent;}}
inline void mark_unknown(){if(active)++active->unknown;}
inline void stage(std::uint32_t id){if(active){++active->staged;active->dead.push_back(id);}}
inline void commit(std::size_t n){if(active){++active->committed;active->erased=unsigned(n);}}
template<class D> void finish(const D& d,bool keep){if(active){
 auto now=snapshot(d);active->current=now;for(unsigned i=0;i<3;++i)active->after[i]=d.contains(i)?unsigned(d.at(i).size()):0;
 active->unchanged=now==active->original;auto expected=active->original;
 if(active->committed){auto i=std::find_if(expected.begin(),expected.end(),[](const auto& x){return x.first==0;});require(i!=expected.end(),"exact committed A domain");for(auto v:active->dead){auto j=std::find(i->second.begin(),i->second.end(),v);require(j!=i->second.end(),"unique erased original A");i->second.erase(j);}require(active->erased==active->dead.size(),"exact staged/committed count");}
 require(expected==now,"exact nonmutating decline or only staged A erasures");active->kept=keep;active->complete=1;
}}
}
