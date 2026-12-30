#include <triplebit.hpp>
#include "rdf/rdf_value.hpp"

#include <algorithm>
#include <array>
#include <filesystem>
#include <iostream>
#include <memory_resource>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>
#include <unistd.h>

namespace {
using Rows=std::vector<std::vector<std::string>>;
using triplebit::detail::RdfKind;
using triplebit::detail::order_terms;
using triplebit::detail::rdf_value;
using triplebit::detail::unescape;

void require(bool yes,const char* why) {
    if(!yes) throw std::runtime_error(why);
}
int sign(int n) { return (n>0)-(n<0); }
struct Counts {
    std::size_t alloc=0,free=0,in=0,out=0,live=0,peak=0;
};
class CountResource final:public std::pmr::memory_resource {
public:
    Counts count;
private:
    void* do_allocate(std::size_t bytes,std::size_t alignment) override {
        void* p=std::pmr::new_delete_resource()->allocate(bytes,alignment);
        ++count.alloc; count.in+=bytes; count.live+=bytes;
        count.peak=std::max(count.peak,count.live);
        return p;
    }
    void do_deallocate(void* p,std::size_t bytes,std::size_t alignment) override {
        require(bytes<=count.live,"invalid allocation accounting");
        ++count.free;count.out+=bytes;count.live-=bytes;
        std::pmr::new_delete_resource()->deallocate(p,bytes,alignment);
    }
    bool do_is_equal(const std::pmr::memory_resource& r)const noexcept override {return this==&r;}
};
bool balanced(const Counts& c){return c.alloc==c.free&&c.in==c.out&&c.live==0;}
bool same(const Counts&a,const Counts&b){return a.alloc==b.alloc&&a.free==b.free&&a.in==b.in&&a.out==b.out;}
std::string rdf_quote(std::string_view v){return "\""+std::string(v)+"\"";}
std::string typed(std::string_view v,std::string_view t){return rdf_quote(v)+"^^<http://www.w3.org/2001/XMLSchema#"+std::string(t)+">";}

void direct(){
    const std::string prefix(139,'x');
    const std::vector<std::string> lexical={
        "", "a", "aa", "z", prefix, prefix+"a",prefix+"z",
        std::string("a\0b",3),std::string("\xff\x80",2),std::string("\xc3\xa9",2),
        "\t","\n","\r",R"(\t)",R"(\n)",R"(\r)",R"(\b)",R"(\f)",
        R"(\u0000)",R"(\u0061)",R"(\uD800)",R"(\U00110000)",R"(\U0001F600)",
        R"(\u00ZZ)",R"(\U123)",R"(\q)",R"(\")",R"(\\)",prefix+R"(\u0061)",
        prefix+R"(\n)",prefix+R"(\q)"};
    std::vector<std::string> terms;
    for(const auto& l:lexical){terms.push_back(rdf_quote(l));terms.push_back(typed(l,"string"));}
    std::size_t pairs=0,plain=0,fallback=0;
    Counts reference_total{},actual_total{};
    for(const auto&a:terms)for(const auto&b:terms){
        const auto va=rdf_value(a),vb=rdf_value(b);
        require(va.kind==RdfKind::String&&vb.kind==RdfKind::String,"exact String rank admission");
        CountResource reference,actual;
        // Materialize both simultaneously as the baseline expression does.
        const int expected=sign(unescape(va.lexical,&reference).compare(unescape(vb.lexical,&reference)));
        const int observed=sign(order_terms(a,b,&actual));
        require(expected==observed&&balanced(reference.count)&&balanced(actual.count),"pair sign and exact balanced PMR lifetime");
        const bool no_slash=va.lexical.find('\\')==std::string_view::npos&&vb.lexical.find('\\')==std::string_view::npos;
        ++pairs;
        if(no_slash){
            ++plain;
#ifdef TRIPLEBIT_EXPERIMENTAL_RSBV
            require(actual.count.alloc==0&&actual.count.in==0,"plain comparison borrows both keys");
#else
            require(same(reference.count,actual.count),"OFF reference allocation equivalence");
#endif
        } else {
            ++fallback;
            require(same(reference.count,actual.count),"escaped/mixed allocation count and bytes unchanged");
        }
        reference_total.alloc+=reference.count.alloc;reference_total.in+=reference.count.in;
        actual_total.alloc+=actual.count.alloc;actual_total.in+=actual.count.in;
    }
    CountResource c;
    require(sign(order_terms(rdf_quote("a"),rdf_quote("b"),&c))==-1,"plain order");
    require(order_terms(rdf_quote("a"),typed(R"(\u0061)","string"),&c)==0,"escaped typed equality");
    require(sign(order_terms(rdf_quote(std::string("a\0b",3)),rdf_quote("a"),&c))==1,"embedded NUL byte order");
    require(order_terms(rdf_quote(std::string("\xc3\xa9",2)),rdf_quote(R"(\u00e9)"),&c)==0,"UTF8 scalar exact");
    require(order_terms(rdf_quote(""),rdf_quote(R"(\u0000)"),&c)<0,"embedded zero not terminator");
    require(unescape(R"(\uD800)",&c)==R"(\uD800)"&&unescape(R"(\q)",&c)=="q","invalid/unknown original unescape semantics");
    const std::vector<std::string> ranks={"bad","_:a","<urn:a>",typed("1","integer"),typed("true","boolean"),rdf_quote("a"),rdf_quote("a")+"@en"};
    for(std::size_t i=0;i<ranks.size();++i)for(std::size_t j=0;j<ranks.size();++j)
        require(sign(order_terms(ranks[i],ranks[j],&c))==((i>j)-(i<j)),"unchanged distinct rank order");
    require(order_terms(typed("NaN","double"),typed("1","decimal"),&c)<0,"NaN rank");
    require(order_terms(typed("9007199254740992","integer"),typed("9007199254740993","integer"),&c)<0,"exact adjacent integers");
    require(order_terms(typed("2025-01-01","date"),typed("2026-01-01","date"),&c)<0,"date control");
    require(rdf_value(rdf_quote("bad")+"invalid").kind==RdfKind::Invalid,"malformed typed rejection");
    require(rdf_value(typed("bad","integer")).kind==RdfKind::Other,"malformed numeric is Other");
    require(balanced(c.count),"all direct controls balanced");
    // Guaranteed long plain allocation witness independent of SSO.
    CountResource long_pair;
    require(order_terms(rdf_quote(prefix+"a"),rdf_quote(prefix+"b"),&long_pair)<0&&balanced(long_pair.count),"long witness");
#ifdef TRIPLEBIT_EXPERIMENTAL_RSBV
    require(long_pair.count.alloc==0,"ON long witness removed PMR requests");
#else
    require(long_pair.count.alloc>=2&&long_pair.count.in>=282,"OFF long witness actually allocates");
#endif
    require(pairs==3844&&plain==676&&fallback==3168,"fixed 31 lexical entries paired with both String forms");
#ifdef TRIPLEBIT_EXPERIMENTAL_RSBV
    require(actual_total.alloc<reference_total.alloc&&actual_total.in<reference_total.in,"actual aggregate PMR requests reduced");
#else
    require(actual_total.alloc==reference_total.alloc&&actual_total.in==reference_total.in,"actual OFF aggregate requests equal");
#endif
    std::cout<<"RSBV-DIRECT pairs="<<pairs<<" plain="<<plain<<" fallback="<<fallback
             <<" reference_alloc="<<reference_total.alloc<<" reference_bytes="<<reference_total.in
             <<" actual_alloc="<<actual_total.alloc<<" actual_bytes="<<actual_total.in
             <<" long_alloc="<<long_pair.count.alloc<<" long_bytes="<<long_pair.count.in<<"\n";
}
triplebit::Query parse(const std::string&q){std::istringstream in(q);return triplebit::parse_query(in);}
Rows ordered(const triplebit::Store&s,const std::string&q){
    Rows rows;s.select(parse(q),[&](const auto&r){rows.emplace_back(r.begin(),r.end());});return rows;
}
void query(){
    const auto path=std::filesystem::temp_directory_path()/("triplebit-rsbv-"+std::to_string(::getpid()));
    require(std::filesystem::create_directory(path),"fresh temp directory");
    struct Cleanup {std::filesystem::path path;~Cleanup(){std::error_code e;std::filesystem::remove_all(path,e);}} cleanup{path};
    const auto snap=path/"rsbv.tb";
    const std::string prefix(139,'x');
    constexpr int n=4096;
    std::ostringstream data;
    Rows expected;
    for(int i=n-1;i>=0;--i){
        const auto subject="<urn:item:"+std::to_string(i)+">";
        const auto key=rdf_quote(prefix+std::to_string(10000+i));
        data<<subject<<" <urn:key> "<<key<<" .\n";
    }
    for(int i=0;i<n;++i)expected.push_back({"<urn:item:"+std::to_string(i)+">"});
    std::istringstream input(data.str());
    const auto eager=triplebit::Store::build(input);
    eager.save(snap);
    const auto disk=triplebit::Store::open_disk(snap,256*1024);
    const std::string sort="SELECT ?s { ?s <urn:key> ?k } ORDER BY ?k";
    require(ordered(eager,sort)==expected,"eager plain hidden sort oracle");
    Rows actual;const auto profile=disk.profile(parse(sort),[&](const auto&r){actual.emplace_back(r.begin(),r.end());});
    require(actual==expected&&profile.algebra.sort_spill_runs>1&&profile.algebra.peak_workspace_bytes<=256*1024,"disk forced plain spill oracle and bounded workspace");
    auto reversed=expected;std::reverse(reversed.begin(),reversed.end());
    for(const auto* s:{&eager,&disk}){
        require(ordered(*s,"SELECT ?s { ?s <urn:key> ?k } ORDER BY DESC(?k)")==reversed,"descending order");
        require(ordered(*s,sort+" LIMIT 5 OFFSET 7")==Rows(expected.begin()+7,expected.begin()+12),"pagination after sort");
        require(ordered(*s,"SELECT DISTINCT ?s { ?s <urn:key> ?k VALUES ?dup { 1 1 } } ORDER BY ?k LIMIT 5 OFFSET 7")==Rows(expected.begin()+7,expected.begin()+12),"distinct hidden sort");
        require(ordered(*s,"SELECT (MIN(?k) AS ?lo) (MAX(?k) AS ?hi) { ?s <urn:key> ?k }")==Rows{{rdf_quote(prefix+"10000"),rdf_quote(prefix+"14095")}},"exact lexical extrema");
        const std::string ties="SELECT ?id { VALUES (?id ?a ?b) { (<urn:c> \"a\" \"x\") (<urn:b> \"a\" \"x\") (<urn:a> \"a\" \"z\") (<urn:u> UNDEF \"a\") } }";
        require(ordered(*s,ties+" ORDER BY ?a DESC(?b)")==Rows{{"<urn:u>"},{"<urn:a>"},{"<urn:c>"},{"<urn:b>"}},"unbound, descending second key, stable tie ordinal");
    }
    std::stop_source stop;stop.request_stop();std::size_t emitted=0;bool canceled=false;
    try{disk.profile(parse(sort),[&](const auto&){++emitted;},1,stop.get_token());}catch(const std::runtime_error&){canceled=true;}
    require(canceled&&emitted==0,"pre-requested cancellation emits no sorted output");
    require(ordered(disk,sort)==expected,"disk replay after cancellation");
    std::cout<<"RSBV-QUERY rows="<<n<<" spill_runs="<<profile.algebra.sort_spill_runs<<" workspace="<<profile.algebra.peak_workspace_bytes<<"\n";
}
}
int main(){try{direct();query();return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
