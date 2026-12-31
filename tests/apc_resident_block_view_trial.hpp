#pragma once
#include "apc_block_view_trial.hpp"
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
#include "storage/memory_generation.hpp"
#include <condition_variable>
#include <chrono>
#include <thread>
#endif

// Private actual Graph resident shell. No Store is constructed or exposed.
namespace triplebit::detail {
struct ApcResidentBlockViewTestAccess {
    using Prior=ApcBlockViewTestAccess;
    using Pool=Prior::Pool;
    using Root=Prior::Root;
    using Rows=Prior::Rows;
    using Outcome=Prior::Outcome;
    using Busy=Prior::Busy;
    static constexpr unsigned N=1029;
    static void need(bool x,const char* s){if(!x)throw std::runtime_error(s);}
    static std::string term(unsigned i){return "<urn:apc-shell:n"+std::to_string(i)+">";}
    static std::string predicate(){return term(8);}
    static std::string other(){return "<urn:apc-shell:q>";}
    static std::shared_ptr<const Graph> fixture(){
        std::ostringstream text;
        for(unsigned i=0;i<N;++i){
            const auto j=i==8?17u:i==17?8u:i;
            text<<term(i)<<' '<<predicate()<<' '<<term(j)<<" .\n";
        }
        text<<term(8)<<' '<<other()<<' '<<term(8)<<" .\n";
        std::istringstream in(text.str());auto graph=Graph::build(in);
        graph.freeze_inline_dictionary();
        need(graph.frozen_dictionary_&&graph.dictionary_.empty()&&graph.ids_.empty()&&!graph.apc_read_shell(),"APC private frozen anchor");
        return std::make_shared<const Graph>(std::move(graph));
    }
    static std::shared_ptr<const Graph> shell(const std::shared_ptr<const Root>& root){
        need(root&&root->anchor&&root->so&&root->os&&root->anchor->frozen_dictionary_&&
             !root->anchor->apc_read_shell()&&!root->anchor->on_disk()&&!root->anchor->has_dataset_blanks()&&
             root->anchor->canonical_terms_&&root->anchor->statistics_.empty(),"APC exact typed shell anchor and roots");
        auto graph=std::make_shared<Graph>();
        graph->dictionary_.clear();graph->frozen_dictionary_=root->anchor->frozen_dictionary_;
        graph->triple_count_=root->anchor->triple_count_;graph->canonical_terms_=root->anchor->canonical_terms_;
        auto& view=graph->apc_read_;
        view.root=root;view.anchor=root->anchor.get();view.count=0;view.typed_count=2;
        // Alias the exact validated Payload to the private root owning its
        // BoundBlock and strong Lease. Root owns no alias, so no cycle.
        view.typed[0]={root->predicate,false,root->si,std::shared_ptr<const apc_block_codec::Payload>(root,root->so->payload_)};
        view.typed[1]={root->predicate,true,root->oi,std::shared_ptr<const apc_block_codec::Payload>(root,root->os->payload_)};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        need(view.typed_count==2,"APC exact one-predicate active alias count");
        for(std::size_t i=0;i<view.typed.size();++i){
            const auto& x=view.typed[i];
            if(i<view.typed_count)
                need(x.payload&&!x.payload.owner_before(view.root)&&!view.root.owner_before(x.payload),"APC exact alias root ownership");
            else
                need(!x.predicate&&!x.object_first&&!x.block&&!x.payload&&x.payload.use_count()==0,"APC exact inactive alias entry");
        }
#else
        for(const auto& x:view.typed)
            need(x.payload&&!x.payload.owner_before(view.root)&&!view.root.owner_before(x.payload),"APC exact alias root ownership");
#endif
        const auto& bucket=root->anchor->buckets_.at(root->predicate);
        need(root->si<bucket.so.blocks.size()&&root->oi<bucket.os.blocks.size()&&
             graph->resident_typed_block(root->predicate,false,root->si,bucket.so.blocks[root->si])==root->so->payload_&&
             graph->resident_typed_block(root->predicate,true,root->oi,bucket.os.blocks[root->oi])==root->os->payload_,
             "APC exact typed entries validated before shell exposure");
        need(graph->typed_resident_shell()&&graph->buckets_.empty()&&graph->outgoing_.empty()&&graph->incoming_.empty()&&
             graph->dictionary_.empty()&&graph->ids_.empty()&&!graph->on_disk(),"APC typed shell no graph payload copy");
        return std::shared_ptr<const Graph>(std::move(graph));
    }
    static std::vector<Triple> oracle(const Graph& g,bool changed){
        std::vector<Triple> rows;rows.reserve(N+1);
        const auto p=g.lookup(predicate()),q=g.lookup(other());
        for(unsigned i=0;i<N;++i){
            const auto j=!changed&&i==8?17u:!changed&&i==17?8u:i;
            const auto s=g.lookup(term(i)),o=g.lookup(term(j));
            need(s&&o&&g.term(s)==term(i)&&g.term(o)==term(j),"APC actual lexical anchor IDs");
            rows.push_back({s,p,o});
        }
        const auto a=g.lookup(term(8));rows.push_back({a,q,a});
        return rows;
    }
    static std::vector<Triple> expected(const std::vector<Triple>& oracle,Triple filter,bool os){
        std::vector<Triple> rows;
        for(auto t:oracle)if((!filter[0]||filter[0]==t[0])&&(!filter[1]||filter[1]==t[1])&&(!filter[2]||filter[2]==t[2]))rows.push_back(t);
        std::sort(rows.begin(),rows.end(),[&](const Triple& a,const Triple& b){
            return os?std::tie(a[2],a[1],a[0])<std::tie(b[2],b[1],b[0]):std::tie(a[0],a[1],a[2])<std::tie(b[0],b[1],b[2]);
        });
        return rows;
    }
    static Rows lexical(const Graph& dictionary,const std::vector<Triple>& triples){
        Rows result;for(auto x:triples)need(result.emplace(dictionary.term(x[0]),dictionary.term(x[1]),dictionary.term(x[2])).second,"APC exact unique lexical rows");
        return result;
    }
    static std::vector<Triple> drain(const Graph& g,Triple filter,bool os){
        Graph::Cursor cursor;cursor.reset(g,filter,os);std::vector<Triple> rows;Triple t{};
        while(cursor.next(t)){rows.push_back(t);need(rows.size()<=N+1,"APC private direct cursor cap");}
        return rows;
    }
    static void exact_trial(){
        auto anchor=fixture();const auto p=anchor->lookup(predicate()),q=anchor->lookup(other());
        const auto a=anchor->lookup(term(8)),b=anchor->lookup(term(17)),missing=std::numeric_limits<Id>::max();
        need(p==a&&p&&q&&p!=q&&anchor->size()==N+1,"APC predicate also endpoint exact fixture");
        auto old=oracle(*anchor,false),changed=oracle(*anchor,true);
        auto outcome=std::make_shared<Outcome>();auto pool=Pool::create(outcome);
        auto root=Prior::build(anchor,p,{a,b},{b,a},pool);
        need(root->si==0&&root->oi==0&&pool->snapshot().retained==1,"APC exact one SO/OS slot");
        auto view=shell(root);
        need(view->frozen_dictionary_==anchor->frozen_dictionary_&&view->size()==anchor->size(),"APC exact metadata ownership");
        std::size_t cursor_checks=0,batch_checks=0,describe_checks=0,mask_checks=0,append_checks=0,held_checks=0,refusals=0,metadata_checks=0;
        for(const auto& g:{anchor,view}){
            const auto& ref=g==anchor?old:changed;
            for(bool os:{false,true}){
                const std::array<Id,7> keys{0,a,b,anchor->lookup(term(1023)),anchor->lookup(term(1024)),anchor->lookup(term(1028)),missing};
                const std::array<Id,5> values{0,a,b,anchor->lookup(term(1026)),missing};
                for(Id key:keys)for(Id value:values){
                    if(!key&&value)continue;
                    const Triple filter=os?Triple{value,p,key}:Triple{key,p,value};
                    const auto want=expected(ref,filter,os);
                    auto rows=drain(*g,filter,os);
                    need(rows==want&&lexical(*anchor,rows)==lexical(*anchor,want),"APC actual cursor lexical/order");++cursor_checks;
                    for(std::size_t limit:{1u,7u,8u,64u}){
                        Graph::Cursor c;c.reset(*g,filter,os);Graph::Cursor::Batch batch;std::vector<Triple> actual;
                        while(c.next_batch(batch,limit)){
                            need(batch.size&&batch.size<=limit&&batch.selected==(batch.size==64?~std::uint64_t{0}:(std::uint64_t{1}<<batch.size)-1),"APC exact batch mask");
                            for(std::size_t i=0;i<batch.size;++i)actual.push_back({batch.columns[0][i],batch.columns[1][i],batch.columns[2][i]});
                            need(actual.size()<=N+1,"APC batch output cap");
                        }
                        need(actual==want,"APC actual exact batch rows");++batch_checks;
                    }
                    Graph::Cursor desc,baseline;desc.reset(*g,filter,os);baseline.reset(*anchor,filter,os);
                    const auto now=std::move(desc).describe(),before=std::move(baseline).describe();
                    need(now.so_chunks==before.so_chunks&&now.os_chunks==before.os_chunks,"APC exact immutable topology describe");++describe_checks;
                }
            }
            need(drain(*g,{0,q,0},false)==expected(ref,{0,q,0},false)&&drain(*g,{0,missing,0},false).empty(),"APC q fixed fallback/unknown");
            for(Id pred:{Id{0},p,q,missing}){
                const auto x=g->eager_count(0,pred,0);
                need(x==anchor->eager_count(0,pred,0)&&g->estimate(0,pred,0)==anchor->estimate(0,pred,0),"APC exact count/estimate metadata");++metadata_checks;
            }
            for(Id endpoint:{a,b,missing})for(Id pred:{Id{0},p,q}){
                need(g->eager_count(endpoint,pred,0)==anchor->eager_count(endpoint,pred,0)&&
                     g->eager_count(0,pred,endpoint)==anchor->eager_count(0,pred,endpoint)&&
                     g->estimate(endpoint,pred,b)==anchor->estimate(endpoint,pred,b),"APC exact endpoint metadata");++metadata_checks;
            }
            need(g->eager_predicate_counts(0,0,4,{})==anchor->eager_predicate_counts(0,0,4,{}),"APC exact grouped metadata");++metadata_checks;
            need(g->scan_chunk_count(p)==2&&g->scan_chunk_count(q)==1&&g->scan_chunk_count(0)==3&&g->scan_chunk_count(missing)==0&&
                 g->scan_chunks(p).size()==2&&g->scan_chunks(q).size()==1&&g->scan_chunks(missing).empty(),"APC exact private chunk enumeration");
            const auto chunks=g->scan_chunks(0);need(chunks.size()==3,"APC exact all-p chunk enumeration");
            std::vector<Triple> combined;std::array<std::uint64_t,8> totals{};
            std::size_t first=0;
            const std::array<Id,5> endpoints{0,a,b,anchor->lookup(term(1026)),missing};
            auto p_rows=expected(ref,{0,p,0},false);auto q_rows=expected(ref,{0,q,0},false);
            // Anchor predicate order is sorted IDs; fixture p interned first.
            need(p<q&&p_rows.size()==N&&q_rows.size()==1,"APC actual fixture predicate order");
            for(std::size_t i=0;i<chunks.size();++i){
                const auto& chunk=chunks[i];std::vector<Triple> rows;
                const auto bytes=chunk.append_to(rows);
                const auto length=i==0?1024u:i==1?5u:1u;
                const auto want=i<2?std::vector<Triple>(p_rows.begin()+first,p_rows.begin()+first+length):q_rows;
                need(chunk.predicate()==(i<2?p:q)&&rows==want&&bytes&&rows.size()==length,"APC actual chunk append lexical order");
                if(i<2)first+=length;
                combined.insert(combined.end(),rows.begin(),rows.end());++append_checks;
                for(unsigned masks=0;masks<8;++masks)for(Id s:endpoints)for(Id o:endpoints){
                    const Graph::ScanChunk::Match match{bool(masks&1),bool(masks&2),bool(masks&4),s,o};
                    std::uint64_t expected_count=0;
                    for(const auto& row:want)expected_count+=(!s||row[0]==s)&&(!o||row[2]==o)&&(!(masks&1)||row[0]==row[1])&&(!(masks&2)||row[0]==row[2])&&(!(masks&4)||row[1]==row[2]);
                    QueryProfile::Scan scan{};std::uint64_t batches=0;
                    const auto found=chunk.count_matches(match,scan,batches);
                    need(found==expected_count&&scan.rows==rows.size()&&scan.chunks==1&&scan.decoded_bytes==bytes&&batches==(rows.size()+63)/64,"APC actual count mask, rows, bytes, batches");
                    if(!s&&!o)totals[masks]+=found;
                    ++mask_checks;
                }
            }
            p_rows.insert(p_rows.end(),q_rows.begin(),q_rows.end());
            need(combined==p_rows&&lexical(*anchor,combined)==lexical(*anchor,ref),"APC all-p effective rows exactly");
            const std::array<std::uint64_t,8> old_counts{1030,1,1028,0,1,0,0,0},new_counts{1030,1,1030,1,1,1,1,1};
            need(totals==(g==anchor?old_counts:new_counts),"APC exact changed self-loop/equality count");
        }
        // The special Cursor is fixed-predicate only. Failed reset inert
        // and subsequent reset to another graph never retains a typed block.
        {
            Graph::Cursor cursor;cursor.reset(*view,{0,p,0});Triple row{};need(cursor.next(row),"APC typed cursor started");
            bool rejected=false;try{cursor.reset(*view,{0,0,0});}catch(const std::invalid_argument&){rejected=true;}
            Graph::Cursor::Batch batch;Triple untouched{9,9,9};
            need(rejected&&!cursor.next(untouched)&&untouched==Triple{9,9,9}&&!cursor.next_batch(batch,64),"APC generic variable predicate no output");
            const auto desc=std::move(cursor).describe();need(desc.so_chunks==0&&desc.os_chunks==0,"APC rejected describe inert");++refusals;
            cursor.reset(*view,{0,p,0});Graph::Cursor::OrderedProbe probe;rejected=false;
            try{cursor.seek_ordered_key(probe,a);}catch(const std::invalid_argument&){rejected=true;}
            need(rejected&&!probe.initialized,"APC typed eager disk-only seek refuses");++refusals;
            cursor.reset(*anchor,{a,p,a});need(!cursor.next(row),"APC reset old cross row miss");
            cursor.reset(*view,{a,p,a});need(cursor.next(row)&&row==Triple{a,p,a}&&!cursor.next(row),"APC reset typed self row hit");
            cursor.reset(*view,{0,q,0});need(cursor.next(row)&&row==Triple{a,q,a}&&!cursor.next(row),"APC reset untouched q fallback");
            std::stop_source stop;cursor.reset(*view,{0,p,0});need(cursor.next(row),"APC exact prefix before caller cancellation");
            stop.request_stop();bool cancelled=false;Triple held{9,9,9};
            try{Prior::check(stop.get_token());(void)cursor.next(held);}catch(const std::runtime_error& e){cancelled=std::string_view(e.what())=="query cancelled";}
            need(cancelled&&held==Triple{9,9,9},"APC caller cancelled before next output");++refusals;
        }
        // The Graph shell dies before any held chunk is consumed. All special
        // chunks, including untouched q, strongly retain the exact root.
        auto held=view->scan_chunks(0);need(held.size()==3,"APC held chunk count");
        std::optional<Graph::ScanChunk> typed_copy(held[0]),unchanged_copy(held[2]);
        std::weak_ptr<const Root> weak_root=root;std::weak_ptr<Pool> weak_pool=pool;
        view.reset();root.reset();need(!weak_root.expired()&&pool->snapshot().retained==1,"APC chunks retain root after shell destruction");
        std::vector<Triple> rows;
        for(const auto& c:held){std::vector<Triple> one;(void)c.append_to(one);rows.insert(rows.end(),one.begin(),one.end());++held_checks;}
        need(lexical(*anchor,rows)==lexical(*anchor,changed),"APC detached typed/eager chunks exact");
        held.clear();
        std::size_t move_checks=0;
        auto retain_rvalue=[&](Graph::ScanChunk& source,const Graph::ScanChunk& other,const std::vector<Triple>& want){
            const auto owners=weak_root.use_count();
            need(owners>0,"APC detached rvalue source has root");
            {
                std::optional<Graph::ScanChunk> destination(std::move(source));
                need(weak_root.use_count()==owners+1,"APC detached rvalue construction copies strong root");
                std::vector<Triple> rows;(void)destination->append_to(rows);need(rows==want,"APC rvalue constructed destination exact");
                destination.reset();
            }
            std::vector<Triple> rows;(void)source.append_to(rows);
            need(weak_root.use_count()==owners&&rows==want,"APC rvalue constructed source retained and exact");++move_checks;
            {
                std::optional<Graph::ScanChunk> destination(other);
                need(weak_root.use_count()==owners+1,"APC detached assignment target has root");
                *destination=std::move(source);
                need(weak_root.use_count()==owners+1,"APC detached rvalue assignment copies strong root");
                rows.clear();(void)destination->append_to(rows);need(rows==want,"APC rvalue assigned destination exact");
                destination.reset();
            }
            rows.clear();(void)source.append_to(rows);
            need(weak_root.use_count()==owners&&rows==want,"APC rvalue assigned source retained and exact");++move_checks;
        };
        {auto want=expected(changed,{0,p,0},false);want.resize(1024);retain_rvalue(*typed_copy,*unchanged_copy,want);}
        retain_rvalue(*unchanged_copy,*typed_copy,expected(changed,{0,q,0},false));
        {std::vector<Triple> typed_rows;(void)typed_copy->append_to(typed_rows);
         auto want=expected(changed,{0,p,0},false);want.resize(1024);need(typed_rows==want,"APC detached typed copy exact");++held_checks;}
        typed_copy.reset();
        retain_rvalue(*unchanged_copy,*unchanged_copy,expected(changed,{0,q,0},false));
        need(!weak_root.expired()&&pool->snapshot().retained==1,"APC untouched chunk alone retains typed slab");
        std::shared_ptr<const Pool::Lease> other_lease;
        {auto t=pool->reserve();auto bytes=t.allocate(1,1,1);t.fill(bytes,0x31);t.seal();other_lease=t.publish();}
        bool busy=false;try{(void)pool->reserve();}catch(const Busy&){busy=true;}
        need(busy&&pool->snapshot().retained==2,"APC held chunk prevents third slot");++refusals;
        other_lease.reset();pool.reset();need(!weak_pool.expired(),"APC held anchor chunk keeps pool after external holder");
        {std::vector<Triple> qrows;(void)unchanged_copy->append_to(qrows);need(qrows==expected(changed,{0,q,0},false),"APC detached untouched copy exact");++held_checks;}
        unchanged_copy.reset();
        need(weak_root.expired()&&weak_pool.expired()&&outcome->unmap_ok==1&&outcome->unmap_error==0,"APC final chunk root release unmaps");
        need(lexical(*anchor,drain(*anchor,{0,p,0},false))==lexical(*anchor,expected(old,{0,p,0},false)),"APC old pinned graph remains exact");
        need(cursor_checks==124&&batch_checks==496&&describe_checks==124&&mask_checks==1200&&append_checks==6&&held_checks==5&&move_checks==6&&refusals==4&&metadata_checks==28,"APC exact private actual consumer fixture");
        std::cout<<"APC_RESIDENT_BLOCK_VIEW_REFERENCE "<<cursor_checks<<' '<<batch_checks<<' '<<describe_checks<<' '<<mask_checks<<' '<<append_checks<<' '<<held_checks<<' '<<move_checks<<' '<<refusals<<' '<<metadata_checks
                 <<" private actual Graph consumers only; no Store owner or timing\n";
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
    using TypedOwner=experimental::MemoryGenerationOwner;
    using OwnerPatch=TypedOwner::TypedPatchCustody;
    using OwnerRoot=TypedOwner::TypedRootCustody;
    static std::shared_ptr<const Graph> owner_shell(const std::shared_ptr<const OwnerRoot>& root){
        need(root&&root->anchor&&root->count>=1&&root->count<=2&&root->anchor->frozen_dictionary_&&
             !root->anchor->apc_read_shell()&&!root->anchor->on_disk()&&!root->anchor->has_dataset_blanks()&&
             root->anchor->canonical_terms_&&root->anchor->statistics_.empty(),"APC owner exact anchor");
        auto graph=std::make_shared<Graph>();
        graph->dictionary_.clear();graph->frozen_dictionary_=root->anchor->frozen_dictionary_;
        graph->triple_count_=root->anchor->triple_count_;graph->canonical_terms_=root->anchor->canonical_terms_;
        auto& view=graph->apc_read_;view.root=root;view.anchor=root->anchor.get();view.count=0;view.typed_count=2*root->count;
        std::array<std::size_t,2> order{0,1};
        for(std::size_t i=0;i<root->count;++i)need(root->patches[i]&&root->patches[i]->logical&&
             root->patches[i]->physical&&root->patches[i]->payload[0]&&root->patches[i]->payload[1],"APC owner exact patch custody");
        if(root->count==2&&root->patches[1]->predicate<root->patches[0]->predicate)std::swap(order[0],order[1]);
        for(std::size_t i=0;i<root->count;++i){
            const auto& r=*root->patches[order[i]];
            need(r.payload[0]&&r.payload[1]&&r.predicate&&(i==0||view.typed[2*i-2].predicate<r.predicate),"APC owner exact distinct predicate pairs");
            view.typed[2*i]={r.predicate,false,r.blocks[0],std::shared_ptr<const apc_block_codec::Payload>(root,r.payload[0].get())};
            view.typed[2*i+1]={r.predicate,true,r.blocks[1],std::shared_ptr<const apc_block_codec::Payload>(root,r.payload[1].get())};
        }
        for(std::size_t i=0;i<view.typed_count;++i){
            const auto& x=view.typed[i];const auto& b=root->anchor->buckets_.at(x.predicate);
            const auto& direction=x.object_first?b.os:b.so;
            need(x.block<direction.blocks.size()&&
                 graph->resident_typed_block(x.predicate,x.object_first,x.block,direction.blocks[x.block])==x.payload.get(),
                 "APC owner all exact aliases validated");
        }
        need(graph->buckets_.empty()&&graph->incoming_.empty()&&graph->outgoing_.empty()&&
             graph->dictionary_.empty()&&graph->ids_.empty()&&graph->frozen_dictionary_==root->anchor->frozen_dictionary_,
             "APC owner shell no graph payload copy");
        return std::shared_ptr<const Graph>(std::move(graph));
    }
    static std::string owner_term(unsigned pred,unsigned i){
        return "<urn:apc-typed-owner:"+std::to_string(pred)+":n"+std::to_string(i)+">";
    }
    static std::string owner_pred(unsigned p){return "<urn:apc-typed-owner:p"+std::to_string(p)+">";}
    static Rows owner_oracle(unsigned mask){
        Rows rows;
        for(unsigned p=0;p<3;++p)for(unsigned i=0;i<(p<2?1029u:6144u);++i){
            const auto j=(p<2&&!(mask&(1u<<p)))?(i==8?17u:i==17?8u:i):i;
            need(rows.emplace(owner_term(p,i),owner_pred(p),owner_term(p,j)).second,"APC owner independent unique lexical oracle");
        }
        return rows;
    }
    static std::shared_ptr<const Graph> owner_anchor(){
        // Deliberately write input in index order (the existing graph builder
        // determines canonical IDs). Independent oracle is a lexical set.
        std::ostringstream text;
        for(unsigned p=0;p<3;++p)for(unsigned i=0;i<(p<2?1029u:6144u);++i){
            const auto j=p<2?(i==8?17u:i==17?8u:i):i;
            text<<owner_term(p,i)<<' '<<owner_pred(p)<<' '<<owner_term(p,j)<<" .\n";
        }
        std::istringstream in(text.str());auto g=Graph::build(in);g.freeze_inline_dictionary();
        need(g.size()==8202&&g.dictionary_view().size()<=65536&&g.buckets_.size()==3&&g.frozen_dictionary_&&
             g.dictionary_.empty()&&g.ids_.empty()&&g.statistics_.empty()&&!g.apc_read_shell()&&!g.on_disk()&&
             !g.has_dataset_blanks()&&g.canonical_terms_&&!g.wal_terms_.size()&&!g.disk_changes_.size()&&!g.disk_insertions_&&!g.overlay_estimates_,
             "APC typed owner bounded concrete frozen anchor");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        need(!g.frozen_endpoints_&&g.incoming_overrides_.empty(),"APC owner inline endpoint metadata");
#endif
        return std::make_shared<const Graph>(std::move(g));
    }
    static std::string owner_request(unsigned p,unsigned i=8,unsigned j=17){
        const auto a=owner_term(p,i),b=owner_term(p,j),pred=owner_pred(p);
        return "DELETE DATA { "+a+" "+pred+" "+b+" . "+b+" "+pred+" "+a+
               " . }; INSERT DATA { "+a+" "+pred+" "+a+" . "+b+" "+pred+" "+b+" . }";
    }
    static bool owner_contains(const Graph& g,Triple row){
        Graph::Cursor cursor;cursor.reset(g,row);Triple actual{};
        if(!cursor.next(actual))return false;
        need(actual==row&&!cursor.next(actual),"APC owner exact point membership");return true;
    }
    static TypedOwner::BridgeScope owner_parse(const TypedOwner::BridgeTicket& ticket,std::stop_token stop={}){
        Prior::check(stop);need(ticket.base&&ticket.base->typed_anchor,"APC owner exact typed ticket");
        const auto& g=*ticket.base->store.graph_;
        std::istringstream in{std::string(ticket.requested)};
        const auto ops=parse_updates(in,UpdateTargets::SingleGraph,4*1024*1024);
        if(ops.size()!=2)throw std::invalid_argument("APC typed owner requires two DATA operations");
        for(const auto& op:ops){
            Prior::check(stop);
            if(op.action!=UpdateOperation::Action::Modify||!op.data_clause||op.where||!op.read_graph.empty()||
               op.reads_named||op.writes.size()!=1||!op.writes.begin()->first.empty()||op.silent||
               op.scope!=UpdateOperation::Scope::Graph)
                throw std::invalid_argument("APC typed owner exact default DATA");
        }
        const auto& a=ops[0].writes.begin()->second;const auto& b=ops[1].writes.begin()->second;
        if(a.remove.size()!=2||!a.insert.empty()||!b.remove.empty()||b.insert.size()!=2)
            throw std::invalid_argument("APC typed owner exact two deletes/inserts");
        const auto id=[&](const Query::Term& t){
            const auto& s=t.text;
            if(t.variable||s.size()<3||s.size()>256||s.front()!='<'||s.back()!='>'||
               std::any_of(s.begin()+1,s.end()-1,[](unsigned char c){return c<=32||c>=127;}))return Id{};
            const auto found=g.lookup(s);return found&&g.term(found)==s?found:Id{};
        };
        const auto triple=[&](const Query::Pattern& p){return Triple{id(p.subject),id(p.predicate),id(p.object)};};
        const auto x=triple(a.remove[0]),y=triple(a.remove[1]),z=triple(b.insert[0]),w=triple(b.insert[1]);
        if(!x[0]||!x[1]||!x[2]||!y[0]||!y[2]||x[1]!=y[1]||x[0]==y[0]||x[2]==y[2]||
           z!=Triple{x[0],x[1],y[2]}||w!=Triple{y[0],x[1],x[2]})
            throw std::invalid_argument("APC typed owner exact degree-preserving cross swap");
        Prior::check(stop);
        if(!owner_contains(g,x)||!owner_contains(g,y)||owner_contains(g,z)||owner_contains(g,w))
            throw std::invalid_argument("APC typed owner exact old/new membership");
        return {x[1],x[2],y[2],x[0],y[0]};
    }
    struct OwnerCandidate {
        std::shared_ptr<TypedOwner::BridgeLease> lease;
        std::shared_ptr<const OwnerRoot> root;
        std::shared_ptr<const TypedOwner::Generation> image;
    };
    static OwnerCandidate owner_build(TypedOwner& owner,const TypedOwner::BridgeTicket& ticket,
          const std::shared_ptr<const Graph>& anchor,const std::shared_ptr<Pool>& pool,
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
          const std::shared_ptr<const OwnerRoot>& previous,std::stop_token stop={},bool fail_after_physical=false,bool defer_ready=false,
          const char** diagnostic_stage=nullptr){
#else
          const std::shared_ptr<const OwnerRoot>& previous,std::stop_token stop={},bool fail_after_physical=false,bool defer_ready=false){
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
        if(diagnostic_stage)*diagnostic_stage="writer-parse";
#endif
        const auto scope=owner_parse(ticket,stop);
        const auto& base=*ticket.base->store.graph_;
        need(ticket.base->typed_anchor==anchor.get()&&base.frozen_dictionary_==anchor->frozen_dictionary_&&
             ticket.base->version.revision==(previous?previous->count:0)&&
             (previous?(base.apc_read_.root.get()==previous.get()&&previous->anchor==anchor):(&base==anchor.get())),
             "APC owner private exact admitted predecessor");
        if(previous)for(std::size_t i=0;i<previous->count;++i)
            need(previous->patches[i]->predicate!=scope.predicate,"APC owner retry unchanged predicate dependency");
        const auto a=Pair{scope.subject_a,scope.removed},b=Pair{scope.subject_b,scope.inserted};
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
        if(diagnostic_stage)*diagnostic_stage="writer-logical-lease";
#endif
        auto lease=std::make_shared<TypedOwner::BridgeLease>(owner.bridge_ledger_);
        owner.bridge_register(ticket,scope,lease,stop);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
        auto physical=Prior::build_bounded(anchor,scope.predicate,a,b,pool,stop,diagnostic_stage);
        if(diagnostic_stage)*diagnostic_stage="writer-custody";
#else
        auto physical=Prior::build(anchor,scope.predicate,a,b,pool,stop);
#endif
        if(fail_after_physical)throw std::bad_alloc(); // exact private fault after sealed slot
        need(physical->anchor==anchor&&physical->predicate==scope.predicate&&physical->so&&physical->os,
             "APC typed exact physical custody source");
        auto patch=std::make_shared<const OwnerPatch>(OwnerPatch{lease,physical,scope.predicate,{physical->si,physical->oi},
            {std::shared_ptr<const apc_block_codec::Payload>(physical,physical->so->payload_),
             std::shared_ptr<const apc_block_codec::Payload>(physical,physical->os->payload_)}});
        physical.reset();
        OwnerRoot r{anchor,{},1};
        if(previous){need(previous->count==1,"APC owner exact finite second patch");r.patches=previous->patches;r.count=2;}
        r.patches[r.count-1]=std::move(patch);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
        auto root=std::make_shared<const OwnerRoot>(std::move(r));
        if(diagnostic_stage)*diagnostic_stage="writer-shell";
        auto graph=owner_shell(root);
#else
        auto root=std::make_shared<const OwnerRoot>(std::move(r));auto graph=owner_shell(root);
#endif
        need(graph->size()==base.size()&&owner_contains(*graph,{scope.subject_a,scope.predicate,scope.inserted})&&
             owner_contains(*graph,{scope.subject_b,scope.predicate,scope.removed})&&
             !owner_contains(*graph,{scope.subject_a,scope.predicate,scope.removed})&&
             !owner_contains(*graph,{scope.subject_b,scope.predicate,scope.inserted}),"APC owner sealed candidate exact private membership");
        auto next=ticket.base->version;++next.revision;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
        if(diagnostic_stage)*diagnostic_stage="writer-generation";
#endif
        auto image=std::make_shared<const TypedOwner::Generation>(TypedOwner::Generation{Store(graph),next,anchor.get(),
            TypedOwner::Generation::TypedCertificate{ticket.base,scope.predicate,scope.subject_a,scope.subject_b,scope.removed,scope.inserted,root->count},root});
        Prior::check(stop);if(!defer_ready)owner.bridge_ready(ticket,image);
        return {std::move(lease),std::move(root),std::move(image)};
    }
    static std::shared_ptr<const TypedOwner::Generation> wrong_owner_lease(
        const OwnerCandidate& candidate,std::size_t index,const std::shared_ptr<TypedOwner::BridgeLedger>& ledger){
        OwnerRoot r=*candidate.root;
        need(index<r.count&&r.patches[index],"APC malformed custody target");
        OwnerPatch p=*r.patches[index];p.logical=std::make_shared<TypedOwner::BridgeLease>(ledger);
        r.patches[index]=std::make_shared<const OwnerPatch>(std::move(p));
        auto root=std::make_shared<const OwnerRoot>(std::move(r));
        auto graph=owner_shell(root);
        return std::make_shared<const TypedOwner::Generation>(TypedOwner::Generation{
            Store(graph),candidate.image->version,candidate.image->typed_anchor,candidate.image->typed_certificate,root});
    }
    static Rows owner_read(const Graph& g){
        std::vector<Triple> rows;for(const auto& c:g.scan_chunks(0)){(void)c.append_to(rows);need(rows.size()<=8202,"APC owner bounded all-p scan");}
        need(rows.size()==8202,"APC owner exact all-p count");return lexical(g,rows);
    }
    static bool owner_check(const Graph& g,unsigned mask,std::size_t& fixed_checks){
        const auto want=owner_oracle(mask);
        if(owner_read(g)!=want)return false;
        for(unsigned p:{0u,1u}){
            const auto pred=owner_pred(p);Rows filtered;
            for(const auto& row:want)if(std::get<1>(row)==pred)filtered.insert(row);
            for(bool os:{false,true}){
                auto rows=drain(g,{0,g.lookup(pred),0},os);
                if(lexical(g,rows)!=filtered||!std::is_sorted(rows.begin(),rows.end(),[&](const Triple& a,const Triple& b){
                    return os?std::tie(a[2],a[1],a[0])<std::tie(b[2],b[1],b[0]):std::tie(a[0],a[1],a[2])<std::tie(b[0],b[1],b[2]);}))return false;
                ++fixed_checks;
            }
        }
        return true;
    }
    static const Graph& owner_read_pin(const TypedOwner::ReadPin& pin){
        return *TypedOwner::typed_pin_generation(pin).store.graph_;
    }
    static void typed_owner_trial(){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
        Prior::bounded_plan_reference_trial();
#endif
        std::size_t bursts=0,overlaps=0,acks=0,stales=0,retries=0,read_checks=0,fixed_checks=0,certificate_checks=0,custody_checks=0,refusals=0,cleanup=0;
        for(unsigned winner:{0u,1u}){
            auto anchor=owner_anchor();const std::array<std::string,2> requests{owner_request(0),owner_request(1)};
            const auto loser=1-winner;
            auto outcome=std::make_shared<Outcome>();auto pool=Pool::create(outcome);
            TypedOwner::Limits limits;limits.readers=3;limits.generations=3;limits.graph_triples=16384;
            auto owner=std::unique_ptr<TypedOwner>(new TypedOwner(limits,Store(anchor),anchor.get(),TypedOwner::TypedTag{}));
            auto ledger=owner->bridge_ledger_;
            const auto initial=owner->version();auto old_pin=owner->pin();
            need(initial.revision==0&&owner_check(owner_read_pin(old_pin),0,fixed_checks),"APC typed owner old actual pin");++read_checks;
            const auto generic_refused=[&](const TypedOwner::ReadPin& pin){
                bool refused=false;unsigned emitted=0;
                try{pin.select("not parsed",[&](const Store::Row&){++emitted;});}catch(const std::invalid_argument& e){refused=std::string_view(e.what())=="APC typed owner generic read refused";}
                need(refused&&!emitted,"APC typed owner generic SELECT before parse/output");++refusals;
                refused=false;try{(void)pin.ask("not parsed");}catch(const std::invalid_argument& e){refused=std::string_view(e.what())=="APC typed owner generic read refused";}
                need(refused,"APC typed owner generic ASK before parse");++refusals;
            };
            generic_refused(old_pin);
            bool refused=false;try{(void)owner->update("not parsed",initial);}catch(const std::invalid_argument& e){refused=std::string_view(e.what())=="APC bridge owner forbids ordinary update";}
            need(refused,"APC typed owner ordinary update refuses");++refusals;
            // Exact malformed shape: valid parser but not the fixed DATA pair.
            {const std::string bad="INSERT DATA { "+owner_term(0,0)+" "+owner_pred(0)+" "+owner_term(0,0)+" . }";
             auto ticket=owner->bridge_reserve(bad,initial,{});refused=false;
             try{(void)owner_parse(ticket);}catch(const std::invalid_argument&){refused=true;}
             need(refused,"APC typed malformed before physical slot");++refusals;owner->bridge_retire(ticket);owner->bridge_destroyed(ticket);}
            // Cancelled after actual full private candidate Ready: no publication.
            {auto ticket=owner->bridge_reserve(requests[0],initial,{});auto candidate=owner_build(*owner,ticket,anchor,pool,{}, {},false,true);
             {const auto& c=*candidate.image->typed_certificate;
              const TypedOwner::BridgeScope scope{c.predicate,c.object_a,c.object_b,c.subject_a,c.subject_b};
              need(TypedOwner::typed_candidate(ticket.base,candidate.image,scope,1,candidate.lease),"APC typed genuine sealed certificate");++certificate_checks;
              auto tampered=c;tampered.patches=2;
              auto bad=std::make_shared<const TypedOwner::Generation>(TypedOwner::Generation{candidate.image->store,candidate.image->version,anchor.get(),tampered,candidate.root});
              need(!TypedOwner::typed_candidate(ticket.base,bad,scope,1,candidate.lease),"APC typed wrong patch count certificate");++certificate_checks;
              tampered=c;tampered.predecessor.reset();
              bad=std::make_shared<const TypedOwner::Generation>(TypedOwner::Generation{candidate.image->store,candidate.image->version,anchor.get(),tampered,candidate.root});
              need(!TypedOwner::typed_candidate(ticket.base,bad,scope,1,candidate.lease),"APC typed wrong predecessor certificate");++certificate_checks;
              auto wrong=scope;std::swap(wrong.subject_a,wrong.subject_b);
              need(!TypedOwner::typed_candidate(ticket.base,candidate.image,wrong,1,candidate.lease),"APC typed wrong scope certificate");++certificate_checks;
              // Real Building slot: otherwise exact Graph/root but new logical lease is not registered.
              auto wrong_new=wrong_owner_lease(candidate,0,ledger);
              refused=false;try{owner->bridge_ready(ticket,wrong_new);}catch(const std::logic_error& e){refused=std::string_view(e.what())=="APC bridge exact typed candidate provenance";}
              need(refused&&owner->version()==initial&&pool->snapshot().retained==1&&owner->bridge_snapshot().reserved_credit==TypedOwner::bridge_ticket_credit,
                   "APC typed Ready rejects wrong new logical custody");++custody_checks;
              // Foreign predecessor has exact same Store/version but different owner.
              auto foreign=std::make_shared<const TypedOwner::Generation>(*ticket.base);
              tampered=c;tampered.predecessor=foreign;
              bad=std::make_shared<const TypedOwner::Generation>(TypedOwner::Generation{candidate.image->store,candidate.image->version,anchor.get(),tampered,candidate.root});
              refused=false;try{owner->bridge_ready(ticket,bad);}catch(const std::logic_error& e){refused=std::string_view(e.what())=="APC bridge exact typed candidate provenance";}
              need(refused&&owner->version()==initial,"APC typed Ready rejects foreign predecessor owner");++custody_checks;
              bad.reset();foreign.reset();
              owner->bridge_ready(ticket,candidate.image);
              refused=false;try{(void)owner->bridge_publish(ticket,wrong_new,candidate.lease,{});}catch(const std::logic_error& e){refused=std::string_view(e.what())=="APC bridge typed slot owner identity";}
              need(refused&&owner->version()==initial&&owner->bridge_snapshot().retained_credit==0,"APC typed final rejects wrong new candidate");++custody_checks;
              std::weak_ptr<const OwnerRoot> weak_bad=wrong_new->typed_root;wrong_new.reset();
              need(weak_bad.expired()&&pool->snapshot().retained==1&&owner->bridge_snapshot().reserved_credit==TypedOwner::bridge_ticket_credit,
                   "APC typed rejected custody destroyed while real candidate stays charged");}
             std::stop_source stop;stop.request_stop();refused=false;
             try{(void)owner->bridge_publish(ticket,candidate.image,candidate.lease,stop.get_token());}
             catch(const std::runtime_error& e){refused=std::string_view(e.what())=="query cancelled";}
             need(refused&&owner->version()==initial,"APC typed cancel before publication");++refusals;
             owner->bridge_retire(ticket);candidate={};owner->bridge_destroyed(ticket);
             need(pool->snapshot().retained==0,"APC typed cancelled physical root destroyed");++cleanup;}
            // Exact admission stop-first and foreign epoch before parse.
            {std::stop_source stop;stop.request_stop();auto wrong=initial;wrong.epoch[0]^=1;
             refused=false;try{(void)owner->bridge_reserve("not parsed",wrong,stop.get_token());}
             catch(const std::runtime_error& e){refused=std::string_view(e.what())=="query cancelled";}
             need(refused,"APC typed stop-first admission");++refusals;
             refused=false;try{(void)owner->bridge_reserve("not parsed",wrong,{});}catch(const TypedOwner::Stale&){refused=true;}
             need(refused,"APC typed foreign epoch stale");++refusals;}
            // Same predicate and endpoints cannot be registered concurrently.
            {auto t0=owner->bridge_reserve(requests[0],initial,{});auto t1=owner->bridge_reserve(requests[0],initial,{});
             auto first=owner_build(*owner,t0,anchor,pool,{});
             refused=false;try{(void)owner_build(*owner,t1,anchor,pool,{});}catch(const std::invalid_argument& e){refused=std::string_view(e.what())=="APC bridge pending scope conflict";}
             need(refused&&pool->snapshot().retained==1,"APC typed exact pending scope conflict before slot");++refusals;
             owner->bridge_retire(t1);owner->bridge_destroyed(t1);
             owner->bridge_retire(t0);first={};owner->bridge_destroyed(t0);
             need(pool->snapshot().retained==0,"APC typed conflict candidate cleanup");++cleanup;}
            // Build a valid cross-swap whose old rows lie in separate blocks;
            // reject the actual two-block replacement before physical reservation.
            {const auto p=anchor->lookup(owner_pred(0));const auto& bucket=anchor->buckets_.at(p);
             const auto old=Prior::decode_direction(bucket.so,false,{});const auto a=old.front(),b=old.back();
             need(a.first!=b.first&&a.second!=b.second,"APC typed split endpoint identity");
             const auto row=[&](Pair x){return std::string(anchor->term(x.first))+" "+owner_pred(0)+" "+std::string(anchor->term(x.second))+" . ";};
             const std::string split="DELETE DATA { "+row(a)+row(b)+"}; INSERT DATA { "+row({a.first,b.second})+row({b.first,a.second})+"}";
             auto ticket=owner->bridge_reserve(split,initial,{});refused=false;
             try{(void)owner_build(*owner,ticket,anchor,pool,{});}catch(const std::invalid_argument& e){refused=std::string_view(e.what())=="APC view more than one changed block per direction";}
             need(refused&&pool->snapshot().retained==0&&pool->snapshot().reserved==0,"APC typed split refuses before physical slot");++refusals;
             owner->bridge_retire(ticket);owner->bridge_destroyed(ticket);}
            // Actual independently exhausted physical capacity, with a logical
            // owner ticket already admitted. Refuse and dispose logical custody.
            {auto slot0=pool->reserve();auto slot1=pool->reserve();
             auto ticket=owner->bridge_reserve(requests[0],initial,{});refused=false;
             try{(void)owner_build(*owner,ticket,anchor,pool,{});}catch(const Busy&){refused=true;}
             need(refused&&pool->snapshot().retained==0&&pool->snapshot().reserved==2,"APC typed actual physical Busy with logical ticket");++refusals;
             owner->bridge_retire(ticket);owner->bridge_destroyed(ticket);}
            // Physical root is actually sealed/published to the private slot,
            // but never Owner Ready. Throw and observe physical then logical release.
            {auto ticket=owner->bridge_reserve(requests[0],initial,{});refused=false;
             try{(void)owner_build(*owner,ticket,anchor,pool,{}, {},true);}catch(const std::bad_alloc&){refused=true;}
             need(refused&&owner->version()==initial&&pool->snapshot().retained==0,"APC typed sealed slot fault rollback before Owner Ready");++refusals;
             owner->bridge_retire(ticket);owner->bridge_destroyed(ticket);++cleanup;}
            need(owner->bridge_snapshot().pending==0&&owner->bridge_snapshot().retained_credit==0&&
                 owner->bridge_snapshot().reserved_credit==0&&pool->snapshot().retained==0&&pool->snapshot().reserved==0,
                 "APC typed clean before burst");
            std::mutex mu;std::condition_variable cv;bool held=false,finish=false,abort=false,won=false;
            std::array<bool,2> ready{},stale{};std::array<std::thread::id,2> ids{};
            std::array<std::exception_ptr,3> errors{};
            std::exception_ptr first_concrete;
            unsigned first_actor=3;const char* first_stage=nullptr;
            const auto fail=[&](unsigned i,const char* stage){
                const auto error=std::current_exception();bool peer=false;
                try{std::rethrow_exception(error);}catch(const std::runtime_error& e){
                    peer=std::string_view(e.what())=="APC typed owner peer aborted";
                }catch(...){}
                std::lock_guard lock(mu);errors[i]=error;
                if(!peer&&!first_concrete){first_concrete=error;first_actor=i;first_stage=stage;}
                abort=true;cv.notify_all();
            };
            const auto wait=[&](std::unique_lock<std::mutex>& lock,auto pred){
                if(!cv.wait_for(lock,std::chrono::seconds(10),[&]{return abort||pred();}))
                    throw std::runtime_error("APC typed owner barrier timeout");
                if(abort)throw std::runtime_error("APC typed owner peer aborted");
            };
            std::jthread reader([&]{
                const char* stage="reader-open";
                try{
                    const auto& g=owner_read_pin(old_pin);Graph::Cursor cursor;const auto p=g.lookup(owner_pred(0));
                    cursor.reset(g,{0,p,0});Triple row{};std::vector<Triple> rows;
                    need(cursor.next(row),"APC typed old reader first row");rows.push_back(row);
                    stage="reader-wait";
                    {std::unique_lock lock(mu);held=true;cv.notify_all();wait(lock,[&]{return finish;});}
                    stage="reader-drain";
                    while(cursor.next(row)){rows.push_back(row);need(rows.size()<=1029,"APC typed old reader cap");}
                    Rows expected_rows;for(const auto& x:owner_oracle(0))if(std::get<1>(x)==owner_pred(0))expected_rows.insert(x);
                    need(lexical(g,rows)==expected_rows,"APC typed held old reader exact");
                }catch(...){fail(2,stage);}
            });
            std::optional<TypedOwner::ReadPin> first_pin,final_pin;
            std::shared_ptr<const OwnerRoot> first_root,final_root;
            std::array<std::uint64_t,2> stale_epochs{};std::size_t stale_slot=2;
            try{
                {std::unique_lock lock(mu);wait(lock,[&]{return held;});}
                {
                    auto t0=owner->bridge_reserve(requests[0],initial,{});auto t1=owner->bridge_reserve(requests[1],initial,{});
                    std::array<TypedOwner::BridgeTicket*,2> tickets{&t0,&t1};
                    std::array<OwnerCandidate,2> candidates;
                    const auto worker=[&](unsigned i){
                        const char* stage="writer-build";
                        try{
                            ids[i]=std::this_thread::get_id();auto& ticket=*tickets[i];
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
                            candidates[i]=owner_build(*owner,ticket,anchor,pool,{}, {},false,false,&stage);
#else
                            candidates[i]=owner_build(*owner,ticket,anchor,pool,{});
#endif
                            stage="writer-wait";
                            {std::unique_lock lock(mu);ready[i]=true;cv.notify_all();wait(lock,[&]{return ready[0]&&ready[1]&&(i==winner||won);});}
                            stage="writer-publish";
                            if(i==winner){
                                const auto result=owner->bridge_publish(ticket,candidates[i].image,candidates[i].lease,{});
                                need(result.previous==initial&&result.current.revision==1&&result.current.epoch==initial.epoch&&
                                     result.changes.deleted==2&&result.changes.inserted==2,"APC typed exact V1 ACK");
                                std::lock_guard lock(mu);won=true;cv.notify_all();
                            }else{
                                std::stop_source stop;stop.request_stop();
                                try{(void)owner->bridge_publish(ticket,candidates[i].image,candidates[i].lease,stop.get_token());}
                                catch(const TypedOwner::Stale&){stale[i]=true;}
                                need(stale[i],"APC typed stale before cancellation");stage="writer-retire";owner->bridge_retire(ticket);
                            }
                        }catch(...){fail(i,stage);}
                    };
                    std::jthread a,b;
                    try{a=std::jthread(worker,0);b=std::jthread(worker,1);a.join();b.join();}
                    catch(...){std::lock_guard lock(mu);abort=true;cv.notify_all();throw;}
                    {std::exception_ptr error;{std::lock_guard lock(mu);error=first_concrete;}if(error)std::rethrow_exception(error);}
                    for(unsigned i:{winner,loser})if(errors[i])std::rethrow_exception(errors[i]);
                    need(ids[0]!=ids[1]&&ready[0]&&ready[1]&&won&&stale[loser]&&pool->snapshot().retained==2,
                         "APC typed actual simultaneous private candidates, one V1 winner");
                    {std::lock_guard lock(mu);if(errors[2])std::rethrow_exception(errors[2]);}
                    ++overlaps;++acks;++stales;
                    first_root=candidates[winner].root;first_pin.emplace(owner->pin());
                    need(owner_check(owner_read_pin(*first_pin),1u<<winner,fixed_checks),"APC typed exact V1 pin");++read_checks;
                    refused=false;try{(void)pool->reserve();}catch(const Busy&){refused=true;}
                    need(refused,"APC typed actual third physical slot Busy");++refusals;
                    refused=false;try{(void)owner->bridge_reserve(requests[loser],owner->version(),{});}catch(const TypedOwner::Busy&){refused=true;}
                    need(refused,"APC typed actual third owner ticket Busy");++refusals;
                    const std::weak_ptr<const OwnerRoot> stale_root=candidates[loser].root;
                    const std::weak_ptr<const TypedOwner::Generation> stale_image=candidates[loser].image;
                    stale_epochs=pool->snapshot().epochs;
                    candidates[loser]={};
                    {const auto s=pool->snapshot();for(std::size_t i=0;i<2;++i)if(s.phases[i]==Pool::Phase::Free)stale_slot=i;}
                    need(stale_slot<2&&stale_root.expired()&&stale_image.expired()&&pool->snapshot().retained==1,"APC typed stale root/slot destroyed before ticket release");++cleanup;
                    owner->bridge_destroyed(*tickets[loser]);
                    need(owner->bridge_snapshot().pending==1&&owner->bridge_snapshot().reserved_credit==TypedOwner::bridge_ticket_credit,
                         "APC typed stale credit still reserved");
                    candidates[winner]={};owner->bridge_destroyed(*tickets[winner]);
                }
                need(owner->bridge_snapshot().pending==0&&owner->bridge_snapshot().retained_credit==TypedOwner::bridge_ticket_credit,
                     "APC typed logical release after actual stale physical destruction");
                refused=false;try{(void)owner->bridge_reserve(requests[loser],initial,{});}catch(const TypedOwner::Stale&){refused=true;}
                need(refused,"APC typed explicit V0 retry Stale");++stales;
                const auto expected_version=owner->version();
                {
                    auto ticket=owner->bridge_reserve(requests[loser],expected_version,{});
                    {auto candidate=owner_build(*owner,ticket,anchor,pool,first_root,{},false,true);
                     {auto wrong_old=wrong_owner_lease(candidate,0,ledger);
                      refused=false;try{owner->bridge_ready(ticket,wrong_old);}catch(const std::logic_error& e){refused=std::string_view(e.what())=="APC bridge exact typed candidate provenance";}
                      need(refused&&owner->version()==expected_version&&pool->snapshot().retained==2&&
                           owner->bridge_snapshot().retained_credit==TypedOwner::bridge_ticket_credit&&
                           owner->bridge_snapshot().reserved_credit==TypedOwner::bridge_ticket_credit,
                           "APC typed Ready rejects wrong carried logical custody");++custody_checks;
                      owner->bridge_ready(ticket,candidate.image);
                      refused=false;try{(void)owner->bridge_publish(ticket,wrong_old,candidate.lease,{});}catch(const std::logic_error& e){refused=std::string_view(e.what())=="APC bridge typed slot owner identity";}
                      need(refused&&owner->version()==expected_version,"APC typed final rejects wrong carried candidate");++custody_checks;
                      std::weak_ptr<const OwnerRoot> weak_bad=wrong_old->typed_root;wrong_old.reset();
                      need(weak_bad.expired()&&pool->snapshot().retained==2&&owner->bridge_snapshot().retained_credit==TypedOwner::bridge_ticket_credit&&
                           owner->bridge_snapshot().reserved_credit==TypedOwner::bridge_ticket_credit,
                           "APC typed malformed carry cleanup preserves exact live custody");}
                     const auto s=pool->snapshot();need(stale_slot<2&&s.epochs[stale_slot]>stale_epochs[stale_slot]&&s.epochs[1-stale_slot]==stale_epochs[1-stale_slot],"APC typed retry exact fresh physical epoch");
                     auto result=owner->bridge_publish(ticket,candidate.image,candidate.lease,{});
                     need(result.previous==expected_version&&result.current.revision==2&&result.current.epoch==initial.epoch&&
                          result.changes.deleted==2&&result.changes.inserted==2,"APC typed exact V2 ACK");
                     final_root=candidate.root;++acks;++retries;}
                    owner->bridge_destroyed(ticket);
                }
                final_pin.emplace(owner->pin());
                need(owner_check(owner_read_pin(*final_pin),3,fixed_checks)&&owner_check(owner_read_pin(*first_pin),1u<<winner,fixed_checks),
                     "APC typed V1 and V2 held actual pins exact");read_checks+=2;
                generic_refused(*final_pin);
                {Graph::Cursor cursor;refused=false;try{cursor.reset(owner_read_pin(*final_pin),{0,0,0});}catch(const std::invalid_argument&){refused=true;}
                 Triple untouched{9,9,9};need(refused&&!cursor.next(untouched)&&untouched==Triple{9,9,9},"APC typed V2 generic cursor refusal before rows");++refusals;}
                need(owner->bridge_snapshot().retained_credit==2*TypedOwner::bridge_ticket_credit&&
                     owner->bridge_snapshot().retained_generations==3&&pool->snapshot().retained==2,
                     "APC typed owner credits+physical slots and exact three generation pins");
                {std::lock_guard lock(mu);finish=true;cv.notify_all();}
                reader.join();if(errors[2])std::rethrow_exception(errors[2]);++read_checks;
            }catch(...){
                const auto own=std::current_exception();
                {std::lock_guard lock(mu);abort=true;cv.notify_all();}
                if(reader.joinable())reader.join();
                std::exception_ptr error;unsigned actor=3;const char* stage=nullptr;
                {std::lock_guard lock(mu);error=first_concrete;actor=first_actor;stage=first_stage;}
                if(error){
                    std::cerr<<"APC_TYPED_OWNER_FIRST_CONCRETE "<<actor<<' '<<stage<<'\n';
                    std::rethrow_exception(error);
                }
                std::rethrow_exception(own);
            }
            // The current V2 itself owns BOTH patches; old-reader retirement alone
            // cannot make capacity reusable. Detached unchanged chunk retains both.
            auto chunks=owner_read_pin(*final_pin).scan_chunks(owner_read_pin(*final_pin).lookup(owner_pred(2)));
            need(!chunks.empty(),"APC typed owner untouched chunks");auto detached=chunks.front();chunks.clear();
            first_root.reset();final_root.reset();first_pin.reset();
            refused=false;try{(void)owner->bridge_reserve(requests[0],owner->version(),{});}catch(const TypedOwner::Busy&){refused=true;}
            need(refused&&pool->snapshot().retained==2,"APC typed finite patch cap remains after first release");++refusals;
            owner.reset();final_pin.reset();
            need(pool->snapshot().retained==2&&ledger->retained==2*TypedOwner::bridge_ticket_credit,
                 "APC typed untouched detached chunk retains both physical and logical leases");
            std::weak_ptr<Pool> weak=pool;pool.reset();need(!weak.expired(),"APC typed detached root outlives owner and pool holder");
            {std::vector<Triple> rows;(void)detached.append_to(rows);need(rows.size()==1024,"APC typed detached untouched row count");
             for(const auto& row:rows)need(anchor->term(row[1])==owner_pred(2)&&row[0]==row[2],"APC typed detached untouched lexical rows");++read_checks;}
            // Explicitly release detached descriptor while the old V0 pin is still live.
            {auto old_chunk=anchor->scan_chunks(anchor->lookup(owner_pred(2))).front();detached=old_chunk;}
            need(weak.expired()&&outcome->unmap_ok==1&&outcome->unmap_error==0&&ledger->retained==0&&ledger->reserved==0,
                 "APC typed owner final root releases physical then logical credit");++cleanup;
            need(owner_check(owner_read_pin(old_pin),0,fixed_checks),"APC typed old pin outlives owner exact");++read_checks;++bursts;
        }
        need(bursts==2&&overlaps==2&&acks==4&&stales==4&&retries==2&&read_checks==14&&fixed_checks==40&&certificate_checks==8&&custody_checks==10&&refusals==34&&cleanup==10,
             "APC typed owner exact finite burst receipt");
        std::cout<<"APC_TYPED_OWNER_REFERENCE "<<bursts<<' '<<overlaps<<' '<<acks<<' '<<stales<<' '<<retries<<' '<<read_checks<<' '<<fixed_checks<<' '<<certificate_checks<<' '<<custody_checks<<' '<<refusals<<' '<<cleanup
                 <<" private finite same-graph burst only; no public query or timing\n";
    }
#ifdef TRIPLEBIT_PRIVATE_APC_FINITE_WRITE_TRIAL
#include "apc_finite_write_trial.inc"
#endif
#endif
};
} // namespace triplebit::detail
