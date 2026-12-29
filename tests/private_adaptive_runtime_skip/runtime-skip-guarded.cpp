// Private future correctness fixture (not compiled/executed in preparation).
#include <triplebit.hpp>
#include <algorithm>
#include <iostream>
#ifdef TRIPLEBIT_PRIVATE_ADAPTIVE_TAIL_TRACE
#include "common/adaptive_tail_trace.hpp"
#endif
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace triplebit;
using Rows = std::vector<std::vector<std::string>>;
void require(bool yes, const char* msg) { if (!yes) throw std::runtime_error(msg); }
Query parse(const char* q) { std::istringstream in(q); return parse_query(in); }
struct Result { Rows rows; QueryProfile profile; };
Result run(const Store& store, const Query& q, bool runtime, unsigned workers) {
    Rows rows;
    const auto emit = [&](const Store::Row& row) {
        auto& out = rows.emplace_back(); for (auto term : row) out.emplace_back(term);
    };
    auto p=runtime?store.profile_runtime(q,emit,workers):store.profile(q,emit,workers);
    return {std::move(rows),std::move(p)};
}
void same_scan(const QueryProfile::Scan& a,const QueryProfile::Scan& b) {
    require(a.opens==b.opens && a.rows==b.rows && a.chunks==b.chunks &&
        a.disk_reads==b.disk_reads && a.disk_hits==b.disk_hits && a.decoded_bytes==b.decoded_bytes,
        "actual probe metrics changed");
}
void same_plan(const QueryPlan& a,const QueryPlan& b) {
    require(a.strategy==b.strategy && a.workers==b.workers &&
        a.first_pattern==b.first_pattern && a.patterns.size()==b.patterns.size() &&
        a.operators==b.operators && bool(a.estimated_join)==bool(b.estimated_join), "plan shape changed");
    for (std::size_t i=0;i<a.patterns.size();++i) {
        const auto& x=a.patterns[i]; const auto& y=b.patterns[i];
        require(x.estimated_rows==y.estimated_rows && x.so_chunks==y.so_chunks && x.os_chunks==y.os_chunks,
            "plan estimate/chunk diagnostics changed");
    }
}
int main() {
    std::string command;
    require(static_cast<bool>(std::getline(std::cin,command)) && command=="START","START gate");
    std::cout << "READY adaptive-posting-test-v1\n" << std::flush;
    std::ostringstream rdf;
    for (int i=0;i<64;++i) {
        rdf << "<urn:dummy:s> <urn:p:" << i << "> <urn:dummy:o> .\n";
        rdf << "<urn:f1s:" << i << "> <urn:f1p:" << i << "> <urn:f1o:" << i << "> .\n";
        rdf << "<urn:f2s:" << i << "> <urn:f2p:" << i << "> <urn:f2o:" << i << "> .\n";
    }
    for (int i=0;i<64;++i) {
        rdf << "<urn:s> <urn:p:" << i << "> <urn:out:" << i << "> .\n";
        rdf << "<urn:in:" << i << "> <urn:p:" << i << "> <urn:o> .\n";
        if (i%2==0) rdf << "<urn:s> <urn:p:" << i << "> <urn:o> .\n";
    }
    std::istringstream in(rdf.str());auto store=Store::build(in);
    struct Case { const char* query; unsigned workers; bool eligible; };
    const Case cases[] = {
        {"SELECT ?p WHERE { <urn:s> ?p <urn:o> }",1,true},
        {"SELECT ?x WHERE { <urn:missing> ?x <urn:o> }",1,true},
        {"SELECT ?x WHERE { <urn:o> ?x <urn:s> }",1,true},
        {"SELECT ?p WHERE { <urn:s> ?p <urn:o> }",2,false},
        {"SELECT DISTINCT ?p WHERE { <urn:s> ?p <urn:o> }",1,false},
        {"SELECT ?p WHERE { <urn:s> ?p <urn:o> } LIMIT 3",1,false},
        {"SELECT ?p WHERE { <urn:s> ?p <urn:o> } OFFSET 1",1,false},
        {"SELECT ?p WHERE { <urn:s> ?p <urn:o> } ORDER BY ?p",1,false},
        {"SELECT ?o WHERE { <urn:s> <urn:p:0> ?o }",1,false},
        {"SELECT ?s ?p WHERE { ?s ?p <urn:o> }",1,false},
        {"SELECT ?p ?o WHERE { <urn:s> ?p ?o }",1,false},
        {"SELECT ?x WHERE { ?x ?x <urn:o> }",1,false},
        {"SELECT ?p WHERE { <urn:s> ?p <urn:o> . <urn:s> ?p <urn:out:0> }",1,false},
        {"ASK WHERE { <urn:s> ?p <urn:o> }",1,false},
        {"SELECT (COUNT(*) AS ?c) WHERE { <urn:s> ?p <urn:o> }",1,false},
        {"SELECT ?p WHERE { <urn:s> ?p <urn:o> FILTER (?p = <urn:p:0>) }",1,false},
    };
    for (const auto& c:cases) {
        const auto q=parse(c.query);
        const auto explicit_profile=run(store,q,false,c.workers);
#ifdef TRIPLEBIT_PRIVATE_ADAPTIVE_TAIL_TRACE
        triplebit::detail::AdaptiveTailTrace trace;
        const auto runtime=[&] {
            triplebit::detail::AdaptiveTailScope scope(&trace);
            trace.mark(triplebit::detail::AdaptiveTailTrace::Mark::InputRead);
            return run(store,q,true,c.workers);
        }();
        trace.capture(runtime.profile);
        trace.mark(triplebit::detail::AdaptiveTailTrace::Mark::AfterFlush);
        if (c.eligible && runtime.rows.size()==32) {
            require(trace.describe.describe_calls==1 && trace.describe.describe_buckets==64 &&
                trace.non_describe.selected_buckets==64 && trace.non_describe.cursor_emitted==32,
                "strict trace actual duplicate/execution work");
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_MERGE
            require(trace.describe.merge_matches==64 && trace.non_describe.merge_matches==64,
                "strict trace actual merge path");
#else
            require(trace.describe.fallback_candidate_nonzero==64 && trace.non_describe.fallback_candidate_nonzero==64,
                "strict trace actual fallback path");
#endif
            std::ostringstream audit;trace.json(audit);
            require(audit.str().find("adaptive-tail-trace-v1")!=std::string::npos &&
                    audit.str().size()<=16384,"bounded trace rendering");
        }
#else
        const auto runtime=run(store,q,true,c.workers);
#endif
        require(runtime.rows==explicit_profile.rows,"exact ordered row output changed");
        const auto& a=runtime.profile;const auto& b=explicit_profile.profile;
        require(a.actual_strategy==b.actual_strategy && a.workers==b.workers && a.solutions==b.solutions &&
            a.output_rows==b.output_rows && a.column_batches==b.column_batches &&
            a.column_input_rows==b.column_input_rows && a.column_selected_rows==b.column_selected_rows &&
            a.patterns.size()==b.patterns.size(),"runtime receipts changed");
        for(std::size_t i=0;i<a.patterns.size();++i) same_scan(a.patterns[i].probe,b.patterns[i].probe);
        if (c.eligible) same_plan(store.explain(q,c.workers),b.plan);
#ifdef TRIPLEBIT_EXPERIMENTAL_RUNTIME_SKIP_EAGER_DESCRIBE
        if(c.eligible) require(a.plan.patterns.empty(),"unused explanatory runtime plan retained");
        else same_plan(a.plan,b.plan);
#else
        same_plan(a.plan,b.plan);
#endif
    }
    const auto q=parse(cases[0].query);
    const auto expected=run(store,q,false,1).rows; require(expected.size()==32,"independent balanced RDF cardinality");
    Rows oracle; for(int i=0;i<64;i+=2) oracle.push_back({"<urn:p:"+std::to_string(i)+">"});
    auto actual=expected;std::sort(actual.begin(),actual.end());std::sort(oracle.begin(),oracle.end());
    require(actual==oracle,"independent balanced predicate bag");
    std::stop_source cancelled;cancelled.request_stop();
    bool caught=false;try {
        store.profile_runtime(q,[](const auto&){},1,cancelled.get_token());
    } catch(const std::runtime_error& e){caught=std::string(e.what())=="query cancelled";}
    require(caught,"pre-cancelled runtime query was not cancelled");
    std::cout << "PASS structural\n" << std::flush;
    require(static_cast<bool>(std::getline(std::cin,command)) && command=="EXIT","EXIT gate");
    return 0;
}
