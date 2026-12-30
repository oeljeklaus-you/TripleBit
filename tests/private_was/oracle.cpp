// Pure diagnostic harness on actual immutable TripleBit postings; no product mutation or timing.
// Test-only monotone continuation, exact source replay counts and original Cursor verification.
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include <filesystem>
#include <fstream>
#include <random>
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <iostream>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <vector>
#include <utility>
namespace triplebit::detail {
struct SwarDecodeTestAccess {
    using P=Graph::Posting;
    struct State {std::size_t byte=0,rank=0; std::uint64_t group=0; Id previous=0;};
    static_assert(sizeof(State)<=32);
    struct Work {std::uint64_t waw=0,cmp=0;};
    static void need(bool x,const char* s){if(!x)throw std::runtime_error(s);}
    static void cancel(std::stop_token t){if(t.stop_requested())throw std::runtime_error("diagnostic cancelled");}
    static Id degree_counted(const P& p,Id id,Work& w){
        if(p.bits.empty()){
            std::size_t a=0,b=p.entries.size();
            while(a<b){auto m=a+(b-a)/2;++w.cmp;if(p.entries[m].first<id)a=m+1;else b=m;}
            return a<p.entries.size()&&p.entries[a].first==id?p.entries[a].second:0;
        }
        const auto target=std::uint64_t{id}/7U;const auto bit=id%7U;
        if(target<p.first_group)return 0;
        auto group=p.first_group;std::size_t rank=0;
        for(const unsigned code:p.bits){
            ++w.waw;
            if(code<0x80U){if(target==group){const auto mask=1U<<bit;return code&mask?p.counts.at(rank+std::popcount(code&(mask-1))):0;}
                rank+=std::popcount(code);++group;}
            else {const auto run=code&0x3fU;const bool set=code&0x40U;
                if(target<group+run)return set?p.counts.at(rank+(target-group)*7+bit):0;
                if(set)rank+=run*7;group+=run;}
        }
        return 0;
    }
    static Id monotone(const P& p,Id id,State& s,Work& work,std::stop_token stop={}){
        cancel(stop);
        need(!p.bits.empty()&&id>s.previous,"strict ascending positive predicates");
        s.previous=id;const auto target=std::uint64_t{id}/7U;const auto bit=id%7U;
        if(target<s.group)return 0;
        while(s.byte<p.bits.size()){
            cancel(stop);const unsigned code=p.bits[s.byte];++work.waw;
            if(code<0x80U){
                if(target==s.group){const unsigned mask=1U<<bit;return code&mask?p.counts.at(s.rank+std::popcount(code&(mask-1))):0;}
                s.rank+=std::popcount(code);++s.group;
            } else {
                const unsigned run=code&0x3fU;const bool set=code&0x40U;
                need(run!=0,"valid WAH run");
                if(target<s.group+run)return set?p.counts.at(s.rank+(target-s.group)*7+bit):0;
                if(set)s.rank+=run*7;s.group+=run;
            }
            ++s.byte;
        }
        return 0;
    }
    static bool admit(const P& candidate,const P& other){return candidate.size()>=32&&other.bits.size()>=256;}
    static std::vector<Id> scan(Graph& g,Id s,Id p,Id o){
        Graph::Cursor c;c.reset(g,{s,p,o});Triple t{};std::vector<Id> result;
        while(c.next(t)){need(t[0]==s&&t[2]==o&&(!p||t[1]==p),"exact original pair cursor");result.push_back(t[1]);}
        return result;
    }
    static void run(Graph& g,Id s,Id o,const std::vector<Id>& oracle,
                    const std::string& name,std::size_t candidate_count,bool reverse,bool expect_admit){
        const auto* subjects=g.posting(g.outgoing_,s);const auto* objects=g.posting(g.incoming_,o);
        need(subjects&&objects,"actual both endpoint postings");
        const bool candidate_so=subjects->size()<=objects->size();
        need(candidate_so!=reverse,"actual chosen orientation");
        const auto& small=candidate_so?*subjects:*objects;const auto& other=candidate_so?*objects:*subjects;
        need(small.size()==candidate_count&&admit(small,other)==expect_admit,"actual admission and candidate size");
        P::Iterator iterator;State st{0,0,other.first_group,0};Work baseline{},sweep{};
        std::vector<Id> selected,baseline_buckets;
        std::uint64_t so_chunks=0,os_chunks=0;
        Id previous=0;std::size_t rank=0;std::uint64_t matches=0;
        for(Id predicate=iterator.next(small);predicate;predicate=iterator.next(small),++rank){
            need(predicate>previous,"actual monotone iterator IDs");previous=predicate;
            const auto exact=other.degree(predicate);const auto counted=degree_counted(other,predicate,baseline);
            need(exact==counted,"baseline degree source replay equals actual native degree");
            const auto got=expect_admit?monotone(other,predicate,st,sweep):degree_counted(other,predicate,sweep);
            need(got==exact,"diagnostic candidate exact other degree");
            if(!exact)continue;
            ++matches;baseline_buckets.push_back(predicate);
            const auto counted_small=degree_counted(small,predicate,baseline);
            const auto repeated_other=degree_counted(other,predicate,baseline);
            need(counted_small==small.degree(predicate)&&repeated_other==exact,"actual baseline orientation degrees");
            const auto direct=small.bits.empty()?small.entries.at(rank).second:small.counts.at(rank);
            need(direct==counted_small,"exact candidate iterator rank degree");
            const auto small_candidate=expect_admit?direct:degree_counted(small,predicate,sweep);
            const auto other_candidate=expect_admit?got:degree_counted(other,predicate,sweep);
            const auto baseline_rev=candidate_so?repeated_other<counted_small:counted_small<repeated_other;
            const auto candidate_rev=candidate_so?other_candidate<small_candidate:small_candidate<other_candidate;
            need(baseline_rev==candidate_rev,"identical exact orientation incl tie");
            Graph::Cursor plan;plan.reset(g,{s,predicate,o});const auto info=std::move(plan).describe();
            need(candidate_rev?(info.so_chunks==0&&info.os_chunks>0):(info.os_chunks==0&&info.so_chunks>0),"actual fixed pair cursor orientation");
            so_chunks+=info.so_chunks;os_chunks+=info.os_chunks;
            auto rows=scan(g,s,predicate,o);need(rows.size()<=1,"RDF set exact pair");selected.insert(selected.end(),rows.begin(),rows.end());
        }
        need(rank==small.size()&&matches==baseline_buckets.size(),"actual full predicate iteration");
        Graph::Cursor all;all.reset(g,{s,0,o});const auto desc=std::move(all).describe();
        need(desc.so_chunks==so_chunks&&desc.os_chunks==os_chunks,"actual wildcard orientation totals");
        need(scan(g,s,0,o)==oracle&&selected==oracle,"actual wildcard and candidate exact sorted RDF predicate bag");
        QueryProfile::Scan stats;Graph::Cursor integrated;integrated.reset(g,{s,0,o},false,&stats);
        std::vector<Id> actual;Triple t{};while(integrated.next(t)){need(t[0]==s&&t[2]==o,"actual integrated pair");actual.push_back(t[1]);}
        need(actual==oracle&&stats.rows==oracle.size()&&stats.opens==1,"actual product cursor exact result and profile");
        std::uint64_t product_visits=0;
#if defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP) && defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS)
        need(integrated.wah_sweep_.active==expect_admit,"actual product gate");
        need(integrated.wah_sweep_.candidate_rank==(expect_admit?small.size():0),"actual product candidate rank");
        product_visits=integrated.wah_sweep_.visits;
        need(product_visits==(expect_admit?sweep.waw:0),"actual product WAH visits match exact independent replay");
        integrated.reset(g,{s,previous,o});
        need(!integrated.wah_sweep_.active&&integrated.wah_sweep_.visits==0&&integrated.wah_sweep_.candidate_rank==0,"fixed predicate reset clears continuation");
        integrated.reset(g,{s,0,o});
        need(integrated.wah_sweep_.active==expect_admit&&integrated.wah_sweep_.visits==0,"same graph reset cannot reuse state");
        std::vector<Id> repeated;while(integrated.next(t))repeated.push_back(t[1]);
        need(repeated==oracle&&integrated.wah_sweep_.visits==product_visits,"actual second cursor traversal and exact repeat work");
#endif
        std::cout<<"WAS_PRODUCT "<<name<<' '<<reverse<<' '<<expect_admit<<' '<<product_visits<<' '<<stats.rows<<' '<<stats.chunks<<' '<<stats.decoded_bytes<<' '<<sizeof(Graph::Cursor)<<'\n';
        if(expect_admit){
            need(sweep.waw<=other.bits.size()+small.size()&&sweep.cmp==0,"bounded monotone code work");
            need(sweep.waw<=baseline.waw,"no additional replay code visits");
            std::stop_source stop;stop.request_stop();State untouched{0,0,other.first_group,0};Work cancelled{};
            bool caught=false;try{(void)monotone(other,previous,untouched,cancelled,stop.get_token());}catch(const std::runtime_error& e){caught=std::string(e.what())=="diagnostic cancelled";}
            need(caught&&cancelled.waw==0&&untouched.previous==0,"exact pre-cancel no partial state");
            State partial{0,0,other.first_group,0};Work partial_work{};P::Iterator it;
            auto first=it.next(small);auto second=it.next(small);
            std::stop_source later;(void)monotone(other,first,partial,partial_work,later.get_token());auto prev=partial.previous;later.request_stop();
            caught=false;try{(void)monotone(other,second,partial,partial_work,later.get_token());}catch(const std::runtime_error& e){caught=std::string(e.what())=="diagnostic cancelled";}
            need(caught&&partial.previous==prev,"between-probe cancellation no extra work");
        }else need(baseline.waw==sweep.waw&&baseline.cmp==sweep.cmp,"exact fallback identical work");
        std::cout<<"WAS_DIAGNOSTIC "<<name<<' '<<reverse<<' '<<expect_admit<<' '<<small.size()<<' '<<other.size()<<' '<<other.bits.size()<<' '<<matches<<' '<<oracle.size()<<' '<<so_chunks<<' '<<os_chunks<<' '<<baseline.waw<<' '<<baseline.cmp<<' '<<sweep.waw<<' '<<sweep.cmp<<' '<<sizeof(State)<<'\n';
    }
    static void reset_cross_pair(Graph& g,Id s,Id o,Id s2,Id o2,const std::vector<Id>& first,const std::vector<Id>& second,bool reverse){
        Graph::Cursor cursor;Triple t{};std::vector<Id> rows;std::uint64_t late=0,early=0;
        cursor.reset(g,{s,0,o});
        while(cursor.next(t)){need(t[0]==s&&t[2]==o,"first actual pair");rows.push_back(t[1]);}
        need(rows==first,"first exhausted late exact output");
#if defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP) && defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS)
        need(cursor.wah_sweep_.active&&((cursor.candidates==cursor.subjects)!=reverse),"first admitted candidate direction");
        late=cursor.wah_sweep_.visits;need(late>0,"actual late visits");
#endif
        rows.clear();cursor.reset(g,{s2,0,o2});
#if defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP) && defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS)
        need(cursor.wah_sweep_.active&&cursor.wah_sweep_.visits==0&&cursor.wah_sweep_.candidate_rank==0&&cursor.wah_sweep_.previous==0&&cursor.wah_sweep_.byte==0&&cursor.wah_sweep_.rank==0&&((cursor.candidates==cursor.subjects)==reverse),"actual different pair fresh seek and opposite direction");
#endif
        while(cursor.next(t)){need(t[0]==s2&&t[2]==o2,"second actual pair");rows.push_back(t[1]);}
        need(rows==second,"same real Cursor reset early exact output");
#if defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP) && defined(TRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS)
        early=cursor.wah_sweep_.visits;need(early>0&&early<late,"fresh early work after late");
#endif
        std::cout<<"WAS_CROSS_RESET "<<reverse<<' '<<first.size()<<' '<<second.size()<<' '<<late<<' '<<early<<'\n';
    }
    static void sorted_sparse_control(){
        P p;for(Id i=1;i<=64;++i)p.entries.emplace_back(1U+1000000U*i,i);
        p.seal();need(p.bits.empty(),"wide sparse vector fallback");
        P c;for(Id i=1;i<=32;++i)c.entries.emplace_back(1U+1000000U*i,i);
        c.seal();need(!admit(c,p),"sorted vector no admission");
        for(Id i=1;i<=64;++i){
            Work w{};need(p.degree(1U+1000000U*i)==i&&degree_counted(p,1U+1000000U*i,w)==i,"exact vector positive");
            Work n{};need(p.degree(2U+1000000U*i)==0&&degree_counted(p,2U+1000000U*i,n)==0,"exact vector negative");
        }
        std::cout<<"WAS_SORTED_SPARSE PASS 128 exact vector cases\n";
    }
};
}
namespace {
using namespace triplebit;using namespace triplebit::detail;
using Friend=SwarDecodeTestAccess;
std::string token(char kind,unsigned x){return "<urn:was:"+std::string(1,kind)+std::to_string(x)+">";}
void one(std::size_t n,unsigned shape,bool reverse){
    constexpr unsigned universe=8192;
    const auto subject=token('s',0),object=token('o',0),seed=token('d',0);
    std::ostringstream stream;auto emit=[&](const std::string&a,const std::string&b,const std::string&c){stream<<a<<' '<<b<<' '<<c<<" .\n";};
    // Stable consecutive predicate IDs independent of actual endpoint graph.
    for(unsigned i=0;i<universe;++i)emit(seed,token('p',i),seed);
    std::set<unsigned> small,other;
    if(shape==3){for(unsigned i=0;i<2;++i)small.insert(i);for(unsigned i=0;i<7;++i)other.insert(i);}
    else if(shape==4){for(unsigned i=0;i<n;++i)small.insert(i);for(unsigned i=0;i<4096;++i)other.insert(i);}
    else if(shape==6){for(unsigned i=0;i<n;++i)small.insert(i);for(unsigned i=0;i<2048;++i)other.insert(4097+2*i);}
    else{
        for(unsigned i=0;i<4096;++i)other.insert(2*i+1);
        for(unsigned i=0;i<n;++i){
            if(shape==0)small.insert(2*i+1); // positive membership, mixed real pair
            else if(shape==1)small.insert(2*i); // negative membership
            else if(shape==2)small.insert(i); // mixed membership
            else if(shape==5)small.insert(8191-2*i); // positive late
            else throw std::runtime_error("unknown fixture");
        }
    }
    const auto& S=reverse?other:small;const auto& O=reverse?small:other;
    std::vector<unsigned> true_ids;
    for(unsigned p:S){for(unsigned j=0;j<1+p%4;++j)emit(subject,token('p',p),token('a',j));}
    for(unsigned p:O){for(unsigned j=0;j<1+p%5;++j)emit(token('b',j),token('p',p),object);}
    for(unsigned p:S)if(O.contains(p)&&p%3==0){emit(subject,token('p',p),object);emit(subject,token('p',p),object);true_ids.push_back(p);}
    const auto s2=token('s',1),o2=token('o',1);
    std::vector<unsigned> second_ids;
    if(shape==5){
        // Opposite smaller posting, early predicates in the exact same graph.
        for(unsigned i=0;i<4096;++i){
            const auto p=2*i+1;
            if(!reverse)emit(s2,token('p',p),token('e',0));
            else emit(token('f',0),token('p',p),o2);
        }
        for(unsigned i=0;i<32;++i){
            const auto p=2*i+1;
            if(!reverse)emit(token('f',0),token('p',p),o2);
            else emit(s2,token('p',p),token('e',0));
            if(p%3==0){emit(s2,token('p',p),o2);second_ids.push_back(p);}
        }
    }
    std::istringstream in(stream.str());auto g=Graph::build(in);std::vector<Id> expected;
    for(auto p:true_ids){auto id=g.lookup(token('p',p));Friend::need(id!=0,"known expected predicate");expected.push_back(id);}
    std::sort(expected.begin(),expected.end());
    Friend::run(g,g.lookup(subject),g.lookup(object),expected,std::to_string(n)+":"+std::to_string(shape),n,reverse,shape!=3&&shape!=4);
    if(shape==5){
        std::vector<Id> second;for(const auto p:second_ids)second.push_back(g.lookup(token('p',p)));std::sort(second.begin(),second.end());
        Friend::reset_cross_pair(g,g.lookup(subject),g.lookup(object),g.lookup(s2),g.lookup(o2),expected,second,reverse);
    }
    if(n==32&&shape==0&&!reverse){
        auto select=[&](const Store& store,const std::string& a,const std::string& b){
            std::istringstream in("SELECT ?p WHERE { "+a+" ?p "+b+" . }");
            std::vector<std::string> rows;store.select(parse_query(in),[&](const Store::Row& row){Friend::need(row.size()==1,"public predicate row");rows.emplace_back(row[0]);});
            std::sort(rows.begin(),rows.end());return rows;
        };
        std::vector<std::string> want;for(auto i:true_ids)want.push_back(token('p',i));std::sort(want.begin(),want.end());
        std::istringstream input(stream.str());auto original=Store::build(input);Friend::need(select(original,subject,object)==want,"original public exact wildcard bag");
        const auto oldp=token('p',3),newp=token('p',1);
        std::istringstream change("DELETE DATA { "+subject+" "+oldp+" "+object+" . }; INSERT DATA { "+subject+" "+newp+" "+object+" . }");
        auto changed=triplebit::experimental::MemorySession::stage(original,change,{});
        Friend::need(changed.changes.deleted==1&&changed.changes.inserted==1,"exact immutable swap receipt");
        auto revised=want;auto it=std::find(revised.begin(),revised.end(),oldp);Friend::need(it!=revised.end(),"old predicate expected");*it=newp;std::sort(revised.begin(),revised.end());
        Friend::need(select(original,subject,object)==want&&select(changed.store,subject,object)==revised,"old pin exact and new graph exact");
        std::istringstream query("SELECT ?p WHERE { "+subject+" ?p "+object+" . }");auto parsed=parse_query(query);
        std::stop_source pre;pre.request_stop();unsigned observed=0;bool caught=false;
        try{original.select_parallel(parsed,[&](const Store::Row&){++observed;},1,pre.get_token());}
        catch(const std::runtime_error& e){caught=std::string(e.what())=="query cancelled";}
        Friend::need(caught&&observed==0,"public pre-cancel no result");
        std::stop_source mid;observed=0;caught=false;
        try{original.select_parallel(parsed,[&](const Store::Row&){++observed;mid.request_stop();},1,mid.get_token());}
        catch(const std::runtime_error& e){caught=std::string(e.what())=="query cancelled";}
        Friend::need(caught&&observed>0&&observed<=want.size(),"public cancel preserved");
        std::cout<<"WAS_PUBLIC_CANCEL "<<observed<<'\n';
        const auto dir=std::filesystem::temp_directory_path()/("triplebit-was-"+std::to_string(std::random_device{}()));
        Friend::need(std::filesystem::create_directory(dir),"fresh scratch");
        struct Clean{std::filesystem::path p;~Clean(){std::error_code e;std::filesystem::remove_all(p,e);}}clean{dir};
        const auto path=dir/"was.tb";original.save(path);
        constexpr std::size_t mem=16*1024*1024;
        Friend::need(select(Store::open(path),subject,object)==want&&select(Store::open_disk(path,mem),subject,object)==want,"exact eager reload and disk fallback");
        std::istringstream del(subject+" "+oldp+" "+object+" .\n"),ins(subject+" "+newp+" "+object+" .\n");
        auto receipt=Store::update_snapshot(path,del,ins,mem);Friend::need(receipt.deleted==1&&receipt.inserted==1,"exact WAL swap");
        Friend::need(select(Store::open(path),subject,object)==revised&&select(Store::open_disk(path,mem),subject,object)==revised,"exact eager/WAL disk fallback");
        const std::array<std::string,3> legacy{
          "5452495042495401040000000100000007000000000000003c75726e3a613e07000000000000003c75726e3a703e07000000000000003c75726e3a623e07000000000000003c75726e3a633e0200000002000000000000000400000001840481b08786e3",
          "5452495042495402040000000100000007000000000000003c75726e3a613e07000000000000003c75726e3a703e07000000000000003c75726e3a623e07000000000000003c75726e3a633e02000000020000000000000004000000018404810400000083038302997b6640",
          "545249504249540304000000010000000000000000073c75726e3a613e00073c75726e3a703e00073c75726e3a623e00073c75726e3a633e020000000200000000000000040000000184048104000000830383020c9f4a0a"};
        for(unsigned i=0;i<legacy.size();++i){
            auto file=dir/("legacy"+std::to_string(i)+".tb");std::ofstream out(file,std::ios::binary);
            for(std::size_t j=0;j<legacy[i].size();j+=2)out.put(static_cast<char>(std::stoul(legacy[i].substr(j,2),nullptr,16)));
            out.close();Friend::need(bool(out),"legacy bytes written");
            auto store=Store::open(file);
            Friend::need(select(store,"<urn:a>","<urn:b>")==std::vector<std::string>{"<urn:p>"}&&select(store,"<urn:c>","<urn:b>")==std::vector<std::string>{"<urn:p>"}&&select(store,"<urn:a>","<urn:c>").empty(),"exact legacy wildcard fallback");
        }
        std::cout<<"WAS_PUBLIC_COMPATIBILITY PASS exact old pin/eager/disk/WAL/legacy/cancellation\n";
    }
}
}
int main(){try{
    for(bool reverse:{false,true}){
        for(auto n:{32U,1024U,2048U})for(unsigned shape:{0U,1U,2U})one(n,shape,reverse);
        one(32,5,reverse);one(2,3,reverse);one(1024,4,reverse);one(32,6,reverse);
    }
    Friend::sorted_sparse_control();
#ifdef TRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP
#ifdef TRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS
    std::cout<<"WAS_PRODUCT_MODE ON_DIAG exact\n";
#else
    std::cout<<"WAS_PRODUCT_MODE ON exact\n";
#endif
#else
    std::cout<<"WAS_PRODUCT_MODE OFF exact\n";
#endif
    std::cout<<"WAS_PRODUCT_ORACLE PASS 26 exact graph groups; no timing\n";return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
