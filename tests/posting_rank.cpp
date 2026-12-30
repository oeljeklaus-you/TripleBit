#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include <filesystem>
#include <tuple>
#include <stop_token>
#include <string_view>
#include <algorithm>
#include <bit>
#include <iostream>
#include <limits>
#include <random>
#include <sstream>
#include <string>
#include <set>
#include <stdexcept>
#include <vector>

namespace triplebit::detail {
struct PostingRankTestAccess {
    static void check(bool pass, const char* what) { if (!pass) throw std::runtime_error(what); }
#ifdef TRIPLEBIT_TEST_ADAPTIVE_DIRECTORY_FAULT
    static void optional_fault(bool state) {Graph::Posting::fail_directory_allocation=state;}
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
    // Independently confirm the actual raw-ID geometry required by the B1
    // same-block replacement, without exposing or instrumenting its private
    // execution branch. This proves an eligible fixture, not a branch counter.
    static void b1_fixture_geometry(const std::string& rdf, const std::string& subject,
                                    const std::string& predicate, const std::string& removed,
                                    const std::string& inserted) {
        std::istringstream input(rdf);
        const auto graph=Graph::build(input);
        const Id si=graph.lookup(subject), pi=graph.lookup(predicate);
        const Id oi=graph.lookup(removed), ni=graph.lookup(inserted);
        check(si&&pi&&oi&&ni&&oi!=ni&&graph.canonical_terms_&&
              graph.dictionary_view().size()>=16384&&graph.buckets_.size()==2049,
              "combined B1 exact existing-term/frozen-threshold fixture");
        const auto* out=graph.posting(graph.outgoing_,si);
        const auto* in=graph.posting(graph.incoming_,oi);
        check(out&&in&&!out->bits.empty()&&!in->bits.empty()&&
              out->size()==2049&&in->size()==2049&&out->degree(pi)==1&&in->degree(pi)==1,
              "combined high-degree outgoing and incoming posting shape");
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
        check(!out->entries.empty()&&!in->entries.empty(),"combined both high-degree typed directories");
#else
        check(out->entries.empty()&&in->entries.empty(),"combined control raw postings");
#endif
        const auto& bucket=graph.buckets_.at(pi);
        check(bucket.size==8192,"combined exact B1 bucket");
        using Entry=std::pair<Id,Id>;
        const auto partition=[&](const Graph::Direction& dir,Entry old_pair,Entry new_pair){
            check(dir.blocks.size()==8,"combined eight exact partition blocks");
            auto old_range=dir.chunk_range(old_pair.first), new_range=dir.chunk_range(new_pair.first);
            check(old_range.second-old_range.first==1&&new_range.second-new_range.first<=1,
                  "combined bounded B1 header admission");
            const auto index=old_range.first;
            const auto& block=dir.blocks.at(index);
            std::vector<Entry> rows;
            std::size_t offset=0;
            for(std::size_t i=0;i<block.size;++i)rows.push_back(block.decode(offset));
            const auto old_at=std::lower_bound(rows.begin(),rows.end(),old_pair);
            check(old_at!=rows.end()&&*old_at==old_pair&&!std::binary_search(rows.begin(),rows.end(),new_pair),
                  "combined actual pair membership");
            rows.erase(old_at);
            rows.insert(std::lower_bound(rows.begin(),rows.end(),new_pair),new_pair);
            check(rows.size()==block.size&&std::adjacent_find(rows.begin(),rows.end(),std::greater_equal<>{})==rows.end(),
                  "combined same-cardinality ordered partition");
            if(index>0){const auto& before=dir.blocks[index-1];check(before.at(before.size-1)<rows.front(),"combined lower rank boundary");}
            if(index+1<dir.blocks.size())check(rows.back()<dir.blocks[index+1].at(0),"combined upper rank boundary");
            return index;
        };
        const auto so=partition(bucket.so,{si,oi},{si,ni});
        const auto os=partition(bucket.os,{oi,si},{ni,si});
        std::cout<<"ADAPTIVE_B1_ELIGIBLE_GEOMETRY "<<so<<" "<<os<<" predicates 2049 bucket 8192\n";
    }
#endif
    // Exact focused fused-range witness, independent of the previous
    // randomized inventory or the adaptive directory's search routine.
    static void fused_range_boundaries() {
        using Entry = std::pair<Id,Id>;
        constexpr std::uint64_t last = std::numeric_limits<Id>::max();
        constexpr std::uint64_t high = last/7U;
        static_assert(!std::numeric_limits<Id>::is_signed && std::numeric_limits<Id>::digits == 32);
        std::size_t cases=0, probes=0, raw=0, sparse=0, dirs=0;
        auto exact=[&](const std::vector<Entry>& want, bool compressed, [[maybe_unused]] bool eligible,
                       std::uint64_t near_first, std::uint64_t next_group) {
            Graph::Posting p;
            p.entries=want;
            for(auto x:want) p.total+=x.second;
            p.seal();
            check(!p.bits.empty()==compressed, "fused range exact raw/sparse representation");
            if(compressed) {
                ++raw;
                check(p.first_group==near_first, "fused range actual first group");
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
                check(!p.entries.empty()==eligible, "fused range actual typed eligibility");
                if(eligible) {
                    ++dirs;
                    check(p.entries.size()>=4 && p.entries[1].first==next_group,
                          "fused range actual second checkpoint group");
                }
#else
                check(p.entries.empty(), "fused range OFF raw entries empty");
#endif
            } else {
                ++sparse;
                check(p.entries==want, "fused range sparse exact sorted entries");
            }
            auto one=[&](std::uint64_t n) {
                if(n>last)return;
                auto at=std::lower_bound(want.begin(),want.end(),n,
                    [](auto item,std::uint64_t id){return item.first<id;});
                const Id answer=at!=want.end()&&at->first==n?at->second:Id{};
                check(p.degree(static_cast<Id>(n))==answer, "fused range exact reference degree");
                ++probes;
            };
            // Explicit before-first, near(63), threshold(64), far(65),
            // second checkpoint both sides, and unsigned ID maximum.
            for(auto delta:{std::int64_t{-65},std::int64_t{-64},std::int64_t{-1},
                            std::int64_t{0},std::int64_t{1},std::int64_t{63},
                            std::int64_t{64},std::int64_t{65},std::int64_t{127}}) {
                const auto group=static_cast<std::int64_t>(near_first)+delta;
                if(group<0) continue;
                for(unsigned bit=0;bit<7;++bit)one(static_cast<std::uint64_t>(group)*7U+bit);
            }
            if(next_group>0)for(auto group:{next_group-1,next_group,next_group+1})
                for(unsigned bit=0;bit<7;++bit)one(group*7U+bit);
            one(0);one(last);
            Graph::Posting::Iterator it;
            for(auto [id,count]:want) {
                check(it.next(p)==id,"fused range exact ascending iteration");
                one(id);
                if(id>0)one(id-1);
                if(id<last)one(static_cast<std::uint64_t>(id)+1);
            }
            check(it.next(p)==0,"fused range iterator ends");
            const auto copy=p;
            // Old pin and identical raw/typed representation survive copy.
            check(copy.bits==p.bits&&copy.entries==p.entries&&copy.counts==p.counts&&
                  copy.first_group==p.first_group,"fused range retained copy exact");
            for(auto [id,count]:want)check(copy.degree(id)==count,"fused range retained copy degree");
            ++cases;
        };
        const auto literal=[&](std::uint64_t first,unsigned n) {
            std::vector<Entry> row;
            for(unsigned i=0;i<n;++i)row.emplace_back(static_cast<Id>((first+i)*7U+1U),i+1);
            return row;
        };
        exact(literal(0,512),true,true,0,64);
        exact(literal(1024,512),true,true,1024,1088);
        exact(literal(high-512,512),true,true,high-512,high-448);
        exact(literal(4096,128),true,false,4096,0);
        std::vector<Entry> dense;
        for(unsigned i=0;i<512;++i)for(unsigned bit=0;bit<7;++bit)
            dense.emplace_back(static_cast<Id>((2048U+i)*7U+bit),i+bit+1);
        exact(dense,true,false,2048,0);
        std::vector<Entry> gap;
        for(unsigned i=0;i<320;++i)gap.emplace_back(static_cast<Id>((8192U+i*63U)*7U+1U),i+1);
        // One literal, then one zero-fill of 62 groups; each 64 codes
        // advance 32*63 groups. Group 64 is far but before second cp.
        exact(gap,true,true,8192,8192+32*63U);
        std::vector<Entry> sparse_entries;
        // Same ten predicates spaced 1700 IDs as sparse_variable timing
        // shape: raw WAH exceeds budget; sparse sorted search stays active.
        for(unsigned i=0;i<10;++i)sparse_entries.emplace_back(4097U+i*1700U,i+1);
        exact(sparse_entries,false,false,4097U/7U,0);
        check(cases==7&&raw==6&&sparse==1&&probes==17252,"fused exact fixture/probe inventory");
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
        check(dirs==4,"fused exact eligible directory inventory");
#else
        check(dirs==0,"fused OFF directory inventory");
#endif
        std::cout<<"SPRC_FUSED_RANGE_EXACT "<<cases<<" probes "<<probes
                 <<" raw "<<raw<<" sparse "<<sparse<<" directories "<<dirs<<"\n";
    }
    static void run() {
        using Entry = std::pair<Id,Id>;
        constexpr Id max=std::numeric_limits<Id>::max();
        constexpr auto tag=std::uint64_t{1}<<63;
        std::size_t checked=0, compressed=0, tagged=0, sparse=0, untagged=0;
        std::size_t directories=0, directory_records=0;
        constexpr bool enabled = false; // current main has no tagged posting representation
        #ifdef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
        check(!Graph::Block::word_decoder_enabled(),"linked scalar storage witness");
#else
        check(Graph::Block::word_decoder_enabled()==(std::endian::native==std::endian::little),
              "linked default storage witness");
#endif
        struct Shape { bool tagged; bool compressed; std::size_t stream; };
        const auto qualify=[&](std::vector<Entry> entries, bool force_optional_failure=false) {
            Graph::Posting p;
            p.entries=entries;
            for (auto e:entries) p.total+=e.second;
#ifdef TRIPLEBIT_TEST_ADAPTIVE_DIRECTORY_FAULT
            Graph::Posting::fail_directory_allocation=force_optional_failure;
#else
            check(!force_optional_failure,"fault test requires explicit hook build");
#endif
            p.seal();
#ifdef TRIPLEBIT_TEST_ADAPTIVE_DIRECTORY_FAULT
            Graph::Posting::fail_directory_allocation=false;
#endif
            const auto flagged=(p.first_group & tag)!=0;
            std::size_t stream=p.bits.size();
            if (p.bits.empty()) {++sparse;check(!flagged,"sparse not tagged");}
            else {
                ++compressed;
                check(!flagged,"adaptive/raw compressed stream never tagged");
                ++untagged;
            }
            // Independent canonical raw stream oracle from sorted predicates.
            // Run merging is specified by raw RLE; no checkpoint input used.
            if (!p.bits.empty()) {
                std::vector<std::pair<std::uint64_t,unsigned>> groups;
                for(auto [id,count]:entries) {
                    const auto group=std::uint64_t{id}/7U;
                    if(groups.empty()||groups.back().first!=group) groups.emplace_back(group,0);
                    groups.back().second|=1U<<(id%7U);
                }
                check(p.first_group==groups.front().first,"raw first group unchanged");
                std::vector<std::uint8_t> raw;
                const auto runs=[&](unsigned marker,std::uint64_t n) {
                    while (n) {
                        if (!raw.empty() && (raw.back()&0xc0U)==marker && (raw.back()&63U)<63U) {
                            ++raw.back();--n;
                        } else {
                            const auto part=std::min<std::uint64_t>(n,63);
                            raw.push_back(static_cast<std::uint8_t>(marker|part));n-=part;
                        }
                    }
                };
                auto group=groups.front().first;
                for(auto [next,mask]:groups) {
                    runs(0x80U,next-group);
                    if(mask==0x7fU) runs(0xc0U,1);
                    else raw.push_back(static_cast<std::uint8_t>(mask));
                    group=next+1;
                }
                check(p.bits==raw,"exact canonical raw encoded bytes");
                check(p.counts.size()==entries.size(),"exact count vector cardinality");
                for(std::size_t i=0;i<entries.size();++i)
                    check(p.counts[i]==entries[i].second,"exact count vector order");
                if (!p.entries.empty()) {
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
                    ++directories;directory_records+=p.entries.size();
                    check(!force_optional_failure && raw.size()>=256,"adaptive directory eligibility");
                    check(p.entries.size()==1+(raw.size()-1)/64,"exact directory record count");
                    check(p.bits.capacity()+p.entries.capacity()*sizeof(Entry)+4<entries.size()*sizeof(Id),
                          "actual published capacity budget");
                    std::uint64_t group=p.first_group;
                    std::size_t records=0;
                    for(std::size_t i=0;i<raw.size();++i) {
                        if(i%64==0) {
                            const auto want=std::lower_bound(entries.begin(),entries.end(),group*7U,
                                [](auto item,std::uint64_t threshold){return item.first<threshold;})-entries.begin();
                            check(p.entries[records]==Entry{static_cast<Id>(group),static_cast<Id>(want)},
                                  "every typed checkpoint exact prefix oracle");
                            ++records;
                            const auto pivot=group*7U;
                            for(auto x:{pivot-1,pivot,pivot+6,pivot+7}) if(x<=max) {
                                const auto at=std::lower_bound(entries.begin(),entries.end(),x,
                                    [](auto item,std::uint64_t id){return item.first<id;});
                                check(p.degree(static_cast<Id>(x))==(at!=entries.end()&&at->first==x?at->second:Id{}),
                                      "exact adaptive checkpoint both boundary sides");
                                ++checked;
                            }
                        }
                        group+=raw[i]<128?1U:raw[i]&63U;
                    }
                    check(records==p.entries.size(),"all typed checkpoints");
#else
                    check(false,"raw compressed entries must be empty in OFF mode");
#endif
                }
                if(force_optional_failure) check(p.entries.empty(),"injected optional allocation falls back");
            }
            auto check_degree=[&](Id id) {
                auto it=std::lower_bound(entries.begin(),entries.end(),id,[](auto e,Id n){return e.first<n;});
                auto want=it!=entries.end()&&it->first==id?it->second:Id{};
                check(p.degree(id)==want,"exact degree");++checked;
            };
            Graph::Posting::Iterator it;
            for (auto e:entries) {
                check(it.next(p)==e.first,"exact ascending iterator");
                check_degree(e.first);
                if (e.first>0) check_degree(e.first-1);
                if (e.first<max) check_degree(e.first+1);
            }
            check(it.next(p)==0 && it.next(p)==0,"iterator never reads trailer");
            check_degree(0);check_degree(max);
            check(p.size()==entries.size(),"exact cardinality");
            std::uint64_t total=0; for(auto e:entries) total+=e.second;
            check(p.total==total,"posting aggregate total");
            // Copy shares no mutable state; repeat exact iterator and degree after seal.
            auto q=p;
            q.seal();
            check(q.entries==p.entries&&q.bits==p.bits&&q.counts==p.counts&&q.first_group==p.first_group,
                  "seal idempotent and complete representation unchanged");
            Graph::Posting::Iterator it2;
            for(auto e:entries) check(it2.next(q)==e.first && q.degree(e.first)==e.second,"copy exact");
            check(it2.next(q)==0,"copy terminal");
            return Shape{flagged,!p.bits.empty(),stream};
        };
        std::mt19937 gen(0x2736);
        for(unsigned shape=0;shape<5;++shape) for(unsigned j=0;j<64;++j) {
            const unsigned n=8+gen()%900;
            std::vector<Entry> row;
            Id x=shape==4?max-n*13-256:Id{1};
            const unsigned gap[]={1,3,17,300,12};
            for(unsigned i=0;i<n;++i) {
                x+=1+gen()%gap[shape];row.emplace_back(x,1+gen()%20000);
            }
            qualify(std::move(row));
        }
        std::vector<Entry> edge;
        for(unsigned i=0;i<2048;++i) edge.emplace_back(max-2047+i,1+i);
        qualify(std::move(edge));
        for(unsigned n:{7U,8U,63U,64U,65U,255U,256U,257U,1024U}) {
            std::vector<Entry> row;
            for(unsigned i=0;i<n;++i) row.emplace_back(7*i+1,i+1);
            const auto result=qualify(std::move(row));
            if(n>=8) check(result.compressed && result.stream==n &&
                           result.tagged==(enabled && n>=256),"literal stream threshold");
            else check(!result.compressed&&!result.tagged,"small sparse threshold");
        }
        std::vector<Entry> max_long;
        for(unsigned i=0;i<1024;++i) max_long.emplace_back(max-7*(1023-i),1+i);
        const auto max_shape=qualify(std::move(max_long));
        check(max_shape.compressed&&max_shape.stream==1024&&max_shape.tagged==enabled,"max Id tagged checkpoint stream");
        std::vector<Entry> near_budget;
        Id budget_id=1;
        constexpr unsigned gaps[]={189,189,126,189,189};
        for(unsigned i=0;i<1000;++i) {
            near_budget.emplace_back(budget_id,i+1);
            budget_id+=7*gaps[i%5];
        }
        const auto budget_shape=qualify(std::move(near_budget));
        check(budget_shape.compressed&&budget_shape.stream==3797&&!budget_shape.tagged,
              "compressed trailer budget fallback");
        std::vector<Entry> dense_fill;
        // Every cycle has a full literal group followed by an all-zero group and a partial group.
        for(unsigned i=0;i<300;++i) {
            for(unsigned bit=0;bit<7;++bit) dense_fill.emplace_back(7*(3*i+1)+bit,bit+i+1);
            dense_fill.emplace_back(7*(3*i+3)+2,i+1);
        }
        const auto fill_shape=qualify(std::move(dense_fill));
        check(fill_shape.compressed && fill_shape.stream>=256&&fill_shape.tagged==enabled,"mixed full and empty fills");
        std::vector<Entry> gap;
        for(unsigned i=0;i<100;++i)gap.emplace_back(1+i*5000000,1);
        const auto gap_shape=qualify(std::move(gap));
        check(!gap_shape.compressed && !gap_shape.tagged,"huge gaps remain sparse");
        check(tagged==0 && sparse>0 && untagged>0,"raw and sparse fallbacks covered");
        {
            [[maybe_unused]] const auto before=directories;
            std::vector<Entry> long_gap;
            for(unsigned i=0;i<320;++i) long_gap.emplace_back(1+i*7U*63U,1+i);
            qualify(long_gap);
            std::vector<Entry> exact;
            for(unsigned i=0;i<512;++i) exact.emplace_back(7*i+1,1+i);
            qualify(exact);
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
            check(directories>before,"adaptive exact eligible directory witness");
#endif
#ifdef TRIPLEBIT_TEST_ADAPTIVE_DIRECTORY_FAULT
            const auto admitted=directories;
            qualify(exact,true);
            check(directories==admitted,"optional injected failure publishes raw only");
#endif
        }
        // Exercise actual graph construction and both directions, not just
        // direct Posting internals. 2,048 predicates with unique interspersed
        // terms make a long realistic posting and exact variable-predicate scan.
        std::ostringstream rdf;
        constexpr std::size_t predicates=2048;
        const std::string subject="<urn:rank:hub>", object="<urn:rank:target>";
        for (std::size_t i=0;i<predicates;++i) {
            const auto label="<urn:rank:p:"+std::to_string(i)+">";
            rdf<<subject<<" "<<label<<" "<<object<<" .\n";
            rdf<<subject<<" "<<label<<" <urn:rank:extra:"<<i<<"> .\n";
        }
        std::istringstream input(rdf.str());
        const auto graph=Graph::build(input);
        const auto sid=graph.lookup(subject),oid=graph.lookup(object);
        check(sid&&oid&&graph.size()==predicates*2,"actual graph identity");
        const auto* op=graph.posting(graph.outgoing_,sid);
        const auto* ip=graph.posting(graph.incoming_,oid);
        check(op&&ip&&!op->bits.empty()&&!ip->bits.empty(),"actual graph compressed hubs");
        check(((op->first_group&tag)!=0)==enabled && ((ip->first_group&tag)!=0)==enabled,
              "actual graph both hubs exercise policy");
#ifdef TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY
        check(!op->entries.empty()&&!ip->entries.empty(), "actual graph both hubs own typed directory");
#endif
        std::set<Id> expected;
        for(std::size_t i=0;i<predicates;++i) {
            const auto id=graph.lookup("<urn:rank:p:"+std::to_string(i)+">");
            check(id&&graph.eager_count(sid,id,0)==2&&graph.eager_count(0,id,oid)==1,"actual exact SP/OP counts");
            expected.insert(id);
        }
        Graph::Cursor cursor;
        cursor.reset(graph,{sid,0,oid},false);
        Triple row{};
        std::set<Id> found;
        std::size_t row_count=0;
        while(cursor.next(row)) {check(row[0]==sid&&row[2]==oid,"actual exact subject/object");found.insert(row[1]);++row_count;}
        check(found==expected&&row_count==predicates,"actual variable predicate exact bag");
        for(bool incoming:{false,true}) {
            const auto counts=graph.eager_predicate_counts(incoming?0:sid,incoming?oid:0,predicates,{});
            check(counts.size()==predicates,"exact compressed enumeration cardinality");
            auto want=expected.begin();
            for(const auto& [id,count]:counts) {
                check(want!=expected.end()&&*want==id&&count==(incoming?1U:2U),
                      "exact compressed enumeration order and count");
                ++want;
            }
            check(want==expected.end(),"all expected enumerated");
        }
        std::cout<<"SPRC_ADAPTIVE_DIRECTORY "<<directories<<" records "<<directory_records<<"\n";
        std::cout<<"POSTING_RANK_EXACT "<<checked<<" compressed "<<compressed<<" tagged "<<tagged<<" sparse "<<sparse<<" untagged "<<untagged<<"\n";
    }
};
}
namespace {
using triplebit::Store;
using Rows=std::set<std::tuple<std::string,std::string,std::string>>;
void need(bool value,const char* message) {if(!value) throw std::runtime_error(message);}
std::pair<std::string,Rows> adaptive_fixture() {
    std::ostringstream rdf; Rows rows;
    for(unsigned i=0;i<2048;++i) {
        const std::string subject="<urn:rank:hub>", object="<urn:rank:target>";
        const auto predicate="<urn:rank:p:"+std::to_string(i)+">";
        const auto extra="<urn:rank:extra:"+std::to_string(i)+">";
        rdf<<subject<<" "<<predicate<<" "<<object<<" .\n";
        rdf<<subject<<" "<<predicate<<" "<<extra<<" .\n";
        rows.emplace(subject,predicate,object);rows.emplace(subject,predicate,extra);
    }
    return {rdf.str(),std::move(rows)};
}
Rows full(const Store& store) {
    Rows rows;std::size_t count=0;
    std::istringstream query("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    store.select(triplebit::parse_query(query),[&](const Store::Row& row){
        need(row.size()==3,"adaptive persistence row width");
        rows.emplace(row[0],row[1],row[2]);++count;
    });
    need(rows.size()==count&&count==store.size(),"adaptive persistence exact multiplicity");
    return rows;
}
void read_checkpoint(const std::filesystem::path& file,const Rows& expected) {
    need(Store::verify(file)==expected.size(),"raw persisted posting verification");
    need(full(Store::open(file))==expected,"eager checkpoint exact");
    need(full(Store::open_disk(file,2*1024*1024))==expected,"disk checkpoint exact");
}
void write_checkpoint(const std::filesystem::path& file) {
    auto [rdf,expected]=adaptive_fixture();std::istringstream input(rdf);
    auto store=Store::build(input);
    need(full(store)==expected,"producer exact");
    store.save(file);
    read_checkpoint(file,expected);
}
void generations() {
    auto [rdf,expected]=adaptive_fixture();std::istringstream input(rdf);
    const auto old=Store::build(input);
    need(full(old)==expected,"old generation exact");
    const std::string a="<urn:rank:hub>", b="<urn:rank:p:2048>", c="<urn:rank:target>";
    std::istringstream add("INSERT DATA { "+a+" "+b+" "+c+" . }");
    auto inserted=triplebit::experimental::MemorySession::stage(old,add,{});
    auto newer=expected;newer.emplace(a,b,c);
    need(inserted.changes.inserted==1&&inserted.changes.deleted==0&&full(inserted.store)==newer&&full(old)==expected,
         "new rank directory and retained old generation exact");
#ifdef TRIPLEBIT_TEST_ADAPTIVE_DIRECTORY_FAULT
    {
        struct FailureScope {
            FailureScope(){triplebit::detail::PostingRankTestAccess::optional_fault(true);}
            ~FailureScope(){triplebit::detail::PostingRankTestAccess::optional_fault(false);}
        } scope;
        std::istringstream again("INSERT DATA { "+a+" "+b+" "+c+" . }");
        const auto fallback=triplebit::experimental::MemorySession::stage(old,again,{});
        need(fallback.changes.inserted==1&&fallback.changes.deleted==0&&full(fallback.store)==newer&&
             full(old)==expected,"actual graph stage optional allocation fallback exact");
    }
#endif
    std::stop_source cancelled;cancelled.request_stop();
    std::istringstream cancel("DELETE DATA { "+a+" "+b+" "+c+" . }");
    bool threw=false;
    try {(void)triplebit::experimental::MemorySession::stage(inserted.store,cancel,cancelled.get_token());}
    catch(const std::runtime_error&) {threw=true;}
    need(threw&&full(inserted.store)==newer&&full(old)==expected,"cancelled stage retains old and new exact");
    std::istringstream del("DELETE DATA { "+a+" "+b+" "+c+" . }");
    auto removed=triplebit::experimental::MemorySession::stage(inserted.store,del,{});
    need(removed.changes.inserted==0&&removed.changes.deleted==1&&full(removed.store)==expected&&
         full(inserted.store)==newer&&full(old)==expected,"removed predicate and both retained pins exact");
}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
void b1_combined_generations() {
    const std::string pred="<urn:adaptive-b1:base>";
    const auto iri=[](char role,unsigned i){
        auto digits=std::to_string(i);
        return "<urn:adaptive-b1:"+std::string(1,role)+std::string(5-digits.size(),'0')+digits+">";
    };
    const auto hub=iri('s',4), object=iri('o',4), neighbor=iri('o',5);
    Rows expected;std::ostringstream data;
    const auto add=[&](const std::string& a,const std::string& b,const std::string& c){
        need(expected.emplace(a,b,c).second,"combined fixture nonduplicate");
        data<<a<<" "<<b<<" "<<c<<" .\n";
    };
    for(unsigned i=0;i<8192;++i)add(iri('s',i),pred,iri('o',i));
    for(unsigned i=0;i<2048;++i){
        const auto p=iri('p',i), extra=iri('e',i);
        add(hub,p,object);add(hub,p,extra);
    }
    need(expected.size()==12288,"combined exact total");
    const auto rdf=data.str();
    triplebit::detail::PostingRankTestAccess::b1_fixture_geometry(rdf,hub,pred,object,neighbor);
    std::istringstream input(rdf);
    auto base=Store::build(input);
    // Two changed existing-ID stages establish the frozen owner at the
    // unchanged threshold, then restore the exact original RDF.
    const auto seed=iri('s',0)+" "+pred+" "+iri('o',1)+" . ";
    std::istringstream seed_add("INSERT DATA { "+seed+"}");
    auto first=triplebit::experimental::MemorySession::stage(base,seed_add,{});
    need(first.changes.inserted==1&&first.changes.deleted==0,"combined seed insert");
    std::istringstream seed_del("DELETE DATA { "+seed+"}");
    auto second=triplebit::experimental::MemorySession::stage(first.store,seed_del,{});
    const auto pinned=second.store;
    need(second.changes.inserted==0&&second.changes.deleted==1&&full(pinned)==expected&&full(base)==expected,
         "combined exact seed restore and old pin");
    const auto before=hub+" "+pred+" "+object+" . ";
    const auto after=hub+" "+pred+" "+neighbor+" . ";
    std::istringstream edit("DELETE DATA { "+before+"}; INSERT DATA { "+after+"}");
    auto next=triplebit::experimental::MemorySession::stage(pinned,edit,{});
    auto wanted=expected;need(wanted.erase({hub,pred,object})==1&&wanted.emplace(hub,pred,neighbor).second,
                               "combined independent edit oracle");
    need(next.changes.deleted==1&&next.changes.inserted==1&&full(next.store)==wanted&&full(pinned)==expected,
         "combined exact B1-eligible stage and old-directory pin");
    auto ask=[&](const Store& store,const std::string& pattern){
        std::istringstream q("ASK WHERE { "+pattern+"}");
        return store.ask(triplebit::parse_query(q));
    };
    need(ask(pinned,before)&&!ask(pinned,after)&&!ask(next.store,before)&&ask(next.store,after),
         "combined actual ASK before and after exact");
    const auto point_degree=[&](const Store& store,const std::string& pattern,
                                const std::set<std::string>& expected_values){
        std::set<std::string> values;
        std::istringstream q("SELECT ?p WHERE { "+pattern+"}");
        std::size_t count=0;
        store.select(triplebit::parse_query(q),[&](const Store::Row& row){
            need(row.size()==1,"combined predicate row width");
            values.emplace(row[0]);++count;
        });
        need(count==values.size()&&values==expected_values,"combined exact variable predicates");
    };
    std::set<std::string> old_predicates{pred},new_predicates;
    for(unsigned i=0;i<2048;++i){old_predicates.insert(iri('p',i));new_predicates.insert(iri('p',i));}
    point_degree(pinned,hub+" ?p "+object,old_predicates);
    point_degree(next.store,hub+" ?p "+object,new_predicates);
    point_degree(next.store,hub+" ?p "+neighbor,{pred});
    std::istringstream inverse("DELETE DATA { "+after+"}; INSERT DATA { "+before+"}");
    auto restored=triplebit::experimental::MemorySession::stage(next.store,inverse,{});
    need(restored.changes.deleted==1&&restored.changes.inserted==1&&full(restored.store)==expected&&
         full(next.store)==wanted&&full(pinned)==expected,"combined inverse and both pins exact");
    std::cout<<"ADAPTIVE_B1_COMBINED_SEMANTICS_EXACT 12288 swaps 2\n";
}
#endif
}
int main(int argc,char** argv) {
    try {
        if(argc==3&&std::string_view(argv[1])=="--write-checkpoint") {write_checkpoint(argv[2]);return 0;}
        if(argc==3&&std::string_view(argv[1])=="--read-checkpoint") {read_checkpoint(argv[2],adaptive_fixture().second);return 0;}
        need(argc==1,"exact direct or cross-mode test invocation");
        triplebit::detail::PostingRankTestAccess::run();
        triplebit::detail::PostingRankTestAccess::fused_range_boundaries();
        generations();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION
        b1_combined_generations();
#endif
        std::cout<<"SPRC_ADAPTIVE_GENERATIONS_EXACT 3\n";
    } catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
