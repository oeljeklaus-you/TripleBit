#include "storage/graph.hpp"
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
    static void run() {
        using Entry = std::pair<Id,Id>;
        constexpr Id max=std::numeric_limits<Id>::max();
        constexpr auto tag=std::uint64_t{1}<<63;
        std::size_t checked=0, compressed=0, tagged=0, sparse=0, untagged=0;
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
        const auto qualify=[&](std::vector<Entry> entries) {
            Graph::Posting p;
            p.entries=entries;
            for (auto e:entries) p.total+=e.second;
            p.seal();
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
            Graph::Posting p;
            for (unsigned i=0;i<1024;++i) p.entries.emplace_back(7*(i+8)+1,i+1);
            p.seal();
            check(!p.bits.empty(),"work fixture compressed");
            const auto degree_case=[&](const char* label, Id key, Id want) {
                Graph::Posting::degree_work={};
                check(p.degree(key)==want,"work witness exact degree");
                const auto w=Graph::Posting::degree_work;
                std::cout<<"SPRC_DEGREE_WORK "<<label<<" sparse "<<w.sparse<<" before "<<w.before_first
                         <<" linear "<<w.linear<<" prefix "<<w.prefix<<" seek "<<w.seek
                         <<" footer "<<w.footer<<" group "<<w.checkpoint_group<<" rank "<<w.checkpoint_rank
                         <<" codes "<<w.codes<<"\n";
                return w;
            };
            const auto before=degree_case("before_first",0,0);
            check(before.before_first==1&&before.codes==0&&before.footer==0,"before first no access");
            const auto first=degree_case("first",57,1);
            const auto last_prefix=degree_case("prefix_last",7*(8+63)+1,64);
            const auto c1=degree_case("checkpoint1_equal",7*(8+64)+1,65);
            const auto c1miss=degree_case("checkpoint1_miss",7*(8+64)+2,0);
            if(enabled) {
                check(first.prefix==1&&first.codes==1&&first.footer==0&&first.seek==0,"first exact no footer");
                check(last_prefix.prefix==1&&last_prefix.codes==64&&last_prefix.footer==0&&last_prefix.checkpoint_rank==0,"prefix end no footer");
                for(const auto& w:{c1,c1miss})check(w.seek==1&&w.footer==1&&w.checkpoint_group>=1&&w.checkpoint_rank==1&&w.codes==1&&w.prefix==0,"strict C1 seek");
            } else {
                check(first.linear==1&&first.codes==1&&last_prefix.linear==1&&last_prefix.codes==64,"baseline scan prefix");
                for(const auto& w:{c1,c1miss})check(w.linear==1&&w.codes==65&&w.footer==0&&w.seek==0,"baseline C1 scan");
            }
            Graph::Posting sparse;
            sparse.entries={{1,2},{99,3}};sparse.seal();
            Graph::Posting::degree_work={};check(sparse.degree(1)==2,"sparse exact");
            check(Graph::Posting::degree_work.sparse==1&&Graph::Posting::degree_work.codes==0&&Graph::Posting::degree_work.footer==0,"sparse control work");
            Graph::Posting short_posting;
            for(unsigned i=0;i<16;++i) short_posting.entries.emplace_back(7*i+1,i+1);
            short_posting.seal();Graph::Posting::degree_work={};
            check(short_posting.degree(7*15+1)==16,"untagged exact");
            check(Graph::Posting::degree_work.linear==1&&Graph::Posting::degree_work.codes==16&&Graph::Posting::degree_work.footer==0,"untagged control no footer");
        }
#endif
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
        std::cout<<"POSTING_RANK_EXACT "<<checked<<" compressed "<<compressed<<" tagged "<<tagged<<" sparse "<<sparse<<" untagged "<<untagged<<"\n";
    }
};
}
int main() {
    try {triplebit::detail::PostingRankTestAccess::run();}
    catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
