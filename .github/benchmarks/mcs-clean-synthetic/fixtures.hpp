#pragma once
struct Spec { unsigned p,q,hubs,offset,scalar,bag,graph,inner,off_route,on_route; const char* id; const char* query; };
constexpr Spec cases[]={
    {4096,4096,4096,0,4096,4096,8192,4,0,2,"sparse_left","SELECT (COUNT(?a) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {128,128,1,0,16384,16384,256,2,0,2,"dense_right","SELECT (COUNT(?b) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {256,256,17,0,3856,3856,512,4,0,2,"skew_shared","SELECT (COUNT(?h) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {4096,4096,4096,8192,0,0,8192,4,0,2,"disjoint_zero","SELECT (COUNT(?a) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {4096,4096,4096,0,4096,4096,8192,8,1,1,"factorized_star","SELECT (COUNT(*) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {128,128,1,0,128,16384,256,2,0,0,"dense_distinct","SELECT (COUNT(DISTINCT ?a) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {127,128,128,0,127,127,255,64,0,0,"below_count_threshold","SELECT (COUNT(?a) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {128,2048,2048,0,128,128,2176,32,0,0,"ratio_threshold","SELECT (COUNT(?a) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . }"},
    {4096,0,4096,0,4096,4096,4096,4,0,0,"same_predicate","SELECT (COUNT(?a) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?b <urn:mcs:p> ?h . }"},
    {4096,4096,4096,0,4096,4096,8192,4,0,0,"filter_fallback","SELECT (COUNT(?a) AS ?count) WHERE { ?a <urn:mcs:p> ?h . ?h <urn:mcs:q> ?b . FILTER(sameTerm(?a,?a)) }"},
};
