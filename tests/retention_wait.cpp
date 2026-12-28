// Private standalone test of optional M1 retention waiting.
// Build only as a separate executable with the exact candidate header/core.
#include "storage/memory_generation.hpp"

#include <atomic>
#include <exception>
#include <iostream>
#include <optional>
#include <set>
#include <thread>
#include <tuple>

namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    using Owner = MemoryGenerationOwner;
    static bool configured(const Owner& o) { return static_cast<bool>(o.admission_->retention); }
    static std::size_t active(const Owner& o) { return o.admission_->active.load(); }
    static std::size_t committed(const Owner& o) { return o.committed_input_bytes_; }
    static std::shared_ptr<const void> raw_root(const Owner& o) { return o.current_.load(); }
    static std::weak_ptr<const void> lifetime(const Owner& o) { return o.admission_; }
    static void fail_wait(Owner& o) {
        auto& c=*o.admission_->retention;
        c.failed.store(true,std::memory_order_release);
        c.wake.notify_all();
    }
    static Owner::Version max_revision(Owner& o) {
        std::lock_guard lock(o.writer_);
        auto old=o.current_.load();
        auto v=old->version;
        v.revision=std::numeric_limits<std::uint64_t>::max();
        o.current_.store(std::make_shared<const Owner::Generation>(Owner::Generation{old->store,v}));
        return v;
    }
    template<class Publish,class Wait>
    static auto wait(Owner& o,std::string_view q,Owner::Version v,Owner::Deadline until,
                     std::stop_token stop,Publish publish,Wait before_wait) {
        return o.update_impl(q,v,stop,std::move(publish),until,std::move(before_wait));
    }
};
}

namespace {
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Access=triplebit::experimental::MemoryGenerationTestAccess;
using Clock=std::chrono::steady_clock;
using namespace std::chrono_literals;
using Pin=Owner::ReadPin;
using Rows=std::set<std::string>;
constexpr auto q1="INSERT DATA { <urn:s> <urn:p> <urn:o1> . }";
constexpr auto q2="INSERT DATA { <urn:s> <urn:p> <urn:o2> . }";
constexpr auto q3="INSERT DATA { <urn:s> <urn:p> <urn:o3> . }";
constexpr auto q4="INSERT DATA { <urn:s> <urn:p> <urn:o4> . }";
constexpr auto q5="INSERT DATA { <urn:s> <urn:p> <urn:o5> . }";
const Rows r1{"<urn:o1>"},r2{"<urn:o1>","<urn:o2>"},r3{"<urn:o1>","<urn:o2>","<urn:o3>"},
           r4{"<urn:o1>","<urn:o2>","<urn:o3>","<urn:o4>"};
void need(bool v,const char* msg){if(!v)throw std::runtime_error(msg);}
template<class Error,class F> void refused(F f,std::string_view text){
    try{f();}catch(const Error& e){need(std::string_view(e.what())==text,"wrong refusal diagnostic");return;}
    throw std::logic_error("missing refusal");
}
Rows rows(const Pin& p){
    Rows r;std::size_t count=0;
    p.select("SELECT ?o WHERE { <urn:s> <urn:p> ?o }",[&](const triplebit::Store::Row& row){
        need(row.size()==1,"row shape");need(r.emplace(row[0]).second,"duplicate");++count;
    });
    need(r.size()==count&&count==p.size(),"graph size");return r;
}
void exact(const Owner& o,Owner::Version v,const Rows& expected){
    auto p=o.pin();need(p.version()==v&&rows(p)==expected,"graph/version changed");
}
Owner::Version receipt(Owner::Commit c,Owner::Version before){
    need(c.previous==before&&c.current.epoch==before.epoch&&c.current.revision==before.revision+1&&
         c.changes.inserted==1&&c.changes.deleted==0,"exact ACK");
    return c.current;
}
Owner::Version add(Owner& o,std::string_view q){
    auto v=o.version();return receipt(o.update(q,v),v);
}
struct Pressure {
    Owner o{{4,3,32,4096},Owner::RetentionPolicy::WaitBounded};
    Owner::Version v1=add(o,q1);
    std::optional<Pin> a{o.pin()};
    Owner::Version v2=add(o,q2);
    std::optional<Pin> b{o.pin()};
    Owner::Version v3=add(o,q3);
    void unchanged(std::size_t bytes){
        exact(o,v3,r3);need(Access::committed(o)==bytes,"refusal changed input budget");
        if(a)need(a->version()==v1&&rows(*a)==r1,"old A changed");
        if(b)need(b->version()==v2&&rows(*b)==r2,"old B changed");
    }
};
void spin_until(const std::atomic<unsigned>& n,unsigned target){
    auto until=Clock::now()+2s;
    while(n.load(std::memory_order_acquire)<target){
        need(Clock::now()<until,"deterministic wait hook absent");
        std::this_thread::yield();
    }
}
void default_and_deadlines(){
    Owner def({4,3,32,4096});need(!Access::configured(def),"default allocated wait control");
    auto v1=add(def,q1);auto a=def.pin();auto v2=add(def,q2);auto b=def.pin();auto v3=add(def,q3);
    refused<Owner::Busy>([&]{def.update(q4,v3);},"memory retained generation limit reached");
    refused<std::invalid_argument>([&]{def.update_wait(q4,v3,Clock::now()+1s);},"memory retention wait is not enabled");
    need(a.version()==v1&&rows(a)==r1&&b.version()==v2&&rows(b)==r2,"default old pins");
    exact(def,v3,r3);
    Pressure p;need(Access::configured(p.o),"opt-in missing control");const auto bytes=Access::committed(p.o);
    refused<Owner::Busy>([&]{p.o.update(q4,p.v3);},"memory retained generation limit reached");
    refused<std::invalid_argument>([&]{p.o.update_wait(q4,p.v3,Clock::now()+31s);},"memory update deadline exceeds wait budget");
    refused<Owner::DeadlineExceeded>([&]{p.o.update_wait(q4,p.v3,Clock::now()-1ms);},"memory update deadline expired");
    std::stop_source cancelled;cancelled.request_stop();
    refused<std::runtime_error>([&]{p.o.update_wait(q4,p.v3,Clock::now()-1ms,cancelled.get_token());},"query cancelled");
    refused<Owner::Stale>([&]{p.o.update_wait(q4,p.v2,Clock::now()+1s);},"stale memory generation");
    Owner foreign({1,2,8,1024});auto other=foreign.version();
    refused<Owner::Stale>([&]{p.o.update_wait(q4,other,Clock::now()+1s);},"stale memory generation");
    std::atomic<unsigned> waited{0},published{0};
    refused<Owner::RetentionTimeout>([&]{
        Access::wait(p.o,q4,p.v3,Clock::now()+80ms,{},[&]{++published;},[&]{++waited;});
    },"memory retained generation wait expired");
    need(waited.load()>0&&!published.load(),"timeout skipped wait or reached publish");
    p.unchanged(bytes);
    p.a.reset();
    auto v4=receipt(p.o.update_wait(q4,p.v3,Clock::now()+2s),p.v3);
    exact(p.o,v4,r4);
    // Treat an ignored ACK as unknown, not an invitation to replay against a
    // newly read version. The identical original expected token is stale.
    refused<Owner::Stale>([&]{p.o.update_wait(q4,p.v3,Clock::now()+1s);},"stale memory generation");
    exact(p.o,v4,r4);
}
void wait_and_release(){
    Pressure p;const auto bytes=Access::committed(p.o);
    std::optional<Pin> current{p.o.pin()};
    std::atomic<unsigned> entered{0};std::atomic<bool> published{false};
    std::exception_ptr err;std::optional<Owner::Commit> result;
    // Wait hook under event mutex MUST only signal, not block.
    std::jthread writer([&]{
        try{result=Access::wait(p.o,q4,p.v3,Clock::now()+5s,{},[&]{published.store(true);},
            [&]{entered.fetch_add(1,std::memory_order_release);});}
        catch(...){err=std::current_exception();}
    });
    spin_until(entered,1);
    refused<Owner::Busy>([&]{p.o.update(q5,p.v3);},"memory writer admission full");
    refused<Owner::Busy>([&]{p.o.update_wait(q5,p.v3,Clock::now()+1s);},"memory writer admission full");
    current.reset(); // releasing a CURRENT pin is unrelated to old retention.
    auto n=entered.load(std::memory_order_acquire);spin_until(entered,n+1);
    need(!published.load()&&p.o.version()==p.v3,"unrelated release admitted write");
    // No direct read of writer-owned committed budget during an active write.
    p.a.reset();writer.join();
    if(err)std::rethrow_exception(err);
    need(result&&published.load(),"retained release did not publish");
    auto v4=receipt(*result,p.v3);need(Access::committed(p.o)==bytes+std::string_view(q4).size(),"exact committed input charge");
    need(p.b->version()==p.v2&&rows(*p.b)==r2,"old B changed");
    exact(p.o,v4,r4);
}
void cancellation_and_failed_wait(){
    for(bool sync_failure:{false,true}){
        Pressure p;const auto bytes=Access::committed(p.o);
        std::stop_source stop;
        std::atomic<unsigned> entered{0},published{0};
        std::exception_ptr error;
        std::jthread writer([&]{
            try{Access::wait(p.o,q4,p.v3,Clock::now()+5s,stop.get_token(),[&]{++published;},[&]{++entered;});}
            catch(...){error=std::current_exception();}
        });
        spin_until(entered,1);
        if(sync_failure)Access::fail_wait(p.o);else stop.request_stop();
        writer.join();need(static_cast<bool>(error)&&!published.load(),"failed wait published");
        refused<std::runtime_error>([&]{std::rethrow_exception(error);},
            sync_failure?"memory retention wait synchronization failed":"query cancelled");
        p.unchanged(bytes);
        // Sync failure poisons future waits, but once actual cap is released,
        // ordinary immediate update keeps original semantics.
        p.a.reset();auto v4=add(p.o,q4);exact(p.o,v4,r4);
    }
}
void transient_root_without_notification(){
    Owner o({4,3,32,4096},Owner::RetentionPolicy::WaitBounded);
    auto v1=add(o,q1);auto raw=Access::raw_root(o);
    auto v2=add(o,q2);auto b=o.pin();auto v3=add(o,q3);
    std::atomic<unsigned> entered{0};std::exception_ptr err;std::optional<Owner::Commit> result;
    std::jthread writer([&]{try{result=Access::wait(o,q4,v3,Clock::now()+5s,{},[] {},[&]{++entered;});}
        catch(...){err=std::current_exception();}});
    spin_until(entered,1);
    need(o.version()==v3&&v1.revision+2==v3.revision,"transient old reference leaked change");
    raw.reset(); // No ReadPin release notification. Admitted polling must see weak expiry.
    writer.join();if(err)std::rethrow_exception(err);need(result.has_value(),"raw reference release not admitted");
    auto v4=receipt(*result,v3);need(b.version()==v2&&rows(b)==r2,"retained B changed");exact(o,v4,r4);
}
void final_deadline_and_version_exhaustion(){
    Owner o({4,3,32,4096},Owner::RetentionPolicy::WaitBounded);
    auto v=add(o,q1);const auto bytes=Access::committed(o);bool reached=false;
    // Deterministically expire after staging but before publication.
    const auto until=Clock::now()+1s;
    refused<Owner::DeadlineExceeded>([&]{Access::wait(o,q2,v,until,{},[&]{reached=true;std::this_thread::sleep_until(until);},[]{});},"memory update deadline expired");
    need(reached&&Access::committed(o)==bytes,"late expiry changed accounting");exact(o,v,r1);
    std::stop_source late;reached=false;
    refused<std::runtime_error>([&]{Access::wait(o,q2,v,Clock::now()+2s,late.get_token(),[&]{reached=true;late.request_stop();},[]{});},"query cancelled");
    need(reached&&Access::committed(o)==bytes,"late cancellation changed accounting");exact(o,v,r1);
    auto max=Access::max_revision(o);exact(o,max,r1);
    refused<std::length_error>([&]{o.update_wait(q2,max,Clock::now()+2s);},"memory generation version exhausted");
    auto noop=o.update_wait(q1,max,Clock::now()+2s);
    need(noop.previous==max&&noop.current==max&&!noop.changes.inserted&&!noop.changes.deleted,"max revision no-op");
    need(Access::committed(o)==bytes,"exhaustion/no-op changed accounting");exact(o,max,r1);
}
void lifetime(){
    std::weak_ptr<const void> control;std::optional<Pin> orphan;
    {
        Owner o({1,3,32,4096},Owner::RetentionPolicy::WaitBounded);
        auto v=add(o,q1);control=Access::lifetime(o);
        std::stop_source cancelled;cancelled.request_stop();
        refused<std::runtime_error>([&]{(void)o.pin(cancelled.get_token());},"query cancelled");
        need(Access::active(o)==0,"cancelled pin consumed admission");
        auto p=o.pin();need(Access::active(o)==1,"active pin accounting");
        std::optional<Pin> moved(std::move(p));orphan.emplace(std::move(*moved));
        need(Access::active(o)==1&&orphan->version()==v&&rows(*orphan)==r1,"move lifetime");
    }
    need(!control.expired()&&rows(*orphan)==r1,"pin/control failed to outlive owner");
    orphan.reset();need(control.expired(),"shared admission control leaked");
}
}
int main(){
    try{
        default_and_deadlines();wait_and_release();cancellation_and_failed_wait();
        transient_root_without_notification();final_deadline_and_version_exhaustion();lifetime();
        std::cout<<"PASS exact M1 retention wait, refusal/deadline/cancel/recovery/stale/lifetime\n";return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
