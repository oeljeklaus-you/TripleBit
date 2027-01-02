// RMWG focused diagnostic draft only; no file, argv, timing or external input.
#include <triplebit.hpp>
#include "../../../src/storage/graph.hpp"
#include "fixtures.hpp"
#include "observer.hpp"
#include <algorithm>
#include <charconv>
#include <iostream>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#if !defined(TRIPLEBIT_TEST_RMWG) || TRIPLEBIT_TEST_RMWG != 1
#error RMWG diagnostic-only role
#endif
namespace {
using namespace rmwg_focus;
using triplebit::Store;
using triplebit::Query;
namespace hook=triplebit::detail::rmwg_focus_hook;
using Strategy=triplebit::QueryPlan::Strategy;
static_assert(static_cast<unsigned>(Strategy::Empty)==0 && static_cast<unsigned>(Strategy::SerialScan)==2 &&
              static_cast<unsigned>(Strategy::IndexedJoin)==4 && static_cast<unsigned>(Strategy::MergeJoin)==6,
              "focused source strategy ABI");
constexpr bool enabled =
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP) && TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP
true;
#else
false;
#endif
using Rows=std::vector<Row>;
void need(bool b,const char* why){if(!b)throw std::logic_error(why);}
thread_local const Fixture* checking=nullptr;
void verify_dictionary(const void* raw){
    need(checking&&raw,"fixed fixture graph");
    const auto& g=*static_cast<const triplebit::detail::Graph*>(raw);
    const auto& f=*checking;
    need(!g.on_disk()&&!g.has_statistics()&&!g.has_dataset_blanks(),"resident no-stat graph");
    const N mx=anchors(f);
    need(g.lookup("<urn:rmwg:anchor>")==2,"anchor predicate ID");
    for(N token=1;token<=mx;++token){
        const auto text=term(token);
        need(g.lookup(text)==ident(token)&&g.term(ident(token))==text,"actual token dictionary ID");
    }
    for(std::size_t i=0;i<f.streams.size();++i){
        const auto p=predicate(i);const N id=mx+2+static_cast<N>(i);
        need(g.lookup(p)==id&&g.term(id)==p,"actual stream predicate ID");
    }
}
Query parsed(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Store make_store(const Fixture& f){
    std::istringstream in(triples(f));
    auto store=Store::build(in);
    std::uint64_t count=anchors(f);
    for(const auto& s:f.streams)count+=s.size();
    need(store.size()==count,"exact unique triples");
    return store;
}
N term_id(std::string_view raw){
    constexpr std::string_view prefix="<urn:rmwg:e";
    need(raw.starts_with(prefix)&&raw.size()==prefix.size()+6&&raw.back()=='>',"exact lexical output term");
    auto digits=raw.substr(prefix.size(),5);N token=0;
    const auto p=std::from_chars(digits.data(),digits.data()+digits.size(),token);
    need(p.ec==std::errc{}&&p.ptr==digits.data()+digits.size()&&token>0&&raw==term(token),"exact lexical term round trip");
    return ident(token);
}
Row actual_row(const Store::Row& row){
    Row ids;ids.reserve(row.size());
    for(auto raw:row)ids.push_back(term_id(raw));
    return ids;
}
std::uint64_t fingerprint(const Rows& rows){
    std::uint64_t h=14695981039346656037ULL;
    auto word=[&](N n){for(unsigned j=0;j<4;++j){h^=(n>>(8*j))&255U;h*=1099511628211ULL;}};
    for(const auto& row:rows){word(static_cast<N>(row.size()));for(auto x:row)word(x);}
    return h;
}
void receipt(const std::string& id,const std::string& status,const Rows& actual,int plan=-1){
    const auto& r=hook::r;
    std::cout<<"RMWG_CASE\t"<<id<<'\t'<<status<<'\t'<<actual.size()<<'\t'<<fingerprint(actual)
        <<'\t'<<plan<<'\t'<<r.route_seen<<','<<r.route_calls<<','<<r.strategy<<','<<r.merge<<','
        <<r.eligible<<','<<r.requested_workers<<','<<r.provenance<<','<<r.patterns<<','<<r.slots<<','
        <<r.scans<<','<<r.dictionary_checks<<','<<r.injected<<','<<static_cast<unsigned>(r.stage)<<','
        <<r.preflight<<','<<r.header_reads<<','<<r.dispatched<<','<<r.nested_rows<<'\t';
    for(unsigned i=0;i<r.counts.size();++i){if(i)std::cout<<',';std::cout<<r.counts[i];}
    std::cout<<'\t';
    for(unsigned i=0;r.scans<=32&&i<r.scans;++i){if(i)std::cout<<';';std::cout<<r.endpoints[i]<<','<<r.predicates[i];}
    std::cout<<'\t';
    for(unsigned i=0;i<r.witnesses;++i){if(i)std::cout<<';';const auto& w=r.witness[i];
        std::cout<<w.scan<<','<<w.held<<','<<w.target<<','<<w.selected<<','<<w.skip<<','
            <<w.old_block<<','<<w.old_row<<','<<w.old_end<<','<<w.old_offset<<','
            <<w.new_block<<','<<w.new_row<<','<<w.new_end<<','<<w.new_offset;}
    std::cout<<'\t'<<r.root_inputs<<','<<r.root_headers<<','<<r.root_group_events<<','<<r.root_group_hash<<','<<r.root_graph_matches<<'\t'
      <<r.root_bucket_counts[0]<<','<<r.root_bucket_counts[1]<<','<<r.root_bucket_counts[2]<<'\t';
    for(unsigned i=0;i<r.root_inputs;++i){if(i)std::cout<<';';const auto& q=r.root_input[i];std::cout<<q.predicate<<','<<q.minimum<<','<<q.maximum<<','<<q.rows<<','<<q.upper<<','<<q.total<<','<<q.successor<<','<<q.reverse;}
    std::cout<<'\t';
    for(unsigned i=0;i<r.root_headers;++i){if(i)std::cout<<';';const auto& q=r.root_header[i];std::cout<<q.stream<<','<<q.index<<','<<q.minimum<<','<<q.maximum<<','<<q.rows<<','<<q.object_first<<','<<q.bytes<<','<<q.restarts;}
    std::cout<<'\n';
}
void compare(Rows& actual,Rows expected,bool bag){
    if(bag){std::sort(actual.begin(),actual.end());std::sort(expected.begin(),expected.end());}
    need(actual==expected,"exact original ordered rows / bag and multiplicity");
}
bool initial_eligible(const Fixture& f,bool full=true) {
    if (!enabled || !full || f.streams.size()<2 || f.streams.size()>3) return false;
    N hi=0;std::size_t smallest=std::numeric_limits<std::size_t>::max(),largest=0;
    for(const auto& s:f.streams){
        if(s.empty()||(s.size()+1023)/1024>4)return false;
        std::size_t chain=0;N prev=0;
        for(std::size_t at=0;at<s.size();at+=1024){
            const auto end=std::min(s.size(),at+1024);
            chain=at&&prev==s[at].first?chain+end-at:end-at;
            if(chain>4096/f.streams.size())return false;
            prev=s[end-1].first;
        }
        hi=std::max(hi,ident(s.front().first));smallest=std::min(smallest,s.size());largest=std::max(largest,s.size());
    }
    if(largest/smallest>=16)return false;
    for(const auto& s:f.streams)
        if(s.size()>1024 && ident(s[1023].first)<hi && hi-ident(s.front().first)>=64)return true;
    return false;
}
void full_route(const Fixture& f,bool full=true){
    const auto& r=hook::r;
    const auto selected=initial_eligible(f,full);
    if(selected)need(!r.route_seen&&r.route_calls==0&&r.strategy==0&&!r.merge&&r.root_inputs==f.streams.size(),
                     "actual private root proof, never a manufactured generic plan event");
    else need(r.route_seen&&r.route_calls==1&&r.strategy==static_cast<unsigned>(Strategy::MergeJoin)&&r.merge,"actual old natural MergeJoin");
    need(r.requested_workers==1&&r.provenance==1&&r.patterns==f.streams.size()&&r.slots==f.streams.size()+1&&
         r.scans==f.streams.size()&&r.dictionary_checks==1&&r.eligible==selected&&r.dispatched==static_cast<unsigned>(selected),"actual exact route and role topology");
    for(std::size_t i=0;i<f.streams.size();++i)
        need(r.endpoints[i]==(f.roles[i]==128?2U:0U)&&r.predicates[i]==anchors(f)+2+i,"actual SO/OS and predicate");
}
void primary(const Fixture& f,Store& store,const std::string& id){
    hook::Session session;checking=&f;hook::r.verify_graph=verify_dictionary;
    Rows rows;const auto reference=expected(f);
    store.select_parallel(parsed(query(f)),[&](const Store::Row& row){
        auto ids=actual_row(row);need(rows.size()<reference.size()&&ids==reference[rows.size()],"ordered exact callback");
        rows.push_back(std::move(ids));
    },1);
    checking=nullptr;
    compare(rows,reference,false);full_route(f);receipt(id,"ok",rows);
}
Fixture small(unsigned k){
    Fixture f{"fixed_small",{},{}};
    for(unsigned i=0;i<k;++i){f.streams.push_back(seq(1,2));f.roles.push_back(i%2?128:0);}
    return f;
}
std::string select(std::string where,std::string projection="?h ?x0 ?x1 "){
    return "SELECT "+projection+"WHERE { "+where+" }";
}
void control(const std::string& id,const Fixture& f,Store& store) {
    Query q=parsed(query(f));Rows ref=expected(f),rows;bool bag=false;
    std::string status="ok";int plan=-1;std::stop_source stop;
    hook::Session session;
    auto emit=[&](const Store::Row& row){auto ids=actual_row(row);need(rows.size()<4096,"bounded callback count");rows.push_back(std::move(ids));};
    if(id=="worker2"){bag=true;store.select_parallel(q,emit,2);}
    else if(id=="profile"){bag=true;plan=static_cast<int>(store.profile(q,emit).plan.strategy);}
    else if(id=="explain"){ref.clear();plan=static_cast<int>(store.explain(q).strategy);}
    else if(id=="forced_indexed"){bag=true;plan=static_cast<int>(store.profile_join(q,Store::JoinAlgorithm::Indexed,emit).plan.strategy);}
    else if(id=="ask"){ref.clear();status=store.ask(parsed("ASK WHERE { "+where(f)+" }"))?"ask1":"ask0";need(status=="ask1","ASK");}
    else if(id=="distinct"){bag=true;store.select_parallel(parsed("SELECT DISTINCT ?h ?x0 ?x1 WHERE { "+where(f)+" }"),emit,1);}
    else if(id=="limit"){ref.resize(1);store.select_parallel(parsed(query(f)+" LIMIT 1"),emit,1);}
    else if(id=="offset"){ref.erase(ref.begin());store.select_parallel(parsed(query(f)+" OFFSET 1"),emit,1);}
    else if(id=="order_desc"){std::reverse(ref.begin(),ref.end());store.select_parallel(parsed(query(f)+" ORDER BY DESC(?h)"),emit,1);}
    else if(id=="filter"){ref.resize(1);store.select_parallel(parsed(select(where(f)+"FILTER(?h=<urn:rmwg:e01900>)")),emit,1);}
    else if(id=="repeated_leaf"){ref.clear();store.select_parallel(parsed(select("?h "+predicate(0)+" ?x . ?x "+predicate(1)+" ?h .","?h ?x ")),emit,1);}
    else if(id=="bound_endpoint"){ref={Row{ref[0][0],ref[0][2]}};store.select_parallel(parsed(select("?h "+predicate(0)+" "+term(1900)+" . ?x1 "+predicate(1)+" ?h .","?h ?x1 ")),emit,1);}
    else if(id=="subquery"){bag=true;store.select_parallel(parsed(select("{ SELECT ?h ?x0 WHERE { ?h "+predicate(0)+" ?x0 . } } ?x1 "+predicate(1)+" ?h .")),emit,1);}
    else if(id=="from_named"||id=="graph_named"){
        bag=true;triplebit::Dataset d(store);d.add_graph("<urn:rmwg:n>",store);
        if(id=="from_named")q=parsed("SELECT ?h ?x0 ?x1 FROM <urn:rmwg:n> WHERE { "+where(f)+" }");
        else q=parsed(select("GRAPH <urn:rmwg:n> { "+where(f)+" }"));
        d.select(q,emit);
    }
    else if(id=="K1"||id=="K33"){bag=id=="K33";store.select_parallel(q,emit,1);}
    else if(id=="default_dataset_delegate"){checking=&f;hook::r.verify_graph=verify_dictionary;triplebit::Dataset d(store);d.select(q,emit);checking=nullptr;full_route(f);}
    else if(id=="repeated_projection"){q.projection={"h","h"};for(auto& r:ref)r={r[0],r[0]};checking=&f;hook::r.verify_graph=verify_dictionary;store.select_parallel(q,emit,1);checking=nullptr;full_route(f,false);}
    else if(id=="omitted_projection"){q.projection={"h","x1"};for(auto& r:ref)r={r[0],r[2]};checking=&f;hook::r.verify_graph=verify_dictionary;store.select_parallel(q,emit,1);checking=nullptr;full_route(f,false);}
    else if(id=="missing_predicate"){ref.clear();store.select_parallel(parsed(select("?h "+predicate(0)+" ?x0 . ?x1 <urn:rmwg:missing> ?h .")),emit,1);}
    else if(id=="escaped_predicate"){q.patterns.at(0).predicate.text="<urn:rmwg:p\\u00300>";store.select_parallel(q,emit,1);}
    else if(id=="skew_indexed"){bag=true;store.select_parallel(q,emit,1);}
    else if(id=="missing_projection"){
        q.projection={"h","x0","absent"};ref.clear();
        try{store.select_parallel(q,emit,1);throw std::logic_error("projection error absent");}
        catch(const std::invalid_argument& e){need(std::string_view(e.what())=="unbound projected variable ?absent","projection terminal");status="bad_projection";}
    }
    else if(id=="pre_cancel"){
        ref.clear();stop.request_stop();
        try{store.select_parallel(q,emit,1,stop.get_token());throw std::logic_error("cancel absent");}
        catch(const std::runtime_error& e){need(std::string_view(e.what())=="query cancelled","pre cancel terminal");status="cancel";}
    }else throw std::logic_error("unknown control");
    compare(rows,ref,bag);
    if(id!="default_dataset_delegate")need(hook::r.counts[hook::Attempt]==0&&hook::r.dispatched==0,"unsupported route attempted");
    receipt(id,status,rows,plan);
}
void callback(const std::string& id,const Fixture& f,Store& store,std::size_t n,bool throwing){
    auto ref=expected(f);ref.resize(n);Rows rows;std::stop_source stop;std::string status;
    hook::Session session;checking=&f;hook::r.verify_graph=verify_dictionary;
    try{
        store.select_parallel(parsed(query(f)),[&](const Store::Row& row){
            auto ids=actual_row(row);need(rows.size()<ref.size()&&ids==ref[rows.size()],"exact callback prefix");
            rows.push_back(std::move(ids));if(rows.size()==n){
                if(throwing)throw std::runtime_error("RMWG fixed callback marker");
                stop.request_stop();
            }
        },1,stop.get_token());
        throw std::logic_error("callback terminal absent");
    }catch(const std::runtime_error& e){
        need(std::string_view(e.what())==(throwing?"RMWG fixed callback marker":"query cancelled"),"exact terminal");
        status=throwing?"throw":"cancel";
    }
    checking=nullptr;compare(rows,ref,false);full_route(f);receipt(id,status,rows);
}
void reentrant(const Fixture& f,Store& store){
    const auto reference=expected(f);Rows rows;
    hook::Session session;checking=&f;hook::r.verify_graph=verify_dictionary;
    const auto q=parsed(query(f));
    store.select_parallel(q,[&](const Store::Row& row){
        auto ids=actual_row(row);need(rows.size()<reference.size()&&ids==reference[rows.size()],"reentrant outer exact row");
        rows.push_back(std::move(ids));
        if(rows.size()==1){
            Rows nested;
            {hook::Pause pause;store.select_parallel(q,[&](const Store::Row& inner){nested.push_back(actual_row(inner));},1);}
            compare(nested,reference,false);hook::r.nested_rows=static_cast<unsigned>(nested.size());
        }
    },1);
    checking=nullptr;compare(rows,reference,false);full_route(f);
    need(hook::r.nested_rows==reference.size(),"nested callback closure");receipt("reentrant","ok",rows);
}
void injection(const std::string& id,const Fixture& f,Store& store,hook::Stage stage){
    {
        Rows rows;std::stop_source stop;
        hook::Session session(stage,&stop);
        if(stage==hook::Stage::ProofAnchor){
            checking=&f;hook::r.verify_graph=verify_dictionary;
            store.select_parallel(parsed(query(f)),[&](const Store::Row& row){rows.push_back(actual_row(row));},1,stop.get_token());
            checking=nullptr;compare(rows,expected(f),false);full_route(f);
            need(!hook::r.injected&&!hook::r.dispatched&&!hook::r.counts[hook::Attempt],"retired in-block proof is never invoked");
            receipt("inject_"+id,"declined",rows);
        }else if(enabled){
            checking=&f;hook::r.verify_graph=verify_dictionary;
            try{
                store.select_parallel(parsed(query(f)),[&](const Store::Row& row){rows.push_back(actual_row(row));},1,stop.get_token());
                throw std::logic_error("injected terminal absent");
            }catch(const std::runtime_error& e){need(std::string_view(e.what())=="query cancelled","injection terminal");}
            checking=nullptr;need(rows.empty()&&hook::r.injected==1&&hook::r.counts[hook::Attempt]==1&&hook::r.counts[hook::Admit]==0,"injection before result");
            full_route(f);receipt("inject_"+id,"cancel",rows);
        }else receipt("inject_"+id,"not_applicable",rows);
    }
    // Explicit distinct recovery record, no automatic replay and no callback-throw recovery.
    primary(f,store,"post_"+id);
}

// The old fixture assertions above remain unchanged apart from route
// observation of the new private root. These additional cases deliberately
// exercise simultaneous groups, conservative chain and header-count bounds.
Query star_query(const Fixture& f,const std::vector<unsigned>& projection){
    auto q=parsed(query(f));if(!projection.empty()){const auto old=q.projection;q.projection.clear();for(auto i:projection)q.projection.push_back(old.at(i));}return q;
}
void star_case(const Fixture& f,const std::string& id,const std::vector<unsigned>& projection,
               std::size_t cut=0,bool throwing=false,bool nested_replace=false){
    auto store=make_store(f);auto ref=bounded_expected(f,projection);
    if(cut){need(cut<=ref.size(),"fixed callback cut");ref.resize(cut);}
    Rows rows;std::stop_source stop;std::string status="ok";
    hook::Session session;checking=&f;hook::r.verify_graph=verify_dictionary;
    const auto q=star_query(f,projection);
    try{
        store.select_parallel(q,[&](const Store::Row& row){
            auto ids=actual_row(row);need(rows.size()<ref.size()&&ids==ref[rows.size()],"exact bounded-star ordered lexical bag");
            rows.push_back(std::move(ids));
            if(nested_replace&&rows.size()==1){
                // Replace the public wrapper's Store while its old graph is pinned.
                const Fixture nested_f{"nested_independent",{seq(1,3),seq(1,3)},{0,128}};
                auto replacement=make_store(nested_f);auto nested_ref=expected(nested_f);Rows nested;
                store=std::move(replacement);
                {hook::Pause pause;store.select_parallel(parsed(query(nested_f)),[&](const Store::Row& inner){nested.push_back(actual_row(inner));},1);}
                compare(nested,nested_ref,false);hook::r.nested_rows=static_cast<unsigned>(nested.size());
            }
            if(cut&&rows.size()==cut){if(throwing)throw std::runtime_error("RMWG fixed callback marker");stop.request_stop();}
        },1,stop.get_token());
        need(!cut,"exact bounded-star callback terminal");
    }catch(const std::runtime_error& e){
        need(cut&&std::string_view(e.what())==(throwing?"RMWG fixed callback marker":"query cancelled"),"exact bounded-star terminal");
        status=throwing?"throw":"cancel";
    }
    checking=nullptr;compare(rows,ref,false);full_route(f);
    if(nested_replace)need(hook::r.nested_rows==3,"exact independent replacement nested closure");
    receipt(id,status,rows);
}
}
int main(int argc,char**){
    try{
        need(argc==1,"zero argv");
        auto all=fixtures();
        std::cout<<"RMWG_START "<<(enabled?"on":"off")<<"\n";
        for(const auto& f:all){auto store=make_store(f);primary(f,store,f.name);}
        const auto& sparse=all.at(1);const auto& dup=all.at(12);const auto& streamed=all.at(14);
        {
            auto store=make_store(sparse);
            for(const auto* id:{"worker2","profile","explain","forced_indexed","ask","distinct","limit","offset","order_desc","filter","repeated_leaf","bound_endpoint","subquery","from_named","graph_named"})control(id,sparse,store);
        }
        for(unsigned k:{1U,33U}){auto f=small(k);auto store=make_store(f);control(k==1?"K1":"K33",f,store);}
        {auto store=make_store(sparse);control("default_dataset_delegate",sparse,store);}
        {auto store=make_store(dup);control("repeated_projection",dup,store);}
        {auto store=make_store(streamed);control("omitted_projection",streamed,store);}
        {auto store=make_store(sparse);control("missing_predicate",sparse,store);control("pre_cancel",sparse,store);
            control("escaped_predicate",sparse,store);control("missing_projection",sparse,store);}
        {Fixture skew{"skew_indexed",{seq(1,2048),seq(1900,1900)},{0,128}};auto store=make_store(skew);control("skew_indexed",skew,store);}
        // Fresh one-invocation fixture per callback termination. Never replay thrown callback.
        for(auto n:{1U,75U,149U}){auto store=make_store(sparse);callback(n==1?"cancel_first":n==75?"cancel_mid":"cancel_last",sparse,store,n,false);}
        {auto store=make_store(dup);callback("cancel_duplicate_13",dup,store,13,false);}
        {auto store=make_store(sparse);callback("throw_first",sparse,store,1,true);}
        {auto store=make_store(dup);callback("throw_duplicate_13",dup,store,13,true);}
        {auto store=make_store(sparse);reentrant(sparse,store);}
        {auto store=make_store(sparse);injection("Header",sparse,store,hook::Stage::Header);}
        {const auto& f=all.at(7);auto store=make_store(f);injection("ProofAnchor",f,store,hook::Stage::ProofAnchor);}
        {auto store=make_store(sparse);injection("Prefix",sparse,store,hook::Stage::Prefix);}
        {auto store=make_store(sparse);injection("FinalNext",sparse,store,hook::Stage::FinalNext);}
        auto star=bounded_star_fixtures();
        for(const auto& f:star)star_case(f,f.name,{});
        star_case(star.at(1),"star_wide_tie_permutation",{2,0,3,1});
        star_case(star.at(2),"star_wide_distinct_permutation",{3,2,0,1});
        for(auto cut:{1U,6U,12U}){
            const std::string label=cut==1?"first":cut==6?"mid":"last";
            star_case(star.at(1),"star_cancel_"+label,{},cut,false);
            star_case(star.at(1),"star_throw_"+label,{},cut,true);
        }
        star_case(star.at(2),"star_reentrant_replace",{3,2,0,1},0,false,true);
        std::cout<<"RMWG_TERMINAL 77\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
