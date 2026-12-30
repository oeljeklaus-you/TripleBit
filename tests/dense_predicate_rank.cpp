// Source-only proposal: exact graph/raw-ID and persisted-format acceptance.
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include <algorithm>
#include <limits>
#include <filesystem>
#include <iostream>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <tuple>

namespace triplebit::detail {
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
struct DprTestAccess {
    static void admitted(const Graph& g, bool expected) {
        if (static_cast<bool>(g.predicate_ranks_) != expected)
            throw std::runtime_error("unexpected DPR graph admission");
        if (!expected) {
            for (const auto* map : {&g.outgoing_,&g.incoming_})
                for (const auto& [key,entry] : *map)
                    if ((entry.first_group & Graph::Posting::rank_bit) != 0)
                        throw std::runtime_error("unadmitted temporary marker leaked");
        }
        if (expected) {
            const auto& ranks = *g.predicate_ranks_;
            if (ranks.size() != g.buckets_.size()) throw std::runtime_error("rank map size");
            std::size_t i = 0, ranked = 0;
            for (const auto& [p,b] : g.buckets_)
                if (ranks[i++] != p) throw std::runtime_error("raw predicate order mismatch");
            for (const auto* map : {&g.outgoing_, &g.incoming_})
                for (const auto& [key, entry] : *map) ranked += entry.ranked();
            if (!ranked) throw std::runtime_error("admitted map has no rank-coded postings");
        }
    }
    // Exact actual logical payload receipt, not capacity/RSS/timing.
    // Reconstruct the original raw predicate entries from the actual
    // published graph and seal each independent Posting through the unchanged
    // raw encoder. Compare exact ordered IDs/counts and vector-size bytes.
    static void payload(const Graph& g, const char* tag, bool expected_admission) {
        static_assert(sizeof(Id)==4);
        static_assert(sizeof(std::pair<Id,Id>)==2*sizeof(Id));
        std::uint64_t raw_bytes=0, actual_bytes=0, postings=0, ranked=0, entries=0;
        const auto logical=[](const Graph::Posting& p) -> std::uint64_t {
            return std::uint64_t{p.entries.size()}*sizeof(std::pair<Id,Id>) +
                   p.bits.size()+std::uint64_t{p.counts.size()}*sizeof(Id);
        };
        const auto add=[](std::uint64_t& total,std::uint64_t n){
            if(n>std::numeric_limits<std::uint64_t>::max()-total)
                throw std::overflow_error("DPR logical witness overflow");
            total+=n;
        };
        for(const auto* index:{&g.outgoing_,&g.incoming_})for(const auto& [key,posting]:*index){
            (void)key; Graph::Posting raw;Graph::Posting::Iterator cursor;
            Id previous=0;std::uint64_t sum=0;
            while(const Id p=g.posting_next(cursor,posting)){
                const Id count=g.posting_degree(posting,p);
                if(!count||p<=previous)throw std::runtime_error("DPR witness invalid order/count");
                raw.entries.emplace_back(p,count);add(sum,count);previous=p;
            }
            if(raw.entries.size()!=posting.size()||sum!=posting.total)
                throw std::runtime_error("DPR witness total mismatch");
            add(entries,raw.entries.size());raw.total=sum;
            const auto expected=raw.entries;raw.seal();
            Graph::Posting::Iterator raw_cursor;
            for(const auto& [id,count]:expected)
                if(raw_cursor.next(raw)!=id||raw.degree(id)!=count)
                    throw std::runtime_error("DPR witness raw reconstruct mismatch");
            if(raw_cursor.next(raw)!=0||raw.ranked())
                throw std::runtime_error("DPR witness raw final mode/EOF");
            add(raw_bytes,logical(raw));add(actual_bytes,logical(posting));
            ++postings;ranked+=posting.ranked();
        }
        const auto map_bytes=g.predicate_ranks_?std::uint64_t{g.predicate_ranks_->size()}*sizeof(Id):0;
        if(expected_admission){
            if(!ranked||!map_bytes||raw_bytes<actual_bytes+map_bytes+64+4096)
                throw std::runtime_error("DPR actual logical saving below admission");
        }else if(ranked||map_bytes||raw_bytes!=actual_bytes)
            throw std::runtime_error("DPR fallback payload mismatch");
        std::cout<<"DPR_LOGICAL tag="<<tag<<" postings="<<postings<<" entries="<<entries
                 <<" ranked="<<ranked<<" raw="<<raw_bytes<<" coded="<<actual_bytes
                 <<" map="<<map_bytes<<" estimate_overhead="<<(map_bytes?64:0)<<'\n';
    }
    template<class F> static void reject(F operation,const char* why) {
        bool rejected=false;
        try { operation(); } catch(const std::logic_error&) { rejected=true; }
        if(!rejected) throw std::runtime_error(why);
    }
    static void max_id_boundary() {
        Graph owner;
        auto ranks = std::make_shared<std::vector<Id>>();
        for (Id i=1; i<=64; ++i) ranks->push_back(i*1777);
        ranks->back()=std::numeric_limits<Id>::max();
        owner.predicate_ranks_=ranks;
        Graph::Posting posting;
        for (std::size_t i=0;i<ranks->size();++i)
            posting.entries.emplace_back((*ranks)[i], static_cast<Id>(i+1));
        if (!posting.plan_rank(*ranks) || posting.ranked() || !posting.seal_ranked(*ranks)) throw std::runtime_error("max id rank seal");
        Graph::Posting::Iterator it;
        for (std::size_t i=0;i<ranks->size();++i) {
            if (owner.posting_next(it,posting)!=(*ranks)[i] ||
                owner.posting_degree(posting,(*ranks)[i])!=i+1)
                throw std::runtime_error("max id exact iterate/probe");
        }
        if (owner.posting_next(it,posting)!=0)
            throw std::runtime_error("end/absent rank probe");
        if (owner.posting_degree(posting,999)!=0) throw std::runtime_error("absent raw id");
        Graph missing;
        reject([&]{(void)missing.posting_degree(posting,(*ranks)[0]);},"missing rank owner degree");
        reject([&]{Graph::Posting::Iterator i;(void)missing.posting_next(i,posting);},"missing rank owner iteration");
        owner.predicate_ranks_=std::make_shared<const std::vector<Id>>(std::vector<Id>{1});
        reject([&]{Graph::Posting::Iterator i;(void)owner.posting_next(i,posting);(void)owner.posting_next(i,posting);},"rank outside map");
        Graph::Posting bad;
        bad.bits={1};bad.counts={1};bad.first_group=Graph::Posting::rank_bit;
        reject([&]{Graph::Posting::Iterator i;(void)owner.posting_next(i,bad);},"encoded zero rank");
        bad.first_group=Graph::Posting::rank_bit|(std::uint64_t{std::numeric_limits<Id>::max()}/7+1);
        reject([&]{Graph::Posting::Iterator i;(void)owner.posting_next(i,bad);},"ordinal overflow");
    }
    static void rebuild(const Graph& before) {
        auto next = before;
        const auto old_map=before.predicate_ranks_;
        reject([&]{next.seal_indexes();},"repeated seal must not alter published map");
        admitted(next,true);
        if (next.predicate_ranks_!=old_map) throw std::runtime_error("repeat seal replaced map");
        const auto old_subject=before.lookup("<urn:dpr:s0>");
        const auto old_counts=before.eager_predicate_counts(old_subject,0,64,{});
        std::istringstream input("<urn:dpr:s0> <urn:dpr:novel-p> <urn:dpr:common> .\n");
        if (next.apply_changes(input,Store::Edit::Insert)!=1) throw std::runtime_error("new predicate insert");
        next.rebuild_postings();
        admitted(next,true);
        if (before.predicate_ranks_!=old_map || next.predicate_ranks_==old_map ||
            next.lookup("<urn:dpr:novel-p>")==0 || before.lookup("<urn:dpr:novel-p>")!=0 ||
            before.eager_predicate_counts(old_subject,0,64,{})!=old_counts)
            throw std::runtime_error("private map/dictionary rebuild owner");
        std::istringstream remove("<urn:dpr:s0> <urn:dpr:novel-p> <urn:dpr:common> .\n");
        if (next.apply_changes(remove,Store::Edit::Delete)!=1) throw std::runtime_error("remove predicate");
        next.rebuild_postings();
        admitted(next,true);
        const auto removed=next.lookup("<urn:dpr:novel-p>");
        if (!removed||next.eager_count(next.lookup("<urn:dpr:s0>"),removed,0)!=0 ||
            next.buckets_.size()!=before.buckets_.size() ||
            next.predicate_ranks_==old_map || *next.predicate_ranks_!=*old_map ||
            before.eager_predicate_counts(old_subject,0,64,{})!=old_counts)
            throw std::runtime_error("removed predicate exact raw identity");
    }
};
#endif
} // namespace triplebit::detail

namespace {
using triplebit::Id;
using triplebit::Store;
using triplebit::detail::Graph;
using triplebit::detail::Triple;
using Row=std::tuple<std::string,std::string,std::string>;
using Rows=std::set<Row>;
void require(bool b,const char* why){if(!b)throw std::runtime_error(why);}
std::string pred(unsigned i){return "<urn:dpr:p"+std::to_string(i)+">";}
std::string subj(unsigned i){return "<urn:dpr:s"+std::to_string(i)+">";}
const std::string common="<urn:dpr:common>";
struct Fixture{std::string rdf;Rows rows;};
Fixture fixture(unsigned predicates,unsigned dense_subjects,bool scattered){
    Fixture f;
    const auto add=[&](std::string s,std::string p,std::string o){
        f.rdf+=s+" "+p+" "+o+" .\n";f.rows.emplace(std::move(s),std::move(p),std::move(o));
    };
    if(!scattered)
        for(unsigned p=0;p<predicates;++p)add("<urn:dpr:head>",pred(p),"<urn:dpr:tail>");
    if(scattered)
        for(unsigned p=0;p<predicates;++p)
            for(unsigned i=0;i<32;++i){
                const auto tag=std::to_string(p)+":"+std::to_string(i);
                add("<urn:dpr:seed-s:"+tag+">",pred(p),"<urn:dpr:seed-o:"+tag+">");
            }
    for(unsigned s=0;s<dense_subjects;++s)
        for(unsigned p=0;p<predicates;++p)add(subj(s),pred(p),common);
    return f;
}
Graph graph(const Fixture& f){std::istringstream in(f.rdf);return Graph::build(in);}
Rows all(const Store& g){
    Rows result;std::size_t count=0;
    std::istringstream q("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    g.select(triplebit::parse_query(q),[&](const Store::Row& r){
        require(r.size()==3,"row width");result.emplace(r[0],r[1],r[2]);++count;
    });
    require(count==result.size()&&count==g.size(),"full bag exact");return result;
}
void query(const Graph& g,unsigned predicates,unsigned dense_subjects){
    const auto s=g.lookup(subj(0)),o=g.lookup(common);
    require(s&&o,"fixture terms");
    std::vector<std::pair<Id,std::uint64_t>> expectedS,expectedO;
    for(unsigned i=0;i<predicates;++i){
        const auto p=g.lookup(pred(i));require(p!=0,"raw predicate id");
        require(g.eager_count(s,p,0)==1 && g.eager_count(0,p,o)==dense_subjects,"exact degree");
        require(g.estimate(s,p,0)==1,"exact upper bound");
        expectedS.emplace_back(p,1);expectedO.emplace_back(p,dense_subjects);
    }
    std::sort(expectedS.begin(),expectedS.end());std::sort(expectedO.begin(),expectedO.end());
    require(g.eager_predicate_counts(s,0,predicates,{})==expectedS,"subject raw ordered counts");
    require(g.eager_predicate_counts(0,o,predicates,{})==expectedO,"object raw ordered counts");
    for(const auto filter:{Triple{s,0,0},Triple{0,0,o},Triple{s,0,o}}){
        Graph::Cursor c;c.reset(g,filter);Triple row;
        std::vector<Id> got;
        while(c.next(row)){require(row[2]==o,"cursor object");got.push_back(row[1]);}
        std::vector<Id> expected;
        for(const auto& [id,count]:expectedS)
            expected.insert(expected.end(),filter[0]?1:dense_subjects,id);
        require(got==expected,"variable predicate exact ordered raw bag");
    }
    // Non-predicate term ID is a valid raw dictionary ID but absent from
    // the active-rank map. Never alias it to a neighboring dense rank.
    require(g.eager_count(s,o,0)==0,"non predicate raw ID absent");
}
struct TempDir{
    std::filesystem::path path;
    TempDir(){std::random_device random;for(int i=0;i<32;++i){
        path=std::filesystem::temp_directory_path()/("triplebit-dpr-"+std::to_string(random()));
        if(std::filesystem::create_directory(path))return;
    }throw std::runtime_error("temporary dir");}
    ~TempDir(){std::error_code ec;std::filesystem::remove_all(path,ec);}
};
}
int main(){
 try{
    using triplebit::experimental::MemorySession;
    const auto f=fixture(64,128,true);const auto g=graph(f);query(g,64,128);
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
    triplebit::detail::DprTestAccess::admitted(g,true);
    triplebit::detail::DprTestAccess::payload(g,"dense",true);
    triplebit::detail::DprTestAccess::max_id_boundary();
    triplebit::detail::DprTestAccess::rebuild(g);
#endif
    const auto contiguous=graph(fixture(64,128,false));query(contiguous,64,128);
    const auto small=graph(fixture(8,64,true));query(small,8,64);
    const auto sparse=graph(fixture(64,0,true));
    // Enough possible savings to enter map planning, but actual byte savings
    // cannot cover the 4 KiB margin; all temporary markers must be cleared.
    const auto low_benefit=graph(fixture(64,20,true));query(low_benefit,64,20);
#ifdef TRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK
    triplebit::detail::DprTestAccess::admitted(contiguous,false);
    triplebit::detail::DprTestAccess::admitted(small,false);
    triplebit::detail::DprTestAccess::admitted(sparse,false);
    triplebit::detail::DprTestAccess::admitted(low_benefit,false);
    triplebit::detail::DprTestAccess::payload(contiguous,"contiguous",false);
    triplebit::detail::DprTestAccess::payload(small,"small",false);
    triplebit::detail::DprTestAccess::payload(sparse,"sparse",false);
    triplebit::detail::DprTestAccess::payload(low_benefit,"low-benefit",false);
#endif
    std::istringstream in(f.rdf);const auto before=Store::build(in);
    require(all(before)==f.rows,"initial eager oracle");
    auto wanted=f.rows;wanted.emplace(subj(0),"<urn:dpr:novel-p>",common);
    std::istringstream add("INSERT DATA { "+subj(0)+" <urn:dpr:novel-p> "+common+" . }");
    const auto staged=MemorySession::stage(before,add,{});
    require(staged.changes.inserted==1&&staged.changes.deleted==0,"new predicate receipt");
    require(all(staged.store)==wanted&&all(before)==f.rows,"old snapshot/new predicate exact");
    std::istringstream remove("DELETE DATA { "+subj(0)+" <urn:dpr:novel-p> "+common+" . }");
    const auto removed=MemorySession::stage(staged.store,remove,{});
    require(removed.changes.deleted==1&&removed.changes.inserted==0,"remove predicate receipt");
    require(all(removed.store)==f.rows&&all(staged.store)==wanted,"removed predicate and old pin");
    TempDir temp;const auto path=temp.path/"snapshot.tb";
    removed.store.save(path);
    require(all(Store::open(path))==f.rows,"save/open eager exact");
    require(all(Store::open_disk(path,2*1024*1024))==f.rows,"save/open disk exact");
    require(Store::verify(path)==f.rows.size(),"verify disk raw posting metadata");
    std::cout<<"DPR exact raw IDs, ordered counts, cursor bag, topology/pins/save/load and sparse controls passed\n";
    return 0;
 }catch(const std::exception& ex){std::cerr<<ex.what()<<'\n';return 1;}
}
