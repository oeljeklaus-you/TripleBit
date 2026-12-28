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
        std::cout<<"PASS pinned immutable old/new/no-op/unsupported/cancelled generations\n";
    } catch (const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
}
