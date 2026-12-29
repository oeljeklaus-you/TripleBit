// Deterministic reclamation-lifetime and admission gate. No timing claim.
#include "storage/memory_generation.hpp"

#include <chrono>
#include <exception>
#include <iostream>
#include <latch>
#include <optional>
#include <set>
#include <thread>
#include <tuple>
#include <vector>

namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    using Owner = MemoryGenerationOwner;
    struct Gate {
        std::latch entered{1}, resume{1};
    };
    // Only this test-derived object has a gate. It uses the exact product
    // Generation base with the same immutable Store/version and marker
    // member ordering. No hook/callback is present in production Generation.
    struct PausedGeneration final : Owner::Generation {
        PausedGeneration(Store store, Owner::Version version,
                         std::shared_ptr<Owner::ReclaimState> state, std::shared_ptr<Gate> gate)
            : Owner::Generation(std::move(store), version, std::move(state)),
              gate(std::move(gate)) {}
        ~PausedGeneration() {
            gate->entered.count_down();
            gate->resume.wait();
        }
    private:
        std::shared_ptr<Gate> gate;
    };
    struct Probe {
        std::weak_ptr<const Owner::Generation> weak;
        std::shared_ptr<const Owner::ReclaimState> marker;
        bool has_marker() const { return static_cast<bool>(marker); }
        bool expired() const { return weak.expired(); }
        bool complete() const { return marker && marker->complete.load(std::memory_order_acquire); }
    };
    static Probe pause_current(Owner& owner, std::shared_ptr<Gate> gate) {
        // Replace only a quiescent seeded current generation with a test
        // derived wrapper. No active pin or retained graph, no update/revision.
        std::unique_lock lock(owner.writer_);
        if (owner.admission_->active.load() != 0)
            throw std::logic_error("pause test requires no active readers");
        for (const auto& slot : owner.history_)
            if (slot.retained()) throw std::logic_error("pause test requires no retained graphs");
        const auto old = owner.current_.load(std::memory_order_acquire);
        auto state = owner.limits_.reclamation == Owner::Reclamation::AfterUnlockTracked
            ? std::make_shared<Owner::ReclaimState>() : std::shared_ptr<Owner::ReclaimState>{};
        // make_shared<derived> control block owns the complete object; the
        // base's nonvirtual destruction is safe with this shared_ptr conversion.
        auto replacement = std::make_shared<const PausedGeneration>(old->store, old->version, state,
                                                                    std::move(gate));
        const Probe probe{replacement, state}; // No extra strong Generation ref.
        owner.current_.store(std::move(replacement), std::memory_order_release);
        return probe;
    }
    static bool writer_free(Owner& owner) {
        std::unique_lock lock(owner.writer_, std::try_to_lock);
        return lock.owns_lock();
    }
    static bool current_tracked(Owner& owner) {
        return static_cast<bool>(owner.current_.load()->completion.state);
    }
    static Probe current_probe(Owner& owner) {
        const auto current = owner.current_.load();
        return {current, current->completion.state};
    }
    template<class Hook>
    static auto update(Owner& owner, std::string_view request, Owner::Version expected,
                       std::stop_token stop, Hook hook) {
        return owner.update_impl(request, expected, stop, std::move(hook));
    }
};
}

namespace {
using Owner = triplebit::experimental::MemoryGenerationOwner;
using Access = triplebit::experimental::MemoryGenerationTestAccess;
using Mode = Owner::Reclamation;
using Triple = std::tuple<std::string,std::string,std::string>;
using Rows = std::set<Triple>;
using namespace std::chrono_literals;
constexpr auto seed_body = "INSERT DATA { <urn:a> <urn:p> <urn:o0> . <urn:b> <urn:p> <urn:o0> . }";
constexpr auto q = "SELECT ?s ?p ?o WHERE { ?s ?p ?o }";

void require(bool value, const char* reason) {
    if (!value) throw std::runtime_error(reason);
}
template<class Action>
void busy(Action action, std::string_view diagnostic) {
    try { action(); }
    catch (const Owner::Busy& e) {
        require(std::string_view(e.what()) == diagnostic, "wrong Busy reason");
        return;
    }
    throw std::runtime_error("expected Busy");
}
template<class Action>
void cancelled(Action action) {
    try { action(); }
    catch (const std::runtime_error& e) {
        require(std::string_view(e.what()) == "query cancelled", "wrong cancellation reason");
        return;
    }
    throw std::runtime_error("expected cancellation");
}
template<class Error,class Action>
void refused(Action action, const char* reason) {
    try { action(); }
    catch (const Error&) { return; }
    throw std::runtime_error(reason);
}
Rows expected(unsigned i) {
    auto term = "<urn:o"+std::to_string(i)+">";
    return {{"<urn:a>","<urn:p>",term},{"<urn:b>","<urn:p>",term}};
}
Rows all(const Owner::ReadPin& pin) {
    Rows result;
    std::size_t count=0;
    pin.select(q,[&](const triplebit::Store::Row& row) {
        require(row.size()==3,"row width");
        ++count;
        result.emplace(std::string(row[0]),std::string(row[1]),std::string(row[2]));
    });
    require(count==result.size() && count==pin.size(),"bag duplicates/missing");
    return result;
}
std::string change(unsigned from,unsigned to) {
    const auto triples=[](unsigned i) {
        auto term="<urn:o"+std::to_string(i)+">";
        return "<urn:a> <urn:p> "+term+" . <urn:b> <urn:p> "+term+" .";
    };
    return "DELETE DATA { "+triples(from)+" }; INSERT DATA { "+triples(to)+" }";
}
Owner::Version seed(Owner& owner) {
    auto v=owner.version();
    auto r=owner.update(seed_body,v);
    require(r.previous==v && r.current.epoch==v.epoch && r.current.revision==v.revision+1 &&
            r.changes.inserted==2 && r.changes.deleted==0,"seed receipt");
    return r.current;
}
void receipt(const Owner::Commit& r,Owner::Version before) {
    require(r.previous==before && r.current.epoch==before.epoch &&
            r.current.revision==before.revision+1 && r.changes.inserted==2 &&
            r.changes.deleted==2,"update receipt");
}
struct OpenGate {
    std::shared_ptr<Access::Gate> gate;
    bool opened=false;
    void open() { if (!opened) { gate->resume.count_down(); opened=true; } }
    ~OpenGate() { open(); }
};
void await_entered(const Access::Gate& gate) {
    auto until=std::chrono::steady_clock::now()+4s;
    while (!gate.entered.try_wait()) {
        require(std::chrono::steady_clock::now()<until,"destruction gate deadline");
        std::this_thread::sleep_for(1ms);
    }
}

// Positive control for default Inline and tracked cap=2. In both modes the
// writer A actually publishes before its return; the derived destructor gate
// pauses after strong-count zero and before Store release. Inline retains
// writer lock; tracked releases it but still charges the unfinished graph.
void cap_two(Mode mode) {
    Owner owner({2,2,16,8192,mode});
    auto v1=seed(owner);
    const bool tracked=mode==Mode::AfterUnlockTracked;
    require(Access::current_tracked(owner)==tracked,"current marker policy");
    std::optional<Owner::Commit> a;
    std::exception_ptr error;
    std::vector<std::jthread> threads;
    threads.reserve(1);
    auto gate=std::make_shared<Access::Gate>();
    // Install only after a guard exists. On throw, gate opens before thread
    // vector joins (and before owner/current destruction).
    OpenGate release{gate};
    auto old=Access::pause_current(owner,gate);
    require(old.has_marker()==tracked && !old.expired() && !old.complete(),"initial marker");
    threads.emplace_back([&] {
        try { a=owner.update(change(0,1),v1); }
        catch (...) { error=std::current_exception(); }
    });
    await_entered(*gate);
    auto v2=owner.version();
    require(v2.epoch==v1.epoch && v2.revision==v1.revision+1,"new root visible");
    require(old.expired() && !old.complete(),"strong zero before Store destruction");
    require(Access::writer_free(owner)==tracked,"writer lock not released by policy");
    require(all(owner.pin())==expected(1),"new reader coherent during reclaim");
    busy([&]{owner.update(change(1,2),v2);},
         tracked?"memory retained generation limit reached":"memory writer admission full");
    require(owner.version()==v2,"Busy advanced version");
    release.open();
    threads[0].join();
    if(error)std::rethrow_exception(error);
    require(a.has_value() && a->current==v2,"A lost receipt");
    receipt(*a,v1);
    require(old.expired() && old.complete()==tracked,"completion after released destructor");
    auto b=owner.update(change(1,2),v2);
    receipt(b,v2); // Slot becomes available after completion.
    require(all(owner.pin())==expected(2),"post-reclaim commit/graph");
}

// At cap=3 the unfinished v1 still occupies one slot. While v2 is
// current, another write is safe (current + private stage + v1 = 3).
// Holding a v2 reader after v3 publishes creates two retired generations;
// the next write must refuse despite v1's expired weak_ptr.
void cap_three_overlap() {
    Owner owner({2,3,16,8192,Mode::AfterUnlockTracked});
    const auto v1=seed(owner);
    std::optional<Owner::Commit> a;
    std::exception_ptr error;
    std::vector<std::jthread> threads;
    threads.reserve(1);
    auto gate=std::make_shared<Access::Gate>();
    OpenGate release{gate};
    auto old=Access::pause_current(owner,gate);
    threads.emplace_back([&] {
        try { a=owner.update(change(0,1),v1); }
        catch (...) { error=std::current_exception(); }
    });
    await_entered(*gate);
    const auto v2=owner.version();
    require(old.has_marker() && old.expired() && !old.complete() &&
            Access::writer_free(owner),"tracked retiring but lock available");
    auto pin2=owner.pin();
    require(pin2.version()==v2 && all(pin2)==expected(1),"v2 pin");
    const auto b=owner.update(change(1,2),v2);
    receipt(b,v2); // Actual second publication before A's call may return.
    require(owner.version()==b.current && all(pin2)==expected(1) &&
            all(owner.pin())==expected(2) && !old.complete(),"second commit/pinned isolation");
    busy([&]{owner.update(change(2,3),b.current);},"memory retained generation limit reached");
    require(owner.version()==b.current && all(owner.pin())==expected(2),"retention overflow publication");
    release.open();
    threads[0].join();
    if(error)std::rethrow_exception(error);
    require(a.has_value() && a->current==v2 && old.complete(),"late A receipt/marker");
    receipt(*a,v1);
    const auto c=owner.update(change(2,3),b.current);
    receipt(c,b.current);
    require(all(pin2)==expected(1) && all(owner.pin())==expected(3),"released slot and old pin");
    refused<Owner::Stale>([&]{owner.update(change(3,4),v2);},"stale token accepted");
}

// Reclamation may happen on last reader instead of the publishing writer.
// Reader permit remains charged until destructor completes. The tracked
// history also continues to hold its generation slot through release.
void reader_last_release() {
    Owner owner({1,2,16,8192,Mode::AfterUnlockTracked});
    const auto v1=seed(owner);
    std::optional<Owner::ReadPin> pin;
    std::vector<std::jthread> threads;
    threads.reserve(1);
    auto gate=std::make_shared<Access::Gate>();
    OpenGate release{gate};
    auto old=Access::pause_current(owner,gate);
    pin.emplace(owner.pin());
    const auto b=owner.update(change(0,1),v1);
    receipt(b,v1);
    require(all(*pin)==expected(0) && !old.expired() && !old.complete(),"reader pin not retained");
    threads.emplace_back([&]{pin.reset();});
    await_entered(*gate);
    require(old.expired() && !old.complete() && Access::writer_free(owner),"reader-last marker");
    busy([&]{(void)owner.pin();},"memory reader admission full");
    busy([&]{owner.update(change(1,2),b.current);},"memory retained generation limit reached");
    require(owner.version()==b.current,"reader release pressure published");
    release.open();
    threads[0].join();
    require(old.complete() && all(owner.pin())==expected(1),"reader permit/marker not released");
    const auto c=owner.update(change(1,2),b.current);
    receipt(c,b.current);
    require(all(owner.pin())==expected(2),"reader last reclaim blocked future write");
}

void rollback_noop_and_lifetime() {
    const auto body=change(0,1);
    const auto budget=std::string_view(seed_body).size()+body.size();
    Owner owner({2,2,16,budget,Mode::AfterUnlockTracked});
    const auto v1=seed(owner);
    auto before=Access::current_probe(owner);
    require(before.has_marker()&&!before.expired()&&!before.complete(),"actual new generation marker");
    auto old=owner.pin();
    const auto noop=owner.update(seed_body,v1);
    require(!noop.changes.inserted&&!noop.changes.deleted && noop.current==v1 && noop.previous==v1 &&
            !before.expired()&&!before.complete(),"no-op ownership/version");
    std::stop_source pre;
    pre.request_stop();
    cancelled([&]{owner.update(body,v1,pre.get_token());});
    std::stop_source late;
    bool reached=false;
    cancelled([&]{Access::update(owner,body,v1,late.get_token(),[&]{reached=true;late.request_stop();});});
    require(reached,"late cancellation seam");
    refused<std::logic_error>([&]{Access::update(owner,body,v1,{},[]{throw std::logic_error("abort");});},
                              "exception published");
    refused<std::invalid_argument>([&]{owner.update("INSERT DATA { <urn:c> <urn:p> <urn:x> . }; CLEAR DEFAULT",v1);},
                                    "unsupported partial script accepted");
    require(Access::writer_free(owner)&&owner.version()==v1&&all(old)==expected(0)&&
            !before.expired()&&!before.complete(),"rollback changed pin/version/marker");
    const auto b=owner.update(body,v1);
    receipt(b,v1); // exact budget proves pre/late cancel, exception/noop no charge
    require(all(old)==expected(0)&&all(owner.pin())==expected(1),"rollback isolation");
    busy([&]{owner.update(change(1,2),b.current);},"memory committed input budget reached");

    std::optional<Owner::ReadPin> orphan;
    std::optional<Access::Probe> marker;
    {
        Owner other({1,2,4,4096,Mode::AfterUnlockTracked});
        (void)seed(other);
        marker.emplace(Access::current_probe(other));
        orphan.emplace(other.pin());
    }
    require(marker&&marker->has_marker()&&!marker->expired()&&!marker->complete()&&
            all(*orphan)==expected(0),"pin/marker outliving owner");
    orphan.reset();
    require(marker->expired()&&marker->complete(),"orphan final release");
}

void default_and_limits() {
    Owner default_owner({1,2,4,4096});
    require(!Access::current_tracked(default_owner),"default allocated tracking marker");
    const auto v=seed(default_owner);
    require(!Access::current_tracked(default_owner)&&all(default_owner.pin())==expected(0)&&
            default_owner.version()==v,"default marker/initial graph");
    refused<std::invalid_argument>([]{Owner bad({1,2,4,4096,static_cast<Mode>(99)});},
                                    "invalid reclamation mode accepted");
    refused<std::invalid_argument>([]{Owner bad({1,1,4,4096,Mode::AfterUnlockTracked});},
                                    "tracked generation minimum changed");
    refused<std::invalid_argument>([]{Owner bad({1,9,4,4096,Mode::AfterUnlockTracked});},
                                    "tracked generation maximum changed");
}
}
int main() {
    try {
        default_and_limits();
        cap_two(Mode::Inline);
        cap_two(Mode::AfterUnlockTracked);
        cap_three_overlap();
        reader_last_release();
        rollback_noop_and_lifetime();
        std::cout<<"PASS tracked old-generation release after unlock, strict completion fence, cap2/3 and old pins\n";
        return 0;
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n';
        return 1;
    }
}
