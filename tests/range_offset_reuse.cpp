#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <stdlib.h>
#include <unistd.h>

using namespace triplebit;
using namespace triplebit::detail;
using Rows=std::vector<std::vector<std::string>>;
using Triples=std::vector<Triple>;
using Scan=QueryProfile::Scan;
void need(bool ok,const char* what){if(!ok)throw std::runtime_error(what);}
std::string iri(const char* tag,unsigned n){
    return "<urn:rr:"+std::string(tag)+":"+std::to_string(100000+n)+">";
}
const std::string p="<urn:rr:p>",seed="<urn:rr:seed>",flag="<urn:rr:flag>";
std::string nt(const std::string& s,const std::string& pr,const std::string& o){return s+" "+pr+" "+o+" .\n";}
Query query(const std::string& s){std::istringstream i(s);return parse_query(i);}
void stats(const std::string& label,const Scan& s){
    std::cout<<"M "<<label<<' '<<s.opens<<' '<<s.rows<<' '<<s.chunks<<' '
             <<s.disk_reads<<' '<<s.disk_hits<<' '<<s.decoded_bytes<<'\n';
}
Scan all_scans(const QueryProfile& p){
    auto s=p.algebra.scans;
    for(const auto& pattern:p.patterns)
        for(const auto* a:{&pattern.probe,&pattern.reduction,&pattern.merge,&pattern.parallel}){
            s.opens+=a->opens;s.rows+=a->rows;s.chunks+=a->chunks;
            s.disk_reads+=a->disk_reads;s.disk_hits+=a->disk_hits;s.decoded_bytes+=a->decoded_bytes;
        }
    return s;
}
Rows sort_rows(Rows r){std::sort(r.begin(),r.end());return r;}
void select_case(const Store& st,const std::string& text,Rows expected,const std::string& label,bool ordered=false){
    Rows actual;const auto q=query(text);
    auto profile=st.profile_runtime(q,[&](const Store::Row& r){actual.emplace_back(r.begin(),r.end());});
    need(profile.output_rows==expected.size(),"profile row accounting");
    need((ordered?actual:sort_rows(actual))==(ordered?expected:sort_rows(expected)),"SELECT oracle mismatch");
    Rows other;st.select(q,[&](const Store::Row& r){other.emplace_back(r.begin(),r.end());});
    need(other==actual,"profile/ordinary order mismatch");
    stats(label,all_scans(profile));
}
void fixture(bool incoming,const std::filesystem::path& path){
    constexpr unsigned keys=2080;
    std::ostringstream data;
    std::vector<std::pair<std::string,std::string>> pairs;
    for(unsigned i=0;i<keys;++i){
        const auto key=iri("k",i);
        if(i%17!=0){
            const unsigned count=i==1?1301:1+(i%5);
            for(unsigned j=0;j<count;++j){
                const auto v=iri("v",i==1?keys*8+j:i*8+j);
                pairs.push_back({key,v});
                const auto line=incoming?nt(v,p,key):nt(key,p,v);
                data<<line;
                if(i==2)data<<line;
            }
        }
        if(i<64){
            data<<nt(key,seed,"<urn:rr:hub>");
            if(i%3==0){data<<nt(key,flag,iri("f",0))<<nt(key,flag,iri("f",1));}
        }else if(i%17==0)data<<nt(key,"<urn:rr:gap>","<urn:rr:hub>");
    }
    const auto source=data.str();std::istringstream raw(source);
    auto g=Graph::build(raw);
    const Id pid=g.lookup(p);
    Triples oracle;
    for(auto& [k,v]:pairs){
        auto a=g.lookup(k),b=g.lookup(v);need(a!=0&&b!=0,"known ID");
        oracle.push_back(incoming?Triple{b,pid,a}:Triple{a,pid,b});
    }
    const auto prefix=incoming?"OS":"SO";
    Graph::Cursor cursor;
    unsigned seq=0;
    auto check=[&](Triple filter,bool prefer,const std::string& category){
        Triples expected,actual;
        for(const auto& t:oracle)
            if((!filter[0]||t[0]==filter[0])&&(!filter[1]||t[1]==filter[1])&&(!filter[2]||t[2]==filter[2]))
                expected.push_back(t);
        Scan s;cursor.reset(g,filter,prefer,&s);
        Graph::Cursor::Batch batch;
        need(!cursor.next_batch(batch,0)&&batch.size==0&&batch.selected==0,"zero batch");
        Triple t;
        if(cursor.next(t))actual.push_back(t);
        unsigned step=0;const std::array<std::size_t,5> limits{1,7,8,17,64};
        while(cursor.next_batch(batch,limits[step++%limits.size()])){
            need(batch.selected==(batch.size==64?~std::uint64_t{0}:((std::uint64_t{1}<<batch.size)-1)),"batch bitmap");
            for(std::size_t q=0;q<batch.size;++q)
                actual.push_back({batch.columns[0][q],batch.columns[1][q],batch.columns[2][q]});
            if(cursor.next(t))actual.push_back(t);
        }
        need(!cursor.next(t),"stable exhaustion");
        std::sort(expected.begin(),expected.end());
        auto sorted=actual;std::sort(sorted.begin(),sorted.end());
        need(sorted==expected,"cursor oracle mismatch");
        // The chosen direction is deterministic for one or zero bound endpoints.
        if(!filter[0]||!filter[2]){
            const bool os=filter[2]||(!filter[0]&&prefer);
            const auto order=[&](const Triple& a,const Triple& b){return os?std::pair{a[2],a[0]}<std::pair{b[2],b[0]}:std::pair{a[0],a[2]}<std::pair{b[0],b[2]};};
            need(std::is_sorted(actual.begin(),actual.end(),order),"cursor physical order");
        }
        need(s.opens==1&&s.rows==actual.size(),"cursor scan accounting");
        stats(std::string(prefix)+"-cursor-"+category+"-"+std::to_string(seq++),s);
    };
    check({0,pid,0},false,"broad");
    check({0,pid,0},true,"broad");
    for(unsigned i=0;i<keys;++i){
        auto id=g.lookup(iri("k",i));
        need(id!=0,"known sparse key");
        check(incoming?Triple{0,pid,id}:Triple{id,pid,0},false,"one");
    }
    // 1301 consecutive same-key pairs straddle chunks; unique opposite endpoints
    // force the lower-degree direction. Remaining keys have varying 1..5 degrees.
    // The two mirrored fixtures exercise both directions without altering the planner.
    for(unsigned i=0;i<pairs.size();i+=3){
        auto& [k,v]=pairs[i];Id a=g.lookup(k),b=g.lookup(v);
        check(incoming?Triple{b,pid,a}:Triple{a,pid,b},false,"point");
        const auto other=g.lookup(iri("k",0)); // known ID with no p triples
        check(incoming?Triple{b,pid,other}:Triple{other,pid,b},false,"miss");
        const auto nonmatch=g.lookup(pairs[(i+11)%pairs.size()].second);
        check(incoming?Triple{nonmatch,pid,a}:Triple{a,pid,nonmatch},false,"both");
    }
    std::istringstream input(source);auto eager=Store::build(input);eager.save(path);
    auto disk=Store::open_disk(path,8*1024*1024);
    const auto pattern=incoming?"?v "+p+" ?k":"?k "+p+" ?v";
    const std::string left="?k "+seed+" <urn:rr:hub>";
    auto oracle_rows=[&](bool optional,bool filter){
        Rows result;
        for(auto& [k,v]:pairs){
            auto i=static_cast<unsigned>(std::stoul(k.substr(k.rfind(':')+1))-100000);
            if(i>=64)continue;
            if(!optional)result.push_back({k,v});
            else if(i%3==0){
                result.push_back({k,v,iri("f",0)});
                if(!filter)result.push_back({k,v,iri("f",1)});
            }else result.push_back({k,v,""});
        }
        return result;
    };
    auto basic=oracle_rows(false,false);
    auto bag=oracle_rows(true,false),filtered=oracle_rows(true,true);
    const auto group=left+" . "+pattern;
    for(const auto& mode:std::array{std::pair{"eager",&eager},std::pair{"disk",&disk}}){
        auto label=std::string(prefix)+"-"+mode.first;
        select_case(*mode.second,"SELECT ?k ?v { "+group+" }",basic,label+"-join");
        select_case(*mode.second,"SELECT ?k ?v ?f { "+group+" OPTIONAL { ?k "+flag+" ?f } }",bag,label+"-optional");
        select_case(*mode.second,"SELECT ?k ?v ?f { "+group+" OPTIONAL { ?k "+flag+" ?f FILTER(?f="+iri("f",0)+") } }",filtered,label+"-filter");
        Rows projected;for(auto& r:bag)projected.push_back({r[0],r[1]});
        select_case(*mode.second,"SELECT ?k ?v { "+group+" OPTIONAL { ?k "+flag+" ?f } }",projected,label+"-bag");
        auto ordered=sort_rows(basic);need(ordered.size()>1040,"LIMIT boundary fixture");
        select_case(*mode.second,"SELECT ?k ?v { "+group+" } ORDER BY ?k ?v LIMIT 19 OFFSET 1020",
                    Rows(ordered.begin()+1020,ordered.begin()+1039),label+"-limit",true);
        need(mode.second->ask(query("ASK { "+group+" }")),"ASK hit");
        const auto missing=incoming?"?v "+p+" "+iri("k",0):iri("k",0)+" "+p+" ?v";
        need(!mode.second->ask(query("ASK { "+missing+" }")),"ASK miss");
    }
    // Detailed live WAL suppression, immutability, checkpoint and corruption
    // controls are intentionally delegated to unchanged exact_pair_replay and
    // checked_cursor_interior; engine's ordered_final_pair_disk_join checks
    // actual monotone disk seek calls and strict-interior reuse via its hook.
}
int main(){
    try{
        auto dir=(std::filesystem::temp_directory_path()/"triplebit-range-reuse-XXXXXX").string();
        need(::mkdtemp(dir.data())!=nullptr,"mkdtemp");
        struct Guard{std::filesystem::path p;~Guard(){std::error_code e;std::filesystem::remove_all(p,e);}} guard{dir};
        fixture(false,guard.p/"so.tb");fixture(true,guard.p/"os.tb");
        std::cout<<"PASS range-offset-fixture\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
