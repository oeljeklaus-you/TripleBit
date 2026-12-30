#pragma once
// Internal opt-in bounded existence propagation. No persisted or shared index.
#include "storage/graph.hpp"
#include "ree_test.hpp"
#include <algorithm>
#include <array>
#include <memory>
#include <new>
#include <span>
#include <string_view>

namespace triplebit::detail {

inline bool try_ree_root_distinct(const Graph& graph,const Query& q,
        const std::function<void(const Store::Row&)>& emit,std::stop_token stop,std::size_t workers){
    using ree_test::Work;
    const auto add=[](std::uint64_t Work::*field,std::uint64_t n=1){ree_test::add(field,n);};
    constexpr unsigned nodes_cap=7,edges_cap=6,none=nodes_cap,support_cap=4096;
    constexpr std::uint64_t scan_cap=262144, sample_cap=1024, probe_cap=32768;
    const auto check=[&]{if(stop.stop_requested())throw std::runtime_error("query cancelled");};
    // The public parser lowers this exact group to Query::patterns. Complex
    // algebra, explicit profile/explain, and workers!=1 keep the old path.
    if(workers!=1 || !graph.ree_eligible_eager() || q.form!=Query::Form::Select ||
        !q.distinct || q.group || q.has_dataset_clause() || q.projection.size()!=1 ||
        q.patterns.size()<2 || q.patterns.size()>edges_cap || q.limit || q.offset ||
        !q.order.empty() || !q.aggregates.empty() || !q.group_by.empty() ||
        !q.group_expressions.empty() || !q.having.empty() || q.trailing_values ||
        !q.select_expressions.empty() || !q.construct_template.empty() || !q.describe_iris.empty())return false;
    check();add(&Work::attempted);
    const auto reject=[&](std::uint64_t Work::*reason){add(&Work::fallback);add(reason);return false;};
    const auto name_ok=[](std::string_view s){return !s.empty()&&!s.starts_with('@');};
    if(!name_ok(q.projection.front()))return reject(&Work::shape_reject);
    struct Edge{unsigned s=0,o=0;Id predicate=0;std::uint64_t rows=0;};
    const unsigned ec=static_cast<unsigned>(q.patterns.size());
    std::array<Edge,edges_cap> edges{};
    std::array<std::string_view,nodes_cap> names{};
    unsigned nc=1;names[0]=q.projection.front();
    const auto node=[&](std::string_view name){
        for(unsigned i=0;i<nc;++i)if(names[i]==name)return i;
        if(nc==nodes_cap)return none;
        names[nc]=name;return nc++;
    };
    // Finish lexical shape validation before touching graph metadata.
    for(unsigned i=0;i<ec;++i){
        check();const auto& [s,p,o]=q.patterns[i];
        if(!s.variable||!o.variable||s.text==o.text||!name_ok(s.text)||!name_ok(o.text)||
           p.variable||p.text.size()<2||!p.text.starts_with('<')||!p.text.ends_with('>'))
            return reject(&Work::shape_reject);
        auto& e=edges[i];e.s=node(s.text);e.o=node(o.text);
        if(e.s==none||e.o==none)return reject(&Work::shape_reject);
    }
    if(nc!=ec+1)return reject(&Work::shape_reject);
    // Connected tree rooted at projection. Reject repeated pairs, cycles and
    // disconnected components even when predicate names coincide.
    std::array<unsigned,nodes_cap> parent{},parent_edge{},order{};
    parent.fill(none);parent_edge.fill(edges_cap);parent[0]=0;
    std::array<std::array<unsigned,edges_cap>,nodes_cap> child{};
    std::array<unsigned,nodes_cap> child_count{};
    unsigned visited=1;order[0]=0;
    for(unsigned i=0;i<visited;++i){
        const unsigned n=order[i];
        for(unsigned k=0;k<ec;++k){
            const auto& e=edges[k];
            if(e.s!=n&&e.o!=n)continue;
            if(k==parent_edge[n])continue;
            const unsigned other=e.s==n?e.o:e.s;
            if(parent[other]!=none)return reject(&Work::shape_reject);
            parent[other]=n;parent_edge[other]=k;order[visited++]=other;
            child[n][child_count[n]++]=k;
        }
    }
    if(visited!=nc||child_count[0]<2)return reject(&Work::shape_reject);
    // Count the exact canonical predicate relation once per logical edge,
    // after shape validation. Repeated predicates across distinct edges
    // remain distinct logical incidences, regardless of orientation.
    std::uint64_t total_rows=0;
    for(unsigned i=0;i<ec;++i){
        check();auto& e=edges[i];add(&Work::metadata_lookups);
        e.predicate=graph.lookup(q.patterns[i].predicate.text);
        if(!e.predicate)return reject(&Work::shape_reject);
        e.rows=graph.eager_count(0,e.predicate,0);
        if(!e.rows||e.rows>scan_cap-sample_cap-total_rows)return reject(&Work::cap_reject);
        total_rows+=e.rows;
    }
    // Necessary condition of the unchanged root sample: choose any eight
    // distinct qualifying keys. Each needs >=4 rows in >=2 logical edges.
    // Each edge can contribute at most min(8, floor(rows / 4)) incidences,
    // and the driver must have >=8 rows just to observe eight keys.
    // This is only a safe rejection, never sufficient for admission.
    std::uint64_t min_driver=scan_cap;
    unsigned capacity=0;
    for(unsigned j=0;j<child_count[0];++j){
        const auto rows=edges[child[0][j]].rows;
        min_driver=std::min(min_driver,rows);
        capacity=std::min(16u,capacity+static_cast<unsigned>(std::min<std::uint64_t>(8,rows/4)));
    }
    if(min_driver<8||capacity<16)return reject(&Work::incidence_bound_reject);
    const auto other_node=[&](unsigned n,const Edge&e){return e.s==n?e.o:e.s;};
    // Choose an exact minimum-row driver for every rooted subtree.
    for(unsigned n=0;n<nc;++n)
        std::sort(child[n].begin(),child[n].begin()+child_count[n],[&](unsigned x,unsigned y){
            return edges[x].rows!=edges[y].rows?edges[x].rows<edges[y].rows:x<y;
        });
    // Distinct supported parents are a subset of the minimum driver's
    // relation. Its exact row count is a conservative upper bound on
    // support cardinality; avoid a late expensive cap fallback. Large
    // highly duplicated drivers intentionally remain ordinary.
    for(unsigned n=0;n<nc;++n){
        check();
        if(child_count[n]&&edges[child[n][0]].rows>support_cap)
            return reject(&Work::driver_bound_reject);
    }
    std::uint64_t reads=0,probes=0;
    bool wide=false;
    const auto degree=[&](unsigned n,const Edge&e,Id id,std::uint64_t& value){
        check();
        if(probes==probe_cap)return false;
        ++probes;add(&Work::group_probes);
        const bool reversed=e.o==n;
        if(graph.eager_predicate_count_bound(reversed?0:id,reversed?id:0)>7){wide=true;return false;}
        add(&Work::degree_probes);
        value=graph.eager_count(reversed?0:id,e.predicate,reversed?id:0);
        return true;
    };
    // Small fixed prefix admits only a naturally branching root with observed
    // high fanout in at least two independent child edges. This is a heuristic,
    // never a correctness premise. Low/no overlap or wide WAH stays ordinary.
    {
        const auto& e=edges[child[0][0]];Graph::Cursor scan;
        scan.reset(graph,{0,e.predicate,0},e.o==0);
        Triple row{};Id previous=0;unsigned keys=0,qualifying=0;
        while(keys<16&&reads<sample_cap){
            check();if(!scan.next(row))break;
            ++reads;add(&Work::sample_rows);
            const Id key=row[e.o==0?2:0];if(!key||key<previous)throw std::logic_error("REE ordered root sample");
            if(key==previous)continue;
            previous=key;++keys;
            unsigned high=0;
            for(unsigned j=0;j<child_count[0];++j){
                std::uint64_t d=0;
                if(!degree(0,edges[child[0][j]],key,d))
                    return reject(wide?&Work::wide_reject:&Work::cap_reject);
                high+=d>=4;
            }
            if(high>=2)++qualifying;
        }
        if(qualifying<8)return reject(&Work::sample_reject);
    }
    add(&Work::admitted);
    // One bounded query-local slab; only initialized prefixes are observed.
    // All failure paths release it before invoking the ordinary evaluator.
    std::unique_ptr<Id[]> slab;
    try{slab.reset(new Id[nc*support_cap]);}
    catch(const std::bad_alloc&){return reject(&Work::cap_reject);}
    std::array<unsigned,nodes_cap> sizes{};
    const auto data=[&](unsigned n){return slab.get()+n*support_cap;};
    const auto supported=[&](unsigned n,Id id){
        if(!child_count[n])return true;
        add(&Work::support_membership);
        return std::binary_search(data(n),data(n)+sizes[n],id);
    };
    for(unsigned z=visited;z>0;--z){
        check();const unsigned n=order[z-1];if(!child_count[n])continue;
        auto* dst=data(n);unsigned len=0;
        for(unsigned j=0;j<child_count[n];++j){
            const auto& e=edges[child[n][j]];const auto c=other_node(n,e);
            if((child_count[c]&&!sizes[c])||(j&&!len)){len=0;break;}
            if(j&&!child_count[c]){
                unsigned write=0;
                for(unsigned r=0;r<len;++r){
                    std::uint64_t d=0;const Id id=dst[r];
                    if(!degree(n,e,id,d))return reject(wide?&Work::wide_reject:&Work::cap_reject);
                    if(d)dst[write++]=id;
                }
                len=write;continue;
            }
            Graph::Cursor scan;scan.reset(graph,{0,e.predicate,0},e.o==n);
            Triple row{};Id prior=0,accepted=0;
            unsigned read=0,write=0;
            // Driver: produce unique sorted parent IDs. Internal peer:
            // merge-intersect candidates in place, writing only at/before
            // read. Child membership is exact, no witness count or Cartesian.
            while(!j||read<len){
                check();if(reads==scan_cap)return reject(&Work::cap_reject);
                if(!scan.next(row))break;
                ++reads;add(&Work::scan_rows);
                const Id key=row[e.o==n?2:0],value=row[e.o==n?0:2];
                if(!key||!value||key<prior)throw std::logic_error("REE ordered support scan");
                prior=key;
                if(j){
                    while(read<len&&dst[read]<key)++read;
                    if(read==len)break;
                    if(dst[read]!=key)continue;
                }else if(key==accepted)continue;
                if(!supported(c,value))continue;
                if(write==support_cap)return reject(&Work::cap_reject);
                dst[write++]=key;accepted=key;
                if(j)++read;
            }
            len=write;
            ree_test::peak(len);
        }
        sizes[n]=len;
    }
    check();add(&Work::completed);
    // The one projected variable is guaranteed bound and IDs map to the
    // canonical eager term dictionary. No partial emission before admission.
    Store::Row row(1);
    for(unsigned i=0;i<sizes[0];++i){check();row[0]=graph.term(data(0)[i]);emit(row);add(&Work::emitted);}
    check();return true;
}

}
