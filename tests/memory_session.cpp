// Independent regression for immutable volatile generations and rollback.
// Runs entirely in memory without durable database paths.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <tuple>
#include <stop_token>
#include <utility>
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple = std::tuple<std::string,std::string,std::string>;
using Rows = std::set<Triple>;
void require(bool value,const char* reason) {if (!value) throw std::runtime_error(reason);}
Rows all(const Store& store) {
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    const auto query=triplebit::parse_query(in);
    Rows found;
    std::size_t n=0;
    store.select(query,[&](const Store::Row& row){
        require(row.size()==3,"row shape");
        found.emplace(std::string(row[0]),std::string(row[1]),std::string(row[2]));
        ++n;
    });
    require(n==found.size()&&n==store.size(),"duplicate or missing triple");
    return found;
}
MemorySession::Staged stage(const Store& st,std::string text,std::stop_token token={}) {
    std::istringstream in(std::move(text));
    return MemorySession::stage(st,in,token);
}
using PairRows=std::multiset<std::pair<std::string,std::string>>;
PairRows endpoints(const Store& store,const std::string& text) {
    std::istringstream in(text);
    PairRows found;
    store.select(triplebit::parse_query(in),[&](const Store::Row& row){
        require(row.size()==2,"endpoint row shape");
        found.emplace(std::string(row[0]),std::string(row[1]));
    });
    return found;
}
void directional_postings() {
    const Rows original{{"<urn:a>","<urn:p>","<urn:x>"},{"<urn:b>","<urn:p>","<urn:x>"},
                        {"<urn:a>","<urn:q>","<urn:y>"},{"<urn:c>","<urn:r>","<urn:z>"}};
    auto seed=stage(Store{},"INSERT DATA { <urn:a> <urn:p> <urn:x> . <urn:b> <urn:p> <urn:x> . <urn:a> <urn:q> <urn:y> . <urn:c> <urn:r> <urn:z> . }");
    require(seed.changes.inserted==4&&all(seed.store)==original,"directional seed");
    const Store old=seed.store;
    auto unchanged=stage(old,"INSERT DATA { <urn:a> <urn:p> <urn:x> . }; DELETE DATA { <urn:missing> <urn:p> <urn:x> . }");
    require(unchanged.changes.inserted==0&&unchanged.changes.deleted==0&&all(unchanged.store)==original,"directional true no-op");
    auto net=stage(old,"DELETE DATA { <urn:a> <urn:p> <urn:x> . }; INSERT DATA { <urn:a> <urn:p> <urn:x> . }");
    require(net.changes.inserted==1&&net.changes.deleted==1&&all(net.store)==original,"directional positive net zero");
    auto changed=stage(net.store,"DELETE DATA { <urn:a> <urn:p> <urn:x> . <urn:a> <urn:q> <urn:y> . }; INSERT DATA { <urn:a> <urn:r> <urn:y> . }");
    const Rows after{{"<urn:b>","<urn:p>","<urn:x>"},{"<urn:a>","<urn:r>","<urn:y>"},{"<urn:c>","<urn:r>","<urn:z>"}};
    require(changed.changes.inserted==1&&changed.changes.deleted==2&&all(changed.store)==after&&all(old)==original,"directional changed bag");
    require(endpoints(changed.store,"SELECT ?p ?o WHERE { <urn:a> ?p ?o }")==PairRows{{"<urn:r>","<urn:y>"}},"outgoing rebuilt");
    require(endpoints(changed.store,"SELECT ?s ?p WHERE { ?s ?p <urn:x> }")==PairRows{{"<urn:b>","<urn:p>"}},"incoming retained");
    require(endpoints(changed.store,"SELECT ?s ?p WHERE { ?s ?p <urn:y> }")==PairRows{{"<urn:a>","<urn:r>"}},"incoming moved");
    require(endpoints(changed.store,"SELECT ?s ?o WHERE { ?s <urn:q> ?o }").empty(),"empty removed predicate");
    require(endpoints(old,"SELECT ?p ?o WHERE { <urn:a> ?p ?o }")==PairRows{{"<urn:p>","<urn:x>"},{"<urn:q>","<urn:y>"}},"pinned outgoing");
    require(endpoints(old,"SELECT ?s ?p WHERE { ?s ?p <urn:x> }")==PairRows{{"<urn:a>","<urn:p>"},{"<urn:b>","<urn:p>"}},"pinned incoming");
    auto fresh=stage(changed.store,"INSERT DATA { <urn:a> <urn:novel> <urn:fresh> . }");
    require(fresh.changes.inserted==1&&fresh.changes.deleted==0&&all(changed.store)==after,"novel term old graph");
    require(endpoints(fresh.store,"SELECT ?s ?p WHERE { ?s ?p <urn:fresh> }")==PairRows{{"<urn:a>","<urn:novel>"}},"novel term incoming");
}
int main() {
    try {
        const Store empty;
        auto first=stage(empty,"INSERT DATA { <urn:a> <urn:p> <urn:b> . }");
        const Store pinned=first.store;
        const Rows a{{"<urn:a>","<urn:p>","<urn:b>"}};
        require(first.changes.inserted==1&&first.changes.deleted==0,"insert count");
        require(all(empty).empty()&&all(pinned)==a,"old generation isolation");
        auto second=stage(pinned,"DELETE DATA { <urn:a> <urn:p> <urn:b> . }; INSERT DATA { <urn:c> <urn:p> <urn:d> . }");
        const Rows b{{"<urn:c>","<urn:p>","<urn:d>"}};
        require(second.changes.inserted==1&&second.changes.deleted==1&&all(second.store)==b&&all(pinned)==a,"pinned generation mutated");
        const auto noop=stage(second.store,"INSERT DATA { <urn:c> <urn:p> <urn:d> . }");
        require(noop.changes.inserted==0&&noop.changes.deleted==0&&all(noop.store)==b,"no-op changed data");
        bool rejected=false;
        try { (void)stage(pinned,"INSERT DATA { <urn:e> <urn:p> <urn:f> . }; CLEAR DEFAULT"); } catch(const std::invalid_argument&) {rejected=true;}
        require(rejected&&all(pinned)==a&&all(second.store)==b,"unsupported script partially applied");
        std::stop_source cancel;cancel.request_stop();rejected=false;
        try { (void)stage(pinned,"INSERT DATA { <urn:e> <urn:p> <urn:f> . }",cancel.get_token()); }
        catch (const std::runtime_error& e) {rejected=std::string(e.what())=="query cancelled";}
        require(rejected&&all(pinned)==a&&all(second.store)==b,"cancelled generation mutated");
        directional_postings();
        std::cout<<"PASS pinned immutable old/new/no-op/unsupported/cancelled generations and directional postings\n";
    } catch (const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
