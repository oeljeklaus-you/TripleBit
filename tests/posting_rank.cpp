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
    static void run() {
        using Entry = std::pair<Id,Id>;
        constexpr Id max=std::numeric_limits<Id>::max();
        constexpr auto tag=std::uint64_t{1}<<63;
        std::size_t checked=0, compressed=0, tagged=0, sparse=0, untagged=0;
        std::size_t directories=0, directory_records=0;
        constexpr bool enabled =
#ifdef TRIPLEBIT_EXPERIMENTAL_POSTING_RANK_CHECKPOINTS
            true;
#else
            false;
#endif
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
                if (flagged) {
                    ++tagged;
                    check(p.bits.size()<entries.size()*sizeof(Id),"compressed budget");
                    check(p.bits.size()>=4,"exact footer");
                    stream=0;
                    for (unsigned i=0;i<4;++i) stream|=std::uint32_t(p.bits[p.bits.size()-4+i])<<(8*i);
                    check(stream>=256 && stream+(1+(stream-1)/64)*8+4==p.bits.size(),"stream length and trailer");
                    const auto read_u32=[&](std::size_t offset) {
                        std::uint32_t value=0;
                        check(offset+4<=p.bits.size(),"record bounds");
                        for(unsigned i=0;i<4;++i) value|=std::uint32_t(p.bits[offset+i])<<(8*i);
                        return value;
                    };
                    std::uint64_t group=p.first_group & ~tag;
                    std::size_t records=0;
                    for(std::size_t i=0;i<stream;++i) {
                        if(i%64==0) {
                            const auto off=stream+records*8;
                            const auto rank=std::lower_bound(entries.begin(),entries.end(),group*7,
                                [](auto e,std::uint64_t threshold){return e.first<threshold;})-entries.begin();
                            check(read_u32(off)==group && read_u32(off+4)==static_cast<std::size_t>(rank),
                                  "every record group and exact oracle prefix rank");
                            // Probe both sides of every checkpoint even if it starts a zero fill.
                            const auto pivot=group*7;
                            for(auto x:{pivot-1,pivot,pivot+6,pivot+7}) if(x<=max) {
                                auto found=std::lower_bound(entries.begin(),entries.end(),x,
                                    [](auto e,std::uint64_t id){return e.first<id;});
                                check(p.degree(static_cast<Id>(x))==(found!=entries.end()&&found->first==x?found->second:Id{}),
                                      "checkpoint boundary exact degree");
                                ++checked;
                            }
                            ++records;
                        }
                        const auto code=p.bits[i];
                        group+=code<128?1U:code&63U;
                    }
                    check(records==(1+(stream-1)/64),"exact checkpoint count");
                } else ++untagged;
            }
#ifndef TRIPLEBIT_EXPERIMENTAL_POSTING_RANK_CHECKPOINTS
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
#endif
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
#ifdef TRIPLEBIT_EXPERIMENTAL_POSTING_RANK_CHECKPOINTS
        check(tagged>0 && sparse>0 && untagged>0,"feature plus both fallbacks covered");
#else
        check(tagged==0 && sparse>0 && untagged>0,"default unchanged");
#endif
#ifdef TRIPLEBIT_TEST_POSTING_WORK_COUNTERS
        {
            struct BaselineLayout {std::size_t byte=0,entry=0;std::uint64_t group=0,ones_end=0;unsigned literal=0;};
            static_assert(sizeof(Graph::Posting::Iterator)==sizeof(BaselineLayout));
            static_assert(alignof(Graph::Posting::Iterator)==alignof(BaselineLayout));
            using It=Graph::Posting::Iterator;
            auto report=[](const char* label){
                const auto w=It::iterator_work;
                std::cout<<"SPRC_ITERATOR_WORK "<<label<<" sparse "<<w.sparse_next<<" start "<<w.compressed_start
                         <<" footer "<<w.footer<<" codes "<<w.codes<<" emitted "<<w.emitted<<" eof "<<w.eof
                         <<" iterator_bytes "<<sizeof(It)<<" cursor_bytes "<<sizeof(Graph::Cursor)<<"\n";
                return w;
            };
            for(unsigned n:{16U,1024U}) {
                Graph::Posting p;
                for(unsigned i=0;i<n;++i) p.entries.emplace_back(7*i+1,i+1);
                p.seal();check(!p.bits.empty(),"iterator control compressed");
                It::iterator_work={};It it;
                for(unsigned i=0;i<n;++i)check(it.next(p)==7*i+1,"iterator exact cached stream");
                check(it.next(p)==0&&it.next(p)==0,"cached repeated EOF no trailer");
                const auto w=report(n==16?"untagged":"tagged_eligible");
                check(w.sparse_next==0&&w.compressed_start==1&&w.codes==n&&w.emitted==n&&w.eof==2&&w.footer==(enabled&&n>=256?1U:0U),"exact iterator work");
                if(enabled)check(it.entry==n,"compressed entry stores exact stream end");
                auto copy=p;It::iterator_work={};It fresh;
                for(unsigned i=0;i<n;++i)check(fresh.next(copy)==7*i+1,"fresh copied iterator exact");
                check(fresh.next(copy)==0,"fresh copy terminal");
                const auto w2=report("fresh_copy");
                check(w2.codes==n&&w2.emitted==n&&w2.eof==1,"fresh copied iterator work");
            }
            Graph::Posting sparse;
            sparse.entries={{1,2},{99,3}};sparse.seal();
            It::iterator_work={};It it;
            check(it.next(sparse)==1&&it.next(sparse)==99&&it.next(sparse)==0&&it.next(sparse)==0,"sparse repeated EOF");
            const auto w=report("sparse");
            check(w.sparse_next==4&&w.compressed_start==0&&w.codes==0&&w.footer==0&&w.emitted==2&&w.eof==2,"sparse work");
        }
#endif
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
}
int main(int argc,char** argv) {
    try {
        if(argc==3&&std::string_view(argv[1])=="--write-checkpoint") {write_checkpoint(argv[2]);return 0;}
        if(argc==3&&std::string_view(argv[1])=="--read-checkpoint") {read_checkpoint(argv[2],adaptive_fixture().second);return 0;}
        need(argc==1,"exact direct or cross-mode test invocation");
        triplebit::detail::PostingRankTestAccess::run();
        generations();
        std::cout<<"SPRC_ADAPTIVE_GENERATIONS_EXACT 3\n";
    } catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
