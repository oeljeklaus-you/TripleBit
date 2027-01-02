// Fixed isolated broad correctness helper; no benchmark.
#include <triplebit.hpp>
#include "observer.hpp"
#include "query/query_functions.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>
#include <utility>
#include <type_traits>
#if !defined(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK) || (TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 0 && TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK != 1)
#error "exact broad OFF/ON macro required"
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) || defined(TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP) || defined(TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO)
#error "isolated broad COUNT lane, combination separately reviewed"
#endif
namespace {
using triplebit::Store; using triplebit::Dataset; using triplebit::Query;
using triplebit::QueryPlan; using triplebit::QueryProfile;
using Bag=std::vector<std::vector<std::string>>;
using Triple=std::tuple<std::string,std::string,std::string>;
using GraphRows=std::set<Triple>;
void need(bool good,const char* msg){if(!good)throw std::runtime_error(msg);}
std::string uri(std::string_view prefix,unsigned i){return "<urn:mcs-broad:"+std::string(prefix)+std::to_string(i)+">";}
constexpr std::string_view p="<urn:mcs-broad:p>",q="<urn:mcs-broad:q>";
std::string typed(unsigned v){return "\""+std::to_string(v)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>";}
Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
struct Spec {const char* label;const char* fixture;const char* query;Bag rows;unsigned route,workers;const char* kind;std::uint64_t logical;};
std::vector<Spec> specs(){return {
    {"sparse-count-h","sparse","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"sparse-count-a","sparse","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"sparse-count-b","sparse","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"sparse-star","sparse","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"dense-count-h","dense","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"dense-count-a","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"dense-count-b","dense","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"dense-star","dense","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",16384},
    {"skew-count-h","skew","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"968\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",968},
    {"skew-count-a","skew","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"968\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",968},
    {"skew-count-b","skew","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"968\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",968},
    {"skew-star","skew","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"968\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",968},
    {"disjoint-count-h","disjoint","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",0},
    {"disjoint-count-a","disjoint","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",0},
    {"disjoint-count-b","disjoint","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",0},
    {"disjoint-star","disjoint","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",0},
    {"dup-count-h","dup","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"dup-count-a","dup","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"dup-count-b","dup","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"dup-star","dup","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",16384},
    {"equal-count-h","equal","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"equal-count-a","equal","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"equal-count-b","equal","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",16384},
    {"equal-star","equal","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",16384},
    {"typed-count-h","typed","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"typed-count-a","typed","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"typed-count-b","typed","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"typed-star","typed","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"ratio15-count-h","ratio15","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"ratio15-count-a","ratio15","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"ratio15-count-b","ratio15","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"ratio15-star","ratio15","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"below-count","below","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"127\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"below-star","below","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"127\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"ratio16-count","ratio16","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"ratio16-star","ratio16","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"empty-count","empty","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"empty-star","empty","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"tiny-count","tiny","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"tiny-star","tiny","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"blank-small-count","blank-small","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"blank-small-star","blank-small","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"orient-0-0-h","orient0","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-0-0-a","orient0","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-0-0-b","orient0","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-0-0-star","orient0","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"orient-0-1-h","orient0","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-0-1-a","orient0","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-0-1-b","orient0","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-0-1-star","orient0","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"same-predicate-0-0","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:p> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"same-predicate-0-1","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?b . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"orient-1-0-h","orient1","SELECT (COUNT(?h) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-1-0-a","orient1","SELECT (COUNT(?a) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-1-0-b","orient1","SELECT (COUNT(?b) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-1-0-star","orient1","SELECT (COUNT(*) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?h <urn:mcs-broad:q> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"orient-1-1-h","orient1","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-1-1-a","orient1","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-1-1-b","orient1","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-1-1-star","orient1","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:q> ?b . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"same-predicate-1-0","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?h <urn:mcs-broad:p> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"same-predicate-1-1","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?b . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"orient-2-0-h","orient2","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-2-0-a","orient2","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-2-0-b","orient2","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-2-0-star","orient2","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"orient-2-1-h","orient2","SELECT (COUNT(?h) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-2-1-a","orient2","SELECT (COUNT(?a) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-2-1-b","orient2","SELECT (COUNT(?b) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-2-1-star","orient2","SELECT (COUNT(*) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"same-predicate-2-0","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?b <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"same-predicate-2-1","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?b <urn:mcs-broad:p> ?h . ?h <urn:mcs-broad:p> ?a .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"orient-3-0-h","orient3","SELECT (COUNT(?h) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-3-0-a","orient3","SELECT (COUNT(?a) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-3-0-b","orient3","SELECT (COUNT(?b) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-3-0-star","orient3","SELECT (COUNT(*) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?b <urn:mcs-broad:q> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"orient-3-1-h","orient3","SELECT (COUNT(?h) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-3-1-a","orient3","SELECT (COUNT(?a) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-3-1-b","orient3","SELECT (COUNT(?b) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"query",128},
    {"orient-3-1-star","orient3","SELECT (COUNT(*) AS ?n) WHERE { ?b <urn:mcs-broad:q> ?h . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"query",128},
    {"same-predicate-3-0","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?a <urn:mcs-broad:p> ?h . ?b <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"same-predicate-3-1","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?b <urn:mcs-broad:p> ?h . ?a <urn:mcs-broad:p> ?h .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"dense-distinct-h","dense","SELECT (COUNT(DISTINCT ?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"dense-distinct-a","dense","SELECT (COUNT(DISTINCT ?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"dense-distinct-star","dense","SELECT (COUNT(DISTINCT *) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"unbound","dense","SELECT (COUNT(?absent) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"constant","dense","SELECT (COUNT(1) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"expression","dense","SELECT (COUNT(STR(?a)) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"multiple-counts","dense","SELECT (COUNT(?h) AS ?n) (COUNT(DISTINCT ?a) AS ?m) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>","\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"select-distinct","dense","SELECT DISTINCT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"filter-true","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . FILTER(BOUND(?a)) }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"filter-false","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . FILTER(!BOUND(?a)) }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"filter-equality","equal","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . FILTER(?a = ?b) }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"optional-unmatched-left","disjoint","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . OPTIONAL { ?h <urn:mcs-broad:q> ?b . } }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"optional-unmatched-right","disjoint","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . OPTIONAL { ?h <urn:mcs-broad:q> ?b . } }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"optional-matched","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . OPTIONAL { ?h <urn:mcs-broad:q> ?b . } }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"union-duplicate","dense","SELECT (COUNT(?a) AS ?n) WHERE { { ?h <urn:mcs-broad:p> ?a . } UNION { ?h <urn:mcs-broad:p> ?a . } }",{{"\"256\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"union-distinct","dense","SELECT (COUNT(DISTINCT ?a) AS ?n) WHERE { { ?h <urn:mcs-broad:p> ?a . } UNION { ?h <urn:mcs-broad:p> ?a . } }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"values-fixed","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . VALUES ?h { <urn:mcs-broad:h0> } }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"trailing-values-fixed","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } VALUES ?h { <urn:mcs-broad:h0> }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"bind","dense","SELECT (COUNT(?x) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . BIND(?a AS ?x) }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"group-projected","dense","SELECT ?h (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } GROUP BY ?h",{{"<urn:mcs-broad:h0>","\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"group-constant","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } GROUP BY (1 AS ?key)",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"having-true","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } HAVING (COUNT(?a) > 0)",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"having-false","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } HAVING (COUNT(?a) < 0)",{},0,1,"query",0},
    {"order","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } ORDER BY ?n",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"limit1","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } LIMIT 1",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"limit0","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } LIMIT 0",{},0,1,"query",0},
    {"offset1","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } OFFSET 1",{},0,1,"query",0},
    {"fixed-endpoint","dense","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> <urn:mcs-broad:a0> . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"variable-predicate","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h ?p ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"32768\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"different-missing","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:missing> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"disconnected","sparse","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?r <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"two-common-endpoints","equal","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?a . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"repeat-endpoint","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?h . ?h <urn:mcs-broad:q> ?a . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"anonymous-root","sparse","SELECT (COUNT(?a) AS ?n) WHERE { _:hub <urn:mcs-broad:p> ?a . _:hub <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"property-path","sparse","SELECT (COUNT(?a) AS ?n) WHERE { ?h (<urn:mcs-broad:p>) ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"blank-filter","blank-small","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . FILTER(ISBLANK(?a)) }",{{"\"1\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"typed-bound-filter","typed","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . FILTER(BOUND(?a)) }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"query",0},
    {"worker-2","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,2,"query",0},
    {"worker-4","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,4,"query",0},
    {"worker-8","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,8,"query",0},
    {"dataset-default","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"dataset-default",16384},
    {"dataset-details","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"dataset-details",0},
    {"dataset-named-present","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"dataset-named",0},
    {"dataset-from","dense","SELECT (COUNT(?a) AS ?n) FROM <urn:mcs-broad:named> WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"dataset-named",0},
    {"dataset-graph-clause","dense","SELECT (COUNT(?a) AS ?n) WHERE { GRAPH <urn:mcs-broad:named> { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . } }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"dataset-named",0},
    {"malformed-missing-brace","sparse","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a .",{},0,1,"parse-error",0},
    {"malformed-count-paren","sparse","SELECT (COUNT(?a AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{},0,1,"parse-error",0},
    {"malformed-bad-iri","sparse","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p ?a . }",{},0,1,"parse-error",0},
    {"cancel-eligible","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{},0,1,"cancel",0},
    {"cancel-factor","dense","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{},0,1,"cancel",0},
    {"cancel-fallback","dense","SELECT (COUNT(DISTINCT ?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{},0,1,"cancel",0},
    {"direct-sparse-count-h","sparse","SELECT (COUNT(?h) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"direct",128},
    {"direct-dense-count-a","dense","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"direct",16384},
    {"direct-skew-count-b","skew","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"968\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"direct",968},
    {"direct-disjoint-count-a","disjoint","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"direct",0},
    {"direct-ratio15-count-b","ratio15","SELECT (COUNT(?b) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},2,1,"direct",128},
    {"direct-sparse-star","sparse","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"direct",128},
    {"direct-dense-star","dense","SELECT (COUNT(*) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }",{{"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},1,1,"direct",16384},
    {"direct-same-predicate-0-0","cycle","SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:p> ?b .  }",{{"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"}},0,1,"direct",0},
};}
struct Fixture {
    GraphRows rows; std::string text;
    explicit Fixture(std::string_view name){
        auto append=[&](std::string s,std::string pred,std::string o){
            if(rows.emplace(s,pred,o).second)text+=s+" "+pred+" "+o+" .\n";
        };
        if(name=="cycle"){
            for(unsigned i=0;i<128;++i)append(uri("h",i),std::string(p),uri("h",(i+1)%128));
            need(rows.size()==128,"cycle cardinality");return;
        }
        unsigned n=128,m=128;
        if(name=="below")n=127;
        if(name=="ratio15")m=2047;
        if(name=="ratio16")m=2048;
        if(name=="empty")m=0;
        if(name=="tiny"||name=="blank-small"){n=1;m=1;}
        const bool dense=name=="dense"||name=="dup"||name=="equal";
        const bool skew=name=="skew",disjoint=name=="disjoint",sameLeaves=name=="equal";
        const bool oriented=name.size()==7&&name.starts_with("orient");
        const unsigned orientation=oriented?static_cast<unsigned>(name.back()-'0'):0;
        if(oriented)need(orientation<4,"orientation bound");
        for(unsigned i=0;i<n;++i){
            auto hub=uri("h",dense?0:skew?i%17:i);
            auto leaf=uri("a",i);
            if(name=="typed"){
                // Both well-typed and syntactically valid ill-typed lexical
                // literals remain bound RDF terms; COUNT performs no conversion.
                switch(i%4){
                  case 0:leaf=typed(i);break;
                  case 1:leaf="\"text\"@en";break;
                  case 2:leaf="\"not-an-int\"^^<http://www.w3.org/2001/XMLSchema#integer>";break;
                  default:break;
                }
            }
            if(name=="blank-small")leaf="_:b";
            append((orientation&1)?leaf:hub,std::string(p),(orientation&1)?hub:leaf);
        }
        for(unsigned i=0;i<m;++i){
            auto hub=uri("h",disjoint?10000+i:dense?0:skew?i%17:i);
            auto leaf=uri(sameLeaves?"a":"b",i);
            append((orientation&2)?leaf:hub,std::string(q),(orientation&2)?hub:leaf);
        }
        need(rows.size()==n+m,"exact fixture distinct triples");
        if(name=="dup")text+=text; // raw duplicates, canonical RDF graph is a set
    }
    Store build()const {std::istringstream input(text);auto graph=Store::build(input);need(graph.size()==rows.size(),"exact RDF set cardinality");return graph;}
};
unsigned route(const QueryPlan& plan){
    const auto has=[&](std::string_view mark){return std::find(plan.operators.begin(),plan.operators.end(),mark)!=plan.operators.end();};
    const bool sink=has("mandatory-count-sink"),factor=has("factorized-star-count");
    need(!(sink&&factor),"mutually exclusive natural COUNT routes");return sink?2:factor?1:0;
}
unsigned expected_route(unsigned wanted){return wanted==2?2*TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK:wanted;}
Query direct(const Query& parsed){
    Query out;
    need(parsed.group&&parsed.group->steps.size()==2&&parsed.aggregates.size()==1,"fixed direct-source shape");
    for(const auto& step:parsed.group->steps)out.patterns.push_back(step.pattern);
    out.projection={"n"};Query::Aggregate aggregate;
    aggregate.kind=Query::Aggregate::Kind::Count;aggregate.alias="n";aggregate.star=parsed.aggregates.front().star;
    if(!aggregate.star)aggregate.expression=parsed.aggregates.front().expression;
    out.aggregates.push_back(std::move(aggregate));return out;
}
template<class Graph>
void check(std::size_t ordinal,const Spec& x,const Graph& g,const Query& query,bool details=false){
    Bag actual,profiled;
    const auto row=[&](Bag& out,const auto& r){std::vector<std::string> v;for(const auto& cell:r)v.emplace_back(cell);out.push_back(std::move(v));};
    if constexpr(std::is_same_v<Graph,Store>){
        need(!details,"Store no detailed profile API");g.select_parallel(query,[&](const auto& r){row(actual,r);},x.workers);
    }else g.select(query,[&](const auto& r){row(actual,r);},x.workers);
    auto plan=g.explain(query,x.workers);QueryProfile profile;
    if constexpr(std::is_same_v<Graph,Store>)profile=g.profile(query,[&](const auto& r){row(profiled,r);},x.workers);
    else profile=g.profile(query,[&](const auto& r){row(profiled,r);},x.workers,{},details);
    auto want=x.rows;std::sort(actual.begin(),actual.end());std::sort(profiled.begin(),profiled.end());std::sort(want.begin(),want.end());
    need(actual==want&&profiled==want&&profile.output_rows==want.size(),"exact independent typed result bag and profile output");
    const unsigned rp=route(plan),rr=route(profile.plan),wp=expected_route(details?2:x.route),wr=details?0:expected_route(x.route);
    need(rp==wp&&rr==wr,"exact natural plan and profile route");
    if(x.route==2&&!details)need(profile.bgp_subplans==1&&profile.bgp_rows==x.logical&&profile.algebra.aggregate_input_rows==x.logical&&profile.algebra.aggregate_groups==1&&(rr!=2||profile.algebra.count_batches==0),"exact mandatory logical count receipt");
    if(rr==1)need(profile.bgp_subplans==0&&profile.bgp_rows==0&&profile.algebra.aggregate_input_rows==x.logical&&profile.algebra.aggregate_groups==1&&profile.algebra.count_batches==0,"exact old factorized logical count receipt");
    const auto& scan=profile.algebra.scans;
    if(x.route==2&&!details)need(scan.opens>0&&scan.rows>0&&scan.chunks>0&&scan.decoded_bytes>0&&scan.disk_reads==0&&scan.disk_hits==0,"resident physical scan evidence");
    std::cout<<"BROAD_CASE "<<ordinal<<' '<<x.label<<' '<<rp<<' '<<rr<<' '<<want.size()<<' '<<profile.bgp_subplans<<' '<<profile.bgp_rows<<' '<<profile.algebra.aggregate_input_rows<<' '<<profile.algebra.aggregate_groups<<' '<<scan.opens<<' '<<scan.rows<<' '<<scan.chunks<<' '<<scan.decoded_bytes<<' '<<scan.disk_reads<<' '<<scan.disk_hits<<' '<<profile.algebra.count_batches<<"\n";
}
void error_case(std::size_t ordinal,const Spec& x){
    bool bad=false;
    try{(void)parse(x.query);}catch(const std::runtime_error& e){bad=std::string_view(e.what()).starts_with("line ");}
    need(bad,"expected parser-originated invalid syntax error");
    std::cout<<"BROAD_CASE "<<ordinal<<' '<<x.label<<" E E 0\n";
}
void cancel_case(std::size_t ordinal,const Spec& x,const Store& g){
    auto query=parse(x.query);std::stop_source stop;stop.request_stop();std::size_t callbacks=0;bool rejected=false;
    try{g.select_parallel(query,[&](const auto&){++callbacks;},1,stop.get_token());}
    catch(const std::runtime_error& e){rejected=std::string_view(e.what())=="query cancelled";}
    need(rejected&&callbacks==0,"pre-cancel exact error, no partial scalar");
    std::cout<<"BROAD_CASE "<<ordinal<<' '<<x.label<<" C C 0\n";
}
struct ExtraSpec {const char* id;const char* fixture;const char* variant;unsigned size;bool direct;unsigned workers;unsigned route;const char* lexical;};
const ExtraSpec extras[]={
    {"direct_dense","dense","plain",256,true,1,2,"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"parsed_dense","dense","plain",256,false,1,2,"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_below_total256","below-plus","plain",256,true,1,0,"\"127\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"parsed_below_total256","below-plus","plain",256,false,1,0,"\"127\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_graph255","below","plain",255,true,1,0,"\"127\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_same_predicate","dense","same",256,true,1,0,"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_missing","dense","missing",256,true,1,0,"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_unbound_count","dense","unbound",256,true,1,0,"\"0\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_projection_mismatch","dense","alias",256,true,1,0,""},
    {"direct_ratio15","ratio15","plain",2175,true,1,2,"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_ratio16","ratio16","plain",2176,true,1,0,"\"128\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_workers2","dense","plain",256,true,2,0,"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"direct_factor_star","dense","star",256,true,1,1,"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"parsed_count_expression","dense","expression",256,false,1,0,"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"old_snapshot_pin","old-pin","plain",256,true,1,2,"\"16384\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
    {"new_snapshot_255","new-pin","plain",255,true,1,0,"\"16256\"^^<http://www.w3.org/2001/XMLSchema#integer>"},
};
void emit_hex(std::string_view s){constexpr char hex[]="0123456789abcdef";std::cout<<s.size()<<':';for(unsigned char c:s)std::cout<<hex[c>>4]<<hex[c&15];}
void emit_trace(const mcs_iso_diag::Trace& x){for(auto n:x)std::cout<<' '<<n;}
void extra_cases(){
    const std::string body="WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }";
    const std::string plain="SELECT (COUNT(?a) AS ?n) "+body;
    auto dense=Fixture("dense").build();const Store pinned=dense;
    std::istringstream edit("DELETE DATA { <urn:mcs-broad:h0> <urn:mcs-broad:p> <urn:mcs-broad:a0> . }");
    auto staged=triplebit::experimental::MemorySession::stage(dense,edit,{});
    need(staged.changes.deleted==1&&staged.changes.inserted==0&&dense.size()==256&&staged.store.size()==255,"exact independent snapshot mutation");
    std::map<std::string,Store,std::less<>> cache;
    auto get=[&](std::string_view key)->const Store&{
        if(key=="old-pin")return pinned;if(key=="new-pin")return staged.store;
        auto it=cache.find(key);
        if(it==cache.end()){
            auto fixture=Fixture(key=="below-plus"?"below":key);
            if(key=="below-plus"){fixture.text+="<urn:mcs-broad:extra> <urn:mcs-broad:r> <urn:mcs-broad:extra> .\n";fixture.rows.emplace("<urn:mcs-broad:extra>","<urn:mcs-broad:r>","<urn:mcs-broad:extra>");}
            it=cache.emplace(std::string(key),fixture.build()).first;
        }return it->second;
    };
    unsigned ordinal=0;
    for(const auto& x:extras){
        const auto& graph=get(x.fixture);std::string_view kind=x.variant;std::string text=plain;
        if(kind=="same")text="SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:p> ?b . }";
        if(kind=="missing")text="SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:missing> ?b . }";
        if(kind=="unbound")text="SELECT (COUNT(?z) AS ?n) "+body;
        if(kind=="star")text="SELECT (COUNT(*) AS ?n) "+body;
        if(kind=="expression")text="SELECT (COUNT(STR(?a)) AS ?n) "+body;
        auto query=parse(text);if(x.direct)query=direct(query);if(kind=="alias")query.projection={"other"};
        const auto want=std::string(x.lexical);mcs_iso_diag::Trace explain{},select{},profiled{};QueryPlan plan;QueryProfile profile;unsigned rows=0;std::string actual;
        auto exact=[&](const Store::Row& row){need(row.size()==1&&row[0]==want,"exact independent extra scalar");actual.assign(row[0]);++rows;};
        {mcs_iso_diag::Arm arm(explain);plan=graph.explain(query,x.workers);}
        {mcs_iso_diag::Arm arm(select);graph.select_parallel(query,exact,x.workers);}
        need(rows==1,"exact extra select closure");rows=0;
        {mcs_iso_diag::Arm arm(profiled);profile=graph.profile(query,exact,x.workers);}
        need(rows==1&&profile.output_rows==1&&graph.size()==x.size,"exact extra profile and immutable graph");
        need(route(plan)==expected_route(x.route)&&route(profile.plan)==expected_route(x.route),"exact extra route");
        const auto& scan=profile.algebra.scans;
        std::cout<<"ISO_CASE "<<++ordinal<<' '<<x.id<<' '<<x.size<<' '<<route(plan)<<' '<<route(profile.plan)<<' ';emit_hex(actual);
        emit_trace(explain);emit_trace(select);emit_trace(profiled);
        for(auto n:{profile.bgp_subplans,profile.bgp_rows,profile.algebra.aggregate_input_rows,profile.algebra.aggregate_groups,scan.opens,scan.rows,scan.chunks,scan.decoded_bytes,scan.disk_reads,scan.disk_hits,profile.algebra.count_batches})std::cout<<' '<<n;
        std::cout<<'\n';
    }
    need(ordinal==16,"exact new extra inventory");
    const auto q=direct(parse(plain));const auto inner=direct(parse(plain));mcs_iso_diag::Trace stopped{},thrown{},outer{},nested{};
    std::stop_source stop;stop.request_stop();bool cancelled=false;unsigned count=0;
    try{mcs_iso_diag::Arm arm(stopped);dense.select_parallel(q,[&](const auto&){++count;},1,stop.get_token());}
    catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
    need(cancelled&&count==0,"exact public direct pre-cancel");
    bool threw=false;
    try{mcs_iso_diag::Arm arm(thrown);dense.select(q,[&](const auto& row){need(row.size()==1&&row[0]==typed(16384),"exact callback throw scalar");++count;throw std::runtime_error("mcs-isolated-throw");});}
    catch(const std::runtime_error& e){threw=std::string_view(e.what())=="mcs-isolated-throw";}
    need(threw&&count==1,"exact direct callback throw closure");count=0;unsigned inner_count=0;
    {mcs_iso_diag::Arm arm(outer);dense.select(q,[&](const auto& row){
        need(row.size()==1&&row[0]==typed(16384),"exact reentrant outer");++count;
        mcs_iso_diag::Arm other(nested);staged.store.select(inner,[&](const auto& rr){need(rr.size()==1&&rr[0]==typed(16256),"exact reentrant fallback");++inner_count;});
    });}
    need(count==1&&inner_count==1&&dense.size()==256&&staged.store.size()==255,"exact reentrant query closure");
    std::cout<<"ISO_SPECIAL cancel 0 1";emit_trace(stopped);std::cout<<'\n';
    std::cout<<"ISO_SPECIAL throw 1 1";emit_trace(thrown);std::cout<<'\n';
    std::cout<<"ISO_SPECIAL reentrant 1 1";emit_trace(outer);emit_trace(nested);std::cout<<'\n';
    std::cout<<"ISO_TERMINAL 16 3\n";
}

void emit_seam(const mcs_iso_diag::SeamTrace& s){for(auto n:s)std::cout<<' '<<n;}
void abi_cases(){
    using mcs_iso_diag::SeamTrace;using mcs_iso_diag::SeamArm;
    using triplebit::detail::QueryFunctions;
    auto active=[] {return QueryFunctions::diagnostic_active();};
    auto dense=Fixture("dense").build();
    const std::string plain="SELECT (COUNT(?a) AS ?n) WHERE { ?h <urn:mcs-broad:p> ?a . ?h <urn:mcs-broad:q> ?b . }";
    auto parsed=parse(plain);auto flat=direct(parsed);
    // Direct AST separator includes valid and malformed escapes; COUNT still
    // uses exact old constructor and RDF integer output.
    flat.aggregates.front().separator="\\u0041\\u12Z\\t\\";
    Dataset named(dense);named.add_graph("<urn:mcs-broad:named>",dense);
    const auto report=[&](const char* id,unsigned rows,bool before,bool during,bool after,
                           std::string_view value,const SeamTrace& trace){
        need(before&&during&&after,"exact ABI context/closure");
        std::cout<<"ABI_CASE "<<id<<' '<<rows<<' '<<before<<' '<<during<<' '<<after<<' ';
        emit_hex(value);emit_seam(trace);std::cout<<'\n';
    };
    SeamTrace store{},dataset{},basic{},metadata{},thrown{},outer{},inner{},cancel{};
    unsigned count=0;std::string value;bool before=active()==nullptr,during=false;
    {SeamArm arm(store);dense.select(flat,[&](const Store::Row& row){
        need(row.size()==1&&row[0]==typed(16384),"exact ABI Store scalar");++count;value=row[0];during=active()!=nullptr;
    });}
    need(count==1,"Store ABI closure");report("store-admitted",count,before,during,active()==nullptr,value,store);
    count=0;value.clear();before=active()==nullptr;during=false;
    {SeamArm arm(dataset);named.select(parsed,[&](const Store::Row& row){
        need(row.size()==1&&row[0]==typed(16384),"exact ABI Dataset fallback scalar");++count;value=row[0];during=active()!=nullptr;
    },1);}
    need(count==1,"Dataset ABI closure");report("dataset-named",count,before,during,active()==nullptr,value,dataset);
    Query one;one.patterns={flat.patterns.front()};one.projection={"a"};
    std::vector<std::string> actual,wanted;for(unsigned i=0;i<128;++i)wanted.push_back(uri("a",i));
    before=active()==nullptr;during=true;
    {SeamArm arm(basic);dense.select(one,[&](const Store::Row& row){
        need(row.size()==1,"basic bypass width");actual.emplace_back(row[0]);during=during&&active()==nullptr;
    });}
    std::sort(actual.begin(),actual.end());std::sort(wanted.begin(),wanted.end());
    need(actual==wanted,"exact basic bypass lexical bag");
    value.clear();for(const auto& a:actual){if(!value.empty())value+=',';value+=a;}
    report("basic-bypass",static_cast<unsigned>(actual.size()),before,during,active()==nullptr,value,basic);
    // Directly constructed parsed-like metadata not produced by parser:
    // first physical Triple carries an ignored group/branch for describe.
    auto altered=parsed;auto root=std::make_shared<Query::Group>(*parsed.group);
    auto children=std::make_shared<Query::Group>();Query::Step optional;optional.kind=Query::Step::Kind::Optional;
    children->steps.push_back(optional);
    auto branch=std::make_shared<Query::Group>();Query::Step values;values.kind=Query::Step::Kind::Values;
    branch->steps.push_back(values);
    root->steps.front().group=children;root->steps.front().branches.push_back(branch);altered.group=root;
    before=active()==nullptr;QueryPlan plan;
    {SeamArm arm(metadata);plan=dense.explain(altered,1);}
    auto operators=std::vector<std::string>{"basic-graph-pattern","left-join","values","aggregate","select-expression"};
    if(TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK)operators.insert(operators.begin(),"mandatory-count-sink");
    need(plan.operators==operators&&route(plan)==expected_route(2)&&plan.workers==1,"exact malformed metadata plan description");
    value.clear();for(const auto& a:plan.operators){if(!value.empty())value+=',';value+=a;}
    report("plan-metadata",0,before,plan.operators==operators,active()==nullptr,value,metadata);
    count=0;value.clear();before=active()==nullptr;during=false;bool caught=false;
    try{SeamArm arm(thrown);dense.select(flat,[&](const Store::Row& row){
        need(row.size()==1&&row[0]==typed(16384),"ABI throw scalar");++count;value=row[0];during=active()!=nullptr;throw std::runtime_error("mcs-abi-throw");
    });}catch(const std::runtime_error& e){caught=std::string_view(e.what())=="mcs-abi-throw";}
    need(caught&&count==1,"ABI throw closure");report("throw",count,before,during,active()==nullptr,value,thrown);
    count=0;unsigned nested=0;std::string outer_value,inner_value;
    before=active()==nullptr;bool outer_live=false,inner_distinct=false,restored=false;
    {SeamArm arm(outer);dense.select(flat,[&](const Store::Row& row){
        need(row.size()==1&&row[0]==typed(16384),"ABI reentry outer scalar");++count;outer_value=row[0];
        const auto* parent=active();outer_live=parent!=nullptr;
        {SeamArm other(inner);named.select(parsed,[&](const Store::Row& r){
            need(r.size()==1&&r[0]==typed(16384),"ABI reentry inner scalar");++nested;inner_value=r[0];inner_distinct=active()!=nullptr&&active()!=parent;
        },1);}
        restored=active()==parent;
    });}
    const bool after=active()==nullptr;
    need(count==1&&nested==1&&before&&outer_live&&inner_distinct&&restored&&after,"ABI TLS nested context and restored exact pointer");
    std::cout<<"ABI_REENTRY "<<count<<' '<<nested<<' '<<before<<' '<<outer_live<<' '<<inner_distinct<<' '<<restored<<' '<<after<<' ';
    emit_hex(outer_value);std::cout<<' ';emit_hex(inner_value);emit_seam(outer);emit_seam(inner);std::cout<<'\n';
    count=0;before=active()==nullptr;std::stop_source stop;stop.request_stop();caught=false;
    try{SeamArm arm(cancel);named.select(parsed,[&](const auto&){++count;},1,stop.get_token());}
    catch(const std::runtime_error& e){caught=std::string_view(e.what())=="query cancelled";}
    need(caught&&count==0,"ABI pre-cancel closure");report("dataset-cancel",count,before,caught,active()==nullptr,"",cancel);
    std::cout<<"ABI_TERMINAL 7\n";
}

}
int main(){
    try{
        std::map<std::string,Store,std::less<>> cache;
        auto get=[&](std::string_view name)->const Store&{
            auto it=cache.find(name);if(it==cache.end())it=cache.emplace(std::string(name),Fixture(name).build()).first;
            return it->second;
        };
        std::size_t i=0;
        for(const auto& x:specs()){
            ++i;const std::string_view kind=x.kind;
            if(kind=="parse-error"){error_case(i,x);continue;}
            const auto& graph=get(x.fixture);
            if(kind=="cancel"){cancel_case(i,x,graph);continue;}
            auto query=parse(x.query);
            if(kind=="direct"){auto d=direct(query);check(i,x,graph,d);}
            else if(kind=="dataset-default"||kind=="dataset-details"||kind=="dataset-named"){
                Dataset dataset(graph);if(kind=="dataset-named")dataset.add_graph("<urn:mcs-broad:named>",graph);
                check(i,x,dataset,query,kind=="dataset-details");
            }else {need(kind=="query","fixed case kind");check(i,x,graph,query);}
        }
        need(i==141,"fixed broad inventory");
        std::cout<<"BROAD_COUNT_TERMINAL "<<TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK<<' '<<i<<"\n";
        extra_cases();
        abi_cases();
        return std::cout?0:2;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
