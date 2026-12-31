// Validation-only focused source. No workflow or native launch authority.
// Link against the candidate source plus EXACT_NOOP_FOCUS_ONLY.patch only.
#include <triplebit.hpp>
#include "storage/memory_session.hpp"
#include "storage/memory_generation.hpp"
#include "sparql/syntax.hpp"

#include <array>
#include <cstdint>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#if !defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP_TEST_HOOK) || !TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP_TEST_HOOK
#error "focused validation must link the distinct route-witness build"
#endif

namespace {
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Owner = triplebit::experimental::MemoryGenerationOwner;
using Triple = std::array<std::string, 3>;
using Rows = std::set<Triple>;
thread_local std::array<unsigned, 4> route{};
unsigned route_index=0;
constexpr std::string_view base = "https://noop.invalid/";
constexpr std::string_view type = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
#if defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) && TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP
constexpr bool gate = true;
#else
constexpr bool gate = false;
#endif
void need(bool value, const char* why) {
    if (!value) throw std::runtime_error(why);
}
void clear_route() { route.fill(0); }
void exact_route(unsigned expected) {
    std::array<unsigned, 4> wanted{};
    if (expected) wanted.at(expected) = 1;
    need(route == wanted, "exact native route counts");
    std::cout << "EXACT_NOOP_ROUTE index=" << ++route_index
              << " expected=" << expected << " insert=" << route[1]
              << " delete=" << route[2] << " clone=" << route[3] << '\n';
}
unsigned fast(unsigned r) { return gate ? r : 3U; }
std::string iri(std::string_view local) { return "<" + std::string(base) + std::string(local) + ">"; }
std::string n2(unsigned n) { return (n < 10 ? "0" : "") + std::to_string(n); }
Triple tr(std::string_view s, std::string_view p, std::string_view o) {
    return {iri(s), iri(p), iri(o)};
}
Triple typ(std::string_view s, std::string_view o) { return {iri(s), std::string(type), iri(o)}; }
std::string triple(const Triple& x) { return x[0] + " " + x[1] + " " + x[2] + " .\n"; }
std::string data(const Rows& rows) {
    std::string s;
    for (const auto& x : rows) s += triple(x);
    return s;
}
std::string request(bool insert, const Triple& x) {
    return std::string(insert ? "INSERT DATA { " : "DELETE DATA { ") + triple(x) + " }";
}
std::string request(bool insert, const Rows& x) {
    return std::string(insert ? "INSERT DATA { " : "DELETE DATA { ") + data(x) + " }";
}
triplebit::Query query(std::string_view text) {
    std::istringstream in{std::string(text)};
    return triplebit::parse_query(in);
}
Rows read(const Store& s) {
    Rows rows;
    std::uint64_t total = 0;
    s.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"), [&](const Store::Row& row) {
        need(row.size() == 3, "full row width");
        rows.insert({std::string(row[0]), std::string(row[1]), std::string(row[2])});
        ++total;
    });
    need(total == rows.size() && total == s.size(), "exact full lexical bag and size");
    return rows;
}
Store build(const Rows& rows) {
    std::istringstream in(data(rows));
    auto s = Store::build(in);
    need(read(s) == rows, "exact fixture lexical graph");
    return s;
}
void exact_endpoint_views(const Store& s, const Rows& rows, const Triple& focus) {
    std::multiset<std::string> so, os, actual_so, actual_os;
    for (const auto& t : rows) {
        if (t[0] == focus[0] && t[1] == focus[1]) so.insert(t[2]);
        if (t[1] == focus[1] && t[2] == focus[2]) os.insert(t[0]);
    }
    s.select(query("SELECT ?o WHERE { " + focus[0] + " " + focus[1] + " ?o }"),
             [&](const Store::Row& r) { need(r.size() == 1, "SO width"); actual_so.insert(std::string(r[0])); });
    s.select(query("SELECT ?s WHERE { ?s " + focus[1] + " " + focus[2] + " }"),
             [&](const Store::Row& r) { need(r.size() == 1, "OS width"); actual_os.insert(std::string(r[0])); });
    need(so == actual_so && os == actual_os, "exact SO and OS endpoint bags");
    need(s.ask(query("ASK WHERE { " + triple(focus) + " }")) == rows.contains(focus), "exact point membership");
}
void exact_postparse(std::string_view text, bool inserting, const Triple& expected) {
    std::istringstream in{std::string(text)};
    auto ops = triplebit::detail::parse_updates(in, triplebit::detail::UpdateTargets::SingleGraph, 4*1024*1024);
    need(ops.size() == 1 && ops[0].writes.size() == 1 && ops[0].writes.begin()->first.empty() &&
         ops[0].data_clause && !ops[0].where, "expected exact DATA AST");
    const auto& b = ops[0].writes.begin()->second;
    const auto& patterns = inserting ? b.insert : b.remove;
    need(patterns.size() == 1 && (inserting ? b.remove.empty() : b.insert.empty()), "one postparse pattern");
    const auto& t = patterns.front();
    need(!t.subject.variable && !t.predicate.variable && !t.object.variable &&
         t.subject.text == expected[0] && t.predicate.text == expected[1] && t.object.text == expected[2],
         "exact canonical AST spelling");
}
void one(const Store& base_graph, const Rows& baseline, std::string_view text,
         bool inserting, const Triple& expected, unsigned witness) {
    exact_postparse(text, inserting, expected);
    Rows after = baseline;
    const auto n = inserting ? after.insert(expected).second : (after.erase(expected) == 1);
    clear_route();
    std::istringstream in{std::string(text)};
    const auto staged = MemorySession::stage(base_graph, in, {});
    exact_route(witness);
    need(staged.changes.inserted == (inserting && n ? 1U : 0U) &&
         staged.changes.deleted == (!inserting && n ? 1U : 0U), "exact operation receipt");
    need(read(staged.store) == after && read(base_graph) == baseline, "exact after and old graph");
    exact_endpoint_views(staged.store, after, expected);
    exact_endpoint_views(base_graph, baseline, expected);
    std::cout << "EXACT_NOOP_CASE index=" << route_index
              << " ast=exact bag=exact endpoints=exact deleted=" << staged.changes.deleted
              << " inserted=" << staged.changes.inserted << '\n';
}
Rows fixture(bool types = true) {
    Rows rows;
    for (unsigned i = 0; i < 64; ++i) for (unsigned j = 0; j < 64; ++j) {
        rows.insert(tr("s"+n2(i), "p", "o"+n2(j)));
        if (types) rows.insert(typ("s"+n2(i), "o"+n2(j)));
    }
    rows.insert(tr("s99", "marker", "o64")); // known absent endpoint
    rows.insert(tr("s99", "marker", "unused-predicate")); // known term, absent predicate
    rows.insert({iri("s00"), iri("p"), "\"v\""});
    rows.insert({iri("s00"), iri("p"), iri("nonascii-\xc3\xa9")});
    rows.insert({iri("s00"), iri("p"), iri(std::string(300, 'x'))});
    rows.insert({iri("s00"), iri("p"), iri("escaped\\u0020space")});
    return rows;
}
std::string make_form(unsigned form, bool inserting, bool missing, bool rdf_type = false) {
    const std::string verb = inserting ? "INSERT DATA { " : "DELETE DATA { ";
    const std::string obj = missing ? "o64" : "o00";
    switch (form) {
        case 0: return verb + triple(rdf_type ? typ("s00", obj) : tr("s00","p",obj)) + " }";
        case 1: return verb + "<https://noop.invalid/s\\u0030\\u0030> " +
                       (rdf_type ? std::string(type) : iri("p")) + " " + iri(obj) + " . }";
        case 2: return "PREFIX ex: <https://noop.invalid/> " + verb + "ex:s00 " +
                       (rdf_type ? std::string(type) : "ex:p") + " ex:" + obj + " . }";
        case 3: return "BASE <https://noop.invalid/> " + verb + "<s00> " +
                       (rdf_type ? std::string(type) : "<p>") + " <" + obj + "> . }";
        case 4: return verb + iri("s00") + " a " + iri(obj) + " . }";
        default: throw std::logic_error("bad form");
    }
}
void reject_unchanged(const Store& s, const Rows& rows, std::string_view text, std::stop_token stop={}) {
    clear_route();
    bool rejected = false;
    try {
        std::istringstream in{std::string(text)};
        (void)MemorySession::stage(s, in, stop);
    } catch (const std::exception&) { rejected = true; }
    need(rejected, "expected request rejection");
    exact_route(0);
    need(read(s) == rows, "rejection leaves original exact graph");
}
void aliases_and_fallbacks() {
    const Rows rows = fixture();
    const Store s = build(rows);
    // All source spellings tested against actual parser AST before route.
    // Existing pair -> duplicate insert no-op; missing known object -> delete no-op;
    // same spellings changing the graph -> original clone in both modes.
    for (unsigned form = 0; form < 5; ++form) {
        const bool rdf_type = form == 4;
        const auto present = rdf_type ? typ("s00","o00") : tr("s00","p","o00");
        const auto missing = rdf_type ? typ("s00","o64") : tr("s00","p","o64");
        one(s, rows, make_form(form,true,false,rdf_type), true,present,fast(1));
        one(s, rows, make_form(form,false,true,rdf_type), false,missing,fast(2));
        one(s, rows, make_form(form,true,true,rdf_type), true,missing,3);
        one(s, rows, make_form(form,false,false,rdf_type), false,present,3);
    }
    // Unicode alias normalizes to actual non-ASCII AST; escape retained for a
    // forbidden ASCII IRI character also remains outside simple ASCII proof.
    const Triple nonascii{iri("s00"),iri("p"),iri("nonascii-\xc3\xa9")};
    const Triple escaped{iri("s00"),iri("p"),iri("escaped\\u0020space")};
    one(s,rows,"INSERT DATA { <https://noop.invalid/s00> <https://noop.invalid/p> <https://noop.invalid/nonascii-\\u00E9> . }",true,nonascii,3);
    one(s,rows,request(true,escaped),true,escaped,3);
    const Triple literal{iri("s00"),iri("p"),"\"v\""};
    const Triple longiri{iri("s00"),iri("p"),iri(std::string(300,'x'))};
    const auto novel = tr("s00","p","unknown");
    const auto absent_bucket = tr("s00","unused-predicate","o00");
    const auto absent_key = tr("s99","p","o00");
    one(s,rows,request(true,literal),true,literal,3);
    one(s,rows,request(true,longiri),true,longiri,3);
    one(s,rows,request(true,novel),true,novel,3);
    one(s,rows,request(false,novel),false,novel,3);
    one(s,rows,request(false,absent_bucket),false,absent_bucket,3);
    one(s,rows,request(false,absent_key),false,absent_key,3);

    // Multi-pattern/multi-operation cannot be admitted even if net no-op.
    const auto dup = tr("s00","p","o00");
    const auto missing = tr("s00","p","o64");
    const Rows two{dup,tr("s00","p","o01")};
    for (const auto& text : {request(true,two),request(true,dup)+"; "+request(false,missing)}) {
        clear_route();
        std::istringstream in(text);
        const auto staged = MemorySession::stage(s,in,{});
        exact_route(3);
        need(staged.changes.deleted == 0 && staged.changes.inserted == 0 &&
             read(staged.store)==rows && read(s)==rows,"exact compound no-op fallback");
    }
    // Blank insertion uses fresh generated scope; assert one structural new
    // blank row instead of comparing opaque generated label across runs.
    clear_route();
    std::istringstream blank("INSERT DATA { <https://noop.invalid/s00> <https://noop.invalid/p> _:fresh . }");
    const auto staged = MemorySession::stage(s,blank,{});
    exact_route(3);
    auto after=read(staged.store);
    for (const auto& t:rows) need(after.erase(t)==1,"blank insert retained all original rows");
    need(staged.changes.inserted==1 && staged.changes.deleted==0 && after.size()==1 &&
         (*after.begin())[0]==iri("s00") && (*after.begin())[1]==iri("p") &&
         (*after.begin())[2].starts_with("_:") && read(s)==rows,"exact blank insert shape and old graph");
    reject_unchanged(s,rows,"DELETE WHERE { ?s ?p ?o }");
    reject_unchanged(s,rows,"INSERT DATA { <https://noop.invalid/s00> <https://noop.invalid/p> ");
    reject_unchanged(s,rows,"PREFIX ex: <https://noop.invalid/> INSERT DATA { ex:s00 missing:p ex:o00 . }");
    std::stop_source cancelled;cancelled.request_stop();
    reject_unchanged(s,rows,request(true,dup),cancelled.get_token());
}
void small_and_split() {
    Rows small{tr("s00","p","o00"),tr("s01","p","o01")};
    const Store s=build(small);
    one(s,small,request(true,tr("s00","p","o00")),true,tr("s00","p","o00"),3);
    Rows split;
    for(unsigned i=0;i<2050;++i)split.insert(tr("s00","p","o"+std::to_string(i)));
    for(unsigned i=0;i<2046;++i)split.insert(tr("x"+std::to_string(i),"p","o00"));
    const Store t=build(split);
    const auto p=tr("s00","p","o1024");
    one(t,split,request(true,p),true,p,3);
}
Rows read_pin(Owner::ReadPin& pin) {
    Rows out;
    std::uint64_t n=0;
    pin.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const Store::Row& r){
        need(r.size()==3,"pin row width");out.insert({std::string(r[0]),std::string(r[1]),std::string(r[2])});++n;
    });
    need(n==out.size() && n==pin.size(),"exact pin bag");
    return out;
}
template<class E, class F> void expect_exception(F&& f) {
    bool seen=false;
    try { f(); } catch(const E&) {seen=true;}
    need(seen,"expected typed exception");
}
} // namespace

namespace triplebit {
void exact_noop_route_witness(unsigned r) noexcept { if (r < route.size()) ++route[r]; }
// Existing private test friend, only in this validation-only translation unit.
namespace experimental {
struct MemoryGenerationTestAccess {
    struct AbortAfterStage final : std::runtime_error { using std::runtime_error::runtime_error; };
    static MemoryGenerationOwner::Commit abort_publish(MemoryGenerationOwner& owner,
            std::string_view request, MemoryGenerationOwner::Version version) {
        return owner.update_impl(request,version,{},[]{throw AbortAfterStage("test rollback after stage");});
    }
};
}
}

namespace {
// Use bounded public Owner updates instead of a single large seed. The
// actual parser charges 64 workspace bytes per input byte plus syntax
// nodes. Exactly 64 triples per request (last partial) is intentionally
// conservative; never lower the original 4 MiB parser budget.
struct SeedBatch { std::string text; std::size_t rows; };
std::vector<SeedBatch> owner_requests(const Rows& rows) {
    std::vector<SeedBatch> batches;
    Rows part;
    const auto flush = [&] {
        if (part.empty()) return;
        auto text=request(true,part);
        need(part.size()<=64 && text.size()<16*1024,"bounded owner seed source");
        // Conservative source-accounting bound for one simple default DATA
        // group, no prologue, GRAPH, shorthand lists or blanks. Check ABI
        // sizeof values in the future actual focused build; original parser
        // remains final authority.
        auto parser_bound = text.size()*64 +
            8*sizeof(triplebit::detail::UpdateOperation) +
            8*(sizeof(triplebit::Query::Group)+sizeof(triplebit::Query::Step)) +
            4*sizeof(triplebit::detail::UpdateTemplate) +
            part.size()*4*sizeof(triplebit::Query::Step);
        for(const auto& row:part)parser_bound+=8*(row[0].size()+row[1].size());
        need(parser_bound<4*1024*1024,"source bounded parser workspace");
        batches.push_back({std::move(text),part.size()});part.clear();
    };
    for(const auto& row:rows) {
        part.insert(row);
        if(part.size()==64)flush();
    }
    flush();
    need(rows.size()==4102 && batches.size()==65 && batches.back().rows==6,
         "fixed owner fixture and batch inventory");
    return batches;
}
Owner::Version fill_owner(Owner& owner, const std::vector<SeedBatch>& batches,
                          std::size_t total_rows) {
    const auto initial=owner.version();
    std::uint64_t inserted=0;
    for(const auto& batch:batches) {
        const auto before=owner.version();clear_route();
        const auto c=owner.update(batch.text,before);exact_route(3);
        need(c.changes.inserted==batch.rows && c.changes.deleted==0 &&
             c.previous==before && c.current.epoch==before.epoch &&
             c.current.revision==before.revision+1 && owner.version()==c.current,
             "owner bounded seed exact receipt/version");
        inserted+=c.changes.inserted;
    }
    const auto end=owner.version();
    need(inserted==total_rows && end.epoch==initial.epoch &&
         end.revision==initial.revision+batches.size(),"complete bounded owner seed");
    auto pin=owner.pin();need(pin.size()==total_rows,"complete owner seed size");
    return end;
}
void owner_semantics() {
    const Rows rows=fixture(false);
    const auto batches=owner_requests(rows);
    std::size_t seed_bytes=0;
    std::size_t largest=0;
    for(const auto& batch:batches) {
        seed_bytes+=batch.text.size();
        if(batch.text.size()>largest)largest=batch.text.size();
    }
    need(seed_bytes==333622 && largest==5497,"fixed aggregate and largest owner request bytes");
    const auto dup=tr("s00","p","o00"), missing=tr("s00","p","o64");
    Owner owner(Owner::Limits{});
    const auto initial=owner.version();
    const auto version=fill_owner(owner,batches,rows.size());
    auto pin=owner.pin();
    need(read_pin(pin)==rows,"bounded owner seed exact graph");
    clear_route();auto zero=owner.update(make_form(2,true,false),version);exact_route(fast(1));
    need(zero.previous==version && zero.current==version && owner.version()==version &&
         zero.changes.inserted==0 && zero.changes.deleted==0 && read_pin(pin)==rows,"owner exact no-op no version or graph change");
    clear_route();auto zero2=triplebit::experimental::MemoryGenerationTestAccess::abort_publish(
        owner,make_form(3,false,true),version);exact_route(fast(2));
    need(zero2.current==version && zero2.changes.deleted==0,"owner no-op never runs publication seam");
    clear_route();expect_exception<Owner::Stale>([&]{(void)owner.update(request(true,dup),initial);});exact_route(0);
    std::stop_source cancelled;cancelled.request_stop();
    clear_route();expect_exception<std::runtime_error>([&]{(void)owner.update(request(true,dup),version,cancelled.get_token());});exact_route(0);
    clear_route();expect_exception<triplebit::experimental::MemoryGenerationTestAccess::AbortAfterStage>(
        [&]{(void)triplebit::experimental::MemoryGenerationTestAccess::abort_publish(owner,request(true,missing),version);});
    exact_route(3);
    auto current=owner.pin();
    need(owner.version()==version && read_pin(pin)==rows && read_pin(current)==rows,"owner old pins and rollback exact");
    Owner::Limits tight{};tight.generations=2;
    Owner retained(tight);
    const auto before=fill_owner(retained,batches,rows.size());
    auto original=retained.pin();
    clear_route();auto r=retained.update(request(true,missing),before);exact_route(3);
    need(r.previous==before && r.current.revision==before.revision+1 &&
         r.changes.inserted==1 && r.changes.deleted==0,"retention seed exact changed version");
    clear_route();expect_exception<Owner::Busy>([&]{(void)retained.update(request(true,dup),r.current);});exact_route(0);
    Rows changed=rows;need(changed.insert(missing).second,"retained changed fixture");
    auto newest=retained.pin();
    need(read_pin(original)==rows && read_pin(newest)==changed &&
         retained.version()==r.current,"retention busy preserves exact old/current graph");
    Owner::Limits budget{};budget.committed_input_bytes=seed_bytes;
    Owner charged(budget);
    const auto c=fill_owner(charged,batches,rows.size());
    clear_route();expect_exception<Owner::Busy>([&]{(void)charged.update(request(true,dup),c);});exact_route(0);
    auto charged_pin=charged.pin();
    need(charged.version()==c && read_pin(charged_pin)==rows,"committed input limit preserves exact graph");
}
}
int main() {
    aliases_and_fallbacks();small_and_split();owner_semantics();
    std::cout << "EXACT_NOOP_FOCUS_PASS gate=" << gate << '\n';
}
