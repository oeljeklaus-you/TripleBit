// SOURCE-ONLY draft: fixed synthetic single-owner stage benchmark, not authorized to execute.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <cstddef>
#include <cerrno>
#include <unistd.h>
#include <chrono>
#include <limits>
#include <vector>
#include <array>
#include <initializer_list>
#include <cstdint>
#include <iostream>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>

namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Triple = std::tuple<std::string,std::string,std::string>;
using Rows = std::set<Triple>;
using Pairs = std::multiset<std::pair<std::string,std::string>>;
using Values = std::multiset<std::string>;
#if defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) && TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO != 0 && TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO != 1
#error "exact private posting-run memo mode required"
#endif

// Source-pinned CI-only pre-work protocol. No graph, fixture or worker exists yet.
// A zero-length read resolves the POSIX read path without consuming input.
// The exact READY frame is atomic on a blocking pipe; any partial write fails.
// The only accepted grant is one ASCII G followed by EOF, before run() begins.
static bool prework_barrier() noexcept {
  constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
  unsigned char grant=0, extra=0;
  ssize_t k;
  do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
  if(k!=0)return false;
  do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
  if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
  do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
  if(k!=1||grant!='G')return false;
  do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
  return k==0;
}

void need(bool good, const char* why) {
    if (!good) throw std::runtime_error(why);
}
std::string term(char kind, std::size_t i) {
    auto digits = std::to_string(i);
    need(digits.size() <= 5, "bounded synthetic term index");
    return "<urn:post:" + std::string(1, kind) + std::string(5 - digits.size(), '0') + digits + ">";
}
Triple edge(std::size_t s, std::size_t p, std::size_t o) {
    return {term('s', s), term('p', p), term('o', o)};
}
std::string rdf(const Triple& row) {
    return std::get<0>(row) + " " + std::get<1>(row) + " " + std::get<2>(row) + " .";
}
std::string add(const Triple& row) { return "INSERT DATA { " + rdf(row) + " }"; }
std::string del(const Triple& row) { return "DELETE DATA { " + rdf(row) + " }"; }
Store build(const Rows& rows) {
    std::ostringstream out;
    for (const auto& row : rows) out << rdf(row) << '\n';
    std::istringstream in(out.str());
    return Store::build(in);
}
MemorySession::Staged stage(const Store& store, std::string request, std::stop_token stop = {}) {
    std::istringstream in(std::move(request));
    return MemorySession::stage(store, in, stop);
}
triplebit::Query query(const std::string& text) {
    std::istringstream in(text);
    return triplebit::parse_query(in);
}
Rows all(const Store& store) {
    Rows result;
    std::size_t count = 0;
    store.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"), [&](const Store::Row& row) {
        need(row.size() == 3, "full row width");
        result.emplace(std::string(row[0]), std::string(row[1]), std::string(row[2]));
        ++count;
    });
    need(count == result.size() && count == store.size(), "full exact bag cardinality");
    return result;
}
Pairs pairs(const Store& store, const std::string& text) {
    Pairs result;
    store.select(query(text), [&](const Store::Row& row) {
        need(row.size() == 2, "pair row width");
        result.emplace(std::string(row[0]), std::string(row[1]));
    });
    return result;
}
Values values(const Store& store, const std::string& text) {
    Values result;
    store.select(query(text), [&](const Store::Row& row) {
        need(row.size() == 1, "value row width");
        result.emplace(row[0]);
    });
    return result;
}
Values objects(const Rows& rows, const std::string& subject, const std::string& predicate) {
    Values result;
    for (const auto& [s,p,o] : rows)
        if (s == subject && p == predicate) result.insert(o);
    return result;
}
void verify(const Store& store, const Rows& rows, const Triple& probe) {
    need(all(store) == rows, "full exact lexical bag");
    const auto& [s,p,o] = probe;
    Pairs outgoing, incoming;
    Values fixed_out, fixed_in;
    for (const auto& [x,y,z] : rows) {
        if (x == s) outgoing.emplace(y,z);
        if (z == o) incoming.emplace(x,y);
        if (x == s && y == p) fixed_out.insert(z);
        if (z == o && y == p) fixed_in.insert(x);
    }
    need(pairs(store,"SELECT ?p ?o WHERE { "+s+" ?p ?o }") == outgoing, "variable-predicate outgoing exact bag");
    need(pairs(store,"SELECT ?s ?p WHERE { ?s ?p "+o+" }") == incoming, "variable-predicate incoming exact bag");
    need(values(store,"SELECT ?o WHERE { "+s+" "+p+" ?o }") == fixed_out, "fixed-predicate SO exact bag");
    need(values(store,"SELECT ?s WHERE { ?s "+p+" "+o+" }") == fixed_in, "fixed-predicate OS exact bag");
    need(pairs(store,"SELECT ?p ?o WHERE { <urn:post:missing> ?p ?o }").empty(), "absent outgoing key");
    need(pairs(store,"SELECT ?s ?p WHERE { ?s ?p <urn:post:missing> }").empty(), "absent incoming key");
    need(store.ask(query("ASK WHERE { "+rdf(probe)+" }")) == rows.contains(probe), "exact point membership");
}
void receipt(const MemorySession::Staged& result, std::uint64_t deleted, std::uint64_t inserted) {
    need(result.changes.deleted == deleted && result.changes.inserted == inserted, "exact stage receipt");
}
Rows sparse() {
    Rows r;
    for (std::size_t i=0;i<8202;++i) r.insert(edge(i,0,i));
    return r;
}
Rows dense() {
    Rows r;
    for (std::size_t s=0;s<64;++s) for(std::size_t o=0;o<64;++o) r.insert(edge(s,0,o));
    return r;
}
Rows skew() {
    Rows r;
    for (std::size_t i=0;i<8202;++i) r.insert(edge(i<2050?0:i,0,i));
    return r;
}
Rows cross(std::size_t n) {
    Rows r;
    for (std::size_t i=0;i<n;++i) r.insert(edge(0,0,i));
    return r;
}
Rows multiple() {
    Rows r;
    for (std::size_t p=0;p<3;++p) for(std::size_t s=0;s<65;++s) for(std::size_t o=0;o<17;++o) r.insert(edge(s,p,o));
    return r;
}
struct Work {
    std::string request;
    std::uint64_t deleted, inserted;
};
using Clock=std::chrono::steady_clock;
std::uint64_t ns(Clock::duration delta) {
    auto value=std::chrono::duration_cast<std::chrono::nanoseconds>(delta).count();
    need(value>0,"positive direct stage clock");
    return static_cast<std::uint64_t>(value);
}
void u32(std::uint32_t n) {
    for (unsigned i=0;i<4;++i) std::cout.put(static_cast<char>((n>>(8*i))&0xffu));
}
void u64(std::uint64_t n) {
    for (unsigned i=0;i<8;++i) std::cout.put(static_cast<char>((n>>(8*i))&0xffu));
}
void write_scene(std::uint32_t id,const Rows& seed_rows,const Triple& probe,
                 const std::vector<Work>& cycle,const Rows& final_rows,
                 std::uint32_t samples_stride,std::uint32_t warm_count) {
    need(!cycle.empty() && samples_stride>0 && warm_count<=32,"fixed work inventory");
    {
    Store warm=build(seed_rows);
    for (std::size_t i=0;i<warm_count;++i) {
        auto r=stage(warm,cycle.at(i).request);
        receipt(r,cycle.at(i).deleted,cycle.at(i).inserted);
        warm=std::move(r.store);
    }
    verify(warm,seed_rows,probe);
    // Warm-up private owner released before the measured owner is built.
    }
    Store current=build(seed_rows);
    verify(current,seed_rows,probe);
    std::vector<std::uint32_t> samples;
    samples.reserve((cycle.size()+samples_stride-1)/samples_stride);
    std::uint64_t total=0, deleted=0, inserted=0;
    const auto wall_begin=Clock::now();
    for (std::size_t i=0;i<cycle.size();++i) {
        const auto& op=cycle.at(i);
        // Request text is fixed before clocks. Stream construction, parser,
        // private staging/rebuild, result move and old owner release are timed.
        const auto begin=Clock::now();
        auto result=stage(current,op.request);
        current=std::move(result.store);
        const auto duration=ns(Clock::now()-begin);
        need(total<=std::numeric_limits<std::uint64_t>::max()-duration,"direct ns sum checked");
        total+=duration;
        receipt(result,op.deleted,op.inserted);
        deleted+=result.changes.deleted;inserted+=result.changes.inserted;
        if (i%samples_stride==0) {
            need(duration<=std::numeric_limits<std::uint32_t>::max(),"bounded raw sample duration");
            samples.push_back(static_cast<std::uint32_t>(duration));
        }
    }
    const auto wall=ns(Clock::now()-wall_begin);
    need(total<=wall && wall<=175000000000ull,"checked direct/wall duration");
    verify(current,final_rows,probe);
    need(samples.size()==(cycle.size()+samples_stride-1)/samples_stride,"exact sample count");
    // Explicit little-endian raw sample frames; no embedded macro role label.
    u32(id);u32(static_cast<std::uint32_t>(seed_rows.size()));
    u32(static_cast<std::uint32_t>(final_rows.size()));u32(static_cast<std::uint32_t>(cycle.size()));
    u32(samples_stride);u32(static_cast<std::uint32_t>(samples.size()));
    u64(deleted);u64(inserted);u64(total);u64(wall);
    for(auto n:samples)u32(n);
}
std::vector<Work> toggle(const Triple& row,std::uint32_t n) {
    need(n%2==0,"whole toggle cycles");
    std::vector<Work> out;out.reserve(n);
    const auto remove=del(row),restore=add(row);
    for(std::uint32_t i=0;i<n;i+=2) {
        out.push_back({remove,1,0});out.push_back({restore,0,1});
    }
    return out;
}
std::vector<Work> sparse_swap(std::uint32_t n) {
    need(n%2==0,"whole sparse swap cycles");
    const auto a=edge(0,0,0),b=edge(1,0,1),c=edge(0,0,1),d=edge(1,0,0);
    const auto swap="DELETE DATA { "+rdf(a)+" "+rdf(b)+" }; INSERT DATA { "+rdf(c)+" "+rdf(d)+" }";
    const auto back="DELETE DATA { "+rdf(c)+" "+rdf(d)+" }; INSERT DATA { "+rdf(a)+" "+rdf(b)+" }";
    std::vector<Work> out;out.reserve(n);
    for(std::uint32_t i=0;i<n;i+=2) {out.push_back({swap,2,2});out.push_back({back,2,2});}
    return out;
}
std::vector<Work> noop(const Triple& row,std::uint32_t n) {
    return std::vector<Work>(n,Work{add(row),0,0});
}
std::vector<Work> novel(std::uint32_t n) {
    need(n%2==0,"whole novel cycles");
    std::vector<Work> out;out.reserve(n);
    for(std::uint32_t i=0;i<n/2;++i) {
        Triple row{term('x',i),term('y',i),term('z',i)};
        out.push_back({add(row),0,1});out.push_back({del(row),1,0});
    }
    return out;
}
void run(std::uint32_t id,const Rows& rows,const Triple& probe,const std::vector<Work>& cycle,
         std::uint32_t stride=1) {
    write_scene(id,rows,probe,cycle,rows,stride,16);
}
} // namespace
int main() {
    if(!prework_barrier())return 2;
    try {
        std::cout.write("TBPM1\0\0\0",8);
        u32(8);
        run(1,sparse(),edge(0,0,0),sparse_swap(512));
        run(2,dense(),edge(32,0,0),toggle(edge(32,0,0),512));
        run(3,skew(),edge(0,0,1024),toggle(edge(0,0,1024),512));
        run(4,cross(2050),edge(0,0,1024),toggle(edge(0,0,1024),512));
        run(5,multiple(),edge(60,1,4),toggle(edge(60,1,4),512));
        run(6,cross(2),edge(0,0,1),toggle(edge(0,0,1),16384),17);
        run(7,dense(),edge(32,0,0),noop(edge(32,0,0),16384),17);
        run(8,dense(),edge(32,0,0),novel(512));
        std::cout.write("TBPM1END",8);
        need(static_cast<bool>(std::cout),"exact binary receipt written");
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n';return 1;
    }
}
