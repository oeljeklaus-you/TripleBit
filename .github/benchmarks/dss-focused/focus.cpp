// DSS diagnostic-only fixed real-engine fixture; no files, timing or runtime argv.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include <openssl/evp.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <new>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <typeinfo>
#include <vector>
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_DSS_TEST_HOOK) || TRIPLEBIT_PRIVATE_MEMORY_DSS_TEST_HOOK != 1
#error private DSS source-only proposed focused harness
#endif
namespace dss_focus {
using triplebit::Id;
using triplebit::Pair;
using triplebit::Store;
using triplebit::experimental::MemorySession;
using Numeric=std::array<Id,3>;
using Lex=std::array<const char*,3>;
using Event=std::array<std::uint64_t,4>;
constexpr unsigned N=20480,B=1024;
constexpr const char* A="<urn:dss:anchor>";
constexpr const char* P="<urn:dss:target>";
constexpr const char* Q="<urn:dss:control>";
constexpr const char* L="\"tail literal\"";
#if defined(TRIPLEBIT_PRIVATE_MEMORY_DSS_SUFFIX_SPLICE) && TRIPLEBIT_PRIVATE_MEMORY_DSS_SUFFIX_SPLICE
constexpr bool on=true;
#else
constexpr bool on=false;
#endif
struct DigestSpec {
    std::uint64_t rows,slots,target_rows;
    const char *ids,*rdf,*so,*os;
};
struct Digest {
    std::uint64_t rows=0,slots=0,target_rows=0;
    std::string ids,rdf,so,os;
    bool matches(const DigestSpec& d) const {
        return rows==d.rows&&slots==d.slots&&target_rows==d.target_rows&&ids==d.ids&&rdf==d.rdf&&so==d.so&&os==d.os;
    }
    bool operator==(const Digest&)const=default;
};
struct Operation {bool insert;std::vector<Lex> triples;};
struct Case {
    unsigned id;const char *name,*kind,*route;
    std::vector<Operation> operations;std::uint64_t deleted,inserted;
    DigestSpec before,after;int so_first,os_first;
    std::vector<Event> off_trace,on_trace;
};
#include "CASES.hpp"
void need(bool b,const char* why){if(!b)throw std::runtime_error(why);}
struct Sha {
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> ctx{EVP_MD_CTX_new(),EVP_MD_CTX_free};
    Sha(){need(ctx&&EVP_DigestInit_ex(ctx.get(),EVP_sha256(),nullptr)==1,"digest init");}
    void bytes(const void* p,std::size_t n){if(n)need(EVP_DigestUpdate(ctx.get(),p,n)==1,"digest update");}
    void word(std::uint64_t x,unsigned n){need(n<=8,"digest word width");std::array<unsigned char,8> b{};for(unsigned i=0;i<n;++i)b[i]=static_cast<unsigned char>(x>>(8*i));bytes(b.data(),n);}
    void tag(std::string_view x){bytes(x.data(),x.size());word(0,1);}
    std::string finish(){std::array<unsigned char,32> d{};unsigned n=0;need(EVP_DigestFinal_ex(ctx.get(),d.data(),&n)==1&&n==d.size(),"digest finish");std::string s;constexpr char h[]="0123456789abcdef";for(auto x:d){s+=h[x>>4];s+=h[x&15];}return s;}
};
struct Checked {Digest digest;std::vector<Numeric> rows;};
thread_local std::array<Event,32> trace{};
thread_local std::size_t trace_size=0;
thread_local bool active=false, fault=false;
thread_local unsigned trigger=0;
thread_local std::stop_source* stopper=nullptr;
void reset(unsigned t=0,std::stop_source* stop=nullptr,bool f=false){trace_size=0;trigger=t;stopper=stop;fault=f;active=true;}
void end(){active=false;trigger=0;stopper=nullptr;fault=false;}
std::vector<Event> receipt(){return {trace.begin(),trace.begin()+trace_size};}
std::string event_wire(){std::string s;for(std::size_t i=0;i<trace_size;++i){if(i)s+=';';for(unsigned j=0;j<4;++j){if(j)s+=',';s+=std::to_string(trace[i][j]);}}return s.empty()?"-":s;}
std::string iri(unsigned i){std::array<char,64>b{};const auto n=std::snprintf(b.data(),b.size(),"<urn:dss:e%05u>",i);need(n>0&&static_cast<std::size_t>(n)<b.size(),"fixed IRI");return b.data();}
void add(std::string& out,std::string_view s,std::string_view p,std::string_view o){out+=s;out+=' ';out+=p;out+=' ';out+=o;out+=" .\n";}
std::string seed(std::string_view kind){
    std::string out;
    for(unsigned i=1;i<=N+128;++i){auto x=iri(i);add(out,x,A,x);}
    add(out,iri(N+128),A,L);add(out,iri(N+128),Q,iri(N+128));
    if(kind=="diag"||kind=="partial"||kind=="small"){
        unsigned n=kind=="partial"?N+1:kind=="small"?16383:N;
        for(unsigned i=1;i<=n;++i){auto x=iri(i);add(out,x,P,x);}
    }else if(kind=="shared"){
        for(unsigned i=1;i<=N;++i)add(out,iri(1),P,iri(i));
    }else if(kind=="dense"){
        for(unsigned i=1;i<=128;++i)for(unsigned j=1;j<=128;++j)add(out,iri(N-128+i),P,iri(N-128+j));
    }else throw std::runtime_error("unknown fixed graph kind");
    return out;
}
std::string request(const std::vector<Operation>& ops){
    std::string s;for(const auto& op:ops){if(!s.empty())s+=" ; ";s+=op.insert?"INSERT DATA { ":"DELETE DATA { ";
        for(const auto& r:op.triples)add(s,r[0],r[1],r[2]);s+=" }";}
    return s;
}
triplebit::Query query(const std::string& s){std::istringstream in(s);return triplebit::parse_query(in);}
}
namespace triplebit::detail {
void dss_focus_event(unsigned key,std::uint64_t a,std::uint64_t b,std::uint64_t c){
    using namespace dss_focus;if(!active)return;
    need(trace_size<trace.size(),"bounded DSS observer");
    trace[trace_size++]={key,a,b,c};
    if(key==trigger){
        if(fault)throw std::bad_alloc();
        if(stopper)stopper->request_stop();
    }
}
struct DssFocusedGraphAccess {
    using C=Graph::Direction;
    static std::vector<Pair> rows(const Graph& g,const C& d,bool os,std::uint64_t total){
        using namespace dss_focus;std::vector<Pair> out;out.reserve(static_cast<std::size_t>(total));
        need(d.blocks.size()==(total+B-1)/B,"exact block count");
        Pair prev{};bool first=true;
        for(std::size_t b=0;b<d.blocks.size();++b){
            const auto& block=d.blocks[b];const auto expected=std::min<std::uint64_t>(B,total-b*B);
            need(block.size==expected&&block.object_first==os&&expected&&block.restarts.size()==(expected-1)/8+1,"exact block header/restart count");
            std::size_t offset=0;
            for(std::size_t j=0;j<block.size;++j){
                if(j%8==0)need(block.restarts[j/8]==offset,"exact restart offset");
                const auto p=block.decode(offset);
                need(p.first&&p.second&&p.first<g.dictionary_view().size()&&p.second<g.dictionary_view().size()&&(first||prev<p),"exact strict decoded pair order");
                if(j==0)need(p.first==block.min_key,"exact minimum key");
                if(j+1==block.size)need(p.first==block.max_key,"exact maximum key");
                out.push_back(p);prev=p;first=false;
            }
            need(offset==block.bytes.size(),"exact complete block bytes");
        }
        need(out.size()==total,"exact count");
        // Independent simple header bounds versus real learned/plain index.
        std::size_t first_block=0,last_block=0;
        for(std::uint64_t id=0;id<=g.dictionary_view().size();++id){
            while(first_block<d.blocks.size()&&d.blocks[first_block].max_key<id)++first_block;
            while(last_block<d.blocks.size()&&d.blocks[last_block].min_key<=id)++last_block;
            need(d.chunk_range(static_cast<Id>(id))==std::pair{first_block,last_block},"exact chunk range");
        }
        return out;
    }
    static std::string block_hash(const C& d,bool os){
        using namespace dss_focus;Sha h;h.tag("DSS_BLOCK_V1");h.word(d.blocks.size(),8);
        for(const auto& b:d.blocks){h.word(b.size,8);h.word(b.min_key,4);h.word(b.max_key,4);h.word(os?128:0,1);
            h.word(b.restarts.size(),8);for(auto x:b.restarts)h.word(x,2);
            h.word(b.bytes.size(),8);h.bytes(b.bytes.data(),b.bytes.size());}
        return h.finish();
    }
    using Degrees=std::map<Id,std::map<Id,std::uint64_t>>;
    static void postings(const Graph::Postings& actual,const Degrees& expected){
        using namespace dss_focus;need(actual.size()==expected.size(),"exact posting endpoint count");
        for(const auto& [endpoint,wanted]:expected){
            const auto found=actual.find(endpoint);need(found!=actual.end(),"exact endpoint posting exists");
            const auto& post=found->second;need(post.size()==wanted.size(),"exact posting predicate count");
            Graph::Posting::Iterator it;std::uint64_t total=0;
            for(const auto& [p,n]:wanted){need(it.next(post)==p&&post.degree(p)==n,"exact posting predicate and degree");total+=n;}
            need(it.next(post)==0&&post.total==total,"exact posting terminal and total");
        }
    }
    static dss_focus::Checked inspect(const Graph& g){
        using namespace dss_focus;need(!g.on_disk()&&!g.has_dataset_blanks()&&g.canonical_terms_,"exact standalone eager canonical graph");
        Checked result;auto& d=result.digest;const auto& dict=g.dictionary_view();
        need(!dict.empty()&&dict.front().empty()&&dict.size()<=std::numeric_limits<Id>::max()&&g.ids_.size()+1==dict.size(),"reserved zero and exact dictionary size");
        Sha ids;ids.tag("DSS_IDS_V1");
        for(std::size_t i=1;i<dict.size();++i){need(g.lookup(dict[i])==i,"exact reverse dictionary map");ids.word(i,4);ids.word(dict[i].size(),8);ids.bytes(dict[i].data(),dict[i].size());}
        d.ids=ids.finish();d.slots=dict.size();
        const auto target=g.lookup(P);need(target==20612,"fixed target predicate ID");
        Degrees so_degrees,os_degrees;
        for(const auto& [p,b]:g.buckets_){
            auto so=rows(g,b.so,false,b.size),os=rows(g,b.os,true,b.size);
            std::vector<Pair> swapped;swapped.reserve(so.size());
            for(const auto& [s,o]:so){result.rows.push_back({s,p,o});swapped.emplace_back(o,s);++so_degrees[s][p];++os_degrees[o][p];}
            std::sort(swapped.begin(),swapped.end());need(swapped==os,"exact mirrored SO/OS pairs");
            if(p==target){d.target_rows=b.size;d.so=block_hash(b.so,false);d.os=block_hash(b.os,true);}
        }
        std::sort(result.rows.begin(),result.rows.end());
        need(std::adjacent_find(result.rows.begin(),result.rows.end())==result.rows.end()&&result.rows.size()==g.size(),"exact unique RDF rows/count");
        postings(g.outgoing_,so_degrees);postings(g.incoming_,os_degrees);
        Sha rdf;rdf.tag("DSS_ROWS_V1");for(const auto& row:result.rows)for(Id id:row)rdf.word(id,4);
        d.rdf=rdf.finish();d.rows=result.rows.size();need(d.target_rows&&d.so.size()==64&&d.os.size()==64,"target bucket exists");
        return result;
    }
    static void prefix(const Graph& a,const Graph& b,int so,int os){
        using namespace dss_focus;need(so>=0&&os>=0,"exact suffix prefix ranks");
        const auto& x=a.buckets_.at(a.lookup(P));const auto& y=b.buckets_.at(b.lookup(P));
        auto same=[](const auto& u,const auto& v,int n){need(static_cast<std::size_t>(n)<=u.blocks.size()&&static_cast<std::size_t>(n)<=v.blocks.size(),"exact retained prefix length");
            for(int i=0;i<n;++i){const auto& a=u.blocks[i];const auto& b=v.blocks[i];need(a.min_key==b.min_key&&a.max_key==b.max_key&&a.size==b.size&&a.object_first==b.object_first&&a.bytes==b.bytes&&a.restarts==b.restarts,"exact unchanged compressed prefix");}};
        same(x.so,y.so,so);same(x.os,y.os,os);
    }
};
}
namespace triplebit {
struct DssFocusedStoreAccess {static const detail::Graph& graph(const Store& s){return *s.graph_;}};
}
namespace dss_focus {
using triplebit::DssFocusedStoreAccess;
using triplebit::detail::DssFocusedGraphAccess;
Id exact_public_id(const triplebit::detail::Graph& g,std::string_view value){
    const auto id=g.lookup(value);need(id!=0&&g.term(id)==value,"exact public canonical lexical value");return id;
}
void public_full(const Store& store,const Checked& check){
    const auto& g=DssFocusedStoreAccess::graph(store);std::vector<Numeric> rows;
    store.select(query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }"),[&](const Store::Row& r){need(r.size()==3,"public row width");rows.push_back({exact_public_id(g,r[0]),exact_public_id(g,r[1]),exact_public_id(g,r[2])});});
    std::sort(rows.begin(),rows.end());need(rows==check.rows,"exact public RDF bag");
    std::size_t n=0;
    store.select(query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"),[&](const Store::Row& r){need(r.size()==1&&r[0]=="\""+std::to_string(check.digest.rows)+"\"^^<http://www.w3.org/2001/XMLSchema#integer>","exact public count");++n;});
    need(n==1,"one public count row");
}
void endpoint(const Store& store,const Checked& check,const Lex& t,bool profile){
    const auto& g=DssFocusedStoreAccess::graph(store);const auto s=g.lookup(t[0]),p=g.lookup(t[1]),o=g.lookup(t[2]);
    const Numeric numeric{s,p,o};const auto member=std::binary_search(check.rows.begin(),check.rows.end(),numeric);
    need(store.ask(query(std::string("ASK WHERE { ")+t[0]+" "+t[1]+" "+t[2]+" . }"))==member,"exact public ASK");
    for(unsigned dir=0;dir<2;++dir){
        std::vector<Pair> wanted,got;
        for(const auto& x:check.rows){if(!dir&&x[0]==s)wanted.emplace_back(x[1],x[2]);if(dir&&x[2]==o)wanted.emplace_back(x[0],x[1]);}
        const auto q=dir?query(std::string("SELECT ?s ?p WHERE { ?s ?p ")+t[2]+" . }"):query(std::string("SELECT ?p ?o WHERE { ")+t[0]+" ?p ?o . }");
        auto emit=[&](const Store::Row& r){need(r.size()==2,"public endpoint width");got.emplace_back(exact_public_id(g,r[0]),exact_public_id(g,r[1]));};
        if(profile)(void)store.profile(q,emit);else store.select(q,emit);
        std::sort(wanted.begin(),wanted.end());std::sort(got.begin(),got.end());need(got==wanted,"exact public endpoint bag");
    }
}
void print_digest(const Digest& d){std::cout<<' '<<d.rows<<' '<<d.slots<<' '<<d.target_rows<<' '<<d.ids<<' '<<d.rdf<<' '<<d.so<<' '<<d.os;}
void run_case(const Store& base,const Case& c){
    auto old=base;const auto* ptr=&DssFocusedStoreAccess::graph(base);
    const auto before=DssFocusedGraphAccess::inspect(*ptr);need(before.digest.matches(c.before),"exact before independent certificate");
    public_full(old,before);
    std::istringstream in(request(c.operations));reset();auto result=MemorySession::stage(base,in,{});end();
    need(result.changes.deleted==c.deleted&&result.changes.inserted==c.inserted,"exact typed stage receipt");
    const bool same=&DssFocusedStoreAccess::graph(result.store)==ptr;need(same==(c.deleted==0&&c.inserted==0),"exact no-op owner identity");
    const auto after=DssFocusedGraphAccess::inspect(DssFocusedStoreAccess::graph(result.store));
    need(after.digest.matches(c.after),"exact after independent certificate");public_full(result.store,after);
    if(on&&std::string_view(c.route).starts_with("suffix"))DssFocusedGraphAccess::prefix(*ptr,DssFocusedStoreAccess::graph(result.store),c.so_first,c.os_first);
    const auto retained=DssFocusedGraphAccess::inspect(DssFocusedStoreAccess::graph(old));need(retained.digest==before.digest&&retained.rows==before.rows&& &DssFocusedStoreAccess::graph(base)==ptr,"exact retained old pin");
    bool first=true;
    for(const auto& op:c.operations)for(const auto& r:op.triples){endpoint(result.store,after,r,first);endpoint(old,retained,r,false);first=false;}
    need(receipt()==(on?c.on_trace:c.off_trace),"exact route and mask receipt");
    std::cout<<"DSS_CASE "<<c.id<<' '<<c.name<<' '<<result.changes.deleted<<' '<<result.changes.inserted<<' '<<same;
    print_digest(before.digest);print_digest(after.digest);print_digest(retained.digest);
    std::cout<<' '<<event_wire()<<'\n';
}
void cancel_control(const Store& base,const Case& c,const char* name,unsigned event,bool fault=false,bool pre=false){
    const auto* ptr=&DssFocusedStoreAccess::graph(base);const auto before=DssFocusedGraphAccess::inspect(*ptr);need(before.digest.matches(c.before),"control seed exact");
    std::stop_source stop;if(pre)stop.request_stop();reset(event,&stop,fault);bool rejected=false;
    try{std::istringstream in(request(c.operations));(void)MemorySession::stage(base,in,stop.get_token());}
    catch(const std::bad_alloc&){need(fault,"unexpected allocation failure");rejected=true;}
    catch(const std::runtime_error& ex){need(!fault&&std::string_view(ex.what())=="query cancelled","exact typed cancel");rejected=true;}
    end();need(rejected,"cancel/fault must reject stage");
    auto expected=on?c.on_trace:c.off_trace;
    if(pre)expected.clear();else{const auto it=std::find_if(expected.begin(),expected.end(),[&](const Event& x){return x[0]==event;});need(it!=expected.end(),"fixed cancel checkpoint");expected.erase(it+1,expected.end());}
    need(receipt()==expected,"exact no replay cancellation trace");
    const auto retained=DssFocusedGraphAccess::inspect(DssFocusedStoreAccess::graph(base));need(retained.digest==before.digest&&retained.rows==before.rows&& &DssFocusedStoreAccess::graph(base)==ptr,"exact canceled old graph");
    public_full(base,retained);std::cout<<"DSS_CONTROL "<<name<<' '<<(fault?"synthetic_bad_alloc":"cancel");print_digest(retained.digest);std::cout<<' '<<event_wire()<<'\n';
}
enum class Rejection { Parser, Stage };
void rejected_control(const Store& base,const Case& c,const char* name,const char* req,Rejection kind,const char* message){
    const auto* ptr=&DssFocusedStoreAccess::graph(base);const auto before=DssFocusedGraphAccess::inspect(*ptr);need(before.digest.matches(c.before),"invalid seed exact");
    reset();bool rejected=false;
    try{std::istringstream in(req);(void)MemorySession::stage(base,in,{});}
    catch(const std::invalid_argument& ex){
        need(kind==Rejection::Stage&&typeid(ex)==typeid(std::invalid_argument)&&std::string_view(ex.what())==message,"exact stage rejection");rejected=true;
    }
    catch(const std::runtime_error& ex){
        need(kind==Rejection::Parser&&typeid(ex)==typeid(std::runtime_error)&&std::string_view(ex.what())==message,"exact parser rejection");rejected=true;
    }
    end();need(rejected&&receipt().empty(),"invalid update rejected before callback");
    const auto retained=DssFocusedGraphAccess::inspect(DssFocusedStoreAccess::graph(base));need(retained.digest==before.digest&&retained.rows==before.rows&& &DssFocusedStoreAccess::graph(base)==ptr,"invalid old graph unchanged");public_full(base,retained);
    std::cout<<"DSS_CONTROL "<<name<<" rejected";print_digest(retained.digest);std::cout<<" -\n";
}
void controls(const Store& base){
    const auto& c=cases.at(1); // exact aligned_delete_last, changed suffix.
    cancel_control(base,c,"pre_cancel",0,false,true);
    cancel_control(base,c,"callback_cancel",19);
    cancel_control(base,c,"plan_cancel",on?8:19);
    cancel_control(base,c,"after_so_cancel",on?15:19);
    cancel_control(base,c,"after_install_cancel",on?17:19);
    cancel_control(base,c,"after_rebuild_cancel",18);
    cancel_control(base,c,"synthetic_alloc",on?15:19,true);
    rejected_control(base,c,"malformed","DELETE DATA { <urn:dss:e00001> <urn:dss:target> ",Rejection::Parser,"line 1: expected a term");
    rejected_control(base,c,"where","DELETE WHERE { ?s ?p ?o }",Rejection::Stage,"memory session supports only default graph INSERT DATA and DELETE DATA");
    rejected_control(base,c,"variable","DELETE DATA { ?s <urn:dss:target> <urn:dss:e00001> . }",Rejection::Parser,"line 1: DATA blocks require ground triple terms");
    rejected_control(base,c,"named","DELETE DATA { GRAPH <urn:dss:named> { <urn:dss:e00001> <urn:dss:target> <urn:dss:e00001> . } }",Rejection::Stage,"memory session supports only default graph INSERT DATA and DELETE DATA");
    rejected_control(base,c,"blank_delete","DELETE DATA { _:b <urn:dss:target> <urn:dss:e00001> . }",Rejection::Parser,"line 1: blank node not allowed here");
}
}
int main(int argc,char**){
    using namespace dss_focus;
    try{
        need(argc==1,"zero argv");
        std::cout<<"DSS_START "<<(on?"on":"off")<<'\n';
        for(const std::string_view kind:{"diag","partial","small","shared","dense"}){
            std::istringstream in(seed(kind));const Store base=Store::build(in);
            for(const auto& c:cases)if(kind==c.kind)run_case(base,c);
            if(kind=="diag")controls(base);
        }
        std::cout<<"DSS_TERMINAL 27 12\n";return 0;
    }catch(const std::exception& ex){std::cerr<<ex.what()<<'\n';return 1;}
}
