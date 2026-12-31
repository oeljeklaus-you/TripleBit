// Private lexical AST ownership/capacity unit; never opens or pins a graph.
#include <triplebit.hpp>
#include "cli/volatile_query_ast.hpp"
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
namespace {
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
using triplebit::detail::VolatileQueryAstMemo;
using triplebit::Query;
void need(bool value,const char* why){if(!value)throw std::runtime_error(why);}
const std::string raw="SELECT ?s WHERE { ?s <urn:p> <urn:o> }";
Query parse(std::string_view text){
    std::istringstream in{std::string(text)};
    return triplebit::parse_query(in);
}
void reject(Query q){
    VolatileQueryAstMemo m;m.prepare(raw);m.accept(std::move(q));need(!m.lookup(raw),"unsupported/over-cap must not retain");
}
void exact(){
    VolatileQueryAstMemo m;
    m.prepare(raw);
    need(!m.lookup(raw),"uncommitted key not visible");
    auto q=parse(raw);
    const auto* original=q.patterns.data();
    m.accept(std::move(q));
    const Query* v=m.lookup(raw);
    need(v&&v->patterns.data()==original&&v->projection.size()==1&&v->projection[0]=="s","actual vector ownership transfer and exact parsed key");
    need(v->patterns.size()==1&&v->patterns[0].subject.variable&&v->patterns[0].subject.text=="s"&&v->patterns[0].predicate.text=="<urn:p>"&&v->patterns[0].object.text=="<urn:o>","exact retained lexical terms");
    need(!m.lookup(raw+" ")&&m.lookup(raw)==v,"literal-byte equality without normalization");
    m.prepare(raw+" ");need(!m.lookup(raw)&&!m.lookup(raw+" "),"mismatch evicts before parse");
    auto alt=parse(raw+" ");
    m.accept(std::move(alt));need(m.lookup(raw+" ")&&!m.lookup(raw),"new successful entry only");
    m.clear();need(!m.lookup(raw+" "),"explicit clear");
    m.prepare(std::string(VolatileQueryAstMemo::max_key_bytes+1,'x'));
    auto large=parse(raw);m.accept(std::move(large));need(!m.lookup(raw),"oversized key rejected");
    // Empty but over-reserved omitted field must never be transferred.
    auto empty=parse(raw);empty.construct_template.reserve(4096);
    m.prepare(raw);m.accept(std::move(empty));v=m.lookup(raw);
    need(v&&v->construct_template.empty()&&v->construct_template.capacity()==0,"discard unrelated empty vector capacity");
    m.clear();
    auto cap=parse(raw);cap.patterns.reserve(VolatileQueryAstMemo::max_retained_logical);reject(std::move(cap));
    auto proj=parse(raw);proj.projection.reserve(VolatileQueryAstMemo::max_retained_logical);reject(std::move(proj));
    auto text=parse(raw);text.patterns[0].object.text.reserve(VolatileQueryAstMemo::max_retained_logical);reject(std::move(text));
    auto projection=parse(raw);projection.projection[0].reserve(VolatileQueryAstMemo::max_retained_logical);reject(std::move(projection));
    auto hidden=parse(raw);hidden.patterns[0].subject.text="@blank:0";reject(std::move(hidden));
    auto blank=parse(raw);blank.patterns[0].object.text="_:x";reject(std::move(blank));
    reject(parse(raw+" LIMIT 1"));
    reject(parse(raw+" ORDER BY ?s"));
    reject(parse("SELECT DISTINCT ?s WHERE { ?s <urn:p> <urn:o> }"));
    reject(parse("ASK WHERE { ?s <urn:p> <urn:o> }"));
    reject(parse("SELECT ?s FROM <urn:g> WHERE { ?s <urn:p> <urn:o> }"));
    reject(parse("SELECT ?s WHERE { ?s <urn:p> <urn:o> . FILTER (?s = <urn:s>) }"));
    std::cout<<"VOLATILE_AST_OWNERSHIP_CAP_EXACT_PASS\n";
}
#endif
}
int main(){
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
    exact();
#else
    std::cout<<"VOLATILE_AST_SOURCE_OFF_EXACT\n";
#endif
}
