// Diagnostic-only combined focused correctness. Both previous complete helpers
// execute only the original untimed entry points, inside the original guard.
#include "observer.hpp"
#define main legacy23_main
#define role legacy23_role
#include "legacy23.cpp"
#undef role
#undef main
#define main legacy14_main
#include "legacy14.cpp"
#undef main
#include <memory>
#include "query/query_functions.hpp"
namespace boundary {
using namespace tlbc_clean;
using E=Query::Expression;
using Op=E::Op;
using C=tlbc_focus::Counts;
using Functions=triplebit::detail::QueryFunctions;
E term(std::string value,bool variable=true){E e;e.term={variable,std::move(value)};return e;}
E op(Op v,std::initializer_list<E> args){E e;e.op=v;e.args=args;return e;}
E equal(std::string v){return op(Op::SameTerm,{term(v),term(v)});}
E truth(bool v){return term(std::string(v?"\"true\"":"\"false\"")+"^^<http://www.w3.org/2001/XMLSchema#boolean>",false);}
E not_chain(unsigned nodes,bool initial){E e=truth(initial);while(--nodes)e=op(Op::Not,{e});return e;}
std::string name(unsigned n){return "q"+std::to_string(n);}
Query direct(unsigned steps,unsigned projections){
    Query q;auto g=std::make_shared<Query::Group>();
    for(unsigned i=0;i<steps;++i){Query::Step st;st.pattern={{true,name(3*i)},{true,name(3*i+1)},{true,name(3*i+2)}};g->steps.push_back(st);}
    g->filters.push_back(equal("q0"));q.group=g;
    for(unsigned i=0;i<projections;++i)q.projection.push_back(name(i));
    return q;
}
std::shared_ptr<Query::Group> editable(Query& q){auto g=std::make_shared<Query::Group>(*q.group);q.group=g;return g;}
Rows row(unsigned n){Rows a(1);const std::array<std::string,3> lex{"<urn:s>","<urn:p>","<urn:o>"};for(unsigned i=0;i<n;++i)a[0].push_back(lex[i%3]);return a;}
void field(std::string_view s){std::cout<<s.size()<<':';hex(s);}
void record(std::string_view id,const C& c,const Rows& rows,std::string_view error){
    std::cout<<"CASE "<<id;
    for(auto v:c)std::cout<<' '<<v;
    std::cout<<' ';field(error);
    for(const auto& r:rows){std::cout<<" |"<<r.size();for(const auto& s:r){std::cout<<':';field(s);}}
    std::cout<<'\n';
}
enum Mode{Select,Profile,Explain,Workers,PreCancel,AfterCancel,Throw};
void invoke(std::string_view id,const Store& s,const Query& q,const Rows& expected,Mode mode=Select,std::string_view wanted_error={}){
    req(Functions::diagnostic_active()==nullptr,"no leaked prior TLS");
    C c{};Rows rows;std::string error;std::stop_source stop;
    if(mode==PreCancel)stop.request_stop();
    auto emit=[&](const Store::Row& r){
        req(Functions::diagnostic_active()!=nullptr,"active algebra context in callback");
        append(rows,r);
        if(mode==AfterCancel)stop.request_stop();
        if(mode==Throw)throw std::runtime_error("tlbc-v4-callback");
    };
    {tlbc_focus::Scope trace(c);
     try{
        if(mode==Profile)s.profile(q,emit);
        else if(mode==Explain){auto p=s.explain(q);req(p.strategy==triplebit::QueryPlan::Strategy::Algebra,"actual generic algebra explain");}
        else s.select_parallel(q,emit,mode==Workers?2:1,stop.get_token());
     }catch(const std::runtime_error& e){error=e.what();}}
    req(Functions::diagnostic_active()==nullptr,"TLS restored after normal/throw/cancel");
    req(rows==expected&&error==wanted_error,"exact focused lexical/termination");
    record(id,c,rows,error);
}
void run(){
    const auto single=build("<urn:s> <urn:p> <urn:o> .\n");
    const auto two=build("<urn:s> <urn:p> <urn:o> .\n<urn:s> <urn:p> <urn:z> .\n");
    req(single.size()==1&&two.size()==2,"fixed boundary graph");
    auto q=direct(8,16);invoke("live16_columns24",single,q,row(16));
    q=direct(8,16);editable(q)->filters={equal("q16")};invoke("live17_columns24",single,q,row(16));
    q=direct(8,17);invoke("projection17",single,q,row(17));
    q=direct(8,1);editable(q)->filters={equal("q23")};invoke("filter_only_live",single,q,row(1));
    q=direct(2,4);invoke("two_dead",single,q,row(4));
    q=direct(2,5);invoke("one_dead",single,q,row(5));
    q=direct(2,4);editable(q)->filters={equal("q4")};invoke("filter_consumes_dead",single,q,row(4));
    q=direct(2,1);editable(q)->filters={not_chain(16,false)};invoke("filter_nodes16",single,q,row(1));
    q=direct(2,1);editable(q)->filters={not_chain(17,true)};invoke("filter_nodes17",single,q,row(1));
    q=direct(2,1);editable(q)->filters={equal("q0"),equal("q0"),equal("q0"),equal("q0")};invoke("filters4",single,q,row(1));
    q=direct(2,1);editable(q)->filters={equal("q0"),equal("q0"),equal("q0"),equal("q0"),equal("q0")};invoke("filters5",single,q,row(1));
    q=direct(1,1);invoke("steps1",single,q,row(1));
    q=direct(9,1);invoke("steps9",single,q,row(1));
    q=direct(2,1);q.projection.push_back("q0");invoke("duplicate_projection",single,q,Rows{{"<urn:s>","<urn:s>"}});
    q=direct(2,1);q.projection.push_back("absent");invoke("unbound_projection",single,q,Rows{{"<urn:s>",""}});
    q=direct(2,1);editable(q)->steps[0].assignment.term.text="<urn:ignored>";invoke("malformed_assignment",single,q,row(1));
    q=direct(2,1);editable(q)->steps[0].graph.text="<urn:ignored>";invoke("malformed_graph",single,q,row(1));
    q=direct(2,1);editable(q)->steps[0].path_repeat='+';invoke("malformed_path_repeat",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Bound,{term("q0")})};invoke("unsupported_bound",single,q,row(1));
    q=direct(2,1);editable(q)->steps[1].pattern.object={false,"<urn:absent>"};invoke("missing_constant",single,q,{});
    q=direct(2,1);editable(q)->steps[1].pattern.subject.text="q0";invoke("repeated_variable",single,q,row(1));
    q=direct(2,1);editable(q)->filters={truth(false)};invoke("false_filter",single,q,{});
    q=direct(2,1);auto bad=truth(true);bad.args.push_back(truth(false));editable(q)->filters={bad};invoke("malformed_term_extra",single,q,row(1));
    q=direct(2,1);invoke("pre_cancel",single,q,{},PreCancel,"query cancelled");
    invoke("callback_throw",single,q,row(1),Throw,"tlbc-v4-callback");
    const auto multiple=parse("SELECT ?s { ?s <urn:p> ?x . ?s <urn:p> ?y . FILTER(sameTerm(?s,?s)) }");
    invoke("callback_cancel",two,multiple,row(1),AfterCancel,"query cancelled");
    invoke("profile",single,q,row(1),Profile);
    invoke("explain",single,q,{},Explain);
    invoke("workers2",single,q,row(1),Workers);
    q=direct(2,1);q.distinct=true;invoke("distinct",single,q,row(1));
    q=direct(2,1);q.limit=0;invoke("limit_zero",single,q,{});
    q=direct(2,1);q.offset=1;invoke("offset",single,q,{});
    q=direct(2,1);auto no=editable(q);no->filters.clear();invoke("no_filter_direct_group",single,q,row(1));
    {
      C c{};Rows rows;triplebit::Dataset dataset(single);dataset.add_graph("<urn:g>",single);
      auto named=parse("SELECT ?s { GRAPH <urn:g> { ?s <urn:p> ?x . ?s <urn:p> ?y . FILTER(sameTerm(?s,?s)) } }");
      {tlbc_focus::Scope trace(c);dataset.select(named,[&](const Store::Row& r){append(rows,r);});}
      req(rows==row(1),"exact named graph row");record("named_graph",c,rows,{});
    }
    {
      C outer{},inner{};Rows a,b;auto admitted=direct(2,1);auto declined=direct(2,5);
      {tlbc_focus::Scope trace(outer);single.select(admitted,[&](const Store::Row& r){
        auto* context=Functions::diagnostic_active();req(context!=nullptr,"outer TLS active");
        append(a,r);{tlbc_focus::Scope nested(inner);single.select(declined,[&](const Store::Row& x){req(Functions::diagnostic_active()!=nullptr&&Functions::diagnostic_active()!=context,"distinct inner generic TLS");append(b,x);});}
        req(Functions::diagnostic_active()==context&&r.size()==1&&r[0]=="<urn:s>","outer row and TLS restored after reentry");
      });}
      req(Functions::diagnostic_active()==nullptr&&a==row(1)&&b==row(5),"nested exact callbacks and TLS closure");record("reentry_outer",outer,a,{});record("reentry_inner",inner,b,{});
    }
    // Fixed typed RDF truth/error/NaN and real bound lexical cases.
    const auto typed=build("<urn:s> <urn:p> "+val("02")+" .\n");
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term(val("02"),false),term(val("2"),false)})};invoke("typed_numeric_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::SameTerm,{term(val("02"),false),term(val("2"),false)})};invoke("typed_numeric_same_term",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::NotEqual,{term(val("2"),false),term(val("3"),false)})};invoke("typed_numeric_not_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Less,{term(val("2"),false),term(val("3"),false)})};invoke("typed_numeric_less",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::LessEqual,{term(val("2"),false),term("\"2.0\"^^<http://www.w3.org/2001/XMLSchema#decimal>",false)})};invoke("typed_numeric_less_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Greater,{term(val("3"),false),term(val("2"),false)})};invoke("typed_numeric_greater",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::GreaterEqual,{term(val("2"),false),term(val("2"),false)})};invoke("typed_numeric_greater_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Greater,{term("\"NaN\"^^<http://www.w3.org/2001/XMLSchema#double>",false),term("\"1\"^^<http://www.w3.org/2001/XMLSchema#double>",false)})};invoke("typed_nan_greater",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::NotEqual,{term("\"NaN\"^^<http://www.w3.org/2001/XMLSchema#double>",false),term("\"1\"^^<http://www.w3.org/2001/XMLSchema#double>",false)})};invoke("typed_nan_not_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::SameTerm,{term("\"hi\"@EN",false),term("\"hi\"@en",false)})};invoke("typed_language_case",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term("\"hi\"@en",false),term("\"hi\"@fr",false)})};invoke("typed_language_mismatch",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::Or,{term("<urn:not-ebv>",false),truth(true)})};invoke("typed_error_or_true",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Or,{truth(true),term("<urn:not-ebv>",false)})};invoke("typed_true_or_error",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::And,{term("<urn:not-ebv>",false),truth(false)})};invoke("typed_error_and_false",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::And,{truth(false),term("<urn:not-ebv>",false)})};invoke("typed_false_and_error",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::And,{term("<urn:not-ebv>",false),truth(true)})};invoke("typed_error_and_true",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::Or,{term("<urn:not-ebv>",false),truth(false)})};invoke("typed_error_or_false",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::Not,{term("<urn:not-ebv>",false)})};invoke("typed_not_error",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term("q2"),term(val("2"),false)})};invoke("typed_bound_numeric",typed,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term(val("2"),false),term("\"two\"",false)})};invoke("typed_cross_kind_error",single,q,{});
    {
      req(Functions::diagnostic_active()==nullptr,"fresh old-pin TLS");
      Store handle=single;const auto replacement=build("<urn:new> <urn:p> <urn:o> .\n");
      C outer{},inner{};Rows a,b;auto admitted=direct(2,1);
      {tlbc_focus::Scope trace(outer);handle.select(admitted,[&](const Store::Row& r){
        auto* context=Functions::diagnostic_active();req(context!=nullptr,"outer pinned TLS");
        append(a,r);handle=replacement;
        {tlbc_focus::Scope nested(inner);handle.select(admitted,[&](const Store::Row& x){
          req(Functions::diagnostic_active()!=nullptr&&Functions::diagnostic_active()!=context,"nested admitted TLS");append(b,x);
        });}
        req(Functions::diagnostic_active()==context&&r.size()==1&&r[0]=="<urn:s>","old row pin and outer TLS after store replacement");
      });}
      req(Functions::diagnostic_active()==nullptr&&a==row(1)&&b==Rows{{"<urn:new>"}},"old pin and nested TLS exact closure");
      record("old_pin_outer",outer,a,{});record("old_pin_inner",inner,b,{});
    }
    {
      auto admitted=direct(2,1);triplebit::Dataset empty_named(single),registered(single);
      registered.add_graph("<urn:g>",single);
      for(auto item:{std::pair{"dataset_default",&empty_named},std::pair{"dataset_registered_generic",&registered}}){
        C c{};Rows rows;
        {tlbc_focus::Scope trace(c);item.second->select(admitted,[&](const Store::Row& r){
          req(Functions::diagnostic_active()!=nullptr,"dataset context active");append(rows,r);
        });}
        req(Functions::diagnostic_active()==nullptr&&rows==row(1),"dataset exact lexical/TLS");
        record(item.first,c,rows,{});
      }
    }
    {
      C outer{},inner{};Rows a,b;std::string error;auto admitted=direct(2,1);
      {tlbc_focus::Scope trace(outer);single.select(admitted,[&](const Store::Row& r){
        auto* context=Functions::diagnostic_active();req(context!=nullptr,"outer active before nested throw");append(a,r);
        {tlbc_focus::Scope nested(inner);
          try{single.select(admitted,[&](const Store::Row& x){
            req(Functions::diagnostic_active()!=nullptr&&Functions::diagnostic_active()!=context,"nested throw own TLS");
            append(b,x);throw std::runtime_error("nested-tlbc-throw");
          });}catch(const std::runtime_error& e){error=e.what();}
        }
        req(Functions::diagnostic_active()==context&&r[0]=="<urn:s>","outer TLS and row restored after nested throw");
      });}
      req(Functions::diagnostic_active()==nullptr&&a==row(1)&&b==row(1)&&error=="nested-tlbc-throw","nested throw exact closure");
      record("nested_throw_outer",outer,a,{});record("nested_throw_inner",inner,b,error);
    }
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term("\"2024-01-02Z\"^^<http://www.w3.org/2001/XMLSchema#date>",false),term("\"2024-01-02+00:00\"^^<http://www.w3.org/2001/XMLSchema#date>",false)})};invoke("typed_date_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Less,{term("\"2024-01-02Z\"^^<http://www.w3.org/2001/XMLSchema#date>",false),term("\"2024-01-03\"^^<http://www.w3.org/2001/XMLSchema#date>",false)})};invoke("typed_date_zone_error",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::Less,{term("\"2024-01-02T00:00:00.1Z\"^^<http://www.w3.org/2001/XMLSchema#dateTime>",false),term("\"2024-01-02T00:00:00.2Z\"^^<http://www.w3.org/2001/XMLSchema#dateTime>",false)})};invoke("typed_datetime_fraction_less",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term("\"2024-01-02T00:00:00Z\"^^<http://www.w3.org/2001/XMLSchema#dateTime>",false),term("\"2024-01-02T01:00:00+01:00\"^^<http://www.w3.org/2001/XMLSchema#dateTime>",false)})};invoke("typed_datetime_zone_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term("\"2024-01-02T00:00:00Z\"^^<http://www.w3.org/2001/XMLSchema#dateTime>",false),term("\"2024-01-02T00:00:00\"^^<http://www.w3.org/2001/XMLSchema#dateTime>",false)})};invoke("typed_datetime_zone_error",single,q,{});
    q=direct(2,1);editable(q)->filters={op(Op::Equal,{term("\"A\\u0042\"",false),term("\"AB\"",false)})};invoke("typed_escaped_string_equal",single,q,row(1));
    q=direct(2,1);editable(q)->filters={op(Op::SameTerm,{term("\"line\\n\"",false),term("\"line\\u000A\"",false)})};invoke("typed_escaped_string_same_term",single,q,row(1));
    {
      // Actual context-dependent expressions must decline the closed terminal
      // route. Dynamic NOW/BNODE values are checked, not fixed or serialized as
      // predetermined lexical data; only deterministic observed subject and
      // post-assertion semantic witnesses enter this focused receipt.
      const auto nested=parse(R"SPARQL(SELECT ?s (NOW() AS ?n1) (NOW() AS ?n2) (BNODE("x") AS ?b1) (BNODE("x") AS ?b2) (BNODE() AS ?b3) { ?s <urn:p> ?x . ?s <urn:p> ?y . FILTER(sameTerm(?s,?s)) })SPARQL");
      req(nested.group&&nested.select_expressions.size()==5&&nested.projection.size()==6,"actual NOW/BNODE expression query");
      C outer{},first{},second{};Rows a,b,c;std::string first_blank;
      const auto admitted=direct(2,1);
      auto* mr=std::pmr::get_default_resource();
      {tlbc_focus::Scope trace(outer);single.select(admitted,[&](const Store::Row& r){
        auto* context=Functions::diagnostic_active();req(context!=nullptr,"outer context active");
        append(a,r);std::uint64_t scope=0;
        const auto outer_now=context->now(mr);const auto outer_blank=context->blank(scope,"x",mr);
        req(triplebit::detail::rdf_value(outer_now).kind==triplebit::detail::RdfKind::DateTime&&
            triplebit::detail::rdf_value(outer_blank).kind==triplebit::detail::RdfKind::Blank,"outer actual dynamic values");
        auto invoke_nested=[&](C& counts,Rows& observed,bool is_first){
          {tlbc_focus::Scope trace_inner(counts);single.select(nested,[&](const Store::Row& x){
            req(Functions::diagnostic_active()!=nullptr&&Functions::diagnostic_active()!=context,"nested generic dynamic context distinct");
            req(x.size()==6&&x[0]=="<urn:s>"&&x[1]==x[2],"actual same-query NOW equality");
            const auto n=triplebit::detail::rdf_value(x[1]);
            req(n.kind==triplebit::detail::RdfKind::DateTime&&n.zoned,"actual NOW dateTime UTC lexical");
            req(triplebit::detail::rdf_value(x[3]).kind==triplebit::detail::RdfKind::Blank&&
                triplebit::detail::rdf_value(x[5]).kind==triplebit::detail::RdfKind::Blank&&
                x[3]==x[4]&&x[3]!=x[5]&&x[3]!=outer_blank,"actual per-solution named/fresh blank semantics");
            if(is_first)first_blank=x[3];
            else req(!first_blank.empty()&&x[3]!=first_blank,"fresh public query blank scope");
            observed.push_back({std::string(x[0]),"NOW_STABLE","BNODE_SCOPE_OK"});
          });}
          req(Functions::diagnostic_active()==context&&context->now(mr)==outer_now&&
              context->blank(scope,"x",mr)==outer_blank&&r[0]=="<urn:s>","outer NOW/BNODE context restored after nested query");
        };
        invoke_nested(first,b,true);invoke_nested(second,c,false);
      });}
      const Rows verified{{"<urn:s>","NOW_STABLE","BNODE_SCOPE_OK"}};
      req(Functions::diagnostic_active()==nullptr&&a==row(1)&&b==verified&&c==verified,"dynamic nested witnesses and TLS closure");
      record("nested_dynamic_outer",outer,a,{});record("nested_dynamic_first",first,b,{});record("nested_dynamic_second",second,c,{});
    }
}
} // namespace boundary
int main(int argc,char** argv){
    using namespace tlbc_clean;
    try{
        req(argc==2&&std::string_view(argv[1])=="--qualify"&&std::filesystem::is_empty(std::filesystem::current_path()),"fixed focused role and fresh cwd");
        auto capture=[&](auto fn){
            std::ostringstream out;auto* saved=std::cout.rdbuf(out.rdbuf());
            int status=0;
            try{status=fn();}catch(...){std::cout.rdbuf(saved);throw;}
            std::cout.rdbuf(saved);req(status==0&&std::cout.good(),"complete captured exact prior entry");return out.str();
        };
        char arg0[]="focus";char arg1[]="--qualify";char* args[]{arg0,arg1,nullptr};
        const auto first=capture([&]{return legacy23_main(1,args);});
        const auto second=capture([&]{return legacy14_main(2,args);});
        const auto third=capture([&]{
          for(unsigned i=0;i<tlbc_focus::matrix.size();++i){std::cout<<"MATRIX "<<i;for(auto n:tlbc_focus::matrix[i])std::cout<<' '<<n;std::cout<<'\n';}
          boundary::run();return 0;
        });
        std::vector<unsigned char> header;
        for(char c:std::string_view("TLBCF502"))header.push_back(c);
        for(U n:{U{role},U(first.size()),U(second.size()),U(third.size())})put(header,n);
        req(first.size()+second.size()+third.size()+header.size()<=65536&&std::filesystem::is_empty(std::filesystem::current_path()),"bounded full focused wire and scratch closure");
        std::cout.write(reinterpret_cast<const char*>(header.data()),static_cast<std::streamsize>(header.size()));
        for(const auto* s:{&first,&second,&third})std::cout.write(s->data(),static_cast<std::streamsize>(s->size()));
        std::cout.flush();req(std::cout.good(),"complete focused wire");return 0;
    }catch(const std::exception& e){std::cerr<<"TLBC focused failure: "<<e.what()<<'\n';return 2;}
}
