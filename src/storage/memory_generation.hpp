#pragma once

#include "memory_session.hpp"
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
#if !defined(TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE) || !defined(TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE)
#error prior private resident block view and Version bridge required
#endif
#include "graph.hpp"
#endif

#include <atomic>
#include <limits>
#include <mutex>
#include <random>
#include <sstream>
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
#include <exception>
#endif

namespace triplebit::experimental {

// Internal preview, not an installed API or a durable database. Only the
// owner publishes; readers retain exactly one immutable volatile generation.
class MemoryGenerationOwner {
    struct Admission {
        explicit Admission(std::size_t limit) : maximum(limit) {}
        const std::size_t maximum;
        std::atomic<std::size_t> active{0};
    };
public:
    struct Limits {
        std::size_t readers = 8;
        std::size_t generations = 3;
        std::uint64_t graph_triples = 100000;
        std::size_t committed_input_bytes = 16 * 1024 * 1024;
    };
    struct Version {
        std::array<std::uint32_t, 4> epoch{};
        std::uint64_t revision = 0;
        bool operator==(const Version&) const = default;
    };
    struct Commit {
        Version previous, current;
        Store::UpdateResult changes;
    };
    struct Busy : std::runtime_error { using std::runtime_error::runtime_error; };
    struct Stale : std::runtime_error { using std::runtime_error::runtime_error; };
private:
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
    struct BridgeLease;
    // Private immutable custody. Physical aliases share the opaque actual
    // block-holder control block; each patch holds its exact logical lease.
    // Destruction order: payload aliases and physical holder before logical.
    struct TypedPatchCustody {
        std::shared_ptr<BridgeLease> logical;
        std::shared_ptr<const void> physical;
        Id predicate{};
        std::array<std::size_t,2> blocks{};
        std::array<std::shared_ptr<const detail::apc_block_codec::Payload>,2> payload;
    };
    struct TypedRootCustody {
        std::shared_ptr<const detail::Graph> anchor;
        std::array<std::shared_ptr<const TypedPatchCustody>,2> patches;
        std::size_t count{};
    };
    template<class A,class B> static bool same_owner(const A& a,const B& b)noexcept{
        return !a.owner_before(b)&&!b.owner_before(a);
    }
#endif
    struct Generation {
        Store store;
        Version version;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        // Only the private typed fixture sets this immutable provenance.
        struct TypedCertificate {
            std::weak_ptr<const Generation> predecessor;
            Id predicate{},subject_a{},subject_b{},object_a{},object_b{};
            std::size_t patches{};
        };
        const detail::Graph* typed_anchor{};
        std::optional<TypedCertificate> typed_certificate;
        std::shared_ptr<const TypedRootCustody> typed_root;
#endif
    };
    static constexpr std::size_t mib = 1024 * 1024;
    static void check(std::stop_token stop) {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    }
    static Limits validate(Limits limits) {
        if (limits.readers < 1 || limits.readers > 8 ||
            limits.generations < 2 || limits.generations > 8 ||
            !limits.graph_triples || limits.graph_triples > 1000000 ||
            !limits.committed_input_bytes || limits.committed_input_bytes > 64 * mib)
            throw std::invalid_argument("invalid memory generation limits");
        return limits;
    }
    static Version initial_version() {
        Version result;
        std::random_device random;
        for (auto& word : result.epoch) word = static_cast<std::uint32_t>(random());
        return result;
    }
    static Query parse_read(std::string_view request, Query::Form form) {
        if (request.empty() || request.size() > mib)
            throw std::length_error("memory generation query size");
        std::istringstream in{std::string(request)};
        auto query = parse_query(in);
        // First internal concurrency gate is deliberately just plain default
        // BGP SELECT/ASK. Do not silently replace named-graph or algebra semantics.
        if (query.form != form || query.has_dataset_clause() || query.group ||
            query.distinct || query.limit || query.offset || !query.order.empty() ||
            !query.aggregates.empty() || !query.group_by.empty() ||
            !query.group_expressions.empty() || !query.having.empty() ||
            query.trailing_values || !query.select_expressions.empty())
            throw std::invalid_argument("memory generation supports plain default SELECT and ASK");
        return query;
    }
public:
    class ReadPin {
        friend class MemoryGenerationOwner;
        struct QueryUse {
            explicit QueryUse(std::atomic_flag& flag) : flag_(flag) {
                if (flag_.test_and_set(std::memory_order_acquire))
                    throw Busy("memory read pin already executing");
            }
            ~QueryUse() { flag_.clear(std::memory_order_release); }
            std::atomic_flag& flag_;
        };
        ReadPin(std::shared_ptr<Admission> admission, std::shared_ptr<const Generation> generation) noexcept
            : admission_(std::move(admission)), generation_(std::move(generation)) {}
        const Generation& get() const {
            if (!generation_) throw std::logic_error("closed memory read pin");
            return *generation_;
        }
    public:
        ReadPin(const ReadPin&) = delete;
        ReadPin& operator=(const ReadPin&) = delete;
        // A pin may be moved or destroyed only when no call uses it.
        ReadPin(ReadPin&& other) noexcept
            : admission_(std::move(other.admission_)), generation_(std::move(other.generation_)) {}
        ReadPin& operator=(ReadPin&&) = delete;
        ~ReadPin() {
            if (admission_) {
                generation_.reset();
                admission_->active.fetch_sub(1, std::memory_order_acq_rel);
            }
        }
        Version version() const { return get().version; }
        std::uint64_t size() const { return get().store.size(); }
        // Borrowed row values are valid only during the callback. No Store
        // handle escapes the pin, and each call uses one query worker.
        void select(std::string_view request, const std::function<void(const Store::Row&)>& emit,
                    std::stop_token stop = {}) const {
            QueryUse use(in_use_);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
            if(get().typed_anchor)throw std::invalid_argument("APC typed owner generic read refused");
#endif
            check(stop);
            auto query = parse_read(request, Query::Form::Select);
            auto remaining = 16 * mib;
            std::size_t rows = 0;
            get().store.select_parallel(query, [&](const Store::Row& row) {
                if (++rows > 100000) throw std::length_error("memory generation result row limit");
                for (const auto term : row) {
                    if (!remaining || term.size() > remaining - 1)
                        throw std::length_error("memory generation result byte limit");
                    remaining -= term.size() + 1;
                }
                check(stop);
                emit(row);
            }, 1, stop);
        }
        bool ask(std::string_view request, std::stop_token stop = {}) const {
            QueryUse use(in_use_);
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
            if(get().typed_anchor)throw std::invalid_argument("APC typed owner generic read refused");
#endif
            check(stop);
            return get().store.ask_parallel(parse_read(request, Query::Form::Ask), 1, stop);
        }
    private:
        std::shared_ptr<Admission> admission_;
        std::shared_ptr<const Generation> generation_;
        mutable std::atomic_flag in_use_ = ATOMIC_FLAG_INIT;
    };

    explicit MemoryGenerationOwner(Limits limits)
        : limits_(validate(limits)), admission_(std::make_shared<Admission>(limits_.readers)),
          current_(std::make_shared<const Generation>(Generation{Store{}, initial_version()})) {}
    MemoryGenerationOwner(const MemoryGenerationOwner&) = delete;
    MemoryGenerationOwner& operator=(const MemoryGenerationOwner&) = delete;
    // The owner must outlive calls into it. A completed pin can outlive it.
    ReadPin pin(std::stop_token stop = {}) const {
        check(stop);
        auto n = admission_->active.load(std::memory_order_relaxed);
        do {
            check(stop);
            if (n >= limits_.readers) throw Busy("memory reader admission full");
        } while (!admission_->active.compare_exchange_weak(n, n + 1, std::memory_order_acq_rel,
                                                           std::memory_order_relaxed));
        ReadPin result(admission_, current_.load(std::memory_order_acquire));
        check(stop);
        return result;
    }
    Version version() const {
        return current_.load(std::memory_order_acquire)->version;
    }
    Commit update(std::string_view request, Version expected, std::stop_token stop = {}) {
        return update_impl(request, expected, stop, [] {});
    }
private:
    friend struct MemoryGenerationTestAccess;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
    friend struct detail::ApcResidentBlockViewTestAccess;
    static const Generation& typed_pin_generation(const ReadPin& pin){
        const auto& g=pin.get();
        if(!g.typed_anchor)throw std::invalid_argument("APC typed pin required");
        return g;
    }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    // Private fixed reference bridge. Existing public update never enters it.
    // Writer lock -> independent shared ledger lock only. Lease destruction
    // takes ledger alone and can outlive this Owner through immutable roots.
    friend class MemorySession;
    static constexpr std::size_t bridge_request_cap=16*mib/1024;
    static constexpr std::size_t bridge_ticket_credit=10*mib+2*bridge_request_cap;
    static constexpr std::size_t bridge_credit_cap=2*bridge_ticket_credit;
    struct BridgeLedger {
        std::mutex mu;
        std::size_t reserved{},retained{};
    };
    struct BridgeLease {
        explicit BridgeLease(std::shared_ptr<BridgeLedger> l):ledger(std::move(l)){}
        ~BridgeLease(){
            std::lock_guard lock(ledger->mu);
            if(published){
                if(ledger->retained<bridge_ticket_credit)std::terminate();
                ledger->retained-=bridge_ticket_credit;
            }
        }
        BridgeLease(const BridgeLease&)=delete;
        BridgeLease& operator=(const BridgeLease&)=delete;
        const std::shared_ptr<BridgeLedger> ledger;
        bool published{}; // protected by ledger mutex
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
    struct BridgeScope { Id predicate{},removed{},inserted{},subject_a{},subject_b{}; };
#else
    struct BridgeScope { Id predicate{},removed{},inserted{}; };
#endif
    static bool bridge_disjoint(BridgeScope a,BridgeScope b){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        if(a.subject_a||b.subject_a){
            if(!a.subject_a||!a.subject_b||!b.subject_a||!b.subject_b)return false;
            for(Id x:{a.subject_a,a.subject_b,a.removed,a.inserted})
                for(Id y:{b.subject_a,b.subject_b,b.removed,b.inserted})if(x==y)return false;
        }
#endif
        return a.predicate!=b.predicate&&a.removed!=b.removed&&a.removed!=b.inserted&&
               a.inserted!=b.removed&&a.inserted!=b.inserted;
    }
    enum class BridgePhase { Empty,Reserved,Building,Ready,Retiring,Destroyed,Published,PublishedDestroyed };
    struct BridgeSlot {
        BridgePhase phase=BridgePhase::Empty;
        std::size_t bytes{},history_slot{};
        std::optional<BridgeScope> scope;
        bool transferred{};
        std::weak_ptr<BridgeLease> lease;
        std::weak_ptr<const Generation> candidate;
    };
    struct BridgeTicket {
        BridgeTicket(MemoryGenerationOwner* owner,std::size_t i,std::shared_ptr<const Generation> b,std::string_view request)
            :owner(owner),index(i),requested(request),base(std::move(b)){}
        BridgeTicket(const BridgeTicket&)=delete;
        BridgeTicket& operator=(const BridgeTicket&)=delete;
        BridgeTicket(BridgeTicket&&)=delete;
        BridgeTicket& operator=(BridgeTicket&&)=delete;
        ~BridgeTicket(){
            // Caller keeps ticket outermost; all private parser/capsule/
            // candidate/lease handles must die before this destructor.
            base.reset(); // Never destroy a generation under writer lock.
            owner->bridge_release(index);
        }
        MemoryGenerationOwner* const owner;
        const std::size_t index;
        // Private fixture request storage is immutable and outlives ticket.
        // Parsing copies only this exact admitted view after reservation.
        const std::string_view requested;
        std::shared_ptr<const Generation> base;
    };
    struct BridgeSnapshot {
        std::size_t active{},pending{},retained_generations{},reserved_input{},committed_input{},reserved_credit{},retained_credit{},patches{};
    };
    // Private unexposed construction only, not a live-owner mutation.
    MemoryGenerationOwner(Limits limits,Store anchor)
        : bridge_kind_(true),limits_(validate(limits)),admission_(std::make_shared<Admission>(limits_.readers)),
          current_(std::make_shared<const Generation>(Generation{std::move(anchor),initial_version()})),
          bridge_ledger_(std::make_shared<BridgeLedger>()){
        if(current_.load()->store.size()>limits_.graph_triples||limits_.generations>3)
            throw std::invalid_argument("APC bridge owner limits");
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
    // Exact private initial carrier, no retagging of an existing owner.
    struct TypedTag {};
    MemoryGenerationOwner(Limits limits,Store anchor,const detail::Graph* identity,TypedTag)
        : bridge_kind_(true),limits_(validate(limits)),admission_(std::make_shared<Admission>(limits_.readers)),
          current_(std::make_shared<const Generation>(Generation{std::move(anchor),initial_version(),identity,{}, {} })),
          bridge_ledger_(std::make_shared<BridgeLedger>()){
        if(!identity||current_.load()->store.graph_.get()!=identity||identity->apc_read_shell()||current_.load()->store.size()>limits_.graph_triples||limits_.generations>3)
            throw std::invalid_argument("APC typed owner limits");
    }
    static bool typed_candidate(const std::shared_ptr<const Generation>& base,const std::shared_ptr<const Generation>& next,BridgeScope scope,std::size_t count,const std::weak_ptr<BridgeLease>& registered){
        if(!base||!next)return false;
        if(!base->typed_anchor)return !next->typed_anchor&&!next->typed_certificate&&!next->typed_root&&!scope.subject_a&&!scope.subject_b;
        if(next->typed_anchor!=base->typed_anchor||!next->typed_certificate||!next->typed_root||!scope.subject_a||!scope.subject_b)return false;
        const auto& c=*next->typed_certificate;
        if(!same_owner(c.predecessor,base)||c.predecessor.lock()!=base||c.patches!=count||count<1||count>2||c.predicate!=scope.predicate||
           c.subject_a!=scope.subject_a||c.subject_b!=scope.subject_b||c.object_a!=scope.removed||c.object_b!=scope.inserted)return false;
        const auto& anchor=*base->typed_anchor;
        const auto& before=*base->store.graph_;const auto& after=*next->store.graph_;
        const auto& root=*next->typed_root;
        if(root.anchor.get()!=&anchor||root.count!=count||after.apc_read_.root.get()!=next->typed_root.get()||
           !same_owner(after.apc_read_.root,next->typed_root))return false;
        if(!after.typed_resident_shell()||after.apc_read_.anchor!=&anchor||after.apc_read_.count||
           after.apc_read_.typed_count!=2*count||after.frozen_dictionary_!=anchor.frozen_dictionary_||
           after.triple_count_!=anchor.triple_count_||!after.buckets_.empty()||!after.incoming_.empty()||!after.outgoing_.empty()||
           !after.dictionary_.empty()||!after.ids_.empty()||after.on_disk()||after.wal_terms_.size()||
           after.disk_changes_.size()||after.disk_insertions_||after.overlay_estimates_)return false;
        if(count==1){if(&before!=&anchor||base->typed_root||!same_owner(root.anchor,base->store.graph_))return false;}
        else if(!before.typed_resident_shell()||before.apc_read_.anchor!=&anchor||
                before.apc_read_.typed_count!=2||before.apc_read_.typed[0].predicate==scope.predicate||
                !base->typed_root||base->typed_root->count!=1||before.apc_read_.root.get()!=base->typed_root.get()||
                !same_owner(before.apc_read_.root,base->typed_root)||base->typed_root->anchor.get()!=&anchor||
                !same_owner(root.anchor,base->typed_root->anchor))return false;
        std::size_t new_custody=0,old_custody=0;
        for(std::size_t i=0;i<count;++i){
            const auto& patch=root.patches[i];
            if(!patch||!patch->logical||!patch->physical||!patch->predicate)return false;
            for(unsigned j=0;j<2;++j)if(!patch->payload[j]||!same_owner(patch->payload[j],patch->physical))return false;
            if(patch->predicate==scope.predicate){
                // Compare identity BEFORE weak lock; patch holds the same
                // known live strong owner, so the temporary cannot destroy it.
                if(!same_owner(registered,patch->logical)||registered.lock()!=patch->logical)return false;
                ++new_custody;
            }else if(count==2){
                const auto& old=base->typed_root->patches[0];
                if(!old||old.get()!=patch.get()||!same_owner(old,patch)||
                   old->logical.get()!=patch->logical.get()||!same_owner(old->logical,patch->logical))return false;
                ++old_custody;
            }else return false;
        }
        if(new_custody!=1||old_custody!=count-1||(count==1&&root.patches[1]))return false;
        std::size_t added=0,carried=0;
        for(std::size_t i=0;i<after.apc_read_.typed_count;++i){
            const auto& x=after.apc_read_.typed[i];
            const TypedPatchCustody* custody=nullptr;
            for(std::size_t k=0;k<count;++k)if(root.patches[k]->predicate==x.predicate)custody=root.patches[k].get();
            if(!custody||custody->blocks[x.object_first?1:0]!=x.block||
               custody->payload[x.object_first?1:0].get()!=x.payload.get())return false;
            const auto b=anchor.buckets_.find(x.predicate);if(b==anchor.buckets_.end())return false;
            const auto& dir=x.object_first?b->second.os:b->second.so;
            if(x.block>=dir.blocks.size()||after.resident_typed_block(x.predicate,x.object_first,x.block,dir.blocks[x.block])!=x.payload.get())return false;
            if(x.predicate==scope.predicate)++added;
            else if(count==2){
                const auto& old=before.apc_read_.typed[x.object_first?1:0];
                if(old.predicate!=x.predicate||old.object_first!=x.object_first||old.block!=x.block||old.payload.get()!=x.payload.get())return false;
                ++carried;
            }else return false;
        }
        return added==2&&carried==2*(count-1);
    }
#endif
    static void bridge_need(bool ok,const char* message){if(!ok)throw std::logic_error(message);}
    std::size_t bridge_retained_locked()const{
        std::size_t count=1;
        for(const auto& h:history_)if(!h.expired())++count;
        return count;
    }
    std::size_t bridge_pending_locked()const{
        std::size_t count=0;
        for(const auto& s:bridge_slots_)if(s.phase!=BridgePhase::Empty&&!s.transferred)++count;
        return count;
    }
    static std::weak_ptr<const Generation> bridge_pin_weak(const ReadPin& pin){return pin.generation_;}
    BridgeSnapshot bridge_snapshot(){
        if(!bridge_kind_)throw std::invalid_argument("APC bridge requires private tagged owner");
        std::lock_guard lock(writer_);
        std::lock_guard ledger(bridge_ledger_->mu);
        std::size_t active=0;for(const auto& s:bridge_slots_)if(s.phase!=BridgePhase::Empty)++active;
        return {active,bridge_pending_locked(),bridge_retained_locked(),bridge_reserved_input_,committed_input_bytes_,
                bridge_ledger_->reserved,bridge_ledger_->retained,bridge_patch_count_};
    }
    BridgeTicket bridge_reserve(std::string_view request,Version expected,std::stop_token stop){
        if(!bridge_kind_)throw std::invalid_argument("APC bridge requires private tagged owner");
        check(stop);
        std::unique_lock lock(writer_,std::try_to_lock);
        if(!lock)throw Busy("APC bridge writer admission busy");
        check(stop);
        const auto base=current_.load(std::memory_order_acquire);
        if(base->version!=expected)throw Stale("stale memory generation");
        if(base->version.revision==std::numeric_limits<std::uint64_t>::max())throw std::length_error("memory generation version exhausted");
        if(bridge_patch_count_>=2)throw Busy("APC bridge patch cap");
        if(request.empty()||request.size()>bridge_request_cap)throw std::length_error("APC bridge request bound");
        std::size_t slot=bridge_slots_.size(),history_slot=history_.size();
        for(std::size_t i=0;i<bridge_slots_.size();++i)if(bridge_slots_[i].phase==BridgePhase::Empty){slot=i;break;}
        for(std::size_t i=0;i<history_.size();++i){
            if(!history_[i].expired())continue;
            bool reserved=false;
            for(const auto& entry:bridge_slots_)reserved|=entry.phase!=BridgePhase::Empty&&!entry.transferred&&entry.history_slot==i;
            if(!reserved){history_slot=i;break;}
        }
        if(slot==bridge_slots_.size()||history_slot==history_.size()||
           bridge_retained_locked()+bridge_pending_locked()+1>limits_.generations)
            throw Busy("APC bridge retained generation limit");
        if(committed_input_bytes_>limits_.committed_input_bytes||
           bridge_reserved_input_>limits_.committed_input_bytes-committed_input_bytes_||
           request.size()>limits_.committed_input_bytes-committed_input_bytes_-bridge_reserved_input_)
            throw Busy("APC bridge committed input budget");
        std::lock_guard ledger(bridge_ledger_->mu);
        if(bridge_ledger_->retained>bridge_credit_cap||
           bridge_ledger_->reserved>bridge_credit_cap-bridge_ledger_->retained||
           bridge_ticket_credit>bridge_credit_cap-bridge_ledger_->retained-bridge_ledger_->reserved)
            throw Busy("APC bridge logical credit");
        auto& reserved=bridge_slots_[slot];
        reserved.phase=BridgePhase::Reserved;reserved.bytes=request.size();reserved.history_slot=history_slot;
        bridge_reserved_input_+=request.size();bridge_ledger_->reserved+=bridge_ticket_credit;
        return BridgeTicket(this,slot,base,request);
    }
    void bridge_register(const BridgeTicket& t,BridgeScope scope,const std::shared_ptr<BridgeLease>& lease,std::stop_token stop){
        std::lock_guard lock(writer_);
        bridge_need(t.owner==this&&bridge_slots_[t.index].phase==BridgePhase::Reserved&&t.base,
                    "APC bridge reservation");
        bridge_need(t.requested.size()==bridge_slots_[t.index].bytes,"APC bridge exact admitted request length");
        check(stop);
        if(current_.load(std::memory_order_acquire)!=t.base)throw Stale("stale memory generation");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        bridge_need(bool(t.base->typed_anchor)==bool(scope.subject_a)&&bool(scope.subject_a)==bool(scope.subject_b),
                    "APC bridge exact typed scope kind");
#endif
        for(std::size_t i=0;i<bridge_patch_count_;++i)if(!bridge_disjoint(scope,bridge_scopes_[i]))
            throw std::invalid_argument("APC bridge scope conflict");
        for(std::size_t i=0;i<bridge_slots_.size();++i){
            const auto& peer=bridge_slots_[i];
            if(i!=t.index&&peer.phase!=BridgePhase::Empty&&!peer.transferred&&peer.scope&&
               !bridge_disjoint(scope,*peer.scope))throw std::invalid_argument("APC bridge pending scope conflict");
        }
        bridge_need(lease&&lease->ledger==bridge_ledger_,"APC bridge exact lease registration");
        auto& s=bridge_slots_[t.index];s.scope=scope;s.lease=lease;s.phase=BridgePhase::Building;
    }
    void bridge_ready(const BridgeTicket& t,const std::shared_ptr<const Generation>& next){
        std::lock_guard lock(writer_);
        bridge_need(t.owner==this&&bridge_slots_[t.index].phase==BridgePhase::Building,"APC bridge building");
        bridge_need(bool(next),"APC bridge complete generation");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        bridge_need(t.base&&bridge_slots_[t.index].scope&&typed_candidate(t.base,next,*bridge_slots_[t.index].scope,t.base->version.revision+1,bridge_slots_[t.index].lease),
                    "APC bridge exact typed candidate provenance");
#endif
        bridge_slots_[t.index].candidate=next;bridge_slots_[t.index].phase=BridgePhase::Ready;
    }
    void bridge_retire(const BridgeTicket& t){
        std::lock_guard lock(writer_);
        auto& s=bridge_slots_[t.index];
        bridge_need(t.owner==this&&!s.transferred&&(s.phase==BridgePhase::Reserved||s.phase==BridgePhase::Building||s.phase==BridgePhase::Ready),
                    "APC bridge retiring phase");
        s.phase=BridgePhase::Retiring;
    }
    void bridge_destroyed(BridgeTicket& t){
        t.base.reset(); // Test seam after caller's private payload scope has died.
        std::lock_guard lock(writer_);
        auto& s=bridge_slots_[t.index];
        bridge_need(t.owner==this&&(s.phase==BridgePhase::Retiring||s.phase==BridgePhase::Published),
                    "APC bridge observed destructor phase");
        bridge_need(s.transferred||(s.lease.expired()&&s.candidate.expired()),"APC bridge actual unpublished custody destroyed");
        s.phase=s.transferred?BridgePhase::PublishedDestroyed:BridgePhase::Destroyed;
    }
    void bridge_release(std::size_t i) noexcept {
        std::lock_guard lock(writer_);
        auto& s=bridge_slots_[i];
        if(s.phase==BridgePhase::Empty)std::terminate();
        if(!s.transferred){
            if(!s.lease.expired()||!s.candidate.expired())std::terminate();
            s.phase=BridgePhase::Destroyed; // exceptional RAII fallback after actual local custody died
            std::lock_guard ledger(bridge_ledger_->mu);
            if(bridge_reserved_input_<s.bytes||bridge_ledger_->reserved<bridge_ticket_credit)std::terminate();
            bridge_reserved_input_-=s.bytes;bridge_ledger_->reserved-=bridge_ticket_credit;
        }else s.phase=BridgePhase::PublishedDestroyed;
        s=BridgeSlot{};
    }
    Commit bridge_publish(const BridgeTicket& t,const std::shared_ptr<const Generation>& next,
                          const std::shared_ptr<BridgeLease>& lease,std::stop_token stop){
        std::lock_guard lock(writer_);
        auto& s=bridge_slots_[t.index];
        bridge_need(t.owner==this&&t.base&&s.phase==BridgePhase::Ready&&s.scope&&!s.transferred,
                    "APC bridge complete candidate");
        const auto old=current_.load(std::memory_order_acquire);
        // Deliberately stale-first at final Version gate.
        if(old!=t.base||old->version!=t.base->version)throw Stale("stale memory generation");
        if(old->version.revision==std::numeric_limits<std::uint64_t>::max())throw std::length_error("memory generation version exhausted");
        auto version=old->version;++version.revision;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        if(old->typed_anchor)bridge_need(next&&same_owner(s.candidate,next)&&lease&&same_owner(s.lease,lease),
                                         "APC bridge typed slot owner identity");
#endif
        bridge_need(next&&s.candidate.lock()==next&&next->version==version&&next->store.size()==old->store.size()&&
                    bridge_patch_count_<2&&history_[s.history_slot].expired()&&
                    bridge_retained_locked()+bridge_pending_locked()<=limits_.generations,
                    "APC bridge exact candidate Version/retention");
        bridge_need(lease&&s.lease.lock()==lease&&lease->ledger==bridge_ledger_&&bridge_reserved_input_>=s.bytes,
                    "APC bridge immutable lease/input");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        bridge_need(typed_candidate(old,next,*s.scope,bridge_patch_count_+1,s.lease),"APC bridge exact final typed candidate");
#endif
        std::lock_guard ledger(bridge_ledger_->mu);
        bridge_need(!lease->published&&bridge_ledger_->reserved>=bridge_ticket_credit&&
                    bridge_ledger_->retained<=bridge_credit_cap-bridge_ticket_credit,
                    "APC bridge exact credit transfer");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE
        const auto changed=old->typed_anchor?2u:1u;
        const Commit result{old->version,version,Store::UpdateResult{changed,changed}};
#else
        const Commit result{old->version,version,Store::UpdateResult{1,1}};
#endif
        check(stop);
        // old held by ticket; next also owned by caller until after lock.
        history_[s.history_slot]=old;
        bridge_scopes_[bridge_patch_count_++]=*s.scope;
        committed_input_bytes_+=s.bytes;bridge_reserved_input_-=s.bytes;
        bridge_ledger_->reserved-=bridge_ticket_credit;bridge_ledger_->retained+=bridge_ticket_credit;
        lease->published=true;s.transferred=true;s.phase=BridgePhase::Published;
        current_.store(next,std::memory_order_release);
        return result;
    }
#endif
    template<class BeforePublish>
    Commit update_impl(std::string_view request, Version expected, std::stop_token stop,
                       BeforePublish before_publish) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
        if(bridge_kind_)throw std::invalid_argument("APC bridge owner forbids ordinary update");
#endif
        check(stop);
        std::unique_lock lock(writer_, std::try_to_lock);
        if (!lock.owns_lock()) throw Busy("memory writer admission full");
        check(stop);
        const auto old = current_.load(std::memory_order_acquire);
        if (old->version != expected) throw Stale("stale memory generation");
        if (request.empty() || request.size() > mib)
            throw std::length_error("memory generation update size");
        if (request.size() > limits_.committed_input_bytes - committed_input_bytes_)
            throw Busy("memory committed input budget reached");
        // Count retained generations conservatively, including the current
        // graph and the next private stage, even if a reader releases mid-write.
        std::size_t retained = 0, slot = history_.size();
        for (std::size_t i = 0; i < history_.size(); ++i) {
            if (!history_[i].expired()) ++retained;
            else {
                history_[i].reset();
                if (slot == history_.size()) slot = i;
            }
        }
        if (retained + 2 > limits_.generations || slot == history_.size())
            throw Busy("memory retained generation limit reached");

        std::istringstream in{std::string(request)};
        auto staged = MemorySession::stage(old->store, in, stop);
        if (staged.store.size() > limits_.graph_triples)
            throw Busy("memory graph triple limit reached");
        if (!staged.changes.inserted && !staged.changes.deleted) {
            check(stop);
            return {old->version, old->version, staged.changes};
        }
        if (old->version.revision == std::numeric_limits<std::uint64_t>::max())
            throw std::length_error("memory generation version exhausted");
        auto version = old->version;
        ++version.revision;
        auto next = std::make_shared<const Generation>(Generation{std::move(staged.store), version});
        const Commit result{old->version, version, staged.changes};
        before_publish(); // No-op in normal calls. Private deterministic test seam.
        check(stop);
        // Cancellation is admitted at the final check, not after commit.
        // Everything below is nonthrowing, under the single writer lock.
        history_[slot] = old;
        committed_input_bytes_ += request.size();
        current_.store(std::move(next), std::memory_order_release);
        return result;
    }
    // These are logical admission limits, not a heap/RSS accounting promise.
    // A resource-bounded host process remains necessary for a hard byte cap.
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    const bool bridge_kind_=false;
#endif
    const Limits limits_;
    const std::shared_ptr<Admission> admission_;
    std::atomic<std::shared_ptr<const Generation>> current_;
    std::mutex writer_;
    std::array<std::weak_ptr<const Generation>, 8> history_{};
    std::size_t committed_input_bytes_ = 0;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
    std::shared_ptr<BridgeLedger> bridge_ledger_;
    std::array<BridgeSlot,2> bridge_slots_{};
    std::array<BridgeScope,2> bridge_scopes_{};
    std::size_t bridge_patch_count_{},bridge_reserved_input_{};
#endif
};

}  // namespace triplebit::experimental
