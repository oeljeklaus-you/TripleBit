// Untimed internal public Cursor API semantic oracle. No private friend,
// source overlay, test hook, or layout changes. Not a timing benchmark.
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <iostream>
#include <filesystem>
#include <random>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef RASP_DIAGNOSTIC_ORACLE
extern "C" void triplebit_rasp_reset_anchor_probes() noexcept;
extern "C" std::uint64_t triplebit_rasp_read_anchor_probes() noexcept;
#endif
namespace {
using triplebit::Id;
using triplebit::detail::Triple;
using triplebit::QueryProfile;
using triplebit::Store;
using triplebit::detail::Graph;
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::string s(unsigned n){return "<urn:rasp:s"+std::to_string(n)+">";}
std::string o(unsigned n){return "<urn:rasp:o"+std::to_string(n)+">";}
std::string p(unsigned n){return "<urn:rasp:p"+std::to_string(n)+">";}
using Lex=std::array<std::string,3>;
constexpr unsigned keys=8192;
struct Scene {
    std::vector<Lex> rows;
    void add(unsigned a,unsigned b,unsigned c){rows.push_back({s(a),p(b),o(c)});}
};
Scene fixture(){
    Scene f;
    // Both endpoints get pre-existing contiguous dictionary IDs, so
    // relation ordering can exercise dense and wide-gap key distributions.
    for(unsigned x=0;x<keys;++x)f.rows.push_back({"<urn:rasp:seed>",p(0),s(x)});
    for(unsigned x=0;x<keys;++x)f.rows.push_back({"<urn:rasp:seed>",p(0),o(x)});
    // Full chunks, partial tail, SO/OS symmetry and repeated keys.
    for(unsigned x=0;x<4099;++x){f.add(x,1,x);f.add(x/8,2,x);f.add(x,3,x/8);}
    for(unsigned x=0;x<3073;++x){auto k=x<1024?x:x<2048?x+1000:x+2000;f.add(k,4,k);}
    for(unsigned x=0;x<1025;++x)f.add(28,5,x); // crosses a chunk boundary
    return f;
}
std::vector<Triple> actual(const Graph& graph,Triple q,QueryProfile::Scan& tally){
    Graph::Cursor cursor;
    QueryProfile::Scan local;
    cursor.reset(graph,q,false,&local);
    std::vector<Triple> out;Triple t;
    while(cursor.next(t))out.push_back(t);
    std::sort(out.begin(),out.end());
    need(std::adjacent_find(out.begin(),out.end())==out.end(),"duplicate cursor result");
    tally.opens+=local.opens;tally.rows+=local.rows;tally.chunks+=local.chunks;
    tally.decoded_bytes+=local.decoded_bytes;
    return out;
}
std::vector<Triple> oracle(const std::vector<Triple>& input,const Triple& q){
    std::vector<Triple> result;
    for(const auto& t:input)if((!q[0]||q[0]==t[0])&&(!q[1]||q[1]==t[1])&&(!q[2]||q[2]==t[2]))result.push_back(t);
    std::sort(result.begin(),result.end());
    result.erase(std::unique(result.begin(),result.end()),result.end());return result;
}
struct Temp {
    std::filesystem::path path;
    Temp(){
        std::random_device rng;
        for(unsigned n=0;n<64;++n){
            auto t=std::filesystem::temp_directory_path()/("triplebit-rasp-"+std::to_string(rng())+"-"+std::to_string(n));
            if(std::filesystem::create_directory(t)){path=std::move(t);return;}
        }
        throw std::runtime_error("fresh directory unavailable");
    }
    ~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}
};
using Bag=std::set<Lex>;
Bag select_bag(const Store& store,std::string query){
    std::istringstream text(std::move(query));Bag found;std::size_t emitted=0;
    store.select(triplebit::parse_query(text),[&](const Store::Row& r){
        need(r.size()==3,"public row width");++emitted;
        need(found.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])}).second,"public duplicate row");
    });
    need(emitted==found.size(),"public cardinality");return found;
}
std::set<std::string> select_terms(const Store& store,std::string query){
    std::istringstream text(std::move(query));std::set<std::string> found;std::size_t emitted=0;
    store.select(triplebit::parse_query(text),[&](const Store::Row& r){
        need(r.size()==1,"public endpoint row width");++emitted;
        need(found.insert(std::string(r[0])).second,"public duplicate endpoint row");
    });
    need(emitted==found.size(),"public endpoint cardinality");return found;
}
void disk_controls(const Scene& f,const std::string& input){
    Temp tmp;auto path=tmp.path/"graph.tb";
    std::istringstream in(input);auto resident=Store::build(in);resident.save(path);
    Bag all(f.rows.begin(),f.rows.end());
    constexpr std::size_t budget=2*1024*1024;
    const auto check=[&](const Store& store,const Bag& expected){
        need(select_bag(store,"SELECT ?s ?p ?o WHERE { ?s ?p ?o }")==expected,"full disk/overlay RDF");
        for(auto n:{0U,7U,8U,28U,1023U,1024U,4098U,8191U}){
            // Result triples bind both repeated and distinct variables; use
            std::set<std::string> want;
            for(auto& t:expected)if(t[0]==s(n)&&t[1]==p(1))want.insert(t[2]);
            need(select_terms(store,"SELECT ?o WHERE { "+s(n)+" "+p(1)+" ?o }")==want,"disk/overlay SO bound");
            want.clear();for(auto& t:expected)if(t[2]==o(n)&&t[1]==p(1))want.insert(t[0]);
            need(select_terms(store,"SELECT ?s WHERE { ?s "+p(1)+" "+o(n)+" }")==want,"disk/overlay OS bound");
            std::istringstream q("ASK WHERE { "+s(n)+" "+p(1)+" "+o(n)+" }");
            need(store.ask(triplebit::parse_query(q))==expected.contains({s(n),p(1),o(n)}),"disk/overlay both-bound");
        }
    };
#ifdef RASP_DIAGNOSTIC_ORACLE
    triplebit_rasp_reset_anchor_probes();
#endif
    auto disk=Store::open_disk(path,budget);check(disk,all);
    const auto deleted=Lex{s(8),p(1),o(8)},inserted=Lex{s(8),p(1),o(9)};
    auto rdf=[](const Lex& t){return t[0]+" "+t[1]+" "+t[2]+" .\n";};
    std::istringstream d(rdf(deleted)),a(rdf(inserted));
    auto receipt=Store::update_snapshot(path,d,a,budget);
    need(receipt.deleted==1&&receipt.inserted==1,"durable overlay exact receipt");
    auto revised=all;need(revised.erase(deleted)==1&&revised.insert(inserted).second,"overlay oracle");
    auto overlay=Store::open_disk(path,budget);check(overlay,revised);check(disk,all);
#ifdef RASP_DIAGNOSTIC_ORACLE
    std::cout<<"ANCHOR_CONTROL DISK_WAL "<<triplebit_rasp_read_anchor_probes()<<"\n";
#endif
    std::cout<<"DISK_WAL exact original, overlay and retained pin "<<all.size()<<" rows\n";
}
void run(){
    auto f=fixture();std::ostringstream out;
    for(auto& t:f.rows)out<<t[0]<<" "<<t[1]<<" "<<t[2]<<" .\n";
    std::istringstream in(out.str());auto graph=Graph::build(in);
    need(!graph.on_disk(),"resident input");
    std::vector<Triple> rows;rows.reserve(f.rows.size());
    for(const auto& t:f.rows){
        Triple u{graph.lookup(t[0]),graph.lookup(t[1]),graph.lookup(t[2])};
        need(u[0]&&u[1]&&u[2],"known dictionary IDs");rows.push_back(u);
    }
    std::sort(rows.begin(),rows.end());rows.erase(std::unique(rows.begin(),rows.end()),rows.end());
    need(graph.size()==rows.size(),"exact source triple count");
    std::uint64_t cases=0;
    // Include first/last keys, restart boundaries and neighboring rows,
    // partial block tail, missing-but-known dictionary keys, both endpoints.
    std::set<unsigned> probes{0,1,7,8,9,15,16,17,27,28,29,63,64,65,127,128,129,511,512,513,1023,1024,1025,2047,2048,2049,3071,3072,3073,4095,4096,4097,4098,4099,8191};
    for(unsigned x=0;x<keys;x+=37)probes.insert(x);
    for(unsigned pred=1;pred<=5;++pred){
        auto id=graph.lookup(p(pred));QueryProfile::Scan so{},os{},both{};
#ifdef RASP_DIAGNOSTIC_ORACLE
        std::uint64_t so_anchors=0,os_anchors=0,both_anchors=0;
#endif
        for(auto x:probes){
            auto a=graph.lookup(s(x)),z=graph.lookup(o(x));need(a&&z&&id,"known test IDs");
            for(auto q:{Triple{a,id,0},Triple{0,id,z}}){
                auto& tally=q[0]?so:os;
#ifdef RASP_DIAGNOSTIC_ORACLE
                triplebit_rasp_reset_anchor_probes();
#endif
                need(actual(graph,q,tally)==oracle(rows,q),"single endpoint exact RDF");++cases;
#ifdef RASP_DIAGNOSTIC_ORACLE
                (q[0]?so_anchors:os_anchors)+=triplebit_rasp_read_anchor_probes();
#endif
            }
            for(auto j:{x,x/8,(x+1)%keys}){
                auto q=Triple{a,id,graph.lookup(o(j))};
                #ifdef RASP_DIAGNOSTIC_ORACLE
                triplebit_rasp_reset_anchor_probes();
#endif
                need(actual(graph,q,both)==oracle(rows,q),"both endpoints exact fallback");++cases;
#ifdef RASP_DIAGNOSTIC_ORACLE
                both_anchors+=triplebit_rasp_read_anchor_probes();
#endif
            }
        }
        std::cout<<"SCENE "<<pred<<" SO decoded_bytes="<<so.decoded_bytes<<" rows="<<so.rows
                 <<" OS decoded_bytes="<<os.decoded_bytes<<" rows="<<os.rows
                 <<" BOTH decoded_bytes="<<both.decoded_bytes<<" rows="<<both.rows<<"\n";
#ifdef RASP_DIAGNOSTIC_ORACLE
        std::cout<<"ANCHOR "<<pred<<" SO "<<so_anchors<<" OS "<<os_anchors<<" BOTH "<<both_anchors<<"\n";
#endif
    }
    // Fixed predicate unbound endpoints retain the original full scan.
    QueryProfile::Scan full{};
#ifdef RASP_DIAGNOSTIC_ORACLE
    triplebit_rasp_reset_anchor_probes();
#endif
    for(unsigned pred=1;pred<=5;++pred){
        const auto q=Triple{0,graph.lookup(p(pred)),0};
        need(actual(graph,q,full)==oracle(rows,q),"unbound endpoint full scan");++cases;
    }
    #ifdef RASP_DIAGNOSTIC_ORACLE
    std::cout<<"ANCHOR_CONTROL FULL "<<triplebit_rasp_read_anchor_probes()<<"\n";
#endif
    disk_controls(f,out.str());
    std::cout<<"PASS "<<cases<<" exact cursor comparisons "<<rows.size()<<" source rows\n";
}
}
int main(){try{run();return 0;}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 2;}}
