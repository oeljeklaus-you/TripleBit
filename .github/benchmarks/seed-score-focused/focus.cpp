// Private focused correctness helper. No files, timing, inputs, or runtime argv.
#include <triplebit.hpp>
#include <algorithm>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <stop_token>
#include <iterator>
#if !defined(TRIPLEBIT_TEST_SEED_SCORE_ONLY) || TRIPLEBIT_TEST_SEED_SCORE_ONLY != 1
#error private focused role only
#endif

namespace triplebit {
void seed_score_focus_reset();
std::string seed_score_focus_result();
}
namespace {
using triplebit::Store;
using triplebit::Query;
using Rows = std::vector<std::vector<std::string>>;
void need(bool b, const char* why) { if (!b) throw std::runtime_error(why); }
std::string term(const std::string& name, unsigned i) { return "<urn:ss:" + name + ":" + std::to_string(i) + ">"; }
std::string var(unsigned i) { return "v" + std::to_string(i); }
void append(Rows& r, const Store::Row& row) { r.emplace_back(row.begin(), row.end()); }
std::string hex(const std::string& s) {
    std::string out;
    constexpr char chars[] = "0123456789abcdef";
    for (unsigned char x : s) { out += chars[x >> 4]; out += chars[x & 15]; }
    return out;
}
std::string wire(const Rows& rows) {
    std::string out;
    for (const auto& row : rows) {
        out += '[';
        for (std::size_t i = 0; i < row.size(); ++i) { if (i) out += ','; out += hex(row[i]); }
        out += ']';
    }
    return out;
}
enum Shape { Chain, ReverseChain, Star, Disconnected, DoubleKey, Skew, DenseDecoy, DenseCore, MultiTrack };
enum Mode { Natural, NoStats, PartialStats, Worker2, Explain, Profile, Forced, Ask, Distinct, Limit, ZeroLimit, Offset, Algebra, Order, Values, DatasetDefault, DatasetNamed, DatasetFrom, GroupBy, SelectExpression, OperatorDetails, Missing, VariablePredicate, RepeatedSlot, BoundEndpoint, Construct, Describe, PreCancel, CallbackCancel, CallbackThrow, ConstructUnboundTemplate };
struct Case { const char* name; unsigned k; Shape shape; Mode mode; };
constexpr Case cases[] = {
    {"chain16",16,Chain,Natural},{"chain32",32,Chain,Natural},{"reverse17",17,ReverseChain,Natural},
    {"strict_reverse31",31,Skew,Natural},{"disconnected16",16,Disconnected,Natural},{"double_key16",16,DoubleKey,Natural},
    {"dense_decoy16",16,DenseDecoy,Natural},{"dense_decoy32",32,DenseDecoy,Natural},{"dense_core16",16,DenseCore,Natural},{"multitrack16",16,MultiTrack,Natural},
    {"identity0",0,Chain,Natural},{"scan1",1,Chain,Natural},{"chain2",2,Chain,Natural},
    {"chain7",7,Chain,Natural},{"dense8",8,DenseCore,Natural},{"chain15",15,Chain,Natural},{"chain33",33,Chain,Natural},
    {"star16",16,Star,Natural},{"star32",32,Star,Natural},{"no_stats16",16,Chain,NoStats},{"partial_stats16",16,Chain,PartialStats},
    {"worker2",16,Chain,Worker2},{"explain",16,Chain,Explain},{"profile",16,Chain,Profile},{"forced",16,Chain,Forced},
    {"ask",16,Chain,Ask},{"distinct",16,DenseCore,Distinct},{"limit",16,DenseCore,Limit},{"limit_zero",16,Chain,ZeroLimit},
    {"offset",16,DenseCore,Offset},{"algebra",16,Chain,Algebra},{"order",16,Chain,Order},{"values",16,Chain,Values},
    {"dataset_default",16,Chain,DatasetDefault},{"dataset_named",16,Chain,DatasetNamed},{"dataset_from",16,Chain,DatasetFrom},{"group_having",16,Chain,GroupBy},{"expression",16,Chain,SelectExpression},{"operator_details",16,Chain,OperatorDetails},
    {"missing",16,Chain,Missing},{"variable_predicate",16,Chain,VariablePredicate},{"repeated_slot",16,Chain,RepeatedSlot},
    {"bound_endpoint",16,Chain,BoundEndpoint},{"construct",16,Chain,Construct},{"describe",16,Chain,Describe},
    {"pre_cancel",16,Chain,PreCancel},{"callback_cancel",16,DenseCore,CallbackCancel},{"callback_throw",16,DenseCore,CallbackThrow},
    {"construct_unbound_template",16,Chain,ConstructUnboundTemplate}
};
struct Fixture {
    Query q;
    std::string data;
    std::size_t edges=0;
    explicit Fixture(const Case& c) {
        auto add=[&](std::string s,std::string p,std::string o){data+=s+" "+p+" "+o+" .\n"; ++edges;};
        auto endpoint=[](unsigned level,unsigned track){return term("v",level*2+track);};
        for(unsigned i=0;i<c.k;++i){
            unsigned a=i,b=i+1;
            if(c.shape==Star)a=0;
            if(c.shape==Disconnected){a=2*i;b=2*i+1;}
            if(c.shape==DoubleKey){a=(i/2)*2;b=a+1;}
            const bool reverse=c.shape==ReverseChain && i%2;
            if(reverse)std::swap(a,b);
            q.patterns.push_back({{true,var(a)},{false,term("p",i)},{true,var(b)}});
            const unsigned left=(c.shape==MultiTrack || (c.shape==DenseCore && a>=2&&a<=5))?2:1;
            const unsigned right=(c.shape==MultiTrack || (c.shape==DenseCore && b>=2&&b<=5))?2:1;
            for(unsigned x=0;x<left;++x)for(unsigned y=0;y<right;++y)
                if(c.shape!=MultiTrack||x==y)add(endpoint(a,x),term("p",i),endpoint(b,y));
            if(c.shape==Skew && i+1<c.k)
                for(unsigned j=0;j<3;++j)add(term("sd",8*i+j),term("p",i),term("od",8*i+j));
            if(c.shape==DenseDecoy)
                for(unsigned x=0;x<32;++x)for(unsigned y=0;y<32;++y)
                    add(term("sd",32*i+x),term("p",i),term("od",32*i+y));
        }
        if(c.k)q.projection={var(0),var(c.shape==Disconnected?2*c.k-1:(c.shape==DoubleKey?c.k-1:c.k)),var(0)};
        if(c.mode==Missing)q.patterns.back().predicate={false,term("missing",0)};
        if(c.mode==VariablePredicate)q.patterns.back().predicate={true,"variable_p"};
        if(c.mode==RepeatedSlot)q.patterns[c.k/2].object=q.patterns[c.k/2].subject;
        if(c.mode==BoundEndpoint)q.patterns[0].subject={false,endpoint(0,0)};
        if(c.mode==BoundEndpoint)q.projection={var(1),var(c.k),var(1)};
        if(c.mode==Distinct)q.distinct=true;
        if(c.mode==Limit)q.limit=1;
        if(c.mode==ZeroLimit)q.limit=0;
        if(c.mode==Offset)q.offset=1;
        if(c.mode==Algebra||c.mode==DatasetNamed) {
            auto group=std::make_shared<Query::Group>();
            for(auto pattern:q.patterns){Query::Step step;step.pattern=pattern;group->steps.push_back(std::move(step));}
            if(c.mode==DatasetNamed){auto outer=std::make_shared<Query::Group>();Query::Step step;
                step.kind=Query::Step::Kind::Graph;step.graph={false,term("graph",0)};step.group=group;
                outer->steps.push_back(std::move(step));q.group=outer;}else q.group=group;
            q.patterns.clear();
        }
        if(c.mode==Order){Query::Order item;item.expression.term={true,var(0)};q.order.push_back(item);}
        if(c.mode==Values){auto values=std::make_shared<Query::Step::InlineData>();
            values->columns={var(0)};values->rows={{endpoint(0,0)}};q.trailing_values=values;}
        if(c.mode==DatasetFrom)q.from_graphs={term("graph",0)};
        if(c.mode==GroupBy){
            q.group_by={var(0),var(c.k)};
            Query::Expression arg;arg.term={true,var(0)};
            Query::Expression having;having.op=Query::Expression::Op::Bound;having.args.push_back(arg);
            q.having.push_back(having);
        }
        if(c.mode==SelectExpression){
            Query::SelectExpression copy;copy.alias="copy";copy.expression.term={true,var(0)};
            q.select_expressions.push_back(copy);q.projection.back()="copy";
        }
        if(c.mode==Ask){q.form=Query::Form::Ask;q.projection.clear();}
        if(c.mode==Construct||c.mode==ConstructUnboundTemplate){
            // The internal CONSTRUCT projection contains every distinct template variable,
            // in template traversal order, just as the production syntax parser does.
            const bool unbound=c.mode==ConstructUnboundTemplate;
            const std::string object=unbound?"unbound_template":var(1);
            std::string request="CONSTRUCT { ?"+var(0)+" "+term("p",0)+" ?"+object+" . } WHERE { ";
            for(unsigned i=0;i<c.k;++i)
                request+="?"+var(i)+" "+term("p",i)+" ?"+var(i+1)+" . ";
            request+="}";
            std::istringstream parsed_request(request);
            Query parsed=triplebit::parse_query(parsed_request);
            need(parsed.form==Query::Form::Construct&&parsed.construct_template.size()==1,"fixed parsed CONSTRUCT template");
            const auto& template_pattern=parsed.construct_template.front();
            need(template_pattern.subject.variable&&template_pattern.subject.text==var(0)&&
                 !template_pattern.predicate.variable&&template_pattern.predicate.text==term("p",0)&&
                 template_pattern.object.variable&&template_pattern.object.text==object,
                 "exact parsed template terms");
            const auto same_term=[](const Query::Term& a,const Query::Term& b){
                return a.variable==b.variable&&a.text==b.text;
            };
            const auto same_pattern=[&](const Query::Pattern& a,const Query::Pattern& b){
                return same_term(a.subject,b.subject)&&same_term(a.predicate,b.predicate)&&same_term(a.object,b.object);
            };
            if(unbound){
                need(parsed.projection==std::vector<std::string>{var(0),object}&&parsed.patterns.empty()&&
                     parsed.group&&parsed.group->steps.size()==c.k,"valid parsed unbound template projection and WHERE group");
                for(unsigned i=0;i<c.k;++i){
                    const auto& step=parsed.group->steps[i];
                    need(step.kind==Query::Step::Kind::Triple&&!step.has_path()&&same_pattern(step.pattern,q.patterns[i]),
                         "unchanged parsed negative WHERE pattern");
                }
                q=std::move(parsed);
            }else{
                q.form=Query::Form::Construct;
                q.construct_template={q.patterns.front()};
                q.projection.clear();
                for(const auto& pattern:q.construct_template)
                    for(const auto* term:{&pattern.subject,&pattern.predicate,&pattern.object})
                        if(term->variable&&std::find(q.projection.begin(),q.projection.end(),term->text)==q.projection.end())
                            q.projection.push_back(term->text);
                need(q.projection==std::vector<std::string>{var(0),var(1)}&&q.projection==parsed.projection&&
                     !parsed.group&&parsed.patterns.size()==c.k&&same_pattern(parsed.construct_template.front(),q.construct_template.front()),
                     "derived template projection agrees with real parsed CONSTRUCT");
                for(unsigned i=0;i<c.k;++i)
                    need(same_pattern(parsed.patterns[i],q.patterns[i]),"unchanged parsed positive WHERE pattern");
            }
        }
        if(c.mode==Describe){q={};q.form=Query::Form::Describe;q.describe_iris={endpoint(0,0)};}
    }
};
void run(const Case& c){
    Fixture f(c);
    std::istringstream input(f.data);
    Store store=c.mode==NoStats?Store::build(input):Store::seed_score_focus_build(input,c.mode==PartialStats);
    need(store.size()==f.edges,"exact fixture unique resident triple count");
    Rows rows;
    auto emit=[&](const Store::Row& row){append(rows,row);};
    std::string status="ok";
    std::stop_source stop;
    triplebit::seed_score_focus_reset();
    if(c.mode==PreCancel)stop.request_stop();
    try{
        switch(c.mode){
          case Explain:(void)store.explain(f.q);break;
          case Profile:(void)store.profile(f.q,emit);break;
          case Forced:(void)store.profile_join(f.q,Store::JoinAlgorithm::Candidate,emit);break;
          case Ask:status=store.ask(f.q)?"ask1":"ask0";break;
          case Construct:case ConstructUnboundTemplate:store.construct(f.q,emit);break;
          case Describe:store.describe(f.q,emit);break;
          case DatasetDefault:{triplebit::Dataset d(store);d.select(f.q,emit);break;}
          case DatasetFrom:
          case DatasetNamed:{triplebit::Dataset d{Store{}};d.add_graph(term("graph",0),store);d.select(f.q,emit);break;}
          case OperatorDetails:{triplebit::Dataset d(store);(void)d.profile(f.q,emit,1,{},true);break;}
          case CallbackCancel:store.select_parallel(f.q,[&](const Store::Row& row){emit(row);stop.request_stop();},1,stop.get_token());break;
          case CallbackThrow:store.select_parallel(f.q,[&](const Store::Row& row){emit(row);throw std::runtime_error("ss callback throw");},1);break;
          default:store.select_parallel(f.q,emit,c.mode==Worker2?2:1,stop.get_token());break;
        }
    }catch(const std::runtime_error& e){
        std::string why=e.what();
        if((c.mode==PreCancel||c.mode==CallbackCancel)&&why=="query cancelled")status="cancel";
        else if(c.mode==CallbackThrow&&why=="ss callback throw")status="throw";
        else throw;
    }
    need(rows.size()<=32,"bounded focused callbacks");
    std::cout<<"SS_CASE\t"<<c.name<<'\t'<<status<<'\t'<<triplebit::seed_score_focus_result()<<'\t'<<rows.size()<<'\t'<<wire(rows)<<'\n';
}
}
int main(int argc,char**){
    try{
        need(argc==1,"zero runtime argv");
#if defined(TRIPLEBIT_EXPERIMENT_SEED_SCORE_ONLY) && TRIPLEBIT_EXPERIMENT_SEED_SCORE_ONLY
        std::cout<<"SS_START on\n";
#else
        std::cout<<"SS_START off\n";
#endif
        for(const auto& c:cases)run(c);
        std::cout<<"SS_TERMINAL "<<std::size(cases)<<'\n';
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
