#pragma once
#include "apc_block_view_trial.hpp"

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
        for(const auto& x:view.typed)
            need(x.payload&&!x.payload.owner_before(view.root)&&!view.root.owner_before(x.payload),"APC exact alias root ownership");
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
};
} // namespace triplebit::detail
