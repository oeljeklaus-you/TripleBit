#pragma once
#include "apc_payload_pool_reference.hpp"
#include "storage/graph.hpp"
#include "storage/apc_block_view_range.hpp"
#include <algorithm>
#include <iostream>
#include <functional>
#include <map>
#include <set>
#include <sstream>
#include <tuple>
#include <vector>

// Stand-alone private typed traversal; never constructs a Store or exposes
// a special Graph to generic query/planning/scan-chunk consumers.
namespace triplebit::detail {
struct ApcBlockViewTestAccess {
    using Pool=experimental::apc_pool_reference::Pool;
    using Outcome=experimental::apc_pool_reference::Outcome;
    using Busy=experimental::apc_pool_reference::Busy;
    using Invalid=experimental::apc_pool_reference::Invalid;
    using Row=std::tuple<std::string,std::string,std::string>;
    using Rows=std::set<Row>;
    using PairRows=std::vector<Pair>;
    static void need(bool v,const char* s){if(!v)throw std::runtime_error(s);}
    static void check(std::stop_token stop){if(stop.stop_requested())throw std::runtime_error("query cancelled");}
    static PairRows orient(PairRows rows,bool os){
        if(os)for(auto& x:rows)std::swap(x.first,x.second);
        std::sort(rows.begin(),rows.end());return rows;
    }
    static std::map<Id,std::size_t> degrees(const PairRows& rows){
        std::map<Id,std::size_t> result;for(auto x:rows)++result[x.first];return result;
    }
    static PairRows decode_direction(const Graph::Direction& d,bool os,std::stop_token stop){
        PairRows rows;rows.reserve(1029);
        need(d.blocks.size()==2,"APC view exact two-block topology");
        for(std::size_t block=0;block<d.blocks.size();++block){
            const auto& b=d.blocks[block];
            std::size_t offset=0;need(b.size==(block==0?1024u:5u)&&b.object_first==os&&b.restarts.size()==(b.size+7)/8&&!b.bytes.empty(),"APC view exact anchor partition/orientation/restarts");
            const auto first=rows.size();
            for(std::size_t i=0;i<b.size;++i){
                check(stop);
                if(i%8==0)need(b.restarts.at(i/8)==offset,"APC view anchor restart");
                rows.push_back(b.decode(offset));
                need(rows.size()<=1029&&(rows.size()==1||rows[rows.size()-2]<rows.back()),"APC view exact anchor order");
            }
            need(rows[first].first==b.min_key&&rows.back().first==b.max_key&&offset==b.bytes.size(),"APC view anchor metadata");
        }
        return rows;
    }
    struct Change {std::size_t index{};PairRows rows;};
    struct Plan {Change so,os;};
    static Change select_change(const Graph::Direction& d,const PairRows& next,bool os){
        std::optional<Change> change;
        std::size_t first=0;
        for(std::size_t i=0;i<d.blocks.size();++i){
            const auto& b=d.blocks[i];need(first<=next.size()&&b.size<=next.size()-first,"APC view exact partition count");
            auto old=PairRows{};old.reserve(b.size);std::size_t offset=0;
            for(std::size_t row=0;row<b.size;++row)old.push_back(b.decode(offset));
            const auto last=first+b.size;
            need(b.object_first==os&&b.size&&next[first].first==b.min_key&&next[last-1].first==b.max_key,"APC view unchanged header envelope");
            if(!std::equal(old.begin(),old.end(),next.begin()+first,next.begin()+last)){
                if(change)throw std::invalid_argument("APC view more than one changed block per direction");
                if((first&&!(next[first-1]<next[first]))||(last<next.size()&&!(next[last-1]<next[last])))
                    throw std::invalid_argument("APC view split boundary");
                change.emplace(Change{i,PairRows(next.begin()+first,next.begin()+last)});
            }
            first=last;
        }
        need(first==next.size(),"APC view complete partition");
        if(!change)throw std::invalid_argument("APC view no changed block");
        return std::move(*change);
    }
    static Plan admit(const Graph& g,Id p,Pair a,Pair b,std::stop_token stop={}){
        check(stop);
        if(!p||g.on_disk()||g.has_dataset_blanks()||g.apc_read_shell()||!g.canonical_terms_||
           !g.statistics_.empty()||g.disk_changes_.size()||g.disk_insertions_||g.overlay_estimates_)
            throw std::invalid_argument("APC private fixed eager anchor scope");
        const auto it=g.buckets_.find(p);
        if(it==g.buckets_.end()||it->second.size!=1029||a==b||!a.first||!a.second||!b.first||!b.second||
           a.first==b.first||a.second==b.second)throw std::invalid_argument("APC exact cross-swap scope");
        const auto& bucket=it->second;
        auto so=decode_direction(bucket.so,false,stop),os=decode_direction(bucket.os,true,stop);
        need(so.size()==1029&&os==orient(so,true),"APC old both directions exact");
        const Pair c{a.first,b.second},d{b.first,a.second};
        if(!std::binary_search(so.begin(),so.end(),a)||!std::binary_search(so.begin(),so.end(),b)||
           std::binary_search(so.begin(),so.end(),c)||std::binary_search(so.begin(),so.end(),d))
            throw std::invalid_argument("APC missing or duplicate cross-swap");
        auto next=so;next.erase(std::lower_bound(next.begin(),next.end(),a));next.erase(std::lower_bound(next.begin(),next.end(),b));
        next.push_back(c);next.push_back(d);std::sort(next.begin(),next.end());
        auto next_os=orient(next,true);
        need(next.size()==so.size()&&std::adjacent_find(next.begin(),next.end(),std::greater_equal<>{})==next.end()&&
             degrees(next)==degrees(so)&&degrees(next_os)==degrees(os),"APC exact degree-preserving cross-swap");
        for(bool incoming:{false,true})for(const auto& [key,count]:degrees(incoming?os:so)){
            check(stop);const auto* entry=g.posting(incoming?g.incoming_:g.outgoing_,key);
            need(entry&&entry->degree(p)==count,"APC exact anchor per-predicate posting degree");
        }
        auto result=Plan{select_change(bucket.so,next,false),select_change(bucket.os,next_os,true)};
        check(stop);return result;
    }
    struct Root {
        std::shared_ptr<const Graph> anchor;
        Id predicate{};
        std::size_t si{},oi{};
        std::unique_ptr<const Pool::BoundBlock> so,os;
    };
    static std::shared_ptr<const Root> build(std::shared_ptr<const Graph> anchor,Id p,Pair a,Pair b,
                                            const std::shared_ptr<Pool>& pool,std::stop_token stop={}){
        auto plan=admit(*anchor,p,a,b,stop);check(stop);
        auto ticket=pool->reserve();
        auto so=ticket.build_codec(plan.so.rows,false,stop);
        auto os=ticket.build_codec(plan.os.rows,true,stop);
        check(stop);ticket.seal();check(stop);auto lease=ticket.publish();
        auto sv=Pool::bind_codec(lease,so),ov=Pool::bind_codec(lease,os);
        need(sv->size()==plan.so.rows.size()&&ov->size()==plan.os.rows.size()&&!sv->object_first()&&ov->object_first(),"APC actual immutable typed orientation");
        for(std::size_t i=0;i<plan.so.rows.size();++i){check(stop);need(sv->at(i)==plan.so.rows[i],"APC direct typed SO");}
        for(std::size_t i=0;i<plan.os.rows.size();++i){check(stop);need(ov->at(i)==plan.os.rows[i],"APC direct typed OS");}
        auto root=std::make_shared<const Root>(Root{std::move(anchor),p,plan.so.index,plan.os.index,std::move(sv),std::move(ov)});
        check(stop);return root;
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
#error prior private typed owner required
#endif
    static constexpr std::size_t bounded_rows=1029;
    using FixedRows=std::array<Pair,bounded_rows>;
    struct BoundedScratch {FixedRows old_so{},old_os{},next_so{},next_os{};};
    static_assert(sizeof(BoundedScratch)<=65536,"APC bounded patch row scratch ceiling");
    struct BoundedChange {std::size_t index{},first{},count{};};
    struct BoundedPlan {BoundedChange so,os;};
    struct BoundedEvidence {
        std::size_t decoded{},transpose_pairs{},posting_runs{},compared{},shifts{},changed{};
    };
    template<bool Instrument=false>
    static void decode_fixed(const Graph::Direction& d,bool os,FixedRows& rows,std::stop_token stop,BoundedEvidence* evidence){
        need(d.blocks.size()==2,"APC view exact two-block topology");
        std::size_t count=0;
        for(std::size_t block=0;block<d.blocks.size();++block){
            const auto& b=d.blocks[block];std::size_t offset=0;
            need(b.size==(block==0?1024u:5u)&&b.object_first==os&&b.restarts.size()==(b.size+7)/8&&!b.bytes.empty(),"APC view exact anchor partition/orientation/restarts");
            const auto first=count;
            for(std::size_t i=0;i<b.size;++i){
                check(stop);need(count<rows.size(),"APC bounded exact row capacity");
                if(i%8==0)need(b.restarts.at(i/8)==offset,"APC view anchor restart");
                auto pair=b.decode(offset);
                need(count==0||rows[count-1]<pair,"APC view exact anchor order");
                rows[count++]=pair;
                if constexpr(Instrument)++evidence->decoded;
            }
            need(rows[first].first==b.min_key&&rows[count-1].first==b.max_key&&offset==b.bytes.size(),"APC view anchor metadata");
        }
        need(count==rows.size(),"APC bounded exact complete direction");
    }
    static bool fixed_has(const FixedRows& rows,Pair x){return std::binary_search(rows.begin(),rows.end(),x);}
    template<bool Instrument=false>
    static void fixed_replace(FixedRows& rows,Pair old,Pair next,std::stop_token stop,BoundedEvidence* evidence){
        check(stop);need(old.first==next.first&&old!=next,"APC bounded local same-key replacement");
        const auto it=std::lower_bound(rows.begin(),rows.end(),old);
        if(it==rows.end()||*it!=old||fixed_has(rows,next))throw std::invalid_argument("APC missing or duplicate cross-swap");
        std::size_t i=static_cast<std::size_t>(it-rows.begin());
        if(old<next){
            while(i+1<rows.size()&&rows[i+1]<next){
                check(stop);need(rows[i+1].first==old.first,"APC bounded local run forward");
                rows[i]=rows[i+1];++i;if constexpr(Instrument)++evidence->shifts;
            }
        }else{
            while(i&&next<rows[i-1]){
                check(stop);need(rows[i-1].first==old.first,"APC bounded local run backward");
                rows[i]=rows[i-1];--i;if constexpr(Instrument)++evidence->shifts;
            }
        }
        check(stop);rows[i]=next;
    }
    template<bool Instrument=false>
    static void fixed_degrees(const Graph& g,Id p,const FixedRows& old,const FixedRows& next,bool incoming,
                              std::stop_token stop,BoundedEvidence* evidence){
        std::size_t begin=0;
        while(begin<old.size()){
            check(stop);const auto key=old[begin].first;std::size_t end=begin+1;
            while(end<old.size()&&old[end].first==key){check(stop);++end;}
            for(std::size_t i=begin;i<end;++i){
                check(stop);
                need(next[i].first==key&&(i==0||next[i-1]<next[i]),"APC exact degree-preserving cross-swap");
            }
            const auto* entry=g.posting(incoming?g.incoming_:g.outgoing_,key);
            need(entry&&entry->degree(p)==end-begin,"APC exact anchor per-predicate posting degree");
            if constexpr(Instrument)++evidence->posting_runs;
            begin=end;
        }
    }
    template<bool Instrument=false>
    static BoundedChange fixed_change(const Graph::Direction& d,const FixedRows& old,const FixedRows& next,
                                      bool os,std::stop_token stop,BoundedEvidence* evidence){
        std::optional<BoundedChange> result;std::size_t first=0;
        for(std::size_t i=0;i<d.blocks.size();++i){
            check(stop);const auto& b=d.blocks[i];
            need(first<=next.size()&&b.size<=next.size()-first&&b.size,"APC view exact partition count");
            const auto last=first+b.size;
            need(b.object_first==os&&next[first].first==b.min_key&&next[last-1].first==b.max_key,"APC view unchanged header envelope");
            bool changed=false;
            for(std::size_t j=first;j<last;++j){check(stop);changed|=old[j]!=next[j];if constexpr(Instrument)++evidence->compared;}
            if(changed){
                if(result)throw std::invalid_argument("APC view more than one changed block per direction");
                if((first&&!(next[first-1]<next[first]))||(last<next.size()&&!(next[last-1]<next[last])))
                    throw std::invalid_argument("APC view split boundary");
                result=BoundedChange{i,first,b.size};
                if constexpr(Instrument)++evidence->changed;
            }
            first=last;
        }
        need(first==next.size(),"APC view complete partition");
        if(!result)throw std::invalid_argument("APC view no changed block");
        return *result;
    }
    template<bool Instrument=false>
    static BoundedPlan admit_bounded(const Graph& g,Id p,Pair a,Pair b,BoundedScratch& rows,
                                     std::stop_token stop={},BoundedEvidence* evidence=nullptr){
        if constexpr(Instrument)need(evidence!=nullptr,"APC bounded evidence required");
        check(stop);
        if(!p||g.on_disk()||g.has_dataset_blanks()||g.apc_read_shell()||!g.canonical_terms_||
           !g.statistics_.empty()||g.disk_changes_.size()||g.disk_insertions_||g.overlay_estimates_)
            throw std::invalid_argument("APC private fixed eager anchor scope");
        const auto it=g.buckets_.find(p);
        if(it==g.buckets_.end()||it->second.size!=bounded_rows||a==b||!a.first||!a.second||!b.first||!b.second||
           a.first==b.first||a.second==b.second)throw std::invalid_argument("APC exact cross-swap scope");
        const auto& bucket=it->second;
        decode_fixed<Instrument>(bucket.so,false,rows.old_so,stop,evidence);
        decode_fixed<Instrument>(bucket.os,true,rows.old_os,stop,evidence);
        // Both directions have exactly N distinct sorted rows. Membership
        // of every reversed SO in OS proves the complete bijection.
        for(auto x:rows.old_so){check(stop);need(fixed_has(rows.old_os,{x.second,x.first}),"APC old both directions exact");
            if constexpr(Instrument)++evidence->transpose_pairs;}
        const Pair c{a.first,b.second},d{b.first,a.second};
        if(!fixed_has(rows.old_so,a)||!fixed_has(rows.old_so,b)||fixed_has(rows.old_so,c)||fixed_has(rows.old_so,d))
            throw std::invalid_argument("APC missing or duplicate cross-swap");
        rows.next_so=rows.old_so;rows.next_os=rows.old_os;
        fixed_replace<Instrument>(rows.next_so,a,c,stop,evidence);
        fixed_replace<Instrument>(rows.next_so,b,d,stop,evidence);
        fixed_replace<Instrument>(rows.next_os,{a.second,a.first},{d.second,d.first},stop,evidence);
        fixed_replace<Instrument>(rows.next_os,{b.second,b.first},{c.second,c.first},stop,evidence);
        fixed_degrees<Instrument>(g,p,rows.old_so,rows.next_so,false,stop,evidence);
        fixed_degrees<Instrument>(g,p,rows.old_os,rows.next_os,true,stop,evidence);
        const BoundedPlan result{fixed_change<Instrument>(bucket.so,rows.old_so,rows.next_so,false,stop,evidence),
                                 fixed_change<Instrument>(bucket.os,rows.old_os,rows.next_os,true,stop,evidence)};
        check(stop);return result;
    }
    static std::shared_ptr<const Root> build_bounded(std::shared_ptr<const Graph> anchor,Id p,Pair a,Pair b,
                       const std::shared_ptr<Pool>& pool,std::stop_token stop={},const char** stage=nullptr){
        if(stage)*stage="writer-admit-bounded";
        BoundedScratch scratch;const auto plan=admit_bounded(*anchor,p,a,b,scratch,stop);
        // Local spans cannot escape this function; root holds only typed
        // immutable payloads in the actual Pool lease, never scratch rows.
        const auto so_rows=std::span<const Pair>(scratch.next_so).subspan(plan.so.first,plan.so.count);
        const auto os_rows=std::span<const Pair>(scratch.next_os).subspan(plan.os.first,plan.os.count);
        check(stop);if(stage)*stage="writer-pool-reserve";
        auto ticket=pool->reserve();
        if(stage)*stage="writer-encode";
        auto so=ticket.build_codec(so_rows,false,stop);
        auto os=ticket.build_codec(os_rows,true,stop);
        check(stop);if(stage)*stage="writer-seal";ticket.seal();check(stop);
        if(stage)*stage="writer-physical-lease";auto lease=ticket.publish();
        if(stage)*stage="writer-bind";auto sv=Pool::bind_codec(lease,so),ov=Pool::bind_codec(lease,os);
        need(sv->size()==so_rows.size()&&ov->size()==os_rows.size()&&!sv->object_first()&&ov->object_first(),"APC actual immutable typed orientation");
        for(std::size_t i=0;i<so_rows.size();++i){check(stop);need(sv->at(i)==so_rows[i],"APC direct typed SO");}
        for(std::size_t i=0;i<os_rows.size();++i){check(stop);need(ov->at(i)==os_rows[i],"APC direct typed OS");}
        if(stage)*stage="writer-physical-root";
        auto root=std::make_shared<const Root>(Root{std::move(anchor),p,plan.so.index,plan.os.index,std::move(sv),std::move(ov)});
        check(stop);return root;
    }
#endif
    // This private descriptor delegates all decode/at/restart operations to
    // the owning typed block or unchanged actual vector block. No spans escape.
    struct Ref {
        const Graph::Block* old{};
        const Pool::BoundBlock* patch{};
        std::size_t size{};
        Id min_key{},max_key{};
        explicit Ref(const Graph::Block& b):old(&b),size(b.size),min_key(b.min_key),max_key(b.max_key){}
        explicit Ref(const Pool::BoundBlock& b):patch(&b),size(b.size()),min_key(b.min_key()),max_key(b.max_key()){}
        Pair decode(std::size_t& p)const{return patch?patch->decode(p):old->decode(p);}
        Pair at(std::size_t r,QueryProfile::Scan* stats)const{return patch?patch->at(r,stats):old->at(r,stats);}
        std::size_t restart(std::size_t i)const{return patch?patch->restart(i):old->restarts.at(i);}
    };
    class Cursor {
        std::shared_ptr<const Root> root_;
        const Graph::Direction* direction_{};
        std::optional<Ref> active_;
        std::size_t block_{},last_{},row_{},end_{},offset_{};
        Id key_{},value_{};
        bool os_{};
        std::stop_token stop_;
        void cancelled(){
            if(stop_.stop_requested()){close();throw std::runtime_error("query cancelled");}
        }
    public:
        std::size_t patched{},fallback{};
        void close()noexcept{
            active_.reset();direction_=nullptr;root_.reset();block_=last_=row_=end_=offset_=0;key_=value_=0;
        }
        void reset(std::shared_ptr<const Root> root,Id p,Id s,Id o,bool os,std::stop_token stop={}){
            close();patched=fallback=0;stop_=stop;cancelled();
            if(!root||!p||p!=root->predicate||(!os&&!s&&o)||(os&&!o&&s))
                throw std::invalid_argument("APC private fixed predicate/orientation only");
            const auto it=root->anchor->buckets_.find(p);need(it!=root->anchor->buckets_.end(),"APC immutable anchor bucket");
            os_=os;key_=os?o:s;value_=os?s:o;
            root_=std::move(root);direction_=os?&it->second.os:&it->second.so;
            const auto bounds=key_?direction_->chunk_range(key_):std::pair{std::size_t{0},direction_->blocks.size()};
            block_=bounds.first;last_=bounds.second;
        }
        bool next(Triple& out){
            cancelled();
            if(!root_)return false;
            for(;;){
                cancelled();
                if(row_<end_){
                    Pair value{key_,value_};
                    if(!key_||!value_)value=active_->decode(offset_);
                    ++row_;cancelled();
                    out=os_?Triple{value.second,root_->predicate,value.first}:Triple{value.first,root_->predicate,value.second};
                    return true;
                }
                if(block_==last_){active_.reset();return false;}
                const auto* changed=os_?root_->os.get():root_->so.get();
                const auto index=os_?root_->oi:root_->si;
                if(changed&&block_==index){active_.emplace(*changed);++patched;}
                else {active_.emplace(direction_->blocks.at(block_));++fallback;}
                ++block_;
                apc_block_view::range(*active_,key_,value_,row_,end_,nullptr,[&](std::size_t i){return active_->restart(i);});
                if(row_<end_&&(!key_||!value_)){
                    offset_=active_->restart(row_/8);
                    for(std::size_t i=0;i<row_%8;++i)(void)active_->decode(offset_);
                }
            }
        }
    };
    static std::string term(char c,unsigned i){return "<urn:apc-view:"+std::string(1,c)+std::to_string(i)+">";}
    static constexpr unsigned nrows=1029;
    static std::shared_ptr<const Graph> fixture(bool duplicate=false){
        std::ostringstream text;
        for(unsigned i=0;i<nrows;++i)if(!duplicate||i!=500)text<<term('s',i)<<" <urn:apc-view:p> "<<term('o',i)<<" .\n";
        if(duplicate)text<<term('s',8)<<" <urn:apc-view:p> "<<term('o',17)<<" .\n";
        text<<term('s',0)<<" <urn:apc-view:q> "<<term('o',0)<<" .\n";
        std::istringstream input(text.str());return std::make_shared<const Graph>(Graph::build(input));
    }
    static Rows expected(bool changed){
        Rows rows;for(unsigned i=0;i<nrows;++i){
            const auto j=changed&&i==8?17u:changed&&i==17?8u:i;
            rows.emplace(term('s',i),"<urn:apc-view:p>",term('o',j));
        }return rows;
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
    static void bounded_plan_reference_trial(){
        auto anchor=fixture();const auto p=anchor->lookup("<urn:apc-view:p>");
        const auto id=[&](char c,unsigned i){const auto x=anchor->lookup(term(c,i));need(x,"APC bounded fixture ID");return x;};
        const Pair a{id('s',8),id('o',8)},b{id('s',17),id('o',17)};
        std::size_t admitted=0,rejected=0,nearmax=0,retained=0;
        BoundedEvidence first_evidence{};
        const auto compare=[&](const Graph& g,Id pred,Pair x,Pair y,bool should_admit,std::stop_token stop={},BoundedEvidence* witness=nullptr){
            std::optional<Plan> old_plan;std::optional<BoundedPlan> new_plan;BoundedScratch scratch;
            try{old_plan.emplace(admit(g,pred,x,y,stop));}catch(const std::invalid_argument&){}catch(const std::runtime_error&){}catch(const std::out_of_range&){}
            BoundedEvidence evidence{};
            try{new_plan.emplace(admit_bounded<true>(g,pred,x,y,scratch,stop,&evidence));}catch(const std::invalid_argument&){}catch(const std::runtime_error&){}catch(const std::out_of_range&){}
            need(bool(old_plan)==should_admit&&bool(new_plan)==should_admit,"APC bounded exact legacy admission agreement");
            if(should_admit){
                const auto so=std::span<const Pair>(scratch.next_so).subspan(new_plan->so.first,new_plan->so.count);
                const auto os=std::span<const Pair>(scratch.next_os).subspan(new_plan->os.first,new_plan->os.count);
                need(new_plan->so.index==old_plan->so.index&&new_plan->os.index==old_plan->os.index&&
                     std::ranges::equal(so,old_plan->so.rows)&&std::ranges::equal(os,old_plan->os.rows),
                     "APC bounded exact legacy changed block indices and rows");
                ++admitted;if(witness)*witness=evidence;
            }else ++rejected;
        };
        compare(*anchor,p,a,b,true,{},&first_evidence);
        const auto old_rows=decode_direction(anchor->buckets_.at(p).so,false,{});
        compare(*anchor,p,old_rows[1027],old_rows[1028],true);
        compare(*anchor,p,old_rows.front(),old_rows.back(),false);
        compare(*anchor,0,a,b,false);compare(*anchor,std::numeric_limits<Id>::max(),a,b,false);
        compare(*anchor,p,{0,a.second},b,false);compare(*anchor,p,a,{a.first,b.second},false);
        {auto dup=fixture(true);const auto pred=dup->lookup("<urn:apc-view:p>");
         compare(*dup,pred,{dup->lookup(term('s',8)),dup->lookup(term('o',8))},
                 {dup->lookup(term('s',17)),dup->lookup(term('o',17))},false);}
        {std::stop_source stop;stop.request_stop();compare(*anchor,p,a,b,false,stop.get_token());}
        // A repeated key straddles the 1024 boundary; changing its last
        // value and the next distinct key stays inside the five-row block.
        {
            std::ostringstream in;for(unsigned i=0;i<1029;++i)
                in<<term('s',i<1025?0:i)<<" <urn:apc-view:repeat> "<<term('o',i)<<" .\n";
            std::istringstream text(in.str());auto g=Graph::build(text);const auto pred=g.lookup("<urn:apc-view:repeat>");
            auto rows=decode_direction(g.buckets_.at(pred).so,false,{});
            need(rows[1023].first==rows[1024].first&&rows[1024].first!=rows[1025].first,"APC bounded exact repeated-key boundary fixture");
            compare(g,pred,rows[1024],rows[1025],true);
            compare(g,pred,rows[0],rows[1025],false);
        }
        // Deliberate synthetic corruption, never published. Both old/new
        // reject the exact same malformed representation/metadata.
        for(unsigned fault=0;fault<7;++fault){
            Graph bad=*anchor;auto& bucket=bad.buckets_.at(p);auto& block=bucket.so.blocks[0];
            switch(fault){
            case 0:block.restarts[0]=std::numeric_limits<std::uint16_t>::max();break;
            case 1:block.bytes.pop_back();break;
            case 2:++block.min_key;break;
            case 3:block.object_first=true;break;
            case 4:--block.size;break;
            case 5:bad.incoming_.erase(a.second);break;
            case 6:bucket.os.blocks[0].bytes.pop_back();break;
            }
            compare(bad,p,a,b,false);
        }
        // Near-maximum Id arithmetic in a bounded local same-key run only;
        // no claim the actual dictionary can materialize full max Id.
        {
            FixedRows rows{};const auto high=std::numeric_limits<Id>::max();
            for(std::size_t i=0;i<rows.size();++i)rows[i]={1,static_cast<Id>(high-bounded_rows+1+i)};
            PairRows reference(rows.begin(),rows.end());const Pair old{1,high-100},next{1,static_cast<Id>(high-bounded_rows)};
            reference.erase(std::lower_bound(reference.begin(),reference.end(),old));
            reference.insert(std::lower_bound(reference.begin(),reference.end(),next),next);
            fixed_replace(rows,old,next,{},nullptr);
            need(std::ranges::equal(rows,reference),"APC bounded near-max ID local exact order");++nearmax;
        }
        {
            auto outcome=std::make_shared<Outcome>();auto pool=Pool::create(outcome);
            auto legacy=build(anchor,p,a,b,pool);auto fixed=build_bounded(anchor,p,a,b,pool);
            need(legacy->si==fixed->si&&legacy->oi==fixed->oi&&pool->snapshot().retained==2,"APC bounded actual retained exact pair");
            for(bool os:{false,true}){
                const auto& old=os?legacy->os:legacy->so;const auto& next=os?fixed->os:fixed->so;
                need(old->size()==next->size(),"APC bounded actual retained typed row count");
                for(std::size_t i=0;i<old->size();++i)need(old->at(i)==next->at(i),"APC bounded actual retained exact typed rows");
            }
            bool busy=false;try{(void)pool->reserve();}catch(const Busy&){busy=true;}need(busy,"APC bounded retained third slot Busy");
            legacy.reset();fixed.reset();need(pool->snapshot().retained==0,"APC bounded physical cleanup");
            pool.reset();need(outcome->unmap_ok==1&&outcome->unmap_error==0,"APC bounded retained pool unmap");
            need(decode_direction(anchor->buckets_.at(p).so,false,{})==old_rows,"APC bounded untouched anchor exact");++retained;
        }
        need(admitted==3&&rejected==15&&nearmax==1&&retained==1&&first_evidence.decoded==2058&&
             first_evidence.transpose_pairs==1029&&first_evidence.posting_runs==2058&&first_evidence.compared==2058&&
             first_evidence.shifts==0&&first_evidence.changed==2,"APC bounded exact admission evidence");
        std::cout<<"APC_TYPED_OWNER_BOUNDED_PLAN_REFERENCE "<<admitted<<' '<<rejected<<' '<<nearmax<<' '<<retained<<' '
                 <<first_evidence.decoded<<' '<<first_evidence.transpose_pairs<<' '<<first_evidence.posting_runs<<' '
                 <<first_evidence.compared<<' '<<first_evidence.shifts<<' '<<first_evidence.changed<<' '<<sizeof(BoundedScratch)
                 <<" private bounded row scratch only; no timing or RSS\n";
    }
#endif
    static void exact_trial(){
        auto anchor=fixture();const auto p=anchor->lookup("<urn:apc-view:p>"),q=anchor->lookup("<urn:apc-view:q>");
        const auto id=[&](char c,unsigned i){const auto s=term(c,i);const auto x=anchor->lookup(s);need(x&&anchor->term(x)==s,"APC actual exact lexical ID");return x;};
        const Pair a{id('s',8),id('o',8)},b{id('s',17),id('o',17)};
        need(p&&q&&p!=q&&anchor->size()==1030,"APC exact fixture graph");
        const auto before=expected(false),after=expected(true);
        auto out=std::make_shared<Outcome>();auto pool=Pool::create(out);
        auto old=std::make_shared<const Root>(Root{anchor,p,0,0,{},{}});
        auto fresh=build(anchor,p,a,b,pool);
        need(fresh->si==0&&fresh->oi==0&&pool->snapshot().retained==1,"APC one changed first block each orientation, one retained slot");
        Cursor cursor;std::size_t checks=0,patches=0,fallbacks=0,negatives=0;
        const auto compare=[&](const std::shared_ptr<const Root>& root,const Rows& oracle,bool os,Id s=0,Id o=0){
            cursor.reset(root,p,s,o,os);Rows actual;Triple row{};std::vector<Pair> order;
            while(cursor.next(row)){
                need(row[1]==p,"APC fixed predicate only");
                need(actual.emplace(anchor->term(row[0]),anchor->term(row[1]),anchor->term(row[2])).second,"APC exact unique lexical output");
                order.emplace_back(os?row[2]:row[0],os?row[0]:row[2]);
                need(actual.size()<=nrows,"APC fixed output bound");
            }
            Rows wanted;for(const auto& r:oracle)
                if((!s||std::get<0>(r)==anchor->term(s))&&(!o||std::get<2>(r)==anchor->term(o)))wanted.insert(r);
            need(actual==wanted&&std::is_sorted(order.begin(),order.end())&&std::adjacent_find(order.begin(),order.end())==order.end(),"APC exact lexical bag/order");
            if(root==old)need(cursor.patched==0,"APC old anchor no override");
            patches+=cursor.patched;fallbacks+=cursor.fallback;++checks;
        };
        for(const auto& root:{old,fresh}){
            const auto& oracle=root==old?before:after;
            for(bool os:{false,true}){
                compare(root,oracle,os);
                compare(root,oracle,os,os?0:a.first,os?a.second:0);
                compare(root,oracle,os,os?0:id('s',1027),os?id('o',1027):0);
                compare(root,oracle,os,os?0:q,os?q:0);
                for(Id s:{a.first,b.first})for(Id o:{a.second,b.second})compare(root,oracle,os,s,o);
            }
        }
        need(patches&&fallbacks,"APC actual typed and unchanged block opens");
        // Unsupported private shapes refuse before any output and reset stale state.
        for(auto request:{std::array<Id,3>{q,0,0},std::array<Id,3>{p,0,a.second}}){
            bool refused=false;try{cursor.reset(fresh,request[0],request[1],request[2],false);}catch(const std::invalid_argument&){refused=true;}
            Triple untouched{9,9,9};need(refused&&!cursor.next(untouched)&&untouched==Triple{9,9,9},"APC unsupported no output");++negatives;
        }
        std::stop_source pre;pre.request_stop();bool refused=false;
        try{cursor.reset(fresh,p,0,0,false,pre.get_token());}catch(const std::runtime_error& e){refused=std::string_view(e.what())=="query cancelled";}
        need(refused,"APC pre-cancel reset");++negatives;
        std::stop_source mid;cursor.reset(fresh,p,0,0,false,mid.get_token());Triple first{};need(cursor.next(first),"APC exact prefix before cancel");
        mid.request_stop();Triple untouched{9,9,9};refused=false;
        try{(void)cursor.next(untouched);}catch(const std::runtime_error& e){refused=std::string_view(e.what())=="query cancelled";}
        need(refused&&untouched==Triple{9,9,9},"APC cancel no extra output");++negatives;
        // Actual no-op, missing and cross-partition refuse before reserving slots.
        for(auto x:{std::array<Pair,2>{a,a},std::array<Pair,2>{a,Pair{q,q}},std::array<Pair,2>{a,Pair{id('s',1027),id('o',1027)}}}){
            refused=false;try{(void)build(anchor,p,x[0],x[1],pool);}catch(const std::invalid_argument&){refused=true;}
            need(refused&&pool->snapshot().retained==1&&pool->snapshot().reserved==0,"APC unsupported patch before pool");++negatives;
        }
        {
            auto duplicate=fixture(true);const auto pp=duplicate->lookup("<urn:apc-view:p>");
            const Pair da{duplicate->lookup(term('s',8)),duplicate->lookup(term('o',8))};
            const Pair db{duplicate->lookup(term('s',17)),duplicate->lookup(term('o',17))};
            refused=false;try{(void)build(duplicate,pp,da,db,pool);}catch(const std::invalid_argument& e){refused=std::string_view(e.what())=="APC missing or duplicate cross-swap";}
            need(refused&&pool->snapshot().retained==1&&pool->snapshot().reserved==0,"APC actual duplicate target refuses before pool");++negatives;
        }
        {
            std::stop_source stopped;stopped.request_stop();
            refused=false;try{(void)build(anchor,p,a,b,pool,stopped.get_token());}catch(const std::runtime_error& e){refused=std::string_view(e.what())=="query cancelled";}
            need(refused&&pool->snapshot().retained==1&&pool->snapshot().reserved==0,"APC pre-cancelled patch before slot");++negatives;
        }
        // Two physical slots occupied, no third; distinct actual lease retained.
        std::shared_ptr<const Pool::Lease> other;
        std::optional<Pool::CodecSlice> stale;
        {auto t=pool->reserve();std::array<Pair,1> one{{{1,1}}};stale.emplace(t.build_codec(one,false));t.seal();other=t.publish();
         refused=false;try{(void)Pool::bind_codec({},*stale);}catch(const Invalid&){refused=true;}
         need(refused,"APC null typed lease refuses");++negatives;
         auto bound=Pool::bind_codec(other,*stale);need(bound->at(0)==Pair{1,1},"APC second typed slot exact");}

        refused=false;try{(void)pool->reserve();}catch(const Busy&){refused=true;}need(refused&&pool->snapshot().retained==2,"APC third physical slot refused");++negatives;
        other.reset();
        {
            auto t=pool->reserve();std::array<Pair,1> one{{{1,1}}};auto next=t.build_codec(one,false);t.seal();other=t.publish();
            refused=false;try{(void)Pool::bind_codec(other,*stale);}catch(const Invalid&){refused=true;}
            need(refused,"APC stale typed block epoch refuses");++negatives;
            auto bound=Pool::bind_codec(other,next);need(bound->at(0)==Pair{1,1},"APC reused typed slot exact");
        }
        std::weak_ptr<Pool> weak=pool;pool.reset();need(!weak.expired(),"APC root retains actual pool after holder");
        compare(fresh,after,false);compare(old,before,true);
        other.reset();cursor.close();fresh.reset();need(weak.expired()&&out->unmap_ok==1&&out->unmap_error==0,"APC last typed root unmaps actual storage");
        compare(old,before,false);
        cursor.close();
        need(checks==35&&patches==13&&fallbacks==25&&negatives==12,"APC exact fixed traversal receipt");
        // Generic query dispatch cannot consume this Root type; no Store shell,
        // no Graph mutation. Existing anchor q remains exact via old Cursor.
        Graph::Cursor ordinary;ordinary.reset(*anchor,{0,q,0});Triple rr{};
        need(ordinary.next(rr)&&rr==Triple{id('s',0),q,id('o',0)}&&!ordinary.next(rr),"APC unchanged other predicate anchor");
        std::cout<<"APC_BLOCK_VIEW_REFERENCE 2 1029 1029 "<<checks<<' '<<patches<<' '<<fallbacks<<' '<<negatives
                 <<" private fixed predicate traversal only; no Store owner or timing\n";
    }
};
} // namespace triplebit::detail
