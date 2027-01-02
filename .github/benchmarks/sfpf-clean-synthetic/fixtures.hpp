// Frozen source-derived synthetic SFPF matrix. No native result in this file.
struct Spec {
    const char* id;
    bool sparse, target, bag;
    unsigned workers, inner, graph, rows, width, plan_a, plan_b;
    std::array<std::string,3> pattern;
    std::vector<std::string> projection;
    U offset;
    std::optional<U> limit;
    const char* kind;
    const char* query;
    U fnv,fold;
};
static const std::array<Spec,17> cases={{
    {"dense_so",false,true,false,1,4,9221,8196,2,2,2, {"?s","<urn:sfp:p>","?o"}, {"s","o"}, 0, std::nullopt, "basic","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . }",9148639327072439123ULL,129451874561079864ULL},
    {"dense_one_col",false,true,false,1,4,9221,8196,1,2,2, {"?s","<urn:sfp:p>","?o"}, {"o"}, 0, std::nullopt, "basic","SELECT ?o WHERE { ?s <urn:sfp:p> ?o . }",16700187064966755797ULL,39157468405ULL},
    {"dense_duplicate3",false,true,false,1,4,9221,8196,3,2,2, {"?s","<urn:sfp:p>","?o"}, {"s","o","s"}, 0, std::nullopt, "basic","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . }",1486907021095719469ULL,4733482755941459889ULL},
    {"dense_equal",false,false,false,1,8,9221,34,1,2,2, {"?s","<urn:sfp:p>","?s"}, {"s"}, 0, std::nullopt, "basic","SELECT ?s WHERE { ?s <urn:sfp:p> ?s . }",3644785218750631547ULL,162284622ULL},
    {"dense_all3",false,true,false,1,4,9221,9221,3,2,2, {"?s","?p","?o"}, {"s","p","o"}, 0, std::nullopt, "basic","SELECT ?s ?p ?o WHERE { ?s ?p ?o . }",8880419949666069241ULL,10470555257429390416ULL},
    {"sparse_so",true,true,false,1,4,22533,6148,2,2,2, {"?s","<urn:sfp:p>","?o"}, {"s","o"}, 0, std::nullopt, "basic","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . }",1774718783461141591ULL,97105520528358966ULL},
    {"sparse_all3",true,true,false,1,4,22533,22533,3,2,2, {"?s","?p","?o"}, {"s","p","o"}, 0, std::nullopt, "basic","SELECT ?s ?p ?o WHERE { ?s ?p ?o . }",9913340689735745695ULL,12998476057493290754ULL},
    {"sparse_equal",true,false,false,1,8,22533,2050,1,2,2, {"?s","<urn:sfp:p>","?s"}, {"s"}, 0, std::nullopt, "basic","SELECT ?s WHERE { ?s <urn:sfp:p> ?s . }",13674301244856107697ULL,9794238451ULL},
    {"sparse_offset4095_limit64",true,false,false,1,16,22533,64,2,2,2, {"?s","<urn:sfp:p>","?o"}, {"s","o"}, 4095, U{64}, "basic","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . } OFFSET 4095 LIMIT 64",5557550995859603404ULL,1010861462694788ULL},
    {"sparse_predicate_equality",true,false,false,1,8,22533,2,2,2,2, {"?x","?x","?o"}, {"x","o"}, 0, std::nullopt, "basic","SELECT ?x ?o WHERE { ?x ?x ?o . }",10845354593769225754ULL,31238456883412ULL},
    {"dense_limit_offset63",false,false,false,1,256,9221,65,2,2,2, {"?s","<urn:sfp:p>","?o"}, {"s","o"}, 63, U{65}, "basic","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . } OFFSET 63 LIMIT 65",7134606636190639747ULL,1026627572447227ULL},
    {"dense_broad4",false,false,false,1,4,9221,8196,4,2,2, {"?s","<urn:sfp:p>","?o"}, {"s","o","s","o"}, 0, std::nullopt, "basic","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . }",9010053619946696597ULL,1829614272138575116ULL},
    {"dense_distinct",false,false,false,1,4,9221,34,1,2,2, {"?s","<urn:sfp:p>","?o"}, {"o"}, 0, std::nullopt, "distinct","SELECT DISTINCT ?o WHERE { ?s <urn:sfp:p> ?o . }",3644785218750631547ULL,162284622ULL},
    {"sparse_workers2",true,false,true,2,4,22533,6148,2,2,3, {"?s","<urn:sfp:p>","?o"}, {"s","o"}, 0, std::nullopt, "basic","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . }",1774718783461141591ULL,97105520528358966ULL},
    {"dense_order",false,false,false,1,128,9221,33,1,8,8, {"<urn:sfp:e00001>","<urn:sfp:p>","?o"}, {"o"}, 0, std::nullopt, "order","SELECT ?o WHERE { <urn:sfp:e00001> <urn:sfp:p> ?o . } ORDER BY DESC(?o)",1605242740905113304ULL,157584808ULL},
    {"dense_filter",false,false,true,1,2,9221,33,2,8,8, {"?s","<urn:sfp:p>","?o"}, {"s","o"}, 0, std::nullopt, "filter","SELECT ?s ?o WHERE { ?s <urn:sfp:p> ?o . FILTER(?s = <urn:sfp:e00001>) }",7387896826926485815ULL,521187148378750ULL},
    {"dense_join",false,false,true,1,128,9221,32,1,4,4, {"<urn:sfp:e00001>","<urn:sfp:p>","?o"}, {"o"}, 0, std::nullopt, "join","SELECT ?o WHERE { <urn:sfp:e00001> <urn:sfp:p> ?o . ?o <urn:sfp:anchor> ?o . }",7644515582064952606ULL,152885125ULL},
}};
