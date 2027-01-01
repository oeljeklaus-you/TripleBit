#pragma once
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <utility>
#include <stop_token>

#if !defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION != 1 || !defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY != 1
#error "Focused pair requires fixed B1=1 and S2=1"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_B1_DUAL_POSTING_OVERRIDES) && TRIPLEBIT_PRIVATE_MEMORY_B1_DUAL_POSTING_OVERRIDES != 1
#error "New macro absent or 1 only"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS) || defined(TRIPLEBIT_PRIVATE_MEMORY_MISSING_DELETE_PRECLONE) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP)
#error "No other candidate"
#endif
namespace {
using triplebit::Store;
using triplebit::Query;
using triplebit::experimental::MemorySession;
using Triple = std::array<std::string, 3>;
using Rows = std::set<Triple>;
using Maybe = std::optional<Triple>;
using Pairs = std::multiset<std::pair<std::string, std::string>>;
using Bag = std::multiset<std::string>;
constexpr std::size_t seed_rows = 20515;
void need(bool ok, const char* message) { if (!ok) throw std::runtime_error(message); }
std::string v(std::string_view kind, unsigned n) { return "<urn:b1dp:" + std::string(kind) + std::to_string(n) + ">"; }
const std::string a = "<urn:b1dp:a>", p = "<urn:b1dp:p>";
Triple edge(unsigned n, bool variant = false) { return {v(variant ? "u" : "s", n), p, v(variant ? "b" : "o", n)}; }
std::string line(const Triple& t) { return t[0] + " " + t[1] + " " + t[2] + " ."; }
std::string request(const Maybe& old, const Maybe& newer) {
    std::string text;
    if (old) text = "DELETE DATA { " + line(*old) + " }";
    if (newer) {
        if (old) text += "; ";
        text += "INSERT DATA { " + line(*newer) + " }";
    }
    need(!text.empty() && text.size() < 512, "exact bounded request");
    return text;
}
std::pair<unsigned,unsigned> mutate(Rows& rows, const Maybe& old, const Maybe& newer) {
    unsigned d = old ? static_cast<unsigned>(rows.erase(*old)) : 0;
    unsigned i = newer ? static_cast<unsigned>(rows.insert(*newer).second) : 0;
    return {d,i};
}
Query query(const std::string& text) { std::istringstream in(text); return triplebit::parse_query(in); }
Pairs pairs(const Store& graph, const std::string& text) {
    Pairs found;
    graph.select(query(text), [&](const Store::Row& row) {
        need(row.size() == 2, "exact pair width");
        found.emplace(std::string(row[0]), std::string(row[1]));
    });
    return found;
}
Bag bag(const Store& graph, const std::string& text) {
    Bag found;
    graph.select(query(text), [&](const Store::Row& row) {
        need(row.size() == 1, "exact bag width");
        found.emplace(row[0]);
    });
    return found;
}
void verify(const Store& graph, const Rows& want, const std::vector<Triple>& probes) {
    Rows found;
    std::size_t count=0;
    graph.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o . }"), [&](const Store::Row& row) {
        need(row.size()==3, "exact triple width");
        found.insert({std::string(row[0]),std::string(row[1]),std::string(row[2])});
        ++count;
    });
    need(found==want && count==found.size() && count==graph.size(), "exact full lexical bag");
    for (const auto& t : probes) {
        Pairs so, os;
        Bag out, in;
        for (const auto& u : want) {
            if (u[0] == t[0]) { so.emplace(u[1],u[2]); out.emplace(u[1]); }
            if (u[2] == t[2]) { os.emplace(u[0],u[1]); in.emplace(u[1]); }
        }
        need(pairs(graph,"SELECT ?p ?o WHERE { "+t[0]+" ?p ?o . }")==so,"exact outgoing pairs");
        need(pairs(graph,"SELECT ?s ?p WHERE { ?s ?p "+t[2]+" . }")==os,"exact incoming pairs");
        need(bag(graph,"SELECT ?p WHERE { "+t[0]+" ?p ?o . }")==out,"exact outgoing multiplicity");
        need(bag(graph,"SELECT ?p WHERE { ?s ?p "+t[2]+" . }")==in,"exact incoming multiplicity");
        need(graph.ask(query("ASK WHERE { "+line(t)+" }"))==want.contains(t),"exact edge presence");
    }
}
Store seed(Rows& rows) {
    std::ostringstream text;
    std::set<std::string> dictionary;
    const auto add=[&](const Triple& t) {
        need(rows.insert(t).second, "unique ordered seed");
        for (const auto& term : t) dictionary.insert(term);
        text << line(t) << '\n';
    };
    for (unsigned j=0;j<7;++j) add({v("x",0),v("q",j),v("x",0)});
    for (unsigned i=0;i<4096;++i) {
        add({v("x",i),a,v("s",i)}); add({v("x",i),a,v("u",i)});
        add({v("o",i),a,v("x",i)}); add({v("b",i),a,v("x",i)});
        add(edge(i));
    }
    for (unsigned j=0;j<7;++j) {
        const auto q=v("q",j);
        add({v("u",100),q,v("x",100)}); add({v("x",200),q,v("b",200)});
        add({v("s",300),q,v("x",300)}); add({v("s",350),v("w",j),v("x",350)});
    }
    need(rows.size()==seed_rows && dictionary.size()+1==20497, "exact lexical seed and S2 domain");
    std::istringstream in(text.str());
    auto graph=Store::build(in);
    need(graph.size()==rows.size(), "exact seed cardinality");
    const Triple trigger{v("x",0),a,v("s",1)};
    need(rows.insert(trigger).second, "known freeze trigger absent");
    std::istringstream setup(request({},trigger));
    auto staged=MemorySession::stage(graph,setup,{});
    need(staged.changes.deleted==0 && staged.changes.inserted==1, "exact S2 setup receipt");
    verify(staged.store,rows,{edge(10),edge(10,true),{v("x",0),a,v("x",0)}});
    return std::move(staged.store);
}
}
