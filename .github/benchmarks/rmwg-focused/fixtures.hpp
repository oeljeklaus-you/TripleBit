#pragma once
// RMWG focus fixture source only. No product hooks, file or native execution.
#include <algorithm>
#include <cstdint>
#include <iomanip>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace rmwg_focus {
using N = std::uint32_t;
using Pair = std::pair<N,N>;
using Stream = std::vector<Pair>;
using Row = std::vector<N>;
struct Fixture {
    std::string name;
    std::vector<Stream> streams;
    std::vector<unsigned> roles;
};
inline Stream seq(N a,N b) {
    Stream out;
    for (N k=a;k<=b;++k) out.emplace_back(k,k-a+1);
    return out;
}
inline std::vector<Stream> tail_case(N extra,N rem) {
    auto a=seq(1,1024+extra);
    const auto pos=1024-rem-1;
    const N common=a.at(pos-1).first;
    Stream b{{common,1}};
    for(N i=0;i<a.size()-1;++i) b.emplace_back(1024+extra+128+i,i+2);
    return {std::move(a),std::move(b)};
}
inline std::vector<Fixture> fixtures() {
    std::vector<Fixture> f{
        {"sparse_late_SO",{seq(1,2048),seq(1900,3947)},{0,0}},
        {"sparse_late_mixed",{seq(1,2048),seq(1900,3947)},{0,128}},
        {"sparse_late_OS",{seq(1,2048),seq(1900,3947)},{128,128}},
        {"dense_aligned",{seq(1,1025),seq(1,1025)},{0,128}}
    };
    Stream a,b;
    for(N j=0;j<2048;++j){a.emplace_back(2*j+1,j+1);b.emplace_back(2*j+2,j+1);}
    f.push_back({"dense_alternating",{std::move(a),std::move(b)},{0,128}});
    a.clear();b.clear();
    for(N j=0;j<128;++j){a.emplace_back(128*j+1,j+1);b.emplace_back(128*j+65,j+1);}
    f.push_back({"sparse_alternating",{std::move(a),std::move(b)},{128,0}});
    f.push_back({"inblock_63",{seq(1,1024),seq(65,1088)},{0,0}});
    f.push_back({"inblock_64",{seq(1,1024),seq(66,1089)},{0,128}});
    f.push_back({"tail_1_plus_1",tail_case(1,1),{0,128}});
    f.push_back({"tail_0_plus_63",tail_case(63,0),{128,0}});
    f.push_back({"tail_1_plus_63",tail_case(63,1),{0,128}});
    f.push_back({"tail_0_plus_64",tail_case(64,0),{128,128}});
    a=seq(1,1020);b={{2000,1}};
    for(N i=0;i<25;++i) a.emplace_back(2000,1021+i);
    for(N i=0;i<100;++i) a.emplace_back(2100+i,1046+i);
    for(N i=0;i<a.size()-1;++i) b.emplace_back(2200+i,i+2);
    f.push_back({"duplicate_restart_block",{std::move(a),std::move(b)},{0,128}});
    f.push_back({"high_ID_three_stream",{seq(16000,18047),seq(17500,19547),seq(17000,19047)},{128,0,128}});
    constexpr N n=257,hot=5000;
    a.clear();b.clear();
    for(N j=0;j<n;++j)a.emplace_back(hot,j+1);
    for(N j=0;j<100;++j)a.emplace_back(hot+1000+j,n+j+1);
    std::vector<Stream> ss;ss.push_back(std::move(a));
    b.emplace_back(hot,1);
    for(N j=0;j<n+99;++j)b.emplace_back(hot+2000+j,j+2);
    std::vector<unsigned> rr{0};
    for(unsigned i=1;i<16;++i){ss.push_back(b);rr.push_back(i%2?128:0);}
    f.push_back({"streamed_singleton_peers",std::move(ss),std::move(rr)});
    f.push_back({"low_ID_three_stream",{seq(1000,3047),seq(2500,4547),seq(2000,4047)},{128,0,128}});
    f.push_back({"high_ID_no_prefix",{seq(16000,17024),seq(16000,17024)},{0,128}});
    a.clear(); for(N i=0;i<64;++i)a.emplace_back(100*i+1,i+1);
    f.push_back({"thin_initial_gap",{std::move(a),seq(10000,10063)},{0,128}});
    a={{1,1}}; b={{1,1}};
    for(N i=0;i<2047;++i){a.emplace_back(1000+i,i+2);b.emplace_back(2500+i,i+2);}
    f.push_back({"late_gap_no_prefix",{std::move(a),std::move(b)},{128,0}});
    f.push_back({"initial_exhaust",{seq(1,65),seq(1000,1064)},{0,128}});
    f.push_back({"cross_exhaust",{seq(1,1025),seq(2000,3024)},{0,128}});
    a=seq(1,1024);b={{2000,1}};
    for(N i=0;i<25;++i)a.emplace_back(2000,1025+i);
    for(N i=0;i<100;++i)a.emplace_back(2100+i,1050+i);
    for(N i=0;i<a.size()-1;++i)b.emplace_back(2200+i,i+2);
    f.push_back({"cross_duplicate_target",{std::move(a),std::move(b)},{0,128}});
    if(f.size()!=22)throw std::logic_error("fixture roster");
    return f;
}
inline N ident(N token) {if(!token)throw std::logic_error("zero token");return token==1?1:token+1;}
inline std::string term(N token) {
    std::ostringstream s;s<<"<urn:rmwg:e"<<std::setfill('0')<<std::setw(5)<<token<<">";return s.str();
}
inline std::string predicate(std::size_t i) {
    std::ostringstream s;s<<"<urn:rmwg:p"<<std::setfill('0')<<std::setw(2)<<i<<">";return s.str();
}
inline N anchors(const Fixture& f) {
    N mx=0;for(auto const& stream:f.streams)for(auto [k,v]:stream)mx=std::max({mx,k,v});
    return mx;
}
inline std::string triples(const Fixture& f) {
    std::ostringstream s;
    const N mx=anchors(f);
    for(N k=1;k<=mx;++k)s<<term(k)<<" <urn:rmwg:anchor> "<<term(k)<<" .\n";
    for(std::size_t i=0;i<f.streams.size();++i)for(auto [k,v]:f.streams[i])
        if(f.roles.at(i)==0)s<<term(k)<<" "<<predicate(i)<<" "<<term(v)<<" .\n";
        else s<<term(v)<<" "<<predicate(i)<<" "<<term(k)<<" .\n";
    return s.str();
}
inline std::string where(const Fixture& f) {
    std::ostringstream s;
    for(std::size_t i=0;i<f.streams.size();++i)
        if(f.roles.at(i)==0)s<<"?h "<<predicate(i)<<" ?x"<<i<<" . ";
        else s<<"?x"<<i<<" "<<predicate(i)<<" ?h . ";
    return s.str();
}
inline std::string query(const Fixture& f) {
    std::ostringstream s;s<<"SELECT ?h ";
    for(std::size_t i=0;i<f.streams.size();++i)s<<"?x"<<i<<" ";
    s<<"WHERE { "<<where(f)<<"}";return s.str();
}
// Independent naive relational reference. Exactly one non-singleton group at
// most in these 15 fixtures; therefore ordered leaf rows do not depend on the
// product join's choice of dimension order. Do not use this for arbitrary queries.
inline std::vector<Row> expected(const Fixture& f) {
    std::vector<Row> rows;
    auto first=f.streams.at(0).begin();
    while(first!=f.streams[0].end()) {
        const N h=first->first; std::vector<Stream> groups;
        bool empty=false;std::size_t wide=0,wide_count=0;
        for(auto const& stream:f.streams) {
            const auto lo=std::lower_bound(stream.begin(),stream.end(),Pair{h,0});
            const auto hi=std::upper_bound(lo,stream.end(),Pair{h,std::numeric_limits<N>::max()});
            if(lo==hi){empty=true;break;}
            groups.emplace_back(lo,hi);
            if(hi-lo>1){wide=groups.size()-1;++wide_count;}
        }
        if(!empty){
            if(wide_count>1)throw std::logic_error("fixture has multiple wide groups");
            const auto n=wide_count?groups[wide].size():std::size_t{1};
            for(std::size_t j=0;j<n;++j){
                Row row{ident(h)};
                for(std::size_t i=0;i<groups.size();++i)row.push_back(ident(groups[i][i==wide?j:0].second));
                rows.push_back(std::move(row));
            }
        }
        first=std::upper_bound(first,f.streams[0].end(),Pair{h,std::numeric_limits<N>::max()});
    }
    return rows;
}

// New bounded-star controls, separate from the original 22 fixed fixtures.
inline std::vector<Fixture> bounded_star_fixtures() {
    std::vector<Fixture> f;
    Stream a,b,c;
    // One 1,400-row group crossing an equal block boundary: K3 cap=1365.
    b.clear();for(N i=0;i<1400;++i)b.emplace_back(1900,i+1);
    for(N i=0;i<648;++i)b.emplace_back(1901+i,1401+i);
    f.push_back({"star_oversized_crossing",{seq(1,2048),b,seq(1900,3947)},{0,128,0}});
    const auto make_wide=[](N x,N y,N z,std::string name,std::vector<unsigned> roles){
        Stream s0=seq(1,1024),s1,s2;
        for(N i=0;i<x;++i)s0.emplace_back(1900,1025+i);
        for(N i=0;i<y;++i)s1.emplace_back(1900,1+i);
        for(N i=0;i<z;++i)s2.emplace_back(1900,1+i);
        for(N i=0;s0.size()<2048;++i)s0.emplace_back(3000+i,1025+x+i);
        for(N i=0;s1.size()<2048;++i)s1.emplace_back(6000+i,1+y+i);
        for(N i=0;s2.size()<2048;++i)s2.emplace_back(9000+i,1+z+i);
        return Fixture{std::move(name),{std::move(s0),std::move(s1),std::move(s2)},std::move(roles)};
    };
    f.push_back(make_wide(3,2,2,"star_wide_tie",{0,128,0}));
    f.push_back(make_wide(3,2,4,"star_wide_distinct",{128,0,128}));
    // Equal adjacent labels differ: both actual groups small, whole block chain over cap.
    a=seq(1,3072);b.clear();
    for(N i=0;i<1023;++i)b.emplace_back(1900+i,i+1);
    b.emplace_back(2923,1024);b.emplace_back(2923,1025);
    for(N i=0;i<1022;++i)b.emplace_back(2924+i,1026+i);
    b.emplace_back(3946,2048);b.emplace_back(3946,2049);
    for(N i=0;i<1023;++i)b.emplace_back(3947+i,2050+i);
    c=seq(1900,4971);
    f.push_back({"star_conservative_chain",{a,b,c},{0,128,0}});
    f.push_back({"star_header_four",{seq(1,4096),seq(3900,7995)},{0,128}});
    f.push_back({"star_header_five",{seq(1,5120),seq(4900,10019)},{128,0}});
    return f;
}
// Independent old complete-group DFS order including simultaneous wide
// groups. For an oversized single stream, the old streamed dimension is
// outermost; our explicit fixture has only singleton peers.
inline std::vector<Row> bounded_expected(const Fixture& f,const std::vector<unsigned>& projection={}) {
    std::vector<Row> rows;
    auto first=f.streams.at(0).begin();
    while(first!=f.streams[0].end()){
        const N h=first->first;std::vector<Stream> groups;
        bool empty=false;
        for(const auto& stream:f.streams){
            const auto lo=std::lower_bound(stream.begin(),stream.end(),Pair{h,0});
            const auto hi=std::upper_bound(lo,stream.end(),Pair{h,std::numeric_limits<N>::max()});
            if(lo==hi){empty=true;break;}groups.emplace_back(lo,hi);
        }
        if(!empty){
            std::vector<unsigned> order(groups.size());for(unsigned i=0;i<order.size();++i)order[i]=i;
            std::stable_sort(order.begin(),order.end(),[&](auto x,auto y){return groups[x].size()<groups[y].size();});
            const auto cap=4096/groups.size();
            for(unsigned i=0;i<groups.size();++i)if(groups[i].size()>cap){
                for(unsigned j=0;j<groups.size();++j)if(i!=j&&groups[j].size()!=1)throw std::logic_error("unsupported reference streamed peers");
                order.erase(std::find(order.begin(),order.end(),i));order.insert(order.begin(),i);break;
            }
            Row full(groups.size()+1);full[0]=ident(h);
            auto recur=[&](auto&& self,unsigned depth)->void{
                if(depth==order.size()){
                    Row row;if(projection.empty())row=full;else for(auto i:projection)row.push_back(full.at(i));
                    rows.push_back(std::move(row));return;
                }
                const auto i=order[depth];for(const auto& pair:groups[i]){full[i+1]=ident(pair.second);self(self,depth+1);}
            };recur(recur,0);
        }
        first=std::upper_bound(first,f.streams[0].end(),Pair{h,std::numeric_limits<N>::max()});
    }
    return rows;
}
} // namespace rmwg_focus
