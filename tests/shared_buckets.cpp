// Private regression/untimed exact payload-identity witness.
#include "storage/memory_session.hpp"
#if defined(__linux__)
#include "storage/memory_generation.hpp"
#endif
#include <filesystem>
#include <iostream>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <tuple>
#include <optional>

namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple = std::tuple<std::string, std::string, std::string>;
using Rows = std::set<Triple>;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_SHARED_BUCKETS
constexpr bool sharing = true;
#else
constexpr bool sharing = false;
#endif
void require(bool x, const char* reason) { if (!x) throw std::runtime_error(reason); }
std::string iri(char k, std::size_t i) {
    return "<urn:psdc:" + std::string(1, k) + std::to_string(i) + ">";
}
Triple row(std::size_t p, std::size_t i) { return {iri('s', i), iri('p', p), iri('o', i)}; }
std::string rdf(const Triple& t) { return std::get<0>(t)+" "+std::get<1>(t)+" "+std::get<2>(t)+" ."; }
std::string ins(const Triple& t) { return "INSERT DATA { " + rdf(t) + " }"; }
std::string del(const Triple& t) { return "DELETE DATA { " + rdf(t) + " }"; }
Store build(const Rows& rows) {
    std::ostringstream text; for (const auto& t : rows) text << rdf(t) << '\n';
    std::istringstream in(text.str()); return Store::build(in);
}
MemorySession::Staged stage(const Store& s, const std::string& request, std::stop_token stop={}) {
    std::istringstream in(request); return MemorySession::stage(s, in, stop);
}
Rows all(const Store& s) {
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    Rows r; std::size_t n=0;
    s.select(triplebit::parse_query(in),[&](const Store::Row& v){
        require(v.size()==3, "row width"); r.emplace(v[0],v[1],v[2]); ++n;
    });
    require(n==r.size() && n==s.size(), "exact multiplicity"); return r;
}
bool ask(const Store& s, const Triple& t){
    std::istringstream in("ASK WHERE { "+rdf(t)+" }"); return s.ask(triplebit::parse_query(in));
}
void receipt(const MemorySession::Staged& x, std::size_t d, std::size_t i) {
    require(x.changes.deleted==d && x.changes.inserted==i, "receipt");
}
void check_pin(const Store& s,const Rows& expected) {
    require(all(s)==expected,"exact RDF bag");
    // Exercise both endpoint postings with predicate bound and unbound.
    for (const auto& pat : {iri('s',1)+" ?p ?o", "?s ?p "+iri('o',2),
                           "?s "+iri('p',1)+" "+iri('o',2)}) {
        std::istringstream input("SELECT * WHERE { "+pat+" }");
        auto q = triplebit::parse_query(input);
        auto oracle=build(expected);
        std::multiset<std::vector<std::string>> a,b;
        const auto collect=[](auto& into){return [&](const Store::Row& r){
            into.emplace(r.begin(),r.end());};};
        s.select(q,collect(a)); oracle.select(q,collect(b));
        require(a==b,"endpoint bag");
    }
}
struct Temp {
    std::filesystem::path path;
    Temp(){
        std::random_device rand;
        for(unsigned i=0;i<64;++i){
            auto p=std::filesystem::temp_directory_path()/("triplebit-shared-buckets-"+std::to_string(rand())+"-"+std::to_string(i));
            if(std::filesystem::create_directory(p)){path=std::move(p);return;}
        }
        throw std::runtime_error("fresh test path");
    }
    ~Temp(){std::error_code ec;std::filesystem::remove_all(path,ec);}
};
void snapshots(const Store& pin,const Rows& expected) {
    Temp tmp; auto path=tmp.path/"data.tb";
    pin.save(path);
    constexpr std::size_t budget=2*1024*1024;
    auto eager=Store::open(path), disk=Store::open_disk(path,budget);
    require(Store::verify(path)==expected.size(),"snapshot verify");
    check_pin(eager,expected);check_pin(disk,expected);
    require(MemorySession::inspect_bucket_sharing(eager,eager).current_sealed==0,"ordinary reopen inline");
    auto rhs=row(1,2); auto after=Triple{iri('s',2),iri('p',1),iri('o',3)};
    require(expected.count(rhs)==1&&!expected.count(after),"wal fixture");
    std::istringstream d(rdf(rhs)+"\n"),i(rdf(after)+"\n");
    auto r=Store::update_snapshot(path,d,i,budget);
    require(r.deleted==1&&r.inserted==1,"WAL receipt");
    auto want=expected;want.erase(rhs);want.insert(after);
    check_pin(Store::open(path),want);check_pin(Store::open_disk(path,budget),want);
    check_pin(disk,expected);
    Store::checkpoint(path,budget);
    require(Store::verify(path)==want.size(),"checkpoint verify");
    check_pin(Store::open(path),want);check_pin(disk,expected);
}
void sharing_oracle() {
    Rows original;
    for(std::size_t p=0;p<8;++p)for(std::size_t i=0;i<1089;++i)original.insert(row(p,i));
    auto seed=build(original);
    require(MemorySession::inspect_bucket_sharing(seed,seed).current_sealed==0,"build inline");
    // Seed change freezes initial directory, not old seed.
    auto marker=Triple{iri('s',1),iri('p',0),iri('o',2)};
    auto first=stage(seed,ins(marker));receipt(first,0,1);
    auto before=original;before.insert(marker);
    check_pin(seed,original);check_pin(first.store,before);
    const auto f=MemorySession::inspect_bucket_sharing(seed,first.store);
    require(f.previous_buckets==8&&f.current_buckets==8&&f.shared_payloads==0&&
            f.current_sealed==(sharing?8:0),"initial freeze boundary");
    auto changed=Triple{iri('s',1),iri('p',1),iri('o',2)};
    auto pin=first.store;
    std::optional<MemorySession::Staged> second;
    std::istringstream q("SELECT ?o WHERE { "+iri('s',1)+" "+iri('p',1)+" ?o }");
    pin.select(triplebit::parse_query(q),[&](const Store::Row& r){
        require(!second&&r.size()==1&&r[0]==iri('o',1),"old live callback");
        auto old=r[0];second.emplace(stage(pin,del(row(1,1))+"; "+ins(changed)));
        require(old==iri('o',1),"borrowed view stable");
    });
    require(second.has_value(),"callback observed");receipt(*second,1,1);
    auto expected=before;expected.erase(row(1,1));expected.insert(changed);
    check_pin(pin,before);check_pin(second->store,expected);
    const auto d=MemorySession::inspect_bucket_sharing(pin,second->store);
    require(d.previous_buckets==8&&d.current_buckets==8&&d.previous_rows==before.size()&&
            d.shared_payloads==(sharing?7:0)&&d.shared_rows==(sharing?before.size()-1089:0)&&
            d.previous_sealed==(sharing?8:0)&&d.current_sealed==(sharing?8:0)&&
            d.previous_encoded_bytes>0&&d.shared_encoded_bytes<d.previous_encoded_bytes&&
            (sharing ? d.shared_encoded_bytes>0 : d.shared_encoded_bytes==0),
            "exact one changed payload");
    std::cout<<"sealed="<<d.current_sealed<<" shared_payloads="<<d.shared_payloads
             <<" total_payloads="<<d.previous_buckets<<" old_rows="<<d.previous_rows
             <<" shared_rows="<<d.shared_rows<<" compressed_stream_bytes="<<d.previous_encoded_bytes
             <<" shared_stream_bytes="<<d.shared_encoded_bytes<<'\n';
    auto noop=stage(second->store,ins(changed));receipt(noop,0,0);
    require(MemorySession::inspect_bucket_sharing(second->store,noop.store).shared_payloads==8,"no-op original identity");
    auto novel=Triple{iri('s',3),iri('p',9),iri('o',9999)};
    auto third=stage(second->store,ins(novel));receipt(third,0,1);
    require(MemorySession::inspect_bucket_sharing(second->store,third.store).shared_payloads==(sharing?8:0),"new predicate");
    auto fourth=stage(third.store,del(novel));receipt(fourth,1,0);
    require(MemorySession::inspect_bucket_sharing(third.store,fourth.store).shared_payloads==(sharing?8:0),"deleted predicate");
    check_pin(fourth.store,expected);require(!ask(second->store,novel)&&ask(third.store,novel),"novel pin");
    std::stop_source stop;stop.request_stop();
    bool cancel=false,invalid=false;
    try{(void)stage(second->store,ins(novel),stop.get_token());}catch(const std::runtime_error&){cancel=true;}
    try{(void)stage(second->store,ins(novel)+"; DELETE WHERE { ?s ?p ?o }");}catch(const std::exception&){invalid=true;}
    require(cancel&&invalid,"cancel and reject");
    check_pin(second->store,expected);check_pin(pin,before);
    snapshots(second->store,expected);
}
void cap_oracle() {
    Rows input;for(std::size_t p=0;p<4096;++p)input.insert(row(p,0));
    auto seed=build(input);
    auto extra=Triple{iri('s',1),iri('p',0),iri('o',1)};
    auto a=stage(seed,ins(extra));receipt(a,0,1);
    require(MemorySession::inspect_bucket_sharing(a.store,a.store).current_sealed==(sharing?4096:0),"cap exact");
    auto b=stage(a.store,ins(row(4096,0)));receipt(b,0,1);
    auto d=MemorySession::inspect_bucket_sharing(a.store,b.store);
    require(d.current_buckets==4097&&d.current_sealed==(sharing?4096:0)&&d.shared_payloads==(sharing?4096:0),"cap overflow stays inline");
    auto c=stage(b.store,del(row(4096,0)));receipt(c,1,0);
    require(MemorySession::inspect_bucket_sharing(c.store,c.store).current_sealed==(sharing?4096:0),"cap reclaim");
    input.insert(extra);require(all(a.store)==input&&all(c.store)==input,"cap exact old and new");
    input.insert(row(4096,0));
    auto large=build(input);
    auto x=stage(large,ins(row(0,2)));receipt(x,0,1);
    require(MemorySession::inspect_bucket_sharing(large,x.store).current_sealed==0,"oversized initial directory stays inline");
    auto single=build({row(0,0)});
    auto y=stage(single,ins(row(0,1)));receipt(y,0,1);
    require(MemorySession::inspect_bucket_sharing(single,y.store).current_sealed==0,"one predicate stays inline");
}
#if defined(__linux__)
void retention() {
    using Owner=triplebit::experimental::MemoryGenerationOwner;
    Owner owner({4,3,16,65536});
    auto initial=owner.update(ins(row(0,0))+"; "+ins(row(1,0)),owner.version());
    auto first=owner.pin();
    auto a=owner.update(ins(row(0,1)),initial.current);
    auto second=owner.pin();
    auto b=owner.update(ins(row(1,1)),a.current);
    require(first.version()==initial.current&&second.version()==a.current&&
            first.size()==2&&second.size()==3&&owner.pin().size()==4,"distinct old pins");
    bool busy=false,stale=false;
    try{(void)owner.update(ins(row(0,2)),b.current);}catch(const Owner::Busy&){busy=true;}
    try{(void)owner.update(ins(row(0,2)),a.current);}catch(const Owner::Stale&){stale=true;}
    require(busy&&stale&&owner.version()==b.current,"retention/stale unchanged");
}
#endif
}
int main(){
    try {
        sharing_oracle();cap_oracle();
#if defined(__linux__)
        retention();
#endif
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
