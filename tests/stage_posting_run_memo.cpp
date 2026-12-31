// Focused in-memory MemorySession stage correctness only; no timing, files or native admission.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <cstddef>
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
std::size_t frames = 0;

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
void frame(std::string_view name, std::string_view action, std::size_t rows,
           std::uint64_t deleted, std::uint64_t inserted, std::size_t old_rows) {
    std::cout << "TBPR1 " << name << ' ' << action << ' ' << rows << ' '
              << deleted << ' ' << inserted << ' ' << old_rows << '\n';
    ++frames;
}
void basic(std::string_view name, const Rows& original, const Triple& removed, bool extended) {
    need(original.contains(removed) && original.size() > 1, "exact scene removal/witness");
    const auto n = original.size();
    const Store seed = build(original);
    verify(seed, original, removed);
    frame(name, "seed", n, 0, 0, n);
    Store current = seed;
    {
        auto reduced_rows = original;
        need(reduced_rows.erase(removed) == 1, "independent deletion oracle");
        auto reduced = stage(seed, del(removed));
        receipt(reduced, 1, 0);
        verify(reduced.store, reduced_rows, removed);
        verify(seed, original, removed);
        frame(name, "delete", n - 1, 1, 0, n);

        // A real immutable Store read callback is held across one fresh private
        // stage; the borrowed lexical view and the entire old callback bag stay exact.
        const auto& [ws,wp,wo] = *reduced_rows.begin();
        (void)wo;
        Values callback;
        std::optional<MemorySession::Staged> restored;
        reduced.store.select(query("SELECT ?o WHERE { "+ws+" "+wp+" ?o }"), [&](const Store::Row& row) {
            need(row.size() == 1, "held callback width");
            const auto borrowed = row[0];
            const std::string saved(borrowed);
            if (!restored) restored.emplace(stage(reduced.store, add(removed)));
            need(borrowed == saved, "immutable callback view survives private stage");
            callback.emplace(saved);
        });
        need(restored.has_value() && callback == objects(reduced_rows, ws, wp), "held old callback exact bag");
        receipt(*restored, 0, 1);
        verify(restored->store, original, removed);
        verify(reduced.store, reduced_rows, removed);
        verify(seed, original, removed);
        frame(name, "restore_held", n, 0, 1, n - 1);
        if (!extended) return;
        current = std::move(restored->store);
    }
    // Degree-one sparse control with two exact existing-ID deletions and
    // two exact insertions: after staging, both directions remain degree one.
    // Neither single-pair endpoint delta nor B1 two-single-triple guard admits it.
    if (name == "sparse8202") {
        const auto a = edge(0,0,0), b = edge(1,0,1), c = edge(0,0,1), d = edge(1,0,0);
        auto swap_rows = original;
        need(swap_rows.erase(a)==1 && swap_rows.erase(b)==1 && swap_rows.insert(c).second && swap_rows.insert(d).second, "independent existing-term swap oracle");
        const auto request = "DELETE DATA { "+rdf(a)+" "+rdf(b)+" }; INSERT DATA { "+rdf(c)+" "+rdf(d)+" }";
        auto swap = stage(current, request); receipt(swap,2,2);
        verify(swap.store,swap_rows,c); verify(current,original,a);
        frame(name,"existing_swap",n,2,2,n);
        current = std::move(swap.store);
        auto back = stage(current,"DELETE DATA { "+rdf(c)+" "+rdf(d)+" }; INSERT DATA { "+rdf(a)+" "+rdf(b)+" }"); receipt(back,2,2);
        verify(back.store,original,a); verify(current,swap_rows,c);
        frame(name,"existing_restore",n,2,2,n);
        current = std::move(back.store);
    }
    const Triple absent{"<urn:post:missing>","<urn:post:p00000>","<urn:post:o00000>"};
    {
        auto noop = stage(current, add(removed)+"; "+del(absent));
        receipt(noop, 0, 0);
        verify(noop.store, original, removed); verify(current, original, removed);
        frame(name, "noop", n, 0, 0, n);
    }

    const Triple novel{"<urn:post:novel-s>","<urn:post:novel-p>","<urn:post:novel-o>"};
    auto more = original;
    need(more.insert(novel).second, "independent novel insertion oracle");
    {
        auto added = stage(current, add(novel));
        receipt(added, 0, 1);
        verify(added.store, more, novel); verify(current, original, novel);
        frame(name, "novel", n + 1, 0, 1, n);
        current = std::move(added.store);
    }
    {
        auto net = stage(current, del(novel)+"; "+add(novel));
        receipt(net, 1, 1);
        verify(net.store, more, novel); verify(current, more, novel);
        frame(name, "net_zero", n + 1, 1, 1, n + 1);
        current = std::move(net.store);
    }

    std::stop_source stop;
    stop.request_stop();
    bool cancelled = false;
    try { (void)stage(current, del(novel), stop.get_token()); }
    catch (const std::runtime_error& e) { cancelled = std::string_view(e.what()) == "query cancelled"; }
    need(cancelled, "pre-cancelled private stage rejects");
    verify(current, more, novel); verify(seed, original, removed);
    frame(name, "pre_cancel", n + 1, 0, 0, n + 1);

    bool rejected = false;
    try { (void)stage(current, del(novel)+"; CLEAR DEFAULT"); }
    catch (const std::invalid_argument&) { rejected = true; }
    need(rejected, "unsupported multi-operation rejects before applying");
    verify(current, more, novel); verify(seed, original, removed);
    frame(name, "unsupported", n + 1, 0, 0, n + 1);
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
} // namespace
int main() {
    try {
        std::cout << "TBPR1 BEGIN\n";
        basic("sparse8202",sparse(),edge(1024,0,1024),true);
        basic("dense64x64",dense(),edge(32,0,0),true);
        basic("skew8202",skew(),edge(0,0,1024),true);
        basic("crossblock2050",cross(2050),edge(0,0,1024),true);
        basic("multi65x17x3",multiple(),edge(60,1,4),true);
        for (const std::size_t n : {1023,1024,1025,2047,2048,2049})
            basic("boundary"+std::to_string(n),cross(n),edge(0,0,n-1),false);
        need(frames==60,"exact focused frame inventory");
        std::cout << "TBPR1 END " << frames << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
