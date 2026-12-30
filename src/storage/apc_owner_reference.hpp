#pragma once
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE
// Private correctness-only two-ticket protocol; never exposed through Store or
// legacy MemoryGenerationOwner. This logical ledger is not heap/virtual/RSS accounting.
#include <array>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <exception>
#include <memory>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <stop_token>
#include <thread>

namespace triplebit::experimental::apc_test {
template<class View,class Capsule,class Scope> class Owner {
public:
    using Root = std::shared_ptr<const View>;
    enum class Refusal { Stale, Late, Retention, Input, Credit, Conflict, Unregistered, Cancelled };
    struct Rejected : std::runtime_error {
        explicit Rejected(Refusal why) : std::runtime_error("APC test owner refused"), reason(why) {}
        Refusal reason;
    };
    struct Commit { std::size_t previous{}, current{}; };
    struct Ledger { std::size_t active{}, reservations{}, reserved_input{}, committed_input{}, reserved_credit{}, published_credit{}, retained{}; };
    static constexpr std::size_t request_cap=16*1024;
    // Two logical 4MiB parser/staging budgets + retained/row capacity bounds
    // of 1MiB each + two request copies. This is NOT an allocator reservation.
    static constexpr std::size_t ticket_credit=10*1024*1024+2*request_cap;
private:
    struct Slot {
        bool active{}, reserved{}, registered{}, published{}, registration_attempted{}, publication_attempted{};
        std::size_t bytes{};
        std::optional<Scope> scope;
        std::weak_ptr<const View> pending_candidate;
        bool candidate_tracked{};
    };
    static void need(bool ok,const char* what){if(!ok)throw std::logic_error(what);}
    static bool disjoint(const Scope& a,const Scope& b) {
        return a.predicate!=b.predicate && a.removed!=b.removed && a.removed!=b.inserted &&
               a.inserted!=b.removed && a.inserted!=b.inserted;
    }
    static bool same(const Scope& a,const Scope& b){
        return a.subject==b.subject&&a.predicate==b.predicate&&a.removed==b.removed&&a.inserted==b.inserted;
    }
    mutable std::mutex mu_;
    std::condition_variable cv_;
    const Root initial_;
    std::atomic<Root> current_;
    Root intermediate_; // deterministic reader pin; counts through history.
    std::array<std::weak_ptr<const View>,2> history_{};
    std::array<Slot,2> slots_{};
    const std::size_t generations_,input_limit_,credit_limit_;
    std::size_t issued_{},reserved_input_{},committed_input_{},reserved_credit_{},published_credit_{};
    std::array<bool,2> scratch_{},ready_{},issued_slot_{};
    std::array<std::thread::id,2> threads_{};
    bool abort_{};
    std::size_t retained_locked()const{
        std::size_t n=1;
        for(const auto& h:history_)if(!h.expired())++n;
        return n;
    }
    std::size_t reservations_locked()const{
        return static_cast<std::size_t>(slots_[0].reserved)+static_cast<std::size_t>(slots_[1].reserved);
    }
    void release(std::size_t i) noexcept {
        std::lock_guard lock(mu_);auto& s=slots_[i];
        if(!s.active)std::terminate();
        if(s.reserved){
            if((s.candidate_tracked&&!s.pending_candidate.expired())||
                reserved_input_<s.bytes||reserved_credit_<ticket_credit)std::terminate();
            reserved_input_-=s.bytes;reserved_credit_-=ticket_credit;
        }
        s=Slot{};
        cv_.notify_all();
    }
    template<class Pred>void await(std::unique_lock<std::mutex>& lock,Pred pred) {
        // Test orchestration only: bounded wait, no timing metric.
        if(!cv_.wait_for(lock,std::chrono::seconds(10),[&]{return abort_||pred();})){
            abort_=true;cv_.notify_all();throw std::runtime_error("APC reference barrier timeout");
        }
        if(abort_)throw std::runtime_error("APC reference peer aborted");
    }
public:
    class Ticket{
        friend class Owner;
        Owner* owner_{};
        std::size_t i_{};
        Ticket(Owner* owner,std::size_t i):owner_(owner),i_(i){}
    public:
        Ticket(const Ticket&)=delete;Ticket& operator=(const Ticket&)=delete;
        Ticket(Ticket&&)=delete;Ticket& operator=(Ticket&&)=delete;
        ~Ticket(){if(owner_)owner_->release(i_);}
    };
    explicit Owner(Root initial,std::size_t generations=3,std::size_t input_limit=2*request_cap,
                   std::size_t credit_limit=2*ticket_credit)
        : initial_(std::move(initial)),current_(initial_),generations_(generations),
          input_limit_(input_limit),credit_limit_(credit_limit){
        need(initial_&&initial_->count==0&&!initial_->patches[0]&&!initial_->patches[1]&&
             (generations==2||generations==3),"APC reference exact root/limits");
    }
    Root current()const{return current_.load(std::memory_order_acquire);}
    Root intermediate()const{std::lock_guard lock(mu_);return intermediate_;}
    Ledger ledger()const{
        std::lock_guard lock(mu_);
        return {static_cast<std::size_t>(slots_[0].active)+static_cast<std::size_t>(slots_[1].active),
                reservations_locked(),reserved_input_,committed_input_,reserved_credit_,published_credit_,retained_locked()};
    }
    Ticket reserve(std::size_t i,const Root& expected,std::size_t bytes){
        std::lock_guard lock(mu_);
        if(abort_)throw std::runtime_error("APC reference peer aborted before reserve");
        const auto now=current_.load(std::memory_order_acquire);
        if(expected!=now)throw Rejected(Refusal::Stale);
        if(now!=initial_||issued_>=2||i>=2||issued_slot_[i]||slots_[i].active)throw Rejected(Refusal::Late);
        if(retained_locked()+reservations_locked()+1>generations_)throw Rejected(Refusal::Retention);
        if(!bytes||bytes>request_cap||committed_input_>input_limit_||reserved_input_>input_limit_-committed_input_||
           bytes>input_limit_-committed_input_-reserved_input_)throw Rejected(Refusal::Input);
        if(published_credit_>credit_limit_||reserved_credit_>credit_limit_-published_credit_||
           ticket_credit>credit_limit_-published_credit_-reserved_credit_)throw Rejected(Refusal::Credit);
        slots_[i].active=slots_[i].reserved=true;slots_[i].bytes=bytes;issued_slot_[i]=true;++issued_;
        reserved_input_+=bytes;reserved_credit_+=ticket_credit;
        return Ticket(this,i);
    }
    void register_scope(const Ticket& t,const Scope& scope){
        std::lock_guard lock(mu_);need(t.owner_==this&&slots_[t.i_].active&&slots_[t.i_].reserved&&!slots_[t.i_].registration_attempted,"APC reference register ticket");
        slots_[t.i_].registration_attempted=true;
        if(abort_)throw std::runtime_error("APC reference peer aborted before registration");
        if(current_.load(std::memory_order_acquire)!=initial_)throw Rejected(Refusal::Stale);
        const auto& peer=slots_[1-t.i_];
        if(peer.registered&&!disjoint(scope,*peer.scope))throw Rejected(Refusal::Conflict);
        slots_[t.i_].scope=scope;slots_[t.i_].registered=true;cv_.notify_all();
    }
    void wait_registered(const Ticket& t){
        std::unique_lock lock(mu_);need(t.owner_==this&&slots_[t.i_].registered,"APC reference registered wait");
        await(lock,[&]{return slots_[0].registered&&slots_[1].registered;});
    }
    void scratch_barrier(const Ticket& t){
        std::unique_lock lock(mu_);need(t.owner_==this&&slots_[t.i_].registered&&!scratch_[t.i_],"APC reference local scratch arrival");
        scratch_[t.i_]=true;threads_[t.i_]=std::this_thread::get_id();cv_.notify_all();
        await(lock,[&]{return scratch_[0]&&scratch_[1];});
        need(threads_[0]!=threads_[1],"APC reference distinct actual caller threads");
    }
    void ready_barrier(const Ticket& t){
        std::unique_lock lock(mu_);need(t.owner_==this&&scratch_[t.i_]&&!ready_[t.i_],"APC reference local capsule ready");
        ready_[t.i_]=true;cv_.notify_all();
        await(lock,[&]{return ready_[0]&&ready_[1];});
    }
    Root turn(const Ticket& t,std::size_t first){
        std::unique_lock lock(mu_);need(t.owner_==this&&ready_[t.i_]&&first<2,"APC reference publication turn");
        await(lock,[&]{return current_.load(std::memory_order_acquire)->count==(t.i_==first?0u:1u);});
        return current_.load(std::memory_order_acquire);
    }
    void track_candidate(const Ticket& t,const Root& next){
        std::lock_guard lock(mu_);
        need(t.owner_==this&&slots_[t.i_].active&&slots_[t.i_].reserved&&
             !slots_[t.i_].candidate_tracked&&next,"APC reference exact unpublished candidate custody");
        slots_[t.i_].pending_candidate=next;slots_[t.i_].candidate_tracked=true;
    }
    Commit publish(const Ticket& t,const Root& predecessor,Root next,std::shared_ptr<const Capsule> capsule,std::stop_token stop){
        std::lock_guard lock(mu_);
        need(t.owner_==this&&slots_[t.i_].active&&slots_[t.i_].reserved&&slots_[t.i_].registered&&!slots_[t.i_].publication_attempted,"APC reference exact publication ticket");
        slots_[t.i_].publication_attempted=true;
        if(abort_)throw std::runtime_error("APC reference peer aborted before publication");
        auto& s=slots_[t.i_];const auto live=current_.load(std::memory_order_acquire);
        if(live!=predecessor)throw Rejected(Refusal::Stale);
        need(s.candidate_tracked&&s.pending_candidate.lock()==next&&next&&next->anchor==initial_->anchor&&live->anchor==initial_->anchor&&live->count<2&&next->count==live->count+1&&
             capsule&&same(capsule->scope,*s.scope)&&next->patches[live->count]==capsule,"APC reference candidate root");
        for(std::size_t k=0;k<live->count;++k)need(next->patches[k]==live->patches[k],"APC reference exact earlier capsule retained");
        for(std::size_t k=next->count;k<next->patches.size();++k)need(!next->patches[k],"APC reference no hidden candidate handles");
        if(live->count==0){
            const auto& peer=slots_[1-t.i_];
            if(peer.active&&!peer.registered)throw Rejected(Refusal::Unregistered);
            need(live==initial_&&(!peer.active||disjoint(*s.scope,*peer.scope)),
                 "APC reference exact initial predecessor and disjoint registered peer");
        }else need(live==intermediate_&&disjoint(capsule->scope,live->patches[0]->scope),"APC reference exact disjoint peer predecessor");
        need(history_[live->count].expired()&&retained_locked()+reservations_locked()<=generations_&&
             reserved_input_>=s.bytes&&reserved_credit_>=ticket_credit,"APC reference exact conservative credits");
        const Commit result{live->count,next->count};
        // All allocated roots/capsules are complete; final cancellation and all
        // throwing checks precede nonthrowing pointer publication/credit move.
        if(stop.stop_requested())throw Rejected(Refusal::Cancelled);
        history_[live->count]=live;
        if(live->count==0)intermediate_=next;
        reserved_input_-=s.bytes;committed_input_+=s.bytes;
        reserved_credit_-=ticket_credit;published_credit_+=ticket_credit;
        s.reserved=false;s.published=true;
        current_.store(std::move(next),std::memory_order_release);
        cv_.notify_all();
        return result;
    }
    void abort() noexcept {std::lock_guard lock(mu_);abort_=true;cv_.notify_all();}
    bool actual_overlap()const{
        std::lock_guard lock(mu_);return scratch_[0]&&scratch_[1]&&ready_[0]&&ready_[1]&&threads_[0]!=threads_[1];
    }
};
} // namespace triplebit::experimental::apc_test
#endif
